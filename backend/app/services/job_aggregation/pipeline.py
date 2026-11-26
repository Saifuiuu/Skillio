from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.Dtos.aggregation import AggregationSourceRequest
from app.models.aggregation import AggregatedJob, AggregatedJobSource, AggregationRun
from app.services.job_aggregation.adapters import (
    SourceFetchError,
    SourceSelection,
    adapter_for,
)

logger = logging.getLogger(__name__)


def _fingerprint(title: str, company: str, location: str, description: str) -> str:
    content = " ".join((title, company, location, description[:2000]))
    normalized = unicodedata.normalize("NFKD", content)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    normalized = re.sub(r"\s+", " ", normalized.casefold()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _persist_source_jobs(
    db: Session, selection: SourceSelection, records: list
) -> int:
    now = datetime.now(UTC)
    imported = 0
    for record in records:
        source_row = db.scalar(
            select(AggregatedJobSource).where(
                AggregatedJobSource.provider == selection.provider,
                AggregatedJobSource.board == selection.board,
                AggregatedJobSource.external_id == record.external_id,
            )
        )
        if source_row is not None:
            job = db.get(AggregatedJob, source_row.job_id)
        else:
            fingerprint = _fingerprint(
                record.title,
                record.company_name,
                record.location,
                record.description,
            )
            job = db.scalar(
                select(AggregatedJob).where(AggregatedJob.fingerprint == fingerprint)
            )
            if job is None:
                job = AggregatedJob(
                    fingerprint=fingerprint,
                    title=record.title,
                    company_name=record.company_name,
                    description=record.description,
                    location=record.location,
                    apply_url=record.apply_url,
                    status="active",
                    last_seen_at=now,
                )
                db.add(job)
                db.flush()
            source_row = AggregatedJobSource(
                job_id=job.id,
                provider=selection.provider,
                board=selection.board,
                external_id=record.external_id,
                source_url=record.apply_url,
                last_seen_at=now,
            )
            db.add(source_row)

        if job is None:
            raise SQLAlchemyError("Aggregation source points to a missing job")
        job.last_seen_at = now
        job.status = "active"
        source_row.last_seen_at = now
        imported += 1

    db.flush()
    return imported


def run_aggregation(
    run_id: uuid.UUID, sources: list[AggregationSourceRequest]
) -> None:
    with SessionLocal() as db:
        run = db.get(AggregationRun, run_id)
        if run is None:
            logger.error("Aggregation run %s does not exist", run_id)
            return
        run.status = "running"
        run.started_at = datetime.now(UTC)
        db.commit()

        results: list[dict] = []
        imported_count = 0
        successes = 0
        with httpx.Client(
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,
            headers={"Accept": "application/json"},
        ) as client:
            for request in sources:
                selection = SourceSelection(
                    provider=request.provider,
                    board=request.board,
                    company_name=request.company_name,
                )
                try:
                    records = adapter_for(request.provider).fetch(client, selection)
                    count = _persist_source_jobs(db, selection, records)
                    db.commit()
                    imported_count += count
                    successes += 1
                    results.append(
                        {
                            "provider": selection.provider,
                            "board": selection.board,
                            "status": "succeeded",
                            "fetched": len(records),
                            "imported": count,
                        }
                    )
                except (SourceFetchError, httpx.HTTPError, SQLAlchemyError, ValueError) as exc:
                    db.rollback()
                    logger.warning(
                        "Aggregation source %s/%s failed: %s",
                        selection.provider,
                        selection.board,
                        exc,
                    )
                    results.append(
                        {
                            "provider": selection.provider,
                            "board": selection.board,
                            "status": "failed",
                            "error": str(exc)[:500],
                        }
                    )

        run = db.get(AggregationRun, run_id)
        if run is None:
            return
        run.status = "completed" if successes else "failed"
        run.imported_count = imported_count
        run.source_results = results
        if not successes:
            run.error = "Every configured source failed; inspect source_results."
        run.completed_at = datetime.now(UTC)
        db.commit()

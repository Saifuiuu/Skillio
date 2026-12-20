from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.Dtos.aggregation import AggregationSourceRequest
from app.models.aggregation import AggregatedJob, AggregatedJobSource, AggregationRun
from app.services.job_aggregation.adapters import (
    SourceFetchError,
    SourceFetchResult,
    SourceSelection,
    adapter_for,
)

logger = logging.getLogger(__name__)

PAKISTAN_TIME = timezone(timedelta(hours=5), name="PKT")


@dataclass(frozen=True)
class PersistedJobCounts:
    found: int
    new: int
    updated: int


def _pakistan_date() -> date:
    return datetime.now(PAKISTAN_TIME).date()


def _fingerprint(title: str, company: str, location: str, description: str) -> str:
    content = " ".join((title, company, location, description[:2000]))
    normalized = unicodedata.normalize("NFKD", content)
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    normalized = re.sub(r"\s+", " ", normalized.casefold()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _persist_source_jobs(
    db: Session,
    selection: SourceSelection,
    fetched: SourceFetchResult,
) -> int:
    return _persist_source_jobs_with_counts(db, selection, fetched).found


def _persist_source_jobs_with_counts(
    db: Session,
    selection: SourceSelection,
    fetched: SourceFetchResult,
) -> PersistedJobCounts:
    now = datetime.now(UTC)
    snapshot_date = _pakistan_date()
    seen_external_ids: set[str] = set()
    affected_job_ids: set[uuid.UUID] = set()
    new_count = 0
    updated_count = 0

    for record in fetched.jobs:
        seen_external_ids.add(record.external_id)
        source_row = db.scalar(
            select(AggregatedJobSource).where(
                AggregatedJobSource.provider == selection.provider,
                AggregatedJobSource.board == selection.board,
                AggregatedJobSource.external_id == record.external_id,
            )
        )
        new_source_row = source_row is None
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
                new_count += 1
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
        else:
            changed = any(
                getattr(job, field) != value
                for field, value in (
                    ("title", record.title),
                    ("company_name", record.company_name),
                    ("description", record.description),
                    ("location", record.location),
                    ("apply_url", record.apply_url),
                )
            )
            if not new_source_row and changed:
                job.title = record.title
                job.company_name = record.company_name
                job.description = record.description
                job.location = record.location
                job.apply_url = record.apply_url
                updated_count += 1
        job.last_seen_at = now
        job.status = "active"
        source_row.last_seen_at = now
        source_row.missed_runs = 0
        source_row.is_active = True
        affected_job_ids.add(job.id)

    if fetched.complete_snapshot:
        source_rows = db.scalars(
            select(AggregatedJobSource).where(
                AggregatedJobSource.provider == selection.provider,
                AggregatedJobSource.board == selection.board,
            )
        ).all()
        for source_row in source_rows:
            if source_row.last_snapshot_on == snapshot_date:
                continue
            if source_row.external_id not in seen_external_ids:
                source_row.missed_runs += 1
                if source_row.missed_runs >= 2:
                    source_row.is_active = False
                affected_job_ids.add(source_row.job_id)
            source_row.last_snapshot_on = snapshot_date

    # Flush pending source inserts/updates so the active_sources query below sees them
    # even when SessionLocal has autoflush=False.
    db.flush()

    for job_id in affected_job_ids:
        job = db.get(AggregatedJob, job_id)
        if job is None:
            continue
        active_sources = db.scalar(
            select(AggregatedJobSource.id)
            .where(
                AggregatedJobSource.job_id == job_id,
                AggregatedJobSource.is_active.is_(True),
            )
            .limit(1)
        )
        job.status = "active" if active_sources is not None else "inactive"

    db.flush()
    return PersistedJobCounts(
        found=len(fetched.jobs), new=new_count, updated=updated_count
    )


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
                    fetched = adapter_for(request.provider).fetch(client, selection)
                    if not fetched.jobs:
                        raise SourceFetchError("Adapter returned zero jobs")
                    count = _persist_source_jobs(db, selection, fetched)
                    db.commit()
                    imported_count += count
                    successes += 1
                    results.append(
                        {
                            "provider": selection.provider,
                            "board": selection.board,
                            "status": "succeeded",
                            "fetched": len(fetched.jobs),
                            "imported": count,
                            "snapshot_complete": fetched.complete_snapshot,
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

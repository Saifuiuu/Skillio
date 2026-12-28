from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.Dtos.aggregation import AggregationSourceRequest
from app.models.aggregation import (
    AggregationLock,
    AggregationRun,
    AggregationSourceRecord,
)
from app.services.job_aggregation.adapters import (
    NormalizedJob,
    RobotsDisallowed,
    SourceFetchError,
    SourceFetchResult,
    SourceSelection,
)
from app.services.job_aggregation.catalog import (
    _adapter_is_resolved,
    load_source_catalog,
    sync_source_catalog,
)
from app.services.job_aggregation.discovery import detect_ats_at_url
from app.services.job_aggregation.pipeline import (
    PAKISTAN_TIME,
    _persist_source_jobs_with_counts,
    run_aggregation,
)
from app.services.job_aggregation.source_adapters import fetch_configured_adapter

logger = logging.getLogger(__name__)
_GLOBAL_LOCK_NAME = "job-aggregation"
_LOCK_LEASE = timedelta(hours=6)
# 1. Explicit non-job or non-IT phrases that must NEVER be rescued by a weak IT word.
_NON_IT_OVERRIDE = re.compile(
    r"\b(video editor|videographer|data entry|childcare|front desk|receptionist|"
    r"office boy|janitor|cleaner|security guard|nurse|client partner|"
    r"electrical\s+engineer(?:s|ing)?|find your own role)\b|"
    r"future\s+sync\b.*\bcohort\b",
    re.IGNORECASE,
)

# 2. Strong IT / tech signals (checked after _NON_IT_OVERRIDE).
_STRONG_IT = re.compile(
    r"(?<!\w)(?:"
    r"software|developer|engineer|engineering|devops|devsecops|secops|aisecops|"
    r"site reliability|full[\s-]?stack|front[\s-]?end|back[\s-]?end|"
    r"android|flutter|react|angular|vue|next\.?js|node\.?js|django|fastapi|flask|"
    r"laravel|rails|spring boot|python|javascript|typescript|golang|java|elixir|"
    r"rust|ruby|kotlin|swift|php|sql|postgres(?:ql|sql)?|mysql|mongodb|redis|"
    r"kafka|docker|kubernetes|terraform|azure|aws|gcp|cloud|cyber|infosec|"
    r"information security|netsuite|salesforce|dynamics|sharepoint|kong|maui|"
    r"blazor|vb6|database|sysadmin|systems?\s+administrator|network|"
    r"it\s+(?:security|analyst|infrastructure|support|project|helpdesk)|"
    r"technical\s+(?:support|consultant|account|recruiter|content)|"
    r"application\s+support|helpdesk|embedded|firmware|automation|"
    r"tester|test\s+(?:manager|consultant)|solutions?\s+architect|"
    r"data\s+(?:scientist|engineer|analyst|architect|governance|consultant|intern)|"
    r"data\s+and\s+(?:connectors|ai)|business intelligence|product manager|"
    r"business analyst|delivery\s+(?:manager|director)|implementation\s+specialist|"
    r"scrum master|agile coach|machine learning|deep learning|agentic|"
    r"microsoft\s+365|ui\s*/\s*ux|ux\s*/\s*ui|platform\s+(?:consultant|engineer)|"
    r"ai\s*/\s*ml|gen\s*ai|llm|voip"
    r")(?!\w)|(?<![A-Za-z0-9_])(?:\.net|c\+\+|c#)(?![A-Za-z0-9_+#])",
    re.IGNORECASE,
)

# Short abbreviations matched case-sensitively with word boundaries so prose
# words like "it", "ai", "bi", "ml" never produce false positives.
_STRONG_IT_SHORT = re.compile(
    r"\b(?:IT|AI|BI|ML|NLP|QA|SQA|DBA|ERP|D365|SOC|GRC|SRE|UI|UX|M365|ROR|ETL|SaaS)\b"
)

# 3. Clear non-IT exclusions (checked only when no strong IT signal matched).
_NON_IT_EXCLUSION = re.compile(
    r"\b(sales|marketing|account executive|account manager|business development|"
    r"business developer|bd coordination|recruiter|recruitment|talent acquisition|"
    r"talent development|human resources|hr generalist|people operations|"
    r"accountant|accounting|finance|financial analyst|fp&a|ar/ap|billing|"
    r"revenue and pricing|payroll|audit|tax consultant|legal counsel|legal associate|"
    r"public relations|brand partnerships|brand ambassador|digital advertising|"
    r"ppc|seo specialist|social media|content creator|content writer|copywriter|"
    r"graphic designer|electrical|management trainee|resource allocation|"
    r"executive assistant|admin officer|office coordinator|operations specialist|"
    r"operations manager|supply chain|procurement|call center|"
    r"customer support representative|client experience|learning specialist|"
    r"driver|interior)\b",
    re.IGNORECASE,
)
_NON_IT_EXCLUSION_SHORT = re.compile(r"\bHR\b")


def _lock_is_available(
    db: Session, trigger: str, scheduled_for: datetime | None
) -> AggregationLock | None:
    db.execute(
        pg_insert(AggregationLock)
        .values(lock_name=_GLOBAL_LOCK_NAME)
        .on_conflict_do_nothing(index_elements=["lock_name"])
    )
    lock = db.scalar(
        select(AggregationLock)
        .where(AggregationLock.lock_name == _GLOBAL_LOCK_NAME)
        .with_for_update()
    )
    if lock is None:
        raise SQLAlchemyError("Could not acquire aggregation lock row")

    now = datetime.now(UTC)
    if lock.locked_until is not None and lock.locked_until > now:
        return None

    stale_before = now - _LOCK_LEASE
    active_runs = db.scalars(
        select(AggregationRun).where(
            AggregationRun.status.in_(("pending", "running")),
            or_(
                AggregationRun.started_at >= stale_before,
                (
                    AggregationRun.started_at.is_(None)
                    & (AggregationRun.created_at >= stale_before)
                ),
            ),
        )
    ).all()
    if active_runs:
        return None

    stale_runs = db.scalars(
        select(AggregationRun).where(
            AggregationRun.status.in_(("pending", "running")),
            or_(
                AggregationRun.started_at < stale_before,
                (
                    AggregationRun.started_at.is_(None)
                    & (AggregationRun.created_at < stale_before)
                ),
            ),
        )
    ).all()
    for stale_run in stale_runs:
        stale_run.status = "failed"
        stale_run.error = "Aggregation run expired without completing."
        stale_run.completed_at = now

    if trigger == "startup" and lock.last_startup_at is not None:
        cooldown = timedelta(
            minutes=max(0, settings.AGGREGATION_STARTUP_COOLDOWN_MINUTES)
        )
        if now - lock.last_startup_at < cooldown:
            return None
    if trigger == "scheduled" and scheduled_for is not None:
        existing = db.scalar(
            select(AggregationRun.id).where(
                AggregationRun.scheduled_for == scheduled_for
            )
        )
        if existing is not None:
            return None
    return lock


def _claim_run(
    db: Session,
    *,
    trigger: str,
    requested_sources: list[dict[str, Any]],
    scheduled_for: datetime | None = None,
) -> AggregationRun | None:
    lock = _lock_is_available(db, trigger, scheduled_for)
    if lock is None:
        db.rollback()
        return None

    now = datetime.now(UTC)
    run = AggregationRun(
        status="pending",
        trigger=trigger,
        requested_sources=requested_sources,
        source_results=[],
        scheduled_for=scheduled_for if trigger == "scheduled" else None,
    )
    lock.locked_until = now + _LOCK_LEASE
    if trigger == "startup":
        lock.last_startup_at = now
    db.add(run)
    try:
        db.commit()
        db.refresh(run)
    except IntegrityError:
        db.rollback()
        return None
    return run


def claim_manual_run(
    db: Session, sources: list[AggregationSourceRequest]
) -> AggregationRun | None:
    return _claim_run(
        db,
        trigger="manual",
        requested_sources=[source.model_dump(mode="json") for source in sources],
    )


def release_aggregation_lock() -> None:
    with SessionLocal() as db:
        lock = db.get(AggregationLock, _GLOBAL_LOCK_NAME)
        if lock is None:
            return
        lock.locked_until = None
        db.commit()


def run_manual_aggregation(
    run_id: uuid.UUID, sources: list[AggregationSourceRequest]
) -> None:
    try:
        run_aggregation(run_id, sources)
    finally:
        release_aggregation_lock()


def _resolved_adapter(detection: dict[str, Any]) -> dict[str, Any]:
    result = dict(detection)
    result.update({"needs_config": False, "auto_discovered": True})
    return result


def _apply_discoveries(
    source: AggregationSourceRecord,
    detections: list[dict[str, Any]],
) -> bool:
    adapters = [dict(adapter) for adapter in source.adapters]
    changed = False
    for detection in detections:
        adapter_type = detection.get("type")
        key_field = {
            "greenhouse": "board",
            "lever": "board",
            "ashby": "board",
            "smartrecruiters": "company",
            "workable": "account",
            "recruitee": "company",
            "jazzhr": "subdomain",
        }.get(str(adapter_type))
        value = detection.get(key_field) if key_field else None
        if not value:
            continue
        existing = next(
            (adapter for adapter in adapters if adapter.get("type") == adapter_type),
            None,
        )
        if existing is None:
            adapters.insert(0, _resolved_adapter(detection))
            changed = True
            continue
        if existing.get(key_field) is None or existing.get("needs_config"):
            existing.update(detection)
            existing["needs_config"] = False
            existing["auto_discovered"] = True
            changed = True
    if changed:
        source.adapters = adapters
        source.needs_config = not any(_adapter_is_resolved(adapter) for adapter in adapters)
        source.needs_attention = False
        source.attention_reason = None
    return changed


def _try_auto_resolve(
    db: Session,
    client: httpx.Client,
    source: AggregationSourceRecord,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    unresolved = source.needs_config or any(
        adapter.get("needs_config") or not _adapter_is_resolved(adapter)
        for adapter in source.adapters
    )
    if not unresolved:
        return [], []

    career_urls = source.config.get("career_urls") or []
    if not career_urls:
        career_urls = [
            adapter.get("listing_url")
            for adapter in source.adapters
            if adapter.get("listing_url")
        ]
    if isinstance(career_urls, str):
        career_urls = [career_urls]
    discoveries: list[dict[str, Any]] = []
    failures: list[str] = []
    diagnostics: list[dict[str, Any]] = []
    for url in career_urls:
        if not isinstance(url, str):
            continue
        request_started = time.monotonic()
        try:
            discoveries.extend(detect_ats_at_url(client, url))
        except RobotsDisallowed as exc:
            reason = str(exc)
            failures.append(reason)
            diagnostics.append(
                {
                    "adapter": "auto_resolve",
                    "status": "blocked_by_robots",
                    "reason": reason[:500],
                    "duration_ms": int((time.monotonic() - request_started) * 1000),
                }
            )
        except Exception as exc:
            reason = str(exc)
            failures.append(reason)
            logger.exception(
                "Could not auto-resolve aggregation source %s at %s",
                source.source_key,
                url,
            )
            diagnostics.append(
                {
                    "adapter": "auto_resolve",
                    "status": "failed",
                    "reason": reason[:500],
                    "duration_ms": int((time.monotonic() - request_started) * 1000),
                }
            )

    if discoveries and _apply_discoveries(source, discoveries):
        db.commit()
        logger.info(
            "Aggregation source %s auto-resolved adapters: %s",
            source.source_key,
            ", ".join(str(item.get("type")) for item in discoveries),
        )
    elif not failures:
        failures.append("Could not automatically detect a supported ATS on the careers page.")
        diagnostics.append(
            {
                "adapter": "auto_resolve",
                "status": "needs_attention",
                "reason": failures[-1],
                "duration_ms": 0,
            }
        )
    if failures:
        source.attention_reason = "; ".join(failures)[:1000]
        source.needs_attention = True
        db.commit()
    return discoveries, diagnostics


def _is_it_job(job: NormalizedJob) -> bool:
    """Keep confidently IT jobs and ambiguous roles; drop confidently non-IT jobs.

    Order:
    1. Explicit non-job / non-IT override phrase -> drop (even if weak IT words appear).
    2. Strong IT title signal (including safe case-sensitive short terms) -> keep.
    3. Clear non-IT term -> drop.
    4. Otherwise -> keep.
    """
    title = job.title
    if _NON_IT_OVERRIDE.search(title):
        return False
    if _STRONG_IT.search(title) or _STRONG_IT_SHORT.search(title):
        return True
    return not (
        _NON_IT_EXCLUSION.search(title) or _NON_IT_EXCLUSION_SHORT.search(title)
    )


def _with_source_identity(
    jobs: list[NormalizedJob], adapter_type: str, source_key: str
) -> list[NormalizedJob]:
    normalized: list[NormalizedJob] = []
    for job in jobs:
        normalized.append(
            job.model_copy(
                update={
                    "provider": adapter_type,
                    "board": source_key,
                    "external_id": f"{adapter_type}:{job.external_id}",
                }
            )
        )
    return normalized


def _save_discovered_adapter(
    db: Session, source: AggregationSourceRecord, config: dict[str, Any]
) -> None:
    discovered = dict(config)
    discovered["auto_discovered"] = True
    adapters = [dict(adapter) for adapter in source.adapters]
    adapters = [
        adapter
        for adapter in adapters
        if not (
            adapter.get("type") == "xhr_json"
            and (
                adapter.get("auto_discovered")
                or not _adapter_is_resolved(adapter)
            )
        )
    ]
    adapters.insert(0, discovered)
    source.adapters = adapters
    source.needs_config = any(
        adapter.get("needs_config") or not _adapter_is_resolved(adapter)
        for adapter in adapters
    )
    source.needs_attention = False
    source.attention_reason = None
    db.commit()


def _source_result_failure(
    source: AggregationSourceRecord,
    attempts: list[dict[str, Any]],
    reason: str,
    duration_ms: int,
    filtered_out_count: int | None = None,
) -> dict[str, Any]:
    blocked = any(attempt.get("status") == "blocked_by_robots" for attempt in attempts)
    source.consecutive_failures += 1
    if source.consecutive_failures >= 3:
        source.is_paused = True
    source.needs_attention = True
    source.attention_reason = reason[:1000]
    return {
        "source_id": source.source_key,
        "name": source.name,
        "status": "blocked_by_robots" if blocked else "needs_attention",
        "adapter_used": None,
        "adapters_failed": attempts,
        "jobs_found": 0,
        "jobs_new": 0,
        "jobs_updated": 0,
        "filtered_out_count": filtered_out_count,
        "duration_ms": duration_ms,
        "blocked_by_robots": blocked,
        "needs_attention": True,
        "is_paused": source.is_paused,
        "error": reason[:1000],
    }


def _ordered_adapter_chain(
    adapters: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    priority = {
        "greenhouse": 0,
        "lever": 0,
        "ashby": 0,
        "smartrecruiters": 0,
        "workable": 0,
        "recruitee": 0,
        "jazzhr": 1,
        "jsonld": 2,
        "html_list": 3,
        "xhr_json": 4,
        "playwright": 5,
    }
    return [
        adapter
        for _, adapter in sorted(
            enumerate(adapters),
            key=lambda item: (priority.get(str(item[1].get("type")), 6), item[0]),
        )
    ]


def _run_source(
    db: Session,
    client: httpx.Client,
    source: AggregationSourceRecord,
) -> dict[str, Any]:
    started = time.monotonic()
    if source.is_paused:
        return {
            "source_id": source.source_key,
            "name": source.name,
            "status": "paused",
            "adapter_used": None,
            "adapters_failed": [],
            "jobs_found": 0,
            "jobs_new": 0,
            "jobs_updated": 0,
            "duration_ms": 0,
            "blocked_by_robots": False,
            "needs_attention": source.needs_attention,
            "is_paused": True,
            "error": source.attention_reason,
        }
    if not source.enabled:
        return {
            "source_id": source.source_key,
            "name": source.name,
            "status": "disabled",
            "adapter_used": None,
            "adapters_failed": [],
            "jobs_found": 0,
            "jobs_new": 0,
            "jobs_updated": 0,
            "duration_ms": 0,
            "blocked_by_robots": False,
            "needs_attention": source.needs_attention,
            "is_paused": False,
            "error": None,
        }

    _, attempts = _try_auto_resolve(db, client, source)
    last_error = "No adapter returned any jobs"
    last_filtered_out: int | None = None
    source_key = source.source_key
    source_payload = {"name": source.name, **source.config}

    for adapter_config in _ordered_adapter_chain(source.adapters):
        adapter_type = str(adapter_config.get("type") or "unknown")
        adapter_started = time.monotonic()
        try:
            fetched = fetch_configured_adapter(
                client, source_payload, source_key, adapter_config
            )
            attempts.extend(
                {
                    "adapter": adapter_type,
                    "status": "blocked_by_robots",
                    "reason": warning[:500],
                    "duration_ms": 0,
                }
                for warning in fetched.warnings
                if warning.startswith("blocked_by_robots:")
            )
            accepted = [job for job in fetched.jobs if _is_it_job(job)]
            filtered_out_count = len(fetched.jobs) - len(accepted)
            if not accepted:
                if fetched.jobs:
                    last_filtered_out = filtered_out_count
                raise SourceFetchError(
                    "Adapter returned zero IT-domain jobs; trying the next adapter"
                )
            accepted = _with_source_identity(accepted, adapter_type, source_key)
            persisted = _persist_source_jobs_with_counts(
                db,
                SourceSelection(
                    provider="company_source",
                    board=source_key,
                    company_name=source.name,
                ),
                SourceFetchResult(
                    accepted,
                    fetched.complete_snapshot,
                    fetched.warnings,
                    fetched.discovered_config,
                ),
            )
            if fetched.discovered_config:
                _save_discovered_adapter(db, source, fetched.discovered_config)
            source.consecutive_failures = 0
            source.needs_attention = False
            source.attention_reason = None
            source.is_paused = False
            source.needs_config = any(
                adapter.get("needs_config")
                or not _adapter_is_resolved(adapter)
                for adapter in source.adapters
            )
            db.commit()
            duration_ms = int((time.monotonic() - started) * 1000)
            result = {
                "source_id": source_key,
                "name": source.name,
                "status": "succeeded",
                "adapter_used": adapter_type,
                "adapters_failed": attempts,
                "jobs_found": persisted.found,
                "jobs_new": persisted.new,
                "jobs_updated": persisted.updated,
                "filtered_out_count": filtered_out_count,
                "duration_ms": duration_ms,
                "blocked_by_robots": any(
                    attempt.get("status") == "blocked_by_robots"
                    for attempt in attempts
                ),
                "needs_attention": source.needs_attention,
                "is_paused": False,
                "warnings": fetched.warnings,
                "error": source.attention_reason,
            }
            logger.info(
                "Aggregation source=%s adapter=%s status=succeeded found=%d new=%d updated=%d duration_ms=%d errors=%d",
                source_key,
                adapter_type,
                persisted.found,
                persisted.new,
                persisted.updated,
                duration_ms,
                len(attempts) + len(fetched.warnings),
            )
            return result
        except RobotsDisallowed as exc:
            last_error = str(exc)
            attempts.append(
                {
                    "adapter": adapter_type,
                    "status": "blocked_by_robots",
                    "reason": last_error[:500],
                    "duration_ms": int((time.monotonic() - adapter_started) * 1000),
                }
            )
            db.rollback()
        except (SourceFetchError, httpx.HTTPError, ValueError, SQLAlchemyError) as exc:
            last_error = str(exc)
            attempts.append(
                {
                    "adapter": adapter_type,
                    "status": "failed",
                    "reason": last_error[:500],
                    "duration_ms": int((time.monotonic() - adapter_started) * 1000),
                }
            )
            db.rollback()
        except Exception as exc:
            last_error = f"Unexpected adapter error: {exc}"
            logger.exception(
                "Unexpected adapter failure for source %s using %s",
                source_key,
                adapter_type,
            )
            attempts.append(
                {
                    "adapter": adapter_type,
                    "status": "failed",
                    "reason": last_error[:500],
                    "duration_ms": int((time.monotonic() - adapter_started) * 1000),
                }
            )
            db.rollback()

    duration_ms = int((time.monotonic() - started) * 1000)
    result = _source_result_failure(
        source,
        attempts,
        last_error,
        duration_ms,
        filtered_out_count=last_filtered_out,
    )
    db.commit()
    logger.warning(
        "Aggregation source=%s status=%s duration_ms=%d errors=%d reason=%s",
        source_key,
        result["status"],
        duration_ms,
        len(attempts),
        last_error,
    )
    return result


def execute_configured_run(run_id: uuid.UUID, source_keys: list[str]) -> None:
    started = time.monotonic()
    total_found = 0
    results: list[dict[str, Any]] = []
    try:
        with SessionLocal() as db:
            run = db.get(AggregationRun, run_id)
            if run is None:
                logger.error("Aggregation run %s does not exist", run_id)
                return
            run.status = "running"
            run.started_at = datetime.now(UTC)
            db.commit()
            records = db.scalars(
                select(AggregationSourceRecord)
                .where(AggregationSourceRecord.source_key.in_(source_keys))
                .order_by(AggregationSourceRecord.name)
            ).all()
            with httpx.Client(
                timeout=httpx.Timeout(20.0, connect=5.0),
                follow_redirects=False,
                headers={"Accept": "application/json,text/html"},
            ) as client:
                for source in records:
                    try:
                        result = _run_source(db, client, source)
                    except (
                        SourceFetchError,
                        httpx.HTTPError,
                        ValueError,
                        SQLAlchemyError,
                    ) as exc:
                        db.rollback()
                        result = _source_result_failure(
                            source, [], str(exc), 0
                        )
                        db.commit()
                    except Exception as exc:
                        db.rollback()
                        logger.exception(
                            "Unexpected aggregation failure for source %s",
                            source.source_key,
                        )
                        result = _source_result_failure(
                            source, [], f"Unexpected source error: {exc}", 0
                        )
                        db.commit()
                    results.append(result)
                    total_found += int(result.get("jobs_found", 0))
                    run.source_results = list(results)
                    run.imported_count = total_found
                    db.commit()

            run.status = (
                "completed"
                if any(result.get("status") == "succeeded" for result in results)
                else "failed"
            )
            if run.status == "failed":
                run.error = "Every enabled source failed or needs attention."
            run.completed_at = datetime.now(UTC)
            db.commit()
            logger.info(
                "Aggregation run=%s trigger=%s status=%s sources=%d found=%d new=%d updated=%d duration_ms=%d errors=%d",
                run.id,
                run.trigger,
                run.status,
                len(results),
                total_found,
                sum(int(result.get("jobs_new", 0)) for result in results),
                sum(int(result.get("jobs_updated", 0)) for result in results),
                int((time.monotonic() - started) * 1000),
                sum(
                    len(result.get("adapters_failed", []))
                    + len(result.get("warnings", []))
                    for result in results
                ),
            )
    except SQLAlchemyError:
        logger.exception("Could not persist aggregation run %s results", run_id)
        raise
    finally:
        release_aggregation_lock()


def run_configured_aggregation(
    trigger: str, scheduled_for: datetime | None = None
) -> uuid.UUID | None:
    if trigger == "scheduled" and scheduled_for is None:
        scheduled_for = datetime.now(PAKISTAN_TIME).replace(
            minute=0, second=0, microsecond=0
        )
    catalog = load_source_catalog()
    with SessionLocal() as db:
        lock = _lock_is_available(db, trigger, scheduled_for)
        if lock is None:
            db.rollback()
            logger.info(
                "Skipped %s aggregation: another run or cooldown is active", trigger
            )
            return None
        records = sync_source_catalog(db, catalog)
        runnable = [
            source
            for source in records
            if source.enabled and not source.is_paused
        ]
        if not runnable:
            db.commit()
            logger.info("Skipped %s aggregation: no enabled source records", trigger)
            return None
        now = datetime.now(UTC)
        lock.locked_until = now + _LOCK_LEASE
        if trigger == "startup":
            lock.last_startup_at = now
        run = AggregationRun(
            status="pending",
            trigger=trigger,
            requested_sources=[
                {
                    "source_id": source.source_key,
                    "name": source.name,
                    "adapters": source.adapters,
                }
                for source in runnable
            ],
            source_results=[],
            scheduled_for=scheduled_for,
        )
        db.add(run)
        try:
            db.commit()
            db.refresh(run)
        except IntegrityError:
            db.rollback()
            logger.info(
                "Skipped %s aggregation: database claim already exists", trigger
            )
            return None
        run_id = run.id
        source_keys = [source.source_key for source in runnable]
    execute_configured_run(run_id, source_keys)
    return run_id

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, literal_column, select, text
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.database import get_db
from app.Dtos.admin_analytics import (
    AnalyticsOverviewOut,
    ApplicationsAnalyticsOut,
    CategoryCountOut,
    ScraperHealthOut,
    ScraperSourceHealthOut,
    SkillsAnalyticsOut,
    SkillsSource,
    SkillSupplyDemandOut,
)
from app.models.aggregation import (
    AggregatedJob,
    AggregatedJobSource,
    AggregationRun,
    AggregationSourceRecord,
)
from app.models.application import Application, ApplicationStatus
from app.models.job import Job, JobSource, JobStatus
from app.models.resume import ParseStatus, Resume, ResumeStatus
from app.models.user import Role, User, UserStatus
from app.services.matching import normalize_skill
from app.services.skill_extractor import extract_skills_from_text

router = APIRouter(prefix="/admin/analytics", tags=["admin analytics"])

require_admin = require_role("admin")

_UNCATEGORIZED = "Uncategorized"
_ALLOWED_DAYS = frozenset({7, 30, 90})
_RECENT_RUNS_LIMIT = 50


def _entry_error_count(entry: dict) -> int:
    failed_attempts = entry.get("adapters_failed")
    if isinstance(failed_attempts, list) and failed_attempts:
        return len(failed_attempts)
    if entry.get("status") in ("needs_attention", "blocked_by_robots"):
        return 1
    return 0


def _entry_filtered_out_count(entry: dict) -> int | None:
    value = entry.get("filtered_out_count")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _source_health_status(
    source: AggregationSourceRecord,
) -> Literal["healthy", "needs_attention", "needs_config", "disabled", "paused"]:
    if source.is_paused:
        return "paused"
    if not source.enabled:
        return "disabled"
    if source.needs_config:
        return "needs_config"
    if source.needs_attention:
        return "needs_attention"
    return "healthy"


@router.get("/overview", response_model=AnalyticsOverviewOut)
def get_analytics_overview(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> AnalyticsOverviewOut:
    """Aggregate platform overview counts (no user PII)."""
    users_by_role = {role.value: 0 for role in Role}
    for role, count in db.execute(
        select(User.role, func.count()).group_by(User.role)
    ).all():
        users_by_role[role.value] = int(count)

    users_by_status = {st.value: 0 for st in UserStatus}
    for st, count in db.execute(
        select(User.status, func.count()).group_by(User.status)
    ).all():
        users_by_status[st.value] = int(count)

    jobs_by_status = {st.value: 0 for st in JobStatus}
    for st, count in db.execute(
        select(Job.status, func.count()).group_by(Job.status)
    ).all():
        jobs_by_status[st.value] = int(count)

    total_applications = db.scalar(select(func.count()).select_from(Application)) or 0
    active_resumes = (
        db.scalar(
            select(func.count())
            .select_from(Resume)
            .where(Resume.status == ResumeStatus.active)
        )
        or 0
    )

    return AnalyticsOverviewOut(
        total_users=sum(users_by_role.values()),
        users_by_role=users_by_role,
        users_by_status=users_by_status,
        total_platform_jobs=sum(jobs_by_status.values()),
        jobs_by_status=jobs_by_status,
        total_applications=int(total_applications),
        active_resumes=int(active_resumes),
    )


@router.get("/applications", response_model=ApplicationsAnalyticsOut)
def get_applications_analytics(
    days: int | None = Query(None),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> ApplicationsAnalyticsOut:
    """Application demand counts by current status and job category."""
    if days is not None and days not in _ALLOWED_DAYS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "days must be one of 7, 30, or 90",
        )
    filters = []
    if days is not None:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        filters.append(Application.created_at >= cutoff)

    by_status = {st.value: 0 for st in ApplicationStatus}
    status_stmt = select(Application.status, func.count()).group_by(Application.status)
    if filters:
        status_stmt = status_stmt.where(*filters)
    for st, count in db.execute(status_stmt).all():
        by_status[st.value] = int(count)

    category_stmt = (
        select(Job.category, func.count(Application.id))
        .select_from(Application)
        .outerjoin(Job, Job.id == Application.job_id)
        .group_by(Job.category)
    )
    if filters:
        category_stmt = category_stmt.where(*filters)

    category_totals: dict[str, int] = defaultdict(int)
    for category, count in db.execute(category_stmt).all():
        label = category.value if category is not None else _UNCATEGORIZED
        category_totals[label] += int(count)

    by_category = [
        CategoryCountOut(category=label, count=count)
        for label, count in sorted(
            category_totals.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]

    return ApplicationsAnalyticsOut(
        days=days,
        total_applications=sum(by_status.values()),
        by_status=by_status,
        by_category=by_category,
    )


@router.get("/skills", response_model=SkillsAnalyticsOut)
def get_skills_analytics(
    limit: int = Query(15, ge=1, le=50),
    source: SkillsSource = Query("platform"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> SkillsAnalyticsOut:
    """Skill supply vs demand gap.

    Supply always comes from active candidates' non-archived, parsed CVs.
    Demand source:
    - platform: open platform jobs (`jobs.skills`), unchanged behaviour.
    - scraped: active `aggregated_jobs` (title + description keyword match).
    - all: platform + scraped, defensively excluding any `jobs` row marked
      `source='scraped'` whose normalized `apply_url` already exists in active
      `aggregated_jobs`.

    Ordered deterministically by max(supply, demand) DESC, demand DESC, skill ASC.
    """
    supply_by_skill: dict[str, set[uuid.UUID]] = defaultdict(set)
    resume_rows = db.execute(
        select(Resume.candidate_id, Resume.parsed_data)
        .join(User, User.id == Resume.candidate_id)
        .where(
            User.role == Role.candidate,
            User.status == UserStatus.active,
            Resume.status == ResumeStatus.active,
            Resume.parse_status == ParseStatus.ok,
        )
    ).all()
    for candidate_id, parsed_data in resume_rows:
        if not isinstance(parsed_data, dict):
            continue
        raw_skills = parsed_data.get("skills")
        if not isinstance(raw_skills, list):
            continue
        for skill in raw_skills:
            if not isinstance(skill, str):
                continue
            norm = normalize_skill(skill)
            if norm:
                supply_by_skill[norm].add(candidate_id)

    demand_by_skill: dict[str, set[str]] = defaultdict(set)
    active_scraped_urls: set[str] = set()

    if source in ("scraped", "all"):
        # Query aggregated_jobs directly (not joined to aggregated_job_sources)
        # so each active job is counted once per skill even with multiple sources.
        agg_rows = db.execute(
            select(
                AggregatedJob.id,
                AggregatedJob.title,
                AggregatedJob.description,
                AggregatedJob.apply_url,
            ).where(AggregatedJob.status == "active")
        ).all()
        for agg_id, title, description, apply_url in agg_rows:
            if source == "all" and isinstance(apply_url, str) and apply_url.strip():
                active_scraped_urls.add(apply_url.strip().rstrip("/").lower())
            job_key = f"scraped:{agg_id}"
            for norm in extract_skills_from_text(title, description):
                demand_by_skill[norm].add(job_key)

    if source in ("platform", "all"):
        job_rows = db.execute(
            select(Job.id, Job.skills, Job.source, Job.apply_url).where(
                Job.status == JobStatus.active
            )
        ).all()
        for job_id, skills, job_source, apply_url in job_rows:
            if (
                source == "all"
                and job_source == JobSource.scraped
                and isinstance(apply_url, str)
                and apply_url.strip().rstrip("/").lower() in active_scraped_urls
            ):
                continue
            if not skills:
                continue
            job_key = f"platform:{job_id}"
            for skill in skills:
                if not isinstance(skill, str):
                    continue
                norm = normalize_skill(skill)
                if norm:
                    demand_by_skill[norm].add(job_key)

    all_skills = set(supply_by_skill.keys()) | set(demand_by_skill.keys())
    ranked: list[SkillSupplyDemandOut] = []
    for skill in all_skills:
        supply = len(supply_by_skill.get(skill, ()))
        demand = len(demand_by_skill.get(skill, ()))
        ranked.append(
            SkillSupplyDemandOut(
                skill=skill,
                supply=supply,
                demand=demand,
                gap=demand - supply,
            )
        )

    ranked.sort(
        key=lambda item: (-max(item.supply, item.demand), -item.demand, item.skill)
    )

    return SkillsAnalyticsOut(
        source=source,
        limit=limit,
        total_skills=len(ranked),
        items=ranked[:limit],
    )


@router.get("/scraper-health", response_model=ScraperHealthOut)
def get_scraper_health(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> ScraperHealthOut:
    """Per-source aggregation health from stored catalog, job, and run records.

    Fields not persisted by the current schema (filtered_out_count) are returned
    as null and listed in missing_fields.
    """
    sources = db.scalars(
        select(AggregationSourceRecord).order_by(
            AggregationSourceRecord.name,
            AggregationSourceRecord.source_key,
        )
    ).all()

    job_counts: dict[str, int] = {}
    if sources:
        source_keys = [s.source_key for s in sources]
        for board, count in db.execute(
            select(
                AggregatedJobSource.board,
                func.count(func.distinct(AggregatedJobSource.job_id)),
            )
            .join(AggregatedJob, AggregatedJob.id == AggregatedJobSource.job_id)
            .where(
                AggregatedJobSource.provider == "company_source",
                AggregatedJobSource.board.in_(source_keys),
                AggregatedJobSource.is_active.is_(True),
                AggregatedJob.status == "active",
            )
            .group_by(AggregatedJobSource.board)
        ).all():
            job_counts[board] = int(count)

    last_success: dict[str, datetime] = {}
    error_counts: dict[str, int] = {}
    filtered_out_counts: dict[str, int | None] = {}
    if sources:
        source_key_set = set(source_keys)
        run_ts_expr = func.coalesce(
            AggregationRun.completed_at, AggregationRun.created_at
        )
        recent_runs = db.execute(
            select(
                AggregationRun.source_results,
                AggregationRun.completed_at,
                AggregationRun.created_at,
            )
            .order_by(run_ts_expr.desc(), AggregationRun.created_at.desc())
            .limit(_RECENT_RUNS_LIMIT)
        ).all()
        for source_results, completed_at, created_at in recent_runs:
            if not isinstance(source_results, list):
                continue
            run_ts = completed_at or created_at
            for entry in source_results:
                if not isinstance(entry, dict):
                    continue
                source_id = entry.get("source_id")
                if (
                    not isinstance(source_id, str)
                    or source_id not in source_key_set
                ):
                    continue
                # Only count errors and filtered-out jobs from the most recent run for this source.
                if source_id not in error_counts:
                    error_counts[source_id] = _entry_error_count(entry)
                if source_id not in filtered_out_counts:
                    filtered_out_counts[source_id] = _entry_filtered_out_count(entry)
                if (
                    source_id not in last_success
                    and entry.get("status") == "succeeded"
                    and run_ts is not None
                ):
                    last_success[source_id] = run_ts

        # Fallback query for sources whose last successful run is older than the window.
        missing_success_keys = [k for k in source_keys if k not in last_success]
        if missing_success_keys:
            safe_results = case(
                (
                    func.jsonb_typeof(AggregationRun.source_results) == "array",
                    AggregationRun.source_results,
                ),
                else_=text("'[]'::jsonb"),
            )
            elem = func.jsonb_array_elements(safe_results).alias("elem")
            source_id_col = literal_column("elem->>'source_id'")
            for source_id, max_ts in db.execute(
                select(source_id_col, func.max(run_ts_expr))
                .select_from(AggregationRun, elem)
                .where(
                    text("elem->>'status' = 'succeeded'"),
                    source_id_col.in_(missing_success_keys),
                )
                .group_by(source_id_col)
            ).all():
                if isinstance(source_id, str) and max_ts is not None:
                    last_success[source_id] = max_ts

    items = [
        ScraperSourceHealthOut(
            source_key=source.source_key,
            name=source.name,
            status=_source_health_status(source),
            enabled=source.enabled,
            is_paused=source.is_paused,
            needs_config=source.needs_config,
            needs_attention=source.needs_attention,
            attention_reason=source.attention_reason,
            consecutive_failures=source.consecutive_failures,
            last_successful_run_at=last_success.get(source.source_key),
            job_count=job_counts.get(source.source_key, 0),
            error_count=error_counts.get(source.source_key, 0),
            filtered_out_count=filtered_out_counts.get(source.source_key),
        )
        for source in sources
    ]

    missing_fields = (
        ["filtered_out_count"]
        if any(item.filtered_out_count is None for item in items)
        else []
    )

    return ScraperHealthOut(
        total_sources=len(items),
        missing_fields=missing_fields,
        sources=items,
    )

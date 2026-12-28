import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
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
    SkillSupplyDemandOut,
)
from app.models.aggregation import (
    AggregatedJob,
    AggregatedJobSource,
    AggregationRun,
    AggregationSourceRecord,
)
from app.models.application import Application, ApplicationStatus
from app.models.job import Job, JobStatus
from app.models.resume import ParseStatus, Resume, ResumeStatus
from app.models.user import Role, User, UserStatus
from app.services.matching import normalize_skill

router = APIRouter(prefix="/admin/analytics", tags=["admin analytics"])

require_admin = require_role("admin")

_UNCATEGORIZED = "Uncategorized"
_ALLOWED_DAYS = frozenset({7, 30, 90})
_SCRAPER_MISSING_FIELDS = ["filtered_out_count"]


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
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> SkillsAnalyticsOut:
    """Skill supply vs demand gap using platform jobs and parsed active candidate CVs.

    Ordered deterministically by demand DESC, supply DESC, skill ASC.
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

    demand_by_skill: dict[str, set[uuid.UUID]] = defaultdict(set)
    job_rows = db.execute(
        select(Job.id, Job.skills).where(Job.status == JobStatus.active)
    ).all()
    for job_id, skills in job_rows:
        if not skills:
            continue
        for skill in skills:
            if not isinstance(skill, str):
                continue
            norm = normalize_skill(skill)
            if norm:
                demand_by_skill[norm].add(job_id)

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

    ranked.sort(key=lambda item: (-item.demand, -item.supply, item.skill))

    return SkillsAnalyticsOut(
        source="platform",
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
    error_counts: dict[str, int] = defaultdict(int)
    if sources:
        runs = db.execute(
            select(
                AggregationRun.source_results,
                AggregationRun.completed_at,
                AggregationRun.created_at,
            )
        ).all()
        for source_results, completed_at, created_at in runs:
            if not isinstance(source_results, list):
                continue
            run_ts = completed_at or created_at
            for entry in source_results:
                if not isinstance(entry, dict):
                    continue
                source_id = entry.get("source_id")
                if not isinstance(source_id, str) or not source_id:
                    continue
                if entry.get("status") == "succeeded" and run_ts is not None:
                    prev = last_success.get(source_id)
                    if prev is None or run_ts > prev:
                        last_success[source_id] = run_ts
                failed_attempts = entry.get("adapters_failed")
                if isinstance(failed_attempts, list) and failed_attempts:
                    error_counts[source_id] += len(failed_attempts)
                elif entry.get("status") in ("needs_attention", "blocked_by_robots"):
                    error_counts[source_id] += 1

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
            filtered_out_count=None,
        )
        for source in sources
    ]

    return ScraperHealthOut(
        total_sources=len(items),
        missing_fields=list(_SCRAPER_MISSING_FIELDS),
        sources=items,
    )

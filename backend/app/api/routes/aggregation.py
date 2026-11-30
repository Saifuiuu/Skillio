import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.core.database import get_db
from app.Dtos.aggregation import (
    AggregatedJobOut,
    AggregationRunOut,
    AggregationRunRequest,
    AggregationSchedulerStatusOut,
    PaginatedAggregatedJobsOut,
)
from app.models.aggregation import (
    AggregatedJob,
    AggregationRun,
    AggregationSourceRecord,
)
from app.models.user import User
from app.core.config import settings
from app.services.job_aggregation.engine import (
    claim_manual_run,
    run_manual_aggregation,
)
from app.services.job_aggregation.scheduler import next_scheduled_run

router = APIRouter(tags=["job aggregation"])
require_admin = require_role("admin")


@router.post(
    "/admin/jobs/aggregate",
    response_model=AggregationRunOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_aggregation(
    data: AggregationRunRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    run = claim_manual_run(db, data.sources)
    if run is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An aggregation is already running or the startup cooldown is active.",
        )
    background_tasks.add_task(run_manual_aggregation, run.id, data.sources)
    return run


@router.get("/aggregated-jobs", response_model=PaginatedAggregatedJobsOut)
def list_aggregated_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    q: str | None = Query(None, max_length=200),
    location: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
):
    filters = [AggregatedJob.status == "active"]
    if q and q.strip():
        term = f"%{q.strip()}%"
        filters.append(
            AggregatedJob.title.ilike(term)
            | AggregatedJob.company_name.ilike(term)
            | AggregatedJob.description.ilike(term)
        )
    if location and location.strip():
        filters.append(AggregatedJob.location.ilike(f"%{location.strip()}%"))

    total = db.scalar(
        select(func.count()).select_from(AggregatedJob).where(*filters)
    ) or 0
    items = db.scalars(
        select(AggregatedJob)
        .where(*filters)
        .order_by(AggregatedJob.last_seen_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedAggregatedJobsOut(
        items=list(items), total=total, page=page, page_size=page_size
    )


# ---- Static routes PEHLE ----

@router.get("/admin/jobs/aggregate/runs", response_model=list[AggregationRunOut])
def list_aggregation_runs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    return list(
        db.scalars(
            select(AggregationRun)
            .order_by(AggregationRun.created_at.desc())
            .limit(limit)
        ).all()
    )


@router.get(
    "/admin/jobs/aggregate/scheduler",
    response_model=AggregationSchedulerStatusOut,
)
def get_aggregation_scheduler_status(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    sources = db.scalars(
        select(AggregationSourceRecord).order_by(AggregationSourceRecord.name)
    ).all()
    return AggregationSchedulerStatusOut(
        scheduler_enabled=settings.AGGREGATION_SCHEDULER_ENABLED,
        run_on_startup=settings.AGGREGATION_RUN_ON_STARTUP,
        startup_cooldown_minutes=settings.AGGREGATION_STARTUP_COOLDOWN_MINUTES,
        next_scheduled_at=next_scheduled_run(),
        sources=[
            {
                "source_id": source.source_key,
                "name": source.name,
                "enabled": source.enabled,
                "needs_attention": source.needs_attention,
                "attention_reason": source.attention_reason,
                "consecutive_failures": source.consecutive_failures,
                "is_paused": source.is_paused,
            }
            for source in sources
        ],
    )


# ---- Dynamic route SAB SE AAKHIR mein ----

@router.get("/admin/jobs/aggregate/{run_id}", response_model=AggregationRunOut)
def get_aggregation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    run = db.get(AggregationRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aggregation run not found")
    return run
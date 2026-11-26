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
    PaginatedAggregatedJobsOut,
)
from app.models.aggregation import AggregatedJob, AggregationRun
from app.models.user import User
from app.services.job_aggregation.pipeline import run_aggregation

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
    run = AggregationRun(
        requested_sources=[source.model_dump() for source in data.sources],
        source_results=[],
        status="pending",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(run_aggregation, run.id, data.sources)
    return run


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

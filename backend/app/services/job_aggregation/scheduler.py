from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError

from app.services.job_aggregation.engine import run_configured_aggregation

logger = logging.getLogger(__name__)
PAKISTAN_TIME = ZoneInfo("Asia/Karachi")
_scheduler = None


def run_startup_aggregation() -> None:
    try:
        run_configured_aggregation("startup")
    except (SQLAlchemyError, ValueError):
        logger.exception("Startup job aggregation could not be completed")


def run_scheduled_aggregation(hour: int) -> None:
    scheduled_for = datetime.now(PAKISTAN_TIME).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    try:
        run_configured_aggregation("scheduled", scheduled_for)
    except (SQLAlchemyError, ValueError):
        logger.exception(
            "Scheduled job aggregation for %02d:00 PKT could not be completed",
            hour,
        )


def start_aggregation_scheduler() -> bool:
    global _scheduler
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        logger.exception("APScheduler is unavailable; scheduled aggregation was not started")
        return False

    if _scheduler is not None and _scheduler.running:
        return True

    _scheduler = AsyncIOScheduler(timezone=PAKISTAN_TIME)
    for hour in (1, 7, 13, 21):
        _scheduler.add_job(
            run_scheduled_aggregation,
            CronTrigger(hour=hour, minute=0, timezone=PAKISTAN_TIME),
            args=[hour],
            id=f"company-job-aggregation-{hour:02d}",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
            replace_existing=True,
        )
    _scheduler.start()
    logger.info(
        "Job aggregation scheduled for 01:00, 07:00, 13:00 and 21:00 Asia/Karachi"
    )
    return True


def stop_aggregation_scheduler() -> None:
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)


def next_scheduled_run() -> datetime | None:
    if _scheduler is None or not _scheduler.running:
        return None
    next_runs = [
        job.next_run_time
        for job in _scheduler.get_jobs()
        if job.next_run_time is not None
    ]
    return min(next_runs) if next_runs else None

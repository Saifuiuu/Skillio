from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError

from app.services.job_aggregation.engine import run_configured_aggregation

logger = logging.getLogger(__name__)
PAKISTAN_TIME = ZoneInfo("Asia/Karachi")
_scheduler = None


def run_scheduled_aggregation() -> None:
    try:
        run_configured_aggregation("scheduled")
    except (SQLAlchemyError, ValueError):
        logger.exception("Scheduled job aggregation could not be completed")


def start_aggregation_scheduler() -> bool:
    global _scheduler
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        logger.exception(
            "APScheduler is unavailable; the 21:00 PKT aggregation job was not started"
        )
        return False

    if _scheduler is not None and _scheduler.running:
        return True

    _scheduler = AsyncIOScheduler(timezone=PAKISTAN_TIME)
    _scheduler.add_job(
        run_scheduled_aggregation,
        CronTrigger(hour=21, minute=0, timezone=PAKISTAN_TIME),
        id="daily-company-job-aggregation",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Daily job aggregation scheduled for 21:00 Asia/Karachi")
    return True


def stop_aggregation_scheduler() -> None:
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)


def next_scheduled_run() -> datetime | None:
    if _scheduler is None or not _scheduler.running:
        return None
    job = _scheduler.get_job("daily-company-job-aggregation")
    return job.next_run_time if job is not None else None

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes import (
    admin,
    aggregation,
    applications,
    auth,
    jobs,
    matching,
    profiles,
    resumes,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.services.job_aggregation.engine import run_configured_aggregation
from app.services.job_aggregation.scheduler import (
    start_aggregation_scheduler,
    stop_aggregation_scheduler,
)

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    startup_task: asyncio.Task | None = None
    if not settings.TEST_DATABASE_URL:
        if settings.AGGREGATION_SCHEDULER_ENABLED:
            start_aggregation_scheduler()
        if settings.AGGREGATION_RUN_ON_STARTUP:
            startup_task = asyncio.create_task(
                asyncio.to_thread(run_configured_aggregation, "startup")
            )

    try:
        yield
    finally:
        stop_aggregation_scheduler()
        if startup_task is not None and not startup_task.done():
            startup_task.cancel()
            with suppress(asyncio.CancelledError):
                await startup_task


app = FastAPI(title="Skillio API", version="0.1.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(jobs.router)
app.include_router(resumes.router)
app.include_router(applications.router)
app.include_router(matching.router)
app.include_router(profiles.router)
app.include_router(aggregation.router)


@app.get("/")
def root():
    return {"message": "Skillio api is running "}


@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"database": "connected"}
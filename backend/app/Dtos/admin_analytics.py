from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class AnalyticsOverviewOut(BaseModel):
    total_users: int
    users_by_role: dict[str, int]
    users_by_status: dict[str, int]
    total_platform_jobs: int
    jobs_by_status: dict[str, int]
    total_applications: int
    active_resumes: int


class CategoryCountOut(BaseModel):
    category: str
    count: int


class ApplicationsAnalyticsOut(BaseModel):
    days: int | None
    total_applications: int
    by_status: dict[str, int]
    by_category: list[CategoryCountOut]


class SkillSupplyDemandOut(BaseModel):
    skill: str
    supply: int
    demand: int
    gap: int


SkillsSource = Literal["platform", "all", "scraped"]


class SkillsAnalyticsOut(BaseModel):
    source: SkillsSource = "platform"
    limit: int
    total_skills: int
    items: list[SkillSupplyDemandOut]


class ScraperSourceHealthOut(BaseModel):
    source_key: str
    name: str
    status: Literal[
        "healthy", "needs_attention", "needs_config", "disabled", "paused"
    ]
    enabled: bool
    is_paused: bool
    needs_config: bool
    needs_attention: bool
    attention_reason: str | None
    consecutive_failures: int
    last_successful_run_at: datetime | None
    job_count: int
    error_count: int
    filtered_out_count: int | None = None


class ScraperHealthOut(BaseModel):
    total_sources: int
    missing_fields: list[str]
    sources: list[ScraperSourceHealthOut]

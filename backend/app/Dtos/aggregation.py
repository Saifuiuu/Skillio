import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AggregationAdapterType = Literal[
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "workable",
    "recruitee",
    "jazzhr",
    "jsonld",
    "html_list",
    "xhr_json",
    "paged_json_post",
    "playwright",
]


class SourceAdapterConfig(BaseModel):
    type: AggregationAdapterType
    needs_config: bool = False

    model_config = ConfigDict(extra="allow")


class CompanySourceConfig(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    enabled: bool
    adapters: list[SourceAdapterConfig] = Field(min_length=1, max_length=10)
    needs_config: bool = False
    auto_enable_on_resolve: bool = False

    model_config = ConfigDict(extra="allow")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return value.strip()


class SourceCatalog(BaseModel):
    sources: list[CompanySourceConfig] = Field(max_length=30)


class AggregationSourceRequest(BaseModel):
    provider: Literal[
        "greenhouse",
        "lever",
        "ashby",
        "smartrecruiters",
        "workable",
        "recruitee",
    ]
    board: str = Field(min_length=1, max_length=100)
    company_name: str = Field(min_length=1, max_length=200)

    @field_validator("board")
    @classmethod
    def clean_board(cls, value: str) -> str:
        value = value.strip()
        if not value.isascii() or not all(
            char.isalnum() or char in "_-" for char in value
        ):
            raise ValueError("Board must contain only letters, numbers, _ or -")
        return value

    @field_validator("company_name")
    @classmethod
    def clean_company(cls, value: str) -> str:
        return value.strip()


class AggregationRunRequest(BaseModel):
    sources: list[AggregationSourceRequest] = Field(min_length=1, max_length=10)


class AggregationRunOut(BaseModel):
    id: uuid.UUID
    status: str
    trigger: str
    requested_sources: list[dict]
    source_results: list[dict]
    imported_count: int
    error: str | None
    scheduled_for: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AggregationSourceStatusOut(BaseModel):
    source_id: str
    name: str
    enabled: bool
    needs_attention: bool
    attention_reason: str | None
    consecutive_failures: int
    is_paused: bool


class AggregationSchedulerStatusOut(BaseModel):
    scheduler_enabled: bool
    run_on_startup: bool
    startup_cooldown_minutes: int
    next_scheduled_at: datetime | None
    sources: list[AggregationSourceStatusOut]


class AggregatedJobOut(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    description: str
    location: str
    apply_url: str
    last_seen_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedAggregatedJobsOut(BaseModel):
    items: list[AggregatedJobOut]
    total: int
    page: int
    page_size: int

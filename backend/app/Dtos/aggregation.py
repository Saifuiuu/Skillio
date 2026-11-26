import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AggregationSourceRequest(BaseModel):
    provider: Literal["greenhouse", "lever"]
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
    requested_sources: list[dict]
    source_results: list[dict]
    imported_count: int
    error: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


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

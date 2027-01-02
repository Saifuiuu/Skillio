import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.application import ApplicationStatus
from app.models.job import JobStatus, JobType, WorkMode


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class ApplicationCreate(BaseModel):
    job_id: uuid.UUID
    resume_id: uuid.UUID
    cover_note: str | None = Field(default=None, max_length=1000)

    @field_validator("cover_note")
    @classmethod
    def strip_cover_note(cls, v: str | None) -> str | None:
        return _clean_optional_text(v)


class WithdrawRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=200)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str | None) -> str | None:
        return _clean_optional_text(v)


class ApplicationStatusUpdate(str, enum.Enum):
    """Statuses an employer is allowed to set; applied/withdrawn are not allowed."""

    under_review = "under_review"
    shortlisted = "shortlisted"
    interview = "interview"
    selected = "selected"
    rejected = "rejected"


class StatusUpdate(BaseModel):
    status: ApplicationStatusUpdate
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def strip_note(cls, v: str | None) -> str | None:
        return _clean_optional_text(v)


class ApplicationOut(BaseModel):
    """Candidate-facing view — flattened job summary, no storage/internal fields."""

    id: uuid.UUID
    job_id: uuid.UUID
    job_title: str
    company_name: str
    location: str
    job_type: JobType
    work_mode: WorkMode
    job_status: JobStatus
    resume_id: uuid.UUID
    resume_title: str
    status: ApplicationStatus
    cover_note: str | None = None
    withdraw_reason: str | None = None
    employer_note: str | None = None
    status_seen_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    status_updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApplicationEmployerOut(BaseModel):
    """Employer-facing view — includes candidate identity and the applied resume."""

    id: uuid.UUID
    job_id: uuid.UUID
    candidate_id: uuid.UUID
    candidate_full_name: str | None = None
    candidate_email: str
    resume_id: uuid.UUID
    resume_title: str
    status: ApplicationStatus
    cover_note: str | None = None
    withdraw_reason: str | None = None
    employer_note: str | None = None
    created_at: datetime
    updated_at: datetime
    status_updated_at: datetime
    match_score: int | None = None
    match_skills_missing: list[str] | None = None

    model_config = ConfigDict(from_attributes=True)


def _to_employer_out(
    application: Any,
    candidate: Any,
    resume: Any,
    score: int | None = None,
    missing: list[str] | None = None,
) -> ApplicationEmployerOut:
    return ApplicationEmployerOut(
        id=application.id,
        job_id=application.job_id,
        candidate_id=candidate.id,
        candidate_full_name=candidate.full_name,
        candidate_email=candidate.email,
        resume_id=application.resume_id,
        resume_title=resume.title,
        status=application.status,
        cover_note=application.cover_note,
        withdraw_reason=application.withdraw_reason,
        employer_note=application.employer_note,
        created_at=application.created_at,
        updated_at=application.updated_at,
        status_updated_at=application.status_updated_at,
        match_score=score,
        match_skills_missing=missing,
    )


to_employer_out = _to_employer_out


class PaginatedApplicationsOut(BaseModel):
    items: list[ApplicationOut]
    total: int
    page: int
    page_size: int


class PaginatedEmployerApplicationsOut(BaseModel):
    items: list[ApplicationEmployerOut]
    total: int
    page: int
    page_size: int

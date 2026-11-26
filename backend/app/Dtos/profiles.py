import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _validate_http_url(value: str | None) -> str | None:
    cleaned = _clean_optional_text(value)
    if cleaned is None:
        return None
    from urllib.parse import urlparse

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return cleaned


class CandidateProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=80)
    headline: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=4000)
    skills: list[str] = Field(default_factory=list, max_length=50)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("headline", "phone", "location", "summary")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            skill = value.strip()
            normalized = skill.casefold()
            if skill and normalized not in seen:
                cleaned.append(skill[:80])
                seen.add(normalized)
        if len(cleaned) > 50:
            raise ValueError("At most 50 skills are allowed")
        return cleaned

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class CandidateProfileOut(BaseModel):
    user_id: uuid.UUID
    full_name: str | None = None
    email: str
    headline: str | None = None
    phone: str | None = None
    location: str | None = None
    summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None

    model_config = ConfigDict(from_attributes=True)


class EmployerProfileUpdate(BaseModel):
    company_name: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=120)
    company_size: str | None = Field(default=None, max_length=60)
    location: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    linkedin_url: str | None = Field(default=None, max_length=500)

    @field_validator("company_name", "industry", "company_size", "location", "description")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @field_validator("website", "linkedin_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class EmployerProfileOut(BaseModel):
    user_id: uuid.UUID
    company_name: str | None = None
    website: str | None = None
    industry: str | None = None
    company_size: str | None = None
    location: str | None = None
    description: str | None = None
    linkedin_url: str | None = None

    model_config = ConfigDict(from_attributes=True)

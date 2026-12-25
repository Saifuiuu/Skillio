import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.utils.name_validator import validate_full_name


class _EmailModel(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        v = v.strip().lower()
        if len(v) > 255:
            raise ValueError("Email is too long")
        return v


def _validate_password(v: str) -> str:
    if len(v.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes")
    if not re.search(r"[A-Z]", v):
        raise ValueError("Password must include at least one uppercase letter")
    if not re.search(r"[a-z]", v):
        raise ValueError("Password must include at least one lowercase letter")
    if not re.search(r"\d", v):
        raise ValueError("Password must include at least one number")
    if not re.search(r"[^A-Za-z0-9]", v):
        raise ValueError("Password must include at least one symbol")
    return v


class RegisterRequest(_EmailModel):
    password: str = Field(min_length=8, max_length=72)
    role: Literal["candidate", "employer", "interviewer"]
    full_name: str

    @field_validator("password")
    @classmethod
    def fits_bcrypt_limit(cls, v: str) -> str:
        return _validate_password(v)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str) -> str:
        try:
            return validate_full_name(v)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


class LoginRequest(_EmailModel):
    password: str


class ForgotPasswordRequest(_EmailModel):
    pass


class ResendVerificationRequest(_EmailModel):
    pass


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    # min 8 characters; max 72 chars + byte check for bcrypt's 72-byte limit
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def fits_bcrypt_limit(cls, v: str) -> str:
        return _validate_password(v)


class SetPasswordRequest(BaseModel):
    # Reuses the exact same platform password policy (8-72 chars, <=72 UTF-8 bytes).
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def fits_bcrypt_limit(cls, v: str) -> str:
        return _validate_password(v)


class GoogleCompleteRequest(BaseModel):
    role: Literal["candidate", "employer", "interviewer"]
    full_name: str | None = None

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            return validate_full_name(v)
        except ValueError:
            return None  # caller will fall back to token name


class UpdateMeRequest(BaseModel):
    full_name: str

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str) -> str:
        try:
            return validate_full_name(v)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

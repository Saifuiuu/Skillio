"""Single-use, SHA-256-hashed database tokens for password reset and password setup."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.auth import AuthToken

TOKEN_TYPE_PASSWORD_RESET = "password_reset"
TOKEN_TYPE_PASSWORD_SETUP = "password_setup"


def hash_auth_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def invalidate_user_tokens(
    db: Session,
    *,
    user_id: uuid.UUID,
    token_type: str,
    now: datetime | None = None,
) -> None:
    ts = now or datetime.now(UTC)
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user_id,
            AuthToken.token_type == token_type,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=ts)
    )


def issue_auth_token(
    db: Session,
    *,
    user_id: uuid.UUID,
    token_type: str,
    expires_minutes: int,
    invalidate_existing: bool = True,
) -> tuple[AuthToken, str]:
    now = datetime.now(UTC)
    if invalidate_existing:
        invalidate_user_tokens(db, user_id=user_id, token_type=token_type, now=now)

    raw_token = secrets.token_urlsafe(32)
    record = AuthToken(
        user_id=user_id,
        token_type=token_type,
        token_hash=hash_auth_token(raw_token),
        expires_at=now + timedelta(minutes=expires_minutes),
    )
    db.add(record)
    db.flush()
    return record, raw_token


def peek_valid_auth_token(
    db: Session,
    *,
    raw_token: str,
    token_type: str,
) -> AuthToken | None:
    if not raw_token or len(raw_token) < 16:
        return None
    now = datetime.now(UTC)
    token_hash = hash_auth_token(raw_token)
    return db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == token_hash,
            AuthToken.token_type == token_type,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
    )


def consume_auth_token(
    db: Session,
    *,
    raw_token: str,
    token_type: str,
    invalidate_other: bool = True,
) -> AuthToken | None:
    """Atomically mark a valid token as used. Returns None if invalid/expired/reused."""
    if not raw_token or len(raw_token) < 16:
        return None
    now = datetime.now(UTC)
    token_hash = hash_auth_token(raw_token)

    result = db.execute(
        update(AuthToken)
        .where(
            AuthToken.token_hash == token_hash,
            AuthToken.token_type == token_type,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(AuthToken.id)
    )
    consumed_id = result.scalar_one_or_none()
    if consumed_id is None:
        return None

    record = db.get(AuthToken, consumed_id)
    if record is not None and invalidate_other:
        invalidate_user_tokens(
            db, user_id=record.user_id, token_type=token_type, now=now
        )
    return record

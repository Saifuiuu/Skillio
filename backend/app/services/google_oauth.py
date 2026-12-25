"""Google OAuth ID token validation and identity verification helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
_VALID_GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})


class GoogleIdentityError(Exception):
    """Raised when Google ID token or userinfo claims fail verification."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    name: str


def _is_verified_claim(value: object) -> bool:
    if value is True:
        return True
    return isinstance(value, str) and value.strip().lower() == "true"


def verify_google_id_token(
    client: httpx.Client,
    id_token: str,
    *,
    expected_client_id: str,
    now_ts: int | None = None,
) -> GoogleIdentity:
    """Validate a Google ID token via Google's tokeninfo endpoint plus local claim checks.

    Validates:
    - Cryptographic signature & issuer trust (enforced by Google's tokeninfo endpoint over TLS)
    - `iss` in Google's allowed issuers
    - `aud` matches GOOGLE_CLIENT_ID
    - `exp` is in the future
    - `email_verified` is strictly true
    - Non-empty `sub` and `email`
    """
    if not id_token or not isinstance(id_token, str):
        raise GoogleIdentityError("google_exchange", "Missing Google ID token")

    try:
        res = client.get(GOOGLE_TOKENINFO_URL, params={"id_token": id_token})
        res.raise_for_status()
        claims = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleIdentityError("google_exchange", "Could not verify Google ID token") from exc

    if not isinstance(claims, dict):
        raise GoogleIdentityError("google_exchange", "Invalid Google ID token response")

    iss = str(claims.get("iss") or "").strip()
    if iss not in _VALID_GOOGLE_ISSUERS:
        raise GoogleIdentityError("google_exchange", "Invalid Google token issuer")

    aud = str(claims.get("aud") or "").strip()
    if expected_client_id and aud != expected_client_id:
        raise GoogleIdentityError("google_exchange", "Invalid Google token audience")

    raw_exp = claims.get("exp")
    try:
        exp = int(raw_exp)
    except (TypeError, ValueError) as exc:
        raise GoogleIdentityError("google_exchange", "Missing Google token expiry") from exc
    current_ts = now_ts if now_ts is not None else int(datetime.now(UTC).timestamp())
    if exp <= current_ts:
        raise GoogleIdentityError("google_exchange", "Google ID token has expired")

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    verified = _is_verified_claim(claims.get("email_verified"))

    if not email or not sub or not verified:
        raise GoogleIdentityError("google_email", "Google did not provide a verified email")

    return GoogleIdentity(
        sub=sub,
        email=email,
        email_verified=True,
        name=str(claims.get("name") or "").strip(),
    )


def verify_google_userinfo(info: dict) -> GoogleIdentity:
    """Validate Google userinfo payload claims."""
    if not isinstance(info, dict):
        raise GoogleIdentityError("google_exchange", "Invalid Google userinfo response")

    sub = str(info.get("sub") or "").strip()
    email = str(info.get("email") or "").strip().lower()
    verified = _is_verified_claim(info.get("email_verified"))

    if not email or not sub or not verified:
        raise GoogleIdentityError("google_email", "Google did not provide a verified email")

    return GoogleIdentity(
        sub=sub,
        email=email,
        email_verified=True,
        name=str(info.get("name") or "").strip(),
    )

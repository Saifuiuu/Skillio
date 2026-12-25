"""Comprehensive tests for Google OAuth linking, password setup, and reset flows."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import httpx
import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.email import _redact_tokens, send_email
from app.core.rate_limit import limiter
from app.core.security import (
    create_email_verification_token,
    hash_password,
    verify_password,
)
from app.models.application import Application, ApplicationStatus
from app.models.auth import AuthToken, UserAuthProvider
from app.models.job import Job, JobCategory, JobSource, JobStatus, JobType, WorkMode
from app.models.profiles import CandidateProfile
from app.models.resume import ExtractionStatus, ParseStatus, Resume, ResumeStatus
from app.models.user import Role, User, UserStatus
from app.services.auth_tokens import (
    TOKEN_TYPE_PASSWORD_RESET,
    TOKEN_TYPE_PASSWORD_SETUP,
    hash_auth_token,
    issue_auth_token,
)
from app.services.google_oauth import GoogleIdentityError, verify_google_id_token

_TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


def _register(
    client,
    email: str,
    password: str = "Password1!",
    role: str = "candidate",
    full_name: str = "Test Candidate",
):
    return client.post(
        "/auth/register",
        json={"email": email, "password": password, "role": role, "full_name": full_name},
    )


def _login(client, email: str, password: str = "Password1!"):
    return client.post("/auth/login", json={"email": email, "password": password})


def _mock_google_id_token_client(
    *,
    email: str,
    sub: str = "google-sub-123",
    name: str = "Google User",
    email_verified: bool | str = True,
    iss: str = "https://accounts.google.com",
    aud: str | None = None,
    exp_offset: int = 3600,
    tokeninfo_status: int = 200,
):
    mock_token = MagicMock()
    mock_token.raise_for_status = MagicMock()
    mock_token.json.return_value = {"access_token": "g-access", "id_token": "signed-id-token"}

    mock_info = MagicMock()
    if tokeninfo_status >= 400:
        mock_info.raise_for_status.side_effect = httpx.HTTPStatusError(
            "bad token",
            request=httpx.Request("GET", "https://oauth2.googleapis.com/tokeninfo"),
            response=httpx.Response(tokeninfo_status),
        )
    else:
        mock_info.raise_for_status = MagicMock()
        mock_info.json.return_value = {
            "iss": iss,
            "aud": settings.GOOGLE_CLIENT_ID if aud is None else aud,
            "sub": sub,
            "email": email,
            "email_verified": email_verified,
            "name": name,
            "exp": str(int(datetime.now(UTC).timestamp()) + exp_offset),
        }

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = mock_token
    mock_client.get.return_value = mock_info
    return mock_client


def _run_google_callback(client, mock_client):
    state = "oauth-state-enhancements-32chars!!"
    client.cookies.set("oauth_state", state)
    with patch("app.api.routes.auth.httpx.Client", return_value=mock_client):
        return client.get(
            "/auth/google/callback",
            params={"code": "fake-code", "state": state},
            follow_redirects=False,
        )


def _create_job(db_session) -> Job:
    emp = User(
        email="emp-auth-test@example.com",
        password_hash=hash_password("Password1!"),
        role=Role.employer,
        status=UserStatus.active,
        auth_provider="local",
        email_verified=True,
        full_name="Employer User",
    )
    db_session.add(emp)
    db_session.flush()
    job = Job(
        employer_id=emp.id,
        title="Backend Engineer",
        company_name="Acme Corp",
        description="Build APIs",
        location="Lahore",
        job_type=JobType.full_time,
        work_mode=WorkMode.hybrid,
        category=JobCategory.backend,
        experience_min_years=1,
        experience_max_years=3,
        currency="PKR",
        skills=["Python", "FastAPI"],
        source=JobSource.employer_posted,
        status=JobStatus.active,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


def _create_resume(db_session, candidate: User, title: str = "My CV") -> Resume:
    resume = Resume(
        candidate_id=candidate.id,
        title=title,
        original_filename="cv.pdf",
        stored_filename="stored-cv.pdf",
        content_type="application/pdf",
        file_size_bytes=128,
        extraction_status=ExtractionStatus.ok,
        parse_status=ParseStatus.not_parsed,
        status=ResumeStatus.active,
    )
    db_session.add(resume)
    db_session.commit()
    db_session.refresh(resume)
    return resume


# --- Google ID token validation unit tests ---


def test_google_id_token_rejects_bad_issuer():
    mock_res = MagicMock()
    mock_res.raise_for_status = MagicMock()
    mock_res.json.return_value = {
        "iss": "https://evil.example.com",
        "aud": "client-123",
        "sub": "s1",
        "email": "u@example.com",
        "email_verified": True,
        "exp": str(int(datetime.now(UTC).timestamp()) + 600),
    }
    mock_client = MagicMock()
    mock_client.get.return_value = mock_res
    with pytest.raises(GoogleIdentityError):
        verify_google_id_token(mock_client, "tok", expected_client_id="client-123")


def test_google_id_token_rejects_wrong_audience():
    mock_res = MagicMock()
    mock_res.raise_for_status = MagicMock()
    mock_res.json.return_value = {
        "iss": "https://accounts.google.com",
        "aud": "wrong-client",
        "sub": "s1",
        "email": "u@example.com",
        "email_verified": True,
        "exp": str(int(datetime.now(UTC).timestamp()) + 600),
    }
    mock_client = MagicMock()
    mock_client.get.return_value = mock_res
    with pytest.raises(GoogleIdentityError):
        verify_google_id_token(mock_client, "tok", expected_client_id="client-123")


def test_google_id_token_rejects_expired():
    mock_res = MagicMock()
    mock_res.raise_for_status = MagicMock()
    mock_res.json.return_value = {
        "iss": "https://accounts.google.com",
        "aud": "client-123",
        "sub": "s1",
        "email": "u@example.com",
        "email_verified": True,
        "exp": str(int(datetime.now(UTC).timestamp()) - 10),
    }
    mock_client = MagicMock()
    mock_client.get.return_value = mock_res
    with pytest.raises(GoogleIdentityError):
        verify_google_id_token(mock_client, "tok", expected_client_id="client-123")


def test_google_id_token_rejects_unverified_email():
    mock_res = MagicMock()
    mock_res.raise_for_status = MagicMock()
    mock_res.json.return_value = {
        "iss": "https://accounts.google.com",
        "aud": "client-123",
        "sub": "s1",
        "email": "u@example.com",
        "email_verified": False,
        "exp": str(int(datetime.now(UTC).timestamp()) + 600),
    }
    mock_client = MagicMock()
    mock_client.get.return_value = mock_res
    with pytest.raises(GoogleIdentityError) as exc_info:
        verify_google_id_token(mock_client, "tok", expected_client_id="client-123")
    assert exc_info.value.code == "google_email"


def test_google_callback_rejects_invalid_signature_and_unverified_email(client):
    bad_sig = _mock_google_id_token_client(email="a@example.com", tokeninfo_status=400)
    r1 = _run_google_callback(client, bad_sig)
    assert r1.status_code == 302
    assert "error=google_exchange" in r1.headers.get("location", "")

    unverified = _mock_google_id_token_client(email="a@example.com", email_verified=False)
    r2 = _run_google_callback(client, unverified)
    assert r2.status_code == 302
    assert "error=google_email" in r2.headers.get("location", "")


# --- Situation 1: Unverified local + Google claim + Set Password ---


def test_unverified_local_claimed_by_google_full_flow(client, db_session):
    email = "claim-me@example.com"
    old_pw = "Oldpassword1!"
    new_pw = "Newsecurepw1!"

    assert _register(client, email, password=old_pw).status_code == 201
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    original_id = user.id

    # Create profile & CV while still unverified
    profile = CandidateProfile(user_id=user.id, headline="Backend Dev", location="Karachi")
    db_session.add(profile)
    db_session.commit()
    resume = _create_resume(db_session, user, title="Original CV")

    # Log in with old password to capture an existing session refresh token
    assert _login(client, email, old_pw).status_code == 204
    old_refresh = client.cookies.get("refresh_token")
    assert old_refresh

    # Google signs in with same verified email
    cb = _run_google_callback(
        client,
        _mock_google_id_token_client(email=email, sub="sub-claim-1", name="Real Owner"),
    )
    assert cb.status_code == 302
    assert cb.headers.get("location", "").endswith("/set-password")
    setup_cookie = cb.cookies.get("password_setup")
    assert setup_cookie
    assert not cb.cookies.get("access_token")
    assert not cb.cookies.get("refresh_token")

    # Old session must be invalid immediately
    client.cookies.clear()
    client.cookies.set("refresh_token", old_refresh)
    assert client.post("/auth/refresh").status_code == 401

    # Old password must no longer work
    assert _login(client, email, old_pw).status_code in (400, 401)

    # DB state: password cleared, google linked, email verified, token stored hashed
    db_session.refresh(user)
    assert user.id == original_id
    assert user.password_hash is None
    assert user.email_verified is True
    token_row = db_session.scalar(
        select(AuthToken).where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == TOKEN_TYPE_PASSWORD_SETUP,
        )
    )
    assert token_row is not None
    assert token_row.token_hash == hash_auth_token(setup_cookie)
    assert token_row.token_hash != setup_cookie

    # Pending check exposes no email or token
    client.cookies.clear()
    client.cookies.set("password_setup", setup_cookie)
    pending = client.get("/auth/set-password/pending")
    assert pending.status_code == 200
    assert pending.json()["pending"] is True
    assert email not in pending.text
    assert setup_cookie not in pending.text

    # Weak / over-72-byte passwords rejected
    assert client.post("/auth/set-password", json={"password": ""}).status_code == 422
    assert client.post("/auth/set-password", json={"password": "short"}).status_code == 422
    assert client.post("/auth/set-password", json={"password": "x" * 73}).status_code == 422

    # Valid password setup succeeds & issues full session
    setup_res = client.post("/auth/set-password", json={"password": new_pw})
    assert setup_res.status_code == 200
    assert setup_res.json()["id"] == str(original_id)
    assert setup_res.json()["email_verified"] is True
    assert setup_res.json()["has_password"] is True
    assert setup_res.cookies.get("access_token")
    assert setup_res.cookies.get("refresh_token")

    # Reusing setup token must fail
    client.cookies.set("password_setup", setup_cookie)
    assert client.post("/auth/set-password", json={"password": "Anotherpw1!"}).status_code == 400

    # Password hashed with bcrypt; Google identity preserved; CV & profile intact
    db_session.refresh(user)
    assert user.password_hash is not None
    assert user.password_hash != new_pw
    assert verify_password(new_pw, user.password_hash) is True
    providers = set(
        db_session.scalars(
            select(UserAuthProvider.provider).where(UserAuthProvider.user_id == user.id)
        ).all()
    )
    assert providers == {"google", "local"}
    assert db_session.get(Resume, resume.id) is not None
    assert db_session.get(CandidateProfile, user.id).headline == "Backend Dev"

    # Both Email/Password AND Google login work afterward; repeat Google skips /set-password
    client.cookies.clear()
    assert _login(client, email, new_pw).status_code == 204
    client.cookies.clear()
    repeat_cb = _run_google_callback(
        client,
        _mock_google_id_token_client(email=email, sub="sub-claim-1", name="Real Owner"),
    )
    assert repeat_cb.status_code == 302
    assert "/dashboard" in repeat_cb.headers.get("location", "")
    assert repeat_cb.cookies.get("access_token")


def test_set_password_unauthorized_and_expired_rejected(client, db_session):
    client.cookies.clear()
    assert client.get("/auth/set-password/pending").status_code == 401
    assert client.post("/auth/set-password", json={"password": "Validpass1!"}).status_code == 401

    assert _register(client, "expired-setup@example.com").status_code == 201
    user = db_session.scalar(select(User).where(User.email == "expired-setup@example.com"))
    assert user is not None
    row, raw = issue_auth_token(
        db_session,
        user_id=user.id,
        token_type=TOKEN_TYPE_PASSWORD_SETUP,
        expires_minutes=15,
    )
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()

    client.cookies.set("password_setup", raw)
    assert client.get("/auth/set-password/pending").status_code == 400
    assert client.post("/auth/set-password", json={"password": "Validpass1!"}).status_code == 400


def test_set_password_rate_limit_429(client, enable_rate_limiting):
    limit = settings.RATE_LIMIT_RESET_PASSWORD_PER_MINUTE
    for _ in range(limit):
        client.cookies.clear()
        assert client.post("/auth/set-password", json={"password": "Validpass1!"}).status_code == 401
    client.cookies.clear()
    blocked = client.post("/auth/set-password", json={"password": "Validpass1!"})
    assert blocked.status_code == 429
    limiter.reset()


# --- Situations 2, 3, 4, 5: Collision & Linking ---


def test_verified_local_plus_google_keeps_both_login_methods(client, db_session):
    email = "verified-local@example.com"
    pw = "Password1!"
    assert _register(client, email, password=pw).status_code == 201
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    verify_tok = create_email_verification_token(user.id, user.email)
    assert client.post("/auth/verify-email", json={"token": verify_tok}).status_code == 204

    cb = _run_google_callback(
        client,
        _mock_google_id_token_client(email=email, sub="sub-verified-local"),
    )
    assert cb.status_code == 302
    assert "/dashboard" in cb.headers.get("location", "")
    assert cb.cookies.get("access_token")

    client.cookies.clear()
    assert _login(client, email, pw).status_code == 204
    providers = set(
        db_session.scalars(
            select(UserAuthProvider.provider).where(UserAuthProvider.user_id == user.id)
        ).all()
    )
    assert providers == {"local", "google"}


def test_existing_google_account_rejects_duplicate_local_register(client, db_session):
    email = "google-first@example.com"
    cb = _run_google_callback(client, _mock_google_id_token_client(email=email, sub="sub-gf"))
    client.cookies.set("google_signup", cb.cookies.get("google_signup"))
    assert client.post("/auth/google/complete", json={"role": "candidate"}).status_code == 201

    dup = _register(client, email, password="Password1!")
    assert dup.status_code == 409
    assert db_session.scalar(select(func.count()).select_from(User).where(User.email == email)) == 1


def test_conflicting_google_sub_rejected_situations_4_and_5(client, db_session):
    # Create user A linked to sub-A and user B linked to sub-B
    u1_cb = _run_google_callback(
        client, _mock_google_id_token_client(email="a-coll@example.com", sub="sub-A")
    )
    client.cookies.set("google_signup", u1_cb.cookies.get("google_signup"))
    assert client.post("/auth/google/complete", json={"role": "candidate"}).status_code == 201

    client.cookies.clear()
    u2_cb = _run_google_callback(
        client, _mock_google_id_token_client(email="b-coll@example.com", sub="sub-B")
    )
    client.cookies.set("google_signup", u2_cb.cookies.get("google_signup"))
    assert client.post("/auth/google/complete", json={"role": "candidate"}).status_code == 201

    # Situation 4: sub-A tries signing in with user B's email
    client.cookies.clear()
    r4 = _run_google_callback(
        client, _mock_google_id_token_client(email="b-coll@example.com", sub="sub-A")
    )
    assert r4.status_code == 302
    assert "error=google_conflict" in r4.headers.get("location", "")

    # Situation 5: different Google sub-C tries signing in with user A's email
    client.cookies.clear()
    r5 = _run_google_callback(
        client, _mock_google_id_token_client(email="a-coll@example.com", sub="sub-C")
    )
    assert r5.status_code == 302
    assert "error=google_conflict" in r5.headers.get("location", "")


def test_duplicate_google_sub_on_complete_rejected_409(client, db_session):
    cb1 = _run_google_callback(
        client, _mock_google_id_token_client(email="first-sub@example.com", sub="sub-dup")
    )
    client.cookies.set("google_signup", cb1.cookies.get("google_signup"))
    assert client.post("/auth/google/complete", json={"role": "candidate"}).status_code == 201

    from app.core.security import create_google_signup_token

    forged_new_email = create_google_signup_token(
        google_sub="sub-dup",
        email="second-sub@example.com",
        name="Dup Sub",
        email_verified=True,
    )
    client.cookies.set("google_signup", forged_new_email)
    res = client.post("/auth/google/complete", json={"role": "candidate"})
    assert res.status_code == 409


# --- Forgot Password & Reset Password (including Google-only) ---


def test_google_only_forgot_and_reset_enables_password_and_preserves_google(client, db_session):
    email = "g-only-reset@example.com"
    cb = _run_google_callback(
        client, _mock_google_id_token_client(email=email, sub="sub-g-reset")
    )
    client.cookies.set("google_signup", cb.cookies.get("google_signup"))
    created = client.post("/auth/google/complete", json={"role": "candidate"})
    assert created.status_code == 201
    assert created.json()["has_password"] is False

    # Request Forgot Password -> must send a real setup/reset link
    with patch("app.api.routes.auth._safe_send_email") as mock_send:
        req = client.post("/auth/forgot-password", json={"email": email})
        assert req.status_code == 204
        assert mock_send.call_count == 1
        body = mock_send.call_args.kwargs["body"]
        assert "/reset-password?token=" in body
        match = _TOKEN_RE.search(body)
        assert match is not None
        raw_token = match.group(1)

    # DB must store SHA-256 hash, never raw token
    stored = db_session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_auth_token(raw_token))
    )
    assert stored is not None
    assert stored.token_hash != raw_token

    # Reset sets platform password and preserves Google link
    reset = client.post("/auth/reset-password", json={"token": raw_token, "password": "Newpassword1!"})
    assert reset.status_code == 204

    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    assert user.email_verified is True
    assert user.auth_provider == "google"
    providers = set(
        db_session.scalars(
            select(UserAuthProvider.provider).where(UserAuthProvider.user_id == user.id)
        ).all()
    )
    assert providers == {"google", "local"}

    # Password login works AND Google login still works
    client.cookies.clear()
    assert _login(client, email, "Newpassword1!").status_code == 204
    client.cookies.clear()
    cb2 = _run_google_callback(
        client, _mock_google_id_token_client(email=email, sub="sub-g-reset")
    )
    assert cb2.status_code == 302
    assert "/dashboard" in cb2.headers.get("location", "")
    assert cb2.cookies.get("access_token")


def test_forgot_password_invalidates_previous_token_and_handles_email_failure(client, db_session):
    email = "multi-reset@example.com"
    assert _register(client, email).status_code == 201

    with patch("app.api.routes.auth._safe_send_email") as mock_send:
        assert client.post("/auth/forgot-password", json={"email": email}).status_code == 204
        tok1 = _TOKEN_RE.search(mock_send.call_args.kwargs["body"]).group(1)
        assert client.post("/auth/forgot-password", json={"email": email}).status_code == 204
        tok2 = _TOKEN_RE.search(mock_send.call_args.kwargs["body"]).group(1)

    assert tok1 != tok2
    # Old token invalidated by newer request
    assert (
        client.post("/auth/reset-password", json={"token": tok1, "password": "Newpassword1!"}).status_code
        == 400
    )
    # New token works once
    assert (
        client.post("/auth/reset-password", json={"token": tok2, "password": "Newpassword1!"}).status_code
        == 204
    )
    assert (
        client.post("/auth/reset-password", json={"token": tok2, "password": "Newpassword2!"}).status_code
        == 400
    )

    # Email delivery failure does not break generic 204 response
    with patch("app.api.routes.auth.send_email", side_effect=RuntimeError("SMTP down")):
        res = client.post("/auth/forgot-password", json={"email": email})
        assert res.status_code == 204


def test_reset_password_rejects_expired_and_weak(client, db_session):
    email = "reset-val@example.com"
    assert _register(client, email).status_code == 201
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    row, raw = issue_auth_token(
        db_session,
        user_id=user.id,
        token_type=TOKEN_TYPE_PASSWORD_RESET,
        expires_minutes=15,
    )
    assert (
        client.post("/auth/reset-password", json={"token": raw, "password": "short"}).status_code
        == 422
    )
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()
    assert (
        client.post("/auth/reset-password", json={"token": raw, "password": "Validpassword1!"}).status_code
        == 400
    )


def test_email_logger_redacts_tokens(caplog, monkeypatch):
    raw_tok = "super-secret-reset-token-123456"
    assert raw_tok not in _redact_tokens(f"http://localhost:3000/reset-password?token={raw_tok}")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    with caplog.at_level(logging.WARNING, logger="app.core.email"):
        send_email(
            to="dev@example.com",
            subject="Reset",
            body=f"Link: http://localhost:3000/reset-password?token={raw_tok}",
        )
    assert raw_tok not in caplog.text
    assert "[REDACTED]" in caplog.text


# --- Recruitment Workflow Business Rules ---


def test_recruitment_workflow_email_verification_enforced(client, db_session):
    job = _create_job(db_session)
    email = "workflow-cand@example.com"
    assert _register(client, email, password="Password1!").status_code == 201
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None

    # Unverified candidate CAN upload CV
    assert _login(client, email, "Password1!").status_code == 204
    upload = client.post(
        "/resumes",
        data={"title": "Unverified CV"},
        files={"file": ("cv.pdf", b"%PDF-1.4\n%fake\n", "application/pdf")},
    )
    assert upload.status_code == 201
    resume_id = upload.json()["id"]

    # Unverified candidate CANNOT apply (backend 403)
    blocked = client.post(
        "/applications",
        json={"job_id": str(job.id), "resume_id": resume_id},
    )
    assert blocked.status_code == 403

    # Google claims unverified account -> requires password setup -> preserves CV
    cb = _run_google_callback(
        client, _mock_google_id_token_client(email=email, sub="sub-workflow")
    )
    assert cb.headers.get("location", "").endswith("/set-password")
    client.cookies.clear()
    client.cookies.set("password_setup", cb.cookies.get("password_setup"))
    setup = client.post("/auth/set-password", json={"password": "Newpassword1!"})
    assert setup.status_code == 200

    # After Google verification + password setup, candidate CAN apply
    applied = client.post(
        "/applications",
        json={"job_id": str(job.id), "resume_id": resume_id},
    )
    assert applied.status_code == 201
    app_id = applied.json()["id"]

    # Password reset preserves existing applications and Google login
    _, reset_tok = issue_auth_token(
        db_session,
        user_id=user.id,
        token_type=TOKEN_TYPE_PASSWORD_RESET,
        expires_minutes=15,
    )
    db_session.commit()
    assert (
        client.post("/auth/reset-password", json={"token": reset_tok, "password": "Finalpassword1!"}).status_code
        == 204
    )
    persisted = db_session.get(Application, uuid.UUID(app_id))
    assert persisted is not None
    assert persisted.status == ApplicationStatus.applied


@pytest.mark.parametrize(
    "weak_password",
    [
        "password1!",   # missing uppercase
        "PASSWORD1!",   # missing lowercase
        "Password!!",   # missing number
        "Password12",   # missing symbol
        "Pw1!",         # shorter than 8 chars
    ],
)
def test_password_policy_requires_all_character_classes(client, weak_password):
    res = client.post(
        "/auth/register",
        json={
            "email": "policy-check@example.com",
            "password": weak_password,
            "role": "candidate",
            "full_name": "Policy User",
        },
    )
    assert res.status_code == 422

    reset_res = client.post(
        "/auth/reset-password",
        json={"token": "some-invalid-token-1234", "password": weak_password},
    )
    assert reset_res.status_code == 422

    setup_res = client.post(
        "/auth/set-password",
        json={"password": weak_password},
    )
    assert setup_res.status_code == 422

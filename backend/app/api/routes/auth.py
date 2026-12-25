import logging
import secrets
import uuid
from urllib.parse import urlencode

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.email import (
    build_email_verification_email,
    build_google_password_setup_email,
    build_password_reset_email,
    send_email,
)
from app.core.rate_limit import (
    forgot_password_limit,
    google_complete_limit,
    google_pending_limit,
    limiter,
    login_limit,
    register_limit,
    resend_verification_limit,
    reset_password_limit,
    set_password_limit,
    set_password_pending_limit,
    update_me_limit,
)
from app.core.security import (
    TokenError,
    create_access_token,
    create_email_verification_token,
    create_google_signup_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_version_ok,
    verify_password,
)
from app.Dtos.auth import (
    ForgotPasswordRequest,
    GoogleCompleteRequest,
    LoginRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SetPasswordRequest,
    UpdateMeRequest,
    VerifyEmailRequest,
)
from app.Dtos.user import UserOut
from app.models.auth import UserAuthProvider
from app.models.user import Role, User, UserStatus
from app.services.auth_tokens import (
    TOKEN_TYPE_PASSWORD_RESET,
    TOKEN_TYPE_PASSWORD_SETUP,
    consume_auth_token,
    issue_auth_token,
    peek_valid_auth_token,
)
from app.services.google_oauth import (
    GoogleIdentityError,
    verify_google_id_token,
    verify_google_userinfo,
)
from app.utils.name_validator import validate_full_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_SECURE = settings.COOKIE_SECURE
ACCESS_MAX_AGE = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
REFRESH_MAX_AGE = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
OAUTH_STATE_COOKIE = "oauth_state"
GOOGLE_SIGNUP_COOKIE = "google_signup"
PASSWORD_SETUP_COOKIE = "password_setup"
GOOGLE_SIGNUP_MAX_AGE = settings.GOOGLE_SIGNUP_EXPIRE_MINUTES * 60
PASSWORD_SETUP_MAX_AGE = settings.PASSWORD_SETUP_EXPIRE_MINUTES * 60
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _get_auth_provider(
    db: Session, user_id: uuid.UUID, provider: str
) -> UserAuthProvider | None:
    return db.scalar(
        select(UserAuthProvider).where(
            UserAuthProvider.user_id == user_id,
            UserAuthProvider.provider == provider,
        )
    )


def _has_google_identity(db: Session, user: User) -> bool:
    if user.auth_provider == "google":
        return True
    return _get_auth_provider(db, user.id, "google") is not None


def _ensure_auth_provider(
    db: Session,
    *,
    user_id: uuid.UUID,
    provider: str,
    provider_user_id: str | None,
) -> UserAuthProvider:
    existing = _get_auth_provider(db, user_id, provider)
    if existing is not None:
        if existing.provider_user_id is None and provider_user_id is not None:
            existing.provider_user_id = provider_user_id
        return existing
    link = UserAuthProvider(
        user_id=user_id,
        provider=provider,
        provider_user_id=provider_user_id,
    )
    db.add(link)
    return link


def _set_auth_cookies(response: Response, *, access_token: str, refresh_token: str) -> None:
    common = {
        "httponly": True,
        "secure": COOKIE_SECURE,
        "samesite": "lax",
        "path": "/",
    }
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=ACCESS_MAX_AGE,
        **common,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=REFRESH_MAX_AGE,
        **common,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")


def _issue_session(response: Response, user: User) -> None:
    _set_auth_cookies(
        response,
        access_token=create_access_token(
            user.id, user.role.value, token_version=user.token_version
        ),
        refresh_token=create_refresh_token(user.id, token_version=user.token_version),
    )


def _safe_send_email(
    *, to: str, subject: str, body: str, html: str | None = None
) -> None:
    try:
        send_email(to=to, subject=subject, body=body, html=html)
    except Exception:
        logger.exception("Failed to send email to %s", to)


def _queue_verification_email(background_tasks: BackgroundTasks, user: User) -> None:
    token = create_email_verification_token(user.id, user.email)
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={token}"
    subject, text, html = build_email_verification_email(
        verify_url=verify_url,
        expire_hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS,
    )
    background_tasks.add_task(
        _safe_send_email,
        to=user.email,
        subject=subject,
        body=text,
        html=html,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(register_limit)
def register(
    request: Request,
    data: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(User).where(User.email == data.email))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    role = Role(data.role)
    user_status = (
        UserStatus.active if role == Role.candidate else UserStatus.pending_verification
    )

    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        role=role,
        status=user_status,
        auth_provider="local",
        email_verified=False,
        full_name=data.full_name,
    )
    db.add(user)
    db.flush()
    _ensure_auth_provider(
        db,
        user_id=user.id,
        provider="local",
        provider_user_id=str(user.id),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    db.refresh(user)
    _queue_verification_email(background_tasks, user)
    return user


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(data: VerifyEmailRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(data.token, expected_type="verify_email")
    except TokenError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Invalid or expired verification link"
        )

    user = db.get(User, user_id)
    token_email = payload.get("email")
    if (
        user is None
        or user.status == UserStatus.suspended
        or not isinstance(token_email, str)
        or token_email != user.email
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Invalid or expired verification link"
        )

    if not user.email_verified:
        user.email_verified = True
        db.commit()


@router.post("/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(resend_verification_limit)
def resend_verification(
    request: Request,
    data: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Always 204 — do not reveal whether the email exists.
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or user.status == UserStatus.suspended or user.email_verified:
        return
    _queue_verification_email(background_tasks, user)


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(login_limit)
def login(
    request: Request,
    data: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).where(User.email == data.email))

    if (
        user is not None
        and user.password_hash is None
        and _has_google_identity(db, user)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This account uses Google Sign-In. Continue with Google instead.",
        )

    if (
        user is None
        or user.password_hash is None
        or not verify_password(data.password, user.password_hash)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    if user.status == UserStatus.suspended:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account suspended")

    _issue_session(response, user)


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except TokenError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(e))

    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None or user.status == UserStatus.suspended:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not available")
    if not token_version_ok(payload, user.token_version):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    _issue_session(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    _clear_auth_cookies(response)
    response.delete_cookie(PASSWORD_SETUP_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(forgot_password_limit)
def forgot_password(
    request: Request,
    data: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Always 204 — do not reveal whether the email exists (timing via BackgroundTasks).
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or user.status == UserStatus.suspended:
        return

    _, raw_token = issue_auth_token(
        db,
        user_id=user.id,
        token_type=TOKEN_TYPE_PASSWORD_RESET,
        expires_minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES,
        invalidate_existing=True,
    )
    db.commit()

    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
    if user.password_hash is None and _has_google_identity(db, user):
        subject, text, html = build_google_password_setup_email(
            reset_url=reset_url,
            expire_minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES,
        )
    else:
        subject, text, html = build_password_reset_email(
            reset_url=reset_url,
            expire_minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES,
        )
    background_tasks.add_task(
        _safe_send_email,
        to=user.email,
        subject=subject,
        body=text,
        html=html,
    )


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(reset_password_limit)
def reset_password(
    request: Request,
    data: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    record = consume_auth_token(
        db,
        raw_token=data.token,
        token_type=TOKEN_TYPE_PASSWORD_RESET,
        invalidate_other=True,
    )
    if record is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link")

    user = db.get(User, record.user_id)
    if user is None or user.status == UserStatus.suspended:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link")

    user.password_hash = hash_password(data.password)
    user.token_version = user.token_version + 1
    _ensure_auth_provider(
        db,
        user_id=user.id,
        provider="local",
        provider_user_id=str(user.id),
    )
    # Preserve Google identity link and auth_provider marker so Google login still works.
    db.commit()


@router.get("/google")
def google_login():
    if not settings.google_oauth_configured:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.",
        )

    state = secrets.token_urlsafe(32)
    params = urlencode(
        {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "include_granted_scopes": "true",
            "prompt": "select_account",
            "state": state,
        }
    )
    response = RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}", status_code=302)
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        max_age=600,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return response


@router.get("/google/callback")
def google_callback(
    request: Request,
    db: Session = Depends(get_db),
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    frontend = settings.FRONTEND_URL.rstrip("/")

    if error:
        return RedirectResponse(url=f"{frontend}/login?error=google_denied", status_code=302)

    cookie_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if (
        not code
        or not state
        or not cookie_state
        or len(state) != len(cookie_state)
        or not secrets.compare_digest(state, cookie_state)
    ):
        return RedirectResponse(url=f"{frontend}/login?error=google_state", status_code=302)

    try:
        with httpx.Client(timeout=20.0) as client:
            token_res = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                    "grant_type": "authorization_code",
                },
            )
            token_res.raise_for_status()
            tokens = token_res.json()
            id_token = tokens.get("id_token")
            if isinstance(id_token, str) and id_token.strip():
                identity = verify_google_id_token(
                    client,
                    id_token.strip(),
                    expected_client_id=settings.GOOGLE_CLIENT_ID,
                )
            else:
                access = tokens.get("access_token")
                if not access:
                    raise GoogleIdentityError("google_exchange", "No access_token from Google")
                info_res = client.get(
                    GOOGLE_USERINFO_URL,
                    headers={"Authorization": f"Bearer {access}"},
                )
                info_res.raise_for_status()
                identity = verify_google_userinfo(info_res.json())
    except GoogleIdentityError as exc:
        return RedirectResponse(url=f"{frontend}/login?error={exc.code}", status_code=302)
    except (httpx.HTTPError, ValueError):
        return RedirectResponse(url=f"{frontend}/login?error=google_exchange", status_code=302)

    email = identity.email
    google_sub = identity.sub

    # Check existing Google identity link first (prevents account takeover / collisions).
    sub_link = db.scalar(
        select(UserAuthProvider).where(
            UserAuthProvider.provider == "google",
            UserAuthProvider.provider_user_id == google_sub,
        )
    )
    email_user = db.scalar(select(User).where(User.email == email))

    if sub_link is not None:
        # Situation 4: same Google sub must not conflict with another user's email.
        if email_user is not None and email_user.id != sub_link.user_id:
            return RedirectResponse(
                url=f"{frontend}/login?error=google_conflict", status_code=302
            )
        user = db.get(User, sub_link.user_id)
    else:
        user = email_user
        if user is not None:
            # Situation 5: existing user already linked to a different Google sub.
            existing_google = _get_auth_provider(db, user.id, "google")
            if (
                existing_google is not None
                and existing_google.provider_user_id is not None
                and existing_google.provider_user_id != google_sub
            ):
                return RedirectResponse(
                    url=f"{frontend}/login?error=google_conflict", status_code=302
                )

    if user is None:
        signup_token = create_google_signup_token(
            google_sub=google_sub,
            email=email,
            name=identity.name,
            email_verified=True,
        )
        response = RedirectResponse(
            url=f"{frontend}/select-role", status_code=302
        )
        response.set_cookie(
            key=GOOGLE_SIGNUP_COOKIE,
            value=signup_token,
            max_age=GOOGLE_SIGNUP_MAX_AGE,
            httponly=True,
            secure=COOKIE_SECURE,
            samesite="lax",
            path="/",
        )
        response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
        return response

    if user.status == UserStatus.suspended:
        return RedirectResponse(
            url=f"{frontend}/login?error=account_suspended", status_code=302
        )

    # Situation 1: unverified local account claimed by verified Google identity.
    # Clear old password, bump token_version (kill existing sessions), link Google,
    # and require a restricted single-use password setup step before full session.
    needs_password_setup = not user.email_verified and user.password_hash is not None
    if needs_password_setup:
        user.password_hash = None
        user.token_version = user.token_version + 1
        user.auth_provider = "google"
        user.email_verified = True
        raw_setup_token = issue_auth_token(
            db,
            user_id=user.id,
            token_type=TOKEN_TYPE_PASSWORD_SETUP,
            expires_minutes=settings.PASSWORD_SETUP_EXPIRE_MINUTES,
            invalidate_existing=True,
        )[1]
    else:
        # Situation 2 (verified local + Google) or existing Google user:
        # Preserve existing password_hash and local provider link.
        user.email_verified = True
        if user.auth_provider == "local" and user.password_hash is None:
            user.auth_provider = "google"
        raw_setup_token = None

    _ensure_auth_provider(
        db,
        user_id=user.id,
        provider="google",
        provider_user_id=google_sub,
    )

    # Backfill full_name from Google if the user has never set one
    if user.full_name is None and identity.name:
        try:
            user.full_name = validate_full_name(identity.name)
        except ValueError:
            pass

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return RedirectResponse(
            url=f"{frontend}/login?error=google_conflict", status_code=302
        )
    db.refresh(user)

    if needs_password_setup and raw_setup_token is not None:
        response = RedirectResponse(url=f"{frontend}/set-password", status_code=302)
        _clear_auth_cookies(response)
        response.set_cookie(
            key=PASSWORD_SETUP_COOKIE,
            value=raw_setup_token,
            max_age=PASSWORD_SETUP_MAX_AGE,
            httponly=True,
            secure=COOKIE_SECURE,
            samesite="lax",
            path="/",
        )
        response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
        return response

    response = RedirectResponse(url=f"{frontend}/dashboard?loggedIn=1", status_code=302)
    _issue_session(response, user)
    response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
    response.delete_cookie(PASSWORD_SETUP_COOKIE, path="/")
    return response


@router.get("/set-password/pending")
@limiter.limit(set_password_pending_limit)
def set_password_pending(
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Validate the restricted password_setup cookie without exposing email or tokens."""
    raw = request.cookies.get(PASSWORD_SETUP_COOKIE)
    if not raw:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Password setup session is missing or expired",
        )
    record = peek_valid_auth_token(
        db,
        raw_token=raw,
        token_type=TOKEN_TYPE_PASSWORD_SETUP,
    )
    if record is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Password setup session is invalid or expired",
        )
    user = db.get(User, record.user_id)
    if user is None or user.status == UserStatus.suspended:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Password setup session is invalid or expired",
        )
    return {"pending": True, "full_name": user.full_name}


@router.post("/set-password", response_model=UserOut)
@limiter.limit(set_password_limit)
def set_password_after_google(
    request: Request,
    response: Response,
    data: SetPasswordRequest,
    db: Session = Depends(get_db),
):
    """Complete mandatory password setup after Google claimed an unverified local account."""
    raw = request.cookies.get(PASSWORD_SETUP_COOKIE)
    if not raw:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Password setup session is missing or expired",
        )

    record = consume_auth_token(
        db,
        raw_token=raw,
        token_type=TOKEN_TYPE_PASSWORD_SETUP,
        invalidate_other=True,
    )
    if record is None:
        response.delete_cookie(PASSWORD_SETUP_COOKIE, path="/")
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Password setup session is invalid or expired",
        )

    user = db.get(User, record.user_id)
    if user is None or user.status == UserStatus.suspended:
        db.rollback()
        response.delete_cookie(PASSWORD_SETUP_COOKIE, path="/")
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Password setup session is invalid or expired",
        )

    user.password_hash = hash_password(data.password)
    user.token_version = user.token_version + 1
    user.email_verified = True
    _ensure_auth_provider(
        db,
        user_id=user.id,
        provider="local",
        provider_user_id=str(user.id),
    )
    # Google identity remains linked and auth_provider stays intact.
    db.commit()
    db.refresh(user)

    response.delete_cookie(PASSWORD_SETUP_COOKIE, path="/")
    _issue_session(response, user)
    return user


@router.post(
    "/google/complete",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(google_complete_limit)
def google_complete(
    request: Request,
    response: Response,
    data: GoogleCompleteRequest,
    db: Session = Depends(get_db),
):
    raw = request.cookies.get(GOOGLE_SIGNUP_COOKIE)
    if not raw:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid or expired Google sign-up session",
        )

    try:
        payload = decode_token(raw, expected_type="google_signup")
    except TokenError:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid or expired Google sign-up session",
        )

    email = payload.get("email")
    google_sub = payload.get("sub")
    if (
        not isinstance(email, str)
        or not email
        or not isinstance(google_sub, str)
        or not google_sub
        or not payload.get("email_verified")
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid or expired Google sign-up session",
        )

    normalized = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized))
    existing_sub = db.scalar(
        select(UserAuthProvider).where(
            UserAuthProvider.provider == "google",
            UserAuthProvider.provider_user_id == google_sub,
        )
    )
    if existing is not None or existing_sub is not None:
        response.delete_cookie(GOOGLE_SIGNUP_COOKIE, path="/")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Unable to complete Google sign-up",
        )

    role = Role(data.role)
    user_status = (
        UserStatus.active if role == Role.candidate else UserStatus.pending_verification
    )

    # Resolve full_name: body-provided name takes priority, then token name
    resolved_name: str | None = data.full_name  # already validated/cleaned by DTO
    if resolved_name is None:
        token_name = (payload.get("name") or "").strip()
        if token_name:
            try:
                resolved_name = validate_full_name(token_name)
            except ValueError:
                resolved_name = None
    if resolved_name is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Please enter your name",
        )

    user = User(
        email=normalized,
        password_hash=None,
        role=role,
        status=user_status,
        auth_provider="google",
        email_verified=True,
        full_name=resolved_name,
    )
    db.add(user)
    db.flush()
    _ensure_auth_provider(
        db,
        user_id=user.id,
        provider="google",
        provider_user_id=google_sub,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        response.delete_cookie(GOOGLE_SIGNUP_COOKIE, path="/")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Unable to complete Google sign-up",
        )
    db.refresh(user)

    response.delete_cookie(GOOGLE_SIGNUP_COOKIE, path="/")
    # Mirror login: session is issued for active and pending_verification (not suspended).
    _issue_session(response, user)
    return user


@router.get("/google/pending")
@limiter.limit(google_pending_limit)
def google_pending(request: Request) -> dict:
    """Return name from the google_signup cookie (for /select-role to prefill).

    Returns {"full_name": str | null}. No email is exposed.
    Rate-limited to 5/minute.
    """
    raw = request.cookies.get(GOOGLE_SIGNUP_COOKIE)
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No pending Google sign-up")
    try:
        payload = decode_token(raw, expected_type="google_signup")
    except TokenError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired Google sign-up session")

    name = (payload.get("name") or "").strip() or None
    return {"full_name": name}


@router.patch("/me", response_model=UserOut)
@limiter.limit(update_me_limit)
def update_me(
    request: Request,
    body: UpdateMeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the logged-in user's full_name."""
    current_user.full_name = body.full_name  # already validated by DTO
    db.commit()
    db.refresh(current_user)
    return current_user

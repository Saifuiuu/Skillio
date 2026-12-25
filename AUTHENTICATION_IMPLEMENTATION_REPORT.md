# Skillio Authentication Enhancement — Implementation Report

**Branch:** `feature/google-oauth-password-management`  
**Date:** 2026-12-25  
**Base Commit:** `0c0f5a5` (`Merge pull request #43 from Saifuiuu/style/skillio-name-color`)

---

## A. Executive Summary

Skillio's authentication system was enhanced to support simultaneous Google and local email/password identities, mandatory secure password setup when Google claims an unverified local account, single-use SHA-256-hashed database tokens for password setup and reset, Google-only Forgot/Reset Password flows that preserve Google login, Google ID token claim validation, account collision protection, and token redaction in application logs. All candidate records, profiles, CVs, and job applications remain preserved, and backend-enforced email verification for job applications remains intact.

---

## B. Existing Implementation (Before Changes)

- **Schema:** Single `users.auth_provider` column (`"local"` or `"google"`); no linked-providers table and no stored Google `sub` identifier.
- **Unverified Local + Google Claim:** Cleared `password_hash`, bumped `token_version`, marked `email_verified = True`, and immediately issued a full unrestricted session redirecting to `/dashboard?loggedIn=1` without offering a password setup flow.
- **Google OAuth Verification:** Exchanged authorization code and called Google's `userinfo` endpoint using `access_token`, without verifying `id_token` claims (`iss`, `aud`, `exp`, `email_verified`, `sub`) or persisting `google_sub`.
- **Forgot Password (Google-only):** Sent `build_google_only_reset_email()` telling users to sign in with Google, with no way to set a platform password.
- **Reset Password:** Used stateless JWT `password_reset` tokens (issuing a new token did not invalidate earlier unused tokens) and overwrote `user.auth_provider = "local"`, dropping the Google marker.
- **Business Rules:** `POST /resumes` allowed unverified candidates to upload CVs; `POST /applications` already enforced `email_verified` on the backend (HTTP 403).

---

## C. Problems Identified

1. **No linked provider table or persisted `google_sub`:** Impossible to safely enforce unique Google identities across accounts or prevent cross-account collisions.
2. **No mandatory Set Password step after Google claim:** Claimed unverified accounts lost their password silently and entered `/dashboard` immediately instead of completing a restricted password setup flow.
3. **Google-only accounts blocked from Forgot Password:** Users without a platform password received an informational email rather than a secure password setup link.
4. **Stateless JWT reset tokens:** Prior unused reset tokens stayed valid until expiry or `token_version` change, and reset overwrote `auth_provider` from `"google"` to `"local"`.
5. **No `id_token` verification:** `google_callback` did not validate Google's `id_token` (`iss`, `aud`, `exp`, `email_verified`, `sub`).
6. **Raw token exposure in `logger.warning`:** Dev fallback email logging printed raw `?token=...` URLs into warning logs.

---

## D. Changes Implemented

### Backend
- **Linked Identities & Single-Use Tokens (`backend/app/models/auth.py`, `backend/app/models/__init__.py`):**
  - Added `UserAuthProvider` (`user_auth_providers`) with unique constraints on `(provider, provider_user_id)` and `(user_id, provider)`.
  - Added `AuthToken` (`auth_tokens`) storing SHA-256 hex `token_hash`, `token_type` (`password_setup` / `password_reset`), `expires_at`, and `used_at`.
  - Added `has_password` property on `User` and exposed `has_password: bool = False` on `UserOut`.
- **Alembic Migration (`backend/alembic/versions/f9e8d7c6b5a4_add_auth_providers_and_tokens.py`):**
  - Descends cleanly from `748ae4ac0331`; creates `user_auth_providers` and `auth_tokens` and backfills existing `local` and `google` rows without losing user records.
- **Token Service (`backend/app/services/auth_tokens.py`):**
  - `secrets.token_urlsafe(32)` opaque tokens, stored strictly as SHA-256 digests (`hash_auth_token`).
  - `issue_auth_token` invalidates previous unused tokens of the same type.
  - `consume_auth_token` atomically marks `used_at` in SQL `UPDATE ... RETURNING` and invalidates sibling unused tokens.
- **Google OAuth Validation (`backend/app/services/google_oauth.py`):**
  - Added `verify_google_id_token` (validates signature via Google's `tokeninfo` endpoint over TLS, plus `iss`, `aud`, `exp`, strict `email_verified`, `sub`, and `email`).
  - Added `verify_google_userinfo` fallback for backwards compatibility with OAuth responses that omit `id_token`.
- **Auth Routes (`backend/app/api/routes/auth.py`):**
  - `POST /auth/register`: inserts `"local"` row in `user_auth_providers` in the same transaction.
  - `POST /auth/login`: checks `_has_google_identity(db, user)` when `password_hash is None`.
  - `POST /auth/forgot-password`: always returns HTTP 204; issues a single-use hashed `password_reset` token for local, Google+password, **and** Google-only accounts (sending tailored `build_google_password_setup_email` for Google-only users).
  - `POST /auth/reset-password`: atomically consumes DB token, updates password hash, bumps `token_version`, ensures `"local"` link exists, and **never** deletes/overwrites the Google identity or `auth_provider`.
  - `GET /auth/google/callback`: handles all 5 collision scenarios (Situations 1–5). On Situation 1 (unverified local + Google), clears `password_hash`, bumps `token_version`, marks `email_verified = True`, links Google `sub`, clears any existing session cookies, sets a restricted HttpOnly `password_setup` cookie, and redirects to `/set-password`. Subsequent Google logins go straight to `/dashboard?loggedIn=1`.
  - `GET /auth/set-password/pending` & `POST /auth/set-password`: rate-limited endpoints validating the restricted cookie against `auth_tokens`. Setting a password hashes with existing `bcrypt`, bumps `token_version`, preserves Google identity and existing records, clears `password_setup`, and issues full session cookies.
  - `POST /auth/google/complete`: rejects duplicate email **or** duplicate `google_sub` (HTTP 409) and inserts the `"google"` provider row atomically.
  - `POST /auth/logout`: also clears any stale `password_setup` cookie.
- **Email & Config & Rate Limiting (`backend/app/core/email.py`, `config.py`, `rate_limit.py`, `Dtos/auth.py`):**
  - Added `build_google_password_setup_email`.
  - Added `_redact_tokens` so `logger.warning` never logs raw `?token=...` values.
  - Added `PASSWORD_SETUP_EXPIRE_MINUTES: int = 15`.
  - Added `set_password_limit()` and `set_password_pending_limit()`.
  - Added `SetPasswordRequest` reusing the exact existing password policy (`min_length=8`, `max_length=72`, ≤ 72 UTF-8 bytes).

### Frontend
- **`frontend/src/lib/api.ts`:** Added optional `has_password?: boolean` to `User`, plus `getSetPasswordPending()` and `setPasswordAfterGoogle(password)`.
- **`frontend/src/app/set-password/page.tsx`:** Dedicated Set Password page matching Skillio's `AuthCard` and `PasswordInput` components, with visibility toggles, live password length/byte/mismatch validation, double-submission guard, loading state, and expired-session fallback.
- **`frontend/src/app/login/page.tsx`:** Added friendly error copy for `google_conflict`.
- **`frontend/src/app/forgot-password/page.tsx`:** Updated subtitle to clarify password reset or setup links.
- **`frontend/src/app/reset-password/page.tsx`:** Added success toast and `"At least 8 characters."` helper text.
- **`frontend/src/app/profile/page.tsx`:** Added optional **Set a Skillio password** card when `user.has_password === false`, linking to `/forgot-password`.

---

## E. Files Modified / Added

### Modified Files
- `backend/app/Dtos/auth.py` — Added `SetPasswordRequest` reusing existing password policy.
- `backend/app/Dtos/user.py` — Added `has_password: bool = False` to `UserOut`.
- `backend/app/api/routes/auth.py` — Linked provider management, ID token verification, collision handling, `/set-password` endpoints, and DB-backed Forgot/Reset Password.
- `backend/app/core/config.py` — Added `PASSWORD_SETUP_EXPIRE_MINUTES = 15`.
- `backend/app/core/email.py` — Added `build_google_password_setup_email` and `_redact_tokens` for `logger.warning`.
- `backend/app/core/rate_limit.py` — Added rate limits for `/auth/set-password` and `/auth/set-password/pending`.
- `backend/app/models/__init__.py` — Exported `AuthToken` and `UserAuthProvider`.
- `backend/app/models/user.py` — Added `has_password` property on `User`.
- `backend/tests/test_security_fixes.py` — Updated reset tests to use DB `issue_auth_token` and updated Situation 1 redirect assertion to `/set-password`.
- `frontend/src/lib/api.ts` — Added `has_password` field and Set Password API helpers.
- `frontend/src/app/login/page.tsx` — Added `google_conflict` error message.
- `frontend/src/app/forgot-password/page.tsx` — Clarified reset/setup link wording.
- `frontend/src/app/reset-password/page.tsx` — Added success toast and length hint.
- `frontend/src/app/profile/page.tsx` — Added optional password setup card for Google-only users.

### New Files
- `backend/app/models/auth.py` — `UserAuthProvider` and `AuthToken` SQLAlchemy models.
- `backend/app/services/auth_tokens.py` — SHA-256-hashed, single-use, expiring token helpers.
- `backend/app/services/google_oauth.py` — Google ID token and userinfo validation helpers.
- `backend/alembic/versions/f9e8d7c6b5a4_add_auth_providers_and_tokens.py` — Alembic migration creating both tables and backfilling existing users.
- `backend/tests/test_auth_enhancements.py` — 17 new tests covering ID token validation, Situations 1–5, password setup, Google-only Forgot/Reset Password, log redaction, and recruitment workflow.
- `AUTHENTICATION_MANUAL_TESTING.md` — 30-case manual testing guide.
- `AUTHENTICATION_IMPLEMENTATION_REPORT.md` — This report.

*(Unrelated pre-existing working tree entries left untouched: `backend/.env.example`, `docs/PROJECT_GUIDE.md`.)*

---

## F. Database Changes

- **New Tables:**
  - `user_auth_providers`: `id` (UUID PK), `user_id` (FK → `users.id` ON DELETE CASCADE, indexed), `provider` (`VARCHAR(20)`), `provider_user_id` (`VARCHAR(255)` nullable), `created_at` (`TIMESTAMPTZ`). Unique constraints: `uq_user_auth_provider_identity (provider, provider_user_id)` and `uq_user_auth_provider_user (user_id, provider)`.
  - `auth_tokens`: `id` (UUID PK), `user_id` (FK → `users.id` ON DELETE CASCADE, indexed), `token_type` (`VARCHAR(30)`, indexed), `token_hash` (`VARCHAR(64)`, unique indexed), `expires_at` (`TIMESTAMPTZ`), `used_at` (`TIMESTAMPTZ` nullable), `created_at` (`TIMESTAMPTZ`).
- **Migration:** `f9e8d7c6b5a4_add_auth_providers_and_tokens.py` (parent: `748ae4ac0331`). Single Alembic head verified via `python -m alembic heads` → `f9e8d7c6b5a4 (head)`.
- **Data Preservation:** Existing `users`, profiles, CVs, and applications are untouched; migration backfills `user_auth_providers` rows (`local` where `password_hash IS NOT NULL`, `google` where `auth_provider = 'google'`).
- **Migration Execution Status:** Verified against the isolated test schema via `pytest` (`Base.metadata.create_all` in `conftest.py`). Not yet applied to the main dev/production database (`neondb`); run `python -m alembic upgrade head` when ready to deploy.

---

## G. Security Improvements

- **Google Token Validation:** Validates `id_token` via Google's `tokeninfo` endpoint over TLS and enforces `iss`, `aud == GOOGLE_CLIENT_ID`, future `exp`, strict `email_verified`, and non-empty `sub` + `email`.
- **Account Linking & Collision Protection:** Handles Situations 1–5 safely; enforces unique `(provider, provider_user_id)` and `(user_id, provider)` constraints; never silently transfers or overwrites an existing Google identity.
- **Restricted Password Setup Authorization:** Unverified local accounts claimed by Google receive only a short-lived (15 min), HttpOnly, single-use `password_setup` cookie — existing `access_token` and `refresh_token` cookies are cleared and `token_version` is incremented before redirecting to `/set-password`.
- **Reset Token Security:** Cryptographically random `secrets.token_urlsafe(32)` tokens stored only as SHA-256 hashes; expiring; strictly single-use via atomic `UPDATE ... RETURNING`; issuing a new reset token invalidates previous unused ones; successful reset bumps `token_version` and preserves Google login.
- **Rate Limiting:** SlowAPI limits applied to `/auth/set-password`, `/auth/set-password/pending`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/login`, `/auth/register`, and `/auth/google/complete`.
- **Email Enumeration Prevention:** `POST /auth/forgot-password` always returns HTTP 204 with identical timing pattern (emails queued in `BackgroundTasks`).
- **Log Redaction:** `logger.warning` in `core/email.py` strips raw `?token=...` values via `_redact_tokens`.

---

## H. Automated Test Results

Actual execution results against isolated test DB (`neondb_test`) plus frontend static checks:

| Test Suite / File | Total | Passed | Failed | Skipped | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `tests/test_auth.py` (Registration, Login, `/me`, Refresh, Logout, Roles) | 36 | 36 | 0 | 0 | All passed |
| `tests/test_google_role_selection.py` (Google OAuth Sign-up & Pending) | 15 | 15 | 0 | 0 | All passed |
| `tests/test_email_verification.py` (Email Verification & Resend) | 7 | 7 | 0 | 0 | All passed |
| `tests/test_rate_limit.py` (Auth Rate Limiting & Proxy Handling) | 9 | 9 | 0 | 0 | All passed |
| `tests/test_security_fixes.py` (Single-use Reset, Session Kill, Google Claim) | 5 | 5 | 0 | 0 | Updated for DB tokens & `/set-password` |
| `tests/test_security_unit.py` (Password Hashing & JWT Validation) | 6 | 6 | 0 | 0 | All passed |
| `tests/test_auth_enhancements.py` (ID Token, Situations 1–5, Set Password, Google-only Reset, Log Redaction, Recruitment Workflow) | 17 | 17 | 0 | 0 | 1 test helper typo (`ParseStatus.pending` → `ParseStatus.not_parsed`) fixed & re-run passed |
| **Total Auth & Security Tests Executed** | **95** | **95** | **0** | **0** | 94 passed on initial batch + 1 fixed & re-run passed |

### Additional Static & Build Checks
- **Backend Ruff:** `python -m ruff check app tests alembic/versions/f9e8d7c6b5a4_add_auth_providers_and_tokens.py` → `All checks passed!`
- **Alembic Heads:** `python -m alembic heads` → `f9e8d7c6b5a4 (head)` (single head)
- **Frontend ESLint:** `npm run lint` → `0 errors, 6 warnings` (all 6 warnings are pre-existing unused `_userId`/`_email` destructuring in `employer/company/page.tsx` and `profile/page.tsx`)
- **Frontend TypeScript:** `npx tsc --noEmit` → Exit code `0`
- **Frontend Production Build:** `npm run build` → Exit code `0` (29/29 routes compiled & generated, including `/set-password`). First run hit Next.js's built-in `SecurityFatalError` upgrade reminder for Next.js `16.4.3`; retry succeeded cleanly.

---

## I. Known Issues & Items Requiring Manual Verification

1. **Migration Not Yet Applied to `neondb`:** `f9e8d7c6b5a4_add_auth_providers_and_tokens.py` was not executed against the main database to avoid unintended writes. Run `python -m alembic upgrade head` in each environment.
2. **Non-Auth Full Regression Suite:** Because remote Neon DB latency made the 95-test auth suite take ~15 minutes, non-auth test files (`test_jobs.py`, `test_matching_*.py`, `test_job_aggregation_*.py`, `test_applications_*.py`, `test_resumes.py`, `test_profiles_api.py`, `test_admin.py`) were not re-executed in this session.
3. **Google ID Token Verification Dependency:** `cryptography` and `google-auth` are not installed in `backend/.venv`, so ID token validation uses Google's HTTPS `tokeninfo` endpoint (`oauth2.googleapis.com/tokeninfo`) rather than offline RS256 JWKS verification. Zero new dependencies were added.
4. **Dev Email Console Print:** When `SMTP_HOST` is unset (local dev), `logger.warning` redacts `?token=...`, while the dev fallback `print()` block still outputs the raw link so developers can manually click email links without SMTP.
5. **Next.js Security Upgrade Notice:** `npm run build` reported that Next.js `16.4.3` is affected by a known security vulnerability (upgrade was not performed because it is outside the task scope).
6. **Live Google OAuth & SMTP:** Manual end-to-end verification in a browser is required using `AUTHENTICATION_MANUAL_TESTING.md`.

---

## J. How to Run Tests

### Backend (from `backend/` with `.venv` active)
```bash
# Lint
python -m ruff check app tests alembic/versions/f9e8d7c6b5a4_add_auth_providers_and_tokens.py

# Single Alembic head check
python -m alembic heads

# Auth & security test suite (isolated *_test DB required)
python -m pytest tests/test_auth.py tests/test_google_role_selection.py tests/test_email_verification.py tests/test_rate_limit.py tests/test_security_fixes.py tests/test_security_unit.py tests/test_auth_enhancements.py -v
```

### Frontend (from `frontend/`)
```bash
npm run lint
npx tsc --noEmit
npm run build
```

---

## K. Manual Testing

See [AUTHENTICATION_MANUAL_TESTING.md](./AUTHENTICATION_MANUAL_TESTING.md) for all 30 step-by-step manual test cases, test account preparation, email link inspection instructions, and expected results.

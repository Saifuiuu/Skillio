# Skillio Authentication — Manual Testing Guide

**Branch:** `feature/google-oauth-password-management`  
**Scope:** Email/password registration, email verification, Google OAuth sign-in, mandatory Set Password after Google claim, Forgot Password, Reset Password, CV/application business rules, and account security.

> **Note:** Automated tests verify backend logic using mocked Google and email services. This manual testing guide validates the complete end-to-end flow in a real browser against a running backend, database, and email delivery setup (real SMTP or local backend console fallback). Never place real passwords, OAuth client secrets, or production tokens in this document.

---

## 1. Environment Preparation

### 1.1 Automated vs. Manual Testing
- **Automated testing** runs `pytest` against an isolated `*_test` database with mocked Google OAuth responses and mocked email sending.
- **Manual testing** runs the real Skillio backend and frontend in a browser using real test email accounts (or a development SMTP inbox) and Google OAuth credentials configured in local `.env` files.

### 1.2 Test Accounts to Prepare
Use separate email addresses (or Gmail `+` aliases, e.g., `tester+local1@example.com`, if your email provider supports them):

| Alias | Purpose |
| --- | --- |
| `<LOCAL_CANDIDATE_EMAIL>` | Standard email/password registration & email verification |
| `<GOOGLE_NEW_EMAIL>` | Google account that has never registered on Skillio |
| `<UNVERIFIED_CLAIM_EMAIL>` | Real Google email registered first via local email/password **without** verifying |
| `<VERIFIED_BOTH_EMAIL>` | Real Google email registered first via local email/password **and** verified via email |
| `<GOOGLE_ONLY_EMAIL>` | Google-only account used to test Forgot Password → Set Password |
| `<EMPLOYER_EMAIL>` | Approved employer account with at least one active job posting |

> **Required test file:** Prepare a small valid PDF file (e.g., `sample-cv.pdf`, under 5 MB).

### 1.3 How to Test Email Links
- **If SMTP is configured (`SMTP_HOST` set in `backend/.env`):** Open the test email inbox (and spam folder) to find verification and reset emails.
- **If SMTP is NOT configured (local dev fallback):** Check the backend terminal output for the block starting with:
  ```text
  === EMAIL (dev fallback) → <email> ===
  ```
  Copy the `/verify-email?token=...` or `/reset-password?token=...` URL from the terminal and open it in the browser. (Application `WARNING` logs redact `token=...` values automatically.)

---

## 2. Manual Test Cases

All test cases start with **Actual Result:** `Pending` and **Status:** `Not Tested`.

---

### TC-01: Register Using Email and Password
- **Test Scenario:** Create a new candidate account via email and password.
- **Preconditions:** `<LOCAL_CANDIDATE_EMAIL>` is not registered in Skillio; user is logged out.
- **Required Test Data:** Full Name: `Manual Candidate`, Email: `<LOCAL_CANDIDATE_EMAIL>`, Password: `<TEST_PASSWORD_1>` (at least 8 characters).
- **Steps:**
  1. Open `/register`.
  2. Select **Candidate**.
  3. Enter Full Name, Email, and Password.
  4. Click **Create account**.
- **Expected Result:** Account creation succeeds, user sees the **Account created** card stating a verification link was sent, and clicking **Go to dashboard** opens `/dashboard` with an unverified email reminder.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-02: Upload CV Without Verifying Email
- **Test Scenario:** Verify unverified candidates can still upload a CV.
- **Preconditions:** Logged in as `<LOCAL_CANDIDATE_EMAIL>` (`email_verified = false`).
- **Required Test Data:** `sample-cv.pdf`, CV Title: `Unverified Test CV`.
- **Steps:**
  1. Navigate to `/candidate/resumes`.
  2. Fill in the CV title and select `sample-cv.pdf`.
  3. Submit the upload form.
- **Expected Result:** Upload succeeds (HTTP 201) and the CV appears in the candidate's active resumes list.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-03: Attempt to Apply for a Job Without Email Verification
- **Test Scenario:** Verify unverified candidates are blocked from applying.
- **Preconditions:** Logged in as `<LOCAL_CANDIDATE_EMAIL>` (`email_verified = false`); active non-scraped job exists; CV uploaded in TC-02.
- **Required Test Data:** Active job ID from `<EMPLOYER_EMAIL>`.
- **Steps:**
  1. Open `/jobs` and click an active Skillio-hosted job.
  2. Attempt to submit an application using `Unverified Test CV`.
- **Expected Result:** Application is blocked with a message asking to verify email first (backend returns HTTP 403 `"Verify your email before applying"`).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-04: Verify Email Using the Verification Link
- **Test Scenario:** Verify a local candidate's email address.
- **Preconditions:** Verification email sent during TC-01.
- **Required Test Data:** Verification URL from email inbox or dev fallback console.
- **Steps:**
  1. Copy the `/verify-email?token=...` link.
  2. Open it in the browser.
- **Expected Result:** Page displays **Email verified** (`Your email address has been confirmed.`).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-05: Apply for a Job After Email Verification
- **Test Scenario:** Confirm verified local candidate can apply.
- **Preconditions:** TC-04 complete; logged in as `<LOCAL_CANDIDATE_EMAIL>`.
- **Required Test Data:** Active job ID; `Unverified Test CV`.
- **Steps:**
  1. Go to `/jobs` and open the same active job from TC-03.
  2. Select `Unverified Test CV` and click **Apply**.
- **Expected Result:** Application succeeds (HTTP 201) and appears in `/candidate/applications`.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-06: Register Using Google
- **Test Scenario:** Sign up for the first time with Google and choose Candidate role.
- **Preconditions:** `<GOOGLE_NEW_EMAIL>` does not exist in Skillio; Google OAuth is configured.
- **Required Test Data:** Google account `<GOOGLE_NEW_EMAIL>`.
- **Steps:**
  1. Open `/register`.
  2. Click **Continue with Google**.
  3. Complete Google sign-in and consent.
  4. On `/select-role`, confirm/edit full name, choose **Candidate**, and click **Continue**.
- **Expected Result:** User is redirected to `/dashboard`, logged in, `email_verified` is `true`, and no password setup page is forced.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-07: Google Login With a New Email From Login Page
- **Test Scenario:** Repeat Google sign-up flow starting from `/login` with another fresh Google account.
- **Preconditions:** Unused Google account available; user is logged out.
- **Required Test Data:** Fresh Google account.
- **Steps:**
  1. Open `/login` and click **Continue with Google**.
  2. Complete Google consent.
  3. On `/select-role`, select a role and click **Continue**.
- **Expected Result:** Redirects to `/select-role`, then `/dashboard` after role selection. Account is created with verified email.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-08: Create an Unverified Local Account for Claim Testing
- **Test Scenario:** Prepare Case A (unverified local account before Google claim).
- **Preconditions:** `<UNVERIFIED_CLAIM_EMAIL>` is NOT yet registered in Skillio.
- **Required Test Data:** Full Name: `Claim Test User`, Email: `<UNVERIFIED_CLAIM_EMAIL>`, Password: `<OLD_PASSWORD>`.
- **Steps:**
  1. Open `/register`.
  2. Register as **Candidate** using `<UNVERIFIED_CLAIM_EMAIL>` and `<OLD_PASSWORD>`.
  3. Do **NOT** click the verification link in the email.
- **Expected Result:** Account is created with `email_verified = false`.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-09: Upload CV to Unverified Account Before Google Claim
- **Test Scenario:** Add candidate data prior to claiming via Google.
- **Preconditions:** TC-08 complete; logged in as `<UNVERIFIED_CLAIM_EMAIL>`.
- **Required Test Data:** `sample-cv.pdf`, Title: `Pre-Claim CV`.
- **Steps:**
  1. Navigate to `/candidate/resumes`.
  2. Upload `sample-cv.pdf` with title `Pre-Claim CV`.
  3. Optionally update `/profile` headline to `Pre-Claim Headline`.
- **Expected Result:** CV and profile details are saved.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-10: Sign In Through Google Using the Same Email as Unverified Local Account
- **Test Scenario:** Trigger secure account claiming.
- **Preconditions:** TC-08 and TC-09 complete.
- **Required Test Data:** Google account `<UNVERIFIED_CLAIM_EMAIL>`.
- **Steps:**
  1. Open `/login` (in the same or a second browser).
  2. Click **Continue with Google** and select `<UNVERIFIED_CLAIM_EMAIL>`.
- **Expected Result:** User is redirected to `/set-password` (NOT directly to `/dashboard`). No full unrestricted session exists yet.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-11: Verify Existing Account Is Preserved
- **Test Scenario:** Ensure claiming did not create a duplicate user ID.
- **Preconditions:** TC-10 complete.
- **Required Test Data:** Read-only check via Admin panel or DB (after completing TC-14).
- **Steps:**
  1. After setting a password (TC-14), visit `/candidate/resumes` and `/profile`.
  2. Verify only one account exists for `<UNVERIFIED_CLAIM_EMAIL>`.
- **Expected Result:** Same account, same User ID, `Pre-Claim CV` and `Pre-Claim Headline` are intact.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-12: Verify Old Password No Longer Works
- **Test Scenario:** Confirm pre-claim unverified password was invalidated.
- **Preconditions:** TC-10 complete (before or after TC-14).
- **Required Test Data:** Email: `<UNVERIFIED_CLAIM_EMAIL>`, Password: `<OLD_PASSWORD>`.
- **Steps:**
  1. Open a private/incognito window and go to `/login`.
  2. Enter `<UNVERIFIED_CLAIM_EMAIL>` and `<OLD_PASSWORD>`.
  3. Click **Sign in**.
- **Expected Result:** Login is rejected (HTTP 400 before new password is set, HTTP 401 after new password is set).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-13: Verify Set Password Page Appears and Validates Input
- **Test Scenario:** Check UI, password visibility toggles, and client/server validation on `/set-password`.
- **Preconditions:** Redirected to `/set-password` from TC-10.
- **Required Test Data:** Short password (`short`), mismatched confirmation.
- **Steps:**
  1. Observe the `/set-password` page design, message, and fields.
  2. Test the eye icon visibility toggle on both **New password** and **Confirm password**.
  3. Try submitting `short` → verify error.
  4. Try submitting two different valid passwords → verify `"Passwords do not match."`.
- **Expected Result:** Page matches Skillio's UI, toggles work, validation messages appear clearly, and submission is prevented for invalid inputs.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-14: Set a New Platform Password
- **Test Scenario:** Complete mandatory password setup after Google verification.
- **Preconditions:** On `/set-password` with active setup cookie.
- **Required Test Data:** New Password: `<NEW_PASSWORD>` (8+ chars, ≤ 72 bytes).
- **Steps:**
  1. Enter `<NEW_PASSWORD>` in both fields.
  2. Click **Set password**.
- **Expected Result:** Button shows loading state (`Saving password...`), toast confirms password saved, and user is redirected to `/dashboard`. Both `access_token` and `refresh_token` cookies are now issued.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-15: Log Out After Password Setup
- **Test Scenario:** End authenticated session cleanly.
- **Preconditions:** Logged in from TC-14.
- **Required Test Data:** None.
- **Steps:**
  1. Click **Log out** in the user menu.
- **Expected Result:** Redirected to `/login`, `"Logged out"` toast appears, protected routes require sign-in again.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-16: Log In Using Email and Password
- **Test Scenario:** Sign in with the newly created platform password.
- **Preconditions:** TC-15 complete.
- **Required Test Data:** Email: `<UNVERIFIED_CLAIM_EMAIL>`, Password: `<NEW_PASSWORD>`.
- **Steps:**
  1. On `/login`, enter `<UNVERIFIED_CLAIM_EMAIL>` and `<NEW_PASSWORD>`.
  2. Click **Sign in**.
- **Expected Result:** Sign-in succeeds, toast shows `"Signed in successfully"`, and `/dashboard` loads.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-17: Log Out Again
- **Test Scenario:** Prepare to verify Google sign-in after password setup.
- **Preconditions:** Logged in from TC-16.
- **Required Test Data:** None.
- **Steps:**
  1. Click **Log out**.
- **Expected Result:** User is logged out and returned to `/login`.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-18: Log In Using Google (No Repeated Password Prompt)
- **Test Scenario:** Ensure subsequent Google sign-ins go directly to dashboard.
- **Preconditions:** TC-17 complete.
- **Required Test Data:** Google account `<UNVERIFIED_CLAIM_EMAIL>`.
- **Steps:**
  1. Click **Continue with Google** and select `<UNVERIFIED_CLAIM_EMAIL>`.
- **Expected Result:** Redirects straight to `/dashboard` (NOT `/set-password`). User is signed in with verified email.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-19: Request Forgot Password (Local and Google-Only Accounts)
- **Test Scenario:** Request a reset/setup link for both a local account and a Google-only account without a password.
- **Preconditions:** `<GOOGLE_ONLY_EMAIL>` exists with `has_password = false`; user is logged out.
- **Required Test Data:** `<GOOGLE_ONLY_EMAIL>` and an unknown email `nonexistent@example.com`.
- **Steps:**
  1. Open `/forgot-password`.
  2. Submit `<GOOGLE_ONLY_EMAIL>`.
  3. Submit `nonexistent@example.com`.
- **Expected Result:** Both requests return the exact same generic confirmation message (HTTP 204; no email enumeration). Only `<GOOGLE_ONLY_EMAIL>` receives an email with a `/reset-password?token=...` link to set a password.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-20: Open the Reset Email
- **Test Scenario:** Inspect the reset/setup email content.
- **Preconditions:** TC-19 complete.
- **Required Test Data:** Email inbox or dev fallback terminal output.
- **Steps:**
  1. Open the email sent to `<GOOGLE_ONLY_EMAIL>`.
  2. Verify wording states Google sign-in will continue to work and shows expiration time.
  3. Click the CTA button or copy the link.
- **Expected Result:** Opens `/reset-password?token=...` with New password and Confirm password fields.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-21: Reset the Password
- **Test Scenario:** Save a new password using the valid reset link.
- **Preconditions:** TC-20 complete.
- **Required Test Data:** New Password: `<RESET_PASSWORD>` (8+ chars).
- **Steps:**
  1. Enter `<RESET_PASSWORD>` in both fields.
  2. Click **Update password**.
- **Expected Result:** Toast confirms `"Password updated. You can now sign in."` and user is redirected to `/login`. Existing sessions for that user are invalidated.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-22: Test the New Password
- **Test Scenario:** Confirm reset password allows login.
- **Preconditions:** TC-21 complete.
- **Required Test Data:** Email: `<GOOGLE_ONLY_EMAIL>`, Password: `<RESET_PASSWORD>`.
- **Steps:**
  1. On `/login`, enter email and `<RESET_PASSWORD>`.
  2. Click **Sign in**.
- **Expected Result:** Login succeeds and `/dashboard` opens.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-23: Test That the Old Password No Longer Works
- **Test Scenario:** Verify password change invalidated the previous password.
- **Preconditions:** Perform a password reset on `<UNVERIFIED_CLAIM_EMAIL>` changing `<NEW_PASSWORD>` to `<RESET_PASSWORD>`.
- **Required Test Data:** Email: `<UNVERIFIED_CLAIM_EMAIL>`, Old Password: `<NEW_PASSWORD>`.
- **Steps:**
  1. Log out and try logging in with `<NEW_PASSWORD>`.
- **Expected Result:** Login fails with HTTP 401 (`"Invalid email or password"`).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-24: Test That Google Login Still Works After Password Reset
- **Test Scenario:** Verify password reset never unlinks Google identity.
- **Preconditions:** TC-21/TC-22 complete.
- **Required Test Data:** Google account `<GOOGLE_ONLY_EMAIL>` (or `<UNVERIFIED_CLAIM_EMAIL>`).
- **Steps:**
  1. Log out.
  2. Click **Continue with Google** and select `<GOOGLE_ONLY_EMAIL>`.
- **Expected Result:** Google login succeeds and redirects to `/dashboard`.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-25: Test Expired Reset Link
- **Test Scenario:** Confirm expired reset links are rejected.
- **Preconditions:** Wait until `PASSWORD_RESET_EXPIRE_MINUTES` (default 15 minutes) passes, or expire the token row in a test DB.
- **Required Test Data:** Expired `/reset-password?token=...` URL.
- **Steps:**
  1. Open the expired reset URL.
  2. Enter a valid new password and click **Update password**.
- **Expected Result:** Server rejects request with HTTP 400 (`"Invalid or expired reset link"`).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-26: Test Invalid Reset Link
- **Test Scenario:** Confirm missing or tampered reset tokens are rejected.
- **Preconditions:** None.
- **Required Test Data:** `/reset-password?token=invalid-token-12345` and `/reset-password`.
- **Steps:**
  1. Open `/reset-password` (no token) → verify invalid link message + **Request a new link** button.
  2. Open `/reset-password?token=invalid-token-12345`, submit a valid password.
- **Expected Result:** Rejected with HTTP 400 (`"Invalid or expired reset link"`).
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-27: Test Repeated (Reused) Reset Link
- **Test Scenario:** Confirm a reset token is strictly single-use.
- **Preconditions:** A valid reset token already used in TC-21.
- **Required Test Data:** The exact same `/reset-password?token=...` URL from TC-20.
- **Steps:**
  1. Reopen the already-used reset link.
  2. Enter a different password and click **Update password**.
- **Expected Result:** Rejected with HTTP 400 (`"Invalid or expired reset link"`). Password is not changed.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-28: Test Existing CV and Profile Preservation
- **Test Scenario:** Verify CVs and profile details survive Google claim, password setup, and password reset.
- **Preconditions:** TC-14 and TC-23 complete on `<UNVERIFIED_CLAIM_EMAIL>`.
- **Required Test Data:** None.
- **Steps:**
  1. Log in as `<UNVERIFIED_CLAIM_EMAIL>`.
  2. Visit `/candidate/resumes` and download `Pre-Claim CV`.
  3. Visit `/profile` and inspect headline/details.
- **Expected Result:** `Pre-Claim CV` downloads cleanly and `Pre-Claim Headline` is still present.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-29: Test Existing Application Preservation
- **Test Scenario:** Verify job applications remain intact after password reset.
- **Preconditions:** Candidate has at least one submitted application; completes Forgot/Reset Password.
- **Required Test Data:** Existing application from TC-05 or equivalent.
- **Steps:**
  1. Log in after password reset.
  2. Visit `/candidate/applications`.
- **Expected Result:** All previous applications remain listed with their original status and attached CV.
- **Actual Result:** Pending
- **Status:** Not Tested

### TC-30: Test Direct Backend API Access Without Email Verification
- **Test Scenario:** Confirm backend enforces email verification even if the frontend UI is bypassed.
- **Preconditions:** New unverified candidate account with an active CV and an active job ID.
- **Required Test Data:** Valid session cookie (`access_token`), `<JOB_ID>`, `<RESUME_ID>`.
- **Steps:**
  1. Send a direct HTTP request (e.g., via `curl` or Postman with cookies):
     ```bash
     curl -i -X POST http://localhost:8000/applications \
       -H "Content-Type: application/json" \
       -H "Cookie: access_token=<ACCESS_COOKIE>" \
       -d '{"job_id":"<JOB_ID>","resume_id":"<RESUME_ID>"}'
     ```
- **Expected Result:** Backend returns **HTTP 403 Forbidden** with `{"detail": "Verify your email before applying"}`. No application record is created.
- **Actual Result:** Pending
- **Status:** Not Tested

---

## 3. Additional Spot Checks

- **Verified Local + Google (Case B):** Register `<VERIFIED_BOTH_EMAIL>`, verify via email link, then click **Continue with Google**. Confirm it logs straight into `/dashboard` (no `/set-password`), and email/password login continues working afterwards.
- **Optional Password Setup From Profile:** For a Google-only user (`has_password = false`), open `/profile` and verify the **Set a Skillio password** card appears linking to `/forgot-password`.

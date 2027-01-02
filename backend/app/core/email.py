import logging
import re
import smtplib
from email.message import EmailMessage
from html import escape

from app.core.config import settings

logger = logging.getLogger(__name__)

_TOKEN_QUERY_RE = re.compile(r"(token=)[^&\s\"'<>]+", re.IGNORECASE)


def _redact_tokens(text: str) -> str:
    return _TOKEN_QUERY_RE.sub(r"\1[REDACTED]", text)


def _bulletproof_button(*, href: str, label: str) -> str:
    """Table-based CTA that survives common email clients."""
    safe_href = escape(href, quote=True)
    safe_label = escape(label)
    return f"""
<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="margin:24px 0;">
  <tr>
    <td align="center" bgcolor="#1E3A5F" style="border-radius:4px;">
      <a href="{safe_href}"
         target="_blank"
         style="display:inline-block;padding:12px 24px;font-family:Arial,Helvetica,sans-serif;
                font-size:16px;font-weight:bold;color:#ffffff;text-decoration:none;
                border-radius:4px;background-color:#1E3A5F;">
        {safe_label}
      </a>
    </td>
  </tr>
</table>
""".strip()


def build_password_reset_email(*, reset_url: str, expire_minutes: int) -> tuple[str, str, str]:
    subject = "Reset your Skillio password"
    text = (
        "We received a request to reset your Skillio password.\n\n"
        f"Open this link to choose a new password (expires in {expire_minutes} minutes):\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email.\n"
    )
    button = _bulletproof_button(href=reset_url, label="Reset password")
    html = f"""\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#FAFAF9;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#FAFAF9;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
               style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;padding:32px;
                      font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
          <tr><td style="font-size:22px;font-weight:bold;color:#1E3A5F;">Skillio</td></tr>
          <tr><td style="padding-top:20px;font-size:16px;line-height:1.5;">
            We received a request to reset your Skillio password.
          </td></tr>
          <tr><td style="padding-top:8px;font-size:14px;line-height:1.5;color:#475569;">
            This link expires in {expire_minutes} minutes.
          </td></tr>
          <tr><td>{button}</td></tr>
          <tr><td style="font-size:12px;line-height:1.5;color:#64748b;word-break:break-all;">
            If the button does not work, copy and paste this URL into your browser:<br/>
            {escape(reset_url)}
          </td></tr>
          <tr><td style="padding-top:24px;font-size:12px;color:#64748b;">
            If you did not request this, you can ignore this email.
          </td></tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html


def build_email_verification_email(
    *, verify_url: str, expire_hours: int
) -> tuple[str, str, str]:
    subject = "Verify your Skillio email"
    text = (
        "Welcome to Skillio.\n\n"
        f"Open this link to verify your email (expires in {expire_hours} hours):\n\n"
        f"{verify_url}\n\n"
        "If you did not create an account, you can ignore this email.\n"
    )
    button = _bulletproof_button(href=verify_url, label="Verify email")
    html = f"""\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#FAFAF9;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#FAFAF9;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
               style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;padding:32px;
                      font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
          <tr><td style="font-size:22px;font-weight:bold;color:#1E3A5F;">Skillio</td></tr>
          <tr><td style="padding-top:20px;font-size:16px;line-height:1.5;">
            Welcome to Skillio. Please verify your email address.
          </td></tr>
          <tr><td style="padding-top:8px;font-size:14px;line-height:1.5;color:#475569;">
            This link expires in {expire_hours} hours.
          </td></tr>
          <tr><td>{button}</td></tr>
          <tr><td style="font-size:12px;line-height:1.5;color:#64748b;word-break:break-all;">
            If the button does not work, copy and paste this URL into your browser:<br/>
            {escape(verify_url)}
          </td></tr>
          <tr><td style="padding-top:24px;font-size:12px;color:#64748b;">
            If you did not create an account, you can ignore this email.
          </td></tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html


def build_google_password_setup_email(
    *, reset_url: str, expire_minutes: int
) -> tuple[str, str, str]:
    subject = "Set a password for your Skillio account"
    text = (
        "You requested a password reset for your Skillio account.\n\n"
        "This account currently signs in with Google. You can also set a Skillio password "
        "using the link below (your Google sign-in will continue to work).\n\n"
        f"Open this link to set a password (expires in {expire_minutes} minutes):\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email.\n"
    )
    button = _bulletproof_button(href=reset_url, label="Set password")
    html = f"""\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#FAFAF9;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#FAFAF9;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
               style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;padding:32px;
                      font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
          <tr><td style="font-size:22px;font-weight:bold;color:#1E3A5F;">Skillio</td></tr>
          <tr><td style="padding-top:20px;font-size:16px;line-height:1.5;">
            Set a Skillio password for your account.
          </td></tr>
          <tr><td style="padding-top:8px;font-size:14px;line-height:1.5;color:#475569;">
            This account currently signs in with Google. Creating a password lets you sign in
            with either email and password or Google. This link expires in {expire_minutes} minutes.
          </td></tr>
          <tr><td>{button}</td></tr>
          <tr><td style="font-size:12px;line-height:1.5;color:#64748b;word-break:break-all;">
            If the button does not work, copy and paste this URL into your browser:<br/>
            {escape(reset_url)}
          </td></tr>
          <tr><td style="padding-top:24px;font-size:12px;color:#64748b;">
            If you did not request this, you can ignore this email.
          </td></tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html


def build_google_only_reset_email() -> tuple[str, str, str]:
    subject = "Skillio password reset"
    text = (
        "You requested a password reset, but this Skillio account signs in with Google.\n"
        "Use “Sign in with Google” on the login page instead.\n"
    )
    html = """\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#FAFAF9;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#FAFAF9;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
               style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;padding:32px;
                      font-family:Arial,Helvetica,sans-serif;color:#0f172a;">
          <tr><td style="font-size:22px;font-weight:bold;color:#1E3A5F;">Skillio</td></tr>
          <tr><td style="padding-top:20px;font-size:16px;line-height:1.5;">
            You requested a password reset, but this Skillio account signs in with Google.
          </td></tr>
          <tr><td style="padding-top:12px;font-size:14px;line-height:1.5;color:#475569;">
            Use <strong>Sign in with Google</strong> on the login page instead.
          </td></tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html


def send_email(*, to: str, subject: str, body: str, html: str | None = None) -> None:
    """Send multipart email via SMTP when configured; otherwise log for local dev."""
    if not settings.SMTP_HOST:
        logger.warning(
            "SMTP not configured — email for %s:\n%s\n%s",
            to,
            subject,
            _redact_tokens(body),
        )
        print(f"\n=== EMAIL (dev fallback) → {to} ===\n{subject}\n{body}\n=== END EMAIL ===\n")
        return

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as smtp:
        smtp.starttls()
        if settings.SMTP_USER:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)


def build_application_decision_email(
    *,
    job_title: str,
    company_name: str,
    resume_title: str,
    status_label: str,
    feedback_note: str | None = None,
) -> tuple[str, str, str]:
    applications_url = f"{settings.FRONTEND_URL.rstrip('/')}/candidate/applications"
    subject = f"Skillio — Update on your application for {job_title}"

    normalized_status = status_label.strip().lower()
    if normalized_status == "selected":
        accent_color = "#059669"
        badge_bg = "#ECFDF5"
        badge_text = "#065F46"
        badge_border = "#A7F3D0"
        headline = "Congratulations, you have been selected"
        intro = (
            f"Great news! Your application for {job_title} at {company_name} "
            "has been marked as Selected."
        )
    elif normalized_status == "rejected":
        accent_color = "#DC2626"
        badge_bg = "#FEF2F2"
        badge_text = "#991B1B"
        badge_border = "#FECACA"
        headline = "Application status update"
        intro = (
            f"Thank you for applying for {job_title} at {company_name}. "
            "After reviewing your application, the employer decided not to move forward at this time."
        )
    else:
        accent_color = "#1E3A5F"
        badge_bg = "#EFF6FF"
        badge_text = "#1E3A5F"
        badge_border = "#BFDBFE"
        headline = "Application status update"
        intro = (
            f"Your application for {job_title} at {company_name} has been updated "
            f"to {status_label}."
        )

    text_lines = [
        headline,
        "",
        intro,
        "",
        f"Job: {job_title}",
        f"Company: {company_name}",
        f"CV used: {resume_title}",
        f"Status: {status_label}",
    ]
    if feedback_note:
        text_lines.extend(["", f"Employer feedback: {feedback_note}"])
    text_lines.extend(["", f"View your applications: {applications_url}"])
    text = "\n".join(text_lines) + "\n"

    safe_job = escape(job_title)
    safe_company = escape(company_name)
    safe_cv = escape(resume_title)
    safe_status = escape(status_label)
    safe_headline = escape(headline)
    safe_intro = escape(intro)
    safe_url = escape(applications_url, quote=True)
    safe_display_url = escape(applications_url)
    button = _bulletproof_button(href=applications_url, label="View My Applications")

    feedback_html = ""
    if feedback_note:
        safe_feedback = escape(feedback_note).replace("\n", "<br/>")
        feedback_html = f"""
          <tr>
            <td style="padding:18px 32px 0 32px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                     style="background-color:#F8FAFC;border:1px solid #E2E8F0;border-left:4px solid {accent_color};border-radius:6px;">
                <tr>
                  <td style="padding:14px 16px;font-family:Arial,Helvetica,sans-serif;">
                    <div style="font-size:12px;font-weight:bold;color:#475569;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:6px;">
                      Employer feedback
                    </div>
                    <div style="font-size:14px;line-height:1.6;color:#0F172A;">
                      {safe_feedback}
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>"""

    html = f"""\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F3F4F6;font-family:Arial,Helvetica,sans-serif;-webkit-font-smoothing:antialiased;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#F3F4F6;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
               style="max-width:560px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="height:4px;background-color:{accent_color};font-size:0;line-height:0;">&nbsp;</td>
          </tr>
          <tr>
            <td style="padding:24px 32px 16px 32px;border-bottom:1px solid #F1F5F9;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td style="font-family:Arial,Helvetica,sans-serif;font-size:22px;font-weight:bold;color:#1E3A5F;">
                    Skillio
                  </td>
                  <td align="right">
                    <span style="display:inline-block;padding:5px 12px;background-color:{badge_bg};color:{badge_text};border:1px solid {badge_border};border-radius:999px;font-family:Arial,Helvetica,sans-serif;font-size:12px;font-weight:bold;">
                      {safe_status}
                    </span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;">
              <h1 style="margin:0 0 10px 0;font-size:20px;line-height:1.3;font-weight:bold;color:#0F172A;">
                {safe_headline}
              </h1>
              <p style="margin:0;font-size:14px;line-height:1.6;color:#475569;">
                {safe_intro}
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:20px 32px 0 32px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                     style="border:1px solid #E2E8F0;border-radius:8px;border-collapse:separate;">
                <tr>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#64748B;width:110px;border-bottom:1px solid #F1F5F9;">
                    Job
                  </td>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;font-weight:bold;color:#0F172A;border-bottom:1px solid #F1F5F9;">
                    {safe_job}
                  </td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#64748B;border-bottom:1px solid #F1F5F9;">
                    Company
                  </td>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#0F172A;border-bottom:1px solid #F1F5F9;">
                    {safe_company}
                  </td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#64748B;border-bottom:1px solid #F1F5F9;">
                    CV used
                  </td>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#0F172A;border-bottom:1px solid #F1F5F9;">
                    {safe_cv}
                  </td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#64748B;">
                    Status
                  </td>
                  <td style="padding:10px 14px;font-family:Arial,Helvetica,sans-serif;font-size:13px;font-weight:bold;color:{badge_text};">
                    {safe_status}
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          {feedback_html}
          <tr>
            <td style="padding:4px 32px 0 32px;">
              {button}
            </td>
          </tr>
          <tr>
            <td style="padding:0 32px 24px 32px;font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.5;color:#64748B;word-break:break-all;">
              If the button does not work, copy and paste this link into your browser:<br/>
              <a href="{safe_url}" style="color:#1E3A5F;text-decoration:underline;">{safe_display_url}</a>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 32px;background-color:#F8FAFC;border-top:1px solid #E2E8F0;font-family:Arial,Helvetica,sans-serif;font-size:11px;line-height:1.5;color:#94A3B8;text-align:center;">
              You received this email because you applied for a job on Skillio.<br/>
              Please do not reply directly to this automated message.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
    return subject, text, html


def send_application_decision_email(
    *,
    to: str,
    job_title: str,
    company_name: str,
    resume_title: str,
    status_label: str,
    feedback_note: str | None = None,
) -> None:
    """Send candidate decision email safely in the background (never raises)."""
    subject, text, html = build_application_decision_email(
        job_title=job_title,
        company_name=company_name,
        resume_title=resume_title,
        status_label=status_label,
        feedback_note=feedback_note,
    )
    try:
        send_email(to=to, subject=subject, body=text, html=html)
    except Exception:
        logger.exception("Failed to send application decision email to %s", to)

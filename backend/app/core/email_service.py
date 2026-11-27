import logging
import smtplib
import sys
from datetime import datetime, timezone
from email.message import EmailMessage
from app import config

logger = logging.getLogger("usi_bs.email")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

# In-memory log of sent emails (helpful for local dev outbox inspection & automated Pytest assertions)
EMAIL_OUTBOX_LOG: list[dict] = []


def is_smtp_configured() -> bool:
    return bool(config.SMTP_HOST)


def send_email_detailed(to_email: str, subject: str, body: str) -> tuple[str, str | None]:
    """
    Sends email via configured SMTP server (always active per SRS — never disabled).
    Supports STARTTLS (port 587) and implicit SSL (port 465 / SMTP_USE_SSL=true).
    If SMTP_HOST is empty, operates in safe local dev mode ('dev_logged') and prints to stdout.
    If SMTP fails, logs the error and returns ('failed', error_str) without raising (NFR-02).
    """
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    entry = {
        "sent_at": ts,
        "to": to_email,
        "subject": subject,
        "body": body,
        "status": "dev_logged",
        "error": None,
    }
    if not config.SMTP_HOST:
        logger.info("\n=== [DEV EMAIL OUTBOX] ===\nTo: %s\nSubject: %s\n%s\n==========================", to_email, subject, body)
        EMAIL_OUTBOX_LOG.append(entry)
        return "dev_logged", None

    msg = EmailMessage()
    msg["From"] = config.SMTP_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        use_ssl = config.SMTP_USE_SSL or config.SMTP_PORT == 465
        if use_ssl:
            with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
                if config.SMTP_USER and config.SMTP_PASSWORD:
                    server.login(config.SMTP_USER, config.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
                server.ehlo()
                if config.SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
                if config.SMTP_USER and config.SMTP_PASSWORD:
                    server.login(config.SMTP_USER, config.SMTP_PASSWORD)
                server.send_message(msg)
        entry["status"] = "sent"
        EMAIL_OUTBOX_LOG.append(entry)
        logger.info("SMTP email sent to %s (%s)", to_email, subject)
        return "sent", None
    except Exception as exc:
        err_msg = str(exc)
        logger.error("SMTP delivery failed to %s (%s): %s", to_email, subject, err_msg)
        entry["status"] = "failed"
        entry["error"] = err_msg
        EMAIL_OUTBOX_LOG.append(entry)
        return "failed", err_msg


def send_email(to_email: str, subject: str, body: str) -> str:
    status, _ = send_email_detailed(to_email, subject, body)
    return status

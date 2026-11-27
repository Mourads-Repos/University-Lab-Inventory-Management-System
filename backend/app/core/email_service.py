import logging
import smtplib
from email.message import EmailMessage
from app import config

logger = logging.getLogger("usi_bs.email")

# In-memory log of sent emails (helpful for local debugging & automated Pytest assertions)
EMAIL_OUTBOX_LOG: list[dict] = []


def send_email(to_email: str, subject: str, body: str) -> str:
    """
    Sends email via configured SMTP server (always active per SRS — never disabled).
    If SMTP_HOST is empty, operates in safe local dev mode ('dev_logged').
    If SMTP fails, logs the error and returns 'failed' without raising (NFR-02).
    """
    entry = {"to": to_email, "subject": subject, "body": body, "status": "dev_logged"}
    if not config.SMTP_HOST:
        logger.info("[DEV EMAIL] To=%s | Subject=%s | Body=%s", to_email, subject, body)
        EMAIL_OUTBOX_LOG.append(entry)
        return "dev_logged"

    msg = EmailMessage()
    msg["From"] = config.SMTP_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            if config.SMTP_USE_TLS:
                server.starttls()
            if config.SMTP_USER and config.SMTP_PASSWORD:
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
        entry["status"] = "sent"
        EMAIL_OUTBOX_LOG.append(entry)
        return "sent"
    except Exception as exc:
        logger.error("SMTP delivery failed to %s (%s): %s", to_email, subject, exc)
        entry["status"] = "failed"
        entry["error"] = str(exc)
        EMAIL_OUTBOX_LOG.append(entry)
        return "failed"

from sqlalchemy.orm import Session
from app.core.email_service import send_email, send_email_detailed
from app.models import Notification, User


def notify_user_with_status(
    db: Session,
    user: User,
    notif_type: str,
    title: str,
    message: str,
    related_type: str | None = None,
    related_id: int | None = None,
    create_in_app: bool = True,
) -> tuple[Notification | None, str, str | None]:
    """
    Shared «include» Send Notification / Alert behavior:
    - Always attempts SMTP email delivery (logs failure without blocking, NFR-02).
    - Saves an in-app Notification record for Students and Instructors.
    - Returns (Notification | None, email_status, email_error).
    """
    email_status, email_error = send_email_detailed(user.email, f"[USI-BS] {title}", message)
    notif = None
    if create_in_app and user.role in ("Student", "Instructor"):
        notif = Notification(
            user_id=user.id,
            type=notif_type,
            title=title,
            message=message,
            related_type=related_type,
            related_id=related_id,
            is_read=False,
            email_status=email_status,
        )
        db.add(notif)
    return notif, email_status, email_error


def notify_user(
    db: Session,
    user: User,
    notif_type: str,
    title: str,
    message: str,
    related_type: str | None = None,
    related_id: int | None = None,
    create_in_app: bool = True,
) -> Notification | None:
    notif, _, _ = notify_user_with_status(
        db, user, notif_type, title, message, related_type, related_id, create_in_app
    )
    return notif


def email_all_technicians(db: Session, subject: str, body: str) -> list[str]:
    """Emails all active Lab Technicians (e.g., on new request submission or low stock)."""
    techs = db.query(User).filter(User.role == "Technician", User.status == "Active").all()
    statuses = []
    for tech in techs:
        statuses.append(send_email(tech.email, f"[USI-BS] {subject}", body))
    return statuses

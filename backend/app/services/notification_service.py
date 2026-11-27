from sqlalchemy.orm import Session
from app.core.email_service import send_email
from app.models import Notification, User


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
    """
    Shared «include» Send Notification / Alert behavior:
    - Always attempts SMTP email delivery (logs failure without blocking, NFR-02).
    - Saves an in-app Notification record for Students and Instructors.
    """
    email_status = send_email(user.email, f"[USI-BS] {title}", message)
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
        return notif
    return None


def email_all_technicians(db: Session, subject: str, body: str) -> list[str]:
    """Emails all active Lab Technicians (e.g., on new request submission or low stock)."""
    techs = db.query(User).filter(User.role == "Technician", User.status == "Active").all()
    statuses = []
    for tech in techs:
        statuses.append(send_email(tech.email, f"[USI-BS] {subject}", body))
    return statuses

from sqlalchemy.orm import Session
from app.models import AuditLog, User


def write_audit(
    db: Session,
    actor: User | None,
    action: str,
    target: str,
    details: str,
) -> AuditLog:
    """Appends an immutable entry to audit_logs (NFR-14)."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else "System",
        action=action,
        target=target,
        details=details,
    )
    db.add(entry)
    return entry

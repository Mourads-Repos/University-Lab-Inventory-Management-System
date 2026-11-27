from datetime import date, timedelta
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.models import Item, Loan, Notification, Request, User, utcnow
from app.services.notification_service import notify_user
from app.services.settings_service import get_settings


def run_due_date_and_hold_maintenance(db: Session, today: date | None = None) -> dict:
    """
    Runs automated SRS lifecycle maintenance:
    1. Auto-expire uncollected Approved requests past hold_expires_at (pickup + hold_days),
       releasing reserved_quantity and notifying the requester (FR-10).
    2. Transition active 'On loan' records past due_date -> 'Overdue'.
    3. Send due-date reminders (reminder_before_due_days) and recurring overdue reminders
       (overdue_reminder_interval_days) without duplicates.
    """
    today = today or date.today()
    settings = get_settings(db)
    expired_count = 0
    overdue_marked = 0
    reminders_sent = 0

    # 1. Pick-up hold expiry
    expiring = db.query(Request).filter(
        Request.status == "Approved",
        Request.hold_expires_at.isnot(None),
        Request.hold_expires_at < today,
    ).all()
    for req in expiring:
        req.status = "Expired"
        item = db.get(Item, req.item_id)
        if item:
            item.reserved_quantity = max(0, item.reserved_quantity - req.quantity)
        student = db.get(User, req.student_id)
        if student:
            notify_user(
                db, student, "request_expired",
                f"Request {req.code} expired",
                f"Your approved request {req.code} was not collected within the pick-up hold period and has been cancelled automatically.",
                related_type="request", related_id=req.id,
            )
        write_audit(db, None, "Auto-expire request", req.code, f"Uncollected after hold period; released {req.quantity} unit(s)")
        expired_count += 1

    # 2. Mark past-due active loans as Overdue
    active_loans = db.query(Loan).filter(
        Loan.status == "On loan",
        Loan.due_date.isnot(None),
    ).all()
    for ln in active_loans:
        if ln.due_date < today:
            ln.status = "Overdue"
            overdue_marked += 1
        elif ln.due_date == today + timedelta(days=settings.reminder_before_due_days):
            # Send due-date reminder once
            already = db.query(Notification).filter(
                Notification.user_id == ln.borrower_id,
                Notification.type == "due_reminder",
                Notification.related_type == "loan",
                Notification.related_id == ln.id,
            ).first()
            if not already:
                borrower = db.get(User, ln.borrower_id)
                if borrower:
                    notify_user(
                        db, borrower, "due_reminder",
                        f"Loan {ln.code} due soon",
                        f"{ln.item.name if ln.item else 'Item'} (Loan {ln.code}) is due on {ln.due_date.isoformat()}. Please return it on time.",
                        related_type="loan", related_id=ln.id,
                    )
                    reminders_sent += 1

    # 3. Recurring overdue reminders based on overdue_reminder_interval_days
    now = utcnow()
    overdue_loans = db.query(Loan).filter(Loan.status == "Overdue").all()
    for ln in overdue_loans:
        should_remind = (
            ln.last_reminder_at is None
            or (now - ln.last_reminder_at) >= timedelta(days=settings.overdue_reminder_interval_days)
        )
        if should_remind and ln.due_date and ln.due_date < today:
            borrower = db.get(User, ln.borrower_id)
            if borrower:
                notify_user(
                    db, borrower, "overdue",
                    f"Overdue loan {ln.code}",
                    f"Loan {ln.code} ({ln.item.name if ln.item else 'Item'}) was due on {ln.due_date.isoformat()}. Please return it to the stockroom immediately.",
                    related_type="loan", related_id=ln.id,
                )
                ln.last_reminder_at = now
                reminders_sent += 1

    db.commit()
    return {
        "expired_requests": expired_count,
        "overdue_marked": overdue_marked,
        "reminders_sent": reminders_sent,
    }

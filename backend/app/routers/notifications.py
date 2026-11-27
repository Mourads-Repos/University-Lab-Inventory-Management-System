from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.database import get_db
from app.models import CourseQuota, Item, Loan, Notification, Request, User, utcnow
from app.services.notification_service import notify_user
from app.services.settings_service import get_settings
from app.services.stock_helpers import compute_item_stock

router = APIRouter(prefix="/api", tags=["4. Notifications & Operational Alerts"])


# -------------------- STUDENT & INSTRUCTOR NOTIFICATIONS (Screens 10 & 25) --------------------

@router.get("/notifications")
def list_notifications(
    filter_by: str = Query("all", alias="filter"),
    current_user: User = Depends(require_roles("Student", "Instructor")),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    unread_count = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).count()
    if filter_by == "unread":
        q = q.filter(Notification.is_read == False)
    items = q.order_by(Notification.created_at.desc()).all()
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "type": n.type,
                "title": n.title,
                "message": n.message,
                "related_type": n.related_type,
                "related_id": n.related_id,
                "is_read": n.is_read,
                "email_status": n.email_status,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ],
    }


@router.put("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(require_roles("Student", "Instructor")),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(
        Notification.id == notif_id,
        Notification.user_id == current_user.id,
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"message": "Notification marked as read."}


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(require_roles("Student", "Instructor")),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read."}


# -------------------- TECHNICIAN OPERATIONAL ALERTS (Screen 19; Admin gets 403!) --------------------

@router.get("/alerts")
def get_technician_alerts(
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    today = date.today()
    settings = get_settings(db)

    pending_borrow_issue = db.query(Request).filter(Request.status == "Pending").count()
    pending_quotas = db.query(CourseQuota).filter(CourseQuota.status == "Pending").count()
    pending_total = pending_borrow_issue + pending_quotas

    overdue_loans = (
        db.query(Loan)
        .options(joinedload(Loan.borrower), joinedload(Loan.item), joinedload(Loan.unit))
        .filter(Loan.status == "Overdue")
        .order_by(Loan.due_date.asc())
        .all()
    )
    overdue_list = []
    for ln in overdue_loans:
        days_late = max(1, (today - ln.due_date).days) if ln.due_date else 0
        overdue_list.append({
            "loan_id": ln.id,
            "loan_code": ln.code,
            "borrower_name": ln.borrower.full_name if ln.borrower else "",
            "borrower_university_id": ln.borrower.university_id if ln.borrower else "",
            "item_name": ln.item.name if ln.item else "",
            "serial_id": ln.unit.serial_id if ln.unit else None,
            "due_date": ln.due_date.isoformat() if ln.due_date else None,
            "days_late": days_late,
        })

    all_items = db.query(Item).options(joinedload(Item.units)).filter(Item.is_removed == False).all()
    low_stock_list = []
    for it in all_items:
        st = compute_item_stock(db, it, settings)
        if st["is_low_stock"]:
            low_stock_list.append({
                "item_id": it.id,
                "name": it.name,
                "type": it.type,
                "available": st["available"],
                "min_threshold": st["min_threshold"],
                "status_label": "Low stock",
            })

    new_req_alert_count = 1 if pending_total > 0 else 0
    total_open_alerts = new_req_alert_count + len(overdue_list) + len(low_stock_list)

    return {
        "total_open_alerts": total_open_alerts,
        "new_requests": {
            "total": pending_total,
            "borrow_issue_count": pending_borrow_issue,
            "quota_count": pending_quotas,
        },
        "overdue_loans": overdue_list,
        "low_stock_items": low_stock_list,
    }


@router.post("/alerts/overdue/{loan_id}/remind")
def send_overdue_reminder(
    loan_id: int,
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    ln = db.query(Loan).options(joinedload(Loan.borrower), joinedload(Loan.item), joinedload(Loan.unit)).filter(Loan.id == loan_id).first()
    if not ln:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if ln.status != "Overdue":
        raise HTTPException(status_code=409, detail="This loan is no longer overdue (it may have already been returned).")

    borrower = ln.borrower
    item_label = f"{ln.item.name} ({ln.unit.serial_id})" if ln.unit else (ln.item.name if ln.item else "Item")
    notif = notify_user(
        db,
        borrower,
        notif_type="overdue",
        title=f"Overdue return reminder — {ln.code}",
        message=f"Reminder from {tech.full_name}: {item_label} (Loan {ln.code}) was due on {ln.due_date.isoformat() if ln.due_date else ''}. Please return it to the stockroom.",
        related_type="loan",
        related_id=ln.id,
    )
    ln.last_reminder_at = utcnow()
    db.commit()
    return {
        "message": f"Overdue reminder sent to {borrower.full_name}.",
        "email_status": notif.email_status if notif else "dev_logged",
    }

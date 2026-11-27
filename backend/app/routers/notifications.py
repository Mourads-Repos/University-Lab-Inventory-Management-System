from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.database import get_db
from app.models import CourseQuota, EquipmentUnit, Item, Loan, Notification, Request, User, utcnow
from app.services.notification_service import notify_user
from app.services.settings_service import get_settings

router = APIRouter(prefix="/api", tags=["4. Notifications & Operational Alerts"])


def _compute_low_stock_fast(db: Session, default_threshold: int) -> list[dict]:
    """
    Fast SQL-aggregated low-stock check (2 lightweight queries instead of hydrating all EquipmentUnit objects).
    """
    avail_unit_counts = dict(
        db.query(EquipmentUnit.item_id, func.count(EquipmentUnit.id))
        .filter(EquipmentUnit.is_removed == False, EquipmentUnit.status == "Available")
        .group_by(EquipmentUnit.item_id)
        .all()
    )
    items = (
        db.query(
            Item.id,
            Item.name,
            Item.type,
            Item.quantity,
            Item.reserved_quantity,
            Item.min_threshold,
        )
        .filter(Item.is_removed == False)
        .all()
    )
    low_stock_list = []
    for item_id, name, item_type, qty, reserved_qty, min_thresh in items:
        eff_threshold = min_thresh if min_thresh is not None else default_threshold
        if item_type == "consumable":
            available = max(0, (qty or 0) - (reserved_qty or 0))
        else:
            phys_avail = avail_unit_counts.get(item_id, 0)
            available = max(0, phys_avail - (reserved_qty or 0))
        if available < eff_threshold:
            low_stock_list.append({
                "item_id": item_id,
                "name": name,
                "type": item_type,
                "available": available,
                "min_threshold": eff_threshold,
                "status_label": "Low stock",
            })
    return low_stock_list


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

@router.get("/alerts/count")
def get_technician_alerts_count(
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    """Lightweight badge-count endpoint for navigation bar."""
    settings = get_settings(db)
    pending_total = (
        db.query(func.count(Request.id)).filter(Request.status == "Pending").scalar() or 0
    ) + (
        db.query(func.count(CourseQuota.id)).filter(CourseQuota.status == "Pending").scalar() or 0
    )
    overdue_count = db.query(func.count(Loan.id)).filter(Loan.status == "Overdue").scalar() or 0
    low_stock_count = len(_compute_low_stock_fast(db, settings.default_low_stock_threshold))
    total_open_alerts = (1 if pending_total > 0 else 0) + overdue_count + low_stock_count
    return {"total_open_alerts": total_open_alerts}


@router.get("/alerts")
def get_technician_alerts(
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    today = date.today()
    settings = get_settings(db)

    pending_borrow_issue = db.query(func.count(Request.id)).filter(Request.status == "Pending").scalar() or 0
    pending_quotas = db.query(func.count(CourseQuota.id)).filter(CourseQuota.status == "Pending").scalar() or 0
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

    low_stock_list = _compute_low_stock_fast(db, settings.default_low_stock_threshold)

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

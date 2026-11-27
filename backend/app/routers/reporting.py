import csv
import io
from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.database import get_db
from app.models import AuditLog, Item, Loan, User

router = APIRouter(prefix="/api", tags=["5. Reporting & Immutable Audit Log"])

VALID_REPORT_TYPES = {"custody_history", "usage_frequency", "loss_breakage", "overdue_summary"}


def _parse_dates(from_date: date | None, to_date: date | None):
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=400, detail="'From' date cannot be later than 'To' date.")
    return from_date, to_date


def _build_report_rows(db: Session, report_type: str, from_date: date | None, to_date: date | None) -> tuple[list[str], list[dict]]:
    if report_type not in VALID_REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid report type.")
    _parse_dates(from_date, to_date)

    q = db.query(Loan).options(
        joinedload(Loan.borrower),
        joinedload(Loan.handler),
        joinedload(Loan.return_handler),
        joinedload(Loan.item),
        joinedload(Loan.unit),
    )
    if from_date:
        q = q.filter(Loan.checked_out_at >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        q = q.filter(Loan.checked_out_at <= datetime.combine(to_date, datetime.max.time()))

    loans = q.order_by(Loan.checked_out_at.desc()).all()

    if report_type == "custody_history":
        cols = ["Date", "Item", "Action", "User", "Technician", "Condition"]
        rows = []
        for ln in loans:
            item_ref = ln.unit.serial_id if ln.unit else (ln.item.name if ln.item else "")
            if ln.returned_at:
                rows.append({
                    "Date": ln.returned_at.strftime("%Y-%m-%d"),
                    "Item": item_ref,
                    "Action": ln.status,
                    "User": ln.borrower.full_name if ln.borrower else "",
                    "Technician": ln.return_handler.full_name if ln.return_handler else (ln.handler.full_name if ln.handler else ""),
                    "Condition": ln.return_condition or "Good",
                })
            else:
                rows.append({
                    "Date": ln.checked_out_at.strftime("%Y-%m-%d"),
                    "Item": item_ref,
                    "Action": "Issued" if ln.loan_type == "issue" else "Checked out",
                    "User": ln.borrower.full_name if ln.borrower else "",
                    "Technician": ln.handler.full_name if ln.handler else "",
                    "Condition": "Good",
                })
        return cols, rows

    if report_type == "usage_frequency":
        cols = ["Item", "Type", "Total Handoffs", "Total Units / Qty", "Currently Active"]
        agg: dict[int, dict] = {}
        for ln in loans:
            it = ln.item
            if not it:
                continue
            bucket = agg.setdefault(it.id, {
                "Item": it.name,
                "Type": it.type.capitalize(),
                "Total Handoffs": 0,
                "Total Units / Qty": 0,
                "Currently Active": 0,
            })
            bucket["Total Handoffs"] += 1
            bucket["Total Units / Qty"] += ln.quantity
            if ln.status in ("On loan", "Overdue"):
                bucket["Currently Active"] += ln.quantity
        rows = sorted(agg.values(), key=lambda x: x["Total Handoffs"], reverse=True)
        return cols, rows

    if report_type == "loss_breakage":
        cols = ["Date", "Loan", "Item", "Serial", "Borrower", "Condition", "Inspection Notes"]
        rows = [
            {
                "Date": (ln.returned_at or ln.checked_out_at).strftime("%Y-%m-%d"),
                "Loan": ln.code,
                "Item": ln.item.name if ln.item else "",
                "Serial": ln.unit.serial_id if ln.unit else "—",
                "Borrower": ln.borrower.full_name if ln.borrower else "",
                "Condition": ln.return_condition,
                "Inspection Notes": ln.inspection_notes or "",
            }
            for ln in loans
            if ln.return_condition in ("Damaged", "Needs maintenance", "Lost")
        ]
        return cols, rows

    # overdue_summary
    today = date.today()
    cols = ["Loan", "Borrower", "Item", "Serial", "Due Date", "Status", "Days Late"]
    rows = []
    for ln in loans:
        if ln.status in ("Overdue", "Returned late"):
            ref_day = ln.returned_at.date() if ln.returned_at else today
            days_late = max(0, (ref_day - ln.due_date).days) if ln.due_date else 0
            rows.append({
                "Loan": ln.code,
                "Borrower": ln.borrower.full_name if ln.borrower else "",
                "Item": ln.item.name if ln.item else "",
                "Serial": ln.unit.serial_id if ln.unit else "—",
                "Due Date": ln.due_date.isoformat() if ln.due_date else "—",
                "Status": ln.status,
                "Days Late": days_late,
            })
    return cols, rows


@router.get("/reports")
def generate_report(
    report_type: str = Query("custody_history", alias="type"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    cols, rows = _build_report_rows(db, report_type, from_date, to_date)
    return {"report_type": report_type, "columns": cols, "rows": rows, "total": len(rows)}


@router.get("/reports/export")
def export_report_csv(
    report_type: str = Query("custody_history", alias="type"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    cols, rows = _build_report_rows(db, report_type, from_date, to_date)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="usi_bs_{report_type}.csv"'},
    )


# -------------------- IMMUTABLE ADMIN AUDIT LOG (Screen 32; Read-Only — NFR-14) --------------------

def _query_audit_logs(db: Session, user_q: str, action: str, from_date: date | None, to_date: date | None):
    _parse_dates(from_date, to_date)
    q = db.query(AuditLog)
    if user_q.strip():
        q = q.filter(AuditLog.actor_name.ilike(f"%{user_q.strip()}%"))
    if action and action != "All":
        q = q.filter(AuditLog.action == action)
    if from_date:
        q = q.filter(AuditLog.created_at >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        q = q.filter(AuditLog.created_at <= datetime.combine(to_date, datetime.max.time()))
    return q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())


@router.get("/audit-log")
def list_audit_logs(
    user: str = Query(""),
    action: str = Query("All"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    limit: int = Query(500, ge=1, le=5000),
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    q = _query_audit_logs(db, user, action, from_date, to_date)
    entries = q.limit(limit).all()
    distinct_actions = [r[0] for r in db.query(AuditLog.action).distinct().order_by(AuditLog.action.asc()).all()]
    return {
        "actions": distinct_actions,
        "total": len(entries),
        "items": [
            {
                "id": e.id,
                "time": e.created_at.strftime("%Y-%m-%d %H:%M"),
                "user": e.actor_name,
                "action": e.action,
                "target": e.target,
                "details": e.details,
            }
            for e in entries
        ],
    }


@router.get("/audit-log/export")
def export_audit_log_csv(
    user: str = Query(""),
    action: str = Query("All"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    _parse_dates(from_date, to_date)
    q = db.query(
        AuditLog.created_at,
        AuditLog.actor_name,
        AuditLog.action,
        AuditLog.target,
        AuditLog.details,
    )
    if user.strip():
        q = q.filter(AuditLog.actor_name.ilike(f"%{user.strip()}%"))
    if action and action != "All":
        q = q.filter(AuditLog.action == action)
    if from_date:
        q = q.filter(AuditLog.created_at >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        q = q.filter(AuditLog.created_at <= datetime.combine(to_date, datetime.max.time()))
    rows = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).all()

    def _stream():
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Time", "User", "Action", "Target", "Details"])
        for idx, (created_at, actor_name, act, target, details) in enumerate(rows, start=1):
            ts = created_at.strftime("%Y-%m-%d %H:%M") if created_at else ""
            writer.writerow([ts, actor_name, act, target, details])
            if idx % 1000 == 0:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)
        rem = buf.getvalue()
        if rem:
            yield rem

    return StreamingResponse(
        _stream(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="usi_bs_audit_log.csv"'},
    )

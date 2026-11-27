import csv
import io
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.audit import write_audit
from app.core.security import require_roles
from app.database import atomic_write_tx, get_db
from app.models import CourseQuota, EquipmentUnit, Item, Loan, Request, User, utcnow
from app.services.notification_service import email_all_technicians, notify_user
from app.services.settings_service import get_settings
from app.services.stock_helpers import compute_item_stock

router = APIRouter(prefix="/api", tags=["3. Borrowing, Quotas, Check-out, Return & Loans"])

CONDITION_TO_UNIT_STATUS = {
    "Good": "Available",
    "Damaged": "Damaged",
    "Needs maintenance": "Under Maintenance",
    "Lost": "Decommissioned",
}


class RequestCreateIn(BaseModel):
    item_id: int
    quantity: int = Field(..., gt=0)
    pickup_date: date
    return_date: date | None = None
    course_purpose: str = Field(..., min_length=1, max_length=255)


class QuotaCreateIn(BaseModel):
    course: str = Field(..., min_length=1, max_length=180)
    item_id: int
    quantity: int = Field(..., gt=0)
    needed_from: date
    needed_until: date


class RejectIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=150)
    message: str = Field(..., min_length=1, max_length=1000)


class CheckoutConfirmIn(BaseModel):
    kind: str  # request, quota
    record_id: int
    quantity: int = Field(..., gt=0)
    serial_ids: list[str] = Field(default_factory=list)
    checkout_notes: str = ""


class ReturnConfirmIn(BaseModel):
    loan_id: int
    quantity: int = Field(..., gt=0)
    return_condition: str
    inspection_notes: str = ""


def _next_request_code(db: Session) -> str:
    max_id = db.query(func.max(Request.id)).scalar() or 0
    return f"R-{1050 + max_id + 1}"


def _next_quota_code(db: Session) -> str:
    max_id = db.query(func.max(CourseQuota.id)).scalar() or 0
    return f"Q-{210 + max_id + 1}"


def _next_loan_code(db: Session) -> str:
    max_id = db.query(func.max(Loan.id)).scalar() or 0
    return f"#{1050 + max_id + 1}"


def _serialize_request(r: Request) -> dict:
    return {
        "id": r.id,
        "code": r.code,
        "kind": "request",
        "request_type": r.request_type,
        "type_label": "Issue" if r.request_type == "issue" else "Borrow",
        "student_id": r.student_id,
        "requester_name": r.student.full_name if r.student else "",
        "requester_university_id": r.student.university_id if r.student else "",
        "item_id": r.item_id,
        "item_name": r.item.name if r.item else "",
        "item_type": r.item.type if r.item else "equipment",
        "quantity": r.quantity,
        "pickup_date": r.pickup_date.isoformat(),
        "return_date": r.return_date.isoformat() if r.return_date else None,
        "course_purpose": r.course_purpose,
        "status": r.status,
        "rejection_reason": r.rejection_reason,
        "rejection_message": r.rejection_message,
        "hold_expires_at": r.hold_expires_at.isoformat() if r.hold_expires_at else None,
        "created_at": r.created_at.isoformat(),
        "note": (
            "Collect at the stockroom"
            if r.status == "Approved"
            else (r.rejection_reason or "")
            if r.status == "Rejected"
            else ""
        ),
    }


def _serialize_quota(q: CourseQuota) -> dict:
    today = date.today()
    unreturned = max(0, q.issued_count - q.returned_count)
    overdue_count = unreturned if (q.status == "Approved" and q.needed_until < today and unreturned > 0) else 0
    note = ""
    if q.status == "Approved":
        note = "Collect at stockroom"
    elif q.status == "Completed":
        note = "All units returned"
    elif q.status == "Rejected":
        note = q.rejection_reason or ""
    return {
        "id": q.id,
        "code": q.code,
        "kind": "quota",
        "type_label": "Quota",
        "instructor_id": q.instructor_id,
        "requester_name": q.instructor.full_name if q.instructor else "",
        "requester_university_id": q.instructor.university_id if q.instructor else "",
        "course": q.course,
        "item_id": q.item_id,
        "item_name": q.item.name if q.item else "",
        "item_type": q.item.type if q.item else "equipment",
        "quantity": q.quantity,
        "needed_from": q.needed_from.isoformat(),
        "needed_until": q.needed_until.isoformat(),
        "pickup_date": q.needed_from.isoformat(),
        "return_date": q.needed_until.isoformat(),
        "status": q.status,
        "issued_count": q.issued_count,
        "returned_count": q.returned_count,
        "remaining_to_issue": max(0, q.quantity - q.issued_count),
        "overdue_count": overdue_count,
        "rejection_reason": q.rejection_reason,
        "rejection_message": q.rejection_message,
        "note": note,
        "created_at": q.created_at.isoformat(),
    }


def _serialize_loan(ln: Loan, include_timeline: bool = False) -> dict:
    today = date.today()
    days_late = 0
    if ln.due_date:
        if ln.status == "Overdue":
            days_late = max(0, (today - ln.due_date).days)
        elif ln.status == "Returned late" and ln.returned_at:
            days_late = max(0, (ln.returned_at.date() - ln.due_date).days)

    display_status = ln.status
    if ln.status == "On loan" and ln.due_date == today + timedelta(days=1):
        display_status = "Due tomorrow"

    data = {
        "id": ln.id,
        "code": ln.code,
        "loan_type": ln.loan_type,
        "borrower_id": ln.borrower_id,
        "borrower_name": ln.borrower.full_name if ln.borrower else "",
        "borrower_university_id": ln.borrower.university_id if ln.borrower else "",
        "item_id": ln.item_id,
        "item_name": ln.item.name if ln.item else "",
        "serial_id": ln.unit.serial_id if ln.unit else None,
        "quantity": ln.quantity,
        "returned_quantity": ln.returned_quantity,
        "remaining_to_return": max(0, ln.quantity - ln.returned_quantity),
        "borrowed_at": ln.checked_out_at.strftime("%Y-%m-%d"),
        "due_date": ln.due_date.isoformat() if ln.due_date else None,
        "returned_at": ln.returned_at.strftime("%Y-%m-%d") if ln.returned_at else None,
        "status": ln.status,
        "display_status": display_status,
        "days_late": days_late,
        "handled_by": ln.handler.full_name if ln.handler else "",
        "return_handled_by": ln.return_handler.full_name if ln.return_handler else None,
        "checkout_notes": ln.checkout_notes or "",
        "return_condition": ln.return_condition,
        "inspection_notes": ln.inspection_notes or "",
        "quota_code": ln.quota.code if ln.quota else None,
    }
    if include_timeline:
        req_date = ln.request.created_at.strftime("%Y-%m-%d") if ln.request else (ln.quota.created_at.strftime("%Y-%m-%d") if ln.quota else ln.checked_out_at.strftime("%Y-%m-%d"))
        app_date = ln.request.decided_at.strftime("%Y-%m-%d") if (ln.request and ln.request.decided_at) else (ln.quota.decided_at.strftime("%Y-%m-%d") if (ln.quota and ln.quota.decided_at) else ln.checked_out_at.strftime("%Y-%m-%d"))
        data["timeline"] = [
            {"label": "Requested", "date": req_date, "done": True},
            {"label": "Approved", "date": app_date, "done": True},
            {"label": "Checked out", "date": ln.checked_out_at.strftime("%Y-%m-%d"), "done": True},
            {"label": "Due", "date": ln.due_date.isoformat() if ln.due_date else "—", "done": ln.returned_at is not None},
            {"label": "Returned", "date": ln.returned_at.strftime("%Y-%m-%d") if ln.returned_at else "—", "done": ln.returned_at is not None},
        ]
    return data


# -------------------- STUDENT REQUESTS (Screens 5, 6, 9 — UC-04) --------------------

@router.post("/requests", status_code=201)
def submit_student_request(
    payload: RequestCreateIn,
    student: User = Depends(require_roles("Student")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == payload.item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Selected item is no longer available in the catalog.")

    settings = get_settings(db)
    stock = compute_item_stock(db, item, settings)
    today = date.today()

    if payload.quantity > stock["available"]:
        raise HTTPException(
            status_code=400,
            detail=f"Requested quantity ({payload.quantity}) exceeds available stock ({stock['available']}).",
        )
    if payload.pickup_date < today:
        raise HTTPException(status_code=400, detail="Pickup date cannot be in the past.")

    req_type = "issue" if item.type == "consumable" else "borrow"
    ret_date = None
    if req_type == "borrow":
        if not payload.return_date:
            raise HTTPException(status_code=400, detail="Return date is required for reusable equipment.")
        if payload.return_date < payload.pickup_date:
            raise HTTPException(status_code=400, detail="Return date cannot be earlier than pickup date.")
        max_days = stock["max_loan_days"] or settings.default_max_loan_days
        if (payload.return_date - payload.pickup_date).days > max_days:
            raise HTTPException(
                status_code=400,
                detail=f"Loan duration exceeds the maximum allowed period of {max_days} days.",
            )
        ret_date = payload.return_date

    # Enforce max active loans & approved requests per student (Screen 31)
    active_loans_cnt = db.query(Loan).filter(
        Loan.borrower_id == student.id,
        Loan.status.in_(["On loan", "Overdue"]),
    ).count()
    approved_reqs_cnt = db.query(Request).filter(
        Request.student_id == student.id,
        Request.status == "Approved",
    ).count()
    if (active_loans_cnt + approved_reqs_cnt + 1) > settings.max_active_loans_and_approved:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum active loans and approved requests limit ({settings.max_active_loans_and_approved}) reached.",
        )

    req = Request(
        code=_next_request_code(db),
        student_id=student.id,
        item_id=item.id,
        request_type=req_type,
        quantity=payload.quantity,
        pickup_date=payload.pickup_date,
        return_date=ret_date,
        course_purpose=payload.course_purpose.strip(),
        status="Pending",
    )
    db.add(req)
    db.flush()
    write_audit(db, student, "Submit request", req.code, f"{req_type.capitalize()} {item.name} × {req.quantity}")
    db.commit()
    db.refresh(req)

    # «include» Send Notification / Alert (New-request alert on Screen 19 is live + email technicians)
    email_all_technicians(
        db,
        f"New {req_type} request {req.code}",
        f"{student.full_name} ({student.university_id}) submitted {req.code} for {item.name} × {req.quantity} (pickup {req.pickup_date.isoformat()}).",
    )
    return _serialize_request(req)


@router.get("/requests/mine")
def list_my_requests(
    student: User = Depends(require_roles("Student")),
    db: Session = Depends(get_db),
):
    reqs = (
        db.query(Request)
        .options(joinedload(Request.item), joinedload(Request.student))
        .filter(Request.student_id == student.id, Request.status != "Fulfilled")
        .order_by(Request.created_at.desc())
        .all()
    )
    return {"items": [_serialize_request(r) for r in reqs]}


@router.post("/requests/{req_id}/cancel")
def cancel_student_request(
    req_id: int,
    student: User = Depends(require_roles("Student")),
    db: Session = Depends(get_db),
):
    req = db.query(Request).filter(Request.id == req_id, Request.student_id == student.id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")
    if req.status != "Pending":
        raise HTTPException(status_code=409, detail=f"Only Pending requests can be cancelled (current status: {req.status}).")
    req.status = "Cancelled"
    write_audit(db, student, "Cancel request", req.code, f"{student.full_name} cancelled pending request {req.code}")
    db.commit()
    return {"message": f"Request {req.code} cancelled.", "status": req.status}


# -------------------- INSTRUCTOR COURSE QUOTAS (Screens 23, 24 — UC-06) --------------------

@router.post("/quotas", status_code=201)
def submit_course_quota(
    payload: QuotaCreateIn,
    instructor: User = Depends(require_roles("Instructor")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == payload.item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Selected kit/item not found.")
    today = date.today()
    if payload.needed_from < today:
        raise HTTPException(status_code=400, detail="'Needed from' date cannot be in the past.")
    if payload.needed_until < payload.needed_from:
        raise HTTPException(status_code=400, detail="'Needed until' date cannot be earlier than 'Needed from'.")

    quota = CourseQuota(
        code=_next_quota_code(db),
        instructor_id=instructor.id,
        course=payload.course.strip(),
        item_id=item.id,
        quantity=payload.quantity,
        needed_from=payload.needed_from,
        needed_until=payload.needed_until,
        status="Pending",
    )
    db.add(quota)
    db.flush()
    write_audit(db, instructor, "Submit quota", quota.code, f"{quota.course} — {item.name} × {quota.quantity}")
    db.commit()
    db.refresh(quota)

    email_all_technicians(
        db,
        f"New course quota request {quota.code}",
        f"{instructor.full_name} requested {item.name} × {quota.quantity} for {quota.course} ({quota.needed_from} to {quota.needed_until}).",
    )
    return _serialize_quota(quota)


@router.get("/quotas/mine")
def list_my_quotas(
    instructor: User = Depends(require_roles("Instructor")),
    db: Session = Depends(get_db),
):
    quotas = (
        db.query(CourseQuota)
        .options(joinedload(CourseQuota.item), joinedload(CourseQuota.instructor))
        .filter(CourseQuota.instructor_id == instructor.id)
        .order_by(CourseQuota.created_at.desc())
        .all()
    )
    return {"items": [_serialize_quota(q) for q in quotas]}


@router.post("/quotas/{quota_id}/cancel")
def cancel_course_quota(
    quota_id: int,
    instructor: User = Depends(require_roles("Instructor")),
    db: Session = Depends(get_db),
):
    quota = db.query(CourseQuota).filter(CourseQuota.id == quota_id, CourseQuota.instructor_id == instructor.id).first()
    if not quota:
        raise HTTPException(status_code=404, detail="Course quota not found.")
    if quota.status != "Pending":
        raise HTTPException(status_code=409, detail=f"Only Pending quotas can be cancelled (current status: {quota.status}).")
    quota.status = "Cancelled"
    write_audit(db, instructor, "Cancel quota", quota.code, f"{instructor.full_name} cancelled pending quota {quota.code}")
    db.commit()
    return {"message": f"Course quota {quota.code} cancelled.", "status": quota.status}


# -------------------- TECHNICIAN DASHBOARD & REQUESTS QUEUE (Screens 11, 12 — UC-08) --------------------

@router.get("/technician/dashboard")
def technician_dashboard(
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    today = date.today()
    settings = get_settings(db)

    pending_reqs = (
        db.query(Request)
        .options(joinedload(Request.student), joinedload(Request.item))
        .filter(Request.status == "Pending")
        .order_by(Request.created_at.desc())
        .all()
    )
    pending_quotas = (
        db.query(CourseQuota)
        .options(joinedload(CourseQuota.instructor), joinedload(CourseQuota.item))
        .filter(CourseQuota.status == "Pending")
        .order_by(CourseQuota.created_at.desc())
        .all()
    )

    combined = [_serialize_request(r) for r in pending_reqs] + [_serialize_quota(q) for q in pending_quotas]
    combined.sort(key=lambda x: x["created_at"], reverse=True)

    active_loans_count = db.query(Loan).filter(Loan.status.in_(["On loan", "Overdue"])).count()
    overdue_loans = (
        db.query(Loan)
        .options(joinedload(Loan.borrower), joinedload(Loan.item), joinedload(Loan.unit))
        .filter(Loan.status == "Overdue")
        .order_by(Loan.due_date.asc())
        .all()
    )
    all_items = db.query(Item).options(joinedload(Item.units)).filter(Item.is_removed == False).all()
    low_stock_count = sum(1 for it in all_items if compute_item_stock(db, it, settings)["is_low_stock"])

    return {
        "counts": {
            "pending_requests": len(combined),
            "active_loans": active_loans_count,
            "overdue": len(overdue_loans),
            "low_stock": low_stock_count,
        },
        "latest_pending": combined[:5],
        "recently_overdue": [
            {
                "loan_id": ln.id,
                "loan_code": ln.code,
                "borrower": ln.borrower.full_name if ln.borrower else "",
                "item": f"{ln.item.name} {ln.unit.serial_id}" if ln.unit else (ln.item.name if ln.item else ""),
                "due_date": ln.due_date.isoformat() if ln.due_date else None,
                "days_late": max(1, (today - ln.due_date).days) if ln.due_date else 0,
            }
            for ln in overdue_loans[:5]
        ],
    }


@router.get("/technician/requests")
def list_pending_requests_queue(
    tab: str = Query("all"),  # all, borrow_issue, quota
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    reqs = (
        db.query(Request)
        .options(joinedload(Request.student), joinedload(Request.item))
        .filter(Request.status == "Pending")
        .order_by(Request.created_at.desc())
        .all()
    )
    quotas = (
        db.query(CourseQuota)
        .options(joinedload(CourseQuota.instructor), joinedload(CourseQuota.item))
        .filter(CourseQuota.status == "Pending")
        .order_by(CourseQuota.created_at.desc())
        .all()
    )
    req_list = [_serialize_request(r) for r in reqs]
    quota_list = [_serialize_quota(q) for q in quotas]

    if tab == "borrow_issue":
        items = req_list
    elif tab == "quota":
        items = quota_list
    else:
        items = sorted(req_list + quota_list, key=lambda x: x["created_at"], reverse=True)

    return {
        "counts": {
            "all": len(req_list) + len(quota_list),
            "borrow_issue": len(req_list),
            "quota": len(quota_list),
        },
        "items": items,
    }


@router.post("/technician/requests/{kind}/{record_id}/approve")
def approve_request_or_quota(
    kind: str,
    record_id: int,
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    if kind not in ("request", "quota"):
        raise HTTPException(status_code=400, detail="Kind must be 'request' or 'quota'.")

    with atomic_write_tx(db):
        settings = get_settings(db)
        if kind == "request":
            req = db.query(Request).options(joinedload(Request.student)).filter(Request.id == record_id).first()
            if not req:
                raise HTTPException(status_code=404, detail="Request not found.")
            if req.status != "Pending":
                raise HTTPException(status_code=409, detail=f"Request {req.code} is no longer Pending (status: {req.status}).")
            item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == req.item_id, Item.is_removed == False).first()
            if not item:
                raise HTTPException(status_code=404, detail="Requested item no longer exists.")

            stock = compute_item_stock(db, item, settings)
            if req.quantity > stock["available"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"Insufficient stock to approve {req.code}: requested {req.quantity}, available {stock['available']}.",
                )

            item.reserved_quantity += req.quantity
            req.status = "Approved"
            req.decided_by = tech.id
            req.decided_at = utcnow()
            req.hold_expires_at = req.pickup_date + timedelta(days=settings.pickup_hold_days)
            write_audit(db, tech, "Approve request", req.code, f"{item.name} × {req.quantity} for {req.student.full_name}")
            requester = req.student
            code = req.code
            item_name = item.name
            qty = req.quantity
            pickup_str = req.pickup_date.isoformat()
            rel_type, rel_id = "request", req.id
        else:
            quota = db.query(CourseQuota).options(joinedload(CourseQuota.instructor)).filter(CourseQuota.id == record_id).first()
            if not quota:
                raise HTTPException(status_code=404, detail="Course quota not found.")
            if quota.status != "Pending":
                raise HTTPException(status_code=409, detail=f"Quota {quota.code} is no longer Pending (status: {quota.status}).")
            item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == quota.item_id, Item.is_removed == False).first()
            if not item:
                raise HTTPException(status_code=404, detail="Requested item no longer exists.")

            stock = compute_item_stock(db, item, settings)
            if quota.quantity > stock["available"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"Insufficient stock to approve {quota.code}: requested {quota.quantity}, available {stock['available']}.",
                )

            item.reserved_quantity += quota.quantity
            quota.status = "Approved"
            quota.decided_by = tech.id
            quota.decided_at = utcnow()
            write_audit(db, tech, "Approve quota", quota.code, f"{quota.course}: {item.name} × {quota.quantity} for {quota.instructor.full_name}")
            requester = quota.instructor
            code = quota.code
            item_name = item.name
            qty = quota.quantity
            pickup_str = f"{quota.needed_from.isoformat()} – {quota.needed_until.isoformat()}"
            rel_type, rel_id = "quota", quota.id

    # Notification + Email outside lock so SMTP never blocks SQLite lock (NFR-01, NFR-02)
    notif = notify_user(
        db,
        requester,
        notif_type=f"{rel_type}_approved",
        title=f"{code} approved",
        message=f"{code} approved — {item_name} (×{qty}) is reserved and ready for pick-up ({pickup_str}).",
        related_type=rel_type,
        related_id=rel_id,
    )
    db.commit()
    return {"message": f"{code} approved and stock reserved.", "email_status": notif.email_status if notif else "dev_logged"}


@router.post("/technician/requests/{kind}/{record_id}/reject")
def reject_request_or_quota(
    kind: str,
    record_id: int,
    payload: RejectIn,
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    if kind not in ("request", "quota"):
        raise HTTPException(status_code=400, detail="Kind must be 'request' or 'quota'.")
    reason = payload.reason.strip()
    msg = payload.message.strip()
    if not reason or not msg:
        raise HTTPException(status_code=400, detail="Both rejection reason and explanation message are required.")

    if kind == "request":
        req = db.query(Request).options(joinedload(Request.student), joinedload(Request.item)).filter(Request.id == record_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Request not found.")
        if req.status != "Pending":
            raise HTTPException(status_code=409, detail=f"Request {req.code} is no longer Pending.")
        req.status = "Rejected"
        req.rejection_reason = reason
        req.rejection_message = msg
        req.decided_by = tech.id
        req.decided_at = utcnow()
        write_audit(db, tech, "Reject request", req.code, f"Rejected ({reason}): {msg}")
        requester, code, rel_type, rel_id = req.student, req.code, "request", req.id
    else:
        quota = db.query(CourseQuota).options(joinedload(CourseQuota.instructor), joinedload(CourseQuota.item)).filter(CourseQuota.id == record_id).first()
        if not quota:
            raise HTTPException(status_code=404, detail="Course quota not found.")
        if quota.status != "Pending":
            raise HTTPException(status_code=409, detail=f"Quota {quota.code} is no longer Pending.")
        quota.status = "Rejected"
        quota.rejection_reason = reason
        quota.rejection_message = msg
        quota.decided_by = tech.id
        quota.decided_at = utcnow()
        write_audit(db, tech, "Reject quota", quota.code, f"Rejected ({reason}): {msg}")
        requester, code, rel_type, rel_id = quota.instructor, quota.code, "quota", quota.id

    notif = notify_user(
        db,
        requester,
        notif_type=f"{rel_type}_rejected",
        title=f"{code} rejected",
        message=f"{code} was rejected ({reason}). Explanation: {msg}",
        related_type=rel_type,
        related_id=rel_id,
    )
    db.commit()
    return {"message": f"{code} rejected and requester notified.", "email_status": notif.email_status if notif else "dev_logged"}


# -------------------- DEDICATED CHECK-OUT / ISSUE PROCESSING (Screen 13 — UC-09) --------------------

@router.get("/checkout/queue")
def list_checkout_queue(
    q: str = Query(""),
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    reqs = (
        db.query(Request)
        .options(joinedload(Request.student), joinedload(Request.item).joinedload(Item.units))
        .filter(Request.status == "Approved")
        .order_by(Request.pickup_date.asc())
        .all()
    )
    quotas = (
        db.query(CourseQuota)
        .options(joinedload(CourseQuota.instructor), joinedload(CourseQuota.item).joinedload(Item.units))
        .filter(CourseQuota.status == "Approved")
        .order_by(CourseQuota.needed_from.asc())
        .all()
    )

    items = []
    for r in reqs:
        d = _serialize_request(r)
        d["available_serials"] = [u.serial_id for u in r.item.units if not u.is_removed and u.status == "Available"] if r.item and r.item.type == "equipment" else []
        d["remaining_quantity"] = r.quantity
        items.append(d)
    for qt in quotas:
        if qt.issued_count < qt.quantity:
            d = _serialize_quota(qt)
            d["available_serials"] = [u.serial_id for u in qt.item.units if not u.is_removed and u.status == "Available"] if qt.item and qt.item.type == "equipment" else []
            d["remaining_quantity"] = qt.quantity - qt.issued_count
            items.append(d)

    if q.strip():
        needle = q.strip().lower()
        items = [
            x for x in items
            if needle in x["code"].lower()
            or needle in x["requester_name"].lower()
            or needle in x["requester_university_id"].lower()
            or needle in x["item_name"].lower()
            or any(needle in s.lower() for s in x["available_serials"])
        ]

    return {"items": items}


@router.post("/checkout/confirm")
def confirm_checkout_or_issue(
    payload: CheckoutConfirmIn,
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    if payload.kind not in ("request", "quota"):
        raise HTTPException(status_code=400, detail="Kind must be 'request' or 'quota'.")

    created_codes = []
    with atomic_write_tx(db):
        if payload.kind == "request":
            req = db.query(Request).options(joinedload(Request.student), joinedload(Request.item).joinedload(Item.units)).filter(Request.id == payload.record_id).first()
            if not req:
                raise HTTPException(status_code=404, detail="Approved request not found.")
            if req.status != "Approved":
                raise HTTPException(status_code=409, detail=f"Request {req.code} is not Approved (status: {req.status}).")
            if payload.quantity != req.quantity:
                raise HTTPException(status_code=400, detail=f"Quantity must match approved quantity ({req.quantity}).")

            item = req.item
            if item.type == "consumable":
                if item.quantity < req.quantity:
                    raise HTTPException(status_code=409, detail="Insufficient consumable stock.")
                item.quantity -= req.quantity
                item.reserved_quantity = max(0, item.reserved_quantity - req.quantity)
                req.status = "Fulfilled"
                ln = Loan(
                    code=_next_loan_code(db),
                    request_id=req.id,
                    borrower_id=req.student_id,
                    item_id=item.id,
                    unit_id=None,
                    quantity=req.quantity,
                    loan_type="issue",
                    checked_out_by=tech.id,
                    due_date=None,
                    status="Issued",
                    checkout_notes=payload.checkout_notes.strip(),
                )
                db.add(ln)
                db.flush()
                created_codes.append(ln.code)
                write_audit(db, tech, "Issue consumable", ln.code, f"Issued {item.name} × {req.quantity} to {req.student.full_name}")
            else:
                serials = [s.strip() for s in payload.serial_ids if s.strip()]
                if len(serials) != req.quantity:
                    raise HTTPException(status_code=400, detail=f"Please assign exactly {req.quantity} unit serial ID(s).")
                if len(set(serials)) != len(serials):
                    raise HTTPException(status_code=400, detail="Duplicate serial IDs provided.")
                units = []
                for sid in serials:
                    u = db.query(EquipmentUnit).filter(
                        EquipmentUnit.serial_id == sid,
                        EquipmentUnit.item_id == item.id,
                        EquipmentUnit.is_removed == False,
                    ).first()
                    if not u or u.status != "Available":
                        raise HTTPException(status_code=400, detail=f"Serial ID '{sid}' is invalid or not Available for {item.name}.")
                    units.append(u)

                item.reserved_quantity = max(0, item.reserved_quantity - req.quantity)
                req.status = "Fulfilled"
                for u in units:
                    u.status = "Loaned"
                    ln = Loan(
                        code=_next_loan_code(db),
                        request_id=req.id,
                        borrower_id=req.student_id,
                        item_id=item.id,
                        unit_id=u.id,
                        quantity=1,
                        loan_type="loan",
                        checked_out_by=tech.id,
                        due_date=req.return_date,
                        status="On loan",
                        checkout_notes=payload.checkout_notes.strip(),
                    )
                    db.add(ln)
                    db.flush()
                    created_codes.append(ln.code)
                    write_audit(db, tech, "Check-out", f"Loan {ln.code}", f"{item.name} {u.serial_id} to {req.student.full_name}, due {req.return_date}")
        else:
            quota = db.query(CourseQuota).options(joinedload(CourseQuota.instructor), joinedload(CourseQuota.item).joinedload(Item.units)).filter(CourseQuota.id == payload.record_id).first()
            if not quota:
                raise HTTPException(status_code=404, detail="Approved course quota not found.")
            if quota.status != "Approved":
                raise HTTPException(status_code=409, detail=f"Course quota {quota.code} is not Approved.")
            remaining = quota.quantity - quota.issued_count
            if payload.quantity > remaining:
                raise HTTPException(status_code=400, detail=f"Quantity ({payload.quantity}) exceeds remaining quota to issue ({remaining}).")

            item = quota.item
            if item.type == "consumable":
                if item.quantity < payload.quantity:
                    raise HTTPException(status_code=409, detail="Insufficient consumable stock.")
                item.quantity -= payload.quantity
                item.reserved_quantity = max(0, item.reserved_quantity - payload.quantity)
                quota.issued_count += payload.quantity
                if quota.issued_count >= quota.quantity:
                    quota.status = "Completed"
                ln = Loan(
                    code=_next_loan_code(db),
                    quota_id=quota.id,
                    borrower_id=quota.instructor_id,
                    item_id=item.id,
                    unit_id=None,
                    quantity=payload.quantity,
                    loan_type="issue",
                    checked_out_by=tech.id,
                    due_date=None,
                    status="Issued",
                    checkout_notes=payload.checkout_notes.strip(),
                )
                db.add(ln)
                db.flush()
                created_codes.append(ln.code)
                write_audit(db, tech, "Issue quota consumable", quota.code, f"Issued {item.name} × {payload.quantity} for {quota.course}")
            else:
                serials = [s.strip() for s in payload.serial_ids if s.strip()]
                if len(serials) != payload.quantity:
                    raise HTTPException(status_code=400, detail=f"Please assign {payload.quantity} unit serial ID(s) for this handoff.")
                if len(set(serials)) != len(serials):
                    raise HTTPException(status_code=400, detail="Duplicate serial IDs provided.")
                units = []
                for sid in serials:
                    u = db.query(EquipmentUnit).filter(
                        EquipmentUnit.serial_id == sid,
                        EquipmentUnit.item_id == item.id,
                        EquipmentUnit.is_removed == False,
                    ).first()
                    if not u or u.status != "Available":
                        raise HTTPException(status_code=400, detail=f"Serial ID '{sid}' is invalid or not Available for {item.name}.")
                    units.append(u)

                item.reserved_quantity = max(0, item.reserved_quantity - payload.quantity)
                quota.issued_count += payload.quantity
                for u in units:
                    u.status = "Loaned"
                    ln = Loan(
                        code=_next_loan_code(db),
                        quota_id=quota.id,
                        borrower_id=quota.instructor_id,
                        item_id=item.id,
                        unit_id=u.id,
                        quantity=1,
                        loan_type="quota",
                        checked_out_by=tech.id,
                        due_date=quota.needed_until,
                        status="On loan",
                        checkout_notes=payload.checkout_notes.strip(),
                    )
                    db.add(ln)
                    db.flush()
                    created_codes.append(ln.code)
                    write_audit(db, tech, "Check-out quota", f"Loan {ln.code}", f"{quota.code} ({quota.course}): {item.name} {u.serial_id} to {quota.instructor.full_name}")

    return {"message": "Check-out / issue confirmed.", "loan_codes": created_codes}


# -------------------- DEDICATED RETURN PROCESSING (Screen 14 — UC-10) --------------------

@router.get("/returns/active")
def list_active_returns(
    q: str = Query(""),
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    loans = (
        db.query(Loan)
        .options(joinedload(Loan.borrower), joinedload(Loan.item), joinedload(Loan.unit), joinedload(Loan.handler), joinedload(Loan.quota))
        .filter(Loan.status.in_(["On loan", "Overdue"]))
        .order_by(Loan.due_date.asc())
        .all()
    )
    items = [_serialize_loan(ln) for ln in loans]
    if q.strip():
        needle = q.strip().lower()
        items = [
            x for x in items
            if needle in x["code"].lower()
            or needle in x["borrower_name"].lower()
            or needle in x["borrower_university_id"].lower()
            or needle in x["item_name"].lower()
            or (x["serial_id"] and needle in x["serial_id"].lower())
            or (x["quota_code"] and needle in x["quota_code"].lower())
        ]
    return {"items": items}


@router.post("/returns/confirm")
def confirm_return(
    payload: ReturnConfirmIn,
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    if payload.return_condition not in CONDITION_TO_UNIT_STATUS:
        raise HTTPException(status_code=400, detail="Return condition must be Good, Damaged, Needs maintenance, or Lost.")

    with atomic_write_tx(db):
        ln = (
            db.query(Loan)
            .options(joinedload(Loan.borrower), joinedload(Loan.item), joinedload(Loan.unit), joinedload(Loan.quota))
            .filter(Loan.id == payload.loan_id)
            .first()
        )
        if not ln:
            raise HTTPException(status_code=404, detail="Active loan not found.")
        if ln.status not in ("On loan", "Overdue"):
            raise HTTPException(status_code=409, detail=f"Loan {ln.code} cannot be returned (status: {ln.status}).")
        remaining = ln.quantity - ln.returned_quantity
        if payload.quantity > remaining:
            raise HTTPException(status_code=400, detail=f"Quantity returned ({payload.quantity}) exceeds unreturned quantity ({remaining}).")

        now = utcnow()
        today = date.today()
        new_unit_status = CONDITION_TO_UNIT_STATUS[payload.return_condition]

        ln.returned_quantity += payload.quantity
        ln.return_condition = payload.return_condition
        ln.inspection_notes = payload.inspection_notes.strip()
        ln.returned_by = tech.id
        if ln.returned_quantity >= ln.quantity:
            ln.returned_at = now
            ln.status = "Returned late" if (ln.due_date and today > ln.due_date) else "Returned"

        if ln.unit:
            ln.unit.status = new_unit_status
            if payload.inspection_notes.strip():
                ln.unit.condition_notes = payload.inspection_notes.strip()

        if ln.quota:
            ln.quota.returned_count += payload.quantity
            if ln.quota.returned_count >= ln.quota.quantity and ln.quota.issued_count >= ln.quota.quantity:
                ln.quota.status = "Completed"

        target_str = ln.unit.serial_id if ln.unit else ln.code
        write_audit(
            db, tech, f"Return ({payload.return_condition})", target_str,
            f"Loan {ln.code} returned by {ln.borrower.full_name} — unit status: {new_unit_status}",
        )

    return {
        "message": f"Return confirmed for {ln.code} ({payload.return_condition} → {new_unit_status}).",
        "loan_status": ln.status,
        "unit_status": new_unit_status,
    }


# -------------------- MY LOANS, BORROW LOG & LOAN DETAILS (Screens 7, 8, 15, 16 — UC-05) --------------------

@router.get("/loans/mine")
def list_my_loans(
    student: User = Depends(require_roles("Student")),
    db: Session = Depends(get_db),
):
    loans = (
        db.query(Loan)
        .options(joinedload(Loan.item), joinedload(Loan.unit), joinedload(Loan.handler), joinedload(Loan.borrower))
        .filter(Loan.borrower_id == student.id, Loan.status.in_(["On loan", "Overdue"]))
        .order_by(Loan.due_date.asc())
        .all()
    )
    return {"items": [_serialize_loan(ln) for ln in loans]}


def _query_borrow_log(db: Session, q: str, status_filter: str, from_date: date | None, to_date: date | None):
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=400, detail="'From' date cannot be later than 'To' date.")
    query = db.query(Loan).options(
        joinedload(Loan.borrower),
        joinedload(Loan.item),
        joinedload(Loan.unit),
        joinedload(Loan.handler),
        joinedload(Loan.return_handler),
        joinedload(Loan.quota),
    )
    if status_filter and status_filter != "All":
        query = query.filter(Loan.status == status_filter)
    if from_date:
        query = query.filter(Loan.checked_out_at >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        query = query.filter(Loan.checked_out_at <= datetime.combine(to_date, datetime.max.time()))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.join(User, Loan.borrower_id == User.id).join(Item, Loan.item_id == Item.id).outerjoin(EquipmentUnit, Loan.unit_id == EquipmentUnit.id).filter(
            or_(
                User.full_name.ilike(like),
                User.university_id.ilike(like),
                Item.name.ilike(like),
                EquipmentUnit.serial_id.ilike(like),
                Loan.code.ilike(like),
            )
        )
    return query.order_by(Loan.checked_out_at.desc(), Loan.id.desc())


@router.get("/borrow-log")
def list_borrow_log(
    q: str = Query(""),
    status: str = Query("All"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    query = _query_borrow_log(db, q, status, from_date, to_date)
    total = query.count()
    loans = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_serialize_loan(ln) for ln in loans],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/borrow-log/export")
def export_borrow_log_csv(
    q: str = Query(""),
    status: str = Query("All"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    tech: User = Depends(require_roles("Technician")),
    db: Session = Depends(get_db),
):
    loans = _query_borrow_log(db, q, status, from_date, to_date).all()

    def _stream():
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Loan", "Borrower", "Item", "Serial", "Qty", "Borrowed", "Due", "Returned", "Status", "Handled by"])
        for idx, ln in enumerate(loans, start=1):
            writer.writerow([
                ln.code,
                f"{ln.borrower.full_name} ({ln.borrower.university_id})" if ln.borrower else "",
                ln.item.name if ln.item else "",
                ln.unit.serial_id if ln.unit else "—",
                ln.quantity,
                ln.checked_out_at.strftime("%Y-%m-%d"),
                ln.due_date.isoformat() if ln.due_date else "—",
                ln.returned_at.strftime("%Y-%m-%d") if ln.returned_at else "—",
                ln.status,
                ln.handler.full_name if ln.handler else "",
            ])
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
        headers={"Content-Disposition": 'attachment; filename="usi_bs_borrow_log.csv"'},
    )


@router.get("/loans/{loan_id}")
def get_loan_details(
    loan_id: int,
    current_user: User = Depends(require_roles("Student", "Technician")),
    db: Session = Depends(get_db),
):
    ln = (
        db.query(Loan)
        .options(
            joinedload(Loan.borrower),
            joinedload(Loan.item),
            joinedload(Loan.unit),
            joinedload(Loan.handler),
            joinedload(Loan.return_handler),
            joinedload(Loan.request),
            joinedload(Loan.quota),
        )
        .filter(Loan.id == loan_id)
        .first()
    )
    if not ln:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if current_user.role == "Student" and ln.borrower_id != current_user.id:
        raise HTTPException(status_code=403, detail="Students can view only their own loans.")
    return _serialize_loan(ln, include_timeline=True)

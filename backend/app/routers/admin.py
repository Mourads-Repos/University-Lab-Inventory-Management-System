import csv
import io
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app import config
from app.core.audit import write_audit
from app.core.email_service import EMAIL_OUTBOX_LOG, is_smtp_configured
from app.core.security import generate_temp_password, hash_password, require_roles
from app.database import get_db
from app.models import CourseQuota, Loan, Request, UniversityRecord, User, utcnow
from app.services.notification_service import notify_user, notify_user_with_status
from app.services.settings_service import get_settings

router = APIRouter(prefix="/api/admin", tags=["6. User & System Administration"])

VALID_ROLES = {"Student", "Instructor", "Technician", "Administrator"}
VALID_STATUSES = {"Active", "Inactive"}


class UserCreateIn(BaseModel):
    university_id: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    role: str
    status: str = "Active"
    temp_password: str | None = None


class UserUpdateIn(BaseModel):
    university_id: str | None = None
    full_name: str | None = None
    email: EmailStr | None = None
    role: str | None = None
    status: str | None = None


class UserStatusIn(BaseModel):
    status: str


class RosterRowIn(BaseModel):
    university_id: str
    full_name: str
    email: EmailStr
    role: str = "Student"


class RosterConfirmIn(BaseModel):
    rows: list[RosterRowIn]
    create_accounts: bool = False


class SettingsUpdateIn(BaseModel):
    default_max_loan_days: int = Field(..., gt=0, le=365)
    pickup_hold_days: int = Field(..., gt=0, le=60)
    max_active_loans_and_approved: int = Field(..., gt=0, le=100)
    reminder_before_due_days: int = Field(..., gt=0, le=60)
    default_low_stock_threshold: int = Field(..., gt=0, le=10000)
    overdue_reminder_interval_days: int = Field(..., gt=0, le=60)
    allow_profile_photo_upload: bool = True


def _user_dict(u: User) -> dict:
    return {
        "id": u.id,
        "university_id": u.university_id,
        "full_name": u.full_name,
        "email": u.email,
        "role": u.role,
        "status": u.status,
        "avatar_url": f"/uploads/{u.avatar_path}" if u.avatar_path else None,
        "created_at": u.created_at.isoformat(),
    }


def _check_blocking_items_for_deactivation(db: Session, user_id: int) -> list[str]:
    blockers = []
    active_loans = db.query(Loan).filter(
        Loan.borrower_id == user_id,
        Loan.status.in_(["On loan", "Overdue"]),
    ).all()
    for ln in active_loans:
        blockers.append(f"Active loan {ln.code} ({ln.status})")
    approved_reqs = db.query(Request).filter(
        Request.student_id == user_id,
        Request.status == "Approved",
    ).all()
    for rq in approved_reqs:
        blockers.append(f"Approved request {rq.code} waiting for pick-up")
    active_quotas = db.query(CourseQuota).filter(
        CourseQuota.instructor_id == user_id,
        CourseQuota.status == "Approved",
    ).all()
    for qt in active_quotas:
        blockers.append(f"Approved course quota {qt.code} ({qt.course})")
    return blockers


@router.get("/users")
def list_users(
    q: str = Query("", description="Search by name, email, or university ID"),
    role: str = Query("All"),
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(User.full_name.ilike(like), User.email.ilike(like), User.university_id.ilike(like))
        )
    if role and role != "All":
        query = query.filter(User.role == role)
    users = query.order_by(User.full_name.asc()).all()
    return {"items": [_user_dict(u) for u in users], "total": len(users)}


@router.get("/users/generate-password")
def generate_password_endpoint(admin: User = Depends(require_roles("Administrator"))):
    return {"temp_password": generate_temp_password()}


@router.get("/university-records/verify")
def verify_university_id(
    university_id: str = Query(..., min_length=1),
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    rec = db.query(UniversityRecord).filter(
        UniversityRecord.university_id == university_id.strip()
    ).first()
    if not rec:
        return {"found": False, "record": None}
    return {
        "found": True,
        "record": {
            "university_id": rec.university_id,
            "full_name": rec.full_name,
            "email": rec.email,
            "role": rec.role,
        },
    }


@router.get("/users/{user_id}")
def get_user(
    user_id: int,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return _user_dict(user)


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreateIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role selected.")
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status selected.")

    univ_id = payload.university_id.strip()
    email = payload.email.strip().lower()
    if db.query(User).filter(User.university_id == univ_id).first():
        raise HTTPException(status_code=409, detail="University ID already exists.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="University email already exists.")

    temp_pwd = (payload.temp_password or "").strip() or generate_temp_password()
    if len(temp_pwd) < 8:
        raise HTTPException(status_code=400, detail="Temporary password must be at least 8 characters.")

    user = User(
        university_id=univ_id,
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(temp_pwd),
        role=payload.role,
        status=payload.status,
    )
    db.add(user)
    db.flush()
    write_audit(db, admin, "Create account", user.university_id, f"{user.full_name} (Role: {user.role})")
    db.commit()
    db.refresh(user)

    # Always automatically email temporary password (FR-21; resilient to SMTP outage per NFR-02)
    _, email_status, email_error = notify_user_with_status(
        db,
        user,
        notif_type="account_created",
        title="Your USI-BS Account Credentials",
        message=(
            f"Hello {user.full_name},\n\nAn administrator has created your USI-BS account.\n"
            f"Email: {user.email}\nRole: {user.role}\nTemporary password: {temp_pwd}\n\n"
            "You may sign in immediately and optionally change your password anytime on Screen 3 (Profile & Security)."
        ),
        create_in_app=False,
    )
    if email_status == "sent":
        msg = f"Account created and temporary password emailed to {user.email}."
    elif email_status == "dev_logged":
        msg = (
            f"Account created for {user.email}. SMTP is not configured in backend/.env — "
            f"credentials were logged to the Dev Email Outbox (Temporary password: {temp_pwd})."
        )
    else:
        msg = (
            f"Account created for {user.email}, but SMTP delivery failed ({email_error}). "
            f"The error was logged (Temporary password: {temp_pwd})."
        )
    return {
        "user": _user_dict(user),
        "email_status": email_status,
        "smtp_configured": is_smtp_configured(),
        "email_error": email_error,
        "dev_temp_password": temp_pwd if email_status != "sent" else None,
        "message": msg,
    }


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if payload.role is not None and payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role.")
    if payload.status is not None and payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status.")

    if payload.status == "Inactive" and user.status == "Active":
        if user.id == admin.id:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own admin account.")
        blockers = _check_blocking_items_for_deactivation(db, user.id)
        if blockers:
            raise HTTPException(
                status_code=409,
                detail={"message": "User cannot be deactivated until all active loans and approved requests are returned.", "blockers": blockers},
            )

    if payload.university_id and payload.university_id.strip() != user.university_id:
        if db.query(User).filter(User.university_id == payload.university_id.strip(), User.id != user.id).first():
            raise HTTPException(status_code=409, detail="University ID already exists.")
        user.university_id = payload.university_id.strip()

    if payload.email and payload.email.strip().lower() != user.email:
        if db.query(User).filter(User.email == payload.email.strip().lower(), User.id != user.id).first():
            raise HTTPException(status_code=409, detail="University email already exists.")
        user.email = payload.email.strip().lower()

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        user.role = payload.role
    if payload.status is not None:
        user.status = payload.status

    write_audit(db, admin, "Update account", user.university_id, f"Updated {user.full_name} (Role: {user.role}, Status: {user.status})")
    db.commit()
    db.refresh(user)
    return {"user": _user_dict(user), "message": "Account updated."}


@router.put("/users/{user_id}/status")
def toggle_user_status(
    user_id: int,
    payload: UserStatusIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Status must be Active or Inactive.")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.status == "Inactive":
        if user.id == admin.id:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own admin account.")
        blockers = _check_blocking_items_for_deactivation(db, user.id)
        if blockers:
            raise HTTPException(
                status_code=409,
                detail={"message": "Cannot deactivate user with active loans or approved requests.", "blockers": blockers},
            )
    user.status = payload.status
    action = "Deactivate account" if payload.status == "Inactive" else "Activate account"
    write_audit(db, admin, action, user.university_id, f"{user.full_name} set to {user.status}")
    db.commit()
    return {"user": _user_dict(user), "message": f"Account set to {user.status}."}


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(
    user_id: int,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    new_temp = generate_temp_password()
    user.password_hash = hash_password(new_temp)
    write_audit(db, admin, "Reset password", user.university_id, f"Admin reset temporary password for {user.full_name}")
    db.commit()

    _, email_status, email_error = notify_user_with_status(
        db,
        user,
        notif_type="password_reset",
        title="Temporary Password Reset",
        message=(
            f"Hello {user.full_name},\n\nAn administrator has reset your USI-BS password.\n"
            f"New temporary password: {new_temp}\n\nYou may optionally change it anytime on Screen 3."
        ),
        create_in_app=False,
    )
    if email_status == "sent":
        msg = f"New temporary password generated and emailed to {user.email}."
    elif email_status == "dev_logged":
        msg = (
            f"Password reset for {user.email}. SMTP is not configured in backend/.env — "
            f"logged to Dev Email Outbox (New temporary password: {new_temp})."
        )
    else:
        msg = (
            f"Password reset for {user.email}, but SMTP delivery failed ({email_error}). "
            f"(New temporary password: {new_temp})."
        )
    return {
        "message": msg,
        "email_status": email_status,
        "smtp_configured": is_smtp_configured(),
        "dev_temp_password": new_temp if email_status != "sent" else None,
    }


@router.post("/users/import-roster/preview")
async def preview_roster_csv(
    file: UploadFile = File(...),
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    try:
        text_content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV file is empty or missing headers.")

    norm_fields = {f.strip().lower(): f for f in reader.fieldnames}
    required = ["university_id", "full_name", "email", "role"]
    # Accept either 'email' or 'university_email'
    if "university_email" in norm_fields and "email" not in norm_fields:
        norm_fields["email"] = norm_fields["university_email"]

    missing = [r for r in required if r not in norm_fields]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV missing required columns: {', '.join(missing)}. Expected: university_id, full_name, university_email, role.",
        )

    valid_rows = []
    errors = []
    seen_ids = set()
    seen_emails = set()

    for idx, row in enumerate(reader, start=2):
        uid = (row.get(norm_fields["university_id"]) or "").strip()
        name = (row.get(norm_fields["full_name"]) or "").strip()
        email = (row.get(norm_fields["email"]) or "").strip().lower()
        role = (row.get(norm_fields["role"]) or "Student").strip()

        row_errs = []
        if not uid:
            row_errs.append("Missing university_id")
        if not name:
            row_errs.append("Missing full_name")
        if not email or "@" not in email:
            row_errs.append("Invalid email")
        if role not in VALID_ROLES:
            row_errs.append(f"Invalid role '{role}'")
        if uid in seen_ids:
            row_errs.append("Duplicate university_id in CSV")
        if email in seen_emails:
            row_errs.append("Duplicate email in CSV")

        if row_errs:
            errors.append({"row": idx, "university_id": uid, "email": email, "errors": row_errs})
        else:
            seen_ids.add(uid)
            seen_emails.add(email)
            valid_rows.append({"university_id": uid, "full_name": name, "email": email, "role": role})

    return {
        "valid_rows": valid_rows,
        "errors": errors,
        "valid_count": len(valid_rows),
        "error_count": len(errors),
    }


@router.post("/users/import-roster/confirm")
def confirm_roster_import(
    payload: RosterConfirmIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    records_upserted = 0
    accounts_created = 0
    skipped_existing = 0

    for row in payload.rows:
        if row.role not in VALID_ROLES:
            continue
        uid = row.university_id.strip()
        email = row.email.strip().lower()
        existing_rec = db.query(UniversityRecord).filter(UniversityRecord.university_id == uid).first()
        if existing_rec:
            existing_rec.full_name = row.full_name.strip()
            existing_rec.email = email
            existing_rec.role = row.role
            existing_rec.imported_at = utcnow()
        else:
            db.add(UniversityRecord(university_id=uid, full_name=row.full_name.strip(), email=email, role=row.role))
        records_upserted += 1

        if payload.create_accounts:
            exists = db.query(User).filter(or_(User.university_id == uid, User.email == email)).first()
            if exists:
                skipped_existing += 1
            else:
                temp_pwd = generate_temp_password()
                new_u = User(
                    university_id=uid,
                    full_name=row.full_name.strip(),
                    email=email,
                    password_hash=hash_password(temp_pwd),
                    role=row.role,
                    status="Active",
                )
                db.add(new_u)
                db.flush()
                notify_user(
                    db,
                    new_u,
                    notif_type="account_created",
                    title="Your USI-BS Account Credentials",
                    message=f"Hello {new_u.full_name},\n\nYour USI-BS account has been created.\nEmail: {new_u.email}\nTemporary password: {temp_pwd}",
                    create_in_app=False,
                )
                accounts_created += 1

    write_audit(
        db, admin, "Import roster", "University Records",
        f"Imported {records_upserted} roster records; created {accounts_created} accounts (skipped {skipped_existing} existing)",
    )
    db.commit()
    return {
        "records_upserted": records_upserted,
        "accounts_created": accounts_created,
        "skipped_existing": skipped_existing,
        "message": f"Imported {records_upserted} records ({accounts_created} new accounts created).",
    }


@router.get("/settings")
def read_settings(
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    s = get_settings(db)
    return {
        "default_max_loan_days": s.default_max_loan_days,
        "pickup_hold_days": s.pickup_hold_days,
        "max_active_loans_and_approved": s.max_active_loans_and_approved,
        "reminder_before_due_days": s.reminder_before_due_days,
        "default_low_stock_threshold": s.default_low_stock_threshold,
        "overdue_reminder_interval_days": s.overdue_reminder_interval_days,
        "allow_profile_photo_upload": s.allow_profile_photo_upload,
        "email_delivery_always_active": True,
    }


@router.put("/settings")
def update_settings(
    payload: SettingsUpdateIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    if payload.reminder_before_due_days > payload.default_max_loan_days:
        raise HTTPException(
            status_code=400,
            detail="Reminder before due date cannot exceed the default maximum loan period.",
        )
    s = get_settings(db)
    s.default_max_loan_days = payload.default_max_loan_days
    s.pickup_hold_days = payload.pickup_hold_days
    s.max_active_loans_and_approved = payload.max_active_loans_and_approved
    s.reminder_before_due_days = payload.reminder_before_due_days
    s.default_low_stock_threshold = payload.default_low_stock_threshold
    s.overdue_reminder_interval_days = payload.overdue_reminder_interval_days
    s.allow_profile_photo_upload = payload.allow_profile_photo_upload
    s.updated_at = utcnow()
    write_audit(
        db, admin, "Update settings", "System Settings",
        f"max_loan={s.default_max_loan_days}d, hold={s.pickup_hold_days}d, max_active={s.max_active_loans_and_approved}, low_stock={s.default_low_stock_threshold}",
    )
    db.commit()
    return {"message": "System settings saved.", "settings": read_settings(admin, db)}


@router.get("/email-outbox")
def get_email_outbox(
    limit: int = Query(50, ge=1, le=200),
    admin: User = Depends(require_roles("Administrator")),
):
    """Returns SMTP delivery status and recent email outbox records for troubleshooting & local dev."""
    recent = list(reversed(EMAIL_OUTBOX_LOG[-limit:]))
    return {
        "smtp_configured": is_smtp_configured(),
        "smtp_host": config.SMTP_HOST or None,
        "smtp_port": config.SMTP_PORT,
        "smtp_from": config.SMTP_FROM,
        "items": recent,
    }

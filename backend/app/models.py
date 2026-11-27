from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# 1. Users
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    university_id = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(200), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False)  # Student, Instructor, Technician, Administrator
    status = Column(String(16), nullable=False, default="Active")  # Active, Inactive
    avatar_path = Column(String(300), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


# 2. Password Reset Tokens (single-use, expiring)
class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User")


# 3. University Student/Staff Records (CSV Roster, read-only for Verify ID)
class UniversityRecord(Base):
    __tablename__ = "university_records"

    id = Column(Integer, primary_key=True, index=True)
    university_id = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(200), nullable=False)
    role = Column(String(32), nullable=False, default="Student")
    imported_at = Column(DateTime, nullable=False, default=utcnow)


# 4. Categories (Hierarchical)
class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("name", "parent_id", name="uq_category_name_parent"),)

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    parent_id = Column(Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True, index=True)

    parent = relationship("Category", remote_side=[id], backref="children")


# 5. Catalog Items (Equipment definitions + Consumables)
class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(180), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    type = Column(String(20), nullable=False)  # equipment, consumable
    quantity = Column(Integer, nullable=False, default=0)  # consumables only; equipment count derived from units
    reserved_quantity = Column(Integer, nullable=False, default=0)  # approved pending pick-up
    min_threshold = Column(Integer, nullable=True)  # NULL -> system_settings.default_low_stock_threshold
    max_loan_days = Column(Integer, nullable=True)  # NULL -> system_settings.default_max_loan_days
    description = Column(Text, nullable=True, default="")
    photo_path = Column(String(300), nullable=True)
    is_removed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    category = relationship("Category")
    units = relationship("EquipmentUnit", back_populates="item", cascade="all, delete-orphan")


# 6. Serialized Physical Equipment Units
class EquipmentUnit(Base):
    __tablename__ = "equipment_units"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    serial_id = Column(String(80), unique=True, nullable=False, index=True)
    status = Column(String(32), nullable=False, default="Available")  # Available, Loaned, Damaged, Under Maintenance, Decommissioned
    condition_notes = Column(Text, nullable=True, default="")
    is_removed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    item = relationship("Item", back_populates="units")


# 7. Student Borrow / Consumable Issue Requests
class Request(Base):
    __tablename__ = "requests"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False, index=True)  # e.g. R-1041
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    request_type = Column(String(16), nullable=False)  # borrow, issue
    quantity = Column(Integer, nullable=False, default=1)
    pickup_date = Column(Date, nullable=False)
    return_date = Column(Date, nullable=True)  # NULL for consumables
    course_purpose = Column(String(255), nullable=False, default="")
    status = Column(String(24), nullable=False, default="Pending")  # Pending, Approved, Rejected, Cancelled, Expired, Fulfilled
    rejection_reason = Column(String(150), nullable=True)
    rejection_message = Column(Text, nullable=True)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    hold_expires_at = Column(Date, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    student = relationship("User", foreign_keys=[student_id])
    decider = relationship("User", foreign_keys=[decided_by])
    item = relationship("Item")


# 8. Instructor Course Kit Quotas
class CourseQuota(Base):
    __tablename__ = "course_quotas"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False, index=True)  # e.g. Q-201
    instructor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    course = Column(String(180), nullable=False)  # Free-text course code & title (Screen 23)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    needed_from = Column(Date, nullable=False)
    needed_until = Column(Date, nullable=False)
    status = Column(String(24), nullable=False, default="Pending")  # Pending, Approved, Rejected, Cancelled, Completed
    issued_count = Column(Integer, nullable=False, default=0)
    returned_count = Column(Integer, nullable=False, default=0)
    rejection_reason = Column(String(150), nullable=True)
    rejection_message = Column(Text, nullable=True)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    instructor = relationship("User", foreign_keys=[instructor_id])
    decider = relationship("User", foreign_keys=[decided_by])
    item = relationship("Item")


# 9. Active Loans, Consumable Issues & Loan History
class Loan(Base):
    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False, index=True)  # e.g. #1042
    request_id = Column(Integer, ForeignKey("requests.id"), nullable=True, index=True)
    quota_id = Column(Integer, ForeignKey("course_quotas.id"), nullable=True, index=True)
    borrower_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False, index=True)
    unit_id = Column(Integer, ForeignKey("equipment_units.id"), nullable=True, index=True)
    quantity = Column(Integer, nullable=False, default=1)
    returned_quantity = Column(Integer, nullable=False, default=0)
    loan_type = Column(String(16), nullable=False)  # loan, issue, quota
    checked_out_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    checked_out_at = Column(DateTime, nullable=False, default=utcnow)
    due_date = Column(Date, nullable=True)  # NULL for consumables
    returned_at = Column(DateTime, nullable=True)
    returned_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(24), nullable=False, default="On loan")  # On loan, Issued, Overdue, Returned, Returned late
    checkout_notes = Column(Text, nullable=True, default="")
    return_condition = Column(String(32), nullable=True)  # Good, Damaged, Needs maintenance, Lost
    inspection_notes = Column(Text, nullable=True, default="")
    last_reminder_at = Column(DateTime, nullable=True)

    borrower = relationship("User", foreign_keys=[borrower_id])
    handler = relationship("User", foreign_keys=[checked_out_by])
    return_handler = relationship("User", foreign_keys=[returned_by])
    item = relationship("Item")
    unit = relationship("EquipmentUnit")
    request = relationship("Request")
    quota = relationship("CourseQuota")


# 10. Notifications (In-App + Email status)
class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(40), nullable=False)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    related_type = Column(String(24), nullable=True)  # loan, request, quota
    related_id = Column(Integer, nullable=True)
    is_read = Column(Boolean, nullable=False, default=False)
    email_status = Column(String(24), nullable=False, default="dev_logged")  # sent, failed, dev_logged
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User")


# 11. System Settings (Singleton row id=1; email delivery always active)
class SystemSettings(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, default=1)
    default_max_loan_days = Column(Integer, nullable=False, default=7)
    pickup_hold_days = Column(Integer, nullable=False, default=2)
    max_active_loans_and_approved = Column(Integer, nullable=False, default=5)
    reminder_before_due_days = Column(Integer, nullable=False, default=1)
    default_low_stock_threshold = Column(Integer, nullable=False, default=10)
    overdue_reminder_interval_days = Column(Integer, nullable=False, default=3)
    allow_profile_photo_upload = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


# 12. Immutable Audit Log (Append-only — NFR-14)
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_name = Column(String(150), nullable=False)
    action = Column(String(80), nullable=False, index=True)
    target = Column(String(120), nullable=False)
    details = Column(Text, nullable=False)

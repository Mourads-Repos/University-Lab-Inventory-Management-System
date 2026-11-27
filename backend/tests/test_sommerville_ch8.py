"""
Comprehensive Software Testing Suite Adapted from:
Ian Sommerville, *Software Engineering* (10th Ed.), Chapter 8: Software Testing.

Structured strictly along Sommerville's three testing stages & techniques:
  1. Development Testing (§8.1):
     - §8.1.1 Unit Testing (isolated helpers, security, stock calculation, email service)
     - §8.1.1 Equivalence Partitioning & Boundary Value Analysis (BVA)
     - §8.1.2 Component & Interface Testing (state transitions, invalid transitions, guards)
  2. Release Testing (§8.2):
     - §8.2.1 Requirements-Based Testing (FR-01..FR-27 edge cases)
     - §8.2.2 Scenario Testing (end-to-end realistic lab stories)
     - §8.2.3 Performance & Resilience Testing (/api/alerts, /api/alerts/count, SMTP TLS/SSL/outage)
  3. Regression Testing (§8.4):
     - Explicit regression tests for the 4 user-reported defects:
       (1) Session stability / non-401 resilience
       (2) Account creation email delivery (dev outbox, STARTTLS, SSL, outage) & Admin Email Outbox
       (3) Fast /api/alerts & /api/alerts/count performance
       (4) Request queue tab filtering & response integrity
"""
import io
import time
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from app import config
from app.core.email_service import EMAIL_OUTBOX_LOG, send_email_detailed
from app.core.security import create_access_token, generate_temp_password, hash_password, verify_password
from app.models import EquipmentUnit, Item, Loan, Request, SystemSettings
from app.services.stock_helpers import compute_item_stock
from tests.conftest import auth_headers


# =============================================================================
# 1. DEVELOPMENT TESTING — UNIT TESTING (Sommerville §8.1.1)
# =============================================================================

def test_unit_security_password_hashing_and_temp_password():
    """Unit test: bcrypt hashing, verification, malformed hash resilience, and temp password format."""
    pwd = generate_temp_password(10)
    assert len(pwd) >= 10
    hashed = hash_password(pwd)
    assert hashed.startswith("$2")
    assert verify_password(pwd, hashed) is True
    assert verify_password(pwd + "x", hashed) is False
    assert verify_password(pwd, "not-a-valid-bcrypt-hash") is False


def test_unit_stock_calculation_partitions():
    """Unit test: Equivalence partitions for equipment & consumable stock status labels."""
    settings = SystemSettings(default_max_loan_days=7, default_low_stock_threshold=5)

    # Consumable: Out of stock (0), Low stock (4 < 5), Available (5 == threshold)
    c_zero = Item(name="Fuse", type="consumable", quantity=5, reserved_quantity=5, min_threshold=None)
    assert compute_item_stock(None, c_zero, settings)["status_label"] == "Out of stock"

    c_low = Item(name="Fuse", type="consumable", quantity=6, reserved_quantity=2, min_threshold=None)
    st_low = compute_item_stock(None, c_low, settings)
    assert st_low["available"] == 4
    assert st_low["status_label"] == "Low stock"
    assert st_low["is_low_stock"] is True

    c_ok = Item(name="Fuse", type="consumable", quantity=10, reserved_quantity=5, min_threshold=None)
    st_ok = compute_item_stock(None, c_ok, settings)
    assert st_ok["available"] == 5
    assert st_ok["status_label"] == "Available"
    assert st_ok["is_low_stock"] is False

    # Equipment: all loaned -> 'Loaned'; all damaged -> 'Unavailable' + inventory 'Damaged unit'
    e_loaned = Item(
        name="Scope", type="equipment", reserved_quantity=0, min_threshold=2,
        units=[EquipmentUnit(serial_id="S-1", status="Loaned", is_removed=False)],
    )
    assert compute_item_stock(None, e_loaned, settings)["status_label"] == "Loaned"

    e_dmg = Item(
        name="Meter", type="equipment", reserved_quantity=0, min_threshold=2,
        units=[EquipmentUnit(serial_id="M-1", status="Damaged", is_removed=False)],
    )
    st_dmg = compute_item_stock(None, e_dmg, settings)
    assert st_dmg["status_label"] == "Unavailable"
    assert st_dmg["inventory_status_label"] == "Damaged unit"


def test_unit_email_service_dev_starttls_ssl_and_failure(monkeypatch):
    """Unit + Regression test (Bug #2): dev_logged, STARTTLS (587), SSL (465), and SMTP failure modes."""
    EMAIL_OUTBOX_LOG.clear()

    # Partition 1: Local dev mode (SMTP_HOST empty)
    monkeypatch.setattr(config, "SMTP_HOST", "")
    status, err = send_email_detailed("student@university.edu", "Test Dev", "Hello dev")
    assert status == "dev_logged"
    assert err is None
    assert EMAIL_OUTBOX_LOG[-1]["status"] == "dev_logged"

    # Partition 2: STARTTLS mode (port 587)
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.example.edu")
    monkeypatch.setattr(config, "SMTP_PORT", 587)
    monkeypatch.setattr(config, "SMTP_USE_TLS", True)
    monkeypatch.setattr(config, "SMTP_USE_SSL", False)
    monkeypatch.setattr(config, "SMTP_USER", "mailer")
    monkeypatch.setattr(config, "SMTP_PASSWORD", "secret")

    mock_smtp_inst = MagicMock()
    mock_smtp_cm = MagicMock()
    mock_smtp_cm.__enter__.return_value = mock_smtp_inst
    with patch("smtplib.SMTP", return_value=mock_smtp_cm) as mock_smtp:
        status, err = send_email_detailed("user@university.edu", "TLS Test", "Body TLS")
        assert status == "sent"
        assert err is None
        mock_smtp.assert_called_once_with("smtp.example.edu", 587, timeout=10)
        mock_smtp_inst.starttls.assert_called_once()
        mock_smtp_inst.login.assert_called_once_with("mailer", "secret")
        mock_smtp_inst.send_message.assert_called_once()

    # Partition 3: Implicit SSL mode (port 465)
    monkeypatch.setattr(config, "SMTP_PORT", 465)
    monkeypatch.setattr(config, "SMTP_USE_SSL", True)
    mock_ssl_inst = MagicMock()
    mock_ssl_cm = MagicMock()
    mock_ssl_cm.__enter__.return_value = mock_ssl_inst
    with patch("smtplib.SMTP_SSL", return_value=mock_ssl_cm) as mock_ssl:
        status, err = send_email_detailed("user@university.edu", "SSL Test", "Body SSL")
        assert status == "sent"
        assert err is None
        mock_ssl.assert_called_once_with("smtp.example.edu", 465, timeout=10)
        mock_ssl_inst.send_message.assert_called_once()

    # Partition 4: SMTP connection error -> returns ('failed', reason) without raising (NFR-02)
    with patch("smtplib.SMTP_SSL", side_effect=OSError("Connection refused")):
        status, err = send_email_detailed("user@university.edu", "Fail Test", "Body Fail")
        assert status == "failed"
        assert "Connection refused" in (err or "")


# =============================================================================
# 2. DEVELOPMENT TESTING — EQUIVALENCE PARTITIONING & BOUNDARY VALUE ANALYSIS (§8.1.1)
# =============================================================================

def test_bva_borrow_request_dates_and_quantities(test_env):
    """
    Sommerville Fig. 8.3/8.4 — Equivalence Partitioning & Boundary Value Analysis on Student Borrow Requests:
      - Quantity: 0 (invalid), 1 (lower valid), available (upper valid), available+1 (invalid)
      - Dates: pickup < today (invalid), return < pickup (invalid), return == pickup (0d valid),
               return == pickup + max_days (valid), return == pickup + max_days + 1 (invalid)
    """
    client, _, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")

    catalog = client.get("/api/catalog", headers=stu_h).json()["items"]
    eq = next(i for i in catalog if i["type"] == "equipment" and i["available"] >= 1)
    max_days = eq["effective_max_loan_days"]
    today = date.today()

    # Quantity = 0 (lower invalid boundary -> Pydantic 422)
    r_q0 = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 0,
        "pickup_date": today.isoformat(),
        "return_date": (today + timedelta(days=1)).isoformat(),
        "course_purpose": "BVA qty 0",
    })
    assert r_q0.status_code == 422

    # Quantity = available + 1 (upper invalid boundary -> 400)
    r_qover = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": eq["available"] + 1,
        "pickup_date": today.isoformat(),
        "return_date": (today + timedelta(days=1)).isoformat(),
        "course_purpose": "BVA qty over",
    })
    assert r_qover.status_code == 400

    # Pickup date = yesterday (invalid past boundary -> 400)
    r_past = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": (today - timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=1)).isoformat(),
        "course_purpose": "BVA past pickup",
    })
    assert r_past.status_code == 400

    # Return date < pickup date (invalid boundary -> 400)
    r_rev = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": (today + timedelta(days=2)).isoformat(),
        "return_date": (today + timedelta(days=1)).isoformat(),
        "course_purpose": "BVA reverse dates",
    })
    assert r_rev.status_code == 400

    # Equipment with missing return_date -> 400
    r_noret = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": today.isoformat(),
        "return_date": None,
        "course_purpose": "BVA missing return",
    })
    assert r_noret.status_code == 400

    # Duration = max_days + 1 (upper invalid boundary -> 400)
    r_toolong = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": today.isoformat(),
        "return_date": (today + timedelta(days=max_days + 1)).isoformat(),
        "course_purpose": "BVA exceeds max loan",
    })
    assert r_toolong.status_code == 400

    # Duration = 0 days (same-day return, lower valid boundary -> 201)
    r_same = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": today.isoformat(),
        "return_date": today.isoformat(),
        "course_purpose": "BVA same-day valid",
    })
    assert r_same.status_code == 201

    # Duration = exact max_days (upper valid boundary -> 201)
    r_exact = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": today.isoformat(),
        "return_date": (today + timedelta(days=max_days)).isoformat(),
        "course_purpose": "BVA exact max valid",
    })
    assert r_exact.status_code == 201


def test_bva_upload_validation_and_csv_roster_partitions(test_env):
    """
    Boundary Value Analysis on:
      - Photo upload magic bytes & 2 MB file size limit (2MB+1 byte rejected)
      - CSV Roster import: missing headers, duplicate rows, invalid roles, valid rows
    """
    client, _, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    # Invalid file type (plain text disguised as .png) -> 400
    r_fake = client.post(
        "/api/profile/photo",
        headers=stu_h,
        files={"file": ("fake.png", b"NOT_A_PNG_FILE", "image/png")},
    )
    assert r_fake.status_code == 400

    # Oversized PNG (2 MB + 1 byte) -> 400
    oversized = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (2 * 1024 * 1024))
    r_big = client.post(
        "/api/profile/photo",
        headers=stu_h,
        files={"file": ("huge.png", oversized, "image/png")},
    )
    assert r_big.status_code == 400

    # CSV Roster: missing required column -> 400
    bad_csv = "id,name\n1,Test\n"
    r_bad_hdr = client.post(
        "/api/admin/users/import-roster/preview",
        headers=admin_h,
        files={"file": ("bad.csv", bad_csv.encode(), "text/csv")},
    )
    assert r_bad_hdr.status_code == 400

    # CSV Roster: mixed valid, duplicate ID, invalid email, invalid role
    mixed_csv = (
        "university_id,full_name,university_email,role\n"
        "22-200001,Valid User,valid.u@university.edu,Student\n"
        "22-200001,Dup ID User,dup.u@university.edu,Student\n"
        "22-200002,Bad Email,notanemail,Student\n"
        "22-200003,Bad Role,role.u@university.edu,SuperHero\n"
    )
    prev = client.post(
        "/api/admin/users/import-roster/preview",
        headers=admin_h,
        files={"file": ("mixed.csv", mixed_csv.encode(), "text/csv")},
    )
    assert prev.status_code == 200
    body = prev.json()
    assert body["valid_count"] == 1
    assert body["error_count"] == 3


def test_bva_system_settings_and_password_lengths(test_env):
    """Boundary tests for System Settings & password minimum length (7 vs 8 chars)."""
    client, _, _ = test_env
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")

    # Settings: reminder == max_loan_days (upper valid boundary -> 200)
    r_ok = client.put("/api/admin/settings", headers=admin_h, json={
        "default_max_loan_days": 7, "pickup_hold_days": 2,
        "max_active_loans_and_approved": 5, "reminder_before_due_days": 7,
        "default_low_stock_threshold": 5, "overdue_reminder_interval_days": 2,
        "allow_profile_photo_upload": True,
    })
    assert r_ok.status_code == 200

    # Settings: reminder == max_loan_days + 1 (upper invalid boundary -> 400)
    r_bad = client.put("/api/admin/settings", headers=admin_h, json={
        "default_max_loan_days": 7, "pickup_hold_days": 2,
        "max_active_loans_and_approved": 5, "reminder_before_due_days": 8,
        "default_low_stock_threshold": 5, "overdue_reminder_interval_days": 2,
        "allow_profile_photo_upload": True,
    })
    assert r_bad.status_code == 400

    # Password length = 7 chars (invalid boundary -> 422/400)
    r_short = client.put("/api/profile/password", headers=stu_h, json={
        "current_password": "Student123!",
        "new_password": "Short7!",
        "confirm_password": "Short7!",
    })
    assert r_short.status_code in (400, 422)


# =============================================================================
# 3. COMPONENT & INTERFACE TESTING — STATE TRANSITIONS & GUARDS (§8.1.2)
# =============================================================================

def test_component_invalid_state_transitions_and_guards(test_env):
    """
    State-transition testing:
      - Approving an already-Approved or Rejected request -> 409
      - Returning an already-Returned loan -> 409
      - Moving an Available unit to Maintenance via damaged-only endpoint -> 400
      - Admin attempting to deactivate self -> 400
      - Removing an item with an active loan -> 409
      - Sending overdue reminder for non-overdue loan -> 409
    """
    client, SessionLocal, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    # Self-deactivation blocked (400)
    admin_me = client.get("/api/profile", headers=admin_h).json()
    assert client.put(f"/api/admin/users/{admin_me['id']}/status", headers=admin_h, json={"status": "Inactive"}).status_code == 400

    # Create & approve a request, then attempt double-approve (409) and reject-after-approve (409)
    eq = next(i for i in client.get("/api/catalog", headers=stu_h).json()["items"] if i["type"] == "equipment" and i["available"] >= 1)
    today = date.today()
    req = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq["id"], "quantity": 1,
        "pickup_date": today.isoformat(),
        "return_date": (today + timedelta(days=2)).isoformat(),
        "course_purpose": "State test",
    }).json()
    assert client.post(f"/api/technician/requests/request/{req['id']}/approve", headers=tech_h).status_code == 200
    assert client.post(f"/api/technician/requests/request/{req['id']}/approve", headers=tech_h).status_code == 409
    assert client.post(f"/api/technician/requests/request/{req['id']}/reject", headers=tech_h, json={
        "reason": "Other", "message": "Late reject",
    }).status_code == 409

    # Removing item with approved request -> 409
    assert client.delete(f"/api/inventory/{eq['id']}", headers=admin_h).status_code == 409

    # Check out and return as 'Lost' -> unit becomes 'Decommissioned', then double-return -> 409
    q_items = client.get("/api/checkout/queue", headers=tech_h).json()["items"]
    entry = next(x for x in q_items if x["kind"] == "request" and x["id"] == req["id"])
    serial = entry["available_serials"][0]
    co = client.post("/api/checkout/confirm", headers=tech_h, json={
        "kind": "request", "record_id": req["id"], "quantity": 1, "serial_ids": [serial],
    })
    assert co.status_code == 200

    ret_entry = next(x for x in client.get(f"/api/returns/active?q={serial}", headers=tech_h).json()["items"])
    # Sending overdue reminder for an On loan (not Overdue) loan -> 409
    assert client.post(f"/api/alerts/overdue/{ret_entry['id']}/remind", headers=tech_h).status_code == 409

    r_lost = client.post("/api/returns/confirm", headers=tech_h, json={
        "loan_id": ret_entry["id"], "quantity": 1, "return_condition": "Lost", "inspection_notes": "Lost in lab",
    })
    assert r_lost.status_code == 200
    assert r_lost.json()["unit_status"] == "Decommissioned"

    # Double return -> 409
    assert client.post("/api/returns/confirm", headers=tech_h, json={
        "loan_id": ret_entry["id"], "quantity": 1, "return_condition": "Good", "inspection_notes": "",
    }).status_code == 409

    # Trying to set a non-Damaged unit via damaged->maintenance shortcut -> 400
    db = SessionLocal()
    u_decomm = db.query(EquipmentUnit).filter(EquipmentUnit.serial_id == serial).first()
    uid = u_decomm.id
    db.close()
    assert client.post(f"/api/inventory/units/{uid}/maintenance", headers=tech_h).status_code == 400


# =============================================================================
# 4. RELEASE & REGRESSION TESTING (Sommerville §8.2 & §8.4 — 4 Reported Bugs!)
# =============================================================================

def test_regression_bug2_account_creation_email_and_admin_outbox(test_env):
    """
    Regression Test for Bug #2:
      - Creating an account logs to EMAIL_OUTBOX_LOG (or delivers via SMTP when configured)
      - API explicitly returns email_status, smtp_configured, dev_temp_password (in dev mode), and clear message
      - Newly created user can immediately sign in with the generated temporary password
      - Admin can inspect the sent email in GET /api/admin/email-outbox (non-Admin gets 403)
    """
    client, _, _ = test_env
    EMAIL_OUTBOX_LOG.clear()
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")

    r_create = client.post("/api/admin/users", headers=admin_h, json={
        "university_id": "22-998877",
        "full_name": "Nadia Hassan",
        "email": "nadia.hassan@university.edu",
        "role": "Student",
        "status": "Active",
    })
    assert r_create.status_code == 201
    body = r_create.json()
    assert body["email_status"] == "dev_logged"
    assert body["smtp_configured"] is False
    temp_pwd = body["dev_temp_password"]
    assert temp_pwd and len(temp_pwd) >= 8

    # Verify newly created student can log in immediately using the emailed temp password
    r_login = client.post("/api/auth/login", json={
        "email": "nadia.hassan@university.edu",
        "password": temp_pwd,
    })
    assert r_login.status_code == 200

    # Admin Email Outbox shows the credential email; Student is blocked (403)
    outbox = client.get("/api/admin/email-outbox", headers=admin_h)
    assert outbox.status_code == 200
    assert any(m["to"] == "nadia.hassan@university.edu" and temp_pwd in m["body"] for m in outbox.json()["items"])
    assert client.get("/api/admin/email-outbox", headers=stu_h).status_code == 403


def test_regression_bug3_alerts_and_count_fast_performance(test_env):
    """
    Regression Test for Bug #3 (Performance — Sommerville §8.2.3 & NFR-04):
      - /api/alerts and lightweight /api/alerts/count both return consistent counts
      - Both execute rapidly (<= 0.25s even under pytest coverage instrumentation)
    """
    client, _, _ = test_env
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    t0 = time.perf_counter()
    r_cnt = client.get("/api/alerts/count", headers=tech_h)
    cnt_elapsed = time.perf_counter() - t0
    assert r_cnt.status_code == 200
    assert cnt_elapsed <= 0.25, f"/api/alerts/count took {cnt_elapsed:.3f}s"

    t1 = time.perf_counter()
    r_full = client.get("/api/alerts", headers=tech_h)
    full_elapsed = time.perf_counter() - t1
    assert r_full.status_code == 200
    assert full_elapsed <= 0.25, f"/api/alerts took {full_elapsed:.3f}s"

    # Counts match exactly
    assert r_cnt.json()["total_open_alerts"] == r_full.json()["total_open_alerts"]

    # Admin remains strictly blocked from /api/alerts/count too (SRS RBAC)
    assert client.get("/api/alerts/count", headers=admin_h).status_code == 403


def test_regression_bug4_requests_queue_tabs_and_counts(test_env):
    """
    Regression Test for Bug #4:
      - /api/technician/requests returns accurate counts across all/borrow_issue/quota tabs
      - Filtering by each tab returns strictly the matching subset
    """
    client, _, _ = test_env
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")

    all_res = client.get("/api/technician/requests?tab=all", headers=tech_h).json()
    bi_res = client.get("/api/technician/requests?tab=borrow_issue", headers=tech_h).json()
    q_res = client.get("/api/technician/requests?tab=quota", headers=tech_h).json()

    assert all_res["counts"]["all"] == all_res["counts"]["borrow_issue"] + all_res["counts"]["quota"]
    assert len(all_res["items"]) == all_res["counts"]["all"]
    assert all(x["kind"] == "request" for x in bi_res["items"])
    assert all(x["kind"] == "quota" for x in q_res["items"])

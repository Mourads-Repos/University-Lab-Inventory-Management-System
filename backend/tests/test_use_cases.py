from datetime import date, timedelta
import io
from app.models import CourseQuota, EquipmentUnit, Item, Loan, Request
from app.services.scheduler import run_due_date_and_hold_maintenance
from tests.conftest import auth_headers

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_uc01_login_forgot_and_reset_password(test_env):
    client, _, _ = test_env
    # Inactive account blocked
    r = client.post("/api/auth/login", json={"email": "n.youssef@university.edu", "password": "Student123!"})
    assert r.status_code == 403
    # Wrong password
    r = client.post("/api/auth/login", json={"email": "sara.ahmed@university.edu", "password": "WrongPassword"})
    assert r.status_code == 401
    # Valid login redirects to role home
    r = client.post("/api/auth/login", json={"email": "sara.ahmed@university.edu", "password": "Student123!"})
    assert r.status_code == 200
    assert r.json()["landing_route"] == "/student/catalog"

    # Forgot password -> single-use reset token
    r_fp = client.post("/api/auth/forgot-password", json={"email": "sara.ahmed@university.edu"})
    assert r_fp.status_code == 200
    tok = r_fp.json()["dev_reset_token"]
    assert tok

    # Reset succeeds once
    r_rst = client.post("/api/auth/reset-password", json={"token": tok, "new_password": "NewPassword99", "confirm_password": "NewPassword99"})
    assert r_rst.status_code == 200
    # Reusing token fails
    r_reuse = client.post("/api/auth/reset-password", json={"token": tok, "new_password": "AnotherPassword99", "confirm_password": "AnotherPassword99"})
    assert r_reuse.status_code == 400
    # Login works with new password
    r_login2 = client.post("/api/auth/login", json={"email": "sara.ahmed@university.edu", "password": "NewPassword99"})
    assert r_login2.status_code == 200


def test_uc02_profile_photo_and_password_change(test_env):
    client, _, _ = test_env
    stu_h = auth_headers(client, "a.hassan@university.edu", "Student123!")

    # Valid PNG upload
    r = client.post("/api/profile/photo", headers=stu_h, files={"file": ("me.png", VALID_PNG, "image/png")})
    assert r.status_code == 200
    assert r.json()["user"]["avatar_url"].startswith("/uploads/avatars/")

    # Invalid file extension rejected (NFR-14)
    r_bad = client.post("/api/profile/photo", headers=stu_h, files={"file": ("bad.txt", b"hello", "text/plain")})
    assert r_bad.status_code == 400

    # Oversized > 2 MB rejected (NFR-14)
    r_big = client.post("/api/profile/photo", headers=stu_h, files={"file": ("big.png", VALID_PNG + b"\x00" * (2 * 1024 * 1024 + 10), "image/png")})
    assert r_big.status_code == 400

    # Remove photo
    r_del = client.delete("/api/profile/photo", headers=stu_h)
    assert r_del.status_code == 200
    assert r_del.json()["user"]["avatar_url"] is None

    # Change password (wrong current rejected, valid succeeds)
    r_w = client.put("/api/profile/password", headers=stu_h, json={"current_password": "nope", "new_password": "Password99!", "confirm_password": "Password99!"})
    assert r_w.status_code == 400
    r_ok = client.put("/api/profile/password", headers=stu_h, json={"current_password": "Student123!", "new_password": "Password99!", "confirm_password": "Password99!"})
    assert r_ok.status_code == 200


def test_uc03_uc04_uc08_uc09_uc10_full_borrowing_lifecycle(test_env):
    client, SessionLocal, _ = test_env
    stu_h = auth_headers(client, "a.hassan@university.edu", "Student123!")
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")

    # UC-03: Search catalog & filter available_only
    cat = client.get("/api/catalog?q=Arduino&available_only=true", headers=stu_h).json()
    assert cat["total"] >= 1
    arduino = cat["items"][0]
    assert arduino["type"] == "equipment"
    assert arduino["available"] == 6

    resistors = client.get("/api/catalog?q=Resistors", headers=stu_h).json()["items"][0]
    assert resistors["type"] == "consumable"

    # UC-04: Submit equipment borrow request (Screen 5)
    today = date.today()
    r_eq = client.post("/api/requests", headers=stu_h, json={
        "item_id": arduino["id"],
        "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=5)).isoformat(),
        "course_purpose": "CSE 211 Final Project",
    })
    assert r_eq.status_code == 201
    req_eq = r_eq.json()
    assert req_eq["status"] == "Pending"

    # UC-04: Reject exceeding max loan period
    r_too_long = client.post("/api/requests", headers=stu_h, json={
        "item_id": arduino["id"],
        "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=30)).isoformat(),
        "course_purpose": "Too long",
    })
    assert r_too_long.status_code == 400

    # UC-04: Submit consumable issue request (Screen 6 — no return date)
    r_con = client.post("/api/requests", headers=stu_h, json={
        "item_id": resistors["id"],
        "quantity": 10,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": None,
        "course_purpose": "Lab circuit",
    })
    assert r_con.status_code == 201
    req_con = r_con.json()
    assert req_con["request_type"] == "issue"
    assert req_con["return_date"] is None

    # UC-04 Extend: Submit and cancel a pending request
    r_tmp = client.post("/api/requests", headers=stu_h, json={
        "item_id": arduino["id"],
        "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=3)).isoformat(),
        "course_purpose": "To cancel",
    }).json()
    r_canc = client.post(f"/api/requests/{r_tmp['id']}/cancel", headers=stu_h)
    assert r_canc.status_code == 200

    # UC-08: Technician sees Dashboard & Queue with BOTH pickup_date and return_date
    dash = client.get("/api/technician/dashboard", headers=tech_h).json()
    assert any(x["return_date"] is not None for x in dash["latest_pending"])
    queue = client.get("/api/technician/requests?tab=all", headers=tech_h).json()
    assert queue["counts"]["all"] >= 2

    # UC-08: Approve both requests
    assert client.post(f"/api/technician/requests/request/{req_eq['id']}/approve", headers=tech_h).status_code == 200
    assert client.post(f"/api/technician/requests/request/{req_con['id']}/approve", headers=tech_h).status_code == 200

    # UC-09: Dedicated Check-out (Screen 13) — equipment with serial assignment
    co_q = client.get("/api/checkout/queue", headers=tech_h).json()["items"]
    eq_entry = next(x for x in co_q if x["id"] == req_eq["id"] and x["kind"] == "request")
    chosen_serial = eq_entry["available_serials"][0]
    r_co = client.post("/api/checkout/confirm", headers=tech_h, json={
        "kind": "request",
        "record_id": req_eq["id"],
        "quantity": 1,
        "serial_ids": [chosen_serial],
        "checkout_notes": "All cables present",
    })
    assert r_co.status_code == 200
    loan_code = r_co.json()["loan_codes"][0]

    # UC-09: Dedicated Check-out (Screen 13) — permanent consumable issue
    r_co_con = client.post("/api/checkout/confirm", headers=tech_h, json={
        "kind": "request",
        "record_id": req_con["id"],
        "quantity": 10,
        "serial_ids": [],
    })
    assert r_co_con.status_code == 200

    # UC-10: Dedicated Return (Screen 14) — inspect as Damaged -> unit status Damaged
    active_ret = client.get(f"/api/returns/active?q={chosen_serial}", headers=tech_h).json()["items"]
    assert len(active_ret) == 1
    loan_id = active_ret[0]["id"]
    r_ret = client.post("/api/returns/confirm", headers=tech_h, json={
        "loan_id": loan_id,
        "quantity": 1,
        "return_condition": "Damaged",
        "inspection_notes": "Bent USB port",
    })
    assert r_ret.status_code == 200
    assert r_ret.json()["unit_status"] == "Damaged"

    # UC-12: Transition Damaged unit -> Under Maintenance
    db = SessionLocal()
    unit = db.query(EquipmentUnit).filter(EquipmentUnit.serial_id == chosen_serial).first()
    assert unit.status == "Damaged"
    unit_id = unit.id
    db.close()

    r_maint = client.post(f"/api/inventory/units/{unit_id}/maintenance", headers=tech_h)
    assert r_maint.status_code == 200
    assert r_maint.json()["status"] == "Under Maintenance"


def test_uc05_uc06_uc07_uc11_uc12_uc13_uc14_uc15_uc16_uc17(test_env):
    client, SessionLocal, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")
    inst_h = auth_headers(client, "mona@university.edu", "Instructor123!")
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    # UC-05: Student views own loans & details; Technician searches & exports Borrow Log CSV
    my_loans = client.get("/api/loans/mine", headers=stu_h).json()["items"]
    assert len(my_loans) >= 1
    detail = client.get(f"/api/loans/{my_loans[0]['id']}", headers=stu_h).json()
    assert "timeline" in detail
    bl_csv = client.get("/api/borrow-log/export", headers=tech_h)
    assert bl_csv.status_code == 200
    assert "Loan,Borrower,Item" in bl_csv.text

    # UC-06: Instructor submits free-text course quota & cancels it
    cat_item = client.get("/api/catalog", headers=inst_h).json()["items"][0]
    today = date.today()
    q_res = client.post("/api/quotas", headers=inst_h, json={
        "course": "CS301 – Digital Logic Lab",
        "item_id": cat_item["id"],
        "quantity": 3,
        "needed_from": (today + timedelta(days=5)).isoformat(),
        "needed_until": (today + timedelta(days=15)).isoformat(),
    })
    assert q_res.status_code == 201
    qid = q_res.json()["id"]
    assert client.post(f"/api/quotas/{qid}/cancel", headers=inst_h).status_code == 200

    # UC-07: Student notifications filter & mark all as read
    notifs = client.get("/api/notifications?filter=unread", headers=stu_h).json()
    assert notifs["unread_count"] >= 1
    assert client.put("/api/notifications/read-all", headers=stu_h).status_code == 200
    assert client.get("/api/notifications?filter=unread", headers=stu_h).json()["unread_count"] == 0

    # UC-11: Operational alerts & send overdue reminder
    alerts = client.get("/api/alerts", headers=tech_h).json()
    assert alerts["total_open_alerts"] >= 1
    overdue_loan_id = alerts["overdue_loans"][0]["loan_id"]
    assert client.post(f"/api/alerts/overdue/{overdue_loan_id}/remind", headers=tech_h).status_code == 200

    # UC-12 & UC-15: Admin creates category, adds item, restocks, removes idle item, deletes empty category
    cat_new = client.post("/api/categories", headers=admin_h, json={"name": "Power Supplies", "parent_id": None})
    assert cat_new.status_code == 201
    cat_id = cat_new.json()["id"]

    # Add equipment item & restock
    item_new = client.post("/api/inventory", headers=admin_h, json={
        "name": "Bench Power Supply",
        "category_id": cat_id,
        "type": "equipment",
        "serial_ids": ["PSU-001"],
        "min_threshold": 2,
        "max_loan_days": 5,
        "description": "30V 5A DC bench supply",
    })
    assert item_new.status_code == 201
    item_id = item_new.json()["id"]

    # Deleting non-empty category must fail (409)
    assert client.delete(f"/api/categories/{cat_id}", headers=admin_h).status_code == 409

    # Restock equipment with new serial
    r_rs = client.post(f"/api/inventory/{item_id}/restock", headers=tech_h, json={"new_serial_ids": ["PSU-002"]})
    assert r_rs.status_code == 200
    assert r_rs.json()["item"]["total"] == 2

    # Remove idle item succeeds, then deleting now-empty category succeeds
    assert client.delete(f"/api/inventory/{item_id}", headers=admin_h).status_code == 200
    assert client.delete(f"/api/categories/{cat_id}", headers=admin_h).status_code == 200

    # UC-13: All 4 reports + CSV export
    for rtype in ("custody_history", "usage_frequency", "loss_breakage", "overdue_summary"):
        rr = client.get(f"/api/reports?type={rtype}", headers=tech_h)
        assert rr.status_code == 200
        rc = client.get(f"/api/reports/export?type={rtype}", headers=admin_h)
        assert rc.status_code == 200

    # UC-14: Verify ID, Create account, Import CSV roster, Block deactivate with active loan
    ver = client.get("/api/admin/university-records/verify?university_id=22-101097", headers=admin_h).json()
    assert ver["found"] is True
    assert ver["record"]["full_name"] == "Amr Edris"

    created = client.post("/api/admin/users", headers=admin_h, json={
        "university_id": "22-101097",
        "full_name": "Amr Edris",
        "email": "amr.edris@university.edu",
        "role": "Student",
        "status": "Active",
    })
    assert created.status_code == 201

    csv_data = "university_id,full_name,university_email,role\n22-109999,Test Roster User,test.roster@university.edu,Student\n"
    prev = client.post("/api/admin/users/import-roster/preview", headers=admin_h, files={"file": ("roster.csv", csv_data.encode(), "text/csv")}).json()
    assert prev["valid_count"] == 1
    conf = client.post("/api/admin/users/import-roster/confirm", headers=admin_h, json={"rows": prev["valid_rows"], "create_accounts": True}).json()
    assert conf["accounts_created"] == 1

    # Sara Ahmed has active loans -> deactivation MUST be blocked (409)
    users = client.get("/api/admin/users?q=Sara", headers=admin_h).json()["items"]
    sara_id = users[0]["id"]
    assert client.put(f"/api/admin/users/{sara_id}/status", headers=admin_h, json={"status": "Inactive"}).status_code == 409

    # UC-16: Configure System Settings (invalid rejected, valid saved)
    bad_s = client.put("/api/admin/settings", headers=admin_h, json={
        "default_max_loan_days": 5, "pickup_hold_days": 2, "max_active_loans_and_approved": 5,
        "reminder_before_due_days": 10, "default_low_stock_threshold": 10, "overdue_reminder_interval_days": 3,
        "allow_profile_photo_upload": True,
    })
    assert bad_s.status_code == 400
    ok_s = client.put("/api/admin/settings", headers=admin_h, json={
        "default_max_loan_days": 10, "pickup_hold_days": 3, "max_active_loans_and_approved": 6,
        "reminder_before_due_days": 2, "default_low_stock_threshold": 8, "overdue_reminder_interval_days": 3,
        "allow_profile_photo_upload": True,
    })
    assert ok_s.status_code == 200

    # UC-17: Audit log filter & CSV export
    al = client.get("/api/audit-log", headers=admin_h).json()
    assert al["total"] >= 5
    al_csv = client.get("/api/audit-log/export", headers=admin_h)
    assert al_csv.status_code == 200
    assert "Time,User,Action,Target,Details" in al_csv.text

    # Scheduler test: auto-expire hold releases reserved stock
    db = SessionLocal()
    res_maint = run_due_date_and_hold_maintenance(db, today=date.today() + timedelta(days=10))
    assert res_maint["expired_requests"] >= 1
    db.close()


def test_dashboards_course_quota_handoffs_item_edit_and_admin_actions(test_env):
    """Covers dashboards, course quota multi-handoff checkout/return, request reject/cancel, item edit/photo, category move, and admin user ops."""
    client, SessionLocal, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")
    inst_h = auth_headers(client, "mona@university.edu", "Instructor123!")
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    # 1. All 4 role dashboards
    assert client.get("/api/dashboard/student", headers=stu_h).status_code == 200
    assert client.get("/api/dashboard/instructor", headers=inst_h).status_code == 200
    assert client.get("/api/dashboard/technician", headers=tech_h).status_code == 200
    assert client.get("/api/admin/dashboard", headers=admin_h).status_code == 200

    # 2. Category rename, move, circular move prevention
    c1 = client.post("/api/categories", headers=admin_h, json={"name": "Optics", "parent_id": None}).json()
    c2 = client.post("/api/categories", headers=admin_h, json={"name": "Lasers", "parent_id": c1["id"]}).json()
    assert client.put(f"/api/categories/{c1['id']}", headers=admin_h, json={"parent_id": c2["id"]}).status_code == 400
    assert client.put(f"/api/categories/{c2['id']}", headers=admin_h, json={"name": "Optics Lasers", "move_to_root": True}).status_code == 200

    # 3. Item edit, manual 'Loaned' rejection, item photo upload
    inv_items = client.get("/api/inventory", headers=tech_h).json()["items"]
    eq_item = next(i for i in inv_items if "Arduino" in i["name"] and i["type"] == "equipment")
    det = client.get(f"/api/inventory/{eq_item['id']}", headers=tech_h).json()
    assert len(det["units"]) >= 2

    # Attempting to manually set a new serial as 'Loaned' must return 400
    bad_edit = client.put(f"/api/inventory/{eq_item['id']}", headers=tech_h, json={
        "units": [{"serial_id": "ARD-FAKE-LOAN", "status": "Loaned", "condition_notes": ""}],
    })
    assert bad_edit.status_code == 400

    # Valid edit + add new serial + upload item photo
    ok_edit = client.put(f"/api/inventory/{eq_item['id']}", headers=tech_h, json={
        "description": "Updated Arduino description",
        "min_threshold": 5,
        "units": [{"serial_id": "ARD-999", "status": "Available", "condition_notes": "Brand new"}],
    })
    assert ok_edit.status_code == 200

    valid_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    up_img = client.post(
        f"/api/inventory/{eq_item['id']}/photo",
        headers=tech_h,
        files={"file": ("item.png", valid_png, "image/png")},
    )
    assert up_img.status_code == 200

    # 4. Student request reject & cancel approved request (stock release)
    today = date.today()
    r1 = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq_item["id"],
        "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=4)).isoformat(),
        "course_purpose": "CS201 Reject Test",
    })
    assert r1.status_code == 201
    r1_id = r1.json()["id"]
    rej = client.post(f"/api/technician/requests/request/{r1_id}/reject", headers=tech_h, json={
        "reason": "Policy restriction",
        "message": "Use course kit instead",
    })
    assert rej.status_code == 200

    r2 = client.post("/api/requests", headers=stu_h, json={
        "item_id": eq_item["id"],
        "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=4)).isoformat(),
        "course_purpose": "CS201 Cancel Pending",
    })
    assert r2.status_code == 201
    r2_id = r2.json()["id"]
    assert len(client.get("/api/requests/mine", headers=stu_h).json()["items"]) >= 1
    assert client.post(f"/api/requests/{r2_id}/cancel", headers=stu_h).status_code == 200
    # Cancelling a non-pending request is blocked (409)
    assert client.post(f"/api/requests/{r1_id}/cancel", headers=stu_h).status_code == 409

    # 5. Instructor Course Quota: submit -> approve -> partial multi-handoff checkout -> return
    q_sub = client.post("/api/quotas", headers=inst_h, json={
        "course": "EE401 – Senior Embedded Lab",
        "item_id": eq_item["id"],
        "quantity": 2,
        "needed_from": (today + timedelta(days=1)).isoformat(),
        "needed_until": (today + timedelta(days=10)).isoformat(),
    })
    assert q_sub.status_code == 201
    q_id = q_sub.json()["id"]
    assert client.post(f"/api/technician/requests/quota/{q_id}/approve", headers=tech_h).status_code == 200

    # Check approved checkout queue shows quota
    app_co = client.get("/api/checkout/queue", headers=tech_h).json()["items"]
    quota_entry = next(x for x in app_co if x["kind"] == "quota" and x["id"] == q_id)
    assert quota_entry["remaining_quantity"] == 2
    serial_a, serial_b = quota_entry["available_serials"][:2]

    # Handoff 1 of 2 (partial)
    co1 = client.post("/api/checkout/confirm", headers=tech_h, json={
        "kind": "quota", "record_id": q_id, "quantity": 1, "serial_ids": [serial_a],
    })
    assert co1.status_code == 200
    # Handoff 2 of 2 (completes quota)
    co2 = client.post("/api/checkout/confirm", headers=tech_h, json={
        "kind": "quota", "record_id": q_id, "quantity": 1, "serial_ids": [serial_b],
    })
    assert co2.status_code == 200

    # Instructor sees own quotas
    assert len(client.get("/api/quotas/mine", headers=inst_h).json()["items"]) >= 1

    # Return one quota loan as Good
    ret_list = client.get(f"/api/returns/active?q={serial_a}", headers=tech_h).json()["items"]
    assert len(ret_list) == 1
    assert client.post("/api/returns/confirm", headers=tech_h, json={
        "loan_id": ret_list[0]["id"], "quantity": 1, "return_condition": "Good", "inspection_notes": "Clean return",
    }).status_code == 200

    # 6. Admin user edit, password reset, deactivate & reactivate an idle user
    all_users = client.get("/api/admin/users", headers=admin_h).json()["items"]
    noor = next(u for u in all_users if u["email"] == "n.youssef@university.edu")
    assert client.put(f"/api/admin/users/{noor['id']}/status", headers=admin_h, json={"status": "Active"}).status_code == 200
    assert client.put(f"/api/admin/users/{noor['id']}", headers=admin_h, json={
        "full_name": "Noor Youssef Updated",
        "email": "n.youssef@university.edu",
        "role": "Student",
    }).status_code == 200
    assert client.post(f"/api/admin/users/{noor['id']}/reset-password", headers=admin_h).status_code == 200
    assert client.put(f"/api/admin/users/{noor['id']}/status", headers=admin_h, json={"status": "Inactive"}).status_code == 200


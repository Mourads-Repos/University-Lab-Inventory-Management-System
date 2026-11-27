from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import smtplib
import time

from app import config
from app.models import AuditLog, EquipmentUnit, Item, Loan, Request, User
from tests.conftest import auth_headers


def test_nfr01_concurrent_approval_zero_over_allocation(test_env):
    """
    NFR-01: Two technicians concurrently approving two requests for the LAST single available unit
    must result in exactly 1 approval (200) and 1 conflict (409), with 0 over-allocations.
    """
    client, SessionLocal, _ = test_env
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")
    stu1_h = auth_headers(client, "a.hassan@university.edu", "Student123!")
    stu2_h = auth_headers(client, "m.said@university.edu", "Student123!")
    tech1_h = auth_headers(client, "karim@university.edu", "Tech123!")
    tech2_h = auth_headers(client, "fathy@university.edu", "Tech123!")

    cats = client.get("/api/categories", headers=admin_h).json()["items"]
    it = client.post("/api/inventory", headers=admin_h, json={
        "name": "Rare Logic Analyzer",
        "category_id": cats[0]["id"],
        "type": "equipment",
        "serial_ids": ["LA-ONLY-1"],
        "min_threshold": 1,
        "max_loan_days": 7,
    }).json()

    today = date.today()
    req1 = client.post("/api/requests", headers=stu1_h, json={
        "item_id": it["id"], "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=4)).isoformat(),
        "course_purpose": "Race test 1",
    }).json()
    req2 = client.post("/api/requests", headers=stu2_h, json={
        "item_id": it["id"], "quantity": 1,
        "pickup_date": (today + timedelta(days=1)).isoformat(),
        "return_date": (today + timedelta(days=4)).isoformat(),
        "course_purpose": "Race test 2",
    }).json()

    def _approve(req_id, hdr):
        return client.post(f"/api/technician/requests/request/{req_id}/approve", headers=hdr).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_approve, req1["id"], tech1_h)
        f2 = pool.submit(_approve, req2["id"], tech2_h)
        codes = sorted([f1.result(), f2.result()])

    assert codes == [200, 409], f"Expected [200, 409] for concurrent last-unit approval, got {codes}"
    updated = client.get(f"/api/inventory/{it['id']}", headers=admin_h).json()
    assert updated["reserved_quantity"] == 1
    assert updated["available"] == 0


def test_nfr02_smtp_outage_resilience(test_env, monkeypatch):
    """
    NFR-02: When the external SMTP server is down, database saves and in-app notifications
    still succeed without crashing, and email_status='failed' is logged.
    """
    client, _, _ = test_env
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    stu_h = auth_headers(client, "a.hassan@university.edu", "Student123!")

    def _failing_smtp(*args, **kwargs):
        raise ConnectionRefusedError("Simulated SMTP server outage")

    monkeypatch.setattr(config, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(smtplib, "SMTP", _failing_smtp)

    # Approve pending request R-1048 during SMTP outage -> DB save + in-app notification still succeed!
    queue = client.get("/api/technician/requests?tab=borrow_issue", headers=tech_h).json()["items"]
    r1048 = next(x for x in queue if x["code"] == "R-1048")
    res = client.post(f"/api/technician/requests/request/{r1048['id']}/approve", headers=tech_h)
    assert res.status_code == 200
    assert res.json()["email_status"] == "failed"

    # In-app notification was still delivered to A. Hassan
    notifs = client.get("/api/notifications", headers=stu_h).json()["items"]
    assert any(n["email_status"] == "failed" and "R-1048" in n["message"] for n in notifs)


def test_nfr12_nfr13_nfr14_rbac_bcrypt_and_immutable_audit_log(test_env):
    """
    NFR-12 (bcrypt password hashes), NFR-13 (RBAC 401/403 0% bypass), NFR-14 (read-only Audit Log).
    """
    client, SessionLocal, _ = test_env
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")
    stu2_h = auth_headers(client, "a.hassan@university.edu", "Student123!")
    inst_h = auth_headers(client, "mona@university.edu", "Instructor123!")
    tech_h = auth_headers(client, "karim@university.edu", "Tech123!")
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")

    # NFR-12: All stored passwords are bcrypt hashes
    db = SessionLocal()
    for u in db.query(User).all():
        assert u.password_hash.startswith("$2b$")
    sara_loan = db.query(Loan).filter(Loan.code == "#1042").first()
    db.close()

    # NFR-13: Unauthenticated -> 401
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/technician/dashboard").status_code == 401

    # NFR-13: Strict role enforcement -> 403
    # Admin CANNOT access Loan Details or Alerts (SRS Section 2.2)
    assert client.get(f"/api/loans/{sara_loan.id}", headers=admin_h).status_code == 403
    assert client.get("/api/alerts", headers=admin_h).status_code == 403
    assert client.get("/api/borrow-log", headers=admin_h).status_code == 403
    # Student CANNOT access another student's loan, tech queue, or admin routes
    assert client.get(f"/api/loans/{sara_loan.id}", headers=stu2_h).status_code == 403
    assert client.get("/api/technician/dashboard", headers=stu_h).status_code == 403
    assert client.get("/api/admin/users", headers=stu_h).status_code == 403
    # Instructor CANNOT access student request creation, tech checkout, or admin audit log
    assert client.get("/api/audit-log", headers=inst_h).status_code == 403
    assert client.get("/api/checkout/queue", headers=inst_h).status_code == 403
    # Technician CANNOT access admin user management, settings, or admin audit log
    assert client.get("/api/admin/users", headers=tech_h).status_code == 403
    assert client.get("/api/admin/settings", headers=tech_h).status_code == 403
    assert client.get("/api/audit-log", headers=tech_h).status_code == 403

    # NFR-14: Audit Log has NO edit or delete endpoints
    assert client.delete("/api/audit-log/1", headers=admin_h).status_code in (404, 405)
    assert client.put("/api/audit-log/1", headers=admin_h, json={"details": "tampered"}).status_code in (404, 405)


def test_nfr04_nfr05_performance_and_10k_csv_export(test_env):
    """
    NFR-04: Catalog search <= 0.5s.
    NFR-05: 10,000-row CSV export finishes in <= 3.0s.
    """
    client, SessionLocal, _ = test_env
    admin_h = auth_headers(client, "admin@university.edu", "Admin123!")
    stu_h = auth_headers(client, "sara.ahmed@university.edu", "Student123!")

    # Insert 10,000 audit log rows cleanly via bulk insert
    db = SessionLocal()
    db.bulk_save_objects([
        AuditLog(actor_name="Benchmark Bot", action="Benchmark", target=f"T-{i}", details="Row payload")
        for i in range(10000)
    ])
    db.commit()
    db.close()

    t0 = time.perf_counter()
    r_cat = client.get("/api/catalog?q=Arduino", headers=stu_h)
    cat_elapsed = time.perf_counter() - t0
    assert r_cat.status_code == 200
    assert cat_elapsed <= 0.5, f"Catalog search took {cat_elapsed:.3f}s (> 0.5s)"

    t1 = time.perf_counter()
    r_csv = client.get("/api/audit-log/export", headers=admin_h)
    csv_elapsed = time.perf_counter() - t1
    assert r_csv.status_code == 200
    assert r_csv.text.count("\n") >= 10000
    assert csv_elapsed <= 3.0, f"10k-row CSV export took {csv_elapsed:.3f}s (> 3.0s)"

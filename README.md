# University Stockroom Inventory and Borrowing System (USI-BS)

> **Course:** CSE 321 — Software Engineering  
> **Institution:** Faculty of Engineering, Egypt University of Informatics (EUI)  
> **Specification Baseline:** `SE_SRS_Deliverable_1_2_3_Final.docx` (Version 4.0 — Complete 6-Chapter SRS)  
> **Instructor:** Dr. Walaa Medhat · **Teaching Assistant:** Eng. Shaymaa ElKaliouby  
> **Project Team:** Amr Edris (`22-101097`) · Mourad ElShorbagy (`22-101026`) · Youssef Rahmo (`22-101229`)

---

## 1. Project Overview

University engineering and science laboratories commonly rely on manual paper logbooks, disconnected spreadsheets, or informal messaging to track specialized hardware (microcontrollers, oscilloscopes, multimeters, sensors) and consumables (resistors, jumper wires). This leads to stock discrepancies, lost or damaged equipment without accountability, double-booking, and manual follow-up on overdue items.

**USI-BS** is a centralized, responsive web application that digitizes and automates the complete lifecycle of university lab inventory:

- **Students / Borrowers** search the catalog, verify real-time availability, submit **equipment borrow requests** (with return dates) or **consumable issue requests** (permanent, no return date), track and cancel pending requests, view their own active/overdue loans, and receive in-app + email notifications.
- **Lab Technicians / Inventory Managers** review and approve/reject pending borrow, issue, and course quota requests (seeing both pickup and return dates), process physical **check-outs / consumable issues** (assigning physical unit serial IDs) and **returns / condition inspections** on dedicated desk screens, maintain catalog inventory, monitor centralized **Alerts** (new requests, overdue loans, low stock), send overdue reminders, search/export the Borrow Log, and generate CSV reports.
- **Instructors / Lab Supervisors** browse the catalog in read-only mode, submit and cancel **course kit quota requests** for academic courses, track read-only Issued/Returned/Overdue usage totals, and receive in-app + email notifications.
- **System Administrators** create and manage all user accounts (no self-registration), bulk-import university rosters via CSV, assign/change roles, manage hierarchical item categories, co-manage catalog inventory, configure system-wide borrowing/alert rules, review/export the immutable **Audit Log**, and generate reports.

---

## 2. Core Capabilities & Scope Boundaries

### Included Capabilities
- **Dual Asset Model:**
  - *Reusable Equipment:* Each physical unit is tracked by a unique **Serial / Asset ID** with individual status (`Available`, `Loaned`, `Damaged`, `Under Maintenance`, `Decommissioned`). Catalog and inventory lists automatically group units sharing the same name and category (`Available / Total`). `'Loaned'` cannot be set manually.
  - *Consumables:* Stored as quantity-based records issued permanently (no due date or return).
- **Atomic Borrowing & Return Workflow:** Requests save as `Pending` without locking stock; technician approval checks stock inside an **ACID database transaction (`BEGIN IMMEDIATE`)** to guarantee zero over-allocations; dedicated Check-out (`Screen 13`) and Return (`Screen 14`) screens handle physical desk handoffs, barcode/QR scanning, partial multi-handoff course quotas, and condition mapping (`Good → Available`, `Damaged → Damaged`, `Needs maintenance → Under Maintenance`, `Lost → Decommissioned`).
- **Always-Active Notifications & Operational Alerts:** Automated in-app + SMTP email delivery (with automatic dev-console fallback) for temporary passwords, password-reset links, request decisions, due-date reminders, overdue warnings, low-stock alerts, and technician new-request alerts (resilient to temporary SMTP outages).
- **Reporting & Immutable Auditing:** Period reports (item custody history, usage frequency, loss & breakage, overdue summary) and a read-only, append-only Admin Audit Log with streaming CSV export.

### Explicit Out-of-Scope Exclusions (SRS Section 1.2)
- No online financial transactions, late fees, or replacement fine payments.
- No automated vendor procurement or supplier purchasing integration.
- No integration with automated electronic smart lockers (handoffs remain an attended physical stockroom workflow).
- Single university campus facility only (no inter-campus logistics).

### Strict Role Boundaries
- **No self-registration:** Accounts are created exclusively by System Administrators (single or bulk CSV import); temporary passwords are emailed automatically, and changing a temporary password after login is optional (`Screen 3`).
- **Lab Technicians** use the centralized **Alerts** screen (`Screen 19`) instead of a separate Notifications screen.
- **System Administrators** manage inventory and reports alongside technicians, but **do not** access individual Loan Details or operational Alerts (`HTTP 403`).
- **Instructors** have read-only quota usage tracking and do not process check-outs, returns, or condition inspections.

---

## 3. Architecture & Technology Stack

USI-BS follows a **three-tier client–server architecture** (SRS Section 2.1 & Table 1):

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | React 18 + Tailwind CSS 3 + Vite 6 | Responsive Single-Page Application (desktop `1440px`, tablet `768px`, mobile `375px`) |
| **Backend** | Python 3.11 · FastAPI · Uvicorn (ASGI) | RESTful JSON API with Pydantic validation, auto-generated OpenAPI/Swagger (`/docs`), and production SPA hosting |
| **Data Access** | SQLAlchemy 2.0 ORM | Parameterized queries (SQL injection protection) and atomic SQLite `BEGIN IMMEDIATE` transactions |
| **Database** | SQLite (WAL mode + FK enforcement) | 12-table relational database for users, tokens, university records, categories, items, equipment units, requests, quotas, loans, notifications, settings, and audit logs |
| **File Storage** | Local Server Storage (`backend/uploads/`) | Stores magic-byte validated JPG/PNG profile and item photos (≤ 2 MB) |
| **External Services** | SMTP Email Server · University Records CSV | Automated emails (always enabled, dev console fallback when SMTP not configured) and Verify ID lookup |
| **Testing** | Pytest + pytest-cov + httpx | All 17 use cases, ACID concurrency, SMTP outage resilience, 10k-row CSV & search benchmarks, and RBAC security matrix (**86% coverage**) |

### Six Backend Application Modules (SRS Section 2.1)
1. **Authentication and Role Access** (`app/routers/auth.py`) — JWT issuance/verification, bcrypt password hashing, RBAC enforcement (`HTTP 401/403`), forgot-password reset tokens, profile & photo updates.
2. **Catalog and Inventory** (`app/routers/inventory.py`) — Category hierarchy CRUD, grouped equipment & consumable catalog search, unit serialization, restocking, safe item removal, damaged → maintenance transitions, photo uploads.
3. **Borrowing and Return** (`app/routers/borrowing.py`) — Equipment borrow requests, consumable issue requests, course kit quotas, atomic approval & stock reservation, dedicated Check-out (`Screen 13`) and Return (`Screen 14`) processing, Borrow Log & Loan Details, role dashboards.
4. **Notification and Due-Date** (`app/routers/notifications.py`, `app/services/scheduler.py`) — Student/Instructor in-app notifications, Technician operational alerts (new requests, overdue loans, low stock), hourly due-date/hold-expiry/overdue scheduler, resilient SMTP email dispatcher.
5. **Reporting and Audit** (`app/routers/reporting.py`) — Period reports (custody history, usage frequency, loss/breakage, overdue summary), immutable append-only Audit Log, streaming CSV exports.
6. **User and System Administration** (`app/routers/admin.py`) — Admin dashboard, user CRUD, University Records CSV roster import & Verify ID lookup, account activation/deactivation guards, system-wide borrowing & alert settings.

---

## 4. Complete Screen Map (33 Role-Specific Screens)

| Role | Screens |
|---|---|
| **General (All Roles)** | `1` Login · `2` Forgot Password / Reset · `3` Profile and Security (title-bar avatar icon) |
| **Student / Borrower** | `4` Student Home / Catalog Search · `5` Item Details & Borrow Request (Equipment) · `6` Item Details & Issue Request (Consumable) · `7` My Loans · `8` Loan Details (Student) · `9` My Requests · `10` Student Notifications |
| **Lab Technician** | `11` Technician Dashboard · `12` Requests Queue · `13` Check-out / Issue Processing · `14` Return Processing · `15` Borrow Log · `16` Loan Details (Technician) · `17` Inventory Management · `18` Add / Edit Item · `19` Alerts · `20` Reports and Audit History |
| **Instructor** | `21` Instructor Catalog Search · `22` Item Details (Read-Only) · `23` Instructor Kit Quota Request · `24` My Course Quotas · `25` Instructor Notifications |
| **System Administrator** | `26` User Management · `27` Create / Edit Account · `28` Categories · `29` Inventory Management · `30` Add / Edit Item · `31` System Settings · `32` Audit Log · `33` Reports and Audit History |

---

## 5. Seeded Demo Accounts

On first startup, USI-BS automatically initializes the SQLite database and seeds canonical SRS sample data (categories, serialized equipment, consumables, active/overdue loans, pending/approved requests, course quotas, notifications, and university records):

| Role | Email | Password | Notes |
|---|---|---|---|
| **Student** | `sara.ahmed@university.edu` | `Student123!` | Active & overdue loans, pending request, unread notifications |
| **Instructor** | `mona@university.edu` | `Instructor123!` | Approved & active course kit quotas |
| **Lab Technician** | `karim@university.edu` | `Tech123!` | Full stockroom desk access (Screens 11–20) |
| **System Administrator** | `admin@university.edu` | `Admin123!` | Full user, category, inventory, settings, audit & report access (Screens 26–33) |

> Additional seeded accounts: `a.hassan@university.edu`, `m.said@university.edu`, `l.omar@university.edu`, `s.adel@university.edu` (`Student123!`), `fathy@university.edu` (`Tech123!`), and inactive account `n.youssef@university.edu`. University Record ID `22-101097` (*Amr Edris*) is pre-loaded for testing Admin "Verify ID" on Screen 27.

---

## 6. Repository Structure

```text
usi-bs/
├── README.md
├── .gitignore
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, lifespan seeding/scheduler, OpenAPI, SPA mount
│   │   ├── config.py                # Environment & SMTP settings
│   │   ├── database.py              # SQLite WAL engine, foreign keys, BEGIN IMMEDIATE helper
│   │   ├── models.py                # 12 SQLAlchemy ORM tables
│   │   ├── core/                    # security.py, email_service.py, uploads.py, audit.py
│   │   ├── routers/                 # auth, inventory, borrowing, notifications, reporting, admin
│   │   └── services/                # seed, scheduler, settings_service, notification_service, stock_helpers
│   ├── scripts/
│   │   └── backup_db.py             # Online SQLite + uploads/ daily backup & restore utility (NFR-03)
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_use_cases.py        # Complete UC-01 to UC-17 + dashboards & multi-handoff quotas
│   │   └── test_nfr_security_concurrency.py  # NFR-01/02/04/05/12/13/14 verification
│   ├── .env.example
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── api/client.js            # REST client with JWT header & CSV blob download helpers
    │   ├── context/AuthContext.jsx  # Role-aware auth session & unread badge polling
    │   ├── components/              # AppShell, StatusPill, Modal
    │   ├── pages/                   # GeneralPages, StudentPages, InstructorPages, TechnicianPages, SharedStaffPages, AdminPages
    │   ├── App.jsx                  # Complete 33-screen role-guarded router
    │   └── main.jsx
    ├── package.json
    ├── tailwind.config.js
    └── vite.config.js
```

---

## 7. Quick Start & Commands

### Option A — Production Mode (Single Uvicorn Server Serving API + Built React SPA)
```bash
# 1. Build the React frontend bundle
cd frontend
npm install
npm run build

# 2. Set up the Python virtual environment and run Uvicorn
cd ../backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- **Application UI:** `http://127.0.0.1:8000`
- **Interactive OpenAPI / Swagger Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/health`

### Option B — Development Mode (Hot Reload)
Run backend and frontend in separate terminals:
```bash
# Terminal 1 (Backend on :8000)
cd backend
.venv\Scripts\uvicorn app.main:app --reload

# Terminal 2 (Frontend Vite dev server on :5173, proxied to :8000)
cd frontend
npm run dev
```

### Automated Test Suite & Coverage (`NFR-11` — Ian Sommerville Ch. 8 Methodology)
```bash
cd backend
.venv\Scripts\python -m pytest -v --cov=app --cov-report=term-missing
```
Verified result: **19/19 test suites passed** (including unit tests, equivalence partitioning & boundary value analysis, component state-transition tests, all 17 use cases `UC-01`–`UC-17`, ACID concurrency `NFR-01`, SMTP STARTTLS/SSL/outage resilience `NFR-02`, catalog search & `/api/alerts` performance `NFR-04`, 10,000-row Audit Log CSV export `NFR-05`, bcrypt `NFR-12`, 4-role RBAC matrix `NFR-13`, immutable Audit Log `NFR-14`, and bug regression tests) with **88% total backend code coverage** (`≥ 80%`, `NFR-11`).

### Configuring Real Email Delivery (SMTP)
By default, USI-BS runs in **Local Dev Email Outbox** mode (emails are logged to the backend console and visible under **Admin → Users → Email outbox**). To send real emails (e.g., via Gmail App Password, Outlook, or Mailtrap):
1. Copy `backend/.env.example` to `backend/.env`.
2. Fill in `SMTP_HOST`, `SMTP_PORT` (`587` for STARTTLS or `465` for SSL), `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM`.
3. Restart Uvicorn.

### Database Backup & Restore Utility (`NFR-03`)
```bash
cd backend
# Create a timestamped online SQLite + uploads/ backup zip in backend/backups/
.venv\Scripts\python scripts/backup_db.py backup

# Restore from a backup zip
.venv\Scripts\python scripts/backup_db.py restore backups/<backup_file>.zip
```

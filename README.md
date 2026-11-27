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
  - *Reusable Equipment:* Each physical unit is tracked by a unique **Serial / Asset ID** with individual status (`Available`, `Loaned`, `Damaged`, `Under Maintenance`, `Decommissioned`). Catalog and inventory lists automatically group units sharing the same name and category (`Available / Total`).
  - *Consumables:* Stored as quantity-based records issued permanently (no due date or return).
- **Atomic Borrowing & Return Workflow:** Requests save as `Pending` without locking stock; technician approval checks stock inside an **ACID database transaction** to guarantee zero over-allocations; dedicated Check-out (`Screen 13`) and Return (`Screen 14`) screens handle physical desk handoffs, barcode/QR scanning, partial multi-handoff course quotas, and condition mapping (`Good → Available`, `Damaged → Damaged`, `Needs maintenance → Under Maintenance`, `Lost → Decommissioned`).
- **Always-Active Notifications & Operational Alerts:** Automated in-app + SMTP email delivery for temporary passwords, password-reset links, request decisions, due-date reminders, overdue warnings, low-stock alerts, and technician new-request alerts (resilient to temporary SMTP outages).
- **Reporting & Immutable Auditing:** Period reports (item custody history, usage frequency, loss & breakage, overdue summary) and a read-only, append-only Admin Audit Log with CSV export.

### Explicit Out-of-Scope Exclusions (SRS Section 1.2)
- No online financial transactions, late fees, or replacement fine payments.
- No automated vendor procurement or supplier purchasing integration.
- No integration with automated electronic smart lockers (handoffs remain an attended physical stockroom workflow).
- Single university campus facility only (no inter-campus logistics).

### Strict Role Boundaries
- **No self-registration:** Accounts are created exclusively by System Administrators (single or bulk CSV import); temporary passwords are emailed automatically, and changing a temporary password after login is optional (`Screen 3`).
- **Lab Technicians** use the centralized **Alerts** screen (`Screen 19`) instead of a separate Notifications screen.
- **System Administrators** manage inventory and reports alongside technicians, but **do not** access individual Loan Details or operational Alerts.
- **Instructors** have read-only quota usage tracking and do not process check-outs, returns, or condition inspections.

---

## 3. Architecture & Technology Stack

USI-BS follows a **three-tier client–server architecture** (SRS Section 2.1 & Table 1):

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | React + Tailwind CSS (built with Node.js / npm) | Responsive Single-Page Application (desktop, tablet, mobile — 0 horizontal scroll) |
| **Backend** | Python 3.10+ · FastAPI · Uvicorn (ASGI) | RESTful JSON API with Pydantic validation and auto-generated OpenAPI/Swagger docs |
| **Data Access** | SQLAlchemy ORM | Parameterized queries (SQL injection protection) and atomic ACID transactions |
| **Database** | SQLite | Embedded relational database for users, items, units, categories, requests, quotas, loans, notifications, settings, and audit logs |
| **File Storage** | Local Server Storage (`uploads/`) | Stores validated JPG/PNG profile and item photos (≤ 2 MB) |
| **External Services** | SMTP Email Server · University Records (CSV Roster) | Automated emails (always enabled) and optional read-only ID verification |
| **Testing** | Pytest | Unit, integration, ACID concurrency, and RBAC security test suite (≥ 80% core coverage) |

### Six Backend Application Modules (SRS Section 2.1)
1. **Authentication and Role Access** — JWT issuance/verification, bcrypt password hashing, RBAC enforcement (`HTTP 401/403`), forgot-password reset tokens, profile updates.
2. **Catalog and Inventory** — Category hierarchy CRUD, grouped equipment & consumable catalog search, unit serialization, restocking, safe item removal, damaged → maintenance transitions, photo uploads.
3. **Borrowing and Return** — Equipment borrow requests, consumable issue requests, course kit quotas, atomic approval & stock reservation, pick-up hold expiry, dedicated Check-out (`Screen 13`) and Return (`Screen 14`) processing, Borrow Log & Loan Details.
4. **Notification and Due-Date** — Student/Instructor in-app notifications, Technician operational alerts (new requests, overdue loans, low stock), due-date/overdue reminder scheduling, resilient SMTP email dispatcher.
5. **Reporting and Audit** — Period reports (custody history, usage frequency, loss/breakage, overdue summary), immutable append-only Audit Log, streaming CSV exports.
6. **User and System Administration** — Admin user CRUD, University Records CSV roster import & Verify ID lookup, account activation/deactivation guards, system-wide borrowing & alert settings.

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

## 5. Specification Traceability Summary

- **Functional Requirements:** `FR-01` to `FR-27` (100% mapped across all 33 screens and 17 use cases)
- **Non-Functional Requirements:** `NFR-01` to `NFR-14` (ACID zero over-allocation, SMTP resilience, 24h backups, ≤0.5s response, ≤3s 10k-row CSV export, ≥99% lab-hour uptime, responsive 375/768/1440px UI, ≥80% Pytest coverage, bcrypt + HTTPS, JWT RBAC, read-only Audit Log)
- **Use Cases:** `UC-01` to `UC-17` (plus shared `«include»` use cases *Check Item Availability* & *Send Notification / Alert*, and 9 `«extend»` use cases)
- **Sequence Diagrams:** 5 Ian Sommerville–compliant single-use-case diagrams (`UC-04`, `UC-08`, `UC-09`, `UC-10`, `UC-14`)

---

## 6. Planned Repository Structure

```text
usi-bs/
├── README.md
├── .gitignore
├── backend/                     # FastAPI application (6 domain modules)
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, static frontend mount, OpenAPI
│   │   ├── config.py            # Environment & SMTP settings
│   │   ├── database.py          # SQLite + SQLAlchemy engine & ACID helpers
│   │   ├── models/              # ORM models (12 relational tables)
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── core/                # Security (bcrypt, JWT, RBAC guards), CSV, SMTP
│   │   ├── routers/             # 6 modular API routers matching SRS Section 2.1
│   │   └── services/            # Business logic, ACID transactions, scheduler, seed
│   ├── tests/                   # Pytest unit, integration, concurrency & RBAC suites
│   └── requirements.txt
└── frontend/                    # React + Tailwind CSS SPA (all 33 screens)
    ├── src/
    │   ├── api/                 # Typed REST API client with JWT interceptor
    │   ├── context/             # Auth & role session state
    │   ├── components/          # Shared Header, RoleNav, StatusPill, Modals, Tables
    │   └── pages/               # General, Student, Technician, Instructor, Admin pages
    ├── package.json
    └── vite.config.js
```

> **Project Status:** Repository initialized with SRS baseline and implementation plan awaiting approval before application code implementation begins.

---

## 7. Planned Setup & Commands *(Available after implementation)*

### Backend (FastAPI + SQLite)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# Interactive OpenAPI docs: http://127.0.0.1:8000/docs
```

### Frontend (React + Tailwind CSS)
```bash
cd frontend
npm install
npm run dev
```

### Automated Tests (Pytest)
```bash
cd backend
pytest --cov=app --cov-report=term-missing
```

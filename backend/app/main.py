import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import FRONTEND_DIST, UPLOAD_DIR
from app.database import Base, SessionLocal, engine
from app.routers import admin, auth, borrowing, inventory, notifications, reporting
from app.services.scheduler import run_due_date_and_hold_maintenance
from app.services.seed import seed_database


async def _background_maintenance_loop():
    while True:
        await asyncio.sleep(3600)  # hourly check in production
        db = SessionLocal()
        try:
            run_due_date_and_hold_maintenance(db)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        run_due_date_and_hold_maintenance(db)
    finally:
        db.close()

    task = asyncio.create_task(_background_maintenance_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="University Stockroom Inventory and Borrowing System (USI-BS)",
    description="RESTful API for USI-BS (SRS Version 4.0 — 6 Modules, 33 Screens, FR-01 to FR-27).",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the 6 SRS backend modules
app.include_router(auth.router)
app.include_router(inventory.router)
app.include_router(borrowing.router)
app.include_router(notifications.router)
app.include_router(reporting.router)
app.include_router(admin.router)

# Serve uploaded profile/item photos
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "USI-BS", "version": "4.0.0"}


# Serve built React production bundle if frontend/dist exists
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("uploads/"):
            return {"detail": "Not found"}
        candidate = FRONTEND_DIST / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))

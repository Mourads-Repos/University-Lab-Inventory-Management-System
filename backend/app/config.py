import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("USI_BS_SECRET_KEY", "dev-secret-change-in-production-usi-bs-2026")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("USI_BS_TOKEN_EXPIRE_MINUTES", "480"))

DATABASE_URL = os.getenv("USI_BS_DATABASE_URL", f"sqlite:///{(BASE_DIR / 'usi_bs.db').as_posix()}")
UPLOAD_DIR = Path(os.getenv("USI_BS_UPLOAD_DIR", str(BASE_DIR / "uploads"))).resolve()
FRONTEND_DIST = Path(os.getenv("USI_BS_FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist"))).resolve()

SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM = os.getenv("SMTP_FROM", "stockroom@university.edu").strip()
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "false").lower() in ("1", "true", "yes") or SMTP_PORT == 465

MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB (NFR-14)
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}

"""
Daily SQLite database and uploads backup utility (NFR-03: daily backups, restore <= 1 hour).
Usage:
  python scripts/backup_db.py backup
  python scripts/backup_db.py restore <backup_zip_path>
"""
import shutil
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "usi_bs.db"
UPLOAD_DIR = BASE_DIR / "uploads"
BACKUP_DIR = BASE_DIR / "backups"


def create_backup() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    tmp_db = BACKUP_DIR / f"usi_bs_{ts}.db"
    zip_path = BACKUP_DIR / f"usi_bs_backup_{ts}.zip"

    # Consistent online SQLite backup API
    src = sqlite3.connect(str(DB_PATH))
    dst = sqlite3.connect(str(tmp_db))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(tmp_db, arcname="usi_bs.db")
        if UPLOAD_DIR.exists():
            for fp in UPLOAD_DIR.rglob("*"):
                if fp.is_file():
                    zf.write(fp, arcname=f"uploads/{fp.relative_to(UPLOAD_DIR).as_posix()}")

    tmp_db.unlink(missing_ok=True)
    print(f"Backup created: {zip_path}")
    return zip_path


def restore_backup(zip_file: Path) -> None:
    if not zip_file.exists():
        raise FileNotFoundError(f"Backup archive not found: {zip_file}")
    with zipfile.ZipFile(zip_file, "r") as zf:
        zf.extract("usi_bs.db", path=BASE_DIR)
        for name in zf.namelist():
            if name.startswith("uploads/"):
                zf.extract(name, path=BASE_DIR)
    print(f"Restored database and uploads from: {zip_file}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("backup", "restore"):
        print("Usage: python scripts/backup_db.py [backup | restore <zip_path>]")
        sys.exit(1)
    if sys.argv[1] == "backup":
        create_backup()
    else:
        restore_backup(Path(sys.argv[2]))

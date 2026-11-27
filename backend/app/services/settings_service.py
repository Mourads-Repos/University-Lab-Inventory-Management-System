from sqlalchemy.orm import Session
from app.models import SystemSettings


def get_settings(db: Session) -> SystemSettings:
    s = db.get(SystemSettings, 1)
    if not s:
        s = SystemSettings(id=1)
        db.add(s)
        db.flush()
    return s

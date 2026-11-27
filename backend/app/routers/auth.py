import secrets
from datetime import timedelta
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.email_service import send_email
from app.core.security import (
    create_access_token, get_current_user, hash_password, hash_token,
    landing_route_for_role, verify_password
)
from app.core.uploads import delete_upload, save_image_upload
from app.database import get_db
from app.models import PasswordResetToken, User, utcnow
from app.services.settings_service import get_settings

router = APIRouter(prefix="/api", tags=["1. Authentication & Profile"])


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8)
    confirm_password: str = Field(..., min_length=8)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8)
    confirm_password: str = Field(..., min_length=8)


def _serialize_user(user: User) -> dict:
    parts = [p for p in user.full_name.replace(".", " ").split() if p]
    initials = (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else user.full_name[:2].upper()
    return {
        "id": user.id,
        "university_id": user.university_id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "avatar_url": f"/uploads/{user.avatar_path}" if user.avatar_path else None,
        "initials": initials,
    }


@router.post("/auth/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid university email or password.",
        )
    if user.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Contact an administrator.",
        )
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "landing_route": landing_route_for_role(user.role),
        "user": _serialize_user(user),
    }


@router.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email, User.status == "Active").first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active account was found for that university email.",
        )
    raw_token = secrets.token_urlsafe(32)
    prt = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=utcnow() + timedelta(minutes=30),
    )
    db.add(prt)
    db.commit()

    email_status = send_email(
        user.email,
        "[USI-BS] Password Reset Link",
        f"Hello {user.full_name},\n\nUse this one-time reset token (expires in 30 minutes) on Screen 2:\nToken: {raw_token}\nLink: /reset-password?token={raw_token}\n",
    )
    return {
        "message": "A one-time password reset link has been sent to your university email.",
        "email_status": email_status,
        # Exposed only in local dev mode (when SMTP_HOST is blank) to ease local demo & testing
        "dev_reset_token": raw_token if email_status == "dev_logged" else None,
    }


@router.post("/auth/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirmation do not match.")
    t_hash = hash_token(payload.token.strip())
    prt = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == t_hash).first()
    if not prt or prt.used_at is not None or prt.expires_at < utcnow():
        raise HTTPException(status_code=400, detail="Reset link is invalid or has expired.")
    user = db.get(User, prt.user_id)
    if not user or user.status != "Active":
        raise HTTPException(status_code=400, detail="Associated account is not active.")
    user.password_hash = hash_password(payload.new_password)
    prt.used_at = utcnow()
    write_audit(db, user, "Reset password", user.university_id, f"{user.full_name} reset password via email link")
    db.commit()
    return {"message": "Password updated successfully. You may now log in."}


@router.get("/profile")
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings(db)
    data = _serialize_user(current_user)
    data["allow_profile_photo_upload"] = settings.allow_profile_photo_upload
    return data


@router.post("/profile/photo")
async def upload_profile_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings(db)
    if not settings.allow_profile_photo_upload:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Profile photo uploads are currently disabled by the system administrator.",
        )
    old_path = current_user.avatar_path
    rel_path = await save_image_upload(file, "avatars")
    current_user.avatar_path = rel_path
    db.commit()
    delete_upload(old_path)
    return {"message": "Profile photo updated.", "user": _serialize_user(current_user)}


@router.delete("/profile/photo")
def remove_profile_photo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    old_path = current_user.avatar_path
    current_user.avatar_path = None
    db.commit()
    delete_upload(old_path)
    return {"message": "Profile photo removed.", "user": _serialize_user(current_user)}


@router.put("/profile/password")
def change_password(
    payload: ChangePasswordIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirmation do not match.")
    current_user.password_hash = hash_password(payload.new_password)
    write_audit(db, current_user, "Change password", current_user.university_id, f"{current_user.full_name} updated password")
    db.commit()
    return {"message": "Password updated successfully."}

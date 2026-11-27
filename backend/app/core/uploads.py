import secrets
from pathlib import Path
from fastapi import HTTPException, UploadFile, status
from app.config import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_BYTES, UPLOAD_DIR


def _is_valid_image_magic(data: bytes) -> bool:
    # PNG magic header or JPEG SOI header
    return data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")


async def save_image_upload(file: UploadFile, subdir: str) -> str:
    """
    Validates JPG/PNG file extension, magic bytes, and 2 MB size cap (NFR-14).
    Returns relative path like 'avatars/<random>.png'.
    """
    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPG and PNG image files are allowed.",
        )

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image size must not exceed 2 MB.",
        )
    if not _is_valid_image_magic(data):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file content. Please upload a valid JPG or PNG image.",
        )

    target_dir = UPLOAD_DIR / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{secrets.token_hex(12)}{'.jpg' if ext == '.jpeg' else ext}"
    target_path = target_dir / safe_name
    target_path.write_bytes(data)
    return f"{subdir}/{safe_name}"


def delete_upload(rel_path: str | None) -> None:
    if not rel_path:
        return
    try:
        full = (UPLOAD_DIR / rel_path).resolve()
        if str(full).startswith(str(UPLOAD_DIR.resolve())) and full.is_file():
            full.unlink()
    except Exception:
        pass

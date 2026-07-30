import logging
import os
import shutil
import uuid
from pathlib import Path

logger = logging.getLogger("dropvault.storage")

BASE_DIR = Path(os.environ.get("DROPVAULT_DATA", ".")).resolve()
UPLOADS_DIR = BASE_DIR / "uploads"
SHARES_DIR = BASE_DIR / "shares"
WORKSPACES_DIR = BASE_DIR / "workspaces"
THUMBS_DIR = BASE_DIR / "thumbnails"


def ensure_dirs() -> None:
    for d in (UPLOADS_DIR, SHARES_DIR, WORKSPACES_DIR, THUMBS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    logger.info("storage_dirs_ready base=%s", BASE_DIR)


def user_workspace(user_id: int) -> Path:
    path = WORKSPACES_DIR / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_upload_dir(user_id: int) -> Path:
    path = UPLOADS_DIR / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_upload(user_id: int, filename: str, content: bytes) -> tuple[str, Path, int]:
    """Persist uploaded bytes; returns (stored_name, full_path, size)."""
    dest_dir = user_upload_dir(user_id)
    safe_base = os.path.basename(filename) or "file"
    stored_name = f"{uuid.uuid4().hex}_{safe_base}"
    full_path = dest_dir / stored_name
    full_path.write_bytes(content)
    size = len(content)
    logger.info(
        "file_saved user_id=%s filename=%s stored=%s size=%s",
        user_id,
        filename,
        stored_name,
        size,
    )
    return stored_name, full_path, size


def resolve_file_path(user_id: int, stored_name: str) -> Path:
    return user_upload_dir(user_id) / stored_name


def delete_file(user_id: int, stored_name: str) -> None:
    path = resolve_file_path(user_id, stored_name)
    if path.exists():
        path.unlink()
        logger.info("file_deleted user_id=%s stored=%s", user_id, stored_name)

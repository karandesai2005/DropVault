"""Share-as-zip bundling using the stdlib zipfile module."""

import logging
import uuid
import zipfile
from pathlib import Path

from app.services.storage import SHARES_DIR, resolve_file_path

logger = logging.getLogger("dropvault.zip_share")


def create_share_zip(user_id: int, files: list[tuple[str, str]]) -> tuple[str, Path]:
    """
    Bundle multiple files into a zip archive.

    files: list of (stored_name, original_filename)
    Returns (token, zip_path).
    """
    SHARES_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    zip_path = SHARES_DIR / f"{token}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for stored_name, original_name in files:
            src = resolve_file_path(user_id, stored_name)
            if src.exists():
                # Use basename only when writing into the zip for clean downloads
                arcname = Path(original_name).name or stored_name
                zf.write(src, arcname=arcname)
                logger.info("zip_add stored=%s arcname=%s", stored_name, arcname)

    logger.info("zip_created token=%s path=%s count=%s", token, zip_path, len(files))
    return token, zip_path

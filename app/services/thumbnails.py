"""
Thumbnail generation via Pillow==8.3.0.

TIER "static reachable, NOT runtime triggered":
  generate_thumbnail() is only invoked from the admin-only route
  /admin/regenerate-thumbnails. Normal upload/list/download flows never
  call into Pillow — the import and function exist in the call graph but
  are not exercised by ordinary user traffic.
"""

import logging
from pathlib import Path
from typing import Optional

from PIL import Image  # Pillow==8.3.0

from app.services.storage import THUMBS_DIR

logger = logging.getLogger("dropvault.thumbnails")

THUMB_SIZE = (128, 128)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"}


def is_image_filename(filename: str) -> bool:
    return Path(filename).suffix.lower() in IMAGE_EXTENSIONS


def generate_thumbnail(source_path: Path, stored_name: str) -> Optional[Path]:
    """
    Create a thumbnail for an image using Pillow.

    Only called from admin regenerate-thumbnails endpoint.
    """
    logger.info("thumbnail_generate start source=%s", source_path)
    if not source_path.exists():
        logger.warning("thumbnail_generate missing source=%s", source_path)
        return None
    try:
        with Image.open(source_path) as img:
            img = img.convert("RGB") if img.mode not in ("RGB", "L") else img
            img.thumbnail(THUMB_SIZE)
            out_name = f"thumb_{stored_name}.jpg"
            out_path = THUMBS_DIR / out_name
            THUMBS_DIR.mkdir(parents=True, exist_ok=True)
            img.save(out_path, "JPEG", quality=85)
            logger.info("thumbnail_generate ok out=%s", out_path)
            return out_path
    except Exception as exc:
        logger.exception("thumbnail_generate failed source=%s error=%s", source_path, exc)
        return None

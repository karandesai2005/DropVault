"""
Admin-only routes.

TIER "static reachable, NOT runtime triggered":
  /admin/regenerate-thumbnails is the sole call site for Pillow thumbnail
  generation. Normal user flows never hit this endpoint.
"""

import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models.file import FileRecord
from app.models.user import User
from app.services import storage
from app.services.thumbnails import generate_thumbnail, is_image_filename

logger = logging.getLogger("dropvault.routes.admin")
router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory="app/templates")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def admin_home(request: Request, user: User = Depends(require_admin)):
    logger.info("admin_home user_id=%s", user.id)
    return templates.TemplateResponse(
        "admin.html",
        {"request": request, "user": user},
    )


@router.post("/regenerate-thumbnails")
def regenerate_thumbnails(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Re-generate thumbnails for all image files using Pillow==8.3.0.

    This endpoint is admin-only and is never invoked during normal user
    upload/list/download flows — static-reachable but not runtime-triggered
    under ordinary traffic.
    """
    logger.info("admin_regenerate_thumbnails start admin_id=%s", user.id)
    images = db.query(FileRecord).all()
    generated = 0
    skipped = 0
    failed = 0
    for record in images:
        if not is_image_filename(record.filename):
            skipped += 1
            continue
        src = storage.resolve_file_path(record.owner_id, record.stored_name)
        # Sole Pillow call path in the application
        out = generate_thumbnail(src, record.stored_name)
        if out:
            record.thumbnail_path = str(out)
            generated += 1
        else:
            failed += 1
    db.commit()
    logger.info(
        "admin_regenerate_thumbnails done generated=%s skipped=%s failed=%s",
        generated,
        skipped,
        failed,
    )
    return JSONResponse(
        {
            "status": "ok",
            "generated": generated,
            "skipped": skipped,
            "failed": failed,
        }
    )

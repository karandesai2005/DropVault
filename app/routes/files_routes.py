import logging
import mimetypes
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models.file import FileRecord, ShareBundle
from app.models.user import User
from app.services import import_bundle, storage, zip_share

logger = logging.getLogger("dropvault.routes.files")
router = APIRouter(tags=["files"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
def home():
    return RedirectResponse("/login", status_code=status.HTTP_302_FOUND)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    msg: Optional[str] = None,
    error: Optional[str] = None,
):
    # PyJWT verification already ran via get_current_user
    files = (
        db.query(FileRecord)
        .filter(FileRecord.owner_id == user.id)
        .order_by(FileRecord.created_at.desc())
        .all()
    )
    bundles = (
        db.query(ShareBundle)
        .filter(ShareBundle.owner_id == user.id)
        .order_by(ShareBundle.created_at.desc())
        .all()
    )
    workspace = storage.user_workspace(user.id)
    workspace_entries = sorted([p.name for p in workspace.iterdir()]) if workspace.exists() else []
    logger.info(
        "dashboard user_id=%s files=%s bundles=%s workspace_items=%s",
        user.id,
        len(files),
        len(bundles),
        len(workspace_entries),
    )
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "files": files,
            "bundles": bundles,
            "workspace_entries": workspace_entries,
            "msg": msg,
            "error": error,
        },
    )


@router.post("/upload")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a file to the user's store. Does NOT generate thumbnails (Pillow is admin-only)."""
    content = await file.read()
    filename = file.filename or "upload.bin"
    logger.info("upload start user_id=%s filename=%s size=%s", user.id, filename, len(content))
    stored_name, full_path, size = storage.save_upload(user.id, filename, content)
    content_type = file.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    record = FileRecord(
        owner_id=user.id,
        filename=filename,
        stored_name=stored_name,
        content_type=content_type,
        size_bytes=size,
        thumbnail_path=None,
    )
    db.add(record)
    db.commit()
    logger.info("upload ok user_id=%s file_id=%s stored=%s", user.id, record.id, stored_name)
    return RedirectResponse("/dashboard?msg=uploaded", status_code=status.HTTP_302_FOUND)


@router.get("/files/{file_id}/download")
def download_file(
    file_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = (
        db.query(FileRecord)
        .filter(FileRecord.id == file_id, FileRecord.owner_id == user.id)
        .first()
    )
    if not record:
        return RedirectResponse("/dashboard?error=not_found", status_code=status.HTTP_302_FOUND)
    path = storage.resolve_file_path(user.id, record.stored_name)
    if not path.exists():
        return RedirectResponse("/dashboard?error=missing", status_code=status.HTTP_302_FOUND)
    logger.info("download user_id=%s file_id=%s filename=%s", user.id, file_id, record.filename)
    return FileResponse(path, filename=record.filename, media_type=record.content_type)


@router.post("/files/{file_id}/delete")
def delete_file(
    file_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = (
        db.query(FileRecord)
        .filter(FileRecord.id == file_id, FileRecord.owner_id == user.id)
        .first()
    )
    if record:
        storage.delete_file(user.id, record.stored_name)
        db.delete(record)
        db.commit()
        logger.info("delete ok user_id=%s file_id=%s", user.id, file_id)
    return RedirectResponse("/dashboard?msg=deleted", status_code=status.HTTP_302_FOUND)


@router.post("/share")
def share_as_zip(
    request: Request,
    file_ids: List[int] = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Bundle selected files into a zip share link."""
    logger.info("share_zip start user_id=%s file_ids=%s", user.id, file_ids)
    records = (
        db.query(FileRecord)
        .filter(FileRecord.owner_id == user.id, FileRecord.id.in_(file_ids))
        .all()
    )
    if not records:
        return RedirectResponse("/dashboard?error=no_files", status_code=status.HTTP_302_FOUND)

    pairs = [(r.stored_name, r.filename) for r in records]
    token, zip_path = zip_share.create_share_zip(user.id, pairs)
    bundle = ShareBundle(
        owner_id=user.id,
        token=token,
        zip_path=str(zip_path),
        file_ids=",".join(str(r.id) for r in records),
    )
    db.add(bundle)
    db.commit()
    logger.info("share_zip ok user_id=%s token=%s", user.id, token)
    return RedirectResponse(f"/dashboard?msg=shared:{token}", status_code=status.HTTP_302_FOUND)


@router.get("/s/{token}")
def download_share(token: str, db: Session = Depends(get_db)):
    """Public share-link download (no auth required)."""
    bundle = db.query(ShareBundle).filter(ShareBundle.token == token).first()
    if not bundle:
        logger.warning("share_missing token=%s", token)
        return HTMLResponse("<h1>Share not found</h1>", status_code=404)
    from pathlib import Path

    path = Path(bundle.zip_path)
    if not path.exists():
        return HTMLResponse("<h1>Share file missing</h1>", status_code=404)
    logger.info("share_download token=%s", token)
    return FileResponse(path, filename=f"dropvault-share-{token[:8]}.zip", media_type="application/zip")


@router.post("/import-bundle")
async def import_shared_bundle(
    request: Request,
    archive: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Import a .zip / .whl-style archive into the user workspace.

    TIER "static reachable, exploit-verified via PoC":
    Calls wheel.cli.unpack.unpack() with no path sanitization.
    """
    content = await archive.read()
    original = archive.filename or "bundle.zip"
    logger.info(
        "import_bundle_route start user_id=%s filename=%s size=%s",
        user.id,
        original,
        len(content),
    )
    tmp = import_bundle.save_temp_archive(content, original_name=original)
    try:
        workspace = import_bundle.import_shared_bundle(user.id, tmp, original)
        logger.info(
            "import_bundle_route ok user_id=%s workspace=%s",
            user.id,
            workspace,
        )
        return RedirectResponse(
            "/dashboard?msg=imported",
            status_code=status.HTTP_302_FOUND,
        )
    except Exception as exc:
        logger.exception("import_bundle_route failed user_id=%s error=%s", user.id, exc)
        return RedirectResponse(
            f"/dashboard?error=import_failed",
            status_code=status.HTTP_302_FOUND,
        )
    finally:
        import_bundle.cleanup_temp(tmp)


# NOTE: There is intentionally NO route for "fetch from URL".
# app.services.fetch_url.download_from_url exists but is dead code
# (TIER "not reachable" for urllib3==1.26.4).

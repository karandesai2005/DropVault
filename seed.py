#!/usr/bin/env python3
"""
Seed DropVault with demo users and sample files for a realistic first-run state.
"""

import logging
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [seed] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("seed")

# Ensure project root is on path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.auth import hash_password  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402
from app.models.file import FileRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.storage import ensure_dirs, save_upload  # noqa: E402

DEMO_USERS = [
    {
        "username": "alice",
        "email": "alice@example.com",
        "password": "alicepass",
        "is_admin": False,
    },
    {
        "username": "bob",
        "email": "bob@example.com",
        "password": "bobpass",
        "is_admin": False,
    },
    {
        "username": "admin",
        "email": "admin@example.com",
        "password": "adminpass",
        "is_admin": True,
    },
]

def _minimal_png() -> bytes:
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
    )


def _build_sample_wheel() -> bytes:
    """Build a tiny valid wheel bytes blob for import-bundle demos."""
    import base64
    import hashlib
    import io
    import zipfile

    namever = "demopkg-1.0.0"
    dist_info = f"{namever}.dist-info"
    files = {
        f"{namever}/hello.txt": b"Hello from a shared DropVault bundle.\n",
        f"{dist_info}/METADATA": (
            b"Metadata-Version: 2.1\nName: demopkg\nVersion: 1.0.0\nSummary: demo\n"
        ),
        f"{dist_info}/WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: dropvault-seed\nRoot-Is-Purelib: true\n"
            b"Tag: py3-none-any\n"
        ),
    }
    # RECORD with sha256
    record_lines = []
    for path, data in files.items():
        digest = hashlib.sha256(data).digest()
        b64 = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        record_lines.append(f"{path},sha256={b64},{len(data)}")
    record_lines.append(f"{dist_info}/RECORD,,")
    files[f"{dist_info}/RECORD"] = ("\n".join(record_lines) + "\n").encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, data in files.items():
            zf.writestr(path, data)
    return buf.getvalue()


SAMPLE_FILES = {
    "alice": [
        ("notes.txt", "text/plain", b"Meeting notes\n- Ship DropVault demo\n- Review reachability tiers\n"),
        ("readme.md", "text/markdown", b"# Alice's vault\n\nSample markdown file for DropVault.\n"),
        ("photo.png", "image/png", _minimal_png()),
        (
            "demopkg-1.0.0-py3-none-any.whl",
            "application/zip",
            _build_sample_wheel(),
        ),
    ],
    "bob": [
        ("todo.txt", "text/plain", b"Bob's todos:\n1. Upload files\n2. Share a zip\n"),
        (
            "config.json",
            "application/json",
            b'{"app":"dropvault","user":"bob","theme":"dark"}\n',
        ),
    ],
}


def seed() -> None:
    ensure_dirs()
    init_db()
    db = SessionLocal()
    try:
        for spec in DEMO_USERS:
            existing = db.query(User).filter(User.username == spec["username"]).first()
            if existing:
                logger.info("user_exists username=%s id=%s", existing.username, existing.id)
                user = existing
            else:
                user = User(
                    username=spec["username"],
                    email=spec["email"],
                    password_hash=hash_password(spec["password"]),
                    is_admin=spec["is_admin"],
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                logger.info(
                    "user_created username=%s id=%s admin=%s",
                    user.username,
                    user.id,
                    user.is_admin,
                )

            for filename, content_type, content in SAMPLE_FILES.get(user.username, []):
                already = (
                    db.query(FileRecord)
                    .filter(FileRecord.owner_id == user.id, FileRecord.filename == filename)
                    .first()
                )
                if already:
                    logger.info("file_exists user=%s filename=%s", user.username, filename)
                    continue
                stored_name, _path, size = save_upload(user.id, filename, content)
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
                logger.info(
                    "file_seeded user=%s filename=%s size=%s",
                    user.username,
                    filename,
                    size,
                )

        logger.info("seed_complete")
        logger.info("Demo logins: alice/alicepass, bob/bobpass, admin/adminpass")
    finally:
        db.close()


if __name__ == "__main__":
    seed()

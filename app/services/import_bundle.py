"""
Import shared bundle — extracts .zip / .whl-style archives via wheel unpack.

TIER "static reachable, exploit-verified via PoC":
  import_shared_bundle() calls wheel.cli.unpack.unpack() directly on
  user-uploaded archives with no path sanitization of zinfo.filename.
  This is the intentional path-traversal vector for the security demo.
  Do NOT add filename validation or safe extraction wrappers here.
"""

import logging
import os
import re
import shutil
import tempfile
from pathlib import Path

# Vulnerable extraction entry point (wheel==0.37.1)
from wheel.cli.unpack import unpack as wheel_unpack

from app.services.storage import user_workspace

logger = logging.getLogger("dropvault.import_bundle")

# Minimal PEP 427 filename shape so WheelFile will open the archive.
# We do NOT inspect or rewrite archive member (zinfo) names.
_WHEEL_NAME_RE = re.compile(
    r"^.+-.+-.+-.+-.+\.whl$",
    re.IGNORECASE,
)


def import_shared_bundle(user_id: int, archive_path: Path, original_name: str) -> Path:
    """
    Extract an uploaded archive into the user's workspace using wheel.unpack().

    Intentionally unsanitized: wheel 0.37.1's unpack → WheelFile.extractall
    uses archive member names as provided (no application-level filtering of
    '../' or absolute paths in zinfo.filename).
    """
    workspace = user_workspace(user_id)
    workspace.mkdir(parents=True, exist_ok=True)

    # WheelFile keys off the *filename* (expects PEP 427). Preserve the
    # original basename when it already looks like a wheel; otherwise rename
    # for openability only. Member names inside the archive are untouched.
    wheel_path = archive_path
    base = os.path.basename(original_name) or archive_path.name
    if _WHEEL_NAME_RE.match(base):
        if archive_path.name != base:
            wheel_path = archive_path.with_name(base)
            if wheel_path.exists():
                wheel_path.unlink()
            shutil.copy2(str(archive_path), str(wheel_path))
            logger.info(
                "import_bundle preserved_name original=%s wheel_path=%s",
                original_name,
                wheel_path,
            )
    else:
        # Non-wheel filename: give it a syntactically valid wheel name so
        # WheelFile opens it. Still no member sanitization.
        wheel_path = archive_path.with_name("imported_bundle-0.0.1-py3-none-any.whl")
        if wheel_path.exists():
            wheel_path.unlink()
        shutil.copy2(str(archive_path), str(wheel_path))
        logger.info(
            "import_bundle renamed original=%s wheel_path=%s",
            original_name,
            wheel_path,
        )

    logger.info(
        "import_bundle start user_id=%s archive=%s original=%s dest=%s",
        user_id,
        wheel_path,
        original_name,
        workspace,
    )

    # Direct call into wheel.cli.unpack.unpack — no member-name sanitization.
    wheel_unpack(str(wheel_path), str(workspace))

    logger.info(
        "import_bundle done user_id=%s archive=%s workspace=%s",
        user_id,
        original_name,
        workspace,
    )
    return workspace


def save_temp_archive(content: bytes, original_name: str = "bundle.zip") -> Path:
    """Write upload bytes to a temp file, preserving original basename when possible."""
    base = os.path.basename(original_name) or "bundle.zip"
    # Keep extension for logging; put file in a temp dir so we can set basename.
    tmpdir = tempfile.mkdtemp(prefix="dropvault_import_")
    path = Path(tmpdir) / base
    path.write_bytes(content)
    logger.info("import_bundle temp_archive path=%s size=%s", path, len(content))
    return path


def cleanup_temp(path: Path) -> None:
    try:
        parent = path.parent
        if path.exists():
            path.unlink()
        # remove temp dir if we created one
        if parent.name.startswith("dropvault_import_"):
            shutil.rmtree(parent, ignore_errors=True)
    except OSError:
        pass

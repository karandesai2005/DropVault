"""
Fetch-from-URL helper using urllib3==1.26.4.

TIER "not reachable":
  This module is imported for completeness of the feature surface, but
  download_from_url() is NEVER called from any route or UI handler.
  The "Fetch from URL" feature exists as dead code only — no route wires
  it up, no template button invokes it.
"""

import logging
from pathlib import Path

import urllib3  # urllib3==1.26.4 — present but not invoked at runtime via routes

logger = logging.getLogger("dropvault.fetch_url")

# Module-level pool so urllib3 is clearly imported/initialized as a dependency.
# Nothing in routes/ calls into this module's functions.
_http = urllib3.PoolManager()


def download_from_url(url: str, dest_path: Path) -> int:
    """
    Download a remote resource with urllib3 and write it to dest_path.

    DEAD CODE: not registered on any FastAPI route and not linked from UI.
    Kept intentionally for static reachability analysis demos that contrast
    with runtime observation.
    """
    logger.info("fetch_url start url=%s dest=%s", url, dest_path)
    resp = _http.request("GET", url, preload_content=False)
    try:
        data = resp.read()
        dest_path.write_bytes(data)
        size = len(data)
        logger.info("fetch_url ok url=%s size=%s", url, size)
        return size
    finally:
        resp.release_conn()

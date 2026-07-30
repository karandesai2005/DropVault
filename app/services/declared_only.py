"""
Declared-only dependency marker (true "Not Reachable" tier).

``requests==2.25.1`` is pinned in requirements.txt and installed into the
runtime image, but it is intentionally NEVER imported — not here, not in
``app.main``, not in any route or service.

This file exists only so the codebase documents the tier. Do not add
``import requests`` anywhere if you want scanners to classify this package as
completely unused (distinct from urllib3, which is imported at process start
but has a dead download() path).
"""

# Intentionally empty of third-party imports.
DECLARED_ONLY_PACKAGE = "requests"
DECLARED_ONLY_VERSION = "2.25.1"

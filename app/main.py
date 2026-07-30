"""
DropVault — FastAPI application entrypoint.
"""

import logging
import sys

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.database import init_db
from app.routes import admin_routes, auth_routes, files_routes, health
from app.services.storage import ensure_dirs

# TIER "not reachable": import urllib3-backed helper so it appears in the static
# import graph / requirements, but never call download_from_url() from any route.
from app.services import fetch_url as _fetch_url_dead  # noqa: F401

# ---------------------------------------------------------------------------
# Logging — all feature traffic to stdout for runtime observation demos
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("dropvault")


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        logger.info("request method=%s path=%s", request.method, request.url.path)
        response = await call_next(request)
        logger.info(
            "response method=%s path=%s status=%s",
            request.method,
            request.url.path,
            response.status_code,
        )
        return response


def create_app() -> FastAPI:
    app = FastAPI(
        title="DropVault",
        version="1.0.0",
        description="Minimal Dropbox-style file sharing",
    )
    app.add_middleware(RequestLogMiddleware)

    app.include_router(health.router)
    app.include_router(auth_routes.router)
    app.include_router(files_routes.router)
    app.include_router(admin_routes.router)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        # Browser-friendly redirect to login on auth failures
        accept = request.headers.get("accept", "")
        if exc.status_code in (401, 403) and "text/html" in accept:
            if exc.status_code == 401:
                return RedirectResponse("/login", status_code=302)
            return RedirectResponse("/dashboard?error=forbidden", status_code=302)
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.on_event("startup")
    def on_startup():
        logger.info("dropvault_startup")
        ensure_dirs()
        init_db()
        logger.info("dropvault_ready")

    return app


app = create_app()

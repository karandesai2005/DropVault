import logging

from fastapi import APIRouter

logger = logging.getLogger("dropvault.health")
router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    logger.debug("health_check")
    return {"status": "ok", "service": "dropvault"}

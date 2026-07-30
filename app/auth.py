"""
Session authentication via PyJWT.

TIER "runtime confirmed": verify_token() is invoked on every authenticated
request through the get_current_user dependency. This path fires continuously
during normal app use (dashboard, upload, download, share, import).
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Optional

import jwt  # PyJWT==2.3.0
from fastapi import Cookie, Depends, HTTPException, Request, status
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User

logger = logging.getLogger("dropvault.auth")

SECRET_KEY = os.environ.get("DROPVAULT_SECRET", "dropvault-dev-secret-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24
COOKIE_NAME = "session_token"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int, username: str) -> str:
    """Issue a PyJWT session token (PyJWT==2.3.0)."""
    expire = datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": expire,
        "iat": datetime.utcnow(),
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
    # PyJWT 2.x returns str; older edge cases returned bytes
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    logger.info("jwt_encode user_id=%s username=%s", user_id, username)
    return token


def verify_token(token: str) -> dict:
    """
    Decode and verify a session JWT.

    Called on every authenticated request — runtime-confirmed reachability
    for PyJWT==2.3.0.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        logger.info(
            "jwt_verify_ok sub=%s username=%s",
            payload.get("sub"),
            payload.get("username"),
        )
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("jwt_verify_failed reason=expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
        )
    except jwt.InvalidTokenError as exc:
        logger.warning("jwt_verify_failed reason=invalid error=%s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token",
        )


def get_current_user(
    request: Request,
    session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    """
    FastAPI dependency: runs PyJWT verification on every protected route.
    This is the TIER "runtime confirmed" call site for PyJWT.
    """
    token = session_token
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        logger.info("auth_missing path=%s", request.url.path)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    payload = verify_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def get_current_user_optional(
    request: Request,
    session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Same as get_current_user but returns None instead of 401."""
    token = session_token
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        return None
    try:
        payload = verify_token(token)
        user_id = payload.get("sub")
        if not user_id:
            return None
        return db.query(User).filter(User.id == int(user_id)).first()
    except HTTPException:
        return None


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user

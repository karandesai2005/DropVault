import logging
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import (
    COOKIE_NAME,
    create_access_token,
    get_current_user_optional,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models.user import User

logger = logging.getLogger("dropvault.routes.auth")
router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request, user: Optional[User] = Depends(get_current_user_optional)):
    if user:
        return RedirectResponse("/dashboard", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("signup.html", {"request": request, "error": None})


@router.post("/signup")
def signup(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    logger.info("signup_attempt username=%s email=%s", username, email)
    existing = (
        db.query(User)
        .filter((User.username == username) | (User.email == email))
        .first()
    )
    if existing:
        logger.warning("signup_failed reason=duplicate username=%s", username)
        return templates.TemplateResponse(
            "signup.html",
            {"request": request, "error": "Username or email already taken"},
            status_code=400,
        )
    user = User(
        username=username.strip(),
        email=email.strip().lower(),
        password_hash=hash_password(password),
        is_admin=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/dashboard", status_code=status.HTTP_302_FOUND)
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    logger.info("signup_ok user_id=%s username=%s", user.id, user.username)
    return resp


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: Optional[User] = Depends(get_current_user_optional)):
    if user:
        return RedirectResponse("/dashboard", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    logger.info("login_attempt username=%s", username)
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password_hash):
        logger.warning("login_failed username=%s", username)
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid username or password"},
            status_code=401,
        )
    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/dashboard", status_code=status.HTTP_302_FOUND)
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    logger.info("login_ok user_id=%s username=%s", user.id, user.username)
    return resp


@router.post("/logout")
def logout():
    logger.info("logout")
    resp = RedirectResponse("/login", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie(COOKIE_NAME)
    return resp


@router.get("/logout")
def logout_get():
    logger.info("logout_get")
    resp = RedirectResponse("/login", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie(COOKIE_NAME)
    return resp

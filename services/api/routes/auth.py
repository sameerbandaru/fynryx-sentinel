from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from auth.csrf import issue_csrf
from auth.passwords import verify_password
from auth.sessions import create_session, revoke_session
from db.session import SessionLocal

router = APIRouter()
COOKIE = "sentinel_session"
CSRF_COOKIE = "sentinel_csrf"


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(payload: LoginIn, response: Response):
    with SessionLocal() as db:
        user = db.execute(
            text("select id, password_hash from users where email=:e and disabled_at is null"),
            {"e": payload.email},
        ).first()
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="invalid credentials")
        raw = create_session(db, user.id)
        db.commit()
    csrf = issue_csrf()
    response.set_cookie(
        COOKIE,
        raw,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=12 * 3600,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        secure=True,
        samesite="lax",
        max_age=12 * 3600,
        path="/",
    )
    return {"ok": True, "csrf_token": csrf}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    with SessionLocal() as db:
        revoke_session(db, request.cookies.get(COOKIE))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}

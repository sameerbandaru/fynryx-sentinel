from auth.csrf import issue_csrf
from auth.passwords import verify_password
from auth.sessions import create_session, load_session, revoke_session
from db.session import SessionLocal
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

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


@router.get("/auth/verify")
def verify(request: Request):
    with SessionLocal() as db:
        session = load_session(db, request.cookies.get(COOKIE))
        db.commit()
    if session is None:
        raise HTTPException(status_code=401, detail="unauthorized")
    return {"user_id": str(session.user_id)}


@router.post("/auth/users/{user_id}/revoke")
def revoke_user_sessions(user_id: str, request: Request):
    with SessionLocal() as db:
        current = load_session(db, request.cookies.get(COOKIE))
        if current is None:
            raise HTTPException(status_code=401, detail="unauthorized")
        role = db.execute(
            text("select role from users where id=:i"), {"i": current.user_id}
        ).scalar()
        if role != "admin":
            raise HTTPException(status_code=403, detail="admin required")
        revoked = db.execute(
            text(
                """update sessions set revoked_at=now()
                   where user_id=cast(:u as uuid) and revoked_at is null"""
            ),
            {"u": user_id},
        ).rowcount
        db.commit()
    return {"revoked": revoked}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    with SessionLocal() as db:
        revoke_session(db, request.cookies.get(COOKIE))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"ok": True}

import os

from auth.csrf import verify_csrf
from auth.sessions import load_session
from db.session import SessionLocal
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from middleware.limits import RateLimiter
from routes.artifacts import router as artifacts_router
from routes.auth import COOKIE, CSRF_COOKIE
from routes.auth import router as auth_router
from routes.comparisons import router as comparisons_router
from routes.findings import router as findings_router
from routes.fix_verification import router as fix_verification_router
from routes.governance import router as governance_router
from routes.health import router as health_router
from routes.integrations import router as integrations_router
from routes.monitored_checks import router as monitored_checks_router
from routes.progress import router as progress_router
from routes.reports import router as reports_router
from routes.runs import router as runs_router
from routes.settings import router as settings_router
from routes.targets import router as targets_router

app = FastAPI(title="Fynryx Sentinel API")
app.include_router(auth_router)
app.include_router(health_router)
app.include_router(runs_router)
app.include_router(findings_router)
app.include_router(progress_router)
app.include_router(reports_router)
app.include_router(artifacts_router)
app.include_router(comparisons_router)
app.include_router(fix_verification_router)
app.include_router(governance_router)
app.include_router(integrations_router)
app.include_router(monitored_checks_router)
app.include_router(targets_router)
app.include_router(settings_router)

CSRF_EXEMPT = {"/auth/login", "/auth/logout"}
PROTECTED_PREFIXES = (
    "/runs",
    "/findings",
    "/artifacts",
    "/targets",
    "/settings",
    "/projects",
    "/monitored-checks",
)
RATE_LIMITER = RateLimiter(int(os.environ.get("RATE_LIMIT_PER_MINUTE", "600")))


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    key = request.client.host if request.client else "unknown"
    if not RATE_LIMITER.allow(key):
        return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
    return await call_next(request)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    path = request.url.path

    if path.startswith(PROTECTED_PREFIXES):
        with SessionLocal() as db:
            session = load_session(db, request.cookies.get(COOKIE))
            db.commit()
        if session is None:
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        request.state.user_id = session.user_id

    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and path not in CSRF_EXEMPT:
        if not verify_csrf(
            request.headers.get("x-csrf-token"),
            request.cookies.get(CSRF_COOKIE),
        ):
            return JSONResponse({"detail": "csrf token missing or invalid"}, status_code=403)

    return await call_next(request)

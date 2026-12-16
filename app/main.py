import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, SQLModel, create_engine

from . import auth, service
from .config import ROOT, load_config

STATIC = ROOT / "static"
COOKIE = "session"


class ExerciseIn(BaseModel):
    date: dt.date
    minutes: float = Field(ge=0, le=1440)


class AppEventIn(BaseModel):
    event: Literal["open", "close"]
    app: str | None = Field(default=None, max_length=100)
    ts: dt.datetime | None = None


def create_app(
    settings: auth.Settings | None = None,
    cfg: dict | None = None,
    clock: Callable[[], dt.datetime] | None = None,
) -> FastAPI:
    settings = settings or auth.Settings.from_env()
    settings.validate()
    cfg = cfg or load_config()
    tz = ZoneInfo(cfg["app"]["timezone"])
    clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{settings.db_path}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    limiter = auth.LoginLimiter()

    app = FastAPI(title="gyrus", docs_url=None, redoc_url=None, openapi_url=None)

    def db():
        with Session(engine) as s:
            yield s

    # ---- auth helpers -------------------------------------------------
    def has_bearer(request: Request) -> bool:
        return auth.check_bearer(settings.api_token, request.headers.get("authorization"))

    def has_session(request: Request) -> bool:
        return auth.check_session(settings.session_secret, request.cookies.get(COOKIE))

    def unauthorized():
        return HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Bearer"})

    def require_bearer(request: Request) -> None:
        if not (settings.dev_mode or has_bearer(request)):
            raise unauthorized()

    def require_any(request: Request) -> None:
        if not (settings.dev_mode or has_bearer(request) or has_session(request)):
            raise unauthorized()

    def require_recompute(request: Request) -> None:
        if settings.dev_mode or has_bearer(request):
            return
        if has_session(request):
            origin = request.headers.get("origin")
            if origin and urlparse(origin).netloc == request.headers.get("host"):
                return
            raise HTTPException(403, "bad origin")
        raise unauthorized()

    def client_key(request: Request) -> str:
        # CF-Connecting-IP is trusted only because the app port is reachable solely via cloudflared.
        return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")

    # ---- public routes ------------------------------------------------
    @app.get("/healthz", response_class=PlainTextResponse)
    def healthz() -> str:
        return "ok"

    @app.get("/login")
    def login_page():
        return FileResponse(STATIC / "login.html")

    @app.post("/login")
    def login(request: Request, password: str = Form(...)):
        key = client_key(request)
        wait = limiter.retry_after(key)
        if wait > 0:
            return PlainTextResponse(
                "too many attempts", status_code=429, headers={"Retry-After": str(int(wait) + 1)}
            )
        if not auth.verify_password(password, settings.password_hash):
            limiter.fail(key)
            return RedirectResponse("/login?error=1", status_code=303)
        limiter.success(key)
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(
            COOKIE, auth.make_session(settings.session_secret),
            max_age=auth.SESSION_DAYS * 86400, httponly=True,
            secure=not settings.dev_mode, samesite="lax",
        )
        return resp

    @app.post("/logout")
    def logout():
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(COOKIE)
        return resp

    # ---- UI -----------------------------------------------------------
    @app.get("/")
    def index(request: Request):
        if not (settings.dev_mode or has_session(request)):
            return RedirectResponse("/login", status_code=303)
        html = (STATIC / "index.html").read_text()
        # only DEV_MODE pages get the flag that enables the ?size= override
        flag = "<script>window.DEV_MODE = true;</script>" if settings.dev_mode else ""
        return HTMLResponse(html.replace("<!--DEV-->", flag))

    # ---- ingest (bearer only) -----------------------------------------
    @app.post("/api/exercise", dependencies=[Depends(require_bearer)])
    def post_exercise(body: ExerciseIn, s: Session = Depends(db)):
        service.upsert_exercise(s, body.date, round(body.minutes), clock())
        return {"date": body.date, "minutes": round(body.minutes)}

    @app.post("/api/app-event", dependencies=[Depends(require_bearer)])
    def post_app_event(body: AppEventIn, s: Session = Depends(db)):
        now = clock()
        stored = service.add_app_event(s, body.ts or now, body.event, body.app, now, tz)
        return {"status": "stored" if stored else "duplicate"}

    # ---- reads --------------------------------------------------------
    @app.get("/api/brain", dependencies=[Depends(require_any)])
    def get_brain(s: Session = Depends(db)):
        now = clock()
        today = service.today_status(s, now, tz, cfg)
        trend = service.history(s, 7, now, tz, cfg)
        return {
            "size": round(today["brain_size"], 2),
            "today": {
                "exercise_min": today["exercise_min"],
                "scroll_min": round(today["scroll_min"], 1),
                "delta_preview": round(today["delta"], 3),
            },
            "trend_7d": [{"date": r["date"], "size": r["brain_size"]} for r in trend],
        }

    @app.get("/api/history", dependencies=[Depends(require_any)])
    def get_history(days: int = Query(30, ge=1, le=366), s: Session = Depends(db)):
        return service.history(s, days, clock(), tz, cfg)

    @app.get("/api/widget", dependencies=[Depends(require_bearer)])
    def get_widget(s: Session = Depends(db)):
        today = service.today_status(s, clock(), tz, cfg)
        size, w = today["brain_size"], cfg["widget"]
        if size >= w["happy_min"]:
            emoji = "😄"
        elif size >= w["ok_min"]:
            emoji = "🙂"
        elif size >= w["worried_min"]:
            emoji = "😟"
        else:
            emoji = "😵"
        return {
            "size": round(size, 1), "emoji_state": emoji,
            "exercise_min": today["exercise_min"], "scroll_min": round(today["scroll_min"], 1),
        }

    @app.post("/api/recompute", dependencies=[Depends(require_recompute)])
    def post_recompute(s: Session = Depends(db)):
        return {"days": service.recompute(s, clock(), tz, cfg)}

    if settings.dev_mode:

        @app.post("/api/debug/echo")
        async def debug_echo(request: Request):
            headers = {k: v for k, v in request.headers.items() if k != "authorization"}
            body = (await request.body()).decode(errors="replace")
            return JSONResponse({"method": request.method, "headers": headers, "body": body})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app

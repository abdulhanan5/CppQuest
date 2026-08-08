"""FastAPI application: auth + learning + gamification API, plus static frontend.

Run locally from the project root with:
    .venv/Scripts/python -m uvicorn backend.app:app --reload --port 8000

For production see README.md — CPPQUEST_ENV=production and CPPQUEST_SECRET are
both required, and the process refuses to start without a real secret.
"""
import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import auth, code_runner, content, db, gamification, security

log = logging.getLogger("cppquest")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
INDEX_FILE = FRONTEND_DIR / "index.html"

# Generic message for every failed credential check. Login must never reveal
# whether it was the email or the password that was wrong.
_BAD_CREDENTIALS = "Incorrect email or password."


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    security.install_protocol_error_filter(asyncio.get_running_loop(), log)
    if security.IS_PRODUCTION:
        log.info("CppQuest starting in PRODUCTION mode (HSTS on, errors redacted)")
    yield
    db.shutdown()


app = FastAPI(title="CppQuest API", version="1.1", lifespan=lifespan,
              # Hide interactive API docs in production: they map the whole
              # attack surface for free.
              docs_url=None if security.IS_PRODUCTION else "/docs",
              redoc_url=None, openapi_url=None if security.IS_PRODUCTION else "/openapi.json")

# Order matters — body cap runs outermost so oversized requests die before any
# other middleware allocates for them.
app.add_middleware(security.SecurityHeadersMiddleware)
_allowed_hosts = [h.strip() for h in os.environ.get("CPPQUEST_ALLOWED_HOSTS", "*").split(",") if h.strip()]
if _allowed_hosts and _allowed_hosts != ["*"]:
    # The platform knows our real external hostname; trust it over a hand-typed
    # one. Without this, a service that lands on a different name than the
    # blueprint guessed would 400 every single request — the allowlist locking
    # out the app itself rather than an attacker. Only consulted when an
    # allowlist is actually in force; it must never widen a "*" default.
    _platform_host = (os.environ.get("RENDER_EXTERNAL_HOSTNAME") or "").strip()
    if _platform_host and _platform_host not in _allowed_hosts:
        _allowed_hosts.append(_platform_host)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts)
app.add_middleware(security.BodySizeLimitMiddleware)


# ---- request models --------------------------------------------------------

class RegisterIn(BaseModel):
    email: EmailStr = Field(max_length=254)
    username: str = Field(min_length=2, max_length=24)
    password: str = Field(min_length=1, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class AnswerIn(BaseModel):
    key: str = Field(max_length=64)
    choice: int = Field(ge=0, le=32)


class RunIn(BaseModel):
    source: str = Field(max_length=20000)
    stdin: str = Field(default="", max_length=4000)


class ChallengeIn(BaseModel):
    key: str = Field(max_length=64)
    source: str = Field(max_length=20000)


class ThemeIn(BaseModel):
    theme: str = Field(max_length=32)


# ---- auth helpers ----------------------------------------------------------

def current_user(request: Request):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(401, "Not authenticated")
    parsed = auth.verify_token(header[7:])
    if parsed is None:
        raise HTTPException(401, "Invalid or expired token")
    uid, version = parsed
    row = db.query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not row:
        raise HTTPException(401, "Invalid or expired token")
    # A password change or "log out everywhere" bumps token_version, retiring
    # every token issued before it.
    if version != (row["token_version"] or 0):
        raise HTTPException(401, "Session expired, please log in again.")
    return dict(row)


def user_state(user: dict) -> dict:
    """The full public snapshot the frontend renders from."""
    uid = user["id"]
    level, into, need = gamification.level_bounds(user["xp"])
    solved_rows = db.query(
        "SELECT item_key FROM user_solved WHERE user_id=? AND kind IN ('quiz','challenge')", (uid,))
    solved = [r["item_key"] for r in solved_rows]
    ach_rows = db.query("SELECT achievement_key, unlocked_at FROM user_achievements WHERE user_id=?", (uid,))
    unlocked = {r["achievement_key"]: r["unlocked_at"] for r in ach_rows}
    return {
        "id": uid,
        "email": user["email"],
        "username": user["username"],
        "xp": user["xp"],
        "level": level,
        "xp_into_level": into,
        "xp_for_next": need,
        "title": gamification.title_for_level(level),
        "coins": user["coins"],
        "streak": user["streak"],
        "longest_streak": user["longest_streak"],
        "theme": user["theme"],
        "solved": solved,
        "solved_count": len(solved),
        "total_items": content.TOTAL_ITEMS,
        "themes": gamification.unlocked_themes(level),
        "all_themes": gamification.THEMES,
        "achievements": [
            {**a, "unlocked": a["key"] in unlocked, "unlocked_at": unlocked.get(a["key"])}
            for a in gamification.ACHIEVEMENTS
        ],
    }


# ---- auth routes -----------------------------------------------------------

@app.post("/api/auth/register")
def register(body: RegisterIn, request: Request):
    ip = security.client_ip(request)
    # Account creation is expensive (PBKDF2) and spammable — cap it hard per IP.
    security.enforce(f"register:{ip}", limit=5, window=3600,
                     message="Too many accounts created from this address. Try again later.")

    email = body.email.lower().strip()
    username = body.username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_ ]+", username):
        raise HTTPException(400, "Username may only contain letters, numbers, spaces and underscores.")
    if not username.strip("_ "):
        raise HTTPException(400, "Please choose a more descriptive username.")

    problem = auth.password_problem(body.password, email=email, username=username)
    if problem:
        raise HTTPException(400, problem)

    # One message for both the username and the email collision. Naming which
    # field clashed would turn registration into an enumeration oracle; naming
    # neither leaves the user stuck. This says enough to act on, and no more.
    _TAKEN = "That username or email is already registered. Try logging in instead."

    if db.query("SELECT id FROM users WHERE username=?", (username,), one=True):
        raise HTTPException(409, _TAKEN)

    pw_hash, salt = auth.hash_password(body.password)
    try:
        uid = db.insert_returning_id(
            "INSERT INTO users (email, username, password_hash, salt) VALUES (?,?,?,?) "
            "RETURNING id",
            (email, username, pw_hash, salt))
    except db.IntegrityError:
        raise HTTPException(409, _TAKEN) from None

    token = auth.create_token(uid, 0)
    user = db.query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    return {"token": token, "user": user_state(dict(user))}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    ip = security.client_ip(request)
    email = body.email.lower().strip()
    acct = security.account_key("login-acct", email)
    _THROTTLED = "Too many login attempts for this account. Please wait and try again."
    # Three limits: one stops a single host spraying many accounts, one stops a
    # botnet converging on one account, and the third is a per-(account, source)
    # ceiling recorded in the database so it survives a process restart. That
    # last one is deliberately not account-wide — see security.py for why an
    # account-wide durable lock would be a DoS anyone could trigger.
    security.enforce(f"login-ip:{ip}", limit=10, window=300,
                     message="Too many login attempts. Please wait a minute and try again.")
    security.enforce(acct, limit=8, window=900, message=_THROTTLED)
    security.login_guard(acct, ip, _THROTTLED)

    row = db.query("SELECT * FROM users WHERE email=?", (email,), one=True)
    if not row:
        # Spend the same ~100ms of PBKDF2 a real account would, so response
        # latency does not reveal whether this email is registered.
        auth.dummy_verify(body.password)
        security.record_login_failure(acct, ip)
        raise HTTPException(401, _BAD_CREDENTIALS)
    if not auth.verify_password(body.password, row["password_hash"], row["salt"]):
        security.record_login_failure(acct, ip)
        raise HTTPException(401, _BAD_CREDENTIALS)

    # Successful login clears both per-account budgets so a legitimate user who
    # fumbled their password a few times isn't left locked out.
    security.limiter.reset(acct)
    security.clear_login_failures(acct, ip)
    token = auth.create_token(row["id"], row["token_version"] or 0)
    return {"token": token, "user": user_state(dict(row))}


@app.get("/api/auth/me")
def me(user: dict = Depends(current_user)):
    return {"user": user_state(user)}


@app.post("/api/auth/logout-all")
def logout_all(user: dict = Depends(current_user)):
    """Invalidate every token issued for this account, including stolen ones."""
    db.execute("UPDATE users SET token_version = token_version + 1 WHERE id=?", (user["id"],))
    return {"ok": True}


# ---- content + progress ----------------------------------------------------

@app.get("/api/topics")
def topics():
    return {"topics": content.public_topics()}


@app.post("/api/answer")
def answer(body: AnswerIn, request: Request, user: dict = Depends(current_user)):
    security.enforce(f"answer:{user['id']}", limit=120, window=60,
                     message="Slow down a moment.")
    q = content.QUIZ_BY_KEY.get(body.key)
    if not q:
        raise HTTPException(404, "Unknown question.")
    correct = body.choice == q["answer"]
    result = None
    if correct:
        result = gamification.record_solved(user["id"], q["key"], "quiz", q["topic_id"])
    fresh = db.query("SELECT * FROM users WHERE id=?", (user["id"],), one=True)
    return {
        "correct": correct,
        "correct_choice": q["answer"],
        "explain": q["explain"],
        "reward": result,
        "user": user_state(dict(fresh)),
    }


@app.post("/api/run")
def run_code(body: RunIn, request: Request, user: dict = Depends(current_user)):
    # This endpoint forwards arbitrary C++ to a third-party compiler using OUR
    # egress IP. Unlimited access would make the app an open compute proxy and
    # get us blocked upstream. Per-user AND per-IP ceilings.
    security.enforce(f"run-user:{user['id']}", limit=20, window=60,
                     message="You're compiling very fast — please wait a few seconds.")
    security.enforce(f"run-ip:{security.client_ip(request)}", limit=40, window=60,
                     message="Too many compile requests from this address.")
    return code_runner.run_cpp(body.source, body.stdin)


@app.post("/api/challenge")
def submit_challenge(body: ChallengeIn, request: Request, user: dict = Depends(current_user)):
    security.enforce(f"run-user:{user['id']}", limit=20, window=60,
                     message="You're submitting very fast — please wait a few seconds.")
    security.enforce(f"run-ip:{security.client_ip(request)}", limit=40, window=60,
                     message="Too many compile requests from this address.")
    ch = content.CHALLENGE_BY_KEY.get(body.key)
    if not ch:
        raise HTTPException(404, "Unknown challenge.")
    res = code_runner.check_challenge(body.source, ch["expected_stdout"], ch.get("stdin", ""))
    reward = None
    if res.get("passed"):
        db.execute(
            "INSERT INTO code_submissions (user_id, challenge_key, source, passed) VALUES (?,?,?,1)",
            (user["id"], ch["key"], body.source))
        reward = gamification.record_solved(user["id"], ch["key"], "challenge", ch["topic_id"])
    fresh = db.query("SELECT * FROM users WHERE id=?", (user["id"],), one=True)
    return {**res, "reward": reward, "user": user_state(dict(fresh))}


@app.post("/api/theme")
def set_theme(body: ThemeIn, user: dict = Depends(current_user)):
    level = gamification.level_for_xp(user["xp"])
    allowed = {t["key"] for t in gamification.unlocked_themes(level)}
    if body.theme not in allowed:
        raise HTTPException(403, "That theme isn't unlocked yet.")
    db.execute("UPDATE users SET theme=? WHERE id=?", (body.theme, user["id"]))
    return {"ok": True, "theme": body.theme}


@app.get("/api/leaderboard")
def leaderboard():
    rows = db.query(
        "SELECT username, xp, level, streak FROM users ORDER BY xp DESC, username ASC LIMIT 20")
    return {"leaderboard": [dict(r) for r in rows]}


@app.get("/api/health")
def health():
    """Liveness probe for the hosting platform. Deliberately reveals nothing."""
    return {"status": "ok"}


# ---- error shaping ---------------------------------------------------------

@app.exception_handler(HTTPException)
def http_exc_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail},
                        headers=getattr(exc, "headers", None) or {})


@app.exception_handler(Exception)
def unhandled_exc_handler(request: Request, exc: Exception):
    """Log the real error, return an opaque one. Stack traces are for us, not attackers."""
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our end."})


# ---- static frontend -------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Serve the SPA shell with a per-request CSP nonce on the inline import map.

    Templating this one file is what lets script-src avoid 'unsafe-inline'.
    """
    html = INDEX_FILE.read_text(encoding="utf-8")
    nonce = getattr(request.state, "csp_nonce", "")
    html = html.replace("<script type=\"importmap\">", f"<script type=\"importmap\" nonce=\"{nonce}\">")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


# Registered last so /api/* and / take precedence. html=False keeps this a plain
# asset server — the SPA shell is served by the nonce-aware route above.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=False), name="frontend")

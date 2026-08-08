"""Security primitives: rate limiting, brute-force lockout, hardened headers.

Everything here is stdlib-only and process-local. That is deliberate for a
single-instance deployment. If you scale to multiple uvicorn workers or replicas,
move these counters into Redis first — process-local buckets would otherwise hand
an attacker N times the intended allowance (see README, "Scaling past one node").
"""
import hashlib
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from . import db


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


# Set CPPQUEST_ENV=production when serving the internet. This turns on HSTS,
# requires a real signing secret, and stops echoing internal error text.
IS_PRODUCTION = os.environ.get("CPPQUEST_ENV", "development").strip().lower() == "production"

# Only trust X-Forwarded-For when you KNOW a trusted proxy sets it. Trusting it
# unconditionally lets any client spoof its address and defeat every per-IP limit.
TRUST_PROXY = _flag("CPPQUEST_TRUST_PROXY")

# Hard ceiling on request bodies, enforced before we buffer or parse anything.
MAX_BODY_BYTES = int(os.environ.get("CPPQUEST_MAX_BODY", 64 * 1024))


def client_ip(request: Request) -> str:
    """Best-effort client address, used as the rate-limit identity."""
    if TRUST_PROXY:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()[:64]  # left-most hop is the origin client
    return (request.client.host if request.client else "unknown")[:64]


# ---- rate limiting ---------------------------------------------------------

class RateLimiter:
    """Token bucket: `limit` events per `window` seconds, per key.

    Buckets refill continuously instead of resetting on a fixed boundary, so an
    attacker cannot burst double the allowance across a window edge.
    """

    def __init__(self, sweep_every: float = 600.0):
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()
        self._sweep_every = sweep_every
        self._last_sweep = time.monotonic()

    def _sweep_locked(self, now: float) -> None:
        """Drop idle buckets so the dict can't grow without bound."""
        if now - self._last_sweep < self._sweep_every:
            return
        self._last_sweep = now
        for key in [k for k, (_, seen) in self._buckets.items()
                    if now - seen > self._sweep_every]:
            self._buckets.pop(key, None)

    def hit(self, key: str, limit: int, window: float) -> tuple[bool, int]:
        """Consume one token. Returns (allowed, retry_after_seconds)."""
        rate = limit / window
        now = time.monotonic()
        with self._lock:
            self._sweep_locked(now)
            tokens, last = self._buckets.get(key, (float(limit), now))
            tokens = min(float(limit), tokens + (now - last) * rate)
            if tokens < 1.0:
                self._buckets[key] = (tokens, now)
                return False, max(1, int((1.0 - tokens) / rate) + 1)
            self._buckets[key] = (tokens - 1.0, now)
            return True, 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)


limiter = RateLimiter()


def enforce(key: str, limit: int, window: float, message: str) -> None:
    """Consume a token or raise 429 with a Retry-After header."""
    allowed, retry = limiter.hit(key, limit, window)
    if not allowed:
        raise HTTPException(429, message, headers={"Retry-After": str(retry)})


def account_key(prefix: str, identity: str) -> str:
    """Rate-limit key for an account identity, without holding the raw email.

    Hashed so an attacker who somehow dumps process memory learns nothing about
    which addresses are registered.
    """
    digest = hashlib.sha256(identity.strip().lower().encode("utf-8")).hexdigest()[:32]
    return f"{prefix}:{digest}"


# ---- durable brute-force backstop ------------------------------------------
#
# The token bucket above lives in process memory, so it empties whenever the
# process does. On a free host that idles the container down after minutes of
# inactivity, an attacker could sleep through the spin-down and get a fresh
# allowance on every wake — the per-account limit would be worth nothing.
#
# So failures are also counted in the database. The bucket still governs normal
# traffic (it is in-memory and free); this is strictly the floor that survives a
# restart, which is why its limit is set slightly higher.
#
# The durable counter is keyed on the account AND the client address, never on
# the account alone. Locking an account outright would mean anyone who knows a
# user's email could spend 12 wrong passwords and lock the owner out for the
# whole window, renewably and now durably — turning brute-force defence into an
# availability hole. Pairing with the IP means an attacker can only lock out
# addresses they already control.
#
# The residual case is a distributed attack on one account from many addresses.
# That is what the in-memory account-wide bucket above (8 per 15 min) is for.
# It resets on a cold start, so the honest bound there is per-IP limits plus the
# cost of guessing: every attempt burns ~100ms of server PBKDF2, and the password
# policy rejects short and common passwords. Locking the account instead would
# trade that residual for a DoS anyone could trigger, which is a worse deal.

DURABLE_LOGIN_LIMIT = int(os.environ.get("CPPQUEST_LOGIN_MAX_FAILS") or 12)
DURABLE_LOGIN_WINDOW = int(os.environ.get("CPPQUEST_LOGIN_FAIL_WINDOW") or 900)

# Rows older than this are dead weight; pruned opportunistically.
_PRUNE_AFTER = 86400
_PRUNE_EVERY = 200
_prune_counter = 0
_prune_lock = threading.Lock()

_TS_FMT = "%Y-%m-%d %H:%M:%S"


def _stamp(offset: float = 0.0) -> str:
    """UTC timestamp in the fixed-width format the TEXT columns use.

    Fixed width and UTC means string comparison IS time comparison, so window
    checks are a plain `<` in SQL and work identically on SQLite and Postgres.
    """
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).strftime(_TS_FMT)


def _seconds_left(first_at: str, window: int) -> int:
    """How long until the window starting at `first_at` expires."""
    try:
        started = datetime.strptime(str(first_at)[:19], _TS_FMT).replace(tzinfo=timezone.utc)
    except ValueError:
        return window
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    return max(1, int(window - elapsed) + 1)


def _maybe_prune() -> None:
    global _prune_counter
    with _prune_lock:
        _prune_counter += 1
        if _prune_counter % _PRUNE_EVERY:
            return
    try:
        db.execute("DELETE FROM login_failures WHERE last_at < ?", (_stamp(-_PRUNE_AFTER),))
    except Exception:  # noqa: BLE001 — housekeeping must never fail a login
        pass


# Failures are counted per (account, IP) pair. Keying on the account alone
# would let anyone lock a user out; keying on IP alone would let a botnet
# distribute the attempts. The pair is the unit an attacker actually controls
# from — one socket — and it is what "lock this source out" means in practice.
_DURABLE_KEY = "lockout:{acct}:{ip}"


def _lock_key(acct: str, ip: str) -> str:
    return _DURABLE_KEY.format(acct=acct, ip=ip[:64])


def login_guard(acct: str, ip: str, message: str) -> None:
    """Raise 429 if this (account, source) pair has burned its durable budget."""
    row = db.query(
        "SELECT failures, first_at FROM login_failures WHERE account_key=?",
        (_lock_key(acct, ip),), one=True)
    if not row:
        return
    if str(row["first_at"]) < _stamp(-DURABLE_LOGIN_WINDOW):
        return  # window already rolled over; the next failure starts a new count
    if row["failures"] >= DURABLE_LOGIN_LIMIT:
        retry = _seconds_left(row["first_at"], DURABLE_LOGIN_WINDOW)
        raise HTTPException(429, message, headers={"Retry-After": str(retry)})


def record_login_failure(acct: str, ip: str) -> None:
    """Count one failed credential check, atomically, rolling the window over.

    Call this for a nonexistent account too. Skipping the write when the email
    is unknown would make the response measurably faster for unknown addresses,
    handing back the enumeration oracle that dummy_verify() exists to close.
    """
    key = _lock_key(acct, ip)
    now, cutoff = _stamp(), _stamp(-DURABLE_LOGIN_WINDOW)
    db.execute(
        "INSERT INTO login_failures (account_key, failures, first_at, last_at) "
        "VALUES (?, 1, ?, ?) "
        "ON CONFLICT(account_key) DO UPDATE SET "
        "  failures = CASE WHEN login_failures.first_at < ? "
        "                  THEN 1 ELSE login_failures.failures + 1 END, "
        "  first_at = CASE WHEN login_failures.first_at < ? "
        "                  THEN ? ELSE login_failures.first_at END, "
        "  last_at  = ?",
        (key, now, now, cutoff, cutoff, now, now))
    _maybe_prune()


def clear_login_failures(acct: str, ip: str) -> None:
    """A correct password proves the owner is here — wipe the failure history.

    Only for this source. A lock earned by some other address stays put; the
    real owner logging in must not launder an attacker's budget clean.
    """
    db.execute("DELETE FROM login_failures WHERE account_key=?", (_lock_key(acct, ip),))



# ---- log-flood suppression -------------------------------------------------
#
# A malformed request can leave h11 unable to send its own 400: the connection is
# already in MUST_CLOSE, so `send_400_response` raises LocalProtocolError, which
# escapes into the event loop and gets logged as a ~35-line traceback. The client
# still gets a 400 and the server is unharmed, but each junk byte sequence costs
# us 35 log lines. Left alone, that is a log-volume DoS: an attacker fills the
# host's retention (or bill) from one socket, and drowns real signal doing it.
#
# So collapse that one known-benign exception into a periodic one-line summary.
# Everything else still goes to asyncio's real handler, untouched.

_QUIET_EXC = "LocalProtocolError"
_flood_lock = threading.Lock()
_flood_count = 0
_flood_last_report = 0.0
_FLOOD_REPORT_EVERY = 60.0


def install_protocol_error_filter(loop, logger) -> None:
    """Collapse h11 MUST_CLOSE tracebacks into a rate-limited one-liner."""
    fallback = loop.get_exception_handler() or loop.default_exception_handler

    def handler(loop_, context):
        exc = context.get("exception")
        # Matched by name, not by import: h11 is uvicorn's dependency, not ours,
        # and this must not become a hard import that breaks on another server.
        if exc is not None and type(exc).__name__ == _QUIET_EXC:
            global _flood_count, _flood_last_report
            now = time.monotonic()
            with _flood_lock:
                _flood_count += 1
                count = _flood_count
                due = now - _flood_last_report >= _FLOOD_REPORT_EVERY
                if due:
                    _flood_last_report = now
                    _flood_count = 0
            if due:
                logger.warning(
                    "Dropped %d malformed-request protocol error(s) in the last %ds "
                    "(clients sent unparseable HTTP; each was answered with 400)",
                    count, int(_FLOOD_REPORT_EVERY))
            return
        fallback(loop_, context)

    loop.set_exception_handler(handler)


# ---- request size cap (raw ASGI so we can reject before buffering) ---------

class BodySizeLimitMiddleware:
    """Reject oversized bodies before FastAPI buffers or parses them.

    Pydantic's max_length only applies *after* the whole body is in memory, so
    without this a single large POST is a free out-of-memory kill.
    """

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, send) -> None:
        await JSONResponse({"detail": "Request body too large."}, status_code=413)(
            {"type": "http"}, lambda: None, send)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = None
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                declared = value
                break
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    await self._reject(send)
                    return
            except ValueError:
                await self._reject(send)
                return

        # Content-Length can be absent (chunked) or dishonest, so also count for real.
        seen = 0

        async def counting_receive():
            nonlocal seen
            message = await receive()
            if message.get("type") == "http.request":
                seen += len(message.get("body", b"") or b"")
                if seen > self.max_bytes:
                    # Truncate the stream; body parsing then fails closed with a 4xx.
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        await self.app(scope, counting_receive, send)


# ---- hardened response headers --------------------------------------------

def _csp(nonce: str) -> str:
    directives = [
        "default-src 'self'",
        # The import map is inline, so it needs the per-request nonce. No
        # 'unsafe-inline' for scripts — that would undo the whole policy.
        f"script-src 'self' 'nonce-{nonce}' https://cdnjs.cloudflare.com https://unpkg.com",
        # Ace and the theme engine set element styles; inline *styles* cannot
        # execute script, so this is a far smaller concession than script-src.
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self' https://cdnjs.cloudflare.com https://unpkg.com",
        "worker-src 'self' blob: https://cdnjs.cloudflare.com",
        "frame-ancestors 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "object-src 'none'",
    ]
    if IS_PRODUCTION:
        directives.append("upgrade-insecure-requests")
    return "; ".join(directives)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach defence-in-depth headers to every response, static files included."""

    async def dispatch(self, request: Request, call_next):
        nonce = secrets.token_urlsafe(16)
        request.state.csp_nonce = nonce
        response: Response = await call_next(request)
        h = response.headers
        h["Content-Security-Policy"] = _csp(nonce)
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(), payment=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if IS_PRODUCTION:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Never let a proxy or browser cache an authenticated API response.
        if request.url.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        return response


"""Authentication: pbkdf2 password hashing + HMAC-signed session tokens (stdlib only).

Security notes for anyone changing this file:

* The signing secret MUST be stable and private. In production it comes from
  CPPQUEST_SECRET and the process refuses to start without it — an auto-generated
  per-process secret silently breaks multi-worker auth and dies with the container.
* verify_password is deliberately constant-cost. Callers must run
  dummy_verify() when the account does not exist, or response latency leaks
  which emails are registered.
* Tokens carry a version that is checked against the user row, so a password
  change or "log out everywhere" invalidates already-issued tokens.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import stat
import time

from . import db

_PBKDF2_ROUNDS = 200_000
_TOKEN_TTL = 60 * 60 * 24 * 14  # 14 days

MIN_PASSWORD_LENGTH = 10

# Rejected outright regardless of length. Short list on purpose: it blocks the
# passwords that actually show up in credential-stuffing lists without pretending
# to be a full zxcvbn. Rate limiting is what stops online guessing.
_WEAK_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890",
    "qwertyuiop", "qwerty123", "letmein123", "iloveyou", "welcome1", "welcome123",
    "admin123", "administrator", "changeme", "passw0rd", "p@ssw0rd", "abc12345",
    "football", "baseball", "sunshine", "princess", "dragon123", "monkey123",
    "trustno1", "starwars", "computer", "whatever", "superman", "michael1",
    "cppquest", "cppquest123", "1q2w3e4r", "zaq12wsx", "qazwsxedc",
}


def _load_secret() -> bytes:
    env = os.environ.get("CPPQUEST_SECRET", "").strip()
    if env:
        if len(env) < 32:
            raise RuntimeError(
                "CPPQUEST_SECRET is too short — use at least 32 characters. "
                "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
        return env.encode("utf-8")

    if os.environ.get("CPPQUEST_ENV", "development").strip().lower() == "production":
        raise RuntimeError(
            "CPPQUEST_SECRET must be set when CPPQUEST_ENV=production.\n"
            "Without it each worker would sign tokens with a different key and "
            "every restart would log all users out.\n"
            "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")

    # Development only: persist a random secret so local sessions survive reloads.
    secret_file = db.DATA_DIR / ".secret"
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        _restrict(secret_file)
        return secret_file.read_bytes()
    value = secrets.token_bytes(32)
    secret_file.touch(mode=0o600, exist_ok=True)
    secret_file.write_bytes(value)
    _restrict(secret_file)
    return value


def _restrict(path) -> None:
    """Make the secret owner-only. Best effort: Windows ACLs ignore chmod bits."""
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)  # 0600
    except OSError:
        pass


_SECRET = _load_secret()


# ---- password policy -------------------------------------------------------

def password_problem(password: str, *, email: str = "", username: str = "") -> str | None:
    """Return a human-readable reason the password is unacceptable, else None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > 128:
        return "Password must be at most 128 characters."
    lowered = password.lower()
    if lowered in _WEAK_PASSWORDS:
        return "That password is too common. Please choose something less guessable."
    if lowered.isdigit():
        return "Password cannot be only digits."
    if len(set(password)) < 5:
        return "Password is too repetitive. Please use a greater variety of characters."
    local_part = email.split("@")[0].lower() if email else ""
    for personal in (local_part, username.lower() if username else ""):
        if personal and len(personal) >= 3 and personal in lowered:
            return "Password must not contain your name or email address."
    return None


# ---- password hashing ------------------------------------------------------

def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ROUNDS)
    return dk.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash)


_DUMMY_SALT = secrets.token_hex(16)


def dummy_verify(password: str) -> None:
    """Burn the same CPU as a real check, for logins against unknown accounts.

    Without this the 'no such user' path returns in microseconds while a real
    account costs ~100ms of PBKDF2 — a trivially measurable enumeration oracle.
    """
    hash_password(password, _DUMMY_SALT)


# ---- tokens ----------------------------------------------------------------

def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sign(body: str) -> str:
    return _b64e(hmac.new(_SECRET, body.encode("ascii"), hashlib.sha256).digest())


def create_token(user_id: int, token_version: int = 0) -> str:
    payload = {"uid": user_id, "v": token_version, "exp": int(time.time()) + _TOKEN_TTL}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_sign(body)}"


def verify_token(token: str) -> tuple[int, int] | None:
    """Return (user_id, token_version) for a valid token, else None."""
    if not token or len(token) > 1024:
        return None
    try:
        body, sig = token.split(".", 1)
    except ValueError:
        return None
    if not hmac.compare_digest(sig, _sign(body)):
        return None
    try:
        payload = json.loads(_b64d(body))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    uid, version, exp = payload.get("uid"), payload.get("v", 0), payload.get("exp", 0)
    if not isinstance(uid, int) or not isinstance(version, int) or not isinstance(exp, int):
        return None
    if exp < int(time.time()):
        return None
    return uid, version

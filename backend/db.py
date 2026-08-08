"""Storage layer with two interchangeable backends.

    DATABASE_URL set    -> PostgreSQL (psycopg 3 + pool). Production, where the
                           host gives us no persistent disk to put SQLite on.
    DATABASE_URL unset  -> SQLite on local disk. Development.

Callers get one API either way: query(), execute(), insert_returning_id(),
IntegrityError. Every SQL string in the app is written in the subset both engines
accept, so no call site needs to know which backend is live:

    placeholders     '?'                         (rewritten to %s for Postgres here)
    insert-or-skip   INSERT ... ON CONFLICT DO NOTHING
    new row id       INSERT ... RETURNING id     (never cur.lastrowid)
    upsert           ON CONFLICT (cols) DO UPDATE SET ...
    current time     db.now_text() bound as a parameter

Timestamp columns are TEXT on both engines. That is deliberate: it keeps row
values identical in shape whichever backend is running, so JSON responses and
date parsing behave the same and there is only one code path to reason about.
"""
import os
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip()
USING_POSTGRES = bool(DATABASE_URL)

BASE_DIR = Path(__file__).resolve().parent.parent

# SQLite only. MUST point at a persistent volume if you run the SQLite backend in
# production: the default sits inside the app directory, which on a container host
# is part of the image and is destroyed on every redeploy, taking every account
# with it. On a host without a disk, set DATABASE_URL instead.
DATA_DIR = Path(os.environ.get("CPPQUEST_DATA_DIR") or (BASE_DIR / "data")).resolve()
DB_PATH = DATA_DIR / "app.db"

if USING_POSTGRES:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    # Tuple so `except db.IntegrityError` keeps working unchanged. UniqueViolation
    # is a subclass of IntegrityError, so this covers the duplicate-email case.
    IntegrityError = (sqlite3.IntegrityError, psycopg.errors.IntegrityError)
else:
    IntegrityError = (sqlite3.IntegrityError,)

_local = threading.local()
_pool = None
_pool_lock = threading.Lock()


def now_text() -> str:
    """Current UTC time in the one format both backends store as TEXT."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _dsn() -> str:
    # Neon (and every managed Postgres worth using) requires TLS. Add it rather
    # than trusting the pasted URL to carry it.
    dsn = DATABASE_URL
    if "sslmode=" not in dsn:
        dsn += ("&" if "?" in dsn else "?") + "sslmode=require"
    return dsn


def _get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    _dsn(),
                    min_size=1,
                    max_size=int(os.environ.get("CPPQUEST_PG_POOL") or 6),
                    timeout=20.0,
                    # Managed Postgres suspends idle instances and drops the TCP
                    # connection with it. Recycle before that happens, and check
                    # on checkout so a stale socket becomes a short wait for a
                    # fresh connection instead of a 500 for the user.
                    max_lifetime=300.0,
                    max_idle=120.0,
                    check=ConnectionPool.check_connection,
                    kwargs={"row_factory": dict_row, "autocommit": True},
                    open=True,
                )
    return _pool


def get_conn() -> sqlite3.Connection:
    """SQLite connection for this thread. Not used on the Postgres backend."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        # Without this, concurrent writers raise "database is locked" instead of
        # waiting their turn — the classic SQLite-under-real-traffic failure.
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA synchronous=NORMAL")
        _local.conn = conn
    return conn


_LITERAL = re.compile(r"'(?:[^']|'')*'")


def _translate(sql: str) -> str:
    """Rewrite '?' placeholders to psycopg's '%s' and escape literal '%'.

    Quoted string literals are copied through untouched, so a '?' or '%' inside
    one is never mistaken for a placeholder.
    """
    out, pos = [], 0
    for m in _LITERAL.finditer(sql):
        out.append(sql[pos:m.start()].replace("%", "%%").replace("?", "%s"))
        out.append(m.group(0))
        pos = m.end()
    out.append(sql[pos:].replace("%", "%%").replace("?", "%s"))
    return "".join(out)


class _Result:
    """What execute() hands back, identical on both backends.

    Only rowcount is exposed. lastrowid is deliberately absent: it does not exist
    on Postgres, so call sites use insert_returning_id() instead.
    """

    __slots__ = ("rowcount",)

    def __init__(self, rowcount: int):
        self.rowcount = rowcount


# The two schemas differ only in how an id auto-increments and how a TEXT column
# spells "now". Keep them edited in lockstep; columns and constraints must match.
SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    xp            INTEGER NOT NULL DEFAULT 0,
    level         INTEGER NOT NULL DEFAULT 1,
    coins         INTEGER NOT NULL DEFAULT 0,
    streak        INTEGER NOT NULL DEFAULT 0,
    longest_streak INTEGER NOT NULL DEFAULT 0,
    last_active   TEXT,
    theme         TEXT NOT NULL DEFAULT 'nebula',
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS user_progress (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    topic_id   TEXT NOT NULL,
    best_score INTEGER NOT NULL DEFAULT 0,
    completed  INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, topic_id)
);

CREATE TABLE IF NOT EXISTS user_solved (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_key  TEXT NOT NULL,
    kind      TEXT NOT NULL,
    topic_id  TEXT,
    solved_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, item_key)
);

CREATE TABLE IF NOT EXISTS user_achievements (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    achievement_key TEXT NOT NULL,
    unlocked_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, achievement_key)
);

CREATE TABLE IF NOT EXISTS code_submissions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    challenge_key TEXT,
    source        TEXT,
    passed        INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS login_failures (
    account_key TEXT PRIMARY KEY,
    failures    INTEGER NOT NULL DEFAULT 0,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL
);
"""

SCHEMA_POSTGRES = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    email         TEXT UNIQUE NOT NULL,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    xp            INTEGER NOT NULL DEFAULT 0,
    level         INTEGER NOT NULL DEFAULT 1,
    coins         INTEGER NOT NULL DEFAULT 0,
    streak        INTEGER NOT NULL DEFAULT 0,
    longest_streak INTEGER NOT NULL DEFAULT 0,
    last_active   TEXT,
    theme         TEXT NOT NULL DEFAULT 'nebula',
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);

CREATE TABLE IF NOT EXISTS user_progress (
    id         INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    topic_id   TEXT NOT NULL,
    best_score INTEGER NOT NULL DEFAULT 0,
    completed  INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text),
    UNIQUE(user_id, topic_id)
);

CREATE TABLE IF NOT EXISTS user_solved (
    id        INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_key  TEXT NOT NULL,
    kind      TEXT NOT NULL,
    topic_id  TEXT,
    solved_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text),
    UNIQUE(user_id, item_key)
);

CREATE TABLE IF NOT EXISTS user_achievements (
    id             INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    achievement_key TEXT NOT NULL,
    unlocked_at    TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text),
    UNIQUE(user_id, achievement_key)
);

CREATE TABLE IF NOT EXISTS code_submissions (
    id            INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    challenge_key TEXT,
    source        TEXT,
    passed        INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP::text)
);

CREATE TABLE IF NOT EXISTS login_failures (
    account_key TEXT PRIMARY KEY,
    failures    INTEGER NOT NULL DEFAULT 0,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS idx_solved_user     ON user_solved (user_id);
CREATE INDEX IF NOT EXISTS idx_solved_topic    ON user_solved (user_id, topic_id);
CREATE INDEX IF NOT EXISTS idx_solved_kind     ON user_solved (user_id, kind);
CREATE INDEX IF NOT EXISTS idx_ach_user        ON user_achievements (user_id);
CREATE INDEX IF NOT EXISTS idx_subs_user       ON code_submissions (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_users_xp        ON users (xp DESC);
"""

# Columns added after the first release. Applied idempotently on startup so an
# existing database upgrades in place instead of needing a wipe. New Postgres
# databases get these from SCHEMA_POSTGRES directly; the check still runs so a
# database created by an older build converges to the same shape.
MIGRATIONS = [
    ("users", "token_version", "INTEGER NOT NULL DEFAULT 0"),
]


def _columns_pg(cur, table: str) -> set:
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s",
        (table,),
    )
    return {r["column_name"] for r in cur.fetchall()}


def _init_postgres() -> None:
    with _get_pool().connection() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_POSTGRES)
        for table, column, decl in MIGRATIONS:
            if column not in _columns_pg(cur, table):
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        cur.execute(INDEXES)


def _init_sqlite() -> None:
    conn = get_conn()
    conn.executescript(SCHEMA_SQLITE)
    for table, column, decl in MIGRATIONS:
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    conn.executescript(INDEXES)
    conn.commit()


def init_db() -> None:
    if USING_POSTGRES:
        _init_postgres()
    else:
        _init_sqlite()


def _pg(sql: str, params):
    """Prepare (sql, params) for psycopg."""
    if params:
        return _translate(sql), tuple(params)
    # Nothing to bind. Hand psycopg the SQL verbatim with params=None so it skips
    # placeholder parsing entirely — a literal '%' is then never a format spec,
    # and multi-statement scripts (the schema, the index block) are allowed.
    return sql, None


def query(sql: str, params=(), one: bool = False):
    """Run a SELECT. Rows are mapping-like on both backends (row['col'] works)."""
    if USING_POSTGRES:
        stmt, args = _pg(sql, params)
        with _get_pool().connection() as conn, conn.cursor() as cur:
            cur.execute(stmt, args)
            rows = cur.fetchall()
    else:
        rows = get_conn().execute(sql, params).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql: str, params=()) -> _Result:
    """Run a write. Returns a result exposing .rowcount on both backends."""
    if USING_POSTGRES:
        stmt, args = _pg(sql, params)
        with _get_pool().connection() as conn, conn.cursor() as cur:
            cur.execute(stmt, args)
            return _Result(cur.rowcount)
    conn = get_conn()
    cur = conn.execute(sql, params)
    conn.commit()
    return _Result(cur.rowcount)


def insert_returning_id(sql: str, params=()) -> int:
    """INSERT and return the new row's id.

    `sql` must end with `RETURNING id`. SQLite has supported RETURNING since
    3.35 (Python 3.13 ships well past that), so one statement serves both
    backends and no call site ever touches lastrowid.
    """
    row = query(sql, params, one=True)
    if row is None:
        raise RuntimeError("INSERT ... RETURNING id produced no row")
    return int(row["id"])


def shutdown() -> None:
    """Release connections on process exit.

    Called from the app's lifespan so a Render redeploy closes its Postgres
    sessions instead of leaving them for the server to time out — Neon's free
    tier has a small connection ceiling, and leaked sessions eat into it.
    """
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
    conn = getattr(_local, "conn", None)
    if conn is not None:
        conn.close()
        _local.conn = None


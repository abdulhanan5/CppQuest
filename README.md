# ◆ CppQuest — Practice C++ & OOP in a 3D Learning Galaxy

An interactive, gamified web app where students practice C++ and Object-Oriented
Programming. Learners orbit a 3D "galaxy" of topic planets, answer concept
quizzes, and write **real C++ that compiles and runs in the cloud** — earning XP,
levels, streaks, achievements, coins, and unlockable themes along the way.

Built as a self-contained full stack: a Python/FastAPI backend with a local
SQLite database, and a zero-build vanilla-JS frontend (Three.js + Ace editor
loaded from CDNs). No Node, no Docker, no local C++ toolchain required.

---

## Table of contents
1. [What it does](#what-it-does)
2. [Architecture](#architecture)
3. [Project layout](#project-layout)
4. [Quick start](#quick-start)
5. [How to use the app](#how-to-use-the-app)
6. [Configuration (env vars)](#configuration-env-vars)
7. [The C++ code runner](#the-c-code-runner)
8. [Data & privacy](#data--privacy)
9. [API reference](#api-reference)
10. [Deployment](#deployment)
11. [Troubleshooting](#troubleshooting)
12. [Roadmap](#roadmap)

---

## What it does

- **Email account creation + login.** Passwords are salted and hashed with
  PBKDF2-HMAC-SHA256 (200,000 rounds). Sessions are stateless HMAC-signed tokens
  with a 14-day lifetime.
- **8 topic "planets"** spanning the C++/OOP curriculum:
  Variables & I/O · Control Flow · Functions & Recursion · Pointers & References ·
  Classes & Objects · Constructors & Destructors · Inheritance · Polymorphism.
- **32 practice items** — 24 multiple-choice concept quizzes (each with an
  explanation) and 8 hands-on coding challenges validated against expected output.
- **Live C++ execution.** The in-browser Ace editor sends your code to a cloud
  compiler (GCC 13) and streams back real stdout / compiler errors.
- **Full gamification loop** to drive return visits:
  - **XP & levels** with escalating curve and earned **titles** (Novice → …).
  - **Daily streak** with a bonus for your first activity each day.
  - **10 achievements** (first steps, 5 quizzes, first passing program,
    encapsulation, polymorphism, 3- & 7-day streaks, level 5, halfway, 100%).
  - **Coins** awarded alongside XP.
  - **Unlockable cosmetic themes** (Nebula → Ember → Aurora → Voidcore) that
    recolor the entire galaxy + UI, gated by level.
  - **Leaderboard** ranking learners by XP.
- **Progress persists per user** — every solved item, XP total, streak, and
  unlocked reward is stored server-side and restored on next login.
- **Resilient 3D.** The Three.js galaxy is lazy-loaded; if the CDN is blocked or
  WebGL is unavailable, the app automatically falls back to a 2D topic grid and
  stays fully usable.

---

## Architecture

```
                    Browser (vanilla JS, no build step)
   ┌───────────────────────────────────────────────────────────┐
   │  index.html                                                 │
   │   ├─ galaxy.js  ── Three.js (CDN) → 3D topic galaxy         │
   │   │                 (falls back to a 2D grid on failure)    │
   │   ├─ app.js     ── auth, drawers, gamification UI, theming  │
   │   └─ Ace editor (CDN) ── in-browser C++ editing            │
   └───────────────┬───────────────────────────────────────────┘
                   │  fetch() JSON + Bearer token
                   ▼
      FastAPI (backend/app.py)  ── serves API + static frontend
        ├─ auth.py          PBKDF2 hashing + HMAC session tokens
        ├─ content.py       curriculum: topics, quizzes, challenges
        ├─ gamification.py  XP/level/streak/achievement/theme engine
        ├─ code_runner.py   pluggable cloud C++ compiler client
        └─ db.py            SQLite (WAL), thread-local connections
                   │                         │
                   ▼                         ▼
            data/app.db (SQLite)     Cloud compiler (Wandbox by default)
```

**Why these choices**
- **SQLite, local** — the right database for accounts, progress, and
  leaderboards: transactional, queryable, zero-setup, one file. (Cloud *file*
  storage like Google Drive / OneDrive can't serve as an app database — it can't
  do concurrent queries or atomic updates. Use that 10 TB for media/backups
  instead; see [Roadmap](#roadmap).)
- **Stdlib-only crypto** — no external auth/crypto packages to audit or update;
  `hashlib.pbkdf2_hmac` + `hmac` are battle-tested and built in.
- **Cloud C++ execution** — students get a real GCC without installing anything,
  and the machine hosting the app needs no compiler or sandbox.
- **Zero-build frontend** — no bundler/toolchain; open the files and it runs.

---

## Project layout

```
New folder/
├─ backend/
│  ├─ __init__.py
│  ├─ app.py            FastAPI app: routes + static mount + Pydantic models
│  ├─ auth.py           password hashing, token create/verify
│  ├─ content.py        curriculum data + public (answer-stripped) serialization
│  ├─ gamification.py   XP curve, levels, titles, streaks, achievements, themes
│  ├─ code_runner.py    pluggable cloud C++ runner (wandbox/judge0/piston)
│  ├─ security.py       rate limits, brute-force lockout, hardened headers
│  └─ db.py             dual SQLite/Postgres layer: schema + query/execute helpers
├─ frontend/
│  ├─ index.html        HUD, drawers, auth overlay, importmap, CDN scripts
│  ├─ css/style.css     theming (CSS vars), 3D labels, drawers, 2D fallback
│  └─ js/
│     ├─ app.js         front-end controller (auth → app → gamification UI)
│     └─ galaxy.js      Three.js scene (stars, nebula, core, topic nodes)
├─ data/                created at runtime — app.db (SQLite) + .secret; gitignored
├─ .venv/               Python virtual environment
├─ .claude/launch.json  dev-server launch config (uvicorn on :8000)
├─ pentest.py           adversarial test suite, retargetable via PENTEST_BASE
├─ Dockerfile           production image (non-root, single worker)
├─ render.yaml          Render blueprint — secrets declared, never committed
├─ .env.example         every env var, documented; copy to .env (gitignored)
├─ requirements.txt     pinned backend dependencies
└─ README.md            this file
```

---

## Quick start

**Prerequisites:** Python 3.11+ on Windows (paths below use this repo's location).
An internet connection is needed for the CDNs (Three.js, Ace) and the cloud C++
compiler.

### 1. Install dependencies (one time)

The virtual environment already exists at `.venv`. Install/verify the backend
packages into it:

```bash
".venv/Scripts/python.exe" -m pip install -r requirements.txt
```

### 2. Start the server

```bash
".venv/Scripts/python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --app-dir "C:/Users/hanan/OneDrive/Desktop/New folder"
```

### 3. Open the app

Visit **http://127.0.0.1:8000** in your browser. Create an account and start
exploring the galaxy.

> **Inside this Claude environment**, the app is also wired to the preview
> launcher via `.claude/launch.json` (server name `cppquest`), so it can be
> started and previewed without a manual terminal.

To stop the server: press `Ctrl+C` in the terminal running uvicorn.

---

## How to use the app

1. **Create an account** with an email, username, and password (or log in).
2. **Explore the galaxy** — drag to orbit, scroll to zoom. Each glowing planet is
   a topic; its brightness grows as you complete its items.
3. **Click a planet** to open its drawer:
   - **Concept Quiz** — pick an answer; correct answers reveal an explanation and
     award XP. Wrong answers let you retry.
   - **Coding Challenge** — write C++ in the editor. **▶ Run** compiles and runs
     your code (with the challenge's sample input) so you can iterate.
     **Submit for XP** checks your output against the expected result; a match
     marks it solved and awards XP.
4. **Watch the rewards roll in** — toasts announce XP gains, new achievements, and
   unlocked themes; a full-screen celebration marks each level-up. Come back daily
   to keep your 🔥 streak alive.
5. **HUD buttons** (top-right):
   - 🏆 **Achievements** — your unlocked/locked badges.
   - 🎨 **Rewards** — preview and apply unlocked themes.
   - 📊 **Leaderboard** — top learners by XP.
   - ⎋ **Log out**.

---

## Configuration (env vars)

Every variable is optional **for local development** — the defaults work out of
the box. Production is different: `CPPQUEST_ENV=production` makes
`CPPQUEST_SECRET` mandatory (the process refuses to start without it), and on a
host with no persistent disk `DATABASE_URL` is mandatory too. See
[Deployment](#deployment) and `.env.example`.

### Core

| Variable | Default | Purpose |
|---|---|---|
| `CPPQUEST_ENV` | `development` | Set to `production` to enable HSTS, hide `/docs` + `/openapi.json`, and require a real signing secret. |
| `CPPQUEST_SECRET` | auto-generated `data/.secret` | HMAC key for signing session tokens. **Required** when `CPPQUEST_ENV=production` — a per-process fallback would log every user out on each restart. |

### Storage

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | — (SQLite) | Set it and the app uses **PostgreSQL**; leave it empty and it uses SQLite on local disk. Required on any host without a persistent disk, or every redeploy destroys all accounts. |
| `CPPQUEST_DATA_DIR` | `data/` | SQLite only, ignored when `DATABASE_URL` is set. Must be a real persistent volume in production. |
| `CPPQUEST_PG_POOL` | `6` | Max Postgres pool connections. Keep it low on a free tier with a small connection ceiling. |

### Hardening

| Variable | Default | Purpose |
|---|---|---|
| `CPPQUEST_ALLOWED_HOSTS` | `*` | Comma-separated `Host` allowlist, blocking Host-header poisoning. Set it to your real domain(s). |
| `CPPQUEST_TRUST_PROXY` | `0` | Read the client address from `X-Forwarded-For`. Set to `1` **only** behind a proxy you control — otherwise any client can spoof its IP and evade every per-IP limit. Leaving it off behind a proxy is also wrong: all traffic then shares one bucket, so one busy user locks out everyone. |
| `CPPQUEST_MAX_BODY` | `65536` | Max request body in bytes, rejected before parsing. |
| `CPPQUEST_LOGIN_MAX_FAILS` | `12` | Durable failed-login ceiling per **(account, source address)**, counted in the database so it survives a restart. Deliberately not account-wide: that would let anyone who knows your email lock you out. Keep it above the in-memory bucket (8 per 15 min) so that bucket governs normal traffic and this stays a backstop. |
| `CPPQUEST_LOGIN_FAIL_WINDOW` | `900` | Window in seconds for the counter above. |

### C++ runner

| Variable | Default | Purpose |
|---|---|---|
| `CPPQUEST_RUNNER` | `wandbox` | Cloud C++ provider: `wandbox`, `judge0`, or `piston`. |
| `WANDBOX_COMPILER` | `gcc-13.2.0` | Compiler ID when using Wandbox. |
| `JUDGE0_KEY` | — | RapidAPI key (required if `CPPQUEST_RUNNER=judge0`). |
| `JUDGE0_HOST` | `judge0-ce.p.rapidapi.com` | Judge0 RapidAPI host. |
| `PISTON_URL` | `https://emkc.org/api/v2/piston` | Piston endpoint (the public one is whitelist-only; point this at your own instance). |

Example — run with a fixed secret:

```bash
CPPQUEST_SECRET="change-me-to-a-long-random-string" ".venv/Scripts/python.exe" -m uvicorn backend.app:app --port 8000 --app-dir "C:/Users/hanan/OneDrive/Desktop/New folder"
```

To exercise the Postgres path locally, set `DATABASE_URL` in the same way. Both
backends are worth testing before a deploy, since only the schema DDL differs
between them and a mistake there shows up nowhere else.

---

## The C++ code runner

`backend/code_runner.py` abstracts C++ execution behind a **pluggable provider**
interface so the app is never hostage to one free service:

- **Wandbox** (default) — `https://wandbox.org`, no API key, GCC 13.
- **Judge0** — RapidAPI-hosted; set `JUDGE0_KEY`.
- **Piston** — self-hosted or whitelisted instance; set `PISTON_URL`.

Every provider returns the same shape
(`{ok, stdout, stderr, compile_output, error}`), so switching is a single env var.
Challenge correctness is judged on **trimmed stdout** matching the expected output
(compiler *warnings* are ignored so they don't fail an otherwise-correct program).

> **Note:** the public Piston API became whitelist-only on 2026-02-15, which is
> why the default is Wandbox. If you prefer Piston, run your own instance and set
> `PISTON_URL`.

---

## Data & privacy

- User data lives in **PostgreSQL** when `DATABASE_URL` is set, and in
  **`data/app.db`** (SQLite) otherwise. Same tables either way: `users`,
  `user_progress`, `user_solved`, `user_achievements`, `code_submissions`,
  `login_failures`.
- Passwords are **never stored in plaintext** — only a PBKDF2-HMAC-SHA256 hash +
  per-user random salt.
- Session tokens are HMAC-signed and expire after 14 days; the signing key is in
  `data/.secret` (or `CPPQUEST_SECRET`). Bumping a user's `token_version` (what
  `/api/auth/logout-all` does) instantly retires every token issued before it.
- `login_failures` stores only a **hashed** account key, never an email address,
  so the throttle table is not a list of who has an account here.
- To **reset all data**: on SQLite, stop the server and delete the `data/`
  folder — it is recreated empty on next launch. On Postgres, drop the tables;
  they are recreated on next start.
- **Back up** whatever is actually holding the data. On SQLite that is
  `data/app.db`. On a managed Postgres it is the provider's backup/branching
  feature — copying `data/app.db` from a production container backs up nothing,
  because in that configuration the file does not exist.

---

## API reference

All bodies are JSON. Authenticated routes require `Authorization: Bearer <token>`.

| Method | Path | Auth | Body / notes |
|---|---|---|---|
| `POST` | `/api/auth/register` | — | `{email, username, password}` → `{token, user}` |
| `POST` | `/api/auth/login` | — | `{email, password}` → `{token, user}` |
| `GET`  | `/api/auth/me` | ✓ | → `{user}` (restores session) |
| `GET`  | `/api/topics` | — | curriculum with answers/expected output **stripped** |
| `POST` | `/api/answer` | ✓ | `{key, choice}` → grade + updated user + reward |
| `POST` | `/api/run` | ✓ | `{source, stdin}` → compile/run output (no grading) |
| `POST` | `/api/challenge` | ✓ | `{key, source}` → pass/fail + reward if passed |
| `POST` | `/api/theme` | ✓ | `{theme}` → set active theme (must be unlocked) |
| `GET`  | `/api/leaderboard` | — | top learners by XP |

The `reward` object returned by `/api/answer` and `/api/challenge` carries
everything the frontend needs to animate: `xp_gained`, `events`, `leveled_up`,
`new_achievements`, and `theme_unlocked`.

---

## Deployment

The app ships as a Docker container and keeps all state in a **managed Postgres**,
so it runs on any Docker host and needs no persistent disk. It is deployed here on
**Back4App Containers** with **Neon** Postgres — both free, neither requiring a
credit card. `render.yaml` keeps the Render path working too.

### Why Postgres in production

Free container tiers give you **no persistent disk**. SQLite would live inside
the image, so every redeploy and every idle spin-down would take all accounts
with it. Setting `DATABASE_URL` moves state to Neon, which is durable.
The app runs on either backend unchanged — `backend/db.py` picks its driver from
`DATABASE_URL` and both engines see the same portable SQL.

Serverless platforms (Vercel and friends) were ruled out deliberately: the rate
limiter and brute-force counters are in-process, so a fresh cold start per
request would hand an attacker an unlimited allowance, and a ~15s cloud compile
does not fit comfortably in a free function timeout.

### 1. Provision the database

Create a Neon project and copy its connection string. It must carry
`sslmode=require` (the app appends it if missing).

### 2. Push the repository

Verify no secrets are staged before the first push — `data/` (holding `app.db`
and `.secret`) and `.env` are gitignored, so confirm they are absent from
`git status` rather than assuming.

### 3. Create the service

Point the host at this repo and let it build `./Dockerfile`. The image needs no
build args and no volume. Set a health check on `/api/health`, then set:

```
CPPQUEST_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(48))">
CPPQUEST_ENV=production
CPPQUEST_TRUST_PROXY=1
DATABASE_URL=<neon connection string>
CPPQUEST_PG_POOL=2
```

`CPPQUEST_TRUST_PROXY=1` is correct because the platform's router sets
`X-Forwarded-For` and the container is not reachable directly. Set it only behind
a proxy you control — reachable directly, it would let any client spoof its
address and evade every per-IP limit. `CPPQUEST_PG_POOL=2` trims the pool to fit
a 256 MB container; the default of 6 is sized for a larger host.

Leave `CPPQUEST_ALLOWED_HOSTS` **unset on the first deploy** — it defaults to `*`,
and a wrong value rejects every request with a 400, which looks like a broken
app rather than a misconfigured one. Once the real hostname serves traffic, set it
to that hostname and redeploy. On Render specifically you can skip this: the app
reads `RENDER_EXTERNAL_HOSTNAME` and adds the true hostname itself. Add any custom
domain to the list when you attach one.

`render.yaml` is a Render blueprint — Docker runtime, free plan, health check,
with both secrets declared `sync: false` so neither is ever committed. Other hosts
ignore it, so treat its `CPPQUEST_ALLOWED_HOSTS` value as Render-only.

### 4. Verify the live deployment

Point the adversarial suite at the public URL:

```bash
PENTEST_BASE=https://your-app.example.com .venv/Scripts/python pentest.py
```

Expect `target mode: production`, all checks passing, `/docs` and
`/openapi.json` returning **404**, and HSTS present with a max-age of at least a
year. The run registers one throwaway account and burns that IP's login budget
for ~15 minutes; both are intended and both expire.

Then confirm durability, which is the entire reason for the Postgres move:
register a user, trigger a redeploy, and log in again. The account must survive.

### Free-tier behaviour worth knowing

- Some free tiers **spin down when idle** (Render: ~15 minutes, then a 30-60s cold
  start; Back4App does not sleep). The in-memory rate-limit buckets reset with any
  restart, which is exactly why failed logins are also counted in the database.
- Neon autosuspends idle compute and drops the TCP connection. The pool recycles
  connections before that and checks them on checkout, so a resume surfaces as a
  short wait rather than a 500.
- Run **one worker**. The limiter is process-local, so N workers would hand out N
  times the intended allowance. To scale past one process, move those counters
  into Redis first.
- The container needs **outbound HTTPS** to reach the C++ compiler service. A host
  that restricts egress breaks `/api/run` and nothing else; see
  [The C++ code runner](#the-c-code-runner) for the alternate providers.

---

## Troubleshooting

- **Galaxy doesn't appear / shows a 2D grid.** The Three.js CDN was unreachable or
  WebGL is unavailable. The app intentionally falls back to a 2D grid and remains
  fully functional. Check the browser console and your network access to
  `unpkg.com`.
- **"Could not reach Wandbox".** The cloud compiler was unreachable (offline, or a
  restricted network blocking outbound HTTPS). Verify connectivity, or switch
  providers via `CPPQUEST_RUNNER`.
- **Logged out after a server restart.** You're using an auto-generated secret
  that changed. Set a fixed `CPPQUEST_SECRET` to keep sessions valid.
- **Server won't start in production.** `CPPQUEST_ENV=production` requires
  `CPPQUEST_SECRET`; the process refuses to boot without one rather than falling
  back to a per-process key that would log everyone out on every restart.
- **Every request returns 400 after adding a domain.** The hostname isn't in
  `CPPQUEST_ALLOWED_HOSTS`.
- **All accounts vanished after a redeploy.** The host has no persistent disk and
  `DATABASE_URL` wasn't set, so SQLite was written inside the container image.
  Set `DATABASE_URL`; see [Deployment](#deployment).
- **Port 8000 in use.** Pass a different `--port`.
- **Reset everything.** Stop the server and delete the `data/` folder (SQLite).
  On Postgres, drop the tables instead — they're recreated on next start.

---

## Roadmap

Natural next steps, roughly in priority order:

1. **Email verification & password reset.** Wire an SMTP provider (e.g. a
   transactional email service); send a signed verification link on registration
   and a reset link on request. The token machinery in `auth.py` already supports
   short-lived signed tokens.
2. **Put your 10 TB cloud storage to work — the right way.** Use Google
   Drive / OneDrive for what object storage is good at, not as the app database:
   - **Automated `app.db` backups** — nightly upload of a SQLite snapshot.
   - **Media & assets** — richer per-topic videos, diagrams, and downloadable
     example projects served from cloud storage via signed links.
   - **User code archives** — export a learner's full submission history.
3. **Managed database upgrade path.** If you outgrow single-file SQLite (many
   concurrent writers), move to Postgres. `db.py` isolates all SQL, so this is a
   contained change; the schema ports directly.
4. **More content & difficulty tiers.** Templates, STL, RAII/smart pointers,
   operator overloading; tag items easy/medium/hard and award scaled XP.
5. **Social layer.** Friends, weekly XP leagues, shareable achievement cards.
6. **Editor niceties.** Autosave drafts per challenge, multiple test cases with a
   visible pass/fail matrix, and hints that cost coins.

---

Built with FastAPI · SQLite · Three.js · Ace · Wandbox.

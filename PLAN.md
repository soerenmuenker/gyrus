# Brain Habit Tracker: Build Plan (Web + Docker)

A self-hosted web app that shows a brain illustration. The brain **grows** with exercise (goal: 30 min/day, from Apple Health) and **shrinks** with doomscrolling (time spent in selected iPhone apps). The iPhone sends data to the server through Apple Shortcuts automations.

The code lives in a **public GitHub repo**. The personal deployment runs on a **Raspberry Pi** at home, is reachable through a **Cloudflare Tunnel**, and is protected by a **password login**. Nothing personal (secrets, hostnames, health data) is ever committed.

```
iPhone
 ├─ Shortcut "Log exercise" (time automation, 3×/day) ──POST /api/exercise──┐  Bearer token
 ├─ Shortcut "App opened/closed" (doomscroll apps) ─────POST /api/app-event─┤  Bearer token
 ├─ Scriptable widget ──────────────────────────────────GET  /api/widget ───┤  Bearer token
 └─ Safari / Home Screen PWA ───────────────────────────GET  /  ────────────┤  Password login → session cookie
                                                                            ▼
                                            Cloudflare edge (HTTPS, your hostname)
                                                                            │ tunnel (outbound only)
                                                                            ▼
                  Raspberry Pi: docker compose
                    ├─ cloudflared   (private override file, not in git)
                    └─ app: FastAPI + SQLite (volume ./data, not in git)
```

---

## Guiding principles

- **Simple over clever.** One app container, one SQLite file, no frontend build step: plain HTML/CSS/JS served by FastAPI.
- **Idempotent ingest.** Shortcuts can run twice or fail, so every write must be safe to repeat.
- **Scoring is a pure function.** It's tested heavily and all numbers live in `config.toml`.
- **Single user.** One password for the browser, one bearer token for the phone automations. No user accounts.
- **Public code, private deployment.** The repo contains only code, generic defaults and `*.example` templates. Everything instance-specific comes from gitignored files on the Pi.
- **Fail closed.** Without a password hash, session secret and API token, the app refuses to start (unless `DEV_MODE=1`).
- **Timezone:** use `Europe/Berlin` for every "day" boundary.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLModel (SQLite), Pydantic |
| Auth | Stdlib only: `hashlib.scrypt` for the password hash, `hmac` signed session cookie. No new dependency |
| Frontend | Static `index.html` + `login.html` + vanilla JS + inline SVG, installable as a PWA (manifest + icon) |
| Tests | pytest + httpx TestClient; Playwright (optional) for a UI smoke test |
| Packaging | `Dockerfile` (python:3.12-slim, multi-arch, so it builds natively on the Pi's arm64) + `docker-compose.yml` with `./data` volume and healthcheck |
| Host | Raspberry Pi (64-bit Raspberry Pi OS, Docker + compose plugin). Data ideally on USB SSD, not the SD card |
| Exposure | Cloudflare Tunnel (`cloudflared` container, outbound connection only: no port forwarding on the router) |

---

## Public repo vs. private deployment

### What is committed (public)

| File | Content |
|---|---|
| `app/`, `static/`, `tests/`, `widget/` | Code. No hostnames, no tokens; placeholders like `https://<your-host>` |
| `config.toml` | Generic scoring defaults (not personal) |
| `docker-compose.yml` | App service only, reads `.env`, binds to `127.0.0.1:8000` only |
| `.env.example` | All variables with dummy values and a comment on how to generate each |
| `docker-compose.override.example.yml` | Template for the `cloudflared` service |
| `.gitignore`, `LICENSE` (MIT), `README.md`, `SHORTCUTS.md`, `DEPLOY.md` | Docs use placeholders only |

### What is gitignored (private)

```gitignore
# secrets & personal deployment
.env
.env.*
!.env.example
docker-compose.override.yml
# personal deploy files on the Mac (see below)
deploy/
# optional personal scoring overrides
config.local.toml

# personal data
data/
*.db
*.db-journal
*.db-wal
*.db-shm
backups/

# test / tool output (may contain screenshots of real data)
test-results/
playwright-report/
screenshots/
.pytest_cache/
__pycache__/
.venv/
.coverage
htmlcov/
.DS_Store
```

### Secrets and settings (`.env`)

| Variable | Purpose | Generate with |
|---|---|---|
| `API_TOKEN` | Bearer token for Shortcuts + widget | `python -c "import secrets;print(secrets.token_urlsafe(32))"` |
| `APP_PASSWORD_HASH` | scrypt hash of the login password | `make hash-password` (prompts, prints hash) |
| `SESSION_SECRET` | HMAC key for the session cookie | same as `API_TOKEN` |
| `TUNNEL_TOKEN` | Cloudflare Tunnel token | Cloudflare dashboard → Zero Trust → Tunnels |
| `TZ` | `Europe/Berlin` | n/a |
| `DEV_MODE` | `1` only locally: enables `?size=`, `/api/debug/echo`, no auth | n/a |

The hash format is `scrypt$…` style but uses `:` as separator (`scrypt:n:r:p:salt_hex:hash_hex`) so docker compose doesn't try to interpolate `$` in `.env`.

### Safety net against leaks

- Enable **GitHub secret scanning + push protection** on the repo (free for public repos).
- `make check-public`: fails if any tracked file matches `.env`, `*.db`, the real hostname or a token-like string (simple `git ls-files` + `grep`, no dependency). Run before every push.
- Commits use the GitHub `noreply` email address, so the author email isn't exposed.
- Never paste real tokens or hostnames into `CLAUDE.md`, `PLAN.md`, issues or commit messages.

---

## Getting the private files onto the Pi

The three kinds of non-public material travel differently:

| What | Source of truth | How it gets to the Pi |
|---|---|---|
| **Code** | public GitHub repo | Pi does `git clone https://github.com/<user>/gyrus.git` once, then `git pull`. Read-only HTTPS: no deploy key or GitHub credentials on the Pi |
| **Secrets / private config** (`.env`, `docker-compose.override.yml`, optional `config.local.toml`) | gitignored `deploy/` folder on the Mac (secrets also stored in your password manager as backup) | `rsync` over SSH from the Mac, done by `make deploy` |
| **Data** (`data/brain.db`) | **the Pi** (it's created there by the app) | Never copied *to* the Pi. Backups are pulled *from* the Pi (`make backup`) |

On the Mac the local dev setup uses its own `.env` with `DEV_MODE=1` and its own throwaway `data/`, so the real database never sits on the Mac except as a backup.

### Deploy flow (`make deploy`, runs on the Mac)

```bash
# PI_HOST comes from deploy/pi.env (gitignored), e.g. PI_HOST=pi@raspberrypi.local
rsync -av --chmod=F600 deploy/.env deploy/docker-compose.override.yml "$PI_HOST":~/gyrus/
ssh "$PI_HOST" 'cd ~/gyrus && git pull --ff-only && docker compose up -d --build'
```

- Only pushed code gets deployed (the Pi pulls from GitHub), so the Pi always runs what's public plus its private files.
- `rsync` only touches the named private files; it never deletes or overwrites `data/`.
- One-time Pi setup (documented in `DEPLOY.md`): SSH key login from the Mac, Docker install, `git clone`, `mkdir data`, first `make deploy`.

### Backup flow (`make backup`, runs on the Mac or via cron on the Pi)

- `ssh pi 'sqlite3 ~/gyrus/data/brain.db ".backup /tmp/brain.bak"'` followed by `scp` to `backups/` (gitignored) on the Mac/NAS.
- Uses SQLite's online `.backup`, safe while the app is running.

---

## Data model

```
exercise_day(date PK, minutes INT, updated_at)            -- upsert per day
app_event(id PK, ts DATETIME, event TEXT['open'|'close'], app TEXT NULL, received_at)
daily_summary(date PK, exercise_min, scroll_min, delta, brain_size)   -- derived, recomputable
```

`daily_summary` is a cache that can always be rebuilt from the raw tables (`POST /api/recompute`).

## Scoring model (v1, all values in `config.toml`)

For each day:

- `E = min(exercise_min, 30) / 30` (0…1), plus **+0.25 bonus** if `exercise_min ≥ 30`
- `S = min(max(0, scroll_min − 30) / 60, 2)`: the first 30 min of scrolling are free, then the penalty grows up to a cap
- `delta = E − S − 0.5`: so 15 min exercise with ≤30 min scrolling is neutral
- `brain_size[t] = clamp(brain_size[t−1] + 3 × delta, 50, 150)`, starting at 100

Examples: a perfect day (30+ min exercise, ≤30 min scroll) gives **+2.25**. No exercise plus 2 h scrolling gives **−6.0** (the cap, at 2.5 h+, gives −7.5). The brain changes over days and weeks, not hour by hour, so one bad day can't destroy it.

Today's value is shown as a **live preview** (provisional) and is finalised at midnight. No cron is needed: summaries are computed lazily on read for any completed day that's missing.

An optional gitignored `config.local.toml` overrides values from `config.toml` (for personal tuning without committing it).

## Session logic (open/close → minutes)

One automation covers **all** doomscroll apps, so the app name is optional. We only need total doomscroll time.

1. Sort events by timestamp.
2. `open` starts a session. The next `close` ends it.
3. `open` while a session is running: close the running session at the new open's timestamp (covers a missed close).
4. `close` without an open: ignore.
5. Open session with no close: cap at **60 min** (configurable), or at "now" if that's earlier (for today's live preview).
6. Sessions that cross midnight are split across both days.
7. Duplicate events (same type within 2 s) are dropped.

---

## Authentication

Two mechanisms, because browsers and Shortcuts behave differently:

| Client | Mechanism |
|---|---|
| Browser / PWA | `GET /login` form → `POST /login` checks the password against `APP_PASSWORD_HASH` (constant-time) → sets a signed session cookie (`HttpOnly`, `Secure`, `SameSite=Lax`, 90 days, so the Home Screen PWA stays logged in). `POST /logout` clears it |
| Shortcuts, Scriptable widget | `Authorization: Bearer <API_TOKEN>` |

Rules:

- Every route except `/login`, `/healthz`, and the login page's static assets (CSS, manifest, icon) needs either a valid session cookie or the bearer token. Unauthenticated browser requests are redirected to `/login`; API requests get `401`.
- Ingest `POST` endpoints accept **only** the bearer token (no cookie, so no CSRF surface).
- `POST /api/recompute` accepts the bearer token, or the session cookie plus a matching `Origin` header.
- Brute-force protection: in-memory backoff after failed logins (e.g. 5 failures → 1 min lock, doubling). Single user and single process, so no store is needed.
- Behind Cloudflare, the client IP comes from `CF-Connecting-IP`. Trust it only because the app port isn't exposed anywhere except to `cloudflared`.
- Optional extra layer, later: Cloudflare Access (email OTP) in front of `/`, with a bypass rule for `/api/*` so the Shortcuts still work with the bearer token.

## API

| Method | Path | Auth | Body / Result |
|---|---|---|---|
| GET | `/login` | none | login form |
| POST | `/login` | none | form `password` → session cookie, redirect `/` |
| POST | `/logout` | cookie | clears cookie |
| GET | `/` | cookie | brain UI |
| POST | `/api/exercise` | bearer | `{ "date": "2026-12-16", "minutes": 42 }` → upsert |
| POST | `/api/app-event` | bearer | `{ "event": "open"\|"close", "app": "Instagram"?, "ts": ISO8601? }` (`ts` defaults to server time) |
| GET | `/api/brain` | cookie or bearer | `{ size, today: { exercise_min, scroll_min, delta_preview }, trend_7d }` |
| GET | `/api/history?days=30` | cookie or bearer | list of daily summaries |
| GET | `/api/widget` | bearer | compact JSON for Scriptable: `{ size, emoji_state, exercise_min, scroll_min }` |
| POST | `/api/recompute` | bearer, or cookie + Origin | rebuild `daily_summary` from raw data |
| POST | `/api/debug/echo` | bearer, `DEV_MODE` only | echoes the request, for testing Shortcuts |
| GET | `/healthz` | none | `ok` (no data in the response) |

---

## Phases

Do one phase per Claude Code session. Start each phase in **plan mode** and finish it with the acceptance check. Run `make check-public` before every push.

### Phase 0: Scaffold + repo hygiene
- Repo structure: `app/` (main.py, models.py, scoring.py, sessions.py, config.py, auth.py), `static/`, `tests/`, `widget/`, `config.toml`, `Dockerfile`, `docker-compose.yml`, `CLAUDE.md`, `Makefile` (`make test`, `make run`, `make up`, `make hash-password`, `make check-public`, `make deploy`, `make backup`).
- `.gitignore` (see above), `.env.example`, `docker-compose.override.example.yml`, `LICENSE` (MIT), short `README.md`.
- Turn on secret scanning + push protection on GitHub.
- **Done when:** `make test` runs (empty suite), `make run` serves `/healthz`, and `make check-public` passes.

### Phase 1: Scoring engine (pure functions, no I/O)
- `scoring.py`: `day_delta(exercise_min, scroll_min, cfg)` and `brain_series(days, cfg)`.
- Table-driven tests for the examples above, the clamp at 50/150 and config overrides (incl. `config.local.toml` merge).
- **Done when:** 100% branch coverage of `scoring.py`.

### Phase 2: Session engine
- `sessions.py`: `scroll_minutes_per_day(events, tz, now, cfg) -> dict[date, minutes]`.
- Tests for every rule in *Session logic*, especially midnight splits, missing close, duplicates and DST change days.
- **Done when:** all edge-case tests pass.

### Phase 3: Persistence + API + auth
- SQLModel tables, the endpoints above, lazy summary computation.
- `auth.py`: scrypt hash/verify, signed cookie (HMAC-SHA256 over expiry), bearer check, login backoff, fail-closed startup check.
- API tests with TestClient against a temp SQLite file, including: no auth → 401/redirect, wrong password, cookie tampering, expired cookie, bearer-only on ingest, lockout after repeated failures, app refuses to start without secrets when `DEV_MODE` is off.
- **Done when:** curl examples in the README (with placeholder host/token) work against `make run`, and all auth tests pass.

### Phase 4: Brain UI
- `index.html` with one inline SVG brain (an original, simple stylised design: two hemispheres plus a few gyri paths). `login.html` with a single password field, matching style.
- `size` → CSS `transform: scale()` (0.5…1.5). Colour goes from healthy pink to dull grey, and an extra "wrinkle/crack" layer fades in below 80.
- A slow "breathing" animation, plus today's two numbers (🏃 exercise min / 📱 scroll min) and a 30-day sparkline (SVG, no library).
- PWA manifest and icon so it can be added to the Home Screen. A logout link.
- **Done when:** a dev-only `?size=60` / `?size=140` query param (`DEV_MODE` only) shows the shrunk and grown states, and a Playwright screenshot test captures both. Screenshots go to gitignored `screenshots/` and use seeded fake data only.

### Phase 5: Docker + Raspberry Pi deployment
- Slim image, non-root user, `./data:/data` volume, all settings from `.env`, healthcheck on `/healthz`. Verify it builds for `linux/arm64`.
- `docker-compose.yml` (public): app service only, port bound to `127.0.0.1:8000`.
- `docker-compose.override.example.yml` (public template) → `deploy/docker-compose.override.yml` (private): adds `cloudflared` with `command: tunnel run`, `TUNNEL_TOKEN` from `.env`, on the same compose network, pointing at `http://app:8000`.
- In Cloudflare: create the tunnel, public hostname → `http://app:8000`.
- `DEPLOY.md`: one-time Pi setup (SSH key, Docker, `git clone`, data on SSD), `make deploy`, `make backup`, token/password rotation.
- **Done when:** `make deploy` from the Mac brings the Pi up, the phone opens `https://<your-host>` over mobile data, sees the login page, logs in and sees the brain; `curl https://<your-host>/api/brain` without a token returns 401.

### Phase 6: iPhone Shortcuts setup (manual, documented in `SHORTCUTS.md`)
`SHORTCUTS.md` uses `<your-host>` and `<API_TOKEN>` placeholders only. The real values are typed into the Shortcuts on the phone.

**A) Exercise:** Shortcuts → Automation → *Time of Day* (12:00, 18:00, 23:45). Run Immediately, notifications off.
1. *Find Health Samples*: type **Exercise Minutes**, start date **is today**
2. *Calculate Statistics*: **Sum**
3. *Get Contents of URL*: POST `https://<your-host>/api/exercise`, header `Authorization: Bearer <API_TOKEN>`, JSON `{date: <today, yyyy-MM-dd>, minutes: <sum>}`

**B) Doomscroll:** two automations, both of type *App*, with the same app list (Instagram, TikTok, YouTube, Reddit …). Run Immediately, notifications off.
1. Automation "Is Opened" → *Get Contents of URL*: POST `https://<your-host>/api/app-event`, JSON `{event: "open"}`
2. Automation "Is Closed" → same, with `{event: "close"}`

Two simple automations are more robust than one that branches on the trigger type.
- **Done when:** a 5-minute Instagram session shows up as ~5 scroll minutes in `/api/brain`.

### Phase 7: Home Screen widget (Scriptable)
- `widget/brain-widget.js` for the Scriptable app (committed, no secrets): reads host and token from the Scriptable **Keychain** (`Keychain.get("gyrus_host")`, `Keychain.get("gyrus_token")`), with a one-time setup prompt that stores them. Fetches `/api/widget` and draws the brain (scaled SF Symbol `brain` or a small PNG from `/static/`), plus the size number and today's minutes.
- **Done when:** the widget updates on the Home Screen, and the committed script contains no host or token.

### Phase 8: Nice-to-haves (optional)
- Evening summary via ntfy/Pushover ("Brain −2.1 today, 0 min exercise"). Topic/keys go in `.env`.
- Weekly report page. Weekend allowance in config. Multiple brain "skins".
- Nightly backup via cron on the Pi (`make backup` target, copies to NAS or Mac).
- Cloudflare Access in front of the UI as a second factor.

---

## Working with Claude Code

- Keep `CLAUDE.md` short: stack, commands, conventions, "never change the scoring constants in code, only in `config.toml`", and "**this repo is public: never write real hostnames, tokens, passwords or personal data into tracked files**".
- Start each phase in plan mode, review the plan, then let it implement with `make test` after every change.
- Write the tests first in Phases 1–3. Claude Code can iterate on these on its own.
- Phase 4: ask it to take Playwright screenshots (with fake seed data) so it can check its own SVG.
- Phase 6 is the only part done by hand on the phone. Let Claude Code write `SHORTCUTS.md` with exact steps; use `POST /api/debug/echo` against a local `DEV_MODE` instance to test Shortcut requests.
- Claude Code works on the Mac only. It doesn't get SSH access to the Pi or the real `.env`; you run `make deploy` yourself.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Secret or database accidentally committed to the public repo | `.gitignore`, `make check-public`, GitHub push protection. If it happens anyway: rotate the secret immediately (rewriting history isn't enough once pushed) |
| Password brute-force over the public hostname | scrypt hash, login backoff, long random password; optional Cloudflare Access later |
| App reachable without auth because of misconfiguration | Fail-closed startup; `DEV_MODE` never set in the Pi's `.env`; port bound to `127.0.0.1` only; Phase 5 check with curl |
| Shortcut doesn't run (phone offline, Low Power Mode) | Idempotent upserts. Exercise runs 3×/day. Missing close is capped at 60 min |
| Pi or SD card dies | Data on USB SSD; regular `make backup` off the Pi; secrets also in the password manager; full rebuild = clone + `make deploy` + restore `brain.db` |
| Pi offline (power/internet outage) | Shortcuts fail for that time; exercise is re-sent later the same day; scroll events in that window are lost (acceptable) |
| Doomscrolling in Safari isn't counted | Accept for v1. Later: add Safari to the app list (counts all browsing) |
| Token leaked through Shortcuts sharing | Never share the Shortcut. Rotate `API_TOKEN` in `deploy/.env` + `make deploy`, then update the Shortcuts and widget Keychain |

# Brain Habit Tracker

Self-hosted single-user web app: a brain that grows with exercise (Apple Health, via iPhone Shortcuts) and shrinks with doomscrolling (app open/close events, via iPhone Shortcuts). Full plan: `PLAN.md`. Work phase by phase. Deployed on a Raspberry Pi behind a Cloudflare Tunnel.

## Stack
- Python 3.12, FastAPI, SQLModel/SQLite (`/data/brain.db`), pytest
- Frontend: static HTML + vanilla JS + inline SVG in `static/`, with no build step and no frontend framework
- Docker: `Dockerfile` + `docker-compose.yml`, volume `./data`

## Commands
- `make test`: run pytest (run after every change)
- `make run`: uvicorn dev server on :8000
- `make up`: `docker compose up -d --build`
- `make check-public`: run before every push
- `make deploy` / `make backup`: run by the user only (Pi over SSH)

## Conventions
- Timezone `Europe/Berlin` for all day boundaries. Store timestamps as UTC.
- `app/scoring.py` and `app/sessions.py` are pure functions with no I/O. Keep them that way and test them table-driven.
- Scoring constants live only in `config.toml`, never hard-coded.
- All ingest endpoints are idempotent and require `Authorization: Bearer $API_TOKEN`. The browser UI uses a password login (session cookie). Auth fails closed unless `DEV_MODE=1`.
- `daily_summary` is a derived cache and must always be rebuildable from raw tables.
- Keep it simple: no new dependencies without a clear reason.
- The brain SVG is an original, simple stylised design.

## Public repo
- This repo is public. Never write real hostnames, tokens, passwords, IPs or personal data into tracked files, commits or docs. Use placeholders like `<your-host>` and `<API_TOKEN>`.
- Personal deployment files (`.env`, `cloudflared/`, `docker-compose.override.yml`, `deploy/`, `config.local.toml`) and all data (`data/`, `*.db`, `backups/`) are gitignored. Add committed `*.example` templates instead.
- Don't read or edit `.env` or `deploy/`.

## Testing the UI
- `?size=<50..150>` query param overrides the brain size (`DEV_MODE` only).
- Use Playwright screenshots to check visual states, with fake seed data only. Save them to the gitignored `screenshots/`.

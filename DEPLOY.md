# Deploying to a Raspberry Pi

The app runs in Docker on the Pi and is reachable through a Cloudflare named tunnel (outbound connection only, no router port forwarding). This is the same setup as the PitStop project. This file uses placeholders: your real hostname lives only in `cloudflared/config.yml` on the Pi, never in git.

```
phone ── https://<your-host> ── Cloudflare ══ tunnel ══ cloudflared ── app:8000 (FastAPI + SQLite in ./data)
```

## What lives where

| What | Where | In git? |
|---|---|---|
| Code | GitHub, pulled on the Pi with `git pull` | yes |
| `.env` (API token, password hash, session secret) | `deploy/.env` on the Mac, copied to `~/gyrus/.env` by `make deploy` | no |
| `docker-compose.override.yml` (adds `cloudflared`, mounts `config.local.toml`) | `deploy/` on the Mac, copied by `make deploy` | no |
| `config.local.toml` (optional scoring overrides) | `deploy/config.local.toml` on the Mac, copied by `make deploy` if present, mounted read-only into the app | no |
| Tunnel identity and hostname: `cloudflared/` | created once on the Pi | no |
| Database `data/brain.db` | the Pi only, never copied to it | no |

## One-time Pi setup

1. **Docker**, on 64-bit Raspberry Pi OS:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER   # log out and in again
   ```
2. **Clone** (read-only HTTPS, no credentials on the Pi) and create the data folder as the normal Pi user, so the container user (uid 1000) can write to it. Ideally put `data/` on a USB SSD, not the SD card.
   ```bash
   git clone https://github.com/<user>/gyrus.git ~/gyrus && cd ~/gyrus
   mkdir data
   ```
3. **Secrets**, on the Mac, in the gitignored `deploy/` folder:
   ```bash
   mkdir -p deploy
   cp .env.example deploy/.env
   cp docker-compose.override.example.yml deploy/docker-compose.override.yml
   python3 -c "import secrets;print(secrets.token_urlsafe(32))"   # run twice: API_TOKEN and SESSION_SECRET
   make hash-password                                              # prompts, prints APP_PASSWORD_HASH
   ```
   Fill the three values into `deploy/.env` (leave `DEV_MODE=0`). If another app on the Pi already uses port 8000, set `GYRUS_PORT` to a free port; it only affects access from the Pi itself, since the tunnel talks to the app over the compose network and keep a copy in your password manager. Put the Pi's address in `deploy/pi.env` as `PI_HOST=<user>@<pi-address>`.
4. **Tunnel**, on the Pi, in `~/gyrus`. The identity goes to `./cloudflared/`; the commands run as root and mount `/root/.cloudflared` for the reasons given in `docker-compose.override.example.yml`:
   ```bash
   mkdir -p cloudflared
   docker run -it --rm --user root -v "$(pwd)/cloudflared:/root/.cloudflared" \
     cloudflare/cloudflared:latest tunnel login
   ```
   Open the printed URL in a browser on another device, log into Cloudflare and pick your domain. Check that `cloudflared/cert.pem` exists. Then:
   ```bash
   docker run -it --rm --user root -v "$(pwd)/cloudflared:/root/.cloudflared" \
     cloudflare/cloudflared:latest tunnel create gyrus
   docker run -it --rm --user root -v "$(pwd)/cloudflared:/root/.cloudflared" \
     cloudflare/cloudflared:latest tunnel route dns gyrus <your-host>
   cp cloudflared.config.example.yml cloudflared/config.yml
   ```
   Edit `cloudflared/config.yml`: replace both `<TUNNEL-ID>` with the ID that `tunnel create` printed and `<your-host>` with your real hostname.
5. **First deploy**, from the Mac:
   ```bash
   make deploy
   ```

## Deploying updates

Push to GitHub, then on the Mac:

```bash
make check-public && git push
make deploy
```

`make deploy` copies `deploy/.env`, `deploy/docker-compose.override.yml` and, if present, `deploy/config.local.toml` to the Pi (never `data/` or `cloudflared/`), then runs `git pull --ff-only && docker compose up -d --build` there. To restart only the app and leave the tunnel alone, run `docker compose up -d --build app` on the Pi. Config is read at startup, so a changed `config.local.toml` takes effect on that restart; run recompute afterwards (`POST /api/recompute`) to re-score past days with the new values.

## Verify (Phase 5 done-check)

From a device on **mobile data**, not your home WiFi:

```bash
curl -i https://<your-host>/healthz           # 200 ok
curl -i https://<your-host>/api/brain          # 401, no token
curl https://<your-host>/api/brain -H "Authorization: Bearer <API_TOKEN>"   # JSON
```

Open `https://<your-host>` in the phone browser: you should get the login page, and after logging in the brain.

If the app container exits right after start, run `docker compose logs app`. "Refusing to start" means a secret in `.env` is missing or still `change-me`.

## Backups

```bash
make backup    # online SQLite .backup on the Pi, pulled to ./backups/ (gitignored)
```

Needs `sqlite3` on the Pi (`sudo apt install sqlite3`). Restore by stopping the app, putting the file at `data/brain.db` on the Pi, and starting it again. A full rebuild is: clone, `make deploy`, restore `brain.db`. The tunnel identity in `cloudflared/` is not recreated by that: back up that folder too, or re-run step 4.

## Rotating secrets

- **API token:** generate a new one, update `deploy/.env`, run `make deploy`, then update the Shortcuts and the widget Keychain entry.
- **Password:** `make hash-password`, update `APP_PASSWORD_HASH` in `deploy/.env`, `make deploy`.
- **Session secret:** change `SESSION_SECRET`, `make deploy`. This logs every browser out.
- If a secret was ever committed or pasted somewhere public, rotate it immediately: rewriting git history is not enough once it has been pushed.

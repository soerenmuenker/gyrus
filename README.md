# gyrus

Self-hosted brain habit tracker: the brain grows with exercise (Apple Health via iPhone Shortcuts) and shrinks with doomscrolling. See `PLAN.md`.

```bash
make venv && make test && make run
curl http://127.0.0.1:8000/healthz
```

Deployment uses private files (`.env`, compose override) that are never committed; see `.env.example`.

## API (placeholders only)

Ingest endpoints take `Authorization: Bearer <API_TOKEN>`; the browser UI uses a password login.

```bash
curl -X POST https://<your-host>/api/exercise -H "Authorization: Bearer <API_TOKEN>" \
  -H "Content-Type: application/json" -d '{"date": "2026-12-16", "minutes": 42}'
curl -X POST https://<your-host>/api/app-event -H "Authorization: Bearer <API_TOKEN>" \
  -H "Content-Type: application/json" -d '{"event": "open"}'
curl https://<your-host>/api/brain -H "Authorization: Bearer <API_TOKEN>"
```

Without a token the API returns 401. The app refuses to start without `API_TOKEN`, `APP_PASSWORD_HASH` and `SESSION_SECRET` unless `DEV_MODE=1`.

Deployment to a Raspberry Pi behind a Cloudflare tunnel: see `DEPLOY.md`.

## Home Screen widget

Install the free Scriptable app, create a script and paste in `widget/brain-widget.js`. Run it once and enter your host and API token: they are stored in the Scriptable Keychain, never in the script. Then add a Scriptable widget to the Home Screen and select the script.

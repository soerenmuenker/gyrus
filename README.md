# gyrus

Self-hosted brain habit tracker: the brain grows with exercise (Apple Health via iPhone Shortcuts) and shrinks with doomscrolling. See `PLAN.md`.

```bash
make venv && make test && make run
curl http://127.0.0.1:8000/healthz
```

Deployment uses private files (`.env`, compose override) that are never committed; see `.env.example`.

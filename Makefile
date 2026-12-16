PY ?= .venv/bin/python
-include deploy/pi.env

.PHONY: venv test run up hash-password check-public deploy backup

venv:
	python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

test:
	$(PY) -m pytest

run:
	DEV_MODE=1 $(PY) -m uvicorn app.main:create_app --factory --reload --port 8000

up:
	docker compose up -d --build

hash-password:
	$(PY) -m scripts.hash_password

check-public:
	./scripts/check_public.sh

# chmod locally and let rsync -a keep the mode: macOS's openrsync has no --chmod
deploy:
	chmod 600 deploy/.env deploy/docker-compose.override.yml
	rsync -av deploy/.env deploy/docker-compose.override.yml "$(PI_HOST)":~/gyrus/
	if [ -f deploy/config.local.toml ]; then chmod 644 deploy/config.local.toml && rsync -av deploy/config.local.toml "$(PI_HOST)":~/gyrus/; fi
	ssh "$(PI_HOST)" 'cd ~/gyrus && git pull --ff-only && docker compose up -d --build'

backup:
	mkdir -p backups
	ssh "$(PI_HOST)" 'sqlite3 ~/gyrus/data/brain.db ".backup /tmp/brain.bak"'
	scp "$(PI_HOST)":/tmp/brain.bak backups/brain-$$(date +%F).db

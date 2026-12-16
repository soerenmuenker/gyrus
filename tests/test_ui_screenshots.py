"""Optional UI smoke test. Needs: pip install -r requirements-ui.txt && playwright install chromium.
Uses fake seed data only; screenshots go to the gitignored screenshots/ folder."""
import datetime as dt
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from app.config import ROOT  # noqa: E402


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def dev_server(tmp_path):
    port = _free_port()
    env = {**os.environ, "DEV_MODE": "1", "DB_PATH": str(tmp_path / "ui.db")}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "/healthz")
            break
        except OSError:
            time.sleep(0.1)
    today = dt.date.today()
    for i in range(29, 0, -1):  # fake data
        body = json.dumps({"date": (today - dt.timedelta(days=i)).isoformat(), "minutes": (i * 7) % 50})
        urllib.request.urlopen(
            urllib.request.Request(base + "/api/exercise", body.encode(), {"Content-Type": "application/json"})
        )
    yield base
    proc.terminate()
    proc.wait(5)


@pytest.mark.parametrize("size", [60, 140])
def test_screenshot_for_size(dev_server, size):
    out = ROOT / "screenshots"
    out.mkdir(exist_ok=True)
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # browser binary not installed
            pytest.skip(f"chromium unavailable: {e}")
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(f"{dev_server}/?size={size}")
        page.wait_for_function("document.getElementById('size').textContent !== '–'")
        assert page.inner_text("#size") == f"{size}.0"
        scale = float(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--s')"))
        assert scale == pytest.approx(size / 100)
        page.screenshot(path=str(out / f"brain-{size}.png"))
        browser.close()

from fastapi.testclient import TestClient

from app.config import load_config
from app.main import app


def test_healthz():
    r = TestClient(app).get("/healthz")
    assert r.status_code == 200 and r.text == "ok"


def test_config_loads_defaults():
    assert load_config()["brain"]["start_size"] == 100

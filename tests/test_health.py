from app.config import load_config


def test_healthz_is_public(client):
    r = client.get("/healthz")
    assert r.status_code == 200 and r.text == "ok"


def test_config_loads_defaults():
    assert load_config()["brain"]["start_size"] == 100

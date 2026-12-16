import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.config import ROOT, load_config
from app.main import create_app

TOKEN = "t" * 40
SECRET = "s" * 40
PASSWORD = "correct horse"
BEARER = {"Authorization": f"Bearer {TOKEN}"}


class Clock:
    def __init__(self):
        self.now = dt.datetime(2026, 6, 10, 12, 0, tzinfo=dt.timezone.utc)

    def __call__(self):
        return self.now


@pytest.fixture(scope="session")
def pw_hash():
    return auth.hash_password(PASSWORD, n=2**4)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make_client(tmp_path, pw_hash, clock):
    def _make(dev_mode=False):
        s = auth.Settings(
            api_token=TOKEN, password_hash=pw_hash, session_secret=SECRET,
            dev_mode=dev_mode, db_path=str(tmp_path / "t.db"),
        )
        cfg = load_config(local=ROOT / "does-not-exist.toml")
        return TestClient(create_app(s, cfg, clock), base_url="https://testserver", follow_redirects=False)

    return _make


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def logged_in(client):
    r = client.post("/login", data={"password": PASSWORD})
    assert r.status_code == 303
    return client

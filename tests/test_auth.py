import pytest

from app import auth
from app.main import create_app

from .conftest import BEARER, PASSWORD, SECRET


# ---- pure helpers ----------------------------------------------------
def test_password_roundtrip(pw_hash):
    assert ":" in pw_hash and "$" not in pw_hash
    assert auth.verify_password(PASSWORD, pw_hash)
    assert not auth.verify_password("nope", pw_hash)


@pytest.mark.parametrize("bad", ["", "garbage", "scrypt:x:y:z:aa:bb", "md5:1:1:1:aa:bb", "scrypt:16:8:1:zz:zz"])
def test_verify_rejects_malformed_hash(bad):
    assert not auth.verify_password("x", bad)


def test_session_cookie():
    c = auth.make_session(SECRET, now=1000)
    assert auth.check_session(SECRET, c, now=1001)
    assert not auth.check_session(SECRET, c, now=1000 + auth.SESSION_DAYS * 86400 + 1)  # expired
    assert not auth.check_session("other-secret", c, now=1001)
    expiry, sig = c.split(".")
    assert not auth.check_session(SECRET, f"{int(expiry) + 99999}.{sig}", now=1001)  # tampered
    for bad in (None, "", "abc", "123.", ".sig", "x.y"):
        assert not auth.check_session(SECRET, bad, now=1001)
    assert not auth.check_session("", c, now=1001)


def test_bearer():
    assert auth.check_bearer("tok", "Bearer tok")
    assert auth.check_bearer("tok", "bearer tok")
    assert not auth.check_bearer("tok", "Bearer wrong")
    assert not auth.check_bearer("tok", "Basic tok")
    assert not auth.check_bearer("tok", None)
    assert not auth.check_bearer("", "Bearer ")


def test_limiter_backoff_and_reset():
    t = [0.0]
    lim = auth.LoginLimiter(clock=lambda: t[0])
    for _ in range(4):
        lim.fail("a")
    assert lim.retry_after("a") == 0
    lim.fail("a")  # 5th
    assert lim.retry_after("a") == 60
    t[0] = 61
    assert lim.retry_after("a") == 0
    lim.fail("a")  # 6th: doubles
    assert lim.retry_after("a") == 120
    assert lim.retry_after("b") == 0  # per key
    lim.success("a")
    assert lim.retry_after("a") == 0


# ---- fail closed -------------------------------------------------------
@pytest.mark.parametrize(
    "env",
    [
        {},
        {"API_TOKEN": "x", "APP_PASSWORD_HASH": "y"},
        {"API_TOKEN": "change-me", "APP_PASSWORD_HASH": "y", "SESSION_SECRET": "z"},
        {"API_TOKEN": "", "APP_PASSWORD_HASH": "y", "SESSION_SECRET": "z", "DEV_MODE": "0"},
    ],
)
def test_refuses_to_start_without_secrets(env):
    with pytest.raises(RuntimeError, match="Refusing to start"):
        auth.Settings.from_env(env)
    with pytest.raises(RuntimeError):
        create_app(auth.Settings(**{}))


def test_dev_mode_starts_without_secrets(tmp_path):
    s = auth.Settings.from_env({"DEV_MODE": "1", "DB_PATH": str(tmp_path / "d.db")})
    assert s.dev_mode and s.db_path.endswith("d.db")
    create_app(s)


def test_settings_from_env_full():
    s = auth.Settings.from_env({"API_TOKEN": "a", "APP_PASSWORD_HASH": "b", "SESSION_SECRET": "c"})
    assert (s.api_token, s.dev_mode) == ("a", False)


# ---- HTTP behaviour ----------------------------------------------------
def test_unauthenticated_browser_redirected(client):
    r = client.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"


@pytest.mark.parametrize(
    "method, path",
    [("get", "/api/brain"), ("get", "/api/history"), ("get", "/api/widget"),
     ("post", "/api/exercise"), ("post", "/api/app-event"), ("post", "/api/recompute")],
)
def test_api_requires_auth(client, method, path):
    r = getattr(client, method)(path)
    assert r.status_code == 401


def test_bad_bearer_rejected(client):
    assert client.get("/api/brain", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_login_page_and_static_public(client):
    assert client.get("/login").status_code == 200
    assert client.get("/static/login.html").status_code == 200


def test_wrong_password(client):
    r = client.post("/login", data={"password": "bad"})
    assert r.status_code == 303 and r.headers["location"] == "/login?error=1"
    assert "session" not in r.cookies


def test_login_sets_secure_cookie_and_grants_access(client):
    r = client.post("/login", data={"password": PASSWORD})
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    assert f"max-age={auth.SESSION_DAYS * 86400}" in cookie
    assert client.get("/").status_code == 200
    assert client.get("/api/brain").status_code == 200


def test_tampered_cookie_rejected(client):
    client.cookies.set("session", "9999999999.deadbeef")
    assert client.get("/api/brain").status_code == 401
    assert client.get("/").status_code == 303


def test_expired_cookie_rejected(client):
    client.cookies.set("session", auth.make_session(SECRET, now=0))
    assert client.get("/api/brain").status_code == 401


def test_logout_clears_cookie(logged_in):
    r = logged_in.post("/logout")
    assert r.status_code == 303
    assert logged_in.get("/api/brain").status_code == 401


def test_lockout_after_repeated_failures(client, pw_hash):
    for _ in range(5):
        assert client.post("/login", data={"password": "bad"}).status_code == 303
    r = client.post("/login", data={"password": PASSWORD})  # even the right one is locked out
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_lockout_is_per_client_ip(client):
    for _ in range(5):
        client.post("/login", data={"password": "bad"}, headers={"CF-Connecting-IP": "1.1.1.1"})
    r = client.post("/login", data={"password": PASSWORD}, headers={"CF-Connecting-IP": "2.2.2.2"})
    assert r.status_code == 303


def test_ingest_rejects_cookie_only(logged_in):
    r = logged_in.post("/api/exercise", json={"date": "2026-06-10", "minutes": 5})
    assert r.status_code == 401
    r = logged_in.post("/api/app-event", json={"event": "open"})
    assert r.status_code == 401
    assert logged_in.get("/api/widget").status_code == 401


def test_recompute_with_cookie_needs_matching_origin(logged_in):
    assert logged_in.post("/api/recompute").status_code == 403
    assert logged_in.post("/api/recompute", headers={"Origin": "https://evil.example"}).status_code == 403
    ok = logged_in.post("/api/recompute", headers={"Origin": "https://testserver", "Host": "testserver"})
    assert ok.status_code == 200


def test_recompute_with_bearer(client):
    assert client.post("/api/recompute", headers=BEARER).status_code == 200


def test_debug_echo_only_in_dev_mode(client, make_client):
    assert client.post("/api/debug/echo", headers=BEARER).status_code in (404, 405)
    dev = make_client(dev_mode=True)
    r = dev.post("/api/debug/echo", json={"a": 1}, headers=BEARER)
    assert r.status_code == 200
    body = r.json()
    assert '"a"' in body["body"] and "authorization" not in body["headers"]


def test_dev_mode_disables_auth(make_client):
    dev = make_client(dev_mode=True)
    assert dev.get("/api/brain").status_code == 200
    assert dev.get("/").status_code == 200
    assert dev.post("/api/recompute").status_code == 200


def test_no_docs_exposed(client):
    for p in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(p, headers=BEARER).status_code == 404



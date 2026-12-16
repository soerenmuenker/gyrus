import datetime as dt

import pytest

from .conftest import BEARER


def post_ex(c, date, minutes):
    return c.post("/api/exercise", json={"date": date, "minutes": minutes}, headers=BEARER)


def post_ev(c, event, ts=None, app=None):
    body = {"event": event, **({"ts": ts} if ts else {}), **({"app": app} if app else {})}
    return c.post("/api/app-event", json=body, headers=BEARER)


def brain(c):
    return c.get("/api/brain", headers=BEARER).json()


def test_empty_state(client):
    b = brain(client)
    assert b["size"] == 100 - 1.5  # today with 0/0 on a fresh brain: delta -0.5 * 3
    assert b["today"] == {"exercise_min": 0, "scroll_min": 0.0, "delta_preview": -0.5}
    assert len(b["trend_7d"]) == 1 and b["trend_7d"][0]["date"] == "2026-06-10"


def test_exercise_upsert_is_idempotent(client):
    for _ in range(3):
        assert post_ex(client, "2026-06-10", 42).status_code == 200
    assert brain(client)["today"]["exercise_min"] == 42
    post_ex(client, "2026-06-10", 50)
    assert brain(client)["today"]["exercise_min"] == 50


def test_exercise_validation(client):
    assert post_ex(client, "2026-06-10", -1).status_code == 422
    assert post_ex(client, "2026-06-10", 2000).status_code == 422
    assert post_ex(client, "not-a-date", 5).status_code == 422
    assert post_ex(client, "2026-06-10", 12.6).json()["minutes"] == 13  # shortcut sums may be fractional


def test_app_event_validation(client):
    assert client.post("/api/app-event", json={"event": "explode"}, headers=BEARER).status_code == 422


def test_scroll_minutes_from_events(client):
    post_ev(client, "open", "2026-06-10T10:00:00+00:00", "Instagram")
    post_ev(client, "close", "2026-06-10T10:45:00+00:00")
    t = brain(client)["today"]
    assert t["scroll_min"] == 45
    assert t["delta_preview"] == pytest.approx(-0.5 - 15 / 60)


def test_app_event_idempotent_and_default_ts(client, clock):
    assert post_ev(client, "open", "2026-06-10T10:00:00+00:00").json() == {"status": "stored"}
    assert post_ev(client, "open", "2026-06-10T10:00:00+00:00").json() == {"status": "duplicate"}
    assert post_ev(client, "close").json() == {"status": "stored"}  # ts defaults to server time (12:00 UTC)


def test_open_session_is_live_then_capped(client, clock):
    post_ev(client, "open", "2026-06-10T11:50:00+00:00")
    assert brain(client)["today"]["scroll_min"] == 10  # now is 12:00
    clock.now += dt.timedelta(minutes=30)
    assert brain(client)["today"]["scroll_min"] == 40


def test_naive_timestamp_is_local_time(client):
    post_ev(client, "open", "2026-06-10T12:00:00")  # 12:00 Berlin = 10:00 UTC
    post_ev(client, "close", "2026-06-10T12:20:00")
    assert brain(client)["today"]["scroll_min"] == 20


def test_history_and_lazy_summaries(client, clock):
    post_ex(client, "2026-06-08", 30)  # +2.25
    post_ex(client, "2026-06-09", 0)  # -1.5 (no scroll)
    h = client.get("/api/history?days=30", headers=BEARER).json()
    assert [r["date"] for r in h] == ["2026-06-08", "2026-06-09", "2026-06-10"]
    assert [r["provisional"] for r in h] == [False, False, True]
    assert h[0]["brain_size"] == 102.25
    assert h[1]["brain_size"] == 100.75
    assert h[2]["brain_size"] == 99.25  # provisional today builds on yesterday
    assert brain(client)["size"] == 99.25


def test_history_days_param(client):
    post_ex(client, "2026-06-01", 30)
    h = client.get("/api/history?days=3", headers=BEARER).json()
    assert [r["date"] for r in h] == ["2026-06-08", "2026-06-09", "2026-06-10"]
    assert client.get("/api/history?days=0", headers=BEARER).status_code == 422
    assert client.get("/api/history?days=9999", headers=BEARER).status_code == 422


def test_late_ingest_invalidates_cache(client):
    post_ex(client, "2026-06-08", 30)
    assert client.get("/api/history", headers=BEARER).json()[0]["brain_size"] == 102.25
    post_ex(client, "2026-06-08", 0)  # correction arrives later
    assert client.get("/api/history", headers=BEARER).json()[0]["brain_size"] == 98.5


def test_late_event_invalidates_cache(client):
    post_ex(client, "2026-06-08", 30)
    client.get("/api/history", headers=BEARER)
    post_ev(client, "open", "2026-06-08T10:00:00+00:00")
    post_ev(client, "close", "2026-06-08T12:00:00+00:00")  # 120 min scroll
    # delta = 1.25 - 1.5 - 0.5 = -0.75 -> 97.75
    assert client.get("/api/history", headers=BEARER).json()[0]["brain_size"] == 97.75


def test_recompute_rebuilds_cache_from_raw(client):
    post_ex(client, "2026-06-08", 30)
    client.get("/api/history", headers=BEARER)
    r = client.post("/api/recompute", headers=BEARER)
    assert r.json() == {"days": 2}  # 06-08 and 06-09
    assert client.get("/api/history", headers=BEARER).json()[0]["brain_size"] == 102.25


def test_midnight_boundary_uses_berlin_day(client, clock):
    clock.now = dt.datetime(2026, 6, 10, 22, 30, tzinfo=dt.timezone.utc)  # 00:30 on 06-11 in Berlin
    assert brain(client)["trend_7d"][-1]["date"] == "2026-06-11"


@pytest.mark.parametrize("size, emoji", [(120, "😄"), (115, "😄"), (100, "🙂"), (70, "😟"), (55, "😵")])
def test_widget_emoji(client, clock, size, emoji, monkeypatch):
    from app import service

    real = service.today_status
    monkeypatch.setattr(service, "today_status", lambda *a: {**real(*a), "brain_size": size})
    w = client.get("/api/widget", headers=BEARER).json()
    assert w["emoji_state"] == emoji
    assert set(w) == {"size", "emoji_state", "exercise_min", "scroll_min"}


def test_index_served_when_logged_in(logged_in):
    r = logged_in.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]


def test_dev_flag_only_injected_in_dev_mode(logged_in, make_client):
    assert "window.DEV_MODE" not in logged_in.get("/").text
    assert "window.DEV_MODE = true" in make_client(dev_mode=True).get("/").text


def test_pwa_assets_are_public(client):
    for p in ("/static/manifest.webmanifest", "/static/icon.svg", "/static/icon-180.png", "/static/app.js", "/static/app.css"):
        assert client.get(p).status_code == 200, p


def test_shortcut_style_payloads(client):
    # Shortcuts' JSON bodies often turn numbers into strings
    r = client.post("/api/exercise", json={"date": "2026-06-10", "minutes": "42.4"}, headers=BEARER)
    assert r.status_code == 200 and r.json()["minutes"] == 42
    r = client.post("/api/app-event", content='{"event":"open"}', headers={**BEARER, "Content-Type": "application/json"})
    assert r.status_code == 200

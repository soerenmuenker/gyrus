from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.config import ROOT, load_config
from app.sessions import scroll_minutes_per_day

CFG = load_config(local=ROOT / "does-not-exist.toml")
TZ = ZoneInfo("Europe/Berlin")
FAR_FUTURE = "2030-01-01T00:00:00+00:00"


def ev(spec):
    return [(datetime.fromisoformat(t), k) for t, k in spec]


def run(spec, now=FAR_FUTURE):
    return scroll_minutes_per_day(ev(spec), TZ, datetime.fromisoformat(now), CFG)


D = date


@pytest.mark.parametrize(
    "name, spec, now, expected",
    [
        ("empty", [], FAR_FUTURE, {}),
        (
            "simple session",
            [("2026-06-10T10:00:00+00:00", "open"), ("2026-06-10T10:05:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 6, 10): 5},
        ),
        (
            "two sessions add up",
            [
                ("2026-06-10T10:00:00+00:00", "open"),
                ("2026-06-10T10:05:00+00:00", "close"),
                ("2026-06-10T12:00:00+00:00", "open"),
                ("2026-06-10T12:10:00+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 15},
        ),
        (
            "unsorted input",
            [("2026-06-10T10:05:00+00:00", "close"), ("2026-06-10T10:00:00+00:00", "open")],
            FAR_FUTURE,
            {D(2026, 6, 10): 5},
        ),
        (
            "close without open ignored",
            [("2026-06-10T10:00:00+00:00", "close")],
            FAR_FUTURE,
            {},
        ),
        (
            "stray close after finished session ignored",
            [
                ("2026-06-10T10:00:00+00:00", "open"),
                ("2026-06-10T10:05:00+00:00", "close"),
                ("2026-06-10T10:30:00+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 5},
        ),
        (
            "open while open: first ends at second open",
            [
                ("2026-06-10T10:00:00+00:00", "open"),
                ("2026-06-10T10:20:00+00:00", "open"),
                ("2026-06-10T10:30:00+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 30},
        ),
        (
            "missed close followed by much later open is capped",
            [
                ("2026-06-10T08:00:00+00:00", "open"),
                ("2026-06-10T14:00:00+00:00", "open"),
                ("2026-06-10T14:10:00+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 70},
        ),
        (
            "open without close capped at 60",
            [("2026-06-10T10:00:00+00:00", "open")],
            FAR_FUTURE,
            {D(2026, 6, 10): 60},
        ),
        (
            "open without close limited by now",
            [("2026-06-10T10:00:00+00:00", "open")],
            "2026-06-10T10:12:00+00:00",
            {D(2026, 6, 10): 12},
        ),
        (
            "open in the future of now yields nothing",
            [("2026-06-10T10:00:00+00:00", "open")],
            "2026-06-10T09:00:00+00:00",
            {},
        ),
        (
            "duplicate open and close dropped",
            [
                ("2026-06-10T10:00:00+00:00", "open"),
                ("2026-06-10T10:00:01+00:00", "open"),
                ("2026-06-10T10:05:00+00:00", "close"),
                ("2026-06-10T10:05:02+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 5},
        ),
        (
            "same-type events further apart than 2 s are not duplicates",
            [
                ("2026-06-10T10:00:00+00:00", "open"),
                ("2026-06-10T10:00:03+00:00", "open"),
                ("2026-06-10T10:05:03+00:00", "close"),
            ],
            FAR_FUTURE,
            {D(2026, 6, 10): 5 + 3 / 60},  # 3 s from the first open, then 5 min
        ),
        (
            "zero-length session dropped",
            [("2026-06-10T10:00:00+00:00", "open"), ("2026-06-10T10:00:00+00:00", "close")],
            FAR_FUTURE,
            {},
        ),
        (
            "midnight split (summer, UTC+2)",
            [("2026-06-10T21:40:00+00:00", "open"), ("2026-06-10T22:20:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 6, 10): 20, D(2026, 6, 11): 20},
        ),
        (
            "local day not UTC day: 23:30 UTC is already next day in Berlin",
            [("2026-01-10T23:30:00+00:00", "open"), ("2026-01-10T23:40:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 1, 11): 10},
        ),
        (
            "session spanning more than two days splits on each midnight",
            [("2026-01-10T22:00:00+00:00", "open"), ("2026-01-12T00:00:00+00:00", "close")],
            FAR_FUTURE,
            # 23:00 local Jan 10 -> 01:00 local Jan 12
            {D(2026, 1, 10): 60, D(2026, 1, 11): 1440, D(2026, 1, 12): 60},
        ),
        (
            "DST spring forward: 01:30 CET to 03:30 CEST is 60 real minutes",
            [("2026-03-29T00:30:00+00:00", "open"), ("2026-03-29T01:30:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 3, 29): 60},
        ),
        (
            "DST fall back: 01:30 CEST to 02:30 CET is 120 real minutes",
            [("2026-10-24T23:30:00+00:00", "open"), ("2026-10-25T01:30:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 10, 25): 120},
        ),
        (
            "midnight split on fall-back night (midnight is 23:00 UTC)",
            [("2026-10-25T22:40:00+00:00", "open"), ("2026-10-25T23:20:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 10, 25): 20, D(2026, 10, 26): 20},
        ),
        (
            "midnight split on spring-forward night (midnight is 23:00 UTC)",
            [("2026-03-28T22:40:00+00:00", "open"), ("2026-03-28T23:20:00+00:00", "close")],
            FAR_FUTURE,
            {D(2026, 3, 28): 20, D(2026, 3, 29): 20},
        ),
        (
            "capped open session crossing midnight splits too",
            [("2026-06-10T21:30:00+00:00", "open")],
            FAR_FUTURE,
            {D(2026, 6, 10): 30, D(2026, 6, 11): 30},
        ),
    ],
    ids=lambda v: v if isinstance(v, str) and " " in v else None,
)
def test_scroll_minutes(name, spec, now, expected):
    got = run(spec, now)
    assert got == pytest.approx(expected)


def test_dedupe_window_comes_from_config():
    cfg = {**CFG, "scroll": {**CFG["scroll"], "dedupe_seconds": 10}}
    events = ev(
        [
            ("2026-06-10T10:00:00+00:00", "open"),
            ("2026-06-10T10:00:08+00:00", "open"),
            ("2026-06-10T10:05:00+00:00", "close"),
        ]
    )
    now = datetime.fromisoformat(FAR_FUTURE)
    assert scroll_minutes_per_day(events, TZ, now, cfg) == pytest.approx({D(2026, 6, 10): 5})


def test_cap_comes_from_config():
    cfg = {**CFG, "scroll": {**CFG["scroll"], "open_session_cap_min": 15}}
    events = ev([("2026-06-10T10:00:00+00:00", "open")])
    now = datetime.fromisoformat(FAR_FUTURE)
    assert scroll_minutes_per_day(events, TZ, now, cfg) == pytest.approx({D(2026, 6, 10): 15})

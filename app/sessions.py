"""Turn app open/close events into scroll minutes per local day. Pure, no I/O.

Events are (timestamp, "open" | "close") tuples with timezone-aware timestamps.
"""
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

Event = tuple[datetime, str]


def _dedupe(events: list[Event], window: timedelta) -> list[Event]:
    kept: list[Event] = []
    for ts, kind in events:
        if kept and kept[-1][1] == kind and ts - kept[-1][0] <= window:
            continue
        kept.append((ts, kind))
    return kept


def _sessions(events: list[Event], now: datetime, cap: timedelta) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    start: datetime | None = None
    for ts, kind in events:
        if kind == "open":
            if start is not None:  # missed close: end at the new open, but never beyond the cap
                out.append((start, min(ts, start + cap)))
            start = ts
        elif kind == "close" and start is not None:
            out.append((start, ts))
            start = None
        # a close without an open is ignored
    if start is not None:  # still open: cap, and never beyond "now"
        out.append((start, min(start + cap, now)))
    return [(a, b) for a, b in out if b > a]


def _split_by_day(start: datetime, end: datetime, tz: ZoneInfo) -> dict[date, float]:
    """Split [start, end) at local midnights. Uses absolute time, so DST days work."""
    parts: dict[date, float] = defaultdict(float)
    cur = start
    while cur < end:
        day = cur.astimezone(tz).date()
        midnight = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
        stop = min(end, midnight.astimezone(timezone.utc))
        parts[day] += (stop - cur).total_seconds() / 60
        cur = stop
    return parts


def scroll_minutes_per_day(
    events: Iterable[Event], tz: ZoneInfo, now: datetime, cfg: dict
) -> dict[date, float]:
    sc = cfg["scroll"]
    ordered = sorted(events, key=lambda e: e[0])
    ordered = _dedupe(ordered, timedelta(seconds=sc["dedupe_seconds"]))
    cap = timedelta(minutes=sc["open_session_cap_min"])
    totals: dict[date, float] = defaultdict(float)
    for start, end in _sessions(ordered, now, cap):
        for day, minutes in _split_by_day(start, end, tz).items():
            totals[day] += minutes
    return dict(totals)

"""DB-facing logic: reads raw tables, calls the pure scoring/session functions, caches summaries."""
import datetime as dt
from zoneinfo import ZoneInfo

from sqlmodel import Session, delete, select

from .models import AppEvent, DailySummary, ExerciseDay
from .scoring import brain_series, day_delta
from .sessions import scroll_minutes_per_day

UTC = dt.timezone.utc


def to_utc(ts: dt.datetime, tz: ZoneInfo) -> dt.datetime:
    if ts.tzinfo is None:  # naive input is taken as local time
        ts = ts.replace(tzinfo=tz)
    return ts.astimezone(UTC)


def as_utc(ts: dt.datetime) -> dt.datetime:
    """DB values may come back naive (SQLite); they are always UTC."""
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)


def local_date(ts: dt.datetime, tz: ZoneInfo) -> dt.date:
    return as_utc(ts).astimezone(tz).date()


def invalidate_from(session: Session, day: dt.date) -> None:
    """Drop cached summaries from `day` on; they are rebuilt lazily."""
    session.exec(delete(DailySummary).where(DailySummary.date >= day))


def upsert_exercise(session: Session, day: dt.date, minutes: int, now: dt.datetime) -> None:
    row = session.get(ExerciseDay, day)
    stamp = now.astimezone(UTC)
    if row:
        row.minutes, row.updated_at = minutes, stamp
    else:
        row = ExerciseDay(date=day, minutes=minutes, updated_at=stamp)
    session.add(row)
    invalidate_from(session, day)
    session.commit()


def add_app_event(
    session: Session, ts: dt.datetime, event: str, app: str | None, now: dt.datetime, tz: ZoneInfo
) -> bool:
    """Returns False if this exact (ts, event) was already stored."""
    ts_utc = to_utc(ts, tz)
    exists = session.exec(
        select(AppEvent).where(AppEvent.ts == ts_utc, AppEvent.event == event)
    ).first()
    if exists:
        return False
    stamp = now.astimezone(UTC)
    session.add(AppEvent(ts=ts_utc, event=event, app=app, received_at=stamp))
    invalidate_from(session, local_date(ts_utc, tz))
    session.commit()
    return True


def _inputs(session: Session):
    exercise = {r.date: r.minutes for r in session.exec(select(ExerciseDay))}
    events = [(as_utc(r.ts), r.event) for r in session.exec(select(AppEvent))]
    return exercise, events


def ensure_summaries(session: Session, now: dt.datetime, tz: ZoneInfo, cfg: dict) -> None:
    """Make sure every completed day from the first data day to yesterday has a summary."""
    exercise, events = _inputs(session)
    today = now.astimezone(tz).date()
    data_days = set(exercise) | {e[0].astimezone(tz).date() for e in events}
    if not data_days:
        return
    first, last = min(data_days), today - dt.timedelta(days=1)
    if first > last:
        return
    span = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
    have = set(session.exec(select(DailySummary.date)))
    if have.issuperset(span):
        return
    scroll = scroll_minutes_per_day(events, tz, now, cfg)
    pairs = [(exercise.get(d, 0), scroll.get(d, 0.0)) for d in span]
    sizes = brain_series(pairs, cfg)
    session.exec(delete(DailySummary))
    for d, (ex, sc), size in zip(span, pairs, sizes):
        session.add(
            DailySummary(
                date=d, exercise_min=ex, scroll_min=sc,
                delta=day_delta(ex, sc, cfg), brain_size=size,
            )
        )
    session.commit()


def recompute(session: Session, now: dt.datetime, tz: ZoneInfo, cfg: dict) -> int:
    session.exec(delete(DailySummary))
    session.commit()
    ensure_summaries(session, now, tz, cfg)
    return len(session.exec(select(DailySummary)).all())


def today_status(session: Session, now: dt.datetime, tz: ZoneInfo, cfg: dict) -> dict:
    """Provisional numbers for today, on top of the last finished day."""
    ensure_summaries(session, now, tz, cfg)
    today = now.astimezone(tz).date()
    exercise, events = _inputs(session)
    ex = exercise.get(today, 0)
    sc = scroll_minutes_per_day(events, tz, now, cfg).get(today, 0.0)
    prev = session.get(DailySummary, today - dt.timedelta(days=1))
    start = prev.brain_size if prev else None
    size = brain_series([(ex, sc)], cfg, start=start)[0]
    return {
        "date": today, "exercise_min": ex, "scroll_min": sc,
        "delta": day_delta(ex, sc, cfg), "brain_size": size,
    }


def history(session: Session, days: int, now: dt.datetime, tz: ZoneInfo, cfg: dict) -> list[dict]:
    today_row = today_status(session, now, tz, cfg)
    since = today_row["date"] - dt.timedelta(days=days - 1)
    rows = session.exec(
        select(DailySummary).where(DailySummary.date >= since).order_by(DailySummary.date)
    ).all()
    out = [
        {
            "date": r.date, "exercise_min": r.exercise_min, "scroll_min": round(r.scroll_min, 1),
            "delta": round(r.delta, 3), "brain_size": round(r.brain_size, 2), "provisional": False,
        }
        for r in rows
    ]
    out.append(
        {
            "date": today_row["date"], "exercise_min": today_row["exercise_min"],
            "scroll_min": round(today_row["scroll_min"], 1), "delta": round(today_row["delta"], 3),
            "brain_size": round(today_row["brain_size"], 2), "provisional": True,
        }
    )
    return out

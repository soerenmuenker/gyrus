import datetime as dt

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class ExerciseDay(SQLModel, table=True):
    date: dt.date = Field(primary_key=True)
    minutes: int
    updated_at: dt.datetime


class AppEvent(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("ts", "event"),)
    id: int | None = Field(default=None, primary_key=True)
    ts: dt.datetime = Field(index=True)  # UTC
    event: str
    app: str | None = None
    received_at: dt.datetime


class DailySummary(SQLModel, table=True):
    """Derived cache. Always rebuildable from ExerciseDay + AppEvent."""

    date: dt.date = Field(primary_key=True)
    exercise_min: int
    scroll_min: float
    delta: float
    brain_size: float

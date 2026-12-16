"""Pure scoring functions. No I/O. All constants come from the config dict."""
from collections.abc import Iterable


def day_delta(exercise_min: float, scroll_min: float, cfg: dict) -> float:
    ex, sc = cfg["exercise"], cfg["scroll"]
    e = min(exercise_min, ex["goal_min"]) / ex["goal_min"]
    if exercise_min >= ex["goal_min"]:
        e += ex["bonus"]
    s = min(max(0.0, scroll_min - sc["free_min"]) / sc["penalty_span_min"], sc["penalty_cap"])
    return e - s - cfg["brain"]["neutral_offset"]


def brain_series(
    days: Iterable[tuple[float, float]], cfg: dict, start: float | None = None
) -> list[float]:
    """Brain size after each day. `days` is (exercise_min, scroll_min), oldest first."""
    b = cfg["brain"]
    size = b["start_size"] if start is None else start
    out = []
    for exercise_min, scroll_min in days:
        size = size + b["gain_factor"] * day_delta(exercise_min, scroll_min, cfg)
        size = max(b["min_size"], min(b["max_size"], size))
        out.append(size)
    return out

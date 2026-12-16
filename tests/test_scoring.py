import pytest

from app.config import ROOT, load_config
from app.scoring import brain_series, day_delta

# Defaults only: ignore any personal config.local.toml
CFG = load_config(local=ROOT / "does-not-exist.toml")


@pytest.mark.parametrize(
    "exercise, scroll, expected",
    [
        (0, 0, -0.5),  # nothing at all
        (15, 30, 0.0),  # neutral day
        (15, 0, 0.0),
        (30, 30, 0.75),  # perfect day: bonus, free scroll
        (60, 0, 0.75),  # exercise capped at goal
        (29, 0, 29 / 30 - 0.5),  # just below goal: no bonus
        (0, 120, -2.0),  # S = 1.5
        (0, 90, -1.5),  # S = 1.0
        (0, 150, -2.5),  # S hits cap 2.0
        (0, 600, -2.5),  # still capped
        (30, 150, 1.25 - 2.0 - 0.5),
        (0, 31, -0.5 - 1 / 60),  # just past the free window
    ],
)
def test_day_delta(exercise, scroll, expected):
    assert day_delta(exercise, scroll, CFG) == pytest.approx(expected)


def test_plan_examples_in_size_units():
    gain = CFG["brain"]["gain_factor"]
    assert gain * day_delta(30, 0, CFG) == pytest.approx(2.25)
    assert gain * day_delta(0, 120, CFG) == pytest.approx(-6.0)


def test_series_starts_at_start_size_and_accumulates():
    out = brain_series([(30, 0), (30, 0)], CFG)
    assert out == pytest.approx([102.25, 104.5])


def test_series_empty():
    assert brain_series([], CFG) == []


def test_series_clamps_low_and_high():
    assert brain_series([(0, 600)] * 20, CFG)[-1] == 50
    assert brain_series([(30, 0)] * 100, CFG)[-1] == 150


def test_series_recovers_after_clamp():
    out = brain_series([(0, 600)] * 20 + [(30, 0)], CFG)
    assert out[-1] == pytest.approx(52.25)


def test_series_custom_start():
    assert brain_series([(15, 30)], CFG, start=80) == [80]


def test_config_overrides_change_result():
    cfg = {**CFG, "exercise": {**CFG["exercise"], "goal_min": 60, "bonus": 0.0}}
    assert day_delta(30, 0, cfg) == pytest.approx(0.0)
    cfg2 = {**CFG, "scroll": {**CFG["scroll"], "free_min": 0}}
    assert day_delta(15, 30, cfg2) == pytest.approx(0.5 - 0.5 - 0.5)


def test_local_config_merge(tmp_path):
    local = tmp_path / "local.toml"
    local.write_text("[exercise]\ngoal_min = 45\n")
    cfg = load_config(local=local)
    assert cfg["exercise"]["goal_min"] == 45
    assert cfg["exercise"]["bonus"] == 0.25  # untouched sibling key kept
    assert cfg["brain"]["start_size"] == 100


def test_local_config_directory_is_ignored(tmp_path):
    # Docker creates a directory when a bind-mounted file is missing on the host
    local = tmp_path / "config.local.toml"
    local.mkdir()
    assert load_config(local=local)["exercise"]["goal_min"] == 30

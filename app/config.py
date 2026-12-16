"""Load config.toml, merged with an optional config.local.toml."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config(base: Path | None = None, local: Path | None = None) -> dict:
    base = base or ROOT / "config.toml"
    local = local or ROOT / "config.local.toml"
    cfg = tomllib.loads(base.read_text())
    if local.exists():
        cfg = _merge(cfg, tomllib.loads(local.read_text()))
    return cfg

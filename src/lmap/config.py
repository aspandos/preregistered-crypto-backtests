"""Load config.toml (assumptions) and preregistration.toml (what counts as a result)."""
from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
CACHE = DATA / "cache"
OUT = ROOT / "out"
REPORT = ROOT / "report"


def load_config(path: Path | None = None) -> dict:
    with open(path or ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


def load_prereg(path: Path | None = None) -> dict:
    with open(path or ROOT / "preregistration.toml", "rb") as f:
        return tomllib.load(f)


def assumption_sets(cfg: dict) -> list[dict]:
    """Each sensitivity set is the [map] section with its overrides applied."""
    base = dict(cfg["map"])
    sets = []
    for s in cfg.get("sensitivity", []):
        m = dict(base)
        m.update({k: v for k, v in s.items() if k != "name"})
        m["name"] = s["name"]
        sets.append(m)
    return sets

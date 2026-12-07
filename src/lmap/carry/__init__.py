"""Funding-rate carry study (paper only): long spot BTC + short USDⓈ-M perp, paid by funding.

Definitions: carry/preregistration.toml. Results: carry/report.md.
Run as `python -I -X utf8 -m lmap.carry <command>`.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from ..config import DATA, ROOT

PREREG_PATH = ROOT / "carry" / "preregistration.toml"
CARRY_DATA = DATA / "carry"


def load_carry_prereg(path: Path | None = None) -> dict:
    with open(path or PREREG_PATH, "rb") as f:
        return tomllib.load(f)["carry"]


def load_amendments(path: Path | None = None) -> dict:
    with open(path or PREREG_PATH, "rb") as f:
        return tomllib.load(f).get("amendments", {})


def b_next_state(on: bool, rates: list[float], theta: float, n_neg: int, window: int) -> bool:
    """Variant (b) at one funding time, from the settled rates up to and including it (oldest first):
    off -> on when the mean of the last `window` rates >= theta; on -> off when the last n_neg are all < 0."""
    if not on:
        return len(rates) >= window and sum(rates[-window:]) / window >= theta
    return not (len(rates) >= n_neg and all(r < 0 for r in rates[-n_neg:]))

"""Funding-change study (fundchg, paper only): does a sharp drop in a coin's funding rate predict a price jump?

Definitions: fundchg/preregistration.toml (CRITERIA.md section 15). Run as
`.venv\\Scripts\\python.exe -I -X utf8 -m lmap.fundchg <command>`.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from ..config import OUT, ROOT

__all__ = ["OUT", "PREREG_PATH", "RESULTS", "RUN_LOG", "load_prereg"]
PREREG_PATH = ROOT / "fundchg" / "preregistration.toml"
RESULTS = ROOT / "fundchg"
RUN_LOG = OUT / "fundchg_runs.jsonl"


def load_prereg(path: Path | None = None) -> dict:
    with open(path or PREREG_PATH, "rb") as f:
        return tomllib.load(f)

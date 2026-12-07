"""Funding carry across coins (paper only): spot-hedged carry spread over coins by trailing funding.

Definitions: fundcarry/preregistration.toml (CRITERIA.md section 14). Run as
`.venv\\Scripts\\python.exe -I -X utf8 -m lmap.fundcarry <command>`.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from ..config import DATA, OUT, ROOT

PREREG_PATH = ROOT / "fundcarry" / "preregistration.toml"
RESULTS = ROOT / "fundcarry"
RUN_LOG = OUT / "fundcarry_runs.jsonl"
PLAN_DIR = DATA / "fundcarry"


def load_prereg(path: Path | None = None) -> dict:
    with open(path or PREREG_PATH, "rb") as f:
        return tomllib.load(f)

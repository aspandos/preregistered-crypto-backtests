"""The project-wide ledger of versions tried (research/ledger.toml): load, count, append.

One [[version]] per pre-registered decision that could have produced a pass, or per train-only screen (with `tries`
for the number of candidates it screened). Append only. Every result reports the total next to it:
`.venv\\Scripts\\python.exe -I -X utf8 -m lmap.ledger`.

A version whose state changes later (a running forward or paper test that is stopped) keeps its row as written. The
change is an appended [[status]] entry (id of the version, new verdict, date, ref, note), written with
`append_status` or `-m lmap.ledger status ...`; `load` returns each version with its latest status applied. A status
changes only the verdict, never the counts.

The luck bound: a study that splits 5% over its variants (Bonferroni) has at most about a 2.5% chance of a one-sided
lucky pass in all, and so does each paper or forward test at 95%. With F such families, at least one lucky pass has a
chance of at most 1 - 0.975^F. A lucky pass confirms on fresh data with about the same 2.5%, which is why every
pre-registration from 29 Nov 2026 on runs a pass through the confirmation run first (research/ledger.toml header).
"""
from __future__ import annotations

import math
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "research" / "ledger.toml"
KINDS = ("backtest", "replication", "forecast", "paper", "forward", "train-screen")
REQUIRED = ("id", "study", "kind", "verdict", "ref")
FIELDS = ("id", "study", "kind", "coin", "period", "verdict", "trades", "unit", "net", "twin", "net_minus_twin",
          "counts_stop_rule", "tries", "ref", "note", "added")
STATUS_FIELDS = ("id", "verdict", "date", "ref", "note")
STATUS_REQUIRED = ("id", "verdict", "date", "ref")
ALPHA = 0.025


def load_raw(path: Path = LEDGER) -> tuple[list[dict], list[dict]]:
    """The [[version]] rows as written and the [[status]] entries, in file order."""
    if not path.exists():
        return [], []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return data.get("version", []), data.get("status", [])


def apply_status(versions: list[dict], statuses: list[dict]) -> list[dict]:
    """Each version with the verdict of its latest [[status]] entry, if any (copies; nothing else changes)."""
    latest = {s["id"]: s for s in statuses}
    return [{**v, "verdict": latest[v["id"]]["verdict"]} if v["id"] in latest else v for v in versions]


def load(path: Path = LEDGER) -> list[dict]:
    versions, statuses = load_raw(path)
    return apply_status(versions, statuses)


def validate(e: dict, existing: list[dict]) -> None:
    missing = [k for k in REQUIRED if not e.get(k)]
    if missing:
        raise ValueError(f"ledger entry {e.get('id')!r} lacks {missing}")
    if e["kind"] not in KINDS:
        raise ValueError(f"ledger entry {e['id']!r}: kind {e['kind']!r} not in {KINDS}")
    unknown = sorted(set(e) - set(FIELDS))
    if unknown:
        raise ValueError(f"ledger entry {e['id']!r}: unknown fields {unknown}")
    if any(x["id"] == e["id"] for x in existing):
        raise ValueError(f"ledger entry {e['id']!r} already exists (append only)")


def _val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.1f}"
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def block(e: dict) -> str:
    lines = ["[[version]]"]
    for k in FIELDS:
        v = e.get(k)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        lines.append(f"{k} = {_val(v)}")
    return "\n".join(lines) + "\n"


def append(entries: list[dict], path: Path = LEDGER) -> None:
    """Append entries to the ledger; refuses duplicates and unknown fields, never rewrites what is there."""
    existing = load(path)
    for e in entries:
        validate(e, existing)
        existing.append(e)
    with open(path, "a", encoding="utf-8") as f:
        for e in entries:
            f.write("\n" + block(e))
    load(path)   # re-parse: a malformed append fails here, loudly


def validate_status(s: dict, versions: list[dict]) -> None:
    missing = [k for k in STATUS_REQUIRED if not s.get(k)]
    if missing:
        raise ValueError(f"ledger status for {s.get('id')!r} lacks {missing}")
    unknown = sorted(set(s) - set(STATUS_FIELDS))
    if unknown:
        raise ValueError(f"ledger status for {s['id']!r}: unknown fields {unknown}")
    if not any(v["id"] == s["id"] for v in versions):
        raise ValueError(f"ledger status for {s['id']!r}: no such version")


def status_block(s: dict) -> str:
    return "\n".join(["[[status]]"] + [f"{k} = {_val(s[k])}" for k in STATUS_FIELDS if s.get(k) is not None]) + "\n"


def append_status(entries: list[dict], path: Path = LEDGER, comment: str | None = None) -> None:
    """Append [[status]] entries for existing versions; refuses unknown ids and fields, never rewrites a row."""
    versions, _ = load_raw(path)
    for s in entries:
        validate_status(s, versions)
    with open(path, "a", encoding="utf-8") as f:
        if comment:
            f.write("\n" + "".join(f"# {line}\n" for line in comment.splitlines()))
        for s in entries:
            f.write("\n" + status_block(s))
    load(path)   # re-parse: a malformed append fails here, loudly


def families(entries: list[dict]) -> set:
    """Groups that each had about a 2.5% chance of a lucky pass: a study on one coin (its variants share a Bonferroni
    split), or one paper or forward test. Train-only screens pass nothing on their own."""
    fam = set()
    for e in entries:
        if e["kind"] in ("backtest", "replication", "forecast"):
            fam.add((e["study"], e.get("coin", "")))
        elif e["kind"] in ("paper", "forward"):
            fam.add(e["id"])
    return fam


def summary(entries: list[dict]) -> dict:
    tries = sum(int(e.get("tries", 1)) for e in entries)
    scored = [e for e in entries if e["kind"] != "train-screen"]
    by_kind = {k: sum(1 for e in entries if e["kind"] == k) for k in KINDS}
    verdicts: dict[str, int] = {}
    for e in scored:
        verdicts[e["verdict"]] = verdicts.get(e["verdict"], 0) + 1
    f = len(families(entries))
    return {"versions_scored": len(scored), "train_screen_candidates": tries - len(scored), "tries_total": tries,
            "by_kind": by_kind, "verdicts": verdicts, "families": f,
            "expected_lucky_passes_max": ALPHA * f, "p_any_lucky_pass_max": 1 - (1 - ALPHA) ** f,
            "p_lucky_pass_survives_confirmation_max": (1 - (1 - ALPHA) ** f) * ALPHA,
            "paper_tests_counting": sum(1 for e in entries if e.get("counts_stop_rule") == "yes")}


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["status"]:
        import argparse
        ap = argparse.ArgumentParser(prog="lmap.ledger status", description="append one [[status]] entry")
        for k in STATUS_FIELDS:
            ap.add_argument(f"--{k}", required=k in STATUS_REQUIRED)
        a = ap.parse_args(argv[1:])
        append_status([{k: getattr(a, k) for k in STATUS_FIELDS if getattr(a, k) is not None}])
        print(f"status appended: {a.id} -> {a.verdict}")
        return
    versions, statuses = load_raw()
    s = summary(apply_status(versions, statuses))
    print(f"Versions scored: {s['versions_scored']} (plus {s['train_screen_candidates']} train-only candidates; "
          f"{s['tries_total']} tries in all)")
    print("By kind:", ", ".join(f"{k} {v}" for k, v in s["by_kind"].items() if v))
    print("Verdicts:", ", ".join(f"{k} {v}" for k, v in sorted(s["verdicts"].items())))
    print(f"Families with a pass chance: {s['families']}; chance of at least one lucky pass at most "
          f"{s['p_any_lucky_pass_max']:.0%}; of a lucky pass that also confirms on fresh data at most "
          f"{s['p_lucky_pass_survives_confirmation_max']:.1%}")
    print(f"Paper tests counting toward the stop rule: {s['paper_tests_counting']}")
    if statuses:
        print(f"Later status entries applied: {len(statuses)} ({len({x['id'] for x in statuses})} versions)")


if __name__ == "__main__":
    main(sys.argv[1:])

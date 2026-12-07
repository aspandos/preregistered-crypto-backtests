"""lmap.ledger: the project-wide ledger of versions tried is append only and counts the same way every time."""
import pytest

from lmap import ledger as lg


def _e(i, **kw):
    e = {"id": f"x/{i}", "study": "x", "kind": "backtest", "coin": "BTCUSDT", "verdict": "fail", "ref": "x.json"}
    e.update(kw)
    return e


def test_append_round_trips_and_refuses_duplicates(tmp_path):
    p = tmp_path / "ledger.toml"
    p.write_text("# header\n", encoding="utf-8")
    lg.append([_e(1, net=-12.04, trades=10), _e(2, note='a "quoted" note')], p)
    got = lg.load(p)
    assert [g["id"] for g in got] == ["x/1", "x/2"]
    assert got[0]["net"] == -12.0 and got[0]["trades"] == 10 and got[1]["note"] == 'a "quoted" note'
    before = p.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        lg.append([_e(1)], p)
    with pytest.raises(ValueError, match="kind"):
        lg.append([_e(3, kind="guess")], p)
    with pytest.raises(ValueError, match="unknown fields"):
        lg.append([_e(4, pnl=1.0)], p)
    assert p.read_text(encoding="utf-8") == before   # nothing written by a refused append


def test_summary_counts_tries_and_families():
    entries = [_e(1), _e(2), _e(3, coin="ETHUSDT", kind="replication"),
               _e(4, kind="paper", verdict="stopped", counts_stop_rule="yes"),
               _e(5, kind="train-screen", tries=6, verdict="none passed")]
    s = lg.summary(entries)
    assert s["versions_scored"] == 4 and s["train_screen_candidates"] == 6 and s["tries_total"] == 10
    assert s["families"] == 3   # x on BTC, x on ETH, the paper test
    assert s["p_any_lucky_pass_max"] == pytest.approx(1 - 0.975 ** 3)
    assert s["paper_tests_counting"] == 1


def _s(i, **kw):
    s = {"id": f"x/{i}", "verdict": "stopped", "date": "2026-11-29", "ref": "CRITERIA.md"}
    s.update(kw)
    return s


def test_status_changes_only_the_verdict_and_appends(tmp_path):
    p = tmp_path / "ledger.toml"
    p.write_text("# header\n", encoding="utf-8")
    lg.append([_e(1, kind="forward", verdict="running", counts_stop_rule="open"), _e(2)], p)
    before = p.read_text(encoding="utf-8")
    lg.append_status([_s(1, note='stopped: a "quoted" reason')], p, comment="later states of running tests")
    text = p.read_text(encoding="utf-8")
    assert text.startswith(before)   # nothing above is rewritten
    assert "# later states of running tests" in text
    raw, statuses = lg.load_raw(p)
    assert raw[0]["verdict"] == "running" and statuses[0]["note"] == 'stopped: a "quoted" reason'
    got = lg.load(p)
    assert got[0]["verdict"] == "stopped" and got[0]["counts_stop_rule"] == "open" and got[1]["verdict"] == "fail"
    assert lg.summary(got)["versions_scored"] == lg.summary(raw)["versions_scored"] == 2
    lg.append_status([_s(1, verdict="fail", date="2026-12-01")], p)   # the latest status wins
    assert lg.load(p)[0]["verdict"] == "fail"
    lg.append([_e(3)], p)   # a [[version]] after a [[status]] still parses and counts
    assert [g["id"] for g in lg.load(p)] == ["x/1", "x/2", "x/3"]


def test_status_refuses_bad_entries_and_writes_nothing(tmp_path):
    p = tmp_path / "ledger.toml"
    p.write_text("# header\n", encoding="utf-8")
    lg.append([_e(1)], p)
    before = p.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="no such version"):
        lg.append_status([_s(9)], p)
    with pytest.raises(ValueError, match="lacks"):
        lg.append_status([{"id": "x/1", "verdict": "stopped"}], p)
    with pytest.raises(ValueError, match="unknown fields"):
        lg.append_status([_s(1, trades=3)], p)
    assert p.read_text(encoding="utf-8") == before


def test_committed_ledger_is_valid():
    entries = lg.load()
    assert entries, "research/ledger.toml is missing or empty"
    seen = []
    for e in entries:
        lg.validate(e, seen)
        seen.append(e)
    versions, statuses = lg.load_raw()
    for s in statuses:
        lg.validate_status(s, versions)

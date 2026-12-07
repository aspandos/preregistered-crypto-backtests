# volbot2: cheaper ways to trade the volbot D_hold signal

A history study (29 Nov 2026): can volbot's D_hold signal, which beat its random-direction twin before costs on train but lost about 19 bp a trade to costs, be traded cheaply enough to pay? The rules are fixed in [`preregistration.toml`](preregistration.toml) (commit 9583aeb) and CRITERIA.md section 14; the result is in [`report.md`](report.md). Paper only, not advice.

Six versions, all on volbot's rows, inputs and chosen 4 h model (d3_t300), imported unchanged from `lmap.volbot`:

| Version | Coins | Signal | Execution | Hold |
|---|---|---|---|---|
| `mkt_taker` | BTCUSDT, ETHUSDT | the hour's mean prediction × 2 × the coin's own volatility, beats the round-trip cost | taker | 4 h |
| `mkt_maker` | BTCUSDT, ETHUSDT | the same | post-only entry, taker exit | 4 h |
| `xs_strong` | volatile coins | predicted move at least 2 × the round-trip cost | taker | 4 h |
| `xs_maker` | volatile coins | D_hold's own entries | post-only entry, taker exit | 4 h |
| `xs_hold12` | volatile coins | the model refit on the 12 h target | taker | 12 h |
| `xs_hold24` | volatile coins | the model refit on the 24 h target | taker | 24 h |

Maker entry: a limit at the decision hour's open, filled only if that hour trades at least one tick through it (the tick estimated from the previous 30 days of prices); a missed signal holds nothing and is counted. Maker fee 0.02%, taker 0.05% plus the movers slippage model.

## Commands (PowerShell, from the project folder)

- Train run (2020-11 to 2024-12; the 3 targets' yearly fits, the 6 versions and the D_hold reference over 2022–24, the gate; about 15–30 minutes at BelowNormal); `--ledger` appends one train-screen entry per version to `research/ledger.toml`:
  `.venv\Scripts\python.exe -I -X utf8 -m lmap.volbot2 train --ledger`
- Seen read (2025 – Oct 2026, once, all 6 versions, "seen, not evidence"; a second read needs `--rerun "<reason>"`):
  `.venv\Scripts\python.exe -I -X utf8 -m lmap.volbot2 seen --ledger`
- Rebuild the report: `.venv\Scripts\python.exe -I -X utf8 -m lmap.volbot2 report`
- Tests (synthetic, no network): `.venv\Scripts\python.exe -I -X utf8 -m pytest -q tests/test_volbot2.py`

Outputs: `volbot2/results_train.json`, `volbot2/results_seen.json`, `out/volbot2_<train|seen>_attempts_<version>.csv` (one row per attempt, filled or missed), logs in `out/volbot2_runs.jsonl` and `out/volbot2_seen_runs.jsonl`.

## Forward

The stop rule was reached on 29 Nov 2026 at 15:38 UTC, so a forward run of a version that clears the gate is a chart demo, not scored, unless the owner explicitly changes the stop rule to score it. The owner is asked after the train results; the answer goes into `[amendments]` with their words. No forward code is built.

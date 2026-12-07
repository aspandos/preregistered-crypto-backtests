# Lookahead double check, 28 Nov 2026

The project's double check, done by AI models: a sceptical Claude read first, then a local model reading
the same files without seeing that list, then both lists compared and every finding checked against the code.

- **Files:** `src/lmap/load.py`, `build.py`, `evaluate.py`, `synthetic.py`, `validity.py`, `paper.py`, `paper_loop.py`.
  The Claude read was against commit 2d2c167. The local pass ran on 0df7523, where the only change to these files
  was the `read_trades` fix (C1).
- **Local pass:** Gemma 4 12B (llama.cpp on this PC) through the owner's `local-review` tool. Settings: one broad
  pass with a lookahead checklist and a project brief, run twice and merged, 80 s. Its default passes look for
  security problems (secrets, injection, auth) and don't fit this question.
- **Verdict:** no lookahead found in the backtest or the paper fills. One label was chosen after test output had
  been seen (C2). It is now disclosed, and no estimate or verdict changes. No feature, label, fit or score changed,
  so nothing was rerun and the held-out period was not scored again (`out/test_runs.jsonl` unchanged).

## Claude's list

| # | Where | Finding | Verdict | Action |
|---|---|---|---|---|
| C1 | paper.py:108, paper_loop.py | `trades.csv` has no header row (the file already existed, empty, when R1 started), so `lmap paper-summary` crashed from the first trade on. | Real bug, not lookahead | Fixed by the live-chart session in abd27ad (`read_trades`). Checked here on the live file. paper.py unchanged, so R1 stays valid. |
| C2 | evaluate.py:200, report.py, README | The floor "fewer than 30 resolved samples = inconclusive" was written at 22:06 UTC (a6e50b7). That was after the crashed first test scoring had printed three sets' results. The floor alone labels default_taker (n = 16, +35 pp, 16 needed) inconclusive, and the report called it the owner's rule. | Real: chosen after seeing test output | Disclosed in `docs/map-method.md`, "Too few samples", in the report (first screen, H1 card, deviations) and in the docstring. The label is kept: 16 samples over 22 months with 7-day bootstrap blocks says little. |
| C3 | paper.py:128, 167 | The 250 ms latency is measured in local processing time. When the process lags, the first quote *processed* after decision + 250 ms can be one the exchange sent earlier. On this PC a few of the recorded quotes arrive later than usual. For S1 (momentum), a stale entry flatters the rule. | Plausible, immaterial (far below the 5 bp per trade each test is sized for) | Not fixed: changing paper.py would end R1. Next paper.py version: gate fills on the exchange time `E` with the measured clock offset, log the fill quote's `E`, and write the CSV header when the file is empty. |
| C4 | paper.py:156 | Funding is skipped for a position whose exit was triggered but not yet filled at settlement. Settlement is also seen up to 1 s late. | Info, sub-bp, same for the twin | None |
| C5 | paper_loop.py:144, 296 | A void test counts toward versions tried and the 5-in-a-row stop rule. docs/paper-loop.md doesn't say. | Info, owner's call | None |
| C6 | build.py:258–267 | The map at τ ignores bar [τ−5m, τ), which sets p, so a band crossed in that bar can still be picked. | By design: stale data, no lookahead | None |
| C7 | evaluate.py | Train scoring has no gap before the test start. But 0 train samples in any set resolve on or after 2025-01-01, and 0 test samples are censored at the data end. | No effect | None |

## The local model's list (21 findings)

None confirmed. Each was checked against the code:

| # | Where | Claim | Why it's refuted |
|---|---|---|---|
| 1 | build.py:267 | p = close of bar k+1 is not known at τ | Bar k+1 is [t_k+5m, t_k+10m) and closes exactly at τ = t_k + 10m. |
| 2 | build.py:274 | the map after bar k is 5 min ahead | Bar k closes at τ − 5m. |
| 3, 4 | evaluate.py:180, 260 | `quarter_starts(..., hi)` lets a fit overlap the test period | Every fit uses `t_res < Q` only (`training_mask`, tested). |
| 5 | load.py:121 | `grid + BAR_MS` moves OI to t + 10m | The grid holds bar *start* times, so t + 5m is the bar's close. qa.json: lag 0 Spearman 0.595 vs 0.446 / 0.433. **Gap found:** no test pinned this, so `test_oi_snapshot_lands_on_the_bar_it_closes` was added. |
| 6 | paper.py:158 | wrong funding rate | It is the last rate quoted before settlement, as intended. `funding_rate` is updated after the charge. |
| 7 | synthetic.py:44 | off-by-one in the chained path | Each bar's open is the previous bar's close. |
| 8 | synthetic.py:140 | shuffled ratios no longer line up in time | Intended: the null pairs shuffled bars with OI in real order. |
| 9, 10 | validity.py:167, 170 | cumulative-sum block sums off or out of range | `cs` has a leading zero row; `s2 + rem <= nd`. |
| 11 | build.py:333 | `searchsorted - 1` may pick the wrong bar | Guarded by `t[kc] != tau - BAR_MS` on the next line. |
| 12, 13 | evaluate.py:187, 268 | skill and MSE-reduction ratios may be inverted | Both are 1 − model/baseline: positive means the map helps. |
| 14 | paper.py:169 | the entry fill ignores the latency | It sits inside `if now >= pos.entry_due_ms`. (Same line as C3, wrong reason.) |
| 15, 16 | paper.py:173, 182 | wrong price or time at the exit trigger | The triggering quote is the one meant; the trigger is set once (`if not pos.exit_trigger_ms`). |
| 17 | paper.py:234 | a new position can fill before the latency | `on_quote` checks `entry_due_ms`. |
| 18 | paper_loop.py:237 | trades before the process start may count | With no matching start, line 239 keeps no trades. |
| 19 | paper_loop.py:413 | `time_ns() // 1_000_000` scale | That is milliseconds. |
| 20 | synthetic.py:139 | the 8-day buffer is arbitrary | It covers 7-day outcomes plus the last day. |
| 21 | paper.py:257 | division by zero at one sample | Needs 1,800 samples first. |

## Comparison
- Found by both: nothing confirmed. Local #14 sits on C3's line with a wrong reason, and local #5 is refuted but
  showed the missing test.
- Found only by Claude: C1 (another session found and fixed it at the same time), C2 (needs git history, which a
  one-file reader can't see), C3.
- Found only by the local model: nothing real. Its claims were 1-bar timing mix-ups that the code's own docstrings
  answer.

## Not covered
- `src/lmap/extra.py` (DVOL and long/short extra checks, added 28 Nov by another session) and `carry/`: not in this
  review's file list. extra.py was reviewed separately the same day (that note isn't in this copy).
- C3's size is estimated from the recorder's quote lags, not measured on paper fills: paper.py doesn't log the
  fill quote's exchange time.
- One local model, one run of two repeats. A clean local run is no proof.
- No mutation test of the new OI test against a broken `load.py`. Its second assert shows a one-bar shift would
  give different values.

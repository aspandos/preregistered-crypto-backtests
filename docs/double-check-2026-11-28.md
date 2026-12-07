# Double check: top-movers backtest and the rolling S2 pool, 28 Nov 2026

This is the project's double check on critical code, done by AI models, in three steps:
1. A sceptical Claude read, written down at 18:25 UTC.
2. A local model reading the same files at 18:31 UTC without that list.
3. Both lists compared, with every finding checked against the code.

Step 2 could start from about 18:20 UTC. An earlier one:
[lookahead-review-2026-11-28.md](lookahead-review-2026-11-28.md).

## Scope and version

- **Files:**
  - Movers: `src/lmap/movers/__main__.py`, `data.py`, `engine.py`, `score.py`, `tables.py`, `universe.py`. Read
    against `movers/preregistration.toml` (5c559dc, amendments 07c16b4 and 9f56acf) and CRITERIA.md section 9.
  - Rolling S2: `src/lmap/s2roll.py` and its parts in `paper_loop.py` (`score`, `report`, `tried_versions`) and
    `cli.py` (`paper-roll`, `s2roll-supervise`, `s2roll-register`). Read against `preregistration.toml`
    `[paper_s2roll]` and its amendment 1.
- **Code version:**
  - The Claude read was made at HEAD fb1eb1c. The movers code last changed in 70af0c9.
  - `s2roll.py` already had uncommitted edits by the S2-pool session in `Supervisor.step`: the decision time is
    taken after the re-rank, and a "gave up" log line was added.
  - The local model read the working tree at 18:31 UTC, when the S2-pool session was applying the fixes below.
  - The live R5 supervisor runs c5c4c0e, started 17:40 UTC.

## Checks beyond reading

Scratch scripts only: nothing was written to `out/`, `movers/` or `data/paper/`, and no test-period file was read.

1. **Movers, independent re-implementation on the train period:**
   - Scope: the 161 symbols with bars before 2025 among the 275 fully downloaded at 18:20 UTC. The reduced
     universe gives different selections from the study's 676 symbols, so its numbers aren't results and aren't
     quoted.
   - Method: my own zip reader (the csv module, not pandas). Every time lookup goes by timestamp (searchsorted on
     bar times), not by grid row. Ranking, fills, stops, gap exits, funding and the twin follow the
     pre-registration text.
   - Result: all 8 variants give the same trades as `engine.run_variant`, with the same exit reasons and skipped
     entries. Net and twin per trade agree to 4e-16.
   - Coverage: 101,000 trades in all, about 4,000 stop exits per stop variant, 8–29 gap or delisting exits per
     variant, and 2–3 skipped entries.
   - **Rerun on the full universe, added at 21:35 UTC** (main session's ask after the download ended at 21:27 UTC;
     at high priority from 21:31 UTC):
     - Scope: the 671 symbols whose every planned file is downloaded and verified. The other 5 are the
       Chinese-named symbols whose 72 files the downloader refuses by name; their files start in 2025-10, so none
       has a train bar. 386 symbols have train bars, 119 of them delisted.
     - Result: all 8 variants give the same trades, skipped entries and exit reasons as the engine. Net and twin per
       trade agree to 3.1e-16. That is 14,369 trades and 9 skipped per K5 24h variant, 14,349 and 9 per 72h
       variant, 5,865 and 6 per K2 variant.
     - Delisted coins: about 4,185 trades on 106 of them per K5 variant, with 9–35 gap or delisting exits per
       variant.
     - Loader: latest month 2024-12, last bar 2024-12-31 23:00 UTC, last funding row 2024-12-31 20:00 UTC.
     - One difference: the engine loads LENDUSDT and my rebuild drops it. Its one file (2020-11) holds only
       zero-trade rows, so its column is empty, it is never eligible, and no trade changes.
2. **Movers, train loader:** every zip that `load("2024-12-31")` opened was recorded. The latest month was 2024-12,
   the last bar 2024-12-31 23:00 UTC, the last funding row 2024-12-31 20:00 UTC.
3. **Movers, data facts:**
   - The 26 universe symbols missing from exchangeInfo are all old crypto contracts. They include LUNA, MATIC,
     RNDR, EOS, SRM and BTCST, and none is a TradFi or index contract.
   - All 392,096 train-period funding rows of the 275 symbols are on a whole hour after the minute rounding, and
     none is 30 s or more past a minute.
4. **Rolling S2:** `score_roll` and `Supervisor.step` were run on built inputs, and `os.replace` was tried on this PC
   (R1, R2, R3).
5. **Movers bootstrap, added at 18:45 UTC:**
   - Method: my own moving-block bootstrap (Python's `random`, days grouped by calendar date, 8000 reps), compared
     with `score.block_bootstrap` on the check-1 train trades of MOM_K5_24h, REV_K5_24h_stop and MOM_K5_72h.
   - Interval ends agree within 3 bp and the standard errors within 4%. That is Monte Carlo noise at the 0.3125%
     tail with 2000 reps.
   - The widths match a 99.375% interval, not a 95% one, and `mde80_net_bp` is 3.576 × SE.
   - Numbers on the reduced universe aren't quoted.
6. **Rolling S2 fixes, added at 18:40 UTC:** check 4's scratch runs were repeated on the S2-pool session's working tree.
   - R1: counted 0, skipped 1. R2: `current.json` moves to the new decision. R3: not void.
   - The hard R2 case also held: every retry fails during the re-rank, and the next step rewrites `current.json`
     and starts the new member.
   - `tests/test_s2roll.py`: 14 passed. Full suite: 208 passed.

## Verdicts

- **Movers:** no lookahead, no cost or sign error, and nothing that makes a variant pass wrongly. Two safeguards are
  suggested for the one test scoring (C3, C4), and neither changes a number. **The test scoring can go ahead.**
  The full-universe train rerun (check 1, 21:35 UTC) matches too. One condition for the test run (C18): the 72
  files of the 5 Chinese-named symbols must be on disk first.
- **Rolling S2:** three real findings, none of which makes R5 pass wrongly.
  - R1: a rare same-second case counts a trade that the rule says to skip.
  - R2: on Windows, one failed file replace leaves the pool on yesterday's list for a whole day.
  - R3: a later run of the same rule would be voided by mistake.
  - Each went to the S2-pool session with a fix, and that session is applying them. R5 kept running and wasn't
    touched.

## Claude's list: movers

| # | Where | Finding | Verdict | Action |
|---|---|---|---|---|
| C1 | engine.py:42–59 `features` | Reads rows T−168..T−1 only. r24 = C[T−1] / C[T−25] − 1, the bars ending at T and T−24 h. sigma24 uses bars T−24..T−1 with their previous bars. V7 and the 24 h volume are as registered. | OK, no lookahead (check 1) | None |
| C2 | data.py:131–166 `load` | Reads months up to last_day's month and rows up to last_day 23:59:59.999, for bars and funding. | OK (check 2) | None |
| C3 | __main__.py:155–162 `run_test` | Train is scored again on the panel loaded through 2026-10-31, and check 4 uses that score, not `results_train.json`. Trades read only rows up to T + hold ≤ 2024-12-31 00:00, so it should equal the train run. Nothing checks this. A row overlap between a 2024-12 and a 2025-01 file would be the one way to differ, since `keep="last"` would take the 2025 copy. | Safeguard, not a bug | Suggested to the movers session: compare with `results_train.json` before the test period is scored, and stop with a log line if anything differs. |
| C4 | __main__.py:149–151 | A test run on a dirty tree is recorded, not refused. `WATCH` leaves out `src/lmap/load.py`, whose `read_zip_csv`, `_ms` and `KLINE_COLS` the loader uses. | Safeguard | Suggested: refuse when a `WATCH` file is dirty, and add `src/lmap/load.py` to `WATCH`. |
| C5 | engine.py:111–113 | A gap exit fills at the last bar's close, but its funding window ends at that bar's start, so a settlement at the close isn't charged. | As registered ("the start of the exit bar") | None |
| C6 | engine.py:96–105 | Stop: the first bar from T to T + hold − 1 h whose low ≤ level (long) or high ≥ level (short). Raw exit = min or max(open, level), so a gap fills at the open. Missing bars are skipped. | OK; intra-bar order is a registered limit | None |
| C7 | engine.py:53, 97 | sigma24 = 0 (no consecutive pair in 24 bars) puts the stop at or above the entry, so it stops at once. | Unreachable for an eligible coin in practice | None |
| C8 | engine.py:178–186 | The twin is the mean of a long and a short, each with its own stop and the same costs. It is cached per (coin, T, hold, stop, costs) and shared by MOM and REV. | OK | None |
| C9 | engine.py:37–39, 73–83, 114–119 | Fee 0.05% on both fill notionals. s = mult × (0.0002 + sigma24 × √(1000 / V7)). Funding = −d × rate × Q × P_F, with P_F the open of the bar holding F, over T < F ≤ x_ref; a long pays a positive rate. | OK | None |
| C10 | score.py:32–46 | Moving 7-day blocks over every decision day, zero-trade days included. 2000 reps, seed 0, statistic sum / count, quantiles 0.3125% and 99.6875%. Net and rule − twin use the same draws. | OK | None |
| C11 | engine.py:153–156, score.py:129 | A decision counts only if T + hold ≤ 00:00 of the period's last day, so the periods share no trade. Years are by decision date. | OK | None |
| C12 | score.py:71–74, 147–150 | Merged rolls waive fee / 2 + slip / 2 on each side, approximately. | Reported only, as registered | None |
| C13 | universe.py:22–37 | 26 symbols absent from exchangeInfo are classed by name only. | Checked: all crypto (check 3) | None |
| C14 | universe.json | A symbol Vision removed entirely can't be seen; the "no survivorship filter" claim rests on Vision keeping all files. | Info, can't be checked from Vision | None |
| C15 | score.py:168–194 | Checks 1–4 and 6 decide; the drawdown is reported. A NaN interval never passes. The gates read as amended: pass bar agreed, drawdown not scored and reported at 20%. | OK | None |
| C16 | tables.py:34–39, 85–103 | `checks()` takes its columns from the first variant, so none if that variant had 0 test trades. `by_move()` and `sensitivity()` raise StopIteration if no variant has trades. | Cosmetic | Mentioned to the movers session |
| C17 | data.py:152 | Funding times are rounded to the nearest minute, so a calc_time 30 s past would move out of a time exit's window. | Checked: none in the data (check 3) | None |
| C18 | data.py `load`, `_load_symbol`; download refusal by name | Found at 21:30 UTC, after the download ended. A universe symbol with no files is dropped silently; qa only counts `symbols_requested` against `symbols_with_files`. The downloader refuses non-ASCII file names, so the 72 files of 5 Chinese-named TRADING symbols (months 2025-10..2026-10) were never fetched. As it stood, the test would run on 671 of the 676 registered symbols with nothing to flag it. | Real for the test run; train unaffected | To the movers session, which was already fetching the 72 files. Suggested guard: `run_test` refuses while a universe symbol with plan files in the test months has no file on disk, or while `movers_manifest.json` lists failures. |

## Claude's list: rolling S2

| # | Where | Finding | Verdict | Action |
|---|---|---|---|---|
| R1 | s2roll.py `score_roll` timeline | `p.log` stamps s2roll lines in whole seconds; `signal_ms` is in ms. A tick at S.002 can open a trade under yesterday's trigger before the watcher applies today's at S.700. The line parses as S.000 ≤ signal, so the trade counts under today's decision; `in_version` says skip it. Scratch run: counted 1, skipped 0. | Real, low: needs a signal in the one second a day when a staying coin's trigger changes | Sent to the S2-pool session. Its fix in the working tree: a trigger or leave line counts from the end of its second (+999 ms). |
| R2 | s2roll.py `write_decision`, `Supervisor.due` | The decision is appended to `membership.jsonl` and then `current.json` is replaced. On Windows the replace fails with WinError 5 while any handle has `current.json` open, and the 20 watchers read it every 30 s (checked on this PC). `step()` logs "retrying in 5 min", but `due()` sees today's id in `membership.jsonl` and never retries. Scratch run with one failing replace: `current.json` stayed on yesterday's decision, the new member never started, and every trade that day would be skipped as stale. | Real, medium robustness. A hit is unlikely on a given day, and one hit loses a pool-day. No wrong pass. Linux is not affected. | Sent. Fix in the working tree: `write_current` retries for about 5 s, and `step()` rewrites `current.json` whenever its id differs from the last logged decision. |
| R3 | s2roll.py `score_roll` `decs`, `by_id` | A run registered while an earlier decision is in force (a confirmation run, a re-registration) goes void at its next re-rank. Its processes log that decision's id, and `by_id` holds only decisions made inside the window. Scratch run: "void, AUSDT applied a trigger its decision doesn't give". | Real, latent: not R5, whose first decision (17:08) came after its registration (17:00:48) | Sent. Fix in the working tree: the last earlier decision of the same rule version is in force from the run's start. |
| R4 | s2roll.py `Supervisor.step` | `effective_ms` was the time the step began, before the re-rank (about a minute before the append). | Conservative: only more trades skipped | Already changed by the S2-pool session. The live supervisor keeps the old stamp until it restarts. |
| R5 | paper.py via s2roll | If a coin's market stops while it holds a trade (a delisting), no quote ever closes it: the row is never written, and the process never exits. | Info, rare | None |
| R6 | paper.py via s2roll | A crash loses an open trade, since positions live in memory. A coin that left isn't restarted. | Info, inherited from paper.py | None |
| R7 | s2roll.py `Supervisor.step` | The cap of 5 per hour counts starts, the first one included, but the log said "stopped 5 times". | Wording | Changed in the working tree to "was started 5 times". |
| R8 | s2roll.py `_spawn` | The two log handles opened per start were never closed in the supervisor. | Info, bounded | Closed in the working tree. |
| R9 | s2roll.py `score_rolls` | A later pool run with the same rules, a fixed pool included, ends R5's window. | Design, consistent with how R4 ended | None |
| R10 | s2roll.py `supervise` | Only start-live.ps1's PID file stops a second supervisor. Two would write two decisions with one id; the watchers keep the first and `by_id` the last, so different triggers would void the test. | Info | The working tree adds `supervisor.lock`. |

Checked and fine:
- Membership:
  - The walk down the 7-day volume ranking uses the 0.5% / 0.4% floors, and ranks count eligible coins only (enter
    at rank 20, leave below 25).
  - Daily klines cover complete days only (`endTime` = D − 1 ms, then filtered to [D − 7 d, D)), and a coin needs
    all 7 days.
- Triggers:
  - Trigger = round(1e6 × share, −3), at least 5,000.
  - Open interest comes from rows D−7..D−1, with at least 5 days common with BTC.
- Scoring:
  - The per-coin cap of 76 applies to counted trades in signal order.
  - A coin that leaves finishes by S2's exits, and that trade counts (its signal came under the earlier decision).
- Processes:
  - `due()` re-ranks at 00:05 UTC, keyed by the decision id.
  - The per-coin lock is taken by the child before anything is logged, and the supervisor probes it before a start.

## The local model's list (24 findings)

Gemma 4 12B through the owner's `local-review` tool.
- Settings: one broad pass with the lookahead checklist and a brief for these two pieces, run twice and merged.
- Time: 85 s.
- Output: 35 raw findings, 11 duplicates dropped by the script.
- Its server ran at BelowNormal and stopped at the end.

None changes anything. Two are real crashes on inputs nothing passes; the rest are refuted:

| # | Where | Claim | Verdict |
|---|---|---|---|
| 1 | engine.py:48 | `QV[-24:]` takes the panel's last 24 rows | Refuted: `QV` is the local slice `p.QV[T-168:T]` (line 44), so these are rows T−24..T−1 (check 1). |
| 2–5 | engine.py:99, 102, 109, 112 | Stop, gap and time exits use prices after T, which is lookahead | Refuted: those are the trade's own exit prices, read bar by bar after the entry, as registered. These are C5's and C6's lines, for a wrong reason. |
| 6 | score.py:149 | `nxt_cost[...]` raises KeyError | Refuted: a roll needs (j, d, T + hold) in `nxt`, which is built from the same rows as `nxt_cost`. |
| 7–9 | universe.py:56–58 | `m` may not be a dict; `min()` on an empty `km` or `fm` | Refuted: exchangeInfo entries are dicts; `if not km: continue` (line 52) and `if fm else None` guard the rest. |
| 10 | paper_loop.py:287 | With no matching start, trades of an earlier run may count | Refuted: line 288 keeps no trade when `first_ok` is None (as in the first double check). |
| 11 | s2roll.py:172 | `churn` misaligns days | Refuted: the fetch covers 7 days before the first replayed day; `rank_day` uses the 7 days before each day. `churn` is a preview only. |
| 12 | s2roll.py:172 | SyntaxError | Refuted: the module imports and its tests run. |
| 13 | data.py:166 | `end_ms` may be off | Refuted: last_day is a date, so `end_ms` is 23:59:59.999 (check 2). |
| 14 | data.py:195 | `max()` of an empty array if no symbol has a traded bar | Real only for that degenerate input (a QA line); not with the registered universe. No fix needed. |
| 15 | engine.py:50 | The denominator is shifted by one | Refuted: intended. Each bar's close over the previous bar's close (check 1). |
| 16 | engine.py:102 | `T + k` past the panel end | Refuted: k < hold and T + hold < p.n for every decision (`decision_hours`). |
| 17 | engine.py:112 | `fin` empty | Refuted: the entry bar exists (line 90), so `fin` holds at least row T. |
| 18 | engine.py:141 | Bar-close times off by one | Refuted: bar h closes at its start + 1 h. This feeds only the drawdown, which is reported, not scored. |
| 19 | paper_loop.py:281 | `< end_ms` drops a start exactly at the end | Refuted: a half-open window, so that start belongs to the later run. |
| 20 | s2roll.py:131 | `fetch_daily` is off by one day | Refuted: n = 7, `endTime` = D − 1 ms, rows filtered to [D − 7 d, D). |
| 21 | s2roll.py:180 | ZeroDivisionError with `days=0` | Real for `churn(days=0)` only; the one caller uses 30. No fix needed. |
| 22 | s2roll.py:557 | Only the first process is considered | Refuted: `bisect_right` picks the latest process start at or before the signal. R1's area, wrong reason. |
| 23 | s2roll.py:558 | A trade with no process start before it is skipped | Refuted as a bug: intended. Such a trade can't come from this run's processes. |
| 24 | data.py:186 | `log` of a non-positive price | Refuted: a QA count only, and prices are positive. |

## Comparison

- Found by both: nothing confirmed. Local #22 and #23 sit on R1's lines, and #2–5 on C5's and C6's, all with wrong
  reasons.
- Found only by Claude: R1, R2 and R3, the movers safeguards C3 and C4, and the cosmetic C16. R1 needs knowing that
  `p.log` writes whole seconds (live_common.py, outside the files read). R2 needs a Windows file-sharing fact,
  checked by a run.
- Found only by the local model: nothing that matters. #14 and #21 are crashes on inputs nothing passes.
- Found by neither read: C18 came from the download's failure count after both reads. Neither the Claude read nor
  the local model caught that the loader drops a registered symbol without a word.

## Where each fix went

- Movers: C3, C4 and C16 went to the top-movers session as optional safeguards; the test scoring
  doesn't wait for them. That session committed all three in 56ad091. I read the diff:
  - `run_test` refuses while a watched file is uncommitted (`load.py` and `results_train.json` now watched).
  - It compares its train re-score with `results_train.json` (trades, mean net, mean twin) and logs "aborted"
    before the test period is scored if they differ.
  - The tables handle variants with no trades.
- Movers, full-universe train rerun (21:35 UTC): "match" went to the movers session and to the main session, which
  had made the test scoring wait for it. C18 and its guard went with it.
- Rolling S2: R1, R2, R3 and the info items went to the S2-pool session.
  - At 18:40 UTC its fixes for R1, R2, R3, R7, R8 and R10 were in the working tree with tests, not yet committed.
    They pass check 6.
  - The owner asked for the fixes (about 18:36 UTC). That went to the S2-pool session as: commit the fixes and restart
    the supervisor before the first live re-rank at 00:05 UTC 29 Nov.
  - Restarting only the supervisor PID should be enough: the coin processes keep their locks and unchanged watcher
    code, so no open trade is lost.
  - R1 and R3 only change scoring and apply at the next `paper-summary`.
  - R5 wasn't stopped here.
  - Committed by that session in 3828919, which also does two more things:
    - A log line for a logged but unreplaced decision.
    - The decision time is taken after the re-rank. A real re-rank had started 223 s before its decision was
      written. R5's first decision is stamped about 8 min early, before any coin process existed.
  - R5 went live with the fixes at 18:42:18 UTC with no trade open. The supervisor was restarted alone at 18:41:50
    and logged "already runs" for the coins. Then the whole tree was restarted: 20 coin starts, the same version
    (rule f0567d116585, paper.py cab836c9e673).
  - Checked at HEAD (9e73cb2): the three reproductions and the hard R2 case give the fixed results.

## Not covered

- The movers check covers the train period only. It ran first on the 161 symbols downloaded by 18:20 UTC, then on
  all 671 downloaded symbols (all 386 with train bars). The 5 Chinese-named symbols have no train bars and weren't
  downloaded. The verdict function was read, not re-implemented, and the test-period path in `run_test` was read,
  not run. Whether the movers session's fetch of the 72 files and any guard for C18 work wasn't checked here.
- The S2-pool session's fixes were checked in its working tree (check 6) and again at HEAD after its commit. The
  live restart was checked only in `supervisor.log`. The first real re-rank (00:05 UTC 29 Nov) hadn't happened yet.
- `paper.py` and `s2pool.judge` were read only where the rolling pool uses them. `scripts/start-live.ps1` and
  `stop-live.ps1` were read only for their guard against a second process.
- The R2 risk on this PC wasn't measured under the real load, only shown to happen.
- One local model, one run of two repeats. A clean local run is no proof.

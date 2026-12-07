# Double check: trend + ML backtest (trendml), before the one test scoring, 28 Nov 2026

The project's double check on critical code, done by AI models, before `lmap.trendml test` runs:
1. A sceptical Claude read, written down here before the local model ran (its first run started at about 23:24 UTC).
   Correction, 28 Nov 2026 after the test scoring: this line first said "at about 23:35 UTC", which was wrong. The
   doc was committed at 23:26:42 UTC (953abf4), before the test run started at 23:29:11 UTC.
2. The local model (`local-review`, Gemma 4 12B) reading the same files without this list.
3. Both lists compared, every finding checked against the code; only real findings are fixed, before the test.

No test-period file or number was read for this check: everything below ran on the train period (data loaded
through 2023-12-31) or on synthetic data.

## Scope and version

- **Files:** `src/lmap/trendml/data.py`, `ml.py`, `gbt.py`, `book.py`, `__main__.py`, read against
  `trendml/preregistration.toml` (6c4e3b0) and its owner's-yes amendment. The loader `lmap.movers.data.load` was
  double-checked in [double-check-2026-11-28.md](double-check-2026-11-28.md) and is used unchanged.
- **Code version:** HEAD ca07515 (trendml code last changed in 09c8491). Train results 984ccaf, validation ca07515.

## Checks beyond reading

Scratch script only (nothing written to the project).
1. **Independent rebuild on train.**
   - Method: `load("2023-12-31")`, then every value is rebuilt by timestamp lookups on the raw 1h rows in plain
     Python loops, with no rolling sums and no reshaping:
     - the daily close as the last existing bar in [t − 24 h, t);
     - day volumes, the 28-day median, the 91-day history rule, the stable band and the top-50 ranking;
     - all 15 features, with funding summed over settlements in (t − 7 d, t];
     - the label: the 01:00 open, the open 7 days later or the last close before a missing bar, and funding over
       (entry, exit] priced at the bar holding each settlement.
   - Result, universe and features: 60 random train decision days, 3,000 (day, coin) rows. The universe is
     identical on every day, all 15 features agree within 1e-9 and every label is identical.
   - Result, books: TREND_LS and TREND_LF over all 151 train weeks, rebuilt with per-coin dicts (targets, drifted
     carry, costs on traded notional, gap exits, the closing cost). The weekly net agrees with `run_book` within
     3.7e-16, and the mean is 31.2968 / 32.0241 bp a week in both.
2. **Real-data no-lookahead check** (in the train run): a second load cut at 2022-12-31 gives identical universes,
   unit returns, ML rows, features, labels, baseline books and ML predictions for every day up to the cut.
3. **Re-score match:** the validation run's re-score of train on the longer load equals `results_train.json`.
4. **Tests:** `tests/test_trendml.py`, 18 synthetic tests (no lookahead on truncated data, funding sign, gap exits,
   costs and carry, both twins, a planted trend, the GBT, purge and walk-forward, the verdict, the refusals, and
   train → validate → test end to end).
   - Correction, after the test scoring: these last passed before amendment 1 (8373388) and weren't rerun before
     this doc was committed.
   - At 953abf4, 2 of them failed: the refusals test and the end-to-end test. Both add `pass_bar_agreed = true` to a
     copy of the pre-registration, which already had it, so the copy had a duplicate TOML key.
   - It was a fault in the tests, not in `src/`. They were fixed after the scoring, and all 242 project tests pass.

## Claude's list

| # | Where | Finding | Verdict | Action |
|---|---|---|---|---|
| T1 | data.py `build`, `_last_finite` | `Cb[m]` is the last finite close of the 24 rows of day m − 1 (reshape to days × 24); `Qb[m]` is that day's volume. | OK, no lookahead (check 1) | None |
| T2 | data.py `_roll` | Cumulative sums run over all rows, but a window value at row t is `cs[t+1] − cs[t+1−w]`, built from rows ≤ t only, so later rows can't change it. | OK (checks 1, 2) | None |
| T3 | data.py `_funding_sums`, features `fund7`, `fund1` | The window is (t − 7 d, t], so the settlement at exactly 00:00 of the decision day counts. That matches the registration. The rate is settled at the decision instant and known well before the 01:00 fill. The label's window starts after 01:00, so the two share no settlement. | As registered; no label leak | Named in the report |
| T4 | data.py `unit_returns` | Entry is the open of row d × 24 + 1 and exit the open of row (d + 7) × 24 + 1. A gap exit takes the last finite close in [entry, exit), with funding up to that bar's end. A settlement exactly at 01:00 belongs to the week that ends there. | OK (check 1) | None |
| T5 | data.py `ml_table` | Features come only from boundary rows ≤ m and from medians over U(m) of the same day. The label is only `PR + GF` of day m, scaled by σ at m, and it never reaches a feature, the universe or a filter. | OK (check 1) | None |
| T6 | ml.py `fit_mask`, `walk_forward` | A fit uses day + 8 ≤ cutoff, so the label window (ending at day + 7, 01:00) closes before the cutoff. Bin edges and `fit_pred_sd` come from the fit rows only, and predictions are written only for [cutoff, next cutoff). | OK (tests, check 2) | None |
| T7 | ml.py `correlation` | Rows are capped at day ≤ period end − 7, so a validation or test re-run sees the same rows whatever the load length. | OK (check 3) | None |
| T8 | book.py `run_book` | `OK[m]` is whether the 01:00 entry bar exists, known at the fill; a missing one gives no position (registered: skipped, not replaced). `GAP` only enters P&L and costs. | OK | None |
| T9 | book.py, random-time twin | `gbar` is each coin's mean unit return over the whole period, which is future data by design: it is the control the registration describes, not a rule. | As registered | None |
| T10 | data.py `decision_days` | m + 7 ≤ the period's last day, and m ≤ D − 8, so every exit (day m + 7, 01:00) lies inside the period and the loaded data. | OK (tests) | None |
| T11 | __main__.py `run_test` | It refuses without the agreed bar, on a dirty tree (code, loader, pre-registration, universe and both result files), on missing plan files or download failures. It re-scores train (baseline and the chosen ML setting's walk-forward) and validation (baseline, all 4 correlations and books, the choice). It aborts and logs before the test period is scored if anything differs. The movers double check's C3, C4 and C18 guards are all in. | OK (end-to-end test) | None |
| T12 | ml.py `choose`, validation | The rule and the tie order are as registered. Not a bug, but the report should say it: only the chosen setting beats TREND_LF in 2024 (the other three made 32–41 against 40.9), so the LF gate passed partly by selection among 4. | Disclosure | Named in the report |
| T13 | __main__.py test, cutoff 2026-01-01 | The 2026 model trains on 2025 labels, as registered (a bot refitting each January would do the same). The purge keeps every label window closed before 1 Jan 2026. | As registered, not lookahead | None |
| T14 | book.py LF ML signal | `pred` includes the fit's base (the mean label), so a positive training mean makes an LF book long more often. `clip(pred / sd_fit, 0, 1)` is the registered rule. | As registered | Named in the report |
| T15 | data.py `liq` | A day with no bars counts 0 in the 28-day median, as registered. For a new listing that is conservative, and the 80-of-91 history rule binds first. | OK | None |

Verdict of the Claude read: no lookahead, label leak, refit leak or cost / funding sign error found. Nothing in
the list needs a code change before the test.

## The local model's list (12 findings)

Gemma 4 12B through the owner's `local-review` tool, from 23:22 UTC.
- Settings: one broad pass with `checklist-lookahead.md` and a trendml brief (`briefs\btc-liquidation-map-trendml.md`
  in the tool's folder, timing conventions only, no claim that the code is right). `--focus` on the 5 files, run
  twice and merged with `merge_runs.py`.
- Time: about 44 s a run. Raw output: 13 and 17 findings, merged to 12.
- Runs: `runs\btc-trendml-lookahead-20261128-a`, `-b`, merged `runs\btc-trendml-lookahead-20261128`.

None is real; nothing changes:

| # | Where | Claim | Verdict |
|---|---|---|---|
| G1 | __main__.py:181–184 | The no-lookahead check runs `walk_forward` on the full load, which could see data past the cut | Refuted: that is the check itself. Both fits use the same rows (day + 8 ≤ the cut year's 1 Jan), and only days before `st_cut.D` are compared. |
| G2 | book.py:123–124 | The equity curve marks positions with closes from inside the week, which is lookahead | Refuted: these are mark-to-market values of a position already held, used only for the reported drawdown, never for a decision. |
| G3 | data.py:104 | `hi` and `min(hi, D − 8)` may drop the last valid decision day | Refuted: the last valid m satisfies both m + 7 ≤ the last day and (m + 7) × 24 + 1 < n, which give the same bound when the panel ends on the period's last day (`test_decision_days_rule`). |
| G4 | data.py:127 | `k = −1` indexes `fin[0]`, a bar from the wrong time | Refuted: `last` is used only where `gap & ok`. With the entry bar present, `fin` holds h0 < h1, so k ≥ 0 (as in the movers check, #17). |
| G5 | data.py:138 | `kk = −1` for a settlement before the first bar | Refuted: handled by `np.where(kk >= 0, …, nan)`, then `v = 0`. Such a settlement can't fall inside a hold, which starts at an existing bar. |
| G6 | data.py:180 | The lags shift by one too many, or use the current day | Refuted: `Cb[m]` is the close of day m − 1, the latest known at 00:00 of day m. `X[L][m]` is the log change from m − L to m, as registered (check 1). |
| G7 | data.py:198 | The liquidity median includes `Qb[m]` | Refuted: `Qb[m]` is day m − 1's volume, known at 00:00 of day m (check 1). |
| G8 | data.py:206–207 | `bounds` reaches boundary D, past the panel | Partly right about row D: its 00:00 settlement isn't loaded. Refuted as a bug: row D is never a decision (`decision_days` caps m at D − 8, `ml_table` stops at D − 1). This is the case the synthetic no-lookahead test first tripped on, in the test, not in the code. |
| G9–G10 | gbt.py:117–121 | `feat += [-1, -1]` on a numpy array raises TypeError | Refuted: inside `_grow` these are Python lists, turned into arrays only at the end; the GBT tests run them. |
| G11 | ml.py:43–44 | `SD` may be set for days another fit covers, or rows may repeat | Refuted: the segments are disjoint calendar years, and U(m) has unique columns, so (day, coin) rows can't repeat. |
| G12 | data.py:145 | Negative indices in `cv[b] − cv[a]` | Refuted: `searchsorted` returns 0 .. len(ft), and `cv` has len(ft) + 1 entries. |

## Comparison and verdict

- The two lists share no real finding. The local model's 12 are all refuted. Two touch lines that are on my list
  for other reasons: G8 is T3's funding window, and G2 is the reported drawdown.
- My list has no finding that needs a code change. T3 (the 00:00 settlement counts in the funding features),
  T12 (the LF gate passed only for the chosen setting) and T14 (the LF ML book's long bias from the fit's base)
  go into the report as disclosures.
- **Verdict: no lookahead, label leak, refit leak or sign error found. The one test scoring can go ahead on
  8373388's code (trendml code last changed in 09c8491).**

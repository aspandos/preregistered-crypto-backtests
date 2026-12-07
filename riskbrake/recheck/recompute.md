# Risk brake: independent recheck of the paper book, the levels and the reported reads

**Result: everything recomputed matches the committed results to rounding. No bug was found in the book, the
levels or the statistics.** Across train and seen, for VOL, ALL, EARNED, ALWAYS_IN and HOLD:
- the largest relative NAV difference is 1.1e-15 on the weekly NAV and 0 on the daily NAV;
- every daily level of the three versions is equal: 1,211 train days and 658 seen days each;
- EARNED's refits are equal: the same family earned its place in each year (spot in 2024, none in any other year),
  and every candidate has the same window and both halves' returns and drawdowns with difference 0;
- the TWIN (1,000 draws), both bootstrap intervals, the verdicts, the extra-data reads, the six sensitivities, the
  per-coin halves, the episodes and the 06:00, 12:00 and 18:00 decision hours match with a relative difference of
  at most 2.5e-16.

On train, ALWAYS_IN's +18.95% a year against HOLD's +9.05% comes almost entirely from the stop, and mostly from one
week: both coins were stopped out on 13 Jun 2022 and bought back on 20 Jun 2022 about 22 to 24% lower. A stop takes
only the stopped coin out, for 7 days.

Run 3 Dec 2026 (UTC) with `.venv\Scripts\python.exe -I -X utf8` at BelowNormal:
- `riskbrake\recheck\recompute.py`: the book and the reads around it, 19:18:14 UTC, 98 s;
- `riskbrake\recheck\levels.py`: readings to levels, the refits and the decision hours, 19:12:31 UTC, 16 s;
- `riskbrake\recheck\extra_checks.py`: synthetic fill fallbacks, and the inputs against raw files, 19:16:01 UTC, 6 s.

The results checked are `riskbrake/results_train.json` (code 268d95c) and `riskbrake/results_seen.json` (code
53d0ab5). Full numbers: `recompute.json`, `levels.json` and `extra_checks.json` in this folder. Paper only; nothing
here is advice to buy, sell or hold anything.

## 1. The book recomputed

`recompute.py` rebuilds the book from `riskbrake/preregistration.toml` ([riskbrake.trading], [riskbrake.loss_limits],
[riskbrake.costs], [riskbrake.scoring], amendment 2). It doesn't import `lmap.riskbrake.book`, `pipeline`, `run` or
`readings`.

The rules it applies:
- half the book per coin and the 10% band;
- an exit to zero always executed, sells before buys, and a buy cut to the cash left;
- the stop at 0.75 × the average fill price on the last spot close before the decision, and the stopped coin out on
  that day and the 6 after;
- the final sale at the last exit fill, and marks at every fill and every spot 1h close.

Costs are the spot fee of 0.10% plus the half-spread and walk of `lmap.costs.book.cost()`, taken at the fill bar's
open time and the traded size. Where `cost()` returns nothing, the cost is the fee plus 2 bp. Before 2023 it is a
flat 0.12%.

| Period | Book | Weekly NAV, largest rel. diff | Daily NAV, largest rel. diff (days) | End NAV, rel. diff | Fills per coin | Stops | Turnover, cost by kind |
|---|---|---|---|---|---|---|---|
| train (173 weeks, 6 Sep 2021 .. 30 Dec 2024) | VOL | 6.5e-16 | 0 (1,212) | 0 | equal (52 / 54) | equal (6, same dates, prices, days out) | equal |
| | ALL | 4.1e-16 | 0 (1,212) | 0 | equal | equal (4) | equal |
| | EARNED | 7.3e-16 | 0 (1,212) | 0 | equal | equal (6) | equal |
| | ALWAYS_IN | not stored | 0 (1,212) | 0 | equal (8 / 10) | equal (5) | equal |
| | HOLD | 1.1e-15 | 0 (1,212) | 0 | equal (1 / 1) | 0 | equal |
| seen (94 weeks, 6 Jan 2025 .. 26 Oct 2026) | VOL | 6.1e-16 | 0 (659) | 0 | equal (32 / 36) | equal (4) | equal |
| | ALL | 1.1e-15 | 0 (659) | 0 | equal | equal (2) | equal |
| | EARNED | 6.1e-16 | 0 (659) | 0 | equal | equal (4) | equal |
| | ALWAYS_IN | not stored | 0 (659) | 0 | equal (5 / 7) | equal (3) | equal |
| | HOLD | 8.5e-16 | 0 (659) | 0 | equal | 0 | equal |

The weekly differences come only from rebuilding the committed NAV as 10,000 × the product of (1 + weekly return).
Max drawdown and CAGR differ by exactly 0. HOLD's weekly returns are stored as `hold_R` and were compared too (a
correction: the first version of this note said they weren't stored).

**What the results files don't hold.** The files don't keep the fill list (dates, prices, sizes, cost per fill),
the per-coin levels, ALWAYS_IN's weekly returns or ALWAYS_IN's stop list. So:
- The fills were rebuilt from the spot prices and the cost model. They were compared on what the files keep: fill
  counts per coin, turnover, cost a year by kind (flat, fitted, measured, floor), and for the three versions the stop
  list with dates, average price, trigger close and days out.
- "Costs per fill as stored" could only be checked through those stored totals. `cost()` was called directly here,
  where the engine composes it from its parts, and the totals match exactly.
- ALWAYS_IN was checked on the daily NAV, the end NAV, max drawdown, fill counts and stop counts.

## 2. Why ALWAYS_IN made +19.0% a year on train against HOLD's +9.0%

ALWAYS_IN is the book held at the full level every day, so only the stop and the band act. Each one was switched on
and off, on the train weeks:

| Book | CAGR after costs | CAGR before costs | Max drawdown | Fills | Stops |
|---|---|---|---|---|---|
| HOLD (buy once, never trade) | +9.05% | +9.11% | 77.5% | 2 | 0 |
| Level 1, no stop, no band (equals HOLD: daily NAV difference 0) | +9.05% | +9.11% | 77.5% | 2 | 0 |
| Level 1, band only | +8.34% | +8.41% | 77.5% | 6 | 0 |
| Level 1, stop only | +17.43% | +17.71% | 69.1% | 12 | 5 |
| ALWAYS_IN (stop and band) | +18.95% | +19.28% | 68.5% | 18 | 5 |

How the 9.9-point gap splits:
- **Stop:** +8.4 points on its own.
- **Band:** −0.7 points on its own. On the stop's path it adds +1.5 points, mostly from the 6 Sep 2022 reset, which
  sold ETH at 1,662 and bought BTC at 20,100.
- **Costs:** ALWAYS_IN pays 0.26% of NAV a year against HOLD's 0.07%. Before costs the gap is 10.2 points, so costs
  take 0.3 points off it.

The stop exits and re-entries of ALWAYS_IN on train. The last column is the exit's USDT times the price change to the
re-entry, before costs, so it is an approximation.

| Coin | Stop decision (00:00 UTC) | Average fill price | Trigger close | Exit fill (01:00) | Re-entry fill | Re-entry price | Re-entry vs exit | About USDT against holding through |
|---|---|---|---|---|---|---|---|---|
| ETH | 2021-09-22 | 3,930.50 | 2,765.90 | 2,774.93 | 2021-09-29 | 2,844.81 | +2.5% | −89 |
| BTC | 2022-01-22 | 51,741.28 | 36,445.31 | 36,487.96 | 2022-01-29 | 37,788.27 | +3.6% | −126 |
| ETH | 2022-05-12 | 2,844.81 | 2,084.99 | 2,152.25 | 2022-05-19 | 1,932.01 | −10.2% | +272 |
| BTC | 2022-06-13 | 37,788.27 | 26,574.53 | 26,307.16 | 2022-06-20 | 20,060.40 | −23.7% | +553 |
| ETH | 2022-06-13 | 1,932.01 | 1,434.84 | 1,387.31 | 2022-06-20 | 1,087.95 | −21.6% | +417 |

The NAV of ALWAYS_IN over HOLD was 1.021 at the 13 Jun 2022 fill and 1.322 at the 20 Jun 2022 fill. It ended at
1.334. So one week made nearly the whole train gap: both coins were out while the market fell about 23%. Two of the
five trips lost a little, because the price was higher at re-entry. Each re-entry resets the average price, so in
the 2022 fall the stop fired again and again (January, May, June). The gain follows from the rules and the prices.
The trigger closes are the last closes before each decision, and the fills are the next hour's opens, both checked
against the raw files. It rests on one crash week, so it is not a stable edge.

On seen, ALWAYS_IN made −11.86% a year against HOLD's −16.13%. The band alone gave +2.4 points, the stop alone +0.2,
and both together +4.3. ALWAYS_IN's three stops there: ETH 2025-02-07 (re-entry −0.5%), ETH 2025-03-11 (+6.0%) and BTC
2026-02-02 (−9.2%).

From the committed numbers: on train, ALWAYS_IN (no brake, only the stop and the band) did better than all three
brakes (VOL −4.64%, ALL −1.77%, EARNED −3.42% a year). That is a train read, not evidence.

## 3. A stop takes only the stopped coin out, for 7 days

This was checked on every stop of every book: 21 on train (VOL 6, ALL 4, EARNED 6, ALWAYS_IN 5) and 13 on seen
(4, 2, 4, 3). In each case:
- the stopped coin's level was 0 on the stop day and the 6 days after;
- on the 8th day it was back at the book's level;
- the other coin's level was the book's level on all those days, except on days of its own stop.

Each coin also stopped on its own in two places, each on its own 75% line:
- **10 and 12 May 2022 (VOL, EARNED):** BTC first, then ETH two days later.
- **13 Jun 2022 (ALWAYS_IN):** both coins on the same day. BTC closed at 26,574.53, under 0.75 × 37,788.27 =
  28,341.20. ETH closed at 1,434.84, under 0.75 × 1,932.01 = 1,449.01.

Every fill of the other coin inside a stop window came from a change in the book's level or from the band, never from
the stop. The recomputed book applies the stop per coin, as [riskbrake.loss_limits] and amendment 2 say. It matches
the engine's NAV, fills per coin and stops exactly, so the engine does the same.

## 4. Readings, ranks, scores and levels recomputed

`levels.py` computes the eight readings from the data grids, written from [riskbrake.readings]:
- vol from the squared 1m returns;
- oi, crowd and sell from the metrics snapshots;
- thin from the bookDepth tables, with its own d1 from `read_month` and `side_ok`;
- froth from the premium index;
- gap and xgap from mark, spot and index.

From them it computes the ranks, the book and family ranks, the in-score test, each version's score, q80 and q95,
the raw level with its carry, and the 7-day applied level. It imports nothing from `lmap.riskbrake.readings`,
`book`, `pipeline` or `run`.

| Period | VOL days equal | ALL days equal | EARNED days equal | Carried days | Families in the score (days) | Shares at full, half, cash |
|---|---|---|---|---|---|---|
| train | 1,211 of 1,211 | 1,211 of 1,211 | 1,211 of 1,211 | equal (0) | equal for all 3 versions and 5 families | equal (rel. diff 0) |
| seen | 658 of 658 | 658 of 658 | 658 of 658 | equal (0) | equal | equal |

The reading stats are equal too: valid days per reading and coin, book-rank days, family days and in-score days.
The shares of days above 0.80 differ by 0. The rank correlations between families are Spearman correlations of the
family ranks, equal to 3.3e-16. VOL's first applied level is 5 Sep 2021, so 6 Sep 2021 is the first Monday with a
level, as the train period says. The thin reading's d1 equals the loader's at all 34,574 BTC and 34,622 ETH table
points of train, and all 66,586 and 66,634 points of seen.

One mistake of mine on the way, which shows what the check is sensitive to. My first rank skipped days with less than
365 days of history before them. With that, VOL's first level moved from 5 Sep to 2 Nov 2021, and 57 of VOL's train
days differed (152 of EARNED's, whose 2024 refit then admitted nothing). The rule counts days before the data as not valid, so a rank exists once 300 valid values are there. Fixed
that way, every day matched.

## 5. EARNED's refits recomputed

Each 1 Jan refit, 2021 to 2026, was recomputed:
- each candidate's in-score days and window;
- the 730-day test;
- the two halves, cut at floor(n/2), with the pair {candles, f} and VOL each run as its own book from cash, sold at
  the next day's fill (the second half at 31 Dec 01:00), with no fill or mark at or after the refit.

Every number matches: 5 candidates with halves on train (premium and spot in 2024; futures, premium and spot in
2025) and 8 on seen (2024 to 2026). Their total returns and drawdowns differ by 0, the `first` and `sale` stamps are
equal, and so is each `better` and `earned`. Spot earned its place for 2024 and nothing else earned one, as
committed.

## 6. The reads around the book

All of these were recomputed from the recomputed books, per version and period, and compared with the committed
numbers.
- **TWIN:** the circular shifts come from seed 0, 1,000 draws. The twin's weekly returns differ by 0. Its mean
  weekly return, path CAGR, drawdown and CAGR spread (mean, 5th, 50th, 95th percentile) and the rule's place in it
  differ by 0.
- **Bootstraps:** check 1 (weekly log return) and check 4 (rule minus twin) use moving blocks of 13 weeks, 10,000
  reps, seed 0, at 98.33%. Their mean, interval, SE, MDE80 and the CAGR interval differ by at most 1.9e-16. The
  extra-data interval (97.5%, against VOL) differs by 0.
- **Verdicts:** all six are "fail", as committed. The extra-data reads are equal: train ALL "can't tell", train
  EARNED "no sign", seen ALL "no sign", seen EARNED "no dataset earned a place".
- **Sensitivities:** costs × 2 and × 0, the flat 0.12%, half-spread × 1.7 and × 2.5, and cash at 4% a year. CAGR,
  max drawdown, Calmar and cost a year differ by at most 2.5e-16.
- **Per-coin halves:** each coin as a one-coin book with band 0.20, against holding it. They differ by 0, with equal
  stop counts.
- **Episodes:** the counts (train 16, 14, 15; seen 12, 9, 12), bounds and minimum levels are equal. Each episode's
  value and USDT per coin differ by 0.

## 7. The 06:00, 12:00 and 18:00 decision hours

For each hour the readings were rebuilt with days starting at that hour. The ranks, levels and the refits (still at
1 Jan 00:00) were rebuilt too, and each version and HOLD was traded with fills an hour later on the same weeks (173
train, 94 seen). CAGR, max drawdown and Calmar differ by 0 for all 24 books.

One thing this shows, already in the committed numbers: EARNED's choice depends on the hour. At 00:00 and 06:00, spot
earns its place for 2024. At 12:00 and 18:00 nothing earns a place for 2024, and futures earns one for 2025. On seen
at 18:00 that makes EARNED −19.3% a year with a 62.4% drawdown, against VOL's −12.1% and 58.2%. The earning test
flips on a 6-hour shift of the clock.

## 8. Edge cases and inputs

**Fill fallbacks, on synthetic prices.** Neither real period had a missing fill bar, so the fallback rules never ran
on real data. `extra_checks.py` builds 200 days of synthetic hourly bars for two coins, all before 2023 so every fill
costs the flat 0.12%. It has a crash in each coin and planted gaps:
- 4 coin-days with no bar in the 24-hour window, so no fill and the holding kept;
- 8 coin-days whose fill bar is 2 to 24 hours late, including the final sale (5 of them carry a fill in the main
  case);
- a missing bar at a stop check;
- three days without one coin.

It trades seven cases with this folder's book and with the engine's `lmap.riskbrake.book`: the book, cash at 4%,
costs × 2, each coin alone, ALWAYS_IN (6 stops) and HOLD. In all seven, every fill (day, coin, side, size, price),
every stop, the NAV at every fill and every hourly mark are equal (difference 0). The engine counts the same 4
no-fill days.

**Inputs against the raw files.** Raw zips were read in memory with `lmap.load.read_zip_csv`, a reader apart from
the riskbrake loader.
- The spot grid against all raw monthly spot zips from Aug 2021 to Oct 2026: 46,024 bars with trades per coin, 0
  mismatches, the 1 zero-trade bar per coin missing as the rules say.
- 367 fill prices and 24 stop trigger closes against the raw rows: 0 mismatches, every trigger at or under 0.75 × the
  average price.
- A sample of the other grids: 1m perp klines for 7 months per coin (619,200 bars), premium, mark and index for 4
  months per coin (5,904 bars each), and metrics for 11 coin-days (9,504 values, of which 1,156 are empty or
  non-positive and dropped by the rule, as the loader does). 0 mismatches.
- The bookDepth cost table: 8 coin-days spread over 2023 to 2026, alternating BTC and ETH, re-reduced from the raw daily zips
  by the rules in `lmap.costs.book`'s docstring, written apart. All 384 half-hour points are equal in every level's
  median and count and in the measured, frozen and stuck counts.

How much the cost tables matter here: ALWAYS_IN's 16 fills from 2023 carry a half-spread plus walk of 0.02 bp on
average (at most 0.05 bp), against the 10 bp fee.

## How independent this is

- The checker (Claude Opus 5.5) had read the engine's `book.py` earlier in the same session, while preparing a
  different task. Amendment 2 records the engine's readings of points the rules leave open: the buy cut, how a coin
  with no fill bar is valued, and the stop as 7 days of 0. This recheck uses the same readings. So it shows that the
  engine does what the rules and amendment 2 say. It can't catch a reading that both share.
- `levels.py` and the reads in `recompute.py` were written from the rules text and import nothing from the engine's
  readings, book, pipeline or run. They aren't blind, though. Earlier in this session, while preparing the
  forward-run task, the checker read these:
  - `run.py` in full: the bootstrap, the twin summary and how the decision hours pick their weeks;
  - `pipeline.py` in full: the earning refits;
  - the first 120 lines of `readings.py`: the day aggregates of the readings.

  The rank, score and level code (`readings.py` from line 120 on) was not read. The first rank mistake in section 4
  shows that it wasn't copied. For the readings, the refits, the bootstraps and the decision hours, the recheck
  therefore shows that both read the rules the same way. A misreading the two share can't be ruled out.
- The data come from the engine's loader (`lmap.riskbrake.data.load`, its cached grids). The loader was checked
  against the raw files on all spot bars and on the sample in section 8.
- The bootstraps and the twin match bit for bit only because both use numpy's `default_rng(0)` the same way. A
  different but valid draw order would give slightly different intervals.
- The daily NAV is the last mark of each UTC day, with an hourly mark after a fill mark at the same instant. That is
  a reporting convention, not a rule.

## Not tested

- ALWAYS_IN's weekly returns: not stored. Its daily NAV was checked instead.
- The half-spread table (`data/derived/spread`, measured and fitted). It decides 0.02 bp a fill here, so no result
  can turn on it.
- The bookDepth table beyond the 8 sampled days, and the loader's 1m, metrics, premium, mark and index grids beyond
  the sampled months and days.
- Fill fallbacks with costs from 2023 on (the synthetic check uses the flat rate), and a fallback on the period's
  first fill.
- The report's charts and text (`riskbrake/report.md`) against these numbers. Neither the slow trend V1 column nor the
  ledger counts were rechecked.
- The forward run (`riskbrake/forward/`), which another session builds.

Derived from Binance Vision data; CC BY-NC-SA 4.0 with credit to Binance Vision.

# volbot3: pre-registration outline

**Status (29 Nov 2026, about 18:17 UTC):** the binding rules are now in `volbot3/preregistration.toml` (with the
owner's yes). Where this outline and that file differ, the file holds.

Written 29 Nov 2026 by a side session (Claude), before any volbot3 code, input or number existed. This is an outline
for the owner, not the pre-registration. The binding rules go in `volbot3/preregistration.toml`, written and committed
before any new file is read for a signal or a return. Paper only: no exchange account, no orders, and nothing here is
advice to trade anything.

## Where it starts: volbot's D_hold, because volbot2 found nothing better

volbot3 builds on volbot's D_hold (`volbot/report.md`), unchanged. No volbot2 version cleared its gate, so there is
nothing better to build on. volbot2 (`volbot2/report.md`) tried six cheaper ways to trade the same signal. Its gate
needed a net above zero in 2022–23 and in 2024, each; all six missed it. Net per trade, in bp of 1,000 USDT:

| Version | 2022–23 net | 2024 net | 2022–24 net − twin | Seen 2025 / Jan–Oct 2026 net |
|---|---:|---:|---:|---:|
| volbot2 mkt_taker (BTC+ETH, hour-mean signal) | −21.0 | −7.9 | −3.2 | +13.0 / −14.7 |
| volbot2 mkt_maker | −16.6 | −3.0 | −3.3 | +16.7 / −18.9 |
| volbot2 xs_strong (only when the move is ≥ 2× costs) | −9.6 | +19.2 | +20.0 | −13.1 / −10.5 |
| volbot2 xs_maker (D_hold's entries, post-only) | −6.6 | +8.9 | +13.3 | −6.4 / −12.8 |
| volbot2 xs_hold12 (12 h model and hold) | −6.3 | +25.4 | +24.5 | +9.7 / −13.9 |
| volbot2 xs_hold24 (24 h model and hold) | −8.7 | +35.4 | +27.4 | +12.3 / −23.2 |
| volbot D_hold itself | −10.4 | +3.8 | +13.7 | −10.4 / −20.1 |

What volbot2 taught:

- Maker entries cut costs from 19.0 to 11.5 bp a trade, but they lose about 3 bp of gross to adverse selection.
- The hour signal doesn't carry over to BTC and ETH.
- The long holds' edge is mostly the direction of the coin's day.
- Everything comes in bursts: up in 2024 and 2025, down in 2022–23 and Jan–Oct 2026. All 2024 net intervals span zero.

## Honest odds, before any number

- D_hold made 8–24 bp a trade before costs and paid about 19 bp. 10 bp of that is the taker fee, which nothing here
  changes.
- Even with no slippage at all, D_hold's 2022–23 net is about −1.8 bp (worked out from the report's slip_x0 rows). So
  a filter that only cuts costs can't clear the gate on its own; the new inputs have to raise the gross too.
- At 1,000 USDT a trade, a book holding 100,000 USDT within 1% moves the price by well under 1 bp. The backtest's
  slippage comes from the movers model (volume and volatility), not from the book. So a book filter shows up only
  through which trades it drops.
- Open interest and the top-trader long/short ratio were tried on BTC, ETH and SOL before (the crowd study, the map
  controls) and didn't help there. On the volatile coins they are new.

The likely answer is that no version clears the gate.

## Data (from `docs/data-plan.md`, commit 1dad6a7)

| Dataset | What it holds | Coins with files | From (median coin) | Files | GB | Coins with files in 2023 / 2024 |
|---|---|---:|---|---:|---:|---:|
| `metrics` (um/daily) | open interest, top-trader and all-account long/short ratios, taker buy/sell volume ratio; 5 min | 675 | 2020-09-01 (2024-10-28) | 573,303 | 6.19 | 251 / 378 |
| `bookDepth` (um/daily) | depth and notional at 12 levels from −5% to +5% of the price, every 30 s | 660 | 2023-01-01 (2024-11-11) | 500,541 | 219 | 239 / 367 |
| `premiumIndexKlines` (um/monthly, 1h) | premium index (perp against index) OHLC, 1h | 676 | 2020-01 (2024-10) | 20,473 | 0.28 | 244 / 367 |

The first six columns are the data plan's. The last one, and the counts below, were counted by this session from the
plan's bucket listing (`data/dataplan/listing.jsonl`: file names and sizes only, no market data).

- **`metrics` starts in Dec 2021 for most coins** (133 coins start then; only BTC is earlier), so the first full year
  a model can learn it from is 2022.
- **`bookDepth` starts on 1 Jan 2023.** It covers almost every coin that has `metrics`: 98.8% of the coin-days with a
  `metrics` file in 2023 and 98.2% in 2024 also have a `bookDepth` file.

What volbot3 needs from the batches:

| Batch | Needed | Why |
|---|---|---|
| b1 premium, mark, index 1h (every coin) | yes, as planned | the premium inputs |
| b2 `metrics` (every coin) | yes, as planned; for the train run at least Dec 2021 to Dec 2024 (about 224,000 files, about 8 h at the plan's 29,000 files an hour) | the open interest and long/short inputs |
| b4 `bookDepth`, top 50 by Oct 2026 volume | **not enough** | in 2023–24 those 50 coins hold 22,032 of the 166,335 coin-day files (13%), and picking coins by their 2026 volume brings hindsight into a 2023–24 test |
| `bookDepth`, every coin, 2023–24 | yes, or the smaller cut below | at most 166,335 files and 70.8 GB, about 6 h. A cut to the coin-days that have a volbot row, plus the day before each, is smaller and depends only on past bars; the data-collection session can size it |
| `bookDepth`, every coin, 2025 – Oct 2026 | for the seen read only | at most 319,786 files and 141 GB, about 11 h |

The download, its sizing and the owner's yes stay with the data-collection session. Until the pre-registration is
committed, this study only runs a load check on the files: columns, time stamps and coverage, with no signal and no
return.

## New inputs, all known at the decision hour T

volbot's convention holds: a decision at hour T reads only 1h bars that closed at or before T and funding settled
strictly before T. The new inputs follow the same rule, each with its own lag:

| Source | Lag rule at T | Why |
|---|---|---|
| `metrics` (5-minute snapshots) | the snapshot stamped T − 5 min and older ones; nothing stamped later | the house rule (`lmap.extra`, the crowd study): the stamp's meaning isn't documented, so the last 5 minutes are left out |
| `premiumIndexKlines` (1h bars) | bars whose open time is at or before T − 1 h, so closed by T | the same rule as the price bars |
| `bookDepth` (30 s snapshots) | snapshots stamped in [T − 30 min, T − 1 min]: about 58, at least 30 needed; their median | a half-hour median isn't moved by one odd snapshot; the last minute is left out for clock skew |

A missing model input is NaN and gets the model's own bin (volbot's rule). Synthetic tests plant a value stamped at T
or later and check that no input, signal or trade changes.

Proposed model inputs. The final list is fixed in the pre-registration, before any of them is computed on real data.

1. Open interest change over 1 h: ln(OI value at T − 5 min / OI value at T − 65 min).
2. Open interest change over 24 h, computed the same way.
3. ln(OI value / the coin's mean daily quote volume over the last 168 h): how much open interest the coin carries
   against its trading.
4. ln(top-trader long/short position ratio) at T − 5 min.
5. Its change over 24 h.
6. ln(all-account long/short ratio) at T − 5 min.
7. BTC's open interest change over 24 h (volbot's skill is mostly market-wide timing).
8. The premium index of the last closed 1h bar, in bp.
9. The mean premium index over the last 8 closed 1h bars, in bp.
10. BTC's premium index of the last closed 1h bar.

The taker buy/sell ratio in `metrics` is left out, because volbot already has the taker-buy share from the 1h bars.

`bookDepth` is not a model input, for two reasons. As an input it would need a model fit on 2023 alone, which leaves
2024 as the only read (MDE80 about 19 bp, below). And depth within 1–2% is a minute-scale signal, not a 4 h one.

## Four counted versions

All four share volbot's setup, unchanged:

- its rows, its 21 inputs and its chosen setting d3_t300 (not chosen again);
- its yearly refits and purge;
- its trade rule: long or short when the predicted 4 h move after funding beats the round-trip cost;
- its 4 h time exit and one position per coin.

All four trade only on the v3 coverage: coin-hours whose coin has `metrics`, `premiumIndexKlines` and `bookDepth` for
that day and `bookDepth` for the day before.

| # | Version | What changes against D_hold |
|---|---|---|
| 1 | `base` | nothing: D_hold on the v3 coverage. Counted, because the coverage alone could pass the gate if the covered coins are the cheaper ones |
| 2 | `metrics` | the model gets the 10 inputs above |
| 3 | `book` | `base`'s signals, skipped when the book is thin |
| 4 | `all` | `metrics`'s signals, skipped when the book is thin |

Reported but not counted: volbot's D_hold on all its rows in 2023 and 2024, to show what the coverage changes.

## bookDepth as a cost filter of its own

Costs are the problem (D_hold: about 19 bp of costs against 8–24 bp gross), so the book gets a version of its own.

- **Trade side:** the asks for a long (a taker buy lifts them), the bids for a short.
- **D1, D2:** the notional on the trade side at the 1% and the 2% level. Each is the median over the snapshots stamped
  in [T − 30 min, T − 1 min]. With fewer than 30 snapshots there, there is no trade, and it is counted.
- **Thin:** D1 below half of its usual level, or D2 below half of its usual level. The usual level is the median of
  the same half-hour medians at the 48 half-hours before T (at least 36 needed). In words: the side the trade would hit
  holds less than half of what it held over the last day.
- **Why relative and over one day:** volbot's rows already need 20M USDT a day of volume, so structurally thin coins
  are mostly out. The moments the rows chase are when books thin out. An absolute floor would need depth numbers
  nobody has looked at yet. One day keeps the files to the coin-day and the day before.
- **Reported, not counted:**
  - the rule with one third and two thirds of the usual level instead of half;
  - the skipped trades' gross, costs and net;
  - the share skipped by year and by slice (top-20 rows, moment rows);
  - a rough book-based cost read: 2 bp + half of 1,000 / D1 × 1% a side. `bookDepth` has no spread, so this is a
    sensitivity, never the bar.

The registered costs stay volbot's: a 0.05% taker fee a side and the movers slippage (2 bp + sigma24 × sqrt(1,000 / V7)
a side), with its four sensitivities. Swapping in a cheaper cost model after costs were found to be the problem is
the kind of tuning this project guards against.

## Periods, gate and power

| Period | Dates | Use |
|---|---|---|
| Fit only | 2020-12-01 – 2022-12-31 | model fits. `metrics` covers most coins only from Dec 2021 and `bookDepth` none before 2023, so volbot's 2022 read is dropped |
| Train read | 2023-01-01 – 2024-12-31 | 2023 (fit on rows before 1 Jan 2023) and 2024 (fit on rows before 1 Jan 2024). Development, not evidence. The train run loads no file dated after 2024-12-31 |
| Seen | 2025-01-01 – 2026-10-31 | one read, "seen, not evidence" |
| Forward | from the owner's answer to 26 Jan 2027 | a demo unless the owner changes the stop rule (below) |

**Gate, per version.** This is volbot2's stricter form; point estimates, and all three must hold:

1. at least 30 trades in 2023 and at least 30 in 2024;
2. a mean net per trade above zero in 2023 and in 2024, each on its own;
3. a 2023–24 pooled mean net − twin above zero.

Reported with it: whether the pooled 2023–24 net's 98.75% interval is above zero.

**Power.** MDE80 is the smallest edge a window detects 80% of the time. With 4 versions the intervals are 98.75%
(5% over 4), and MDE80 = (z(1 − 0.05/8) + z(0.80)) × SE = 3.34 × SE. The SEs are D_hold's, from
`volbot/results_train.json` (3.37 bp for 2022–23, 5.62 bp for 2024); for 2023 alone, the 2022–23 SE is scaled up by
√2, since the year is half the window. These are estimates made before any v3 data. The coverage and the filter both
cut the trade count, and the coverage should keep most trades (the listing counts above).

| Window | Days | D_hold trades | MDE80, all trades | If the filter keeps half |
|---|---:|---:|---:|---:|
| 2023 | 365 | 42,170 | about 16 bp | up to about 22 bp |
| 2024 | 366 | 45,642 | about 19 bp | up to about 27 bp |
| 2023–24 pooled | 731 | 87,812 | about 12 bp | up to about 17 bp |
| 2022–24 pooled (volbot's window, for comparison) | 1,096 | 127,169 | about 10 bp | — |
| Forward demo, about 57 days | 57 | — | about 45 bp (volbot's estimate) | — |

In words: losing 2022 costs about 2 bp of power on the pooled read, and each year on its own detects only about
16–19 bp. D_hold's 2023 net was −10.4 bp, so a version that only just clears costs would show a year interval that
spans zero. Either way, train numbers are development, not evidence: volbot chose its setting on 2024, and all of
2023–24 has been read.

## Scoring (volbot2's, with 4 versions)

- Unit: net return per trade in bp of the 1,000 USDT notional, after fees, slippage and funding.
- Two comparisons:
  - the random-direction twin: the mean of the long and the short at the same coin, hour and costs;
  - the timing twin: the same coin and direction at a random row hour of that day (reported only).
- Moving-block bootstrap over calendar days: 7-day blocks, 2,000 reps, seed 0; 98.75% intervals.
- Also reported:
  - results by year, by slice, and by coin with the top-5 coins' share;
  - the top-5 trades' share of the net;
  - the cost sensitivities;
  - the correlation by year next to D_hold's;
  - the feature importances;
  - the ledger total.

## Seen read (2025 – Oct 2026)

Run once after the train run, for all four versions whatever the gate says, through refits on 1 Jan 2025 and
1 Jan 2026. Labelled "seen, not evidence": it can't pass anything. Logged in `out/volbot3_seen_runs.jsonl`; a second
read needs `--rerun "<reason>"`.

## Forward: a demo unless the owner changes the stop rule

The stop rule is reached (CRITERIA.md section 2: 5 finished tests in a row without a pass, on 29 Nov 2026 at
15:38 UTC). So a forward run of any volbot3 version is a chart demo, not scored, and it counts neither as a test nor
toward the stop rule, unless the owner explicitly changes the stop rule to score it. That answer would be recorded as
a dated amendment, with their words, before the first forward day.

A forward demo also needs the new inputs for the forward days. Vision's daily files arrive about a day late, so the
demo would be computed after the fact, not live. Sizing that is for the data-collection session.

## Ledger

Entries go into `research/ledger.toml` through `lmap.ledger.append`, in the same commit as the result:

- after the train run, one train-screen entry per version: `study = "volbot3"`, `kind = "train-screen"`, `tries = 1`,
  4 in all, `ref = "volbot3/results_train.json"`, and a note with the 2023 and 2024 nets and net − twin;
- after the seen read, one entry with `tries = 0` and the verdict "seen, not evidence".

Today's total is 102 scored, 0 passed and 159 tries in all; volbot3 would bring it to 163 tries.

## Challenge steps for any pass

Copied from `volbot2/preregistration.toml` `[volbot2.challenge]`. Every pass goes through these, in this order, before
anyone calls it an edge (a pass by luck gets challenged and checked):

1. The identical version (same commit, model schedule and rule) runs again on fresh data after the forward window,
   registered with `--confirms`; only a pass there counts as an edge.
2. A blind second read of the code for lookahead and bugs by a Claude session that hasn't seen the results, plus
   local-review if the GPU is free (ask the owner first).
3. The pre-registered robustness reads: each cost sensitivity, each half, each year, each coin, and the top-5 trades'
   share of the net.
4. No change after a pass: any tweak is a new version, counted in the ledger.

## User stories for the pre-registration

1. The owner opens `volbot3/report.md`. The first screen shows, for each of the 4 versions in 2023 and in 2024: the
   trades, and the gross, costs, funding, net and net − twin per trade with 98.75% intervals. It also shows whether
   each version clears the gate, and one line on whether the new data changed anything.
2. A reader checks four things: the pre-registration's commit is older than every volbot3 result file; the 10
   inputs and the thin-book rule didn't change after a number; 2025–26 is labelled seen; and the 4 versions are in the
   ledger.
3. A later session runs `tests/test_volbot3.py` with no network and no real data. The synthetic tests show that:
   - a value stamped at T or later changes nothing;
   - the thin-book rule reads the trade side;
   - all four versions get the same coverage;
   - a planted signal is found, and noise doesn't pay.

## Steps and rough cost

1. Download (b1, b2 and the `bookDepth` cut above): the data-collection session asks the owner and runs it.
2. Write the pre-registration `volbot3/preregistration.toml` and a CRITERIA.md section, and commit them before any
   signal or return.
3. Code in `src/lmap/volbot3/` (volbot imported unchanged), and the synthetic tests.
4. Per-coin-hour summaries of the book and `metrics`: one pass over the files at BelowNormal, cached. This is the slow
   part: about 166,000 `bookDepth` zips of about 2,900 snapshots × 12 levels, some 5–6 billion rows, so several hours
   even when parallel.
5. The train run (volbot2's took 13 min), the report and the ledger entries; then the seen read.

## Not decided here

- The download and its yes (the data-collection session).
- Whether to build volbot3 at all, given the odds above.
- The final input list, the thin-book factor and the coverage rule. These are fixed in the pre-registration, before
  any data is read.

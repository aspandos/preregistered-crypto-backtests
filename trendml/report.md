# Daily trend + ML backtest: report

A weekly-rebalanced book of the 50 most liquid Binance USD-M USDT perpetuals, 10,000 USDT capital, taker fills. Train 2021–23, validation 2024, test 1 Jan 2025 – 31 Oct 2026. Paper research only: no account, no key, no order. Nothing here is advice to buy, sell or trade anything.

**Result: no variant passes. Both trend baselines fail, and both ML variants are inconclusive.** The test period was scored once, on 28 Nov 2026 from 23:29:11 to 23:31:45 UTC, at commit 953abf4 from a clean tree. The run first re-scored train and validation on the full data and matched the committed results.

- **Fail** (test mean net ≤ 0 over at least 30 weeks): TREND_LS (−8.4 bp a week of capital) and TREND_LF (−21.7).
- **Inconclusive** (positive test mean that misses other checks):
  - ML_LS: +47.0 bp a week, about +24% a year, Sharpe 1.32. It misses checks 1–3 because each 98.75% interval includes zero. The rule − time twin interval misses by 0.6 bp. Nearly all of the gain came in 2025 (+83.4 bp a week); Jan–Oct 2026 was flat (+2.0).
  - ML_LF: +13.6 bp a week. It misses checks 1–4: it lost a little in 2026 (−2.3).

The question was whether a weekly trend book, or a model trained on trend, volatility, funding and volume features, makes money after costs on coins it hadn't seen. Costs were not the problem: 1–2 bp a week. The simple trend rule lost in 2025–26. The ML model made money in 2025, but too little and too unevenly for 94 weeks to tell it apart from luck at the registered strictness. In 2026 it made nothing.

Definitions are in `preregistration.toml` (6c4e3b0; amendment 1 in 8373388, the owner's yes to the pass bar) and `CRITERIA.md` section 11. Raw numbers are in `results_test.json`, `results_validation.json` and `results_train.json`. The tables come from `python -I -X utf8 -m lmap.trendml.tables`.

## Verdicts

Net per week in bp of the 10,000 USDT capital, after fees, slippage and funding (1 bp = 1 USDT a week). The intervals are 98.75% (5% over 4 variants), from a moving-block bootstrap over the 94 test weeks (4-week blocks, 2,000 reps, seed 0).

| Variant | Verdict | Net bp/week (98.75% interval) | % a year | Sharpe | Rule − direction twin bp (interval) | Rule − time twin bp (interval) | Max drawdown USDT (% of capital), not scored | Same-mode trend baseline, test bp | Train bp | 2024 bp |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | **fail** | −8.4 (−74.7, 59.5) | −4.4 | −0.22 | −6.5 (−72.6, 61.3) | −24.2 (−88.3, 41.8) | 3,275 (33%) | – | 31.3 | 10.1 |
| TREND_LF | **fail** | −21.7 (−67.5, 38.8) | −11.3 | −0.66 | −10.4 (−33.3, 19.9) | −5.9 (−50.8, 53.6) | 2,995 (30%) | – | 32.0 | 40.9 |
| ML_LS | **inconclusive** | 47.0 (−10.2, 118.9) | 24.5 | 1.32 | 49.4 (−7.8, 121.1) | 55.3 (−0.6, 125.0) | 1,872 (19%) | −8.4 | 1.5 | 46.2 |
| ML_LF | **inconclusive** | 13.6 (−33.0, 75.1) | 7.1 | 0.45 | 7.5 (−15.9, 38.2) | 31.7 (−15.5, 91.9) | 1,669 (17%) | −21.7 | 1.7 | 50.5 |

- **LS and LF.** LS is long/short and LF is long/flat. Both were scored so that no choice between them was made.
- **The twins.** The direction twin is the same positions with a random sign (LS) or a coin flip between long and flat (LF). The time twin is the same position in the same coin at a random week of the test period, so "rule − time twin" is the timing skill without each coin's drift.
- **ML train numbers** are the walk-forward weeks of 2022–23 (each year predicted by a model fitted only on earlier years). The baselines' train numbers cover Feb 2021 – Dec 2023.
- **Buy-and-hold** of the same coins with the same sizes made −35.8 bp a week in the test (−57.2 in 2025, −9.4 in 2026), with a 63% drawdown. It is reported only.

### Pass-bar checks

1. Test net interval above zero.
2. Rule − direction twin interval above zero.
3. Rule − time twin interval above zero.
4. Net positive in 2025 and in Jan–Oct 2026, each on its own.
5. Mean net above zero in train and in 2024, each on its own.
6. ML only: the 2024 gate passed, and the test mean is above the same-mode baseline's.
7. At least 30 test weeks with a position.

Drawdown under 20% of capital is reported, not scored. The owner agreed to that.

| Variant | 1 | 2 | 3 | 4 | 5 | 6 | 7 | Drawdown < 20% (not scored) | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | no | no | no | no | yes | – | yes | no (33%) | fail |
| TREND_LF | no | no | no | no | yes | – | yes | no (30%) | fail |
| ML_LS | no | no | no | yes | yes | yes | yes | yes (19%) | inconclusive |
| ML_LF | no | no | no | no | yes | yes | yes | yes (17%) | inconclusive |

## What the numbers show

- **Fees and slippage weren't the hurdle this time.** They cost 0.9–2.3 bp a week, against 33–36 bp a trade for the daily top-movers rules. The weekly design did what it was meant to do there. With costs doubled, ML_LS still makes 44.7 bp a week.
- **The trend rule had no edge in 2025–26.** TREND_LS made +6.1 bp a week in 2025 and −26.4 in 2026. TREND_LF lost in both years. Its "rule − time twin" is −5.9, so it timed the coins no better than chance. It lost less than buy-and-hold mainly because it was flat much of the time in a falling market: 23% gross exposure on average.
  - Over the whole span (Feb 2021 – Oct 2026, 299 weeks), the baselines make +15.0 (LS) and +17.5 (LF) bp a week. Both intervals include zero, and most of it is 2021.
  - That longer span decides nothing, because 2021–24 wasn't held out from general market knowledge.
- **ML_LS is the strongest number in this project so far, and it still isn't evidence of an edge.**
  - **Concentration.** Its gain is concentrated: the best 5 of 94 weeks made 3,687 of its 4,423 USDT. Without them it averages +8.3 bp a week.
  - **Mostly 2025.** It made money mainly in 2025 (4,339 USDT, Sharpe 2.2). In 2026 it made 83 USDT (Sharpe 0.06), even though the 2026 model was refitted with 2025 in its training data.
  - **Rebalance weekday.** Monday gives 47.0 bp a week; the other six weekdays give 6.2 to 59.4.
  - **Weak before the test.** Its walk-forward train result was close to zero: +1.5 bp a week in 2022–23, with a correlation of 0.021. And it was the 2024 pick among 4 settings.
- **What the model leans on.** In the 2025 and 2026 fits, the most-used features were the market's own trend (the median 28-day and 7-day vol-scaled return over the 50 coins, about 40% of split gain together). Next came the coin's 84-day trend, 7-day funding and volatility.
  - So ML_LS is in large part a market-timing book: long when the market trend is up, short when it's down, sized by each coin's own trend and volatility.
  - Its pooled correlation between prediction and next-week return was 0.106 in the test, against 0.063 in 2024 and 0.021 in 2022–23.
- **One big week was the 10 Oct 2025 liquidation cascade.** The week starting 6 Oct 2025 is ML_LS's second best. The analyst knew about that event from training data, but no setting was chosen after seeing any 2025–26 number. Every rule was fixed in the pre-registration, and the test run checked that train and validation were unchanged before it scored 2025.
- **Drawdown.** The trend baselines fell 30–33% of capital at worst, marked hourly. The ML books fell 17–19%. That is under the reported 20% line, but only just for ML_LS.

## Test per year and month

| Book | 2025 USDT (bp/week, Sharpe) | Jan–Oct 2026 USDT (bp/week, Sharpe) | Worst month USDT | Months positive |
|---|---|---|---|---|
| TREND_LS | 319 (6.1, 0.17) | −1,111 (−26.4, −0.67) | 2026-08: −1,379 | 7 of 22 |
| TREND_LF | −1,305 (−25.1, −0.72) | −731 (−17.4, −0.58) | 2025-10: −963 | 8 of 22 |
| ML_LS | 4,339 (83.4, 2.18) | 83 (2.0, 0.06) | 2026-10: −524 | 11 of 22 |
| ML_LF | 1,378 (26.5, 0.97) | −97 (−2.3, −0.07) | 2026-01: −628 | 12 of 22 |
| Buy-and-hold | −2,976 (−57.2) | −393 (−9.4) | 2025-01: −1,966 | |

Per-year Sharpe is the mean over the standard deviation of that year's weekly net × √52, computed from `out/trendml/weeks_test_*.csv` for this table. The drawdown is over the whole test only (hourly marks).

ML_LS by month, USDT:

| 2025 | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ML_LS | 845 | 49 | 228 | −20 | −202 | 747 | 273 | 1,016 | −142 | 1,266 | 302 | −22 |

| 2026 | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct |
|---|---|---|---|---|---|---|---|---|---|---|
| ML_LS | −379 | −380 | −7 | −106 | −346 | 576 | −123 | 366 | 1,007 | −524 |

## Test books in full

| Book | Weeks | Net bp/week (98.75% interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | Rule − time twin bp (interval) | Max drawdown USDT (% of 10k) | MDE80 bp |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | 94 | −8.4 (−74.7, 59.5) | −4.4 | −0.22 | −6.5 | 0.4 | 1.9 | −24.2 (−88.3, 41.8) | 3,275 (33%) | 89.6 |
| TREND_LF | 94 | −21.7 (−67.5, 38.8) | −11.3 | −0.66 | −20.7 | 2.5 | 0.9 | −5.9 (−50.8, 53.6) | 2,995 (30%) | 70.3 |
| ML_LS | 94 | 47.0 (−10.2, 118.9) | 24.5 | 1.32 | 49.4 | 1.0 | 2.3 | 55.3 (−0.6, 125.0) | 1,872 (19%) | 89.7 |
| ML_LF | 94 | 13.6 (−33.0, 75.1) | 7.1 | 0.45 | 14.9 | 1.4 | 1.3 | 31.7 (−15.5, 91.9) | 1,669 (17%) | 71.9 |

MDE80 is the smallest true mean that this test would detect 80% of the time at the 98.75% interval (3.339 × the bootstrap standard error). For ML_LS it is 89.7 bp a week, almost twice the 47.0 it showed.

| Book | Gross exposure % | Long % | Short % | Turnover % a week | Win rate (weeks) | Universe (min / median / max) | Gap exits | Skipped entries | Funding-missing position-weeks | Symbols traded |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | 33.8 | 12.8 | 21.0 | 32.1 | 46% | 50 / 50 / 50 | 6 | 0 | 0 | 227 |
| TREND_LF | 22.6 | 22.6 | 0.0 | 15.3 | 39% | 50 / 50 / 50 | 4 | 0 | 0 | 221 |
| ML_LS | 32.2 | 19.6 | 12.6 | 38.2 | 61% | 50 / 50 / 50 | 6 | 0 | 0 | 227 |
| ML_LF | 19.6 | 19.6 | 0.0 | 21.3 | 46% | 50 / 50 / 50 | 3 | 0 | 0 | 217 |

### Test sensitivities (reported, not scored)

Mean net bp a week.

| Book | Costs × 0 (gross) | Costs × 2 | No funding | Mon (scored) | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | −6.5 | −10.4 | −8.8 | −8.4 | −16.7 | −21.2 | 5.6 | 26.2 | −2.8 | −20.0 |
| TREND_LF | −20.7 | −22.6 | −24.1 | −21.7 | −28.4 | −26.2 | −15.4 | −10.8 | −24.0 | −30.0 |
| ML_LS | 49.4 | 44.7 | 46.0 | 47.0 | 29.7 | 59.4 | 41.7 | 58.4 | 6.2 | 26.6 |
| ML_LF | 14.9 | 12.3 | 12.2 | 13.6 | 11.2 | 23.1 | 12.5 | 24.0 | −2.3 | 10.8 |

| Book | Weeks | Net bp/week (interval) | % a year | Sharpe | Max drawdown (% of 10k) |
|---|---|---|---|---|---|
| TREND_LS, 7 days only | 94 | −43.2 (−146.5, 49.1) | −22.5 | −0.84 | 61% |
| TREND_LS, 28 days only | 94 | 30.2 (−39.8, 91.4) | 15.7 | 0.64 | 24% |
| TREND_LS, 84 days only | 94 | −13.6 (−103.1, 84.5) | −7.1 | −0.27 | 34% |
| TREND_LF, 7 days only | 94 | −38.9 (−90.7, 17.3) | −20.2 | −1.18 | 42% |
| TREND_LF, 28 days only | 94 | −2.4 (−53.6, 69.1) | −1.2 | −0.06 | 26% |
| TREND_LF, 84 days only | 94 | −24.3 (−79.9, 48.7) | −12.6 | −0.66 | 32% |
| TREND_LS, top 20 | 94 | −9.1 (−84.4, 70.0) | −4.7 | −0.21 | 38% |
| TREND_LS, top 100 | 94 | 2.6 (−55.7, 65.6) | 1.3 | 0.08 | 24% |
| TREND_LF, top 20 | 94 | −11.2 (−63.4, 58.4) | −5.8 | −0.31 | 28% |
| TREND_LF, top 100 | 94 | −18.8 (−56.6, 34.3) | −9.8 | −0.65 | 24% |
| Buy-and-hold | 94 | −35.8 (−149.4, 99.6) | −18.6 | −0.50 | 63% |

### The baseline over the whole span (reported; decides nothing)

| Book | Weeks | Net bp/week (98.75% interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | Rule − time twin bp (interval) | Max drawdown USDT (% of 10k) |
|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | 299 | 15.0 (−25.5, 51.6) | 7.8 | 0.39 | 16.9 | −3.8 | 1.9 | 13.1 (−26.3, 48.9) | 3,275 (33%) |
| TREND_LF | 299 | 17.5 (−27.2, 62.4) | 9.1 | 0.42 | 18.5 | −4.6 | 0.9 | 7.2 (−35.7, 50.1) | 3,571 (36%) |

## Train and validation

These were committed before the test was scored: train in 984ccaf, validation in ca07515.

### Train baseline (Feb 2021 – Dec 2023)

| Book | Weeks | Net bp/week (98.75% interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | Rule − time twin bp (interval) | Max drawdown USDT (% of 10k) | MDE80 bp |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | 151 | 31.3 (−21.4, 72.7) | 16.3 | 0.85 | 33.1 | −5.9 | 1.8 | 30.3 (−20.2, 70.9) | 2,514 (25%) | 66.4 |
| TREND_LF | 151 | 32.0 (−36.8, 93.1) | 16.7 | 0.73 | 33.0 | −7.3 | 0.9 | 10.1 (−56.1, 67.7) | 3,571 (36%) | 87.7 |

| Book | 2021 USDT (bp/week) | 2022 USDT (bp/week) | 2023 USDT (bp/week) | Worst month USDT | Months positive |
|---|---|---|---|---|---|
| TREND_LS | 2,937 (61.2) | 778 (15.0) | 1,010 (19.8) | 2022-01: −667 | 18 of 35 |
| TREND_LF | 4,366 (91.0) | −2,693 (−51.8) | 3,162 (62.0) | 2022-04: −1,062 | 16 of 35 |

Buy-and-hold in train: +31.9 bp a week, 78% drawdown.

### ML grid: walk-forward in train, chosen on 2024

The rule is the highest pooled 2024 correlation between prediction and the next week's vol-scaled return, with ties going to the smaller model. "d3_t300" means depth 3 and 300 trees. The other settings are fixed: learning rate 0.05, subsample 0.5, minimum leaf 500, 32 bins, seed 0.

| Setting | Train corr (2022–23) | ML_LS train bp/week | ML_LF train bp/week | 2024 corr | ML_LS 2024 bp/week | ML_LF 2024 bp/week | Chosen |
|---|---|---|---|---|---|---|---|
| d2_t100 | 0.0149 | −2.9 | −0.2 | 0.0626 | 28.9 | 32.0 | |
| d2_t300 | 0.0218 | 1.1 | 2.8 | 0.0576 | 38.6 | 40.7 | |
| d3_t100 | 0.0200 | −6.0 | −1.9 | 0.0604 | 33.5 | 36.4 | |
| d3_t300 | 0.0212 | 1.5 | 1.7 | 0.0627 | 46.2 | 50.5 | yes |

d3_t300 won a near tie: 0.06273 against d2_t100's 0.06260. In 2024 every setting's ML_LS beat TREND_LS (10.1). Only d3_t300's ML_LF beat TREND_LF (40.9).

### Validation 2024

| Book | Weeks | Net bp/week (98.75% interval) | % a year | Sharpe | Gross bp | Funding bp | Costs bp | Rule − time twin bp (interval) | Max drawdown USDT (% of 10k) | MDE80 bp |
|---|---|---|---|---|---|---|---|---|---|---|
| TREND_LS | 52 | 10.1 (−73.0, 141.8) | 5.3 | 0.23 | 12.2 | −5.3 | 2.0 | 2.0 (−79.1, 127.2) | 2,699 (27%) | 145.4 |
| TREND_LF | 52 | 40.9 (−60.6, 215.7) | 21.3 | 0.82 | 42.0 | −9.3 | 1.1 | 13.8 (−80.4, 177.6) | 2,196 (22%) | 188.5 |
| ML_LS | 52 | 46.2 (−47.9, 191.9) | 24.0 | 0.86 | 48.5 | −3.3 | 2.3 | 46.7 (−43.1, 183.6) | 1,679 (17%) | 161.5 |
| ML_LF | 52 | 50.5 (−10.4, 170.2) | 26.3 | 1.37 | 51.8 | −5.9 | 1.3 | 36.6 (−17.2, 148.0) | 1,229 (12%) | 121.5 |

Gate: ML_LS 46.2 against TREND_LS 10.1, passed; ML_LF 50.5 against TREND_LF 40.9, passed. Buy-and-hold in 2024: +70.9 bp a week, 48% drawdown. The rebalance weekday already moved TREND_LS between −31.3 and +54.6 bp a week in 2024.

## Every run

| What | When (UTC) | Commit | Result |
|---|---|---|---|
| Pre-registration | 28 Nov 2026 22:58 | 6c4e3b0 | Design and proposed pass bar, before any code or number |
| Train run | 28 Nov 2026 23:14, code 09c8491 | 984ccaf | `results_train.json`. An earlier train run was recorded with tables.py not yet committed. It was rerun after the commit, with identical numbers |
| Validation run | 28 Nov 2026 23:16, code 220196c (trendml code as in 09c8491) | ca07515 | `results_validation.json`; d3_t300 chosen; both gates passed |
| Owner's yes to the pass bar | 28 Nov 2026 23:22 | 8373388 | CRITERIA.md section 11; drawdown reported only |
| Lookahead double check | 28 Nov 2026, committed 23:26 | 953abf4 | No code change |
| **Test scoring (the only one)** | 28 Nov 2026 23:29–23:31 | 953abf4 | 2 fail, 2 inconclusive; `out/trendml_test_runs.jsonl` holds one "started" and one "finished" line |

No other variant, setting, period or test run exists. The tests in `tests/test_trendml.py` write only to temporary folders.

## Going live

Nothing passed, so the registered next step, proposing a live paper version, doesn't apply. Nothing was started.

If the owner wanted to follow ML_LS forward anyway, it would be a new study:
- its own pre-registered bar, written before any forward data;
- a separate module, never `src/lmap/paper.py`;
- one of the 2 remaining stop-rule slots;
- the owner's yes.

A weekly book makes about 9 decisions before 27 Jan 2027, far too few to judge.

## Method in short

- **Market and data.** Binance USD-M USDT perpetuals, taker fills. Binance Vision 1h klines and funding-rate files for the 676 symbols of `movers/universe.json`, 161 of them delisted, so the universe is survivorship-free. Read with the movers loader (`lmap.movers.data.load`, double-checked in `docs/double-check-2026-11-28.md`), unchanged. No new download.
- **Each Monday at 00:00 UTC**, from data that closed before it:
  - The universe is the top 50 eligible coins by 28-day median daily quote volume. Eligible means at least 10M USDT of that volume, 80 of the last 91 daily closes, a defined 28-day volatility, and not a stablecoin by price.
  - **Trend baseline:** the votes of three lookbacks (1, 4 and 12 weeks). LS is the mean of their signs (−1 .. 1); LF is the share that are up (0 .. 1).
  - **ML:** a gradient-boosted regression tree model (numpy, written for this study, `src/lmap/trendml/gbt.py`). It has 15 features: vol-scaled returns over 1, 7, 14, 28 and 84 days, the 84-day drawdown, volatility and its 7/28-day ratio, funding over 7 days and 1 day, the volume surge, liquidity, and the coin's and the market's 28-day trend. The target is the next week's vol-scaled return after funding.
    - The model is refitted each 1 January on all earlier samples whose label window had closed (an 8-day purge).
    - The signal is the prediction over the fit's own prediction spread, clipped to −1 .. 1 (LS) or 0 .. 1 (LF).
  - **Sizing:** each coin gets 200 USDT × signal × min(1, 50% / its annualized volatility). Gross exposure is never above 1× the 10,000 USDT capital.
- **Fills:** the open of the 01:00 bar on Monday, held to the next Monday's 01:00 open.
  - A coin with a missing exit bar (a halt or a delisting) exits at its last traded close.
  - Costs are 5 bp taker fee + 1 bp slippage per side, on the traded notional only.
  - Funding is paid or received at every settlement while the position is open.
- **Controls:**
  - The random-direction twin: the same positions with a random sign (LS) or a coin flip between long and flat (LF).
  - The random-time twin: the same position in the same coin at a random week of the same period. It removes each coin's drift, so "rule − time twin" is the timing skill.
  - Buy-and-hold on the same coins and sizes is reported.
- **Periods:**
  - Train 1 Feb 2021 – 31 Dec 2023: 151 weeks. The ML walk-forward predicts 2022–23.
  - Validation 2024: 52 weeks. It chose 1 of 4 ML settings and ran the ML gate.
  - Test 1 Jan 2025 – 31 Oct 2026: 94 weeks, scored once.
- **Scoring:** the mean weekly net in bp of capital, with a moving-block bootstrap (4-week blocks, 2,000 reps, seed 0). Intervals are 98.75%: 5% split over the 4 variants (Bonferroni).

## What was seen before the test, and what can't be removed

- **2025–26 had already been scored** by this project's movers, patterns, s1hist and daytrade studies. Their aggregate facts were known when this study was registered. Those studies found no pass, costs of 33–36 bp a trade for the movers rules, and a move after the signal of about zero. None of them held a position for a week or computed a multi-week trend.
- **The analyst's own knowledge.** The analyst (Claude Opus 5.5) knows crypto prices from training data that runs to about mid-2026, which covers most of the test period. For example, it knows BTC's broad path in 2025 and the 10 Oct 2025 liquidation cascade. That can't be removed.
  - The design choice this knowledge could steer most is long/short against long/flat. Both were scored, so no such choice was made.
  - Every other setting was fixed in the pre-registration (6c4e3b0, 22:58 UTC on 28 Nov 2026), before any number of this study existed.
- **The ML setting was chosen on 2024 by the registered rule:** the highest 2024 correlation. That rule picked d3_t300, which is also the only setting whose ML_LF beat TREND_LF in 2024 (50.5 against 40.9 bp a week; the other three made 32.0–40.7). So the LF gate passed partly by selection among 4.
- **Funding features include the 00:00 settlement on the decision day.** That rate is settled at the decision instant and known an hour before the fill, as registered. The label's window starts after the fill, so the two share no settlement.
- **The LF ML book's long bias.** The prediction includes the fit's base (the mean training label), so a positive training mean makes ML_LF long more often. That is the registered rule.

## Checks behind the numbers

- **Before the test was scored,** a lookahead double check ran: [docs/double-check-trendml-2026-11-28.md](../docs/double-check-trendml-2026-11-28.md) (953abf4).
  - A sceptical Claude read came first, then the owner's local model (Gemma 4 12B) read the same files blind.
  - An independent rebuild of 3,000 train (day, coin) rows matched the code's universe, features and labels exactly.
  - The train books, rebuilt with plain loops, matched within 3.7e-16.
  - No finding needed a code change.
- **The train run's no-lookahead check:** a second load cut at 2022-12-31 gives identical universes, features, labels, books and ML predictions up to the cut.
- **The test run re-scored** train (the baseline and the chosen setting's walk-forward) and validation (all 4 settings and the choice) on the full load. It would have aborted before touching 2025 if anything had differed. Everything matched.
- **18 synthetic tests** in `tests/test_trendml.py`: no lookahead on truncated data, funding sign, gap exits, costs and carry, both twins, a planted trend, the GBT, purge and walk-forward, the verdict rules, the test run's refusals, and train → validate → test end to end.
  - **Correction, found after the scoring:** at the scoring commit (953abf4), 2 of the 18 failed, and the double check missed it because it didn't rerun them after the amendment. The two failures were the refusals test and the end-to-end test.
    - Cause: both tests copy the pre-registration and add `pass_bar_agreed = true`. Amendment 1 (8373388) had already added that key, so the copy had it twice, and TOML refuses a duplicate key.
    - It was a fault in the tests, not in the scored code. The tests now remove the key from their copy first; no file under `src/` changed.
    - After the fix, all 242 tests of the project pass, the 18 included.

## Limits

- 1h bars and one fill an hour after the decision. Slippage is a flat 1 bp per side, because Vision has no order-book history. Orders are at most 200 USDT.
- Delisting settlement prices and halts aren't modelled; a gap exit uses the last traded close.
- No margin, liquidation or auto-deleveraging is modelled. Gross exposure of at most 1× capital is assumed safe. Capital is fixed, with no compounding.
- Funding uses the last-trade price, not the mark price. Funding gaps in Vision count as zero, and they are counted.
- One rebalance time (Monday). The other six weekdays are reported only, and they move the result a lot (see the sensitivities).
- ML: one model family (a numpy GBT) with 4 settings. No feature selection was done and no other model (linear, neural) was tried.
- Contract metadata is today's, so a renamed coin (MATIC → POL) can be two symbols for a few days.
- Capacity: a 10,000 USDT book only.
- **Power.** The registration estimated, before any data, that the test detects an annualized Sharpe of about 2.5 with 80% probability. A real trend edge of the size published for crypto (Sharpe about 1–1.5 before costs) would most likely end inconclusive here.

## Reproduce

From the project folder, in PowerShell, with the movers files already on disk:

```powershell
.venv\Scripts\python.exe -I -X utf8 -m lmap.trendml train
```

```powershell
.venv\Scripts\python.exe -I -X utf8 -m lmap.trendml validate
```

```powershell
.venv\Scripts\python.exe -I -X utf8 -m lmap.trendml.tables
```

```powershell
.venv\Scripts\python.exe -I -X utf8 -m pytest -q tests/test_trendml.py
```

`lmap.trendml test` is the held-out scoring. It refuses on a dirty tree or without the agreed pass bar, and every run of it is logged in `out/trendml_test_runs.jsonl`. Running it again would be a second test scoring and has to be explained there.

## Data and licence

Built from Binance Vision data (https://data.binance.vision), under the Binance Vision Dataset Terms. The raw files aren't included. The derived numbers and tables in this folder are shared under CC BY-NC-SA 4.0, with credit to Binance Vision.

Paper research only: no exchange account, no API key, no order. Nothing here is advice to buy, sell or trade anything.

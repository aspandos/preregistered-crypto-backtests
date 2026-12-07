# Day-trade backtest: report (28 Nov 2026)

Can a BTC day-trade rule be positive after costs? The test used the Binance USD-M BTCUSDT perp with taker fills, holds of minutes to hours, and every position flat by 24:00 UTC. **No rule passed.** Three rules fail. The fourth, a Monday long, is inconclusive: it was positive in both periods on the point estimate, but the result is too noisy to tell from luck, and it lost money in 2025.

The test period (1 Jan 2025 – 31 Oct 2026) was scored once. The cost is 12 bp per round trip (0.05% taker fee plus 1 bp slippage, each side), plus funding.

| Rule | Verdict | Test net per trade, bp (98.75% interval) | Gross before costs, bp | Rule − no-skill twin, bp (interval) | Test trades |
|---|---|---|---|---|---|
| D1 first half-hour → last half-hour | **fail** | −13.5 (−16.4, −11.1) | −1.5 | −1.5 (−4.4, +0.9) | 669 |
| D2 noise-area momentum | **fail** | −12.1 (−16.2, −7.4) | −0.1 | −0.1 (−4.2, +4.6) | 2,205 |
| D3 fade a 2-sigma 4 h move | **fail** | −22.9 (−45.2, −3.9) | −10.9 | −10.9 (−33.2, +8.1) | 222 |
| D4 Monday long | **inconclusive** | +15.3 (−39.6, +73.0) | +28.1 | +34.1 (−26.0, +94.6) | 95 |

In plain words:
- **D1, D2 and D3 have no edge at all, before or after fees.** Their gross return per trade, before any cost, is between −11 and +0.1 bp in both periods, so the net is simply minus the costs. Cheaper trading wouldn't rescue them: at zero cost, D1 and D3 still lose and D2 breaks even.
- **D4 is a long BTC position one day in seven.** It averaged +15 bp net per Monday on test and +12 bp on train. But one Monday's result has a standard deviation of 230–420 bp, so the interval runs from −40 to +73 bp. 2025 lost 775 USDT, and the drawdown reached 21.6%, over the 20% limit. On test, a long on the other days of the same week netted −18.8 bp on average. Monday beat it by 34 bp, but that interval also includes zero (−26 to +95). With 95 Mondays the test can only detect an edge of about 60 bp per trade (see "Power" below).

The verdicts follow the bar fixed before any result existed (`CRITERIA.md` section 5, agreed by the owner at 11:42 UTC on 28 Nov 2026). Inconclusive is a valid verdict and it is not a pass. This is a historical paper test, not advice to buy or trade anything.

---

## What was tested
Everything below was fixed in `daytrade/preregistration.toml` (commit 8637c87) before any day-trade code or number existed. The rules come from the literature, not the data: `research/daytrade-literature-2026-11-28.md`.

- **D1, first half-hour → last half-hour** (Shen, Urquhart and Wang 2022; Gao et al. 2018). At 23:30 UTC, go in the direction of the 00:00–00:30 return and exit at 24:00.
- **D2, noise-area intraday momentum** (Zarattini, Aziz and Barbon 2024, rule text read in the paper).
  - The noise band for each time of day is the open × (1 ± the 14-day mean absolute move from the open at that time), widened by any gap from the previous close.
  - At HH:00 and HH:30, go long above the band and short below it.
  - The trailing stop is the band edge or the VWAP, whichever is tighter. Everything closes at 24:00.
- **D3, fade a large 4 h move** (De Nicola 2021). At each 4 h boundary, if the last 4 h log return is at least 2 standard deviations (the last 180 such returns), trade against it for 4 h. Back-to-back trades in the same direction merge, and no trade crosses 24:00.
- **D4, Monday long** (Caporale and Plastun 2019; contradicted by Kinateder and Papavassiliou 2021). Long from 00:00 to 24:00 UTC every Monday.

**Fills and costs:**
- Entry fills at the open of the 5m bar starting at the decision time, and the exit at the close of the bar ending at the exit time. Each fill is moved 1 bp against the trade.
- The 0.05% fee is charged on both sides.
- Funding is paid or received at every settlement strictly inside the hold, at the mark-price open.
- Every trade has a fixed notional of 10,000 USDT (1x of 10,000 USDT capital), with no compounding.

**No-skill twin:** each trade is compared with a random-direction trade with the same entry and exit, as its expected value. For D1–D3 that is exactly minus the costs. For D4 it is a long on another day of the same ISO week.

**Periods:**
- Train, 1 Dec 2020 – 31 Dec 2024: code checks only, with no parameter chosen on it.
- Test, 1 Jan 2025 – 31 Oct 2026: scored once.

**Inference:** a moving-block bootstrap over calendar days, with 7-day blocks, 2,000 reps and seed 0. Intervals are 98.75%, the 5% error rate split over 4 rules.

**Data:** Binance Vision monthly files already on disk: perp 5m klines, mark-price 5m klines and funding, read in memory. There was no new download and no Tardis data. The perp series has no missing 5m bar in 2020–2026. The mark-price series misses 2,606 bars; where a funding settlement fell on one, the perp close was used, 3 times on test.

## Variants tried and every scoring run
- **Variants:** 4 rules, 1 version each. No rule parameter was changed after the pre-registration, and there are no amendments to the rules. The three cost sensitivities below were pre-registered and are reported, not scored.
- **Closed, 28 Nov 2026:** after reading this report, the owner turned down a post-hoc run of D2 with the paper's volatility-targeted sizing. No variant was run after the test scoring.
- **Scoring runs:** 1 train-only run and 1 test scoring. The test scoring also recomputes train, and every train field came out identical to the train-only run. Logs: `daytrade/results_train.json`, `daytrade/results_test.json` and `out/daytrade_test_runs.jsonl`.

| When (UTC, 28 Nov 2026) | Commit or event | What |
|---|---|---|
| 00:20:46 | 8637c87 | Pre-registration: rules, costs, periods, twin, proposed pass bar; literature notes |
| 00:26:14 | 7e6ecd9 | Backtest code and 15 synthetic tests (all 85 in the suite pass). No real-data return computed |
| 11:41:56 | 0df7523 | The owner's yes: amendment 1 and `CRITERIA.md` section 5 |
| 11:42:42 | a4397cf | Train results committed (code checks) |
| 11:42:49 – 11:42:54 | test scoring, `out/daytrade_test_runs.jsonl` | The one test scoring, at a4397cf with no uncommitted changes, note "first scoring" |
| 11:43:30 | e89abe7 | Test results and the log committed |

## Test period, 1 Jan 2025 – 31 Oct 2026
Capital is 10,000 USDT. Percentages are of capital.

| | D1 | D2 | D3 | D4 |
|---|---|---|---|---|
| Trades | 669 | 2,205 | 222 | 95 |
| Net per trade, bp | −13.5 | −12.1 | −22.9 | +15.3 |
| Gross / costs / funding, bp | −1.5 / 12.0 / 0.0 | −0.1 / 12.0 / 0.0 | −10.9 / 12.0 / 0.0 | +28.1 / 12.0 / 0.8 |
| Twin, bp | −12.0 | −12.0 | −12.0 | −18.8 |
| SD of net per trade, bp | 26 | 89 | 121 | 230 |
| Hit rate | 23% | 20% | 44% | 54% |
| Long share | 49% | 49% | 58% | 100% |
| Mean hold | 30 min | 157 min | 254 min | 24 h |
| Total net, USDT | −8,998 (−90%) | −26,670 (−267%) | −5,085 (−51%) | +1,454 (+15%) |
| 2025, USDT | −4,279 (−43%) | −17,754 (−178%) | −2,578 (−26%) | −775 (−8%) |
| Jan–Oct 2026, USDT | −4,719 (−47%) | −8,916 (−89%) | −2,507 (−25%) | +2,229 (+22%) |
| Worst month, USDT | 2026-03: −902 | 2025-04: −2,204 | 2026-02: −1,278 | 2025-03: −821 |
| Months positive | 0 of 22 | 1 of 22 | 5 of 22 | 11 of 22 |
| Max drawdown, USDT | 9,050 (90%) | 27,134 (271%) | 5,656 (57%) | 2,158 (21.6%) |
| Minimum detectable edge, bp | 2.5 | 4.7 | 20.3 | 59.1 |

**Pass-bar checks on test:**

| Check | D1 | D2 | D3 | D4 |
|---|---|---|---|---|
| 1. Net interval above 0 | no | no | no | no |
| 2. Rule − twin interval above 0 | no | no | no | no |
| 3. Positive in 2025 and in 2026, each | no | no | no | no (2025 −775) |
| 4. Train mean net above 0 | no | no | no | yes (+12.4) |
| 5. Max drawdown under 20% | no | no | no | no (21.6%) |
| Verdict | fail (mean ≤ 0) | fail (mean ≤ 0) | fail (mean ≤ 0) | inconclusive |

Some drawdowns exceed 100% of capital. That is the pre-registered fixed-notional arithmetic: each trade keeps a 10,000 USDT notional after losses. A real 10,000 USDT account would have been emptied before the period ended wherever the total loss exceeds the capital: D2 in both periods (−26,670 USDT on test, −59,556 on train) and D1 on train (−19,647).

## Train period, 1 Dec 2020 – 31 Dec 2024 (code checks only)

| | D1 | D2 | D3 | D4 |
|---|---|---|---|---|
| Trades | 1,492 | 4,884 | 488 | 213 |
| Net per trade, bp (interval) | −13.2 (−16.0, −10.4) | −12.2 (−16.3, −8.1) | −11.9 (−34.4, +10.2) | +12.4 (−58.2, +85.1) |
| Gross / costs / funding, bp | −1.2 / 12.0 / 0.0 | −0.1 / 12.0 / 0.1 | +0.1 / 12.0 / 0.0 | +27.2 / 12.0 / 2.7 |
| Twin, bp | −12.0 | −12.0 | −12.0 | −0.3 |
| Rule − twin, bp (interval) | −1.2 (−4.0, +1.6) | −0.2 (−4.3, +3.9) | +0.1 (−22.3, +22.2) | +12.7 (−64.4, +90.2) |
| SD of net per trade, bp | 44 | 124 | 190 | 421 |
| Hit rate | 31% | 21% | 47% | 48% |
| Mean hold | 30 min | 149 min | 255 min | 24 h |
| Net by year, USDT (2020 = December only) | 2020 −1,018; 2021 −6,073; 2022 −4,040; 2023 −4,331; 2024 −4,185 | 2020 −3,386; 2021 −18,232; 2022 −15,120; 2023 −11,124; 2024 −11,694 | 2020 +179; 2021 −101; 2022 −2,494; 2023 −3,546; 2024 +165 | 2020 −135; 2021 −793; 2022 −570; 2023 +72; 2024 +4,074 |
| Worst month, USDT | 2021-02: −1,102 | 2021-01: −5,066 | 2023-01: −1,441 | 2021-06: −1,472 |
| Months positive | 1 of 49 | 1 of 49 | 18 of 49 | 25 of 49 |
| Max drawdown, USDT | 19,655 | 59,794 | 11,683 | 5,435 (54%) |

D4's positive train total comes from 2024 alone: +4,074 USDT, while 2021 and 2022 lost. That's what a noisy effect looks like.

## Cost sensitivity (test, mean net per trade in bp; pre-registered, reported, not scored)

| | D1 | D2 | D3 | D4 |
|---|---|---|---|---|
| As scored (1 bp slippage, 0.05% fee) | −13.5 | −12.1 | −22.9 | +15.3 |
| 0 bp slippage | −11.5 | −10.1 | −20.9 | +17.3 |
| 2 bp slippage | −15.5 | −14.1 | −24.9 | +13.3 |
| 0.04% fee | −11.5 | −10.1 | −20.9 | +17.3 |
| Zero cost (the gross row above) | −1.5 | −0.1 | −10.9 | +28.1 |

No cost assumption changes the sign of any rule.

## Power
The minimum detectable edge, 2.5 × SD / √trades, is about the smallest true edge a clean pass could show.
- D1 and D2 could have detected an edge of 2.5–5 bp net. Their gross edge is about zero, so these are real negatives at this precision, not a lack of data.
- D3 could detect about 20 bp. Its estimate is −23 bp, and even the top of its interval is −3.9 bp.
- D4 can only detect about 60 bp a Monday. Its point estimates are 12–15 bp net. At the test period's spread of 230 bp per Monday, a true edge of 20 bp would need about 830 Mondays to reach this precision, roughly 16 years; 30 bp would need about 370 Mondays, about 7 years. Binance's BTCUSDT perp has existed since September 2019, about 7 years. This is Claude's arithmetic after the fact, not a pre-registered number. The owner was told before the yes that D4 could detect only about 60 bp and might breach the 20% limit even with an edge.

## Code checks done on train before the test scoring
- **The twin for D1–D3 nets −12.0 bp in both periods.** That is exactly the cost, as the definition requires.
- **Trade counts match the calendar.** D1 has one trade per day (1,492 train days; 669 test days = 365 + 304), because the first half-hour return was never exactly 0. D4 has one trade per Monday (213 and 95).
- **Funding behaves as defined.** D1 pays none, because no settlement falls strictly inside 23:30–24:00. Funding is under 3 bp per trade for every rule.
- **No trade was skipped.** No perp bar is missing, so the rule "skip a trade whose exit bar is missing" never came into play. That rule would be a mild lookahead.
- **No real-data lookahead.** The train-only run (data cut at 31 Dec 2024 23:59 UTC) and the train part of the test run (data through Oct 2026) agree in every field.
- **Synthetic tests pass:** costs, the strict funding interval, a scrambled-future no-lookahead test for each rule, flat by 24:00, the twin, the equity path and the bootstrap (`tests/test_daytrade.py`; 85 of 85 at 7e6ecd9, with the code unchanged since).

## Not tested
- **Several papers' full texts weren't read**, only abstracts or summaries: Shen et al., Gao et al., De Nicola, the JRFM 2026 paper, Caporale and Plastun, and Baur et al. The rules follow those summaries.
- **D1 uses the UTC day**, not Shen et al.'s volume-based trading clock.
- **D2 uses a fixed 1x size**, not the paper's 2% volatility target with a 4x cap.
- So a fail here is a fail of these versions, not a refutation of every variant in those papers. Trying other versions now would be tuning after seeing the test.
- **Fees:** today's VIP0 taker fee (0.05%) is applied to every year. There are no maker or limit fills, no BNB discount and no fee tiers. 0.04% didn't change any sign.
- **Slippage is a flat 1 bp.** The test has no order-book depth, latency, missed fills, exchange outages, auto-deleveraging, margin calls or liquidation. At fixed notional, a real account would have been liquidated or emptied where the drawdown exceeds 100%.
- **Funding:** mark-price opens with a perp-close fallback on 3 test trades. Changes to the funding interval weren't checked beyond what the files contain.
- **Not covered at all:**
  - funding- or liquidation-conditioned rules (no hour-horizon study, and no clean USD-M liquidation series);
  - other clocks or session definitions;
  - other symbols or exchanges;
  - spot;
  - other block lengths for the bootstrap.
- **Market exposure:** D4 is long-only, so its result carries BTC's market direction on Mondays. The twin removes the average day, not the period's trend.
- **This is a backtest on history.** Live fills, future crowding and fee changes aren't in it. Even a pass would not have been advice to trade.

## Data credit and licence
All numbers are derived from Binance Vision public data (USD-M BTCUSDT 5m klines, mark-price 5m klines and funding rates). They are shared under CC BY-NC-SA 4.0 with credit to Binance Vision (Vision Dataset Terms cl. 2.4, 4.5). No Tardis or Deribit data was used.

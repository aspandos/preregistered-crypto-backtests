# Crowded-funding backtest: report (29 Nov 2026)

When perpetual funding is extreme, one side of the market is crowded, and the crowded side may get flushed. Does fading it pay after costs? Fading means a short after very positive funding (longs pay, the crowd is long) and a long after very negative funding. Eight versions were tested: six on the Binance USD-M BTCUSDT perp and two cross-sectional books on the 50 most liquid USDT perps. **No version passed.** Three fail (B1, B5, X1) and five are inconclusive (B2, B3, B4, B6, X2). The same six BTC versions on ETH and SOL, a pre-registered replication, found no pass either: one fail and five inconclusive on ETH, six fails on SOL.

The test period (1 Jan 2025 – 31 Oct 2026) was scored once. The cost is 12 bp per round trip (0.05% taker fee plus 1 bp slippage, each side), plus the funding paid or received while the position is open.

| Variant | Verdict | Test trades | Net per trade, bp (99.375% interval) | Gross before costs, bp | Funding received, bp | Rule − timing twin, bp (interval) | Max drawdown, % of capital |
|---|---|---|---|---|---|---|---|
| B1 settled rate, 24 h | **fail** | 121 | −29.4 (−88, +30) | −17.9 | +0.4 | −16.7 (−75, +42) | 48 |
| B2 24 h funding sum, 24 h | **inconclusive** | 104 | +1.2 (−62, +66) | +12.0 | +1.2 | +13.3 (−49, +78) | 27 |
| B3 24 h funding sum, 72 h | **inconclusive** | 62 | +47.3 (−84, +174) | +56.5 | +2.9 | +59.7 (−71, +187) | 28 |
| B4 7-day funding sum, 72 h | **inconclusive** | 40 | +110.1 (−0.8, +265) | +117.9 | +4.2 | +120.8 (+10, +274) | 10 |
| B5 B2 + open interest rising | **fail** | 66 | −44.2 (−130, +43) | −33.4 | +1.2 | −32.2 (−118, +54) | 32 |
| B6 B2 + top-trader ratio agrees | **inconclusive** | 98 | +3.7 (−57, +69) | +14.5 | +1.2 | +15.8 (−44, +81) | 26 |
| X1 cross-section, 24 h sum, 24 h | **fail** | 6,541 | −3.9 (−44, +29) | −23.8 | +31.9 | +16.4 (−26, +55) | 136 |
| X2 cross-section, 7-day sum, 72 h | **inconclusive** | 6,593 | +15.3 (−76, +117) | −54.1 | +81.3 | +48.9 (−27, +116) | 90 |

In plain words:
- **On BTC, fading a one-day funding extreme made about nothing.** The 24 h versions (B1, B2, B5, B6) made −33 to +15 bp before costs, so after the 12 bp cost they lose or break even. Funding barely matters on BTC: a fade received 0.4–4 bp while it held.
- **Confirmations didn't help.** B5, the version that also needs open interest to have risen, was the best of all eight on train (+78 bp, its timing-twin interval above zero). On test it lost 44 bp a trade and fails. B6, which also needs the top-trader ratio to agree, is no better than B2 without it.
- **B4 came closest, and it is still inconclusive.** Fading a week of crowded funding for three days made +110 bp a trade. It beat both twins at the registered strictness, was positive in both test years and on train, and stayed under the drawdown limit. It misses check 1: its net interval reaches −0.8 bp.
  - **It sits on a 2 bp cost edge.** At either pre-registered sensitivity cost (no slippage, or a 0.04% fee instead of 0.05%), its interval would start at +1.2 bp and it would pass all seven checks. The sensitivities are reported, never scored, so the verdict is inconclusive.
  - **The evidence around it is weak** (see "B4, a closer look"). It had 40 trades, and the best 5 made 80% of its profit. It was weak on train (+17 bp, three of four years negative) and on ETH (+16 bp), and it lost 195 bp a trade on SOL. A result that turns on 2 bp of cost and five trades is not evidence of an edge.
- **The cross-section books are funding carry with large swings, not a timing edge.** They mostly shorted meme coins with high funding (FARTCOIN, TRUMP, PIPPIN, POPCAT) and bought coins with negative funding. Prices moved against the fade (−24 and −54 bp a trade before costs). The funding collected (+32 and +81 bp) paid most or all of that back. X1 nets −3.9 bp and fails. X2 nets +15.3 bp with an interval from −76 to +117: it lost 15,129 USDT in 2025, made 25,210 in 2026, and fell 27,136 USDT (90% of its 30,000 capital) from its peak.
- **Apart from B4, costs barely matter.** For the other seven, no slippage or a 0.04% fee changes no verdict (B1 −27.4, X1 −2.0, X2 +17.3 bp). 2 bp of slippage would turn B2 (+1.2 bp) into a fail, and doubling the cross-section costs takes X2 to +3.4 bp.

The verdicts follow the bar fixed before any test number existed (`CRITERIA.md` section 12, which the owner agreed as written at about 13:18 UTC on 29 Nov 2026). Inconclusive is a valid verdict, and it is not a pass. Backtests don't count toward CRITERIA's stop rule, and since nothing passed, no paper registration is proposed. This is a historical paper test, not advice to buy or trade anything.

---

## What was tested
Everything below was fixed in `crowd/preregistration.toml` (commit 6c54a24) before any return conditional on a funding signal was computed on real data. No literature was read for it. The rules are the owner's idea written as plainly as possible, using the house method of the day-trade, pattern and S1-history studies.

- **"Extreme":** at a funding settlement, the statistic is compared with its own values at the settlements of the 90 days before (at least 200 of them). Above the 95th percentile **and above zero** means the crowd is long, and the fade is a short. Below the 5th percentile **and below zero** means the crowd is short, and the fade is a long. The inequalities are strict, so a run of settlements at the 0.01% baseline is never extreme against itself.
- **BTC versions (B1–B6), one position at a time each, 10,000 USDT notional (1x of 10,000 capital):**
  - B1: the settled rate (scaled to an 8 h interval), held 24 h.
  - B2: the sum of the rates settled in the last 24 h, held 24 h. B3: the same, held 72 h.
  - B4: the sum over the last 7 days, held 72 h.
  - B5: B2, only if open interest rose over the 24 h before. B6: B2, only if the top-trader long/short position ratio leans the crowded way (its 30-day z-score above zero for a short, below zero for a long).
  - No stop and no target: a fixed time exit only. A signal while a position is open is skipped.
- **Cross-section (X1, X2), 1,000 USDT per position:**
  - Each day at 00:00 UTC, take the top 50 eligible coins by 28-day median quote volume (the trend + ML universe rule: at least 10M USDT a day, 84 days of history; delisted coins included).
  - Short the 5 with the highest funding sum, only if above zero. Long the 5 with the lowest, only if below zero.
  - X1 uses the 24 h sum and holds 24 h (capital 10,000 USDT). X2 uses the 7-day sum and holds 72 h, so three daily cohorts overlap (capital 30,000 USDT).
- **No lookahead:**
  - Binance Vision has settled rates only, not the live predicted rate, and the rate settled at T is known only at T. A BTC signal therefore fills at the open of the 5m bar that starts at T + 5 min.
  - Open interest and the long/short ratio are read at the snapshot stamped T − 5 min, the rule `lmap.extra` uses for the map's long/short control.
  - The cross-section decides at 00:00 with the 00:00 settlement included and fills at the 01:00 open.
  - `tests/test_crowd.py` checks all three on synthetic data. A signal doesn't change when later funding is changed or cut off. Trades don't change when later prices change. A metrics value doesn't change when snapshots stamped at T or later change, and it does change when the T − 5 min snapshot changes. A cross-section pick doesn't change when funding settled after 00:00 or later prices change.
- **Fills and costs:** 1 bp adverse slippage on each fill and the 0.05% fee on both sides. Funding is paid or received at every settlement inside the hold: on BTC at the mark-price open of the 5m bar that starts at the settlement, and on the cross-section at the 1h open. The fill, funding and unit-return code is reused unchanged from the pattern study (`lmap.patterns.engine`) and the trend + ML study (`lmap.trendml.data.unit_returns`).
- **Two no-skill twins per trade:**
  - A random direction with the same entry and exit. Its expected value is minus the costs: −12.05 bp on BTC train.
  - The same direction and hold, entered right after a random settlement of the same period. For the cross-section it is the same coin on a random day it was in the universe. This twin removes the period's drift and its average funding, so only the timing of the extreme counts.
- **Periods:** train, 1 Dec 2020 – 31 Dec 2024, for code checks only, with no parameter chosen on it. Test, 1 Jan 2025 – 31 Oct 2026, scored once.
- **Inference:** a moving-block bootstrap over calendar days (30-day blocks, 10,000 reps, seed 0), with trades grouped by entry day. Intervals are 99.375%: a 5% error rate split over 8 variants (Bonferroni).
- **Data:** Binance Vision files already on disk, read in memory and never extracted. No download.
  - BTC: perp 5m klines, mark 5m klines and settled funding, through the day-trade loader. BTC settled every 8 h with no gap (7,488 settlements, 2020–2026). The perp series has no missing 5m bar. Where a funding settlement inside a trade fell on a missing mark bar, the previous perp close was used (once on test).
  - Metrics: 2,252 daily files from 1 Sep 2020, with no conflicting duplicate snapshot. Vision leaves the top-trader long/short ratio blank for most of 2022, so B6 has no train trade that year.
  - Cross-section: 1h klines and funding of the 676 symbols, through the movers loader. Zero-trade rows (1.42M, written for delisted coins) count as missing bars. 6 test entries were skipped for a missing entry bar. 6 (X1) and 15 (X2) test positions exited at the last close before a missing exit bar.

## Variants tried and every scoring run
- **Variants:** 8, one version each. No definition changed after the pre-registration. The only amendment is the owner's yes to the pass bar. The cost sensitivities were pre-registered and are reported, not scored.
- **Scoring runs:** 1 power check (random-walk returns), 1 train-only run, 1 test scoring on BTC, then 1 replication scoring each on ETH and SOL. The test scoring also recomputes train, and every train variant came out identical to the train-only run (`train_matches_train_only_run`). Logs: `crowd/power.json`, `crowd/results_train.json`, `crowd/results_test.json`, `crowd/replication_ETHUSDT.json`, `crowd/replication_SOLUSDT.json` and `out/crowd_test_runs.jsonl`.

| When (UTC, 29 Nov 2026) | Commit or event | What |
|---|---|---|
| 13:03:26 | power check | Real train funding placed the trades, random walks gave the returns (`crowd/power.json`); every parameter was already written |
| 13:07:13 | 6c54a24 | Pre-registration (definitions, costs, periods, twins, power check, proposed pass bar), code, 14 synthetic tests; `CRITERIA.md` amendment |
| 13:07:34 – 13:08:58 | train run at 6c54a24 | Code checks and the shuffled-train check; read only after the owner's answer |
| about 13:18 | owner's answer | the pass bar agreed as written, drawdown scored |
| 13:21:02 | 78caf42 | Amendment 1 and `CRITERIA.md` section 12; train results committed |
| 13:21:17 – 13:23:35 | test scoring at 78caf42 | The only BTC and cross-section test scoring; clean tree, logged |
| 13:24:12 – 13:24:35 | replication at 78caf42 | ETH, then SOL, once each, logged |

## Test details
Net and gross are in bp of the trade's notional. Per-year sums are in USDT (B: 10,000 USDT a trade, so 1 bp = 1 USDT; X: 1,000 USDT a trade).

| Variant | Checks missed | 2025 USDT | Jan–Oct 2026 USDT | Max drawdown USDT | Hit rate | Long share | Long net bp (n) | Short net bp (n) | MDE bp |
|---|---|---|---|---|---|---|---|---|---|
| B1 | 1, 2, 3, 4, 6 | −3,518 | −40 | 4,819 | 46% | 72% | −47.4 (87) | +16.6 (34) | 50 |
| B2 | 1, 2, 3, 4, 6 | −1,025 | +1,152 | 2,666 | 46% | 51% | −8.6 (53) | +11.5 (51) | 66 |
| B3 | 1, 2, 3, 6 | +1,545 | +1,390 | 2,769 | 57% | 53% | +43.3 (33) | +52.0 (29) | 133 |
| B4 | 1 | +1,785 | +2,621 | 992 | 63% | 38% | +62.7 (15) | +138.6 (25) | 129 |
| B5 | 1, 2, 3, 4, 6 | −1,620 | −1,294 | 3,181 | 47% | 48% | −87.0 (32) | −3.8 (34) | 72 |
| B6 | 1, 2, 3, 4, 6 | −907 | +1,272 | 2,548 | 46% | 52% | −4.3 (51) | +12.5 (47) | 68 |
| X1 | 1, 2, 3, 4, 5, 6 | −5,462 | +2,880 | 13,631 | 49% | 49% | −13.0 (3,205) | +4.7 (3,336) | 41 |
| X2 | 1, 2, 3, 4, 6 | −15,129 | +25,210 | 27,136 | 49% | 50% | −35.5 (3,267) | +65.2 (3,326) | 65 |

The checks are those of `CRITERIA.md` section 12: 1 net interval above zero, 2 and 3 rule minus each twin above zero, 4 both test years positive, 5 train mean above zero, 6 drawdown under 20% of capital, 7 at least 30 trades. Every variant passed check 7. MDE is the house's rough minimum detectable edge, 2.5 × sd / √n.

Sensitivity (mean net bp; reported, never scored). At slippage 0 or a 0.04% fee, B4's net interval would clear zero and it would pass (see "B4, a closer look"), and no other verdict would change. At 2 bp slippage, B2 (−0.8 bp) would turn from inconclusive to fail:

| Variant | Scored | Slippage 0 | Slippage 2 bp | Fee 0.04% | Costs × 2 (X only) |
|---|---|---|---|---|---|
| B1 | −29.4 | −27.4 | −31.4 | −27.4 | |
| B2 | +1.2 | +3.2 | −0.8 | +3.2 | |
| B3 | +47.3 | +49.3 | +45.3 | +49.3 | |
| B4 | +110.1 | +112.1 | +108.2 | +112.1 | |
| B5 | −44.2 | −42.2 | −46.1 | −42.2 | |
| B6 | +3.7 | +5.7 | +1.7 | +5.7 | |
| X1 | −3.9 | −2.0 | −5.9 | −2.0 | −15.9 |
| X2 | +15.3 | +17.3 | +13.3 | +17.3 | +3.4 |

## B4, a closer look (descriptive, not scored)
These numbers were computed after the scoring, from the same code and data. They change no verdict.
- **Cost edge.** With the same bootstrap, B4's net interval is (−0.8, +264.5) bp as scored, (+1.2, +266.5) with no slippage or with a 0.04% fee, and (−2.8, +262.6) with 2 bp slippage. The twin intervals don't move with costs (rule − direction twin +11.2 to +276.4, rule − timing twin +10.4 to +274.1). At the two cheaper sensitivity costs, all seven checks would pass. The pre-registration fixed 1 bp and 0.05% as the scored costs and the others as "reported, never scored", so the verdict stays inconclusive. B3 doesn't change under any of them.
- **Concentration.** The best 5 of the 40 trades made 3,540 of the 4,406 USDT. Without them, B4 averages +24.7 bp a trade. The two best were shorts entered three days apart, on 1 and 4 June 2026 (+1,284 and +521 USDT), and 12 trades in Apr–Jun 2026 made 2,720 USDT.
- **Shorts carried it.** The 25 shorts (crowded longs) averaged +138.6 bp, and the 15 longs +62.7 bp.
- **Train was weak.** On 2021–2024 B4 made +17.1 bp a trade over 89 trades, with an interval from −151 to +206. Three of the four years were negative (2021 −155, 2023 −639, 2024 −2,589 USDT), and the drawdown reached 60% of capital.
- **The replication disagrees.** The same rule made +15.8 bp on ETH (37 trades, inconclusive) and −194.8 bp on SOL (47 trades, fail).
- **Power.** On random walks, B4 found a planted edge of 200 bp only 55% of the time (`crowd/power.json`). It is the least powerful of the eight, so a mean of this size from 40 trades is not unusual by luck either.
- **A forward test isn't practical.** B4 trades about 22 times a year, so new data would take well over a year to reach the 30-trade floor. Re-running other versions of it (other windows, holds or percentiles) on the 2025–26 test period would be tuning after seeing it.

## Train and the shuffled-train check (code checks, committed before the test)
Train, 1 Dec 2020 – 31 Dec 2024 (bp per trade, 99.375% intervals):

| Variant | Trades | Net (interval) | Rule − timing twin (interval) | Max drawdown % |
|---|---|---|---|---|
| B1 | 260 | +43.8 (−17, +111) | +53.8 (−4, +119) | 38 |
| B2 | 208 | +37.9 (−27, +111) | +49.8 (−12, +119) | 36 |
| B3 | 110 | +47.4 (−101, +199) | +54.1 (−89, +200) | 43 |
| B4 | 89 | +17.1 (−151, +206) | +41.0 (−123, +220) | 60 |
| B5 | 134 | +78.3 (−7, +183) | +90.5 (+8, +192) | 23 |
| B6 | 157 | +20.1 (−60, +118) | +34.2 (−43, +129) | 36 |
| X1 | 12,351 | −2.0 (−22, +15) | +6.8 (−11, +24) | 103 |
| X2 | 12,506 | +17.2 (−36, +64) | +21.8 (−26, +68) | 75 |

- **Trade counts** match the power check on the same funding (B1 260, B2 208, B3 110, B4 89, B5 134, B6 157; X 12,351 and 12,506 against 12,359 and 12,516 picks before the missing-entry-bar skips).
- **The random-direction twin** nets −12.05 bp on every BTC variant and −12.0 on the cross-section, which is minus the costs.
- **Equity:** the end value equals capital plus the total net for every variant.
- **Shuffled train:** prices' log returns were permuted (BTC 5m; each coin's 1h), with funding, volumes and metrics kept. No rule-minus-timing-twin interval is above zero (BTC −64 to +110 bp; X +2.0 and +4.6 bp). Real and shuffled B2 happen to have the same mean gross (44.2 bp), but their per-trade returns are uncorrelated (r = 0.03), so the shuffle works.
- **What train foretold:** the 24 h BTC fades looked positive on train (+20 to +78 bp), with the best of them, B5, close to the bar there. On test they made −44 to +4 bp. Train was used for code checks only, and the test period is where the verdict comes from.

## Power, before the test (`crowd/power.json`)
Real train funding placed the trades over the last 669 days of train, and random walks gave the returns (BTC at 2.3% a day; coins at 5% a day with a 0.5 market correlation). With no planted edge, no seed passed for any variant.

| Variant | Trades in 669 days | Share passing checks 1–3 at a planted edge of 50 / 100 / 200 bp | Actual test trades |
|---|---|---|---|
| B1 | 128 | 0.15 / 1.00 / 1.00 | 121 |
| B2 | 95 | 0.20 / 0.85 / 1.00 | 104 |
| B3 | 51 | 0.00 / 0.15 / 0.65 | 62 |
| B4 | 40 | 0.05 / 0.05 / 0.55 | 40 |
| B5 | 59 | 0.15 / 0.65 / 1.00 | 66 |
| B6 | 85 | 0.25 / 0.85 / 1.00 | 98 |
| X1 | 5,710 | check 1 at 25 / 50 / 100 bp: 0.20 / 1.00 / 1.00 | 6,541 |
| X2 | 5,802 | check 1 at 25 / 50 / 100 bp: 0.10 / 0.85 / 1.00 | 6,593 |

The test counts came out close to the power check. Real returns have fatter tails and volatility clusters than the random walks, and the real cross-section's per-trade spread (1,310 and 2,113 bp) was much larger than the synthetic 502 and 865 bp. Real power was therefore lower than the table says, especially for X.

## Replication on ETH and SOL
Pre-registered: B1–B6 unchanged on the ETHUSDT and SOLUSDT perps, the same periods, scored once per symbol. It is a replication, not extra tries: outside the 8-way split, and unable to turn a BTC fail or inconclusive into a pass. ETH and SOL metrics start on 1 Dec 2021, so B5 and B6 have shorter train periods there.

| Variant | ETH verdict | ETH test trades | ETH net bp (interval) | SOL verdict | SOL test trades | SOL net bp (interval) |
|---|---|---|---|---|---|---|
| B1 | fail | 109 | −66.7 (−172, +45) | fail | 88 | −42.5 (−154, +80) |
| B2 | inconclusive | 93 | +5.0 (−99, +127) | fail | 101 | −68.4 (−183, +36) |
| B3 | inconclusive | 60 | +41.2 (−170, +257) | fail | 66 | −128.9 (−391, +94) |
| B4 | inconclusive | 37 | +15.8 (−281, +314) | fail | 47 | −194.8 (−426, +60) |
| B5 | inconclusive | 52 | +20.3 (−159, +207) | fail | 67 | −18.5 (−202, +163) |
| B6 | inconclusive | 82 | +29.2 (−85, +162) | fail | 92 | −51.5 (−166, +58) |

None of ETH's inconclusives is close: every interval spans several hundred bp. On SOL every version lost money, on train too for B1–B4 and B6.

## Disclosures
- The carry study had read BTC funding levels for 2019–2026 (mean annualized funding 16.4% in 2019–2022, 7.2% in 2023–2026), and the trend + ML study used 1-day and 7-day funding as model features on the coin cross-section, with its test results seen. Recent live funding readings had been seen. None of these conditions a return on a funding extreme, which is what this study does.
- The 2025–26 test period had already been scored by the day-trade, pattern, S1, movers and trend + ML studies, and their aggregate results were known. The analyst's training data covers BTC prices of 2025 and part of 2026.
- For the power check, the signal was computed on train funding and metrics after every parameter was written. No real return entered it.
- The owner answered the pass-bar question while the train run was finishing. Its numbers hadn't been read in the session or shown to the owner.

## Not tested
- **The live predicted funding rate**, or entries before the settlement. Vision has settled rates only.
- **Other exits:** stops, targets, or exiting when funding normalizes. Only fixed 24 h and 72 h holds were tested.
- **Other thresholds and windows** (99th percentile, a 365-day reference, absolute levels). Trying them on the 2025–26 test period now would be tuning after seeing it.
- **The retail long/short account ratio and the taker buy/sell ratio** in the same metrics files, as confirmations.
- **Realistic costs for small coins.** The cross-section uses the flat 12 bp. The movers study's volume-based impact model wasn't applied, and the meme coins these books trade most would cost more. Costs × 2 is reported as a sensitivity.
- **Fills during liquidation cascades.** Slippage at funding extremes is likely above 1 bp.
- **Cross-section books on ETH and SOL** don't apply. No cross-section replication was registered.
- **No independent lookahead review.** There was no second Claude read and no local-model pass, only the synthetic tests and this session's own read before the test scoring.
- **Exchange risk:** auto-deleveraging, funding caps and interval changes on small coins, and exchange failure are not modelled.

Derived from Binance Vision data, CC BY-NC-SA 4.0, credit Binance Vision. No Tardis or Deribit data was used.

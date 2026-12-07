# ETH and SOL: BTC's three historical studies, run again the same way

Research only, on historical data with simulated money. Nothing here is advice to buy, sell or trade anything. Definitions: [`alt/preregistration.toml`](preregistration.toml), committed in b52d260 (28 Nov 2026, 13:43 UTC) before any ETH or SOL file was downloaded. It applies BTC's definitions unchanged; only start dates, the map's train period and its price grid differ, because the data does. Derived figures are CC BY-NC-SA 4.0, with credit to Binance Vision (data.binance.vision).

## Verdicts

| Study | Test | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|---|
| Liquidation map | H1 magnet | **inconclusive** (3 of 6 sets beat) | **inconclusive** (0 of 6 sets beat) | **inconclusive** (0 of 6 sets beat) |
| Liquidation map | H2 volatility | **fail** (0 of 6 sets beat) | **fail** (0 of 6 sets beat) | **fail** (0 of 6 sets beat) |
| Day-trade | D1 first→last half-hour | **fail** (-13.5 bp/trade) | **fail** (-11.6 bp/trade) | **fail** (-10.8 bp/trade) |
| Day-trade | D2 noise-area momentum | **fail** (-12.1 bp/trade) | **fail** (-6.8 bp/trade) | **fail** (-13.7 bp/trade) |
| Day-trade | D3 fade a 2-sigma 4 h move | **fail** (-22.9 bp/trade) | **fail** (-17.7 bp/trade) | **fail** (-28.7 bp/trade) |
| Day-trade | D4 Monday long | **inconclusive** (+15.3 bp/trade) | **inconclusive** (+1.8 bp/trade) | **fail** (-27.8 bp/trade) |
| Funding carry, 2x | (a) always on | **fail** (+3.94% held-out CAGR) | **fail** (+3.70% held-out CAGR) | **fail** (+2.19% held-out CAGR) |
| Funding carry, 2x | (b) on/off, BTC's θ and N | **fail** (+4.07% held-out CAGR) | **fail** (+3.97% held-out CAGR) | **fail** (+2.87% held-out CAGR) |

Bars, unchanged from BTC: map, CRITERIA.md section 1 (all six assumption sets must beat the baseline on the test period, with a clean shuffled-data check and the planted magnet found); day-trade, section 5 (net per trade and rule minus twin both above zero at 98.75%, both test years positive, train mean positive, drawdown under 20%); carry, section 3 (positive in at least 5 of 7 years, held-out positive and at least 5% a year, no liquidation at 2x). Map, day-trade test period: 2025-01-01 to 2026-10-31. Carry held-out: 2023-01-01 to 2026-10-31. BTC's row uses its existing files; its map verdict comes from the same mechanical rule as ETH's and SOL's.

In plain words:

- **Map, H1.** No ETH or SOL set beats the distance baseline on the test period. BTC's high-leverage test effect (+14.2 pp, +18.9 pp) doesn't carry over: ETH gives -10.5 pp and -7.8 pp, SOL -2.5 pp and -4.4 pp. The verdict is still inconclusive, not fail, because the planted magnet was missed in some sets: the test can't rule out a weak effect.
- **Map, H2.** Cluster density near price adds nothing to the volatility controls on any of the three symbols.
- **Day-trade.** D1 and D2 have gross edges within about 5 bp of zero, so they lose roughly the 12 bp cost on every symbol. D3 loses more than the cost on all three. D4 (Monday long) is inconclusive on BTC and ETH and fails on SOL (its mean is below zero); with 95 test Mondays it can only detect an edge of about 60 to 120 bp.
- **Carry.** Every variant fails the 5% held-out floor. ETH (+3.70% and +3.97%) is close to BTC; SOL is lower (+2.19% and +2.87%) and had negative funding on average before 2023. No book was liquidated.

Of the 16 new verdicts (8 per symbol), 0 are passes. So the stricter three-symbol check the pre-registration describes for a pass isn't needed.

## 1. Liquidation map (H1 magnet, H2 volatility)

Same map, rules, six assumption sets, bootstraps and seeds as BTC. Binance Vision's open-interest files for ETH and SOL start on 2021-12-01, so the map burns in until 2022-02-28 and the train period is 2022-03-01 to 2024-12-31 (BTC: 2020-12-01 to 2024-12-31). The test period is the same. The maintenance margin stays at BTC's 0.4%; ETH's and SOL's own tier tables weren't checked.

| | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| H1 verdict | inconclusive: the planted magnet was missed in 5 of 6 sets (too little power) | inconclusive: the planted magnet was missed in 3 of 6 sets (too little power) | inconclusive: the planted magnet was missed in 3 of 6 sets (too little power) |
| H1 sets beating the baseline (test) | 3 of 6 | 0 of 6 | 0 of 6 |
| H1 sets with too few samples (test) | 4 of 6 | 4 of 6 | 6 of 6 |
| H1 resolved test samples per set | 16, 22, 1, 0, 563, 551 | 62, 64, 20, 14, 347, 359 | 39, 36, 18, 20, 342, 326 |
| H1 excess hit rate, default_taker, test [95% CI] | +35.3 pp [+21.5 pp, +44.6 pp], n = 16 | -16.8 pp [-32.3 pp, +12.5 pp], n = 62 | +8.4 pp [-14.1 pp, +28.3 pp], n = 39 |
| H1 excess hit rate, default_taker, train | +10.5 pp [-2.3 pp, +21.1 pp], n = 344 | -1.5 pp [-17.0 pp, +14.6 pp], n = 252 | +6.9 pp [-3.2 pp, +16.4 pp], n = 204 |
| H1 excess hit rate, high_lev_taker, test [95% CI] | +14.2 pp [+6.3 pp, +22.4 pp], n = 563 | -10.5 pp [-18.0 pp, +0.2 pp], n = 347 | -2.5 pp [-15.5 pp, +11.3 pp], n = 342 |
| H1 excess hit rate, high_lev_taker, train | -1.5 pp [-5.7 pp, +3.1 pp], n = 2441 | +1.6 pp [-3.5 pp, +6.5 pp], n = 1435 | +0.6 pp [-3.9 pp, +4.3 pp], n = 919 |
| H1 excess hit rate, high_lev_even, test [95% CI] | +18.9 pp [+10.9 pp, +26.4 pp], n = 551 | -7.8 pp [-15.0 pp, +2.2 pp], n = 359 | -4.4 pp [-14.2 pp, +5.8 pp], n = 326 |
| H1 excess hit rate, high_lev_even, train | -1.5 pp [-5.8 pp, +2.9 pp], n = 2463 | +3.3 pp [-1.3 pp, +8.1 pp], n = 1421 | -1.8 pp [-6.5 pp, +2.0 pp], n = 855 |
| Planted magnet ×1 found (pre-registered power check) | 1 of 6 sets | 3 of 6 sets | 3 of 6 sets |
| Planted ×3 / ×10 found (power curve, context) | 5 / 6 of 6 | 3 / 4 of 6 | 4 / 5 of 6 |
| Shuffled-data null clean, H1 / H2 | 6 / 6 of 6 | 6 / 6 of 6 | 6 / 6 of 6 |
| H2 verdict | fail: 0 of 6 sets beat the controls; null clean in 6 of 6 | fail: 0 of 6 sets beat the controls; null clean in 6 of 6 | fail: 0 of 6 sets beat the controls; null clean in 6 of 6 |
| H2 MSE reduction, default_taker, test [95% CI] | +0.66% [-0.81%, +2.21%], 669 days | -0.23% [-0.58%, +0.16%], 669 days | -0.21% [-0.62%, +0.29%], 669 days |
| H2 MSE reduction, default_taker, train | +0.64% [-0.07%, +1.39%] | -0.14% [-0.71%, +0.43%] | -0.05% [-0.50%, +0.39%] |
| Validity (context): OI drop in bars reaching a notable band vs same-size bars, default_taker | -4.2 bp [-18.2, +11.6] | -6.2 bp [-14.7, +4.3] | -12.7 bp [-20.0, -4.1] |
| Validity (context): COIN-M liquidation seconds per crossing bar, extra vs controls, default_taker | +8.32 [+5.50, +10.43] (control 6.95) | +3.24 [+1.94, +4.78] (control 4.96) | +3.25 [+2.31, +3.81] (control 1.53) |

- ETHUSDT price grid 10 to 100000: the lowest possible long level was 705.9 and the highest short level 5929, so no level fell off the grid.
- SOLUSDT price grid 0.1 to 10000: the lowest possible long level was 6.253 and the highest short level 353.5, so no level fell off the grid.
- Power: H1 needs the planted magnet to be found before a null result means anything. Where it is missed, the verdict is inconclusive, not fail, as for BTC. H2 has no planted check (synthetic.py plants an H1 magnet only).

Per assumption set, test period:

| Symbol | Set | H1 excess [95% CI] | n | Too few samples | H2 MSE reduction [95% CI] |
|---|---|---|---|---|---|
| BTCUSDT | default_taker | +35.3 pp [+21.5 pp, +44.6 pp] | 16 | yes | +0.66% [-0.81%, +2.21%] |
| BTCUSDT | default_even | +7.4 pp [-29.6 pp, +47.8 pp] | 22 | yes | +0.67% [-0.78%, +2.23%] |
| BTCUSDT | low_lev_taker | -44.3 pp [-44.3 pp, -44.3 pp] | 1 | yes | +0.97% [-0.64%, +2.58%] |
| BTCUSDT | low_lev_even | – [–, –] | 0 | yes | +0.97% [-0.65%, +2.59%] |
| BTCUSDT | high_lev_taker | +14.2 pp [+6.3 pp, +22.4 pp] | 563 | no | +0.25% [-1.02%, +1.67%] |
| BTCUSDT | high_lev_even | +18.9 pp [+10.9 pp, +26.4 pp] | 551 | no | +0.28% [-0.98%, +1.69%] |
| ETHUSDT | default_taker | -16.8 pp [-32.3 pp, +12.5 pp] | 62 | yes | -0.23% [-0.58%, +0.16%] |
| ETHUSDT | default_even | -11.1 pp [-28.6 pp, +19.0 pp] | 64 | yes | -0.21% [-0.58%, +0.19%] |
| ETHUSDT | low_lev_taker | -42.9 pp [-49.8 pp, -37.0 pp] | 20 | yes | -0.27% [-0.73%, +0.22%] |
| ETHUSDT | low_lev_even | -31.3 pp [-45.6 pp, -9.3 pp] | 14 | yes | -0.26% [-0.69%, +0.19%] |
| ETHUSDT | high_lev_taker | -10.5 pp [-18.0 pp, +0.2 pp] | 347 | no | -0.10% [-1.02%, +0.64%] |
| ETHUSDT | high_lev_even | -7.8 pp [-15.0 pp, +2.2 pp] | 359 | no | -0.08% [-1.11%, +0.73%] |
| SOLUSDT | default_taker | +8.4 pp [-14.1 pp, +28.3 pp] | 39 | yes | -0.21% [-0.62%, +0.29%] |
| SOLUSDT | default_even | +7.1 pp [-15.2 pp, +27.9 pp] | 36 | yes | -0.20% [-0.65%, +0.33%] |
| SOLUSDT | low_lev_taker | -14.8 pp [-41.9 pp, +10.7 pp] | 18 | yes | -0.20% [-0.52%, +0.13%] |
| SOLUSDT | low_lev_even | -19.3 pp [-47.3 pp, +8.3 pp] | 20 | yes | -0.20% [-0.54%, +0.15%] |
| SOLUSDT | high_lev_taker | -2.5 pp [-15.5 pp, +11.3 pp] | 342 | yes | -0.20% [-0.62%, +0.29%] |
| SOLUSDT | high_lev_even | -4.4 pp [-14.2 pp, +5.8 pp] | 326 | yes | -0.21% [-0.66%, +0.34%] |

## 2. Day-trade rules D1–D4

Same four rules and parameters, 10,000 USDT at 1x, 0.05% taker fee and 1 bp slippage per side (12 bp a round trip) plus funding, flat by 24:00 UTC. Train 2020-12-01 to 2024-12-31 (code checks only), test 2025-01-01 to 2026-10-31, 98.75% intervals from a 7-day block bootstrap.

| Rule | Symbol | Verdict | Test trades | Net bp/trade [98.75%] | Gross bp | Rule − twin bp [98.75%] | 2025 / 2026 USDT | Max DD | Train net bp | Min detectable edge bp | Net at 2 bp slippage |
|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 first→last half-hour | BTCUSDT | fail | 669 | -13.5 [-16.4, -11.1] | -1.5 | -1.5 [-4.4, +0.9] | -4,279 / -4,719 | 90.5% | -13.2 | 3 | -15.5 |
| D1 first→last half-hour | ETHUSDT | fail | 669 | -11.6 [-15.3, -8.0] | +0.4 | +0.4 [-3.3, +4.0] | -3,159 / -4,571 | 79.1% | -11.8 | 4 | -13.6 |
| D1 first→last half-hour | SOLUSDT | fail | 663 | -10.8 [-14.9, -6.6] | +1.2 | +1.2 [-2.9, +5.4] | -3,323 / -3,865 | 75.4% | -10.9 | 5 | -12.8 |
| D2 noise-area momentum | BTCUSDT | fail | 2205 | -12.1 [-16.2, -7.4] | -0.1 | -0.1 [-4.2, +4.6] | -17,754 / -8,916 | 271.3% | -12.2 | 5 | -14.1 |
| D2 noise-area momentum | ETHUSDT | fail | 2074 | -6.8 [-13.4, +0.8] | +5.2 | +5.2 [-1.4, +12.8] | -7,592 / -6,547 | 171.1% | -10.7 | 8 | -8.8 |
| D2 noise-area momentum | SOLUSDT | fail | 2264 | -13.7 [-20.3, -6.0] | -1.7 | -1.7 [-8.3, +6.0] | -18,656 / -12,439 | 329.0% | -11.4 | 8 | -15.7 |
| D3 fade a 2-sigma 4 h move | BTCUSDT | fail | 222 | -22.9 [-45.2, -3.9] | -10.9 | -10.9 [-33.2, +8.1] | -2,578 / -2,507 | 56.6% | -11.9 | 20 | -24.9 |
| D3 fade a 2-sigma 4 h move | ETHUSDT | fail | 231 | -17.7 [-49.6, +17.9] | -5.7 | -5.7 [-37.6, +29.9] | -2,320 / -1,758 | 55.4% | -18.7 | 31 | -19.7 |
| D3 fade a 2-sigma 4 h move | SOLUSDT | fail | 222 | -28.7 [-68.4, +6.9] | -16.7 | -16.7 [-56.4, +18.9] | -3,163 / -3,210 | 74.2% | +17.3 | 35 | -30.7 |
| D4 Monday long | BTCUSDT | inconclusive | 95 | +15.3 [-39.6, +73.0] | +28.1 | +34.1 [-26.0, +94.6] | -775 / +2,229 | 21.6% | +12.4 | 59 | +13.3 |
| D4 Monday long | ETHUSDT | inconclusive | 95 | +1.8 [-91.8, +93.7] | +14.5 | +17.9 [-88.3, +121.5] | -3,447 / +3,620 | 42.0% | +23.2 | 95 | -0.2 |
| D4 Monday long | SOLUSDT | fail | 95 | -27.8 [-144.8, +78.2] | -15.8 | -13.4 [-149.4, +109.5] | -5,744 / +3,099 | 65.9% | +23.4 | 117 | -29.8 |

The minimum detectable edge is 2.5 × sd / √n: a smaller true edge would usually go unseen. SOL's book is thinner than BTC's, so the 2 bp column matters more there; it is reported, never scored.

## 3. Funding carry (long spot, short USD-M perp)

Same books, fees, margin and rebalance rule. Variant (b) uses BTC's threshold and N (θ = 0.0034/90 per 8 h, N = 9), not re-tuned. Without the REST data BTC used for late 2019, ETH starts on 2020-01-01 (BTC's own fallback) and SOL at its first funding after listing.

| | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| Study period | 2019-09-10 00:00 to 2026-11-01 00:00 | 2020-01-01 00:00 to 2026-11-01 00:00 | 2020-09-15 00:00 to 2026-11-01 00:00 |
| Funding, mean annualized on notional: before 2023 / held-out | +16.4% / +7.2% | +21.9% / +7.3% | -5.6% / +3.9% |
| Longest run of negative funding (payments) | 24 | 25 | 53 |
| (a) verdict | fail | fail | fail |
| (a) held-out CAGR, 2x | +3.94% | +3.70% | +2.19% |
| (a) years positive, 2020–2026 | 7 of 7 | 7 of 7 | 4 of 7 |
| (a) yearly returns, 2x | 2019 +1.1%, 2020 +10.1%, 2021 +19.2%, 2022 +1.2%, 2023 +2.1%, 2024 +6.5%, 2025 +2.8%, 2026 +0.9% | 2020 +16.0%, 2021 +24.2%, 2022 +0.5%, 2023 +1.9%, 2024 +5.1%, 2025 +1.8%, 2026 +0.5% | 2020 -0.7%, 2021 +17.9%, 2022 -1.0%, 2023 +0.6%, 2024 +5.5%, 2025 +0.2%, 2026 -0.0% |
| (a) liquidations at 2x / top-ups / resizes | 0 / 15 / 9 | 0 / 23 / 12 | 0 / 23 / 19 |
| (a) liquidations at 1x / 3x | 0 / 0 | 0 / 0 | 0 / 0 |
| (a) max drawdown / worst month, 2x | 2.0% / 2026-04 -0.1% | 5.3% / 2022-09 -0.3% | 7.7% / 2022-03 -1.6% |
| (a) two-month windows, held-out, p10 / median / p90 | -0.1% / +2.3% / +7.9% | +0.0% / +2.0% / +8.8% | -3.1% / +0.8% / +8.1% |
| (b) verdict | fail | fail | fail |
| (b) held-out CAGR, 2x | +4.07% | +3.97% | +2.87% |
| (b) years positive, 2020–2026 | 7 of 7 | 7 of 7 | 5 of 7 |
| (b) yearly returns, 2x | 2019 +0.7%, 2020 +11.2%, 2021 +19.6%, 2022 +1.4%, 2023 +4.5%, 2024 +7.2%, 2025 +2.8%, 2026 +1.3% | 2020 +15.6%, 2021 +24.7%, 2022 +0.7%, 2023 +4.9%, 2024 +7.4%, 2025 +2.6%, 2026 +0.9% | 2020 -0.4%, 2021 +19.9%, 2022 +0.9%, 2023 +3.1%, 2024 +8.0%, 2025 -0.5%, 2026 +0.5% |
| (b) liquidations at 2x / top-ups / resizes | 0 / 29 / 18 | 0 / 36 / 23 | 0 / 49 / 31 |
| (b) liquidations at 1x / 3x | 0 / 0 | 0 / 0 | 0 / 0 |
| (b) max drawdown / worst month, 2x | 2.2% / 2020-04 -0.2% | 4.8% / 2022-09 -0.1% | 9.1% / 2025-10 -0.7% |
| (b) two-month windows, held-out, p10 / median / p90 | -0.1% / +2.2% / +7.9% | -0.1% / +1.9% / +8.7% | -1.5% / +0.7% / +8.0% |
| Margin a never-topped-up short needed (× notional) | 7.97 (worst 2025-10-06 18:55) | 30.18 (worst 2021-11-10 14:15) | 77.77 (worst 2025-01-19 11:15) |

The mean annualized funding line is BTC's formula, mean rate × 3 × 365.25. SOL was at times settled more often than every 8 h, so that line is approximate for SOL; the returns come from the actual payments.

Auto-deleveraging, exchange failure, frozen withdrawals and tax aren't modelled, as for BTC.

## Data and scoring runs

- ETHUSDT: 2,598 Binance Vision zips, 109.1 MB, every one SHA-256 checked ({'ok': 2598}; 0 failures). They stay on this PC (Vision Dataset Terms cl. 4.3).
  Map frame: 517,248 5m bars, 2021-12-01 to 2026-10-31; missing bars: klines 0, mark 870, OI 356; OI alignment peak at lag 0: True.
  Carry start: 2020-01-01T00:00:00Z; 446 spot and 0 perp 5m bars missing before 2023 (last close carried forward, as for BTC).
- SOLUSDT: 2,547 Binance Vision zips, 89.3 MB, every one SHA-256 checked ({'ok': 2547}; 0 failures). They stay on this PC (Vision Dataset Terms cl. 4.3).
  Map frame: 517,248 5m bars, 2021-12-01 to 2026-10-31; missing bars: klines 1440, mark 869, OI 359; OI alignment peak at lag 0: True. Days with no perp klines in Vision's files: 2022-02-26, 2022-02-27, 2022-02-28, 2022-04-01, 2022-04-02 (left missing, as BTC's rules say).
  Carry start: 2020-09-15T00:00:00Z; 267 spot and 1440 perp 5m bars missing before 2023 (last close carried forward, as for BTC).

Every held-out scoring, from `alt/test_runs.jsonl`:

| UTC | Symbol | Study | Event | Commit | Uncommitted files | Note |
|---|---|---|---|---|---|---|
| 2026-11-28T15:03:18Z | ETHUSDT | map | started | 32d5221 | none | First and only held-out scoring of map on ETHUSDT (alt/preregistration.toml). |
| 2026-11-28T15:03:19Z | ETHUSDT | map | finished | 32d5221 | none |  |
| 2026-11-28T15:03:19Z | ETHUSDT | daytrade | started | 32d5221 | none | First and only held-out scoring of daytrade on ETHUSDT (alt/preregistration.toml). |
| 2026-11-28T15:03:22Z | ETHUSDT | daytrade | finished | 32d5221 | none |  |
| 2026-11-28T15:03:23Z | ETHUSDT | carry | started | 32d5221 | none | First and only held-out scoring of carry on ETHUSDT (alt/preregistration.toml). |
| 2026-11-28T15:03:26Z | ETHUSDT | carry | crashed | 32d5221 | none |  |
| 2026-11-28T15:04:06Z | ETHUSDT | carry | started | a37f767 | none | Rerun after the crash at 15:03:26 UTC: out/alt/ETHUSDT/carry/ didn't exist, so score_all failed saving variant (a)'s NAV after computing it in memory; nothing was printed or written. Fix a37f767 creates the folder, as lmap.carry's run() does for BTC. No method change. |
| 2026-11-28T15:04:20Z | ETHUSDT | carry | finished | a37f767 | none |  |
| 2026-11-28T15:04:22Z | SOLUSDT | map | started | a37f767 | none | First and only held-out scoring of map on SOLUSDT (alt/preregistration.toml). |
| 2026-11-28T15:04:22Z | SOLUSDT | map | finished | a37f767 | none |  |
| 2026-11-28T15:04:23Z | SOLUSDT | daytrade | started | a37f767 | none | First and only held-out scoring of daytrade on SOLUSDT (alt/preregistration.toml). |
| 2026-11-28T15:04:25Z | SOLUSDT | daytrade | finished | a37f767 | none |  |
| 2026-11-28T15:04:27Z | SOLUSDT | carry | started | a37f767 | none | First and only held-out scoring of carry on SOLUSDT (alt/preregistration.toml). |
| 2026-11-28T15:04:40Z | SOLUSDT | carry | finished | a37f767 | none |  |

## How the extra tests count

- per symbol: H1, H2, D1, D2, D3, D4, carry (a), carry (b) = 8 verdicts; 16 for ETH and SOL together. Every one is in the tables above, whatever its outcome.
- They are replications, not variants: no definition changed, so they don't count toward the BTC backtest's cap of 10 variants or the day-trade limit of 4 rules, and they don't touch the paper stop rule.
- Each test keeps BTC's level. Across three symbols, a pass on at least one by luck is about three times as likely as for one. A pass on one symbol confirms nothing for another, or for BTC.

## Not tested

- ETH's and SOL's own maintenance-margin tiers and maximum leverage: BTC's 0.4% and its 5–100x tiers are used.
- Real fills on ETH or SOL books: slippage is BTC's 1 bp per side.
- The map's extra checks (top-trader long/short crowding, DVOL), the CoinGlass comparison and the Tardis validity cross-check were not run for ETH or SOL.
- ETH and SOL carry before 2020 (BTC's late-2019 REST months have no ETH or SOL equivalent here).
- Exchange failure, auto-deleveraging, withdrawal freezes and tax.


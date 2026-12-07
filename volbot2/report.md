# volbot2: cheaper ways to trade the volbot D_hold signal (train run)

Pre-registered in `volbot2/preregistration.toml` (commit 9583aeb) before any number below. Train run 2026-11-29T16:51:32Z at commit 7329169, 13 min. Paper only, not advice to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0. Every train number is development, not evidence: volbot chose its setting on 2024, and its train results shaped these versions.

## The answer in one screen

Per trade, in bp of 1,000 USDT. Costs = fees + slippage. Funding is received (+) or paid (−). Net − twin is per attempt (for the maker versions an unfilled attempt counts 0 for the version and its twin). Intervals are 99.17% (5% over the 6 versions), from a 7-day block bootstrap over calendar days. MDE80 is the smallest edge the period detects 80% of the time. For the maker versions, Trades shows filled of attempted.

| Version, period | Trades | Gross | Costs | Funding | Net [99.17%] | Net − twin [99.17%] | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|
| mkt_taker (BTC+ETH, taker, 4 h), 2022–23 | 1,634 | -6.7 | 14.3 | +0.0 | **-21.0** [-36.4, -5.2] | -6.7 [-22.1, +9.1] | 20 |
| mkt_taker (BTC+ETH, taker, 4 h), 2024 | 602 | +6.0 | 14.2 | +0.3 | **-7.9** [-26.8, +10.8] | +6.3 [-12.5, +25.0] | 25 |
| mkt_maker (BTC+ETH, maker entry, 4 h), 2022–23 | 1,627 of 1,637 | -7.5 | 9.1 | +0.0 | **-16.6** [-32.1, -0.8] | -6.8 [-22.4, +8.8] | 20 |
| mkt_maker (BTC+ETH, maker entry, 4 h), 2024 | 600 of 603 | +5.8 | 9.1 | +0.3 | **-3.0** [-21.9, +15.8] | +6.4 [-12.4, +24.9] | 25 |
| xs_strong (|m| >= 2x cost, 4 h), 2022–23 | 40,430 | +9.0 | 19.1 | +0.4 | **-9.6** [-27.1, +4.3] | +9.5 [-7.5, +23.3] | 21 |
| xs_strong (|m| >= 2x cost, 4 h), 2024 | 22,150 | +39.5 | 20.2 | -0.1 | **+19.2** [-8.1, +47.5] | +39.4 [+12.0, +67.9] | 38 |
| xs_maker (D_hold's entries, maker entry), 2022–23 | 80,688 of 82,527 | +4.5 | 11.3 | +0.2 | **-6.6** [-17.1, +2.6] | +8.0 [-1.0, +16.6] | 12 |
| xs_maker (D_hold's entries, maker entry), 2024 | 45,322 of 46,008 | +20.8 | 11.8 | -0.0 | **+8.9** [-5.1, +23.8] | +23.0 [+9.2, +37.6] | 20 |
| xs_hold12 (12 h model and hold), 2022–23 | 46,710 | +12.1 | 18.6 | +0.2 | **-6.3** [-21.0, +7.5] | +12.3 [-2.5, +26.1] | 19 |
| xs_hold12 (12 h model and hold), 2024 | 27,690 | +44.9 | 19.7 | +0.2 | **+25.4** [-2.7, +59.1] | +45.1 [+16.8, +79.1] | 40 |
| xs_hold24 (24 h model and hold), 2022–23 | 30,038 | +10.6 | 18.7 | -0.6 | **-8.7** [-44.7, +24.5] | +10.0 [-25.9, +43.3] | 45 |
| xs_hold24 (24 h model and hold), 2024 | 18,863 | +54.4 | 19.8 | +0.8 | **+35.4** [-10.2, +88.8] | +55.1 [+9.6, +108.8] | 66 |

**Does any version clear costs on train? No.** No version has a mean net above zero in both 2022–23 and 2024 with the other gate checks.

In plain words:

- **Maker entries** fill 98% of D_hold's signals under the strict rule. They cut costs from 19.0 to 11.5 bp a trade, but the fills pick the trades that go wrong, so gross falls from +13.6 to +10.4 bp: net -5.3 becomes -1.0 bp (2022–24).
- **Every volatile-coin version loses in 2022–23 and wins in 2024** (xs_strong -9.6 / +19.2, xs_maker -6.6 / +8.9, xs_hold12 -6.3 / +25.4, xs_hold24 -8.7 / +35.4 bp), and no 2024 net interval is above zero. 2024 is the year volbot chose its setting on, and the models' 2022–23 correlations are about +0.02, against about +0.09 in 2024.
- **Market timing through BTC and ETH doesn't carry over:** net − twin -3.2 bp a trade (2022–24), so the hour signal that the alt rows share isn't a BTC/ETH signal at these costs.
- **Longer holds raise gross most, but in bursts:** xs_hold12 by year +6.3, -17.5, +25.4 bp, timing twin -1.3 bp; xs_hold24 by year +16.6, -30.7, +35.4 bp, timing twin -0.9 bp. The same coin and direction at a random hour of the day keeps 72% and 66% of the edge over the random-direction twin, so most of it is the coin-day's direction, not the hour.
- **Seen read (2025 – Oct 2026, not evidence):** mkt_taker +13.0 / -14.7, mkt_maker +16.7 / -18.9, xs_strong -13.1 / -10.5, xs_maker -6.4 / -12.8, xs_hold12 +9.7 / -13.9, xs_hold24 +12.3 / -23.2 bp (2025 / Jan–Oct 2026): 4 of 6 above zero in 2025, 6 of 6 at or below zero in Jan–Oct 2026.

- **mkt_taker (BTC+ETH, taker, 4 h): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: no; pooled net interval above 0: no.
- **mkt_maker (BTC+ETH, maker entry, 4 h): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: no; pooled net interval above 0: no.
- **xs_strong (|m| >= 2x cost, 4 h): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: yes; pooled net interval above 0: no.
- **xs_maker (D_hold's entries, maker entry): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: yes; pooled net interval above 0: no.
- **xs_hold12 (12 h model and hold): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: yes; pooled net interval above 0: no.
- **xs_hold24 (24 h model and hold): gate missed.** 30+ trades in each period: yes; net above 0 in 2022–23 and in 2024: no; 2022–24 net − twin above 0: yes; pooled net interval above 0: no.
- **Reference, volbot D_hold recomputed here:** 127,169 trades, net -5.3 bp, net − twin +13.7 bp (2022–24); volbot's own report: 127,169 trades, −5.3 and +13.7.
- **Seen-period read (2025 – Oct 2026, seen, not evidence):** mkt_taker +7.9 bp net, +22.1 − twin; mkt_maker +10.1 bp net, +20.8 − twin; xs_strong -12.0 bp net, +12.4 − twin; xs_maker -9.1 bp net, +8.6 − twin; xs_hold12 +0.0 bp net, +23.2 − twin; xs_hold24 -1.7 bp net, +21.2 − twin.
- **Forward:** none proposed: no version cleared the gate (the pre-registration's rule). The owner may still ask for one.
- **Versions tried in the project, with these:** 102 scored, 0 passed; 155 tries in all (`research/ledger.toml`).

## Seen-period read (2025 – Oct 2026): seen, not evidence

Run once at 2026-11-29T17:05:49Z, commit 4842a87, as `[volbot2.seen]` fixes it: the same setting refit on 1 Jan 2025 and 1 Jan 2026 on everything before, for all 6 versions. Nothing here can pass; it only tells whether the train pattern held.

| Version, period | Trades | Gross | Costs | Funding | Net [99.17%] | Net − twin [99.17%] | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|
| mkt_taker (BTC+ETH, taker, 4 h), 2025 | 414 | +27.4 | 14.2 | -0.1 | **+13.0** [-16.7, +45.5] | +27.3 [-2.5, +59.8] | 41 |
| mkt_taker (BTC+ETH, taker, 4 h), Jan–Oct 2026 | 94 | -0.4 | 14.2 | -0.1 | **-14.7** [-61.0, +49.5] | -0.5 [-46.7, +63.7] | 76 |
| mkt_maker (BTC+ETH, maker entry, 4 h), 2025 | 408 of 415 | +25.9 | 9.1 | -0.1 | **+16.7** [-14.4, +50.5] | +26.7 [-3.5, +59.5] | 42 |
| mkt_maker (BTC+ETH, maker entry, 4 h), Jan–Oct 2026 | 92 of 96 | -9.7 | 9.1 | -0.1 | **-18.9** [-62.9, +40.0] | -4.8 [-49.3, +55.4] | 69 |
| xs_strong (|m| >= 2x cost, 4 h), 2025 | 24,958 | +11.7 | 23.4 | -1.4 | **-13.1** [-41.2, +29.1] | +10.3 [-17.5, +52.6] | 47 |
| xs_strong (|m| >= 2x cost, 4 h), Jan–Oct 2026 | 17,686 | +18.7 | 25.8 | -3.4 | **-10.5** [-30.9, +7.4] | +15.3 [-4.4, +33.3] | 26 |
| xs_maker (D_hold's entries, maker entry), 2025 | 45,532 of 46,489 | +8.2 | 13.4 | -1.2 | **-6.4** [-22.7, +17.1] | +11.3 [-4.8, +34.6] | 26 |
| xs_maker (D_hold's entries, maker entry), Jan–Oct 2026 | 33,423 of 33,908 | +4.3 | 14.6 | -2.6 | **-12.8** [-24.5, -1.0] | +5.0 [-6.6, +17.1] | 16 |
| xs_hold12 (12 h model and hold), 2025 | 26,816 | +34.3 | 22.3 | -2.4 | **+9.7** [-28.5, +57.7] | +31.9 [-6.3, +80.3] | 60 |
| xs_hold12 (12 h model and hold), Jan–Oct 2026 | 18,484 | +16.5 | 24.6 | -5.9 | **-13.9** [-40.1, +14.6] | +10.6 [-15.5, +39.0] | 37 |
| xs_hold24 (24 h model and hold), 2025 | 18,124 | +40.0 | 21.9 | -5.8 | **+12.3** [-37.1, +66.5] | +34.2 [-15.4, +88.8] | 69 |
| xs_hold24 (24 h model and hold), Jan–Oct 2026 | 11,738 | +13.4 | 24.2 | -12.4 | **-23.2** [-73.1, +23.3] | +1.0 [-48.7, +47.7] | 63 |

Reference D_hold recomputed: 79,565 trades, net -14.5 bp, net − twin +9.2 (volbot's seen read: −14.5 and +9.2).

| Cost sensitivity, pooled 2025–26 net | mkt_taker | mkt_maker | xs_strong | xs_maker | xs_hold12 | xs_hold24 |
|---|---:|---:|---:|---:|---:|---:|
| slip_x0 | +12.1 | +12.2 | +2.4 | -2.2 | +13.3 | +11.2 |
| slip_x0.5 | +10.0 | +11.2 | -4.8 | -5.7 | +6.6 | +4.7 |
| slip_x2 | +3.7 | +8.0 | -26.4 | -16.0 | -13.2 | -14.6 |
| fee_0.0004 | +9.9 | +11.1 | -10.0 | -8.1 | +2.0 | +0.3 |

## What was run

- **Model.** volbot's rows (liquid volatile coins and moments), 21 inputs and chosen setting d3_t300, refit each 1 Jan on everything before (purged 24 h), on three targets: the 4 h one (volbot's own), 12 h and 24 h. Nothing was chosen again here.
- **Market timing.** The hour's mean prediction over its rows (at least 10), times 2 × BTC's or ETH's own hourly volatility, traded when it beats their round-trip cost.
- **Maker entries.** A post-only limit at the decision hour's open, filled only if that hour traded through it by at least one tick (estimated from the previous 30 days of prices). Maker fee 0.02%; exits taker.

| Correlation of prediction and target | 2022 | 2023 | 2024 |
|---|---:|---:|---:|
| 4 h model | +0.0206 | +0.0219 | +0.0895 |
| 12 h model | +0.0237 | +0.0214 | +0.0920 |
| 24 h model | -0.0060 | +0.0201 | +0.0765 |

Rows 2022–24: 659,582. Market signal: 26,303 of 26,304 hours have a mean (median 22 rows an hour), sd of the hour mean 0.076; 4,445 BTC/ETH signals of 52,606 coin-hours (2,093 long, 2,352 short).

## Per version, 2022–24 pooled

| Version | Attempts | Filled (long / short) | Skipped, held | Net/attempt | Timing twin | Win / break-even | Top 5 coins / all (USDT) | Max DD (USDT) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| mkt_taker | 2,236 | 100% (100% / 100%) | 2,208 | -17.4 | -22.4 | 46.0% / 52.9% | -3,901 / -3,901 | 4,358 |
| mkt_maker | 2,240 | 99% (100% / 99%) | 2,204 | -12.9 | -13.6 | 47.7% / 52.9% | -2,886 / -2,886 | 3,484 |
| xs_strong | 62,580 | 100% (100% / 100%) | 66,586 | +0.6 | -25.7 | 49.9% / 49.8% | 10,432 / 3,684 | 44,592 |
| xs_maker | 128,535 | 98% (98% / 98%) | 189,710 | -1.0 | -17.1 | 50.0% / 50.2% | 10,582 / -12,817 | 63,057 |
| xs_hold12 | 74,400 | 100% (100% / 100%) | 410,267 | +5.5 | -1.3 | 51.0% / 50.3% | 12,355 / 40,767 | 60,683 |
| xs_hold24 | 48,901 | 100% (100% / 100%) | 497,830 | +8.3 | -0.9 | 51.6% / 50.8% | 12,137 / 40,512 | 65,757 |
| D_hold_taker | 127,169 | 100% (100% / 100%) | 191,076 | -5.3 | -19.2 | 49.2% / 50.3% | 8,406 / -67,081 | 95,241 |

| Cost sensitivity, 2022–24 net (same entries) | mkt_taker | mkt_maker | xs_strong | xs_maker | xs_hold12 | xs_hold24 |
|---|---:|---:|---:|---:|---:|---:|
| registered | -17.4 | -13.0 | +0.6 | -1.0 | +5.5 | +8.3 |
| slip_x0 | -13.2 | -10.8 | +10.0 | +3.5 | +14.5 | +17.4 |
| slip_x0.5 | -15.3 | -11.9 | +5.3 | +1.2 | +10.0 | +12.8 |
| slip_x2 | -21.7 | -15.1 | -8.9 | -5.5 | -3.6 | -0.8 |
| fee_0.0004 | -15.4 | -12.0 | +2.6 | -0.0 | +7.5 | +10.3 |

| By year: net (net − twin) | 2022 | 2023 | 2024 |
|---|---:|---:|---:|
| mkt_taker | -25.9 (-11.6) | -4.1 (+10.1) | -7.9 (+6.3) |
| mkt_maker | -21.8 (-11.7) | +1.1 (+10.0) | -3.0 (+6.4) |
| xs_strong | -14.4 (+5.1) | -4.5 (+14.1) | +19.2 (+39.4) |
| xs_maker | -6.4 (+8.4) | -6.8 (+7.6) | +8.9 (+23.0) |
| xs_hold12 | +6.3 (+25.2) | -17.5 (+0.9) | +25.4 (+45.1) |
| xs_hold24 | +16.6 (+35.5) | -30.7 (-12.2) | +35.4 (+55.1) |

| By coin, 2022–24: trades, net (net − twin) | BTCUSDT | ETHUSDT |
|---|---:|---:|
| mkt_taker | 867, -18.8 (-4.6) | 1,369, -16.6 (-2.3) |
| mkt_maker | 865, -13.6 (-4.3) | 1,362, -12.5 (-2.6) |

## Not tested here

- Any forward day.
- Real maker queues: the fill rule needs a trade one tick through the limit, but cancels, latency and post-only rejections aren't modelled; ticks are estimated from past prices, not read from the exchange.
- Slippage is the movers model, not measured; BTC and ETH pay its 2 bp floor a side.
- Fills at the open of the decision hour assume an order within a second of the bar close.
- No margin, liquidation, position limits or price bands; 1x notional.
- The 1m BTC/ETH files weren't read (a one-hour window needs only the hour's high and low).

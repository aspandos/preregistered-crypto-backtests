# Top-movers backtest: report

Binance USD-M USDT perpetuals, 1h bars, taker fills, 1 Dec 2020 – 31 Oct 2026. Paper research only: no account, no key, no order. Nothing here is advice to buy, sell or trade anything.

**Result: no variant passes. Five fail and three are inconclusive.** The test period (1 Jan 2025 – 31 Oct 2026) was scored once, on 28 Nov 2026 from 21:37:21 to 21:39:54 UTC, at commit 8d9bdc2 from a clean tree.

- **Fail** (test mean net ≤ 0 with at least 30 trades): MOM_K5_24h, REV_K5_24h, MOM_K5_24h_stop, REV_K5_72h, MOM_K2_24h.
- **Inconclusive** (positive test mean that misses other checks): REV_K5_24h_stop (+8.3 bp a trade), MOM_K5_72h (+20.6), REV_K2_24h (+33.1). Each of their intervals includes zero, on the net and on the variant minus its twin. Each also had a negative train mean.

The question was whether trading the day's biggest movers pays after all costs. On this data, with these rules, it doesn't show. The price move after selection is small against the costs: 33–36 bp a trade in fees and modelled slippage. Funding moves the result by tens of bp a trade, and it works against the direction the price move favours.

Definitions are in `preregistration.toml` (5c559dc, amendments 07c16b4 and 9f56acf) and `CRITERIA.md` section 9. Raw numbers are in `results_test.json` and `results_train.json`. The tables below come from `python -I -X utf8 -m lmap.movers.tables`.

## Verdicts

Net per trade in bp of the 1,000 USDT notional, after fees, slippage and funding. Intervals are 99.375% (5% split over 8 variants), from a moving-block bootstrap over decision days (7-day blocks, 2,000 reps, seed 0). The twin is the expected value of a random direction on the same coin, with the same entry, exit rule and costs.

| Variant | Verdict | Test trades | Net bp/trade (99.375% interval) | Gross bp | Funding bp | Fees + slippage bp | Twin bp | Variant − twin bp (interval) | Win rate / break-even | Max drawdown USDT (% of capital), not scored | Train net bp |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MOM_K5_24h | **fail** | 6673 | -47.0 (-137.6, 42.2) | -37.7 | 24.3 | 33.6 | -33.7 | -13.3 (-104.2, 75.5) | 46% / 48% | 45,779 (458%) | -20.8 |
| REV_K5_24h | **fail** | 6673 | -20.4 (-109.2, 70.7) | 37.7 | -24.4 | 33.6 | -33.7 | 13.3 (-75.5, 104.2) | 51% / 52% | 32,850 (328%) | -20.0 |
| MOM_K5_24h_stop | **fail** | 6673 | -22.3 (-96.0, 60.2) | -13.5 | 24.8 | 33.6 | -7.0 | -15.3 (-81.0, 47.6) | 44% / 45% | 25,763 (258%) | -27.5 |
| REV_K5_24h_stop | **inconclusive** | 6673 | 8.3 (-56.6, 78.8) | 52.9 | -11.0 | 33.5 | -7.0 | 15.3 (-47.6, 81.0) | 48% / 47% | 17,390 (174%) | -30.4 |
| MOM_K5_72h | **inconclusive** | 6653 | 20.6 (-139.3, 256.3) | -23.9 | 78.0 | 33.4 | -33.6 | 54.2 (-105.6, 290.7) | 47% / 46% | 45,192 (151%) | -14.1 |
| REV_K5_72h | **fail** | 6653 | -87.7 (-325.0, 71.5) | 23.9 | -78.2 | 33.4 | -33.6 | -54.2 (-290.7, 105.6) | 51% / 54% | 77,577 (259%) | -26.9 |
| MOM_K2_24h | **fail** | 2672 | -104.4 (-262.6, 57.4) | -110.6 | 41.7 | 35.5 | -35.6 | -68.7 (-226.5, 93.3) | 46% / 49% | 36,329 (908%) | -8.6 |
| REV_K2_24h | **inconclusive** | 2672 | 33.1 (-129.2, 190.4) | 110.6 | -41.9 | 35.5 | -35.6 | 68.7 (-93.3, 226.5) | 52% / 51% | 15,137 (378%) | -33.0 |

MOM is long the gainers and short the losers; REV is the reverse. K is the number of coins per side. The hold is 24 h or 72 h, and "stop" adds a stop at 1 × the coin's 24 h realized volatility.

### Pass-bar checks

1. The test net interval is above zero.
2. The variant-minus-twin interval is above zero.
3. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
4. The train mean net is above zero.
5. The test drawdown is below 20% of capital: reported, not scored. The owner agreed to that.
6. The test period has at least 30 trades.

A pass needs 1–4 and 6.

| Variant | 1 | 2 | 3 | 4 | 6 | 5 (not scored) | Verdict |
|---|---|---|---|---|---|---|---|
| MOM_K5_24h | no | no | no | no | yes | no | fail |
| REV_K5_24h | no | no | no | no | yes | no | fail |
| MOM_K5_24h_stop | no | no | no | no | yes | no | fail |
| REV_K5_24h_stop | no | no | no | no | yes | no | inconclusive |
| MOM_K5_72h | no | no | no | no | yes | no | inconclusive |
| REV_K5_72h | no | no | no | no | yes | no | fail |
| MOM_K2_24h | no | no | no | no | yes | no | fail |
| REV_K2_24h | no | no | yes | no | yes | no | inconclusive |

Check 4 failed for all 8 variants before the test was scored, when the train run was committed (72f6e84, 21:34:40 UTC). From then on, no variant could pass. The scoring went ahead as registered; nothing was chosen or changed on the train numbers.

**Drawdown (reported, not scored).** Every variant's test drawdown is far over 20% of its capital: from 174% (REV_K5_24h_stop) to 908% (MOM_K2_24h). Capital is 1,000 USDT × the most positions a variant can hold at once: 10,000, 30,000 or 4,000 USDT. Each trade keeps a fixed 1,000 USDT notional with no compounding, so losses added up over 22 months can be larger than that capital. At these drawdowns a real account would have run out of margin long before the end.

## What the numbers show

- **Costs are the first hurdle, and they're higher in the test.** Fees and modelled slippage are 33–36 bp a trade in the test against 20–21 bp in train. Median slippage is 9.3 bp per side against 4.5. The test years have about twice as many eligible coins a day (median 253 against 141), and the extra ones are smaller and more volatile. With slippage set to zero, the five failing variants range from −78.7 to +3.3 bp. See the sensitivity table.
- **The price move alone is small and noisy.** Over 24 h, gross is ±38 bp for K5 and ±111 bp for K2. The sign changes with the period: reversal has the positive gross in the test, while in train the same settings were within ±10 bp.
- **Funding runs against the price move.** In the test, the selected coins had negative funding on average, gainers and losers alike, so longs received funding and shorts paid it.
  - The gainers fell after selection: their reversal gross is +48.8 bp over 24 h (K5). But a short on them paid 77.9 bp of funding, so the reversal gainers leg nets −63.6 bp.
  - For momentum, the same funding is income: +77.7 bp on the gainers leg, +229 bp over 72 h.
  - Funding total as a share of |gross total|: MOM_K5_24h 0.64, MOM_K5_24h_stop 1.84, MOM_K5_72h 3.26, MOM_K2_24h 0.38, with the opposite signs for REV.
- **The stop changes the twin, not just the variant.** With a stop, the random-direction twin is −7.0 bp a trade in the test, not minus the costs (−33.6). On a coin that runs one way, one direction is stopped near −1 σ24 while the other keeps the whole move. So a stop variant has to beat a higher bar, and neither stop variant's variant-minus-twin interval clears zero.
- **One month carries MOM_K5_72h.** Its positive test mean comes from August 2025: +34,548 USDT of a +13,717 USDT total. Without that month it would be negative. 2026 is negative (−15.9 bp a trade).
- **The biggest moves, reported only.** On coins that moved at least 40% in the 24 h before the decision, reversal made +81 bp (K5), +161 bp (K5 with stop) and +106 bp (K2) a trade in the test. This bucket is a reported breakdown, not a registered rule, and was read on the test period. A rule built on it would need its own registration and data after 31 Oct 2026.
- **Power was low.** The smallest true edge the test would catch 80% of the time (MDE80) is 117 bp for K5 24h, 100 and 91 bp for its two stop variants, 254 bp for K5 72h and 214 bp for K2 24h. The pre-data guess was 75–150, 125–250 and 90–175 bp. The K2 figure is above that guess, and K5 72h is just above its top. A real edge of tens of bp a trade would end "inconclusive" or "fail" here.

## Per year and per month (test)

| Variant | 2025 USDT (bp/trade, trades) | 2026 USDT (bp/trade, trades) | Worst month | Months positive | MDE80 bp |
|---|---|---|---|---|---|
| MOM_K5_24h | -20,719 (-56.9, 3643) | -10,649 (-35.1, 3030) | 2026-10: -11,911 | 12 of 22 | 116.6 |
| REV_K5_24h | -843 (-2.3, 3643) | -12,742 (-42.1, 3030) | 2026-07: -8,676 | 7 of 22 | 116.3 |
| MOM_K5_24h_stop | -7,557 (-20.7, 3643) | -7,301 (-24.1, 3030) | 2026-10: -8,316 | 10 of 22 | 99.8 |
| REV_K5_24h_stop | 6,807 (18.7, 3643) | -1,244 (-4.1, 3030) | 2025-02: -4,363 | 9 of 22 | 91.2 |
| MOM_K5_72h | 18,517 (50.8, 3643) | -4,799 (-15.9, 3010) | 2025-12: -14,528 | 11 of 22 | 254.2 |
| REV_K5_72h | -40,123 (-110.1, 3643) | -18,256 (-60.7, 3010) | 2025-08: -36,384 | 7 of 22 | 254.5 |
| MOM_K2_24h | -11,045 (-75.7, 1460) | -16,842 (-139.0, 1212) | 2026-10: -8,525 | 10 of 22 | 214.2 |
| REV_K2_24h | 1,848 (12.7, 1460) | 7,004 (57.8, 1212) | 2025-08: -4,362 | 11 of 22 | 213.5 |

Net USDT per calendar month:

| Month | MOM_K5_24h | REV_K5_24h | MOM_K5_24h_stop | REV_K5_24h_stop | MOM_K5_72h | REV_K5_72h | MOM_K2_24h | REV_K2_24h |
|---|---|---|---|---|---|---|---|---|
| 2025-01 | 404 | -1,743 | -65 | -1,578 | 214 | -1,506 | -1,210 | 662 |
| 2025-02 | 2,679 | -4,108 | -1,273 | -4,363 | -577 | -857 | 1,792 | -2,397 |
| 2025-03 | 1,992 | -3,564 | 2,532 | -2,962 | 21 | -1,586 | 1,598 | -2,271 |
| 2025-04 | 1,410 | -3,355 | 4,135 | 1,210 | 2,443 | -4,453 | -413 | -453 |
| 2025-05 | -6,164 | 4,473 | -4,191 | 5,699 | -4,441 | 2,763 | -2,636 | 1,894 |
| 2025-06 | -552 | -1,086 | 153 | -560 | 5,353 | -6,976 | -1,049 | 319 |
| 2025-07 | 1,193 | -2,989 | 928 | -3,968 | 255 | -2,057 | 716 | -1,507 |
| 2025-08 | 3,429 | -5,204 | 3,035 | 280 | 34,548 | -36,384 | 3,583 | -4,362 |
| 2025-09 | 744 | -2,492 | -171 | -723 | 8,674 | -10,483 | 1,456 | -2,193 |
| 2025-10 | -9,403 | 7,208 | -5,078 | 2,976 | -7,290 | 5,129 | -5,164 | 4,281 |
| 2025-11 | -6,081 | 3,754 | 7 | 4,346 | -6,154 | 3,833 | -5,609 | 4,652 |
| 2025-12 | -10,369 | 8,264 | -7,569 | 6,450 | -14,528 | 12,455 | -4,109 | 3,222 |
| 2026-01 | 3,374 | -5,568 | 3,120 | -3,092 | 2,326 | -4,456 | -1,407 | 460 |
| 2026-02 | 2,602 | -4,680 | 1,831 | -2,556 | 2,068 | -4,132 | 2,594 | -3,444 |
| 2026-03 | -3,752 | 1,309 | -3,294 | -1,558 | -3,057 | 645 | -4,234 | 3,235 |
| 2026-04 | -1,516 | -1,239 | 1,129 | 333 | 5,828 | -8,570 | -2,540 | 1,456 |
| 2026-05 | 896 | -3,240 | -1,454 | -1,523 | -362 | -2,001 | 1,383 | -2,420 |
| 2026-06 | 1,548 | -3,886 | -3,471 | -3,473 | -1,482 | -820 | 734 | -1,713 |
| 2026-07 | 6,192 | -8,676 | 8,043 | -2,165 | -789 | -1,603 | 44 | -998 |
| 2026-08 | -1,106 | -1,250 | -1,222 | -1,282 | -3,070 | 751 | 198 | -1,208 |
| 2026-09 | -6,976 | 4,795 | -3,668 | 6,609 | 3,354 | -5,647 | -5,089 | 4,156 |
| 2026-10 | -11,911 | 9,694 | -8,316 | 7,463 | -9,615 | 7,578 | -8,525 | 7,479 |

## Breakdowns (test, reported only)

These split the scored books. They aren't separate tests, and they can't be read as results for a one-sided book (see Limits).

| Variant | Gainers leg: n, net bp, gross bp, funding bp | Losers leg: n, net bp, gross bp, funding bp | Liquidity low / mid / high: net bp | Rolled share; net with rolls merged | Exits time / stop / gap | Funding missing |
|---|---|---|---|---|---|---|
| MOM_K5_24h | 3338, -5.4, -48.8, 77.7 | 3335, -88.6, -26.5, -29.2 | -20.9 / -70.0 / -50.1 | 11%; -43.4 | 100% / 0% / 0% | 0 |
| REV_K5_24h | 3338, -63.6, 48.8, -77.9 | 3335, 22.9, 26.5, 29.1 | -70.9 / 6.3 / 3.5 | 11%; -16.8 | 100% / 0% / 0% | 0 |
| MOM_K5_24h_stop | 3338, -6.7, -45.3, 72.9 | 3335, -37.8, 18.3, -23.4 | -4.8 / -55.0 / -7.0 | 11%; -18.8 | 75% / 24% / 0% | 0 |
| REV_K5_24h_stop | 3338, 5.8, 85.8, -45.6 | 3335, 10.8, 19.9, 23.7 | -12.7 / -13.4 / 51.1 | 2%; 9.2 | 74% / 26% / 0% | 0 |
| MOM_K5_72h | 3328, 104.6, -90.5, 229.1 | 3325, -63.4, 42.7, -73.4 | -59.1 / 120.0 / 1.0 | 7%; 23.0 | 99% / 0% / 1% | 0 |
| REV_K5_72h | 3328, -173.3, 90.5, -229.6 | 3325, -2.1, -42.7, 73.2 | -32.1 / -183.7 / -47.5 | 7%; -85.4 | 99% / 0% / 1% | 0 |
| MOM_K2_24h | 1336, -40.9, -128.4, 122.4 | 1336, -167.9, -92.8, -38.9 | -92.6 / -144.1 / -76.5 | 8%; -101.6 | 99% / 0% / 1% | 0 |
| REV_K2_24h | 1336, -29.2, 128.4, -122.6 | 1336, 95.5, 92.8, 38.8 | -3.3 / 76.9 / 25.8 | 8%; 35.9 | 99% / 0% / 1% | 0 |

| Variant | \|r24\| 0%-10%: n, net bp | \|r24\| 10%-20%: n, net bp | \|r24\| 20%-40%: n, net bp | \|r24\| >=40%: n, net bp |
|---|---|---|---|---|
| MOM_K5_24h | 673, 3.6 | 2257, -8.0 | 2622, -42.7 | 1121, -166.0 |
| REV_K5_24h | 673, -50.7 | 2257, -50.2 | 2622, -30.2 | 1121, 81.0 |
| MOM_K5_24h_stop | 673, 9.5 | 2257, -15.4 | 2622, -10.7 | 1121, -82.2 |
| REV_K5_24h_stop | 673, -52.6 | 2257, -24.2 | 2622, -13.2 | 1121, 160.9 |
| MOM_K5_72h | 673, 356.4 | 2249, -20.6 | 2612, 58.6 | 1119, -187.0 |
| REV_K5_72h | 673, -403.6 | 2249, -37.4 | 2612, -131.3 | 1119, 102.6 |
| MOM_K2_24h | 92, 38.8 | 532, -39.2 | 1137, -77.8 | 911, -190.1 |
| REV_K2_24h | 92, -84.3 | 532, -16.1 | 1137, 7.4 | 911, 105.9 |

Cost sensitivity, test net bp per trade:

| Variant | Scored | Slippage × 0 | Slippage × 0.5 | Slippage × 2 | Fee 0.04% | Slippage bp/side median, p90, max |
|---|---|---|---|---|---|---|
| MOM_K5_24h | -47.0 | -23.3 | -35.2 | -70.7 | -45.0 | 9.3, 22.0, 126.6 |
| REV_K5_24h | -20.4 | 3.3 | -8.5 | -44.0 | -18.4 | 9.3, 22.0, 126.6 |
| MOM_K5_24h_stop | -22.3 | 0.4 | -10.4 | -46.0 | -20.3 | 9.3, 22.0, 126.6 |
| REV_K5_24h_stop | 8.3 | 30.5 | 18.9 | -14.0 | 10.3 | 9.3, 22.0, 126.6 |
| MOM_K5_72h | 20.6 | 44.2 | 32.4 | -3.0 | 22.6 | 9.3, 22.0, 126.6 |
| REV_K5_72h | -87.7 | -64.2 | -75.9 | -111.3 | -85.8 | 9.3, 22.0, 126.6 |
| MOM_K2_24h | -104.4 | -78.7 | -91.5 | -130.0 | -102.4 | 10.1, 23.5, 126.5 |
| REV_K2_24h | 33.1 | 58.7 | 45.9 | 7.5 | 35.1 | 10.1, 23.5, 126.5 |

## Train period (code checks only)

The train run used data through 2024-12-31 only, at 2b3fac6 from a clean tree, and was committed in 72f6e84. Its numbers decided nothing except check 4.

- Data: 387 of the 676 symbols have train files, with 53–326 eligible coins a day (median 141) over 1,491 decision days.
- Trades: 14,369 for each K5 24h variant, 14,349 for K5 72h, 5,865 for K2.
- On time exits the twin is minus the costs: −20.4 bp against 20.4 bp of fees and slippage for K5 24h.
- Momentum and reversal mirror exactly: gross and funding swap sign.
- Trades decided by 2023-12-31 are identical when the data ends on that day (4 variants checked).
- For K5 24h: 9 skipped entries, 21 gap or delisting exits, and 143 trades (1%) with no funding row in a hold of at least 8 h.
- Train net per trade is −8.6 to −33.0 bp for all 8 variants. The test run re-scored train on the full panel and matched `results_train.json` exactly before it scored the test.
- An independent re-implementation by the double-check session matched `lmap.movers` on all 8 variants. It used its own zip reader and timestamp lookups, covered the full universe and the train period only, and was written up in `docs/double-check-2026-11-28.md`. Trades, skipped entries and exit reasons were the same, and the worst net or twin difference per trade was 3.1e-16. Its MATCH arrived between 21:35 and 21:37 UTC.

## Data

- Source: Binance Vision monthly 1h klines and fundingRate files, 2020-11 to 2026-10 (November 2020 is the warm-up for the 7-day eligibility window). That's 41,589 zips and 651 MB, each checked against its .CHECKSUM, read in memory and never extracted. The raw files stay in gitignored `data/raw/movers_*`.
- Universe: 676 crypto USDT perpetuals, frozen in `universe.json` before any price was read, 161 of them delisted. They were classified from exchangeInfo metadata only. 236 TradFi contracts, 4 listed non-coin contracts, 3 delisted index contracts, 2 stablecoins and 2 tokenized gold contracts were excluded.
- In the test, 602 coins were traded (K5 24h), 114 of them delisted since, with 1,031 of the 6,673 trades on them. Delisted coins are in the universe, so the results carry no survivorship filter.
- Five symbols have Chinese names: 哈基米USDT, 币安人生USDT, 我踏马来了USDT, 牛来USDT, 龙虾USDT, with 36 kline and 36 funding months, all from Oct 2025. The shared downloader refused them in the first pass. The fix (2b3fac6) stores them under an ASCII name and keeps the checksum check. The scoring refuses to run while any plan file is missing on disk or the manifest lists a failure (8d9bdc2).
- Coverage check (`python -I -X utf8 -m lmap.movers.coverage`, run 21:39–21:41 UTC while the scoring ran, so it confirms the input and gated nothing):
  - 655 symbols have test-month kline files, and all 655 are in the panel.
  - For every one, the panel bars equal the raw rows with trades: 7,697,202 in all. That includes the 5 Chinese-named symbols, for example 币安人生USDT with 9,037 of 9,037.
  - 24 symbols hold only zero-trade rows in the test months (delisted tails).
- Data QA for the full panel:
  - 13,992,225 bars and 2,697,116 funding rows;
  - 1,422,709 zero-trade rows counted as missing (Vision keeps writing files after a delisting);
  - 0 off-grid and 0 duplicate rows.
- 29 hourly moves are larger than e^1 (about +172% or −63%), 24 of them in the test. All have heavy volume and look like real events: for example OM on 13 Apr 2025, ZKJ on 15 Jun 2025, LUNA and ANC in May 2022. None was removed.

## Method in short

- **Selection:** each day at 00:00 UTC, every eligible coin is ranked by r24, its change over the last 24 h from 1h closes. A coin is eligible if it has:
  - at least 150 of the last 168 1h bars;
  - at least 5M USDT of quote volume in the last 24 h;
  - closes that weren't all within 0.98–1.02.

  The top K gainers and the bottom K losers are traded.
- **Entry and exits:** entry is the open of the 00:00 bar. The time exit is the open of the bar at T + hold. A missing exit bar exits at the last close before it, as a gap or delisting exit. The stop sits at the entry fill × exp(∓σ24) and is checked on 1h highs and lows; a gap fills at the open.
- **Costs:**
  - taker fee 0.05% per side;
  - slippage per side 2 bp + σ24 × √(1,000 / V7), where V7 is the coin's mean daily quote volume over 7 days;
  - every funding settlement in the hold from Vision, P&L = −direction × rate × quantity × price.
- **Book:** 1,000 USDT per trade, no compounding.
- **Scoring:** the 99.375% interval is for 8 tests, from a 7-day block bootstrap over decision days. MDE80 = 3.576 × the bootstrap SE.

## Timeline (UTC, 28 Nov 2026; times are commit times)

| Time | Commit | Step |
|---|---|---|
| 16:14–16:27 | – | Vision listing and exchangeInfo read (names, sizes, contract metadata only) |
| 16:33:05 | 5c559dc | Pre-registration, `universe.json`, CRITERIA.md amendment. The amendment line says "about 16:55 UTC"; the commit time is 16:33:05, corrected in amendment 1 |
| 16:38:16 | b956a40 | Backtest code and 17 synthetic tests |
| 16:38:54 | e579329 | Table renderer |
| 16:41:34 | 07c16b4 | Amendment 1: the owner's yes to the 651 MB download and the pass bar, drawdown not scored |
| 16:41 | – | Download starts (4 workers) |
| 16:42:04 | 5508fd7 | Verdict code: drawdown reported, not scored |
| 16:44:17 | 9f56acf | Amendment 2 and CRITERIA.md section 9: design A, nothing changed. Its text says "about 16:50 UTC"; the commit time is 16:44:17 |
| 17:05:57 | 70af0c9 | BelowNormal priority fix for the movers commands |
| 18:34:25 | 3ecb398 | Double check by another session: Claude read and a blind local-model pass, no bug found |
| 18:36:36 | 56ad091 | Safeguards from it: refuse a dirty tree, abort if the train re-score differs, tables with no trades |
| 21:27:49 | – | Download done, 72 files refused (the Chinese-named symbols) |
| 21:29:38 | 2b3fac6 | Fetch for those 5 symbols; rerun gets all 72, 0 failures |
| 21:34:40 | 72f6e84 | Train run committed |
| 21:35–21:37 | – | Double check's full-universe train re-implementation: MATCH (message received) |
| 21:37:12 | 8d9bdc2 | Guard: refuse while a plan file is missing or the manifest lists a failure |
| 21:37:21 – 21:39:54 | – | The one test scoring (raised to High right after it started) |
| 21:41:14 | 9818219 | `results_test.json` and `out/movers_test_runs.jsonl` committed |

## Test runs (`out/movers_test_runs.jsonl`)

There was one scoring run. The test period was not read before it.

```
{"utc": "2026-11-28T21:37:21Z", "event": "started", "git_head": "8d9bdc2", "dirty_files": [], "train_results_git_head": "2b3fac6", "note": "first and only scoring of the 2025-01-01..2026-10-31 test period (design A, 8 variants); main session go plus the double check's full-universe train MATCH"}
{"utc": "2026-11-28T21:39:54Z", "event": "finished", "git_head": "8d9bdc2", "verdicts": {"MOM_K5_24h": "fail", "REV_K5_24h": "fail", "MOM_K5_24h_stop": "fail", "REV_K5_24h_stop": "inconclusive", "MOM_K5_72h": "inconclusive", "REV_K5_72h": "fail", "MOM_K2_24h": "fail", "REV_K2_24h": "inconclusive"}, ...}
```

## Limits

- **1h bars:** the order of the high and low inside a bar is unknown. A stop fills at its level, or at the open on a gap, never worse inside the bar.
- **Slippage is a model:** Vision has no order-book history. At 1,000 USDT a trade the model gives a median of 9 bp per side in the test, but a real fill on a coin that just moved 40% could be worse.
- **Halts and delistings:** a missing exit bar exits at the last close before it. The real settlement price, and being unable to trade during a halt, aren't modelled.
- **Funding:** it uses the last-trade price, not the mark price. Funding gaps in Vision count as zero; this happened on 0 test trades and 1% of train trades.
- **Margin:** there is no margin, liquidation or auto-deleveraging of the position itself. The model assumes 1× notional with enough margin, so a short on a coin that triples loses 200% of its notional.
- **Exchange limits:** position limits, leverage brackets for new listings and Binance's price-limit bands aren't modelled.
- **One decision time:** 00:00 UTC, of the 24 possible.
- **Capacity:** 1,000 USDT a trade only.
- **Contract metadata is today's:** a renamed coin can be two symbols for a few days.
- **One-sided books** (gainers only, losers only) were not tested, and scoring this study used up the 2025–26 test period for them. The leg breakdowns above come from that period, so a one-sided rule needs new data.

## Not tested

- One-sided books (gainers only, losers only).
- Other decision times, more than one decision a day, and entry after a confirmation such as a pullback or a volume condition.
- Filters on funding, open interest, volume surges or listing age, and a rule for the |r24| ≥ 40% bucket. That bucket is only reported above, from the test period.
- Other K, holds or stop widths beyond the 8 registered variants. No grid was run.
- Fills off 1h bars: 1m or tick paths, real order books, limit (maker) entries.
- Margin, liquidation, exchange position limits, price-limit bands and halts.
- Sizes other than 1,000 USDT, compounding, and volatility- or liquidity-scaled sizing.
- Live or paper trading of any variant: a live paper version would need its own registration and the owner's yes, and no variant passed.
- Data after 31 Oct 2026, and other venues.

## Credit and licence

The charts and statistics here are derived from Binance Vision data (data.binance.vision) and fall under CC BY-NC-SA 4.0 with credit to Binance Vision, per the Vision Dataset Terms cl. 2.4 and 4.5. No raw data is included.

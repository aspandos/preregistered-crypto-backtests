# volbot3: D_hold with Vision metrics, premium and bookDepth (train run)

Pre-registered in `volbot3/preregistration.toml` (commit 6cd8735) before any volbot3 file was opened; amendments a1 f4bb2a1, a2 5be2008, a3 7cd73d0, each committed before the data it affects (dates and reasons in the file). The run read the file as of 7cd73d0. Train run 2026-12-02T17:20:25Z at commit 6ba24c0, 27 min. Paper only, not advice to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0. Every number here is development, not evidence: volbot chose its setting on 2024, and all of 2023–24 had been read before these versions were designed. bookDepth notional read as cumulative (load check). Ledger total: 113 versions scored, 0 passed; 175 tries in all (`research/ledger.toml`; 171 by other studies, 4 by volbot3).

## The answer in one screen

Per trade, in bp of 1,000 USDT. Costs = fees + slippage; funding received (+) or paid (−). Intervals are 98.75% (5% over the 4 versions) from a 7-day block bootstrap over calendar days. MDE80 is the smallest edge the period detects 80% of the time.

| Version, period | Trades | Gross | Costs | Funding | Net [98.75%] | Net − twin [98.75%] | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|
| base, 2023 | 41,453 | +7.2 | 18.3 | +0.2 | **-10.9** [-19.8, -1.5] | +7.4 [-1.6, +16.8] | 12 |
| base, 2024 | 45,555 | +23.5 | 19.6 | -0.0 | **+3.9** [-9.5, +18.1] | +23.5 [+10.0, +37.8] | 19 |
| metrics, 2023 | 44,003 | -0.0 | 18.4 | +0.4 | **-18.1** [-26.2, -10.2] | +0.3 [-7.7, +8.2] | 11 |
| metrics, 2024 | 45,404 | +19.1 | 19.6 | +0.5 | **-0.1** [-11.8, +13.6] | +19.5 [+7.8, +33.3] | 17 |
| book, 2023 | 39,964 | +7.1 | 18.3 | +0.2 | **-11.0** [-19.6, -1.5] | +7.3 [-1.5, +17.0] | 12 |
| book, 2024 | 45,121 | +22.6 | 19.6 | -0.0 | **+3.0** [-10.0, +16.5] | +22.6 [+9.4, +36.3] | 18 |
| all, 2023 | 42,312 | +1.2 | 18.4 | +0.4 | **-16.8** [-25.2, -8.6] | +1.5 [-6.7, +9.8] | 11 |
| all, 2024 | 44,994 | +18.2 | 19.6 | +0.5 | **-1.0** [-12.9, +12.5] | +18.6 [+6.7, +32.1] | 17 |

**Does any version clear the gate on train? No.** No version has a mean net above zero in both 2023 and 2024 with the other gate checks.

- **base (D_hold on the v3 coverage): gate missed.** 30+ trades in 2023 and 2024: yes; net above 0 in each: no; 2023–24 net − twin above 0: yes; pooled net interval above 0: no.
- **metrics (+10 inputs): gate missed.** 30+ trades in 2023 and 2024: yes; net above 0 in each: no; 2023–24 net − twin above 0: yes; pooled net interval above 0: no.
- **book (base, thin-book skip): gate missed.** 30+ trades in 2023 and 2024: yes; net above 0 in each: no; 2023–24 net − twin above 0: yes; pooled net interval above 0: no.
- **all (metrics, thin-book skip): gate missed.** 30+ trades in 2023 and 2024: yes; net above 0 in each: no; 2023–24 net − twin above 0: yes; pooled net interval above 0: no.
- **Did the new data change anything against base?** No clear change: metrics − base net -5.8 bp [-13.2, +0.7] (spans zero), gross -6.1; book − base net -0.4 bp [-1.5, +0.9] (spans zero), gross -0.4; all − base net -5.5 bp [-12.9, +1.0] (spans zero), gross -5.8. Each difference uses the same resampled days for both books.
- **Reference, volbot's D_hold on all its rows (not counted):** y2023 42,174 trades, net -10.4 bp, − twin +7.9; y2024 45,642 trades, net +3.8 bp, − twin +23.5; pooled_2023_24 87,816 trades, net -3.0 bp, − twin +16.0.
- **Seen read (2025 – Oct 2026, seen, not evidence):** base net -14.3, − twin +9.5; metrics net -15.5, − twin +8.3; book net -15.7, − twin +8.0; all net -16.0, − twin +7.7.
- **Forward:** none proposed: no version cleared the gate (the pre-registration's rule). The owner may still ask for one, recorded as an amendment with their words.

## Counts and coverage

Rows in the read span: 451,201; inside the coverage: 446,950 (key hash 5e782afe6ac52f19, the same for all four versions). Rows outside, by year: 2023 3,779, 2024 472. Signals outside the coverage (not traded by any version): base 2023 1,795, 2024 244; metrics 2023 2,491, 2024 316. Covered rows with all 8 book values valid: 98.2%. Counting only: without amendment a3 98.2%, without a2 and a3 98.2%.

Faults in Vision's bookDepth, in the half-hour windows of the run's coins. Frozen sides (amendment a2: the 1% and 2% notional agree within 1 USDT; left out), side-snapshots: y2023 asks 168 of 181,842,907 (0.0%), bids 161 of 181,842,907 (0.0%); y2024 asks 42,418 of 277,724,355 (0.0%), bids 581 of 277,724,355 (0.0%); pooled_2023_24 asks 42,586 of 459,567,262 (0.0%), bids 742 of 459,567,262 (0.0%). Stuck sides (amendment a3: at least half of a window's clean snapshots repeat the previous 1% value; unmeasured), side-windows: y2023 asks 193 of 3,148,087 (0.0%), bids 196 of 3,148,087 (0.0%); y2024 asks 0 of 4,769,620 (0.0%), bids 0 of 4,769,620 (0.0%); pooled_2023_24 asks 193 of 7,917,707 (0.0%), bids 196 of 7,917,707 (0.0%). The no-book skips each causes are in the counts table.

| Version | Signals | Held | No book (of which a2 frozen / a3 stuck sides) | Thin | Period end | Entry missing | Trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 216,729 | 129,681 | 0 | 0 | 21 | 19 | 87,008 |
| metrics | 239,501 | 150,058 | 0 | 0 | 15 | 21 | 89,407 |
| book | 216,729 | 126,001 | 3,964 (0 / 2) | 1,645 | 21 | 13 | 85,085 |
| all | 239,501 | 145,289 | 5,219 (0 / 3) | 1,657 | 15 | 15 | 87,306 |

## Per version, 2023–24 pooled

| Version | Fee | Slippage | Long share | Trades/day | Timing twin | Win / break-even | Top 5 coins / all (USDT) | Top 5 trades (USDT) | Max DD (USDT) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| base | 10.0 | 9.0 | 29% | 119.0 | -16.1 | 49.2% / 49.9% | 8,556 / -27,690 | 2,454 | 57,256 |
| metrics | 10.0 | 9.0 | 24% | 122.3 | -17.4 | 48.8% / 50.6% | 8,877 / -79,882 | 2,544 | 92,450 |
| book | 10.0 | 9.0 | 29% | 116.4 | -16.2 | 49.2% / 50.0% | 8,201 / -30,703 | 2,230 | 60,502 |
| all | 10.0 | 9.0 | 24% | 119.4 | -19.2 | 49.0% / 50.7% | 6,927 / -75,676 | 2,466 | 87,634 |

| Net (net − twin), bp | 2023 | 2024 | top-20 rows | moment-only rows |
|---|---:|---:|---:|---:|
| base | -10.9 (+7.4) | +3.9 (+23.5) | -2.7 (+15.4), 59,196 | -4.2 (+16.8), 27,812 |
| metrics | -18.1 (+0.3) | -0.1 (+19.5) | -4.6 (+13.5), 60,676 | -18.1 (+2.8), 28,731 |
| book | -11.0 (+7.3) | +3.0 (+22.6) | -2.8 (+15.3), 57,931 | -5.4 (+15.6), 27,154 |
| all | -16.8 (+1.5) | -1.0 (+18.6) | -4.3 (+13.9), 59,289 | -18.0 (+2.9), 28,017 |

| Cost sensitivity, pooled_2023_24 net (same entries) | base | metrics | book | all |
|---|---:|---:|---:|---:|
| registered | -3.2 | -8.9 | -3.6 | -8.7 |
| slip_x0 | +5.8 | +0.1 | +5.4 | +0.4 |
| slip_x0.5 | +1.3 | -4.4 | +0.9 | -4.2 |
| slip_x2 | -12.2 | -18.0 | -12.6 | -17.7 |
| fee_0.0004 | -1.2 | -6.9 | -1.6 | -6.7 |
| book_cost | +1.5 | -4.3 | +1.1 | -4.0 |

book_cost: slippage 0.0002 + 0.5 × (1000 / D1) × 0.01 a side with the trade side's D1; bookDepth has no spread, so this is a sensitivity, never the bar. Signals without a valid D1 keep the movers slippage: base 2,371, metrics 3,273, book 2,371, all 3,273.

## The book filter (book and all)

**book.** Of 90,707 signals that reached the book check, thin 1.8%, no book 4.4%. By year: 2023 thin 2.0% / no book 7.8%, 2024 thin 1.6% / no book 1.1%. Top-20 rows: thin 0.5%; moment-only rows: thin 4.5%.

| Skipped signals had they been taken, pooled_2023_24 | Trades | Gross | Costs | Funding | Net |
|---|---:|---:|---:|---:|---:|
| thin | 1,642 | +22.1 | 22.7 | -0.7 | -1.3 |
| no_book | 3,961 | +19.4 | 18.7 | +0.3 | +1.0 |

| Factor (reported only) | Trades pooled_2023_24 | Net pooled_2023_24 | Net − twin | Net 2023 | Net 2024 |
|---|---:|---:|---:|---:|---:|
| 0.5 (registered) | 85,085 | -3.6 | +15.4 | -11.0 | +3.0 |
| 1/3 | 85,373 | -3.1 | +15.9 | -10.6 | +3.5 |
| 2/3 | 83,370 | -4.3 | +14.7 | -10.6 | +1.3 |

**all.** Of 94,197 signals that reached the book check, thin 1.8%, no book 5.5%. By year: 2023 thin 2.1% / no book 9.6%, 2024 thin 1.4% / no book 1.4%. Top-20 rows: thin 0.6%; moment-only rows: thin 4.3%.

| Skipped signals had they been taken, pooled_2023_24 | Trades | Gross | Costs | Funding | Net |
|---|---:|---:|---:|---:|---:|
| thin | 1,653 | -20.8 | 22.4 | -1.1 | -44.3 |
| no_book | 5,217 | +4.4 | 18.7 | +0.5 | -13.8 |

| Factor (reported only) | Trades pooled_2023_24 | Net pooled_2023_24 | Net − twin | Net 2023 | Net 2024 |
|---|---:|---:|---:|---:|---:|
| 0.5 (registered) | 87,306 | -8.7 | +10.3 | -16.8 | -1.0 |
| 1/3 | 87,573 | -8.7 | +10.3 | -17.5 | -0.5 |
| 2/3 | 85,605 | -8.3 | +10.7 | -14.5 | -2.4 |

## Model

| Correlation of prediction and 4 h target | 2023 all rows | 2023 covered | 2024 all rows | 2024 covered |
|---|---:|---:|---:|---:|
| base | +0.0219 | +0.0205 | +0.0895 | +0.0895 |
| metrics | -0.0081 | -0.0096 | +0.0625 | +0.0626 |

Feature importances (share of split gain), per fit:

- base, fit with cutoff row 18984 (430,664 rows): hour 0.18, btc_r4 0.16, btc_r1 0.09, log_sigma 0.07, r24 0.07, rv24 0.06, r4 0.05, rv4 0.05
- base, fit with cutoff row 27744 (647,366 rows): btc_r4 0.18, hour 0.17, btc_r1 0.09, rv24 0.08, log_sigma 0.06, r72 0.06, r24 0.06, r4 0.04
- metrics, fit with cutoff row 18984 (430,664 rows): hour 0.12, btc_r4 0.11, btc_oi_24h 0.10, oi_24h 0.09, btc_r1 0.07, btc_prem_1 0.06, r24 0.04, rv24 0.04; the 10 new inputs together 0.32
- metrics, fit with cutoff row 27744 (647,366 rows): btc_r4 0.14, btc_oi_24h 0.10, hour 0.10, btc_r1 0.06, rv24 0.06, btc_prem_1 0.05, r24 0.05, r72 0.04; the 10 new inputs together 0.33

| Input | Missing, span rows | Missing, covered rows |
|---|---:|---:|
| oi_1h | 0.2% | 0.2% |
| oi_24h | 0.3% | 0.2% |
| oi_lev | 0.2% | 0.1% |
| tt_ls | 0.2% | 0.1% |
| tt_ls_24h | 0.3% | 0.2% |
| al_ls | 0.2% | 0.1% |
| btc_oi_24h | 0.4% | 0.4% |
| prem_1 | 0.1% | 0.1% |
| prem_8 | 0.1% | 0.1% |
| btc_prem_1 | 0.1% | 0.1% |

## Seen-period read (2025 – Oct 2026): seen, not evidence

Run at 2026-12-02T19:01:55Z, commit c544c71, as `[volbot3.seen]` fixes it: the same setting refit on 1 Jan 2025 and 1 Jan 2026 on all rows before, all 4 versions. Nothing here can pass. Amendment a1 not triggered: bookDepth covers every listed coin. Ledger total: 113 versions scored, 0 passed; 175 tries in all (`research/ledger.toml`; 171 by other studies, 4 by volbot3).

| Version, period | Trades | Gross | Costs | Funding | Net [98.75%] | Net − twin [98.75%] | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|
| base, 2025 | 45,896 | +13.5 | 22.8 | -1.2 | **-10.4** [-26.1, +12.2] | +12.3 [-3.1, +34.9] | 25 |
| base, Jan–Oct 2026 | 32,788 | +8.1 | 25.2 | -2.6 | **-19.7** [-31.4, -8.9] | +5.5 [-6.2, +16.5] | 15 |
| metrics, 2025 | 46,174 | +8.3 | 22.8 | -0.8 | **-15.3** [-29.8, +1.3] | +7.5 [-6.6, +23.9] | 22 |
| metrics, Jan–Oct 2026 | 32,244 | +9.0 | 25.2 | +0.4 | **-15.7** [-26.9, -4.8] | +9.4 [-1.7, +20.5] | 15 |
| book, 2025 | 40,881 | +11.5 | 22.6 | -1.1 | **-12.2** [-29.4, +12.1] | +10.4 [-6.5, +34.6] | 27 |
| book, Jan–Oct 2026 | 31,947 | +7.6 | 25.2 | -2.6 | **-20.2** [-32.1, -8.3] | +5.0 [-7.0, +16.8] | 16 |
| all, 2025 | 41,169 | +7.8 | 22.6 | -0.7 | **-15.5** [-30.6, +2.3] | +7.1 [-7.7, +24.8] | 22 |
| all, Jan–Oct 2026 | 31,509 | +8.2 | 25.2 | +0.4 | **-16.6** [-29.0, -4.1] | +8.6 [-3.9, +21.1] | 16 |

- **Did the new data change anything against base?** No clear change: metrics − base net -1.2 bp [-8.5, +5.3] (spans zero), gross -2.7; book − base net -1.4 bp [-4.9, +1.5] (spans zero), gross -1.5; all − base net -1.7 bp [-9.2, +5.0] (spans zero), gross -3.3. Each difference uses the same resampled days for both books.
- **Reference, volbot's D_hold on all its rows (not counted):** y2025 45,942 trades, net -10.4 bp, − twin +12.3; y2026_jan_oct 33,623 trades, net -20.1 bp, − twin +5.0; pooled_2025_26 79,565 trades, net -14.5 bp, − twin +9.2.

Rows in the read span: 406,702; inside the coverage: 402,063 (key hash 6131615335f7bbb7, the same for all four versions). Rows outside, by year: 2025 223, 2026 4,416. Signals outside the coverage (not traded by any version): base 2025 114, 2026 2,253; metrics 2025 125, 2026 2,684. Covered rows with all 8 book values valid: 92.8%. Counting only: without amendment a3 98.3%, without a2 and a3 99.8%.

Faults in Vision's bookDepth, in the half-hour windows of the run's coins. Frozen sides (amendment a2: the 1% and 2% notional agree within 1 USDT; left out), side-snapshots: y2025 asks 509,931 of 436,625,741 (0.1%), bids 3,205,668 of 436,625,741 (0.7%); y2026_jan_oct asks 1,569,418 of 430,841,820 (0.4%), bids 651,095 of 430,841,820 (0.2%); pooled_2025_26 asks 2,079,349 of 867,467,561 (0.2%), bids 3,856,763 of 867,467,561 (0.4%). Stuck sides (amendment a3: at least half of a window's clean snapshots repeat the previous 1% value; unmeasured), side-windows: y2025 asks 617,615 of 7,675,721 (8.0%), bids 623,219 of 7,627,960 (8.2%); y2026_jan_oct asks 18,873 of 7,604,452 (0.2%), bids 11,684 of 7,619,011 (0.2%); pooled_2025_26 asks 636,488 of 15,280,173 (4.2%), bids 634,903 of 15,246,971 (4.2%). The no-book skips each causes are in the counts table.

| Version | Signals | Held | No book (of which a2 frozen / a3 stuck sides) | Thin | Period end | Entry missing | Trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 203,749 | 125,024 | 0 | 0 | 19 | 22 | 78,684 |
| metrics | 206,110 | 127,647 | 0 | 0 | 22 | 23 | 78,418 |
| book | 203,749 | 116,031 | 12,678 (1,542 / 10,933) | 2,189 | 23 | 0 | 72,828 |
| all | 206,110 | 118,648 | 12,651 (1,300 / 11,150) | 2,110 | 23 | 0 | 72,678 |

| Version | Fee | Slippage | Long share | Trades/day | Timing twin | Win / break-even | Top 5 coins / all (USDT) | Top 5 trades (USDT) | Max DD (USDT) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| base | 10.0 | 13.8 | 39% | 117.6 | -17.7 | 49.0% / 50.8% | 11,386 / -112,403 | 6,956 | 138,892 |
| metrics | 10.0 | 13.8 | 40% | 117.2 | -19.0 | 49.4% / 51.3% | 10,346 / -121,308 | 6,741 | 133,738 |
| book | 10.0 | 13.7 | 39% | 108.9 | -18.8 | 48.9% / 50.8% | 10,170 / -114,123 | 6,118 | 138,893 |
| all | 10.0 | 13.7 | 40% | 108.6 | -25.9 | 49.2% / 51.1% | 10,669 / -116,205 | 5,365 | 127,524 |

| Cost sensitivity, pooled_2025_26 net (same entries) | base | metrics | book | all |
|---|---:|---:|---:|---:|
| registered | -14.3 | -15.5 | -15.7 | -16.0 |
| slip_x0 | -0.5 | -1.7 | -2.0 | -2.3 |
| slip_x0.5 | -7.4 | -8.6 | -8.8 | -9.1 |
| slip_x2 | -28.1 | -29.2 | -29.4 | -29.7 |
| fee_0.0004 | -12.3 | -13.5 | -13.7 | -14.0 |
| book_cost | -6.7 | -7.9 | -7.5 | -7.8 |

book_cost: slippage 0.0002 + 0.5 × (1000 / D1) × 0.01 a side with the trade side's D1; bookDepth has no spread, so this is a sensitivity, never the bar. Signals without a valid D1 keep the movers slippage: base 12,399, metrics 12,297, book 12,399, all 12,297.

**book.** Of 87,695 signals that reached the book check, thin 2.5%, no book 14.5%. By year: 2025 thin 2.0% / no book 21.8%, 2026 thin 3.3% / no book 2.8%. Top-20 rows: thin 2.2%; moment-only rows: thin 3.4%.

| Skipped signals had they been taken, pooled_2025_26 | Trades | Gross | Costs | Funding | Net |
|---|---:|---:|---:|---:|---:|
| thin | 2,185 | +72.0 | 30.5 | -4.7 | +36.8 |
| no_book | 12,660 | +39.1 | 23.9 | -1.8 | +13.4 |

| Factor (reported only) | Trades pooled_2025_26 | Net pooled_2025_26 | Net − twin | Net 2025 | Net 2026 |
|---|---:|---:|---:|---:|---:|
| 0.5 (registered) | 72,828 | -15.7 | +8.0 | -12.2 | -20.2 |
| 1/3 | 73,464 | -15.0 | +8.7 | -12.3 | -18.6 |
| 2/3 | 70,111 | -15.3 | +8.3 | -12.3 | -19.3 |

**all.** Of 87,439 signals that reached the book check, thin 2.4%, no book 14.5%. By year: 2025 thin 1.9% / no book 21.9%, 2026 thin 3.2% / no book 2.4%. Top-20 rows: thin 2.2%; moment-only rows: thin 3.1%.

| Skipped signals had they been taken, pooled_2025_26 | Trades | Gross | Costs | Funding | Net |
|---|---:|---:|---:|---:|---:|
| thin | 2,107 | +79.6 | 30.7 | -0.8 | +48.2 |
| no_book | 12,631 | +28.7 | 24.0 | -0.5 | +4.1 |

| Factor (reported only) | Trades pooled_2025_26 | Net pooled_2025_26 | Net − twin | Net 2025 | Net 2026 |
|---|---:|---:|---:|---:|---:|
| 0.5 (registered) | 72,678 | -16.0 | +7.7 | -15.5 | -16.6 |
| 1/3 | 73,267 | -15.6 | +8.2 | -15.7 | -15.4 |
| 2/3 | 69,948 | -16.7 | +6.9 | -17.8 | -15.3 |

| Correlation of prediction and 4 h target | 2025 all rows | 2025 covered | 2026 all rows | 2026 covered |
|---|---:|---:|---:|---:|
| base | +0.0643 | +0.0643 | +0.0212 | +0.0272 |
| metrics | +0.0522 | +0.0522 | +0.0340 | +0.0395 |

Feature importances (share of split gain), per fit:

- base, fit with cutoff row 36528 (881,636 rows): hour 0.21, btc_r4 0.13, btc_r1 0.12, r24 0.07, r72 0.07, rv24 0.07, log_sigma 0.06, dist_lo7 0.04
- base, fit with cutoff row 45288 (1,110,049 rows): btc_r4 0.19, hour 0.19, log_sigma 0.12, r24 0.07, btc_r1 0.07, r72 0.06, dist_lo7 0.04, r4 0.04
- metrics, fit with cutoff row 36528 (881,636 rows): hour 0.13, btc_oi_24h 0.10, btc_r4 0.10, btc_r1 0.09, r24 0.07, rv24 0.05, r72 0.05, btc_prem_1 0.04; the 10 new inputs together 0.29
- metrics, fit with cutoff row 45288 (1,110,049 rows): btc_r4 0.14, hour 0.14, log_sigma 0.10, btc_oi_24h 0.07, btc_r1 0.06, r72 0.05, r24 0.05, btc_prem_1 0.04; the 10 new inputs together 0.24

| Input | Missing, span rows | Missing, covered rows |
|---|---:|---:|
| oi_1h | 0.1% | 0.1% |
| oi_24h | 0.1% | 0.1% |
| oi_lev | 0.0% | 0.0% |
| tt_ls | 0.0% | 0.0% |
| tt_ls_24h | 0.0% | 0.0% |
| al_ls | 0.0% | 0.0% |
| btc_oi_24h | 0.0% | 0.0% |
| prem_1 | 1.4% | 0.7% |
| prem_8 | 1.4% | 0.7% |
| btc_prem_1 | 0.1% | 0.1% |

## Not tested here

- Any forward day.
- Slippage is the movers model, not measured; the book-cost read is a sensitivity (bookDepth has no spread).
- The book's side convention (positive percentages are asks) and the snapshot stamps are taken as Vision publishes them; metrics stamps' meaning is undocumented, so the last 5 minutes before T are left out.
- Fills at the open of the decision hour assume an order within a second of the bar close.
- No margin, liquidation, position limits or price bands; 1x notional. Funding uses the last-trade price at the settlement hour; Vision funding gaps count as zero.

# Volatile-coin learning bot (volbot): train run

Pre-registered in `volbot/preregistration.toml` (commit c8c0fb4) before any number below. Run 2026-11-29T14:26:42Z at commit 984ba26, 9 min. Paper only, not advice to trade anything. Data: Binance Vision, CC BY-NC-SA 4.0.

## The answer in one screen

Per trade, in bp of 1,000 USDT. Costs = fee + slippage. Funding is received (+) or paid (−). Intervals are 97.5% (5% over the 2 versions), from a 7-day block bootstrap over calendar days. Win rate / break-even: the share of trades that made money, against the share needed to break even with these average wins and losses. MDE80 is the smallest edge the period detects 80% of the time.

| Version, period | Trades | Gross | Costs | Funding | Net [97.5%] | Net − twin [97.5%] | Win / break-even | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D_hold (4 h hold), 2022–23 walk-forward | 81,527 | +8.1 | 18.6 | +0.2 | **-10.4** [-17.6, -2.9] | +8.3 [+1.1, +15.6] | 48.4% / 50.7% | 10 |
| D_hold (4 h hold), 2024 validation | 45,642 | +23.5 | 19.6 | -0.0 | **+3.8** [-8.2, +17.0] | +23.5 [+11.4, +36.8] | 50.6% / 49.9% | 17 |
| E_bracket (85/15 bracket), 2022–23 walk-forward | 110,577 | -4.6 | 19.6 | +0.1 | **-24.1** [-33.1, -17.3] | +6.1 [+3.1, +9.4] | 82.6% / 87.1% | 11 |
| E_bracket (85/15 bracket), 2024 validation | 65,615 | -5.0 | 20.7 | +0.1 | **-25.6** [-33.3, -16.5] | +8.9 [+2.2, +18.5] | 82.6% / 86.8% | 11 |

- **D_hold (4 h hold): gate passed.** 30+ trades in 2024: yes; 2024 net above 0: yes; 2022–24 net − twin above 0: yes.
- **E_bracket (85/15 bracket): gate missed.** 30+ trades in 2024: yes; 2024 net above 0: no; 2022–24 net − twin above 0: yes.
- **D_hold (4 h hold) in plain words:** it beat a coin flip before costs in both periods (net − twin interval above zero both times), but costs of about 19 bp a trade left a net of -10.4 bp in 2022–23 and +3.8 bp in 2024. A forward run of about 57 days would detect only about 44 bp a trade.
- **E_bracket (85/15 bracket) in plain words:** it beat a coin flip before costs in both periods (net − twin interval above zero both times), but costs of about 20 bp a trade left a net of -24.1 bp in 2022–23 and -25.6 bp in 2024. A forward run of about 57 days would detect only about 29 bp a trade.
- **Seen-period read, D_hold (4 h hold) (2025–Oct 2026, seen, not evidence): net -14.5 bp [-24.1, -2.4], net − twin +9.2 [-0.2, +21.2].**
- **Forward: an unscored demo on the live chart, by the owner's choice** (amendment 1, after the stop rule was reached on 29 Nov 2026). It has no pass, fail or inconclusive verdict and counts neither as a test nor toward the stop rule.
- **Versions tried in the project, with this one:** 102 scored, 0 passed; 148 tries in all (`research/ledger.toml`).

## Seen-period read (2025 – Oct 2026): seen, not evidence

Run once at 2026-11-29T15:32:58Z, commit 85b9b45, as `[volbot.seen]` fixes it: the same setting (d3_t300) refit on 1 Jan 2025 and 1 Jan 2026 on everything before. The all-trades analysis made this period seen, so nothing here can pass; it only tells whether the train-period pattern held. Correlation: 2025 +0.0643, Jan–Oct 2026 +0.0212.

| Version, period | Trades | Gross | Costs | Funding | Net [97.5%] | Net − twin [97.5%] | Win / break-even | MDE80 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D_hold (4 h hold), 2025 | 45,942 | +13.5 | 22.8 | -1.2 | **-10.4** [-25.1, +9.1] | +12.3 [-2.3, +32.1] | 49.5% / 50.9% | 23 |
| D_hold (4 h hold), Jan–Oct 2026 | 33,623 | +7.6 | 25.2 | -2.5 | **-20.1** [-30.4, -10.0] | +5.0 [-5.1, +15.3] | 48.3% / 50.5% | 14 |
| D_hold (4 h hold), pooled | 79,565 | +11.0 | 23.8 | -1.8 | **-14.5** [-24.1, -2.4] | +9.2 [-0.2, +21.2] | 49.0% / 50.8% | 15 |
| E_bracket (85/15 bracket), 2025 | 50,010 | -10.5 | 24.8 | -0.0 | **-35.4** [-45.4, -25.8] | +7.7 [+1.6, +14.6] | 82.6% / 86.0% | 13 |
| E_bracket (85/15 bracket), Jan–Oct 2026 | 31,847 | -13.1 | 28.5 | +0.5 | **-41.1** [-48.8, -32.2] | +4.0 [-2.4, +12.2] | 82.3% / 85.2% | 12 |
| E_bracket (85/15 bracket), pooled | 81,857 | -11.5 | 26.3 | +0.1 | **-37.6** [-45.0, -30.8] | +6.3 [+1.6, +11.3] | 82.5% / 85.6% | 9 |

| Cost sensitivity, pooled 2025–26 | D_hold (4 h hold) | E_bracket (85/15 bracket) |
|---|---:|---:|
| slip_x0 | -0.7 | -21.8 |
| slip_x0.5 | -7.6 | -29.8 |
| slip_x2 | -28.3 | -53.1 |
| fee_0.0004 | -12.5 | -35.6 |

- D_hold (4 h hold): top-20 rows net -19.9 bp, moment-only +0.1 bp; the top 5 coins made 11,382 USDT of -115,540; timing twin -20.1 bp.

- E_bracket (85/15 bracket): top-20 rows net -32.8 bp, moment-only -43.1 bp; the top 5 coins made 6,547 USDT of -308,058; timing twin -44.1 bp.

## What was built

- **Rows.** Every hour, the liquid USDT perps (20M USDT a day, about 30 days listed) that were among the day's 20 most volatile or in a moment (the last 4 h at least twice the coin's 7-day volatility, or the last hour's volume at least 4 times its 7-day hourly mean).
- **Model.** The house numpy GBT, refit each 1 Jan on everything before (purged). The 2024 correlation chose **d3_t300**.
- **Trades.** Long or short when the predicted 4 h move after funding beats the round-trip cost; one position per coin per version.

| Setting | 2024 correlation (selection) | 2022–23 correlation |
|---|---:|---:|
| d2_t100 | +0.0568 | +0.0024 |
| d2_t300 | +0.0715 | +0.0091 |
| d3_t100 | +0.0847 | +0.0017 |
| d3_t300 (chosen) | +0.0895 | +0.0128 |

Rows: 882,463 (713,497 top-20, 198,795 in a moment, 29,829 both); 882,141 with a target, 3,777 clipped at ±5. Distinct coins: 326 in a top 20, 347 in a moment. Signals 2022–24: 107,419 long, 210,874 short of 659,582 rows.

## D_hold (4 h hold), 2022–24 in detail

- Trades 127,169 (116.0 a day, 34.1% long), peak open positions 246; signals skipped because the coin was held: 191,076; entry bar missing: 27.
- Net -67,081 USDT in all; max drawdown of cumulative net 95,241 USDT (reported only). Timing twin (same coin and direction at a random row hour of the day): -19.2 bp against the version's -5.3.
- Exits: time 100.0%, gap 0.0%; two-sided bars 0; worst losing streak 96 trades; gap stops' share of the loss -0.0%.
- Coins: 348; the top 5 made 8,406 USDT (ARPAUSDT 1,819, UXLINKUSDT 1,810, TRBUSDT 1,763, EDUUSDT 1,518, 1000RATSUSDT 1,496); the worst 5: ZRXUSDT -2,487, ANCUSDT -2,538, DYDXUSDT -2,659, APEUSDT -3,664, UNFIUSDT -5,704. The top 5 trades made 6,086 USDT.

| Slice | Trades | Gross | Net | Net − twin | Net USDT | Win rate |
|---|---:|---:|---:|---:|---:|---:|
| top-20 rows | 89,685 | +12.7 | -5.0 | +13.1 | -45,235 | 49.1% |
| moment-only rows | 37,484 | +15.8 | -5.8 | +15.2 | -21,846 | 49.4% |
| year 2022 | 39,357 | +8.5 | -10.3 | +8.6 | -40,713 | 49.0% |
| year 2023 | 42,170 | +7.7 | -10.4 | +7.9 | -43,898 | 47.8% |
| year 2024 | 45,642 | +23.5 | +3.8 | +23.5 | 17,530 | 50.6% |

| Cost sensitivity (same entries) | 2022–24 net | 2024 net |
|---|---:|---:|
| registered (fee 5 bp, slippage model) | -5.3 | +3.8 |
| slip_x0 | +3.7 | +13.5 |
| slip_x0.5 | -0.8 | +8.7 |
| slip_x2 | -14.3 | -5.8 |
| fee_0.0004 | -3.3 | +5.8 |

## E_bracket (85/15 bracket), 2022–24 in detail

- Trades 176,192 (160.8 a day, 38.1% long), peak open positions 235; signals skipped because the coin was held: 142,082; entry bar missing: 19.
- Net -434,716 USDT in all; max drawdown of cumulative net 434,997 USDT (reported only). Timing twin (same coin and direction at a random row hour of the day): -31.5 bp against the version's -24.7.
- Exits: tp 82.7%, stop 17.3%, time 0.0%, period_end 0.0%, gap 0.0%, gap_stop 0.0%, gap_tp 0.0%; two-sided bars 6106; worst losing streak 195 trades; gap stops' share of the loss 0.0%.
- Coins: 348; the top 5 made 1,543 USDT (BANUSDT 401, ALPACAUSDT 319, EDUUSDT 302, ACEUSDT 263, XVSUSDT 257); the worst 5: DYDXUSDT -4,927, BNXUSDT -5,089, PEOPLEUSDT -5,103, UNFIUSDT -5,338, LUNAUSDT -6,575. The top 5 trades made 460 USDT.

| Slice | Trades | Gross | Net | Net − twin | Net USDT | Win rate |
|---|---:|---:|---:|---:|---:|---:|
| top-20 rows | 106,074 | +1.4 | -17.4 | +8.3 | -184,553 | 84.4% |
| moment-only rows | 70,118 | -14.0 | -35.7 | +5.3 | -250,163 | 79.9% |
| year 2022 | 62,467 | -8.9 | -28.8 | +4.6 | -179,644 | 81.7% |
| year 2023 | 48,110 | +1.1 | -18.1 | +7.9 | -87,000 | 83.8% |
| year 2024 | 65,615 | -5.0 | -25.6 | +8.9 | -168,072 | 82.6% |

| Cost sensitivity (same entries) | 2022–24 net | 2024 net |
|---|---:|---:|
| registered (fee 5 bp, slippage model) | -24.7 | -25.6 |
| slip_x0 | -15.2 | -15.5 |
| slip_x0.5 | -19.9 | -20.4 |
| slip_x2 | -34.2 | -35.6 |
| fee_0.0004 | -22.7 | -23.6 |

## What the model leaned on (chosen setting, fit for 2024)

btc_r4 18%, hour 17%, btc_r1 9%, rv24 8%, log_sigma 6%, r72 6%, r24 6%, r4 4%.

## Checks after the run (train data only, `-m lmap.volbot checks`)

- **Lookahead on the real panel: none found.** A panel cut at 2024-07-01 gives the same 764,994 rows, the same inputs and the same targets as the full panel.
- **The 2024 correlation is mostly timing of the whole market.** Hour means of prediction and target correlate +0.099; within the hour, across coins, only +0.025. So trades in the same hour are largely one bet, which the day-block intervals allow for.
- **It came in bursts:** 2024 correlation by quarter Q1 +0.074, Q2 +0.105, Q3 -0.003, Q4 +0.183; top-20 rows +0.049, moment-only rows +0.121.
- **The single inputs that carry it** (correlation with the target by year, 2021 / 2022 / 2023 / 2024): r24 -0.059 / -0.015 / -0.031 / -0.031; r4 -0.061 / +0.006 / -0.047 / -0.025; btc_r4 -0.058 / -0.005 / -0.046 / -0.015; btc_r1 -0.055 / +0.002 / -0.032 / -0.014; r1 -0.049 / -0.004 / -0.033 / -0.013; dist_hi7 -0.043 / -0.003 / -0.014 / -0.016. A negative sign on a recent move means short-term reversal: the model fades the last hours' move, the coin's own and BTC's.

## Not tested here

- Any forward day: not run. The forward run needs the owner's yes.
- Slippage is the movers model, not measured; a volatile coin in a moment may cost more.
- 1h bars: the bracket can't see the order of high and low inside a bar, so the stop counts first.
- Fills at the open of the decision hour assume an order within a second of the bar close.
- No margin, liquidation, position limits or price bands; 1x notional.
- One model for all coins; no order book or liquidation feed.

# Measured-cost recheck: tables (3 Dec 2026)

Written by `.venv\Scripts\python.exe -I -X utf8 -m lmap.costrecheck tables` from out/costrecheck/ (code `src/lmap/costrecheck.py`). The summary and the reading are in [cost-recheck-2026-12-03.md](cost-recheck-2026-12-03.md). Descriptive only: no verdict changes. Paper money on public Binance data; not advice. Derived numbers: CC BY-NC-SA 4.0, credit Binance Vision.

Recharge run 2026-12-03T14:33:46Z: 2,109,857 saved trades read, 1,728,009 from 2023 on, 1,666,673 recharged. Cost bar run 2026-12-03T14:28:40Z: 23,180,713 half-hour points of 655 coins. Spread model SHA-256 09a34ad7908f… (both runs: same).

Units: bp of the trade's notional per trade (round trip). Costs are fee + slippage; "charged" is what the study charged, "measured" is the cost model (fee + half-spread + book walk) on the same trades. In sections 1, 4 and 5 the cost, net and net − twin columns are on the recharged trades only; trades with no measured book cost are counted by cause and left out of both columns. Trade counts are rows of the saved files: volbot D_hold and volbot2 D_hold_taker are the same trades, saved twice.

## 1. Every saved trade file, per period

| Study | Version | Period | Trades | Recharged | No book point | Frozen or stuck side | No level fits | Cost charged | Cost measured | Net charged | Net measured | Net − twin charged | Net − twin measured |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| volbot | D_hold | train 2023-24 | 87,812 | 86,119 | 1,645 | 48 | 0 | 19.02 | 13.43 | -2.71 | 2.87 | 16.3 | 16.3 |
| volbot | D_hold | seen 2025-Oct 26 | 79,565 | 73,583 | 426 | 5,556 | 0 | 23.76 | 16.78 | -13.46 | -6.47 | 10.3 | 9.43 |
| volbot | E_bracket | train 2023-24 | 113,725 | 111,653 | 2,023 | 49 | 0 | 20.14 | 13.42 | -22.18 | -15.46 | 8.58 | 8.58 |
| volbot | E_bracket | seen 2025-Oct 26 | 81,857 | 75,672 | 468 | 5,717 | 0 | 26.25 | 16.34 | -36.25 | -26.33 | 7.31 | 7.37 |
| volbot2 | D_hold_taker | train 2023-24 | 87,812 | 86,119 | 1,645 | 48 | 0 | 19.02 | 13.43 | -2.71 | 2.87 | 16.3 | 16.3 |
| volbot2 | D_hold_taker | seen 2025-Oct 26 | 79,565 | 73,583 | 426 | 5,556 | 0 | 23.76 | 16.78 | -13.46 | -6.47 | 10.3 | 9.43 |
| volbot2 | xs_hold12 | train 2023-24 | 52,426 | 51,210 | 1,167 | 49 | 0 | 19.13 | 13.49 | 5.98 | 11.61 | 25.1 | 25.1 |
| volbot2 | xs_hold12 | seen 2025-Oct 26 | 45,300 | 41,669 | 331 | 3,300 | 0 | 23.18 | 16.18 | 0.59 | 7.61 | 23.78 | 21.32 |
| volbot2 | xs_hold24 | train 2023-24 | 34,935 | 33,898 | 997 | 40 | 0 | 19.2 | 13.51 | 7.69 | 13.37 | 26.88 | 26.88 |
| volbot2 | xs_hold24 | seen 2025-Oct 26 | 29,862 | 27,417 | 273 | 2,172 | 0 | 22.79 | 15.74 | -0.05 | 7.01 | 22.76 | 18.54 |
| volbot2 | xs_maker | train 2023-24 | 86,975 | 85,552 | 1,389 | 34 | 0 | 11.51 | 8.67 | 1.9 | 4.74 | 14.37 | 14.37 |
| volbot2 | xs_maker | seen 2025-Oct 26 | 78,955 | 73,751 | 405 | 4,799 | 0 | 13.88 | 10.34 | -7.7 | -4.16 | 7.74 | 6.59 |
| volbot2 | xs_strong | train 2023-24 | 41,569 | 40,726 | 815 | 28 | 0 | 19.45 | 13.4 | 8.08 | 14.14 | 27.54 | 27.54 |
| volbot2 | xs_strong | seen 2025-Oct 26 | 42,644 | 39,414 | 253 | 2,977 | 0 | 24.39 | 16.74 | -9.42 | -1.77 | 14.97 | 13.71 |
| volbot2 | mkt_taker | train 2023-24 | 971 | 945 | 26 | 0 | 0 | 14.21 | 10.05 | -5.11 | -0.95 | 9.1 | 9.1 |
| volbot2 | mkt_taker | seen 2025-Oct 26 | 508 | 413 | 2 | 93 | 0 | 14.24 | 10.05 | 12.39 | 16.58 | 26.63 | 25.4 |
| volbot2 | mkt_maker | train 2023-24 | 965 | 945 | 20 | 0 | 0 | 9.11 | 7.02 | -0.48 | 1.61 | 8.55 | 8.55 |
| volbot2 | mkt_maker | seen 2025-Oct 26 | 500 | 439 | 2 | 59 | 0 | 9.12 | 7.02 | 10.65 | 12.75 | 20.48 | 22.19 |
| volbot3 | base | train 2023-24 | 87,008 | 85,860 | 1,105 | 43 | 0 | 19.01 | 13.43 | -2.68 | 2.9 | 16.33 | 16.33 |
| volbot3 | base | seen 2025-Oct 26 | 78,684 | 72,996 | 167 | 5,521 | 0 | 23.75 | 16.77 | -13.39 | -6.41 | 10.36 | 9.48 |
| volbot3 | metrics | train 2023-24 | 89,407 | 88,057 | 1,295 | 55 | 0 | 19.03 | 13.46 | -8.59 | -3.02 | 10.43 | 10.43 |
| volbot3 | metrics | seen 2025-Oct 26 | 78,418 | 72,753 | 157 | 5,508 | 0 | 23.74 | 16.81 | -13.98 | -7.04 | 9.76 | 8.64 |
| volbot3 | book | train 2023-24 | 85,085 | 84,866 | 208 | 11 | 0 | 19.01 | 13.42 | -3.5 | 2.09 | 15.51 | 15.51 |
| volbot3 | book | seen 2025-Oct 26 | 72,828 | 72,024 | 79 | 725 | 0 | 23.69 | 16.72 | -14.17 | -7.2 | 9.52 | 8.88 |
| volbot3 | all | train 2023-24 | 87,306 | 87,070 | 222 | 14 | 0 | 19.02 | 13.44 | -8.55 | -2.97 | 10.47 | 10.47 |
| volbot3 | all | seen 2025-Oct 26 | 72,678 | 71,835 | 80 | 763 | 0 | 23.68 | 16.76 | -14.55 | -7.62 | 9.13 | 8.41 |
| movers | MOM_K2_24h | train 2023-24 | 2,897 | 2,827 | 45 | 25 | 0 | 20.54 | 13.41 | -8.84 | -1.71 | 11.71 | 11.71 |
| movers | MOM_K5_24h | train 2023-24 | 7,158 | 6,989 | 109 | 60 | 0 | 20.21 | 13.36 | -15.07 | -8.22 | 5.14 | 5.14 |
| movers | MOM_K5_24h_stop | train 2023-24 | 7,158 | 6,990 | 108 | 60 | 0 | 20.19 | 13.37 | -22.32 | -15.49 | 8.42 | 8.42 |
| movers | MOM_K5_72h | train 2023-24 | 7,138 | 6,935 | 131 | 72 | 0 | 20.26 | 13.38 | -10.13 | -3.24 | 10.14 | 10.15 |
| movers | REV_K2_24h | train 2023-24 | 2,897 | 2,827 | 45 | 25 | 0 | 20.54 | 13.41 | -32.26 | -25.12 | -11.71 | -11.7 |
| movers | REV_K5_24h | train 2023-24 | 7,158 | 6,989 | 109 | 60 | 0 | 20.21 | 13.36 | -25.35 | -18.5 | -5.14 | -5.14 |
| movers | REV_K5_24h_stop | train 2023-24 | 7,158 | 6,988 | 115 | 55 | 0 | 20.2 | 13.37 | -39.17 | -32.34 | -8.44 | -8.44 |
| movers | REV_K5_72h | train 2023-24 | 7,138 | 6,935 | 131 | 72 | 0 | 20.27 | 13.38 | -30.42 | -23.52 | -10.14 | -10.14 |
| s1hist | V0_replication | train 2023-24 | 26,466 | 26,057 | 381 | 28 | 0 | 12 | 10.04 | -12.27 | -10.31 | -0.27 | -0.27 |
| s1hist | V1_strong_burst | train 2023-24 | 17,003 | 16,742 | 238 | 23 | 0 | 12 | 10.04 | -12.12 | -10.15 | -0.11 | -0.11 |
| s1hist | V2_long_hold | train 2023-24 | 14,651 | 14,393 | 236 | 22 | 0 | 12 | 10.04 | -12.46 | -10.49 | -0.46 | -0.46 |
| s1hist | V3_cross_asset | train 2023-24 | 2,449 | 2,403 | 42 | 4 | 0 | 12 | 10.04 | -11.79 | -9.83 | 0.21 | 0.21 |
| s1hist | V4_spot_agrees | train 2023-24 | 10,022 | 9,860 | 151 | 11 | 0 | 12 | 10.04 | -12.24 | -10.28 | -0.24 | -0.24 |
| s1hist | V5_strong_and_long | train 2023-24 | 11,356 | 11,169 | 169 | 18 | 0 | 12 | 10.04 | -11.88 | -9.92 | 0.12 | 0.12 |


Not recharged: the same files' trades before 2023 (bookDepth starts on 1 Jan 2023). As charged, all trades:

| Study | Version | Trades | Cost charged | Net charged |
|---|---|---|---|---|
| volbot | D_hold | 39,357 | 18.97 | -10.34 |
| volbot | E_bracket | 62,467 | 19.78 | -28.76 |
| volbot2 | D_hold_taker | 39,357 | 18.97 | -10.34 |
| volbot2 | xs_hold12 | 21,974 | 18.9 | 6.3 |
| volbot2 | xs_hold24 | 13,966 | 18.88 | 16.62 |
| volbot2 | xs_maker | 39,035 | 11.48 | -6.41 |
| volbot2 | xs_strong | 21,011 | 19.48 | -14.36 |
| volbot2 | mkt_taker | 1,265 | 14.3 | -25.88 |
| volbot2 | mkt_maker | 1,262 | 9.15 | -21.77 |
| movers | MOM_K2_24h | 2,968 | 21 | -7.43 |
| movers | MOM_K5_24h | 7,211 | 20.65 | -25.69 |
| movers | MOM_K5_24h_stop | 7,211 | 20.64 | -32.56 |
| movers | MOM_K5_72h | 7,211 | 20.72 | -20.63 |
| movers | REV_K2_24h | 2,968 | 21 | -34.57 |
| movers | REV_K5_24h | 7,211 | 20.65 | -15.61 |
| movers | REV_K5_24h_stop | 7,211 | 20.65 | -21.48 |
| movers | REV_K5_72h | 7,211 | 20.73 | -20.81 |
| s1hist | V0_replication | 29,158 | 12 | -12.67 |
| s1hist | V1_strong_burst | 18,460 | 12 | -12.61 |
| s1hist | V2_long_hold | 18,578 | 12 | -12.59 |
| s1hist | V3_cross_asset | 2,468 | 12 | -12.18 |
| s1hist | V4_spot_agrees | 10,675 | 12 | -12.78 |
| s1hist | V5_strong_and_long | 13,613 | 12 | -12.21 |


Per side, on the recharged trades: the slippage charged against the model's half-spread and walk, and where the half-spread came from (taker sides; % of sides).

| Study | Version | Period | Slippage charged a side | Half-spread a side | Walk a side | Spread measured % | fitted % | floor (2 bp) % |
|---|---|---|---|---|---|---|---|---|
| volbot | D_hold | train 2023-24 | 4.5 | 1.56 | 0.15 | 1.4 | 98.6 | 0 |
| volbot | D_hold | seen 2025-Oct 26 | 6.89 | 2.27 | 1.13 | 0 | 100 | 0 |
| volbot | E_bracket | train 2023-24 | 5.07 | 1.55 | 0.16 | 1.3 | 98.7 | 0 |
| volbot | E_bracket | seen 2025-Oct 26 | 8.11 | 2.25 | 0.92 | 0 | 100 | 0 |
| volbot2 | D_hold_taker | train 2023-24 | 4.5 | 1.56 | 0.15 | 1.4 | 98.6 | 0 |
| volbot2 | D_hold_taker | seen 2025-Oct 26 | 6.89 | 2.27 | 1.13 | 0 | 100 | 0 |
| volbot2 | xs_hold12 | train 2023-24 | 4.54 | 1.58 | 0.16 | 1.3 | 98.7 | 0 |
| volbot2 | xs_hold12 | seen 2025-Oct 26 | 6.62 | 2.15 | 0.96 | 0 | 100 | 0 |
| volbot2 | xs_hold24 | train 2023-24 | 4.57 | 1.58 | 0.16 | 1.4 | 98.6 | 0 |
| volbot2 | xs_hold24 | seen 2025-Oct 26 | 6.45 | 2.07 | 0.84 | 0 | 100 | 0 |
| volbot2 | xs_maker | train 2023-24 | 4.5 | 1.51 | 0.16 | 1.4 | 98.6 | 0 |
| volbot2 | xs_maker | seen 2025-Oct 26 | 6.89 | 2.23 | 1.12 | 0 | 100 | 0 |
| volbot2 | xs_strong | train 2023-24 | 4.71 | 1.54 | 0.15 | 1.2 | 98.8 | 0 |
| volbot2 | xs_strong | seen 2025-Oct 26 | 7.2 | 2.27 | 1.11 | 0 | 100 | 0 |
| volbot2 | mkt_taker | train 2023-24 | 2.1 | 0.02 | 0 | 0.8 | 99.2 | 0 |
| volbot2 | mkt_taker | seen 2025-Oct 26 | 2.12 | 0.02 | 0 | 0 | 100 | 0 |
| volbot2 | mkt_maker | train 2023-24 | 2.1 | 0.02 | 0 | 0.8 | 99.2 | 0 |
| volbot2 | mkt_maker | seen 2025-Oct 26 | 2.11 | 0.02 | 0 | 0 | 100 | 0 |
| volbot3 | base | train 2023-24 | 4.5 | 1.56 | 0.15 | 1.4 | 98.6 | 0 |
| volbot3 | base | seen 2025-Oct 26 | 6.88 | 2.28 | 1.12 | 0 | 100 | 0 |
| volbot3 | metrics | train 2023-24 | 4.51 | 1.57 | 0.16 | 1.4 | 98.6 | 0 |
| volbot3 | metrics | seen 2025-Oct 26 | 6.88 | 2.29 | 1.12 | 0 | 100 | 0 |
| volbot3 | book | train 2023-24 | 4.5 | 1.55 | 0.15 | 1.4 | 98.6 | 0 |
| volbot3 | book | seen 2025-Oct 26 | 6.85 | 2.27 | 1.1 | 0 | 100 | 0 |
| volbot3 | all | train 2023-24 | 4.5 | 1.56 | 0.15 | 1.5 | 98.6 | 0 |
| volbot3 | all | seen 2025-Oct 26 | 6.85 | 2.29 | 1.1 | 0 | 100 | 0 |
| movers | MOM_K2_24h | train 2023-24 | 5.31 | 1.57 | 0.16 | 1.5 | 98.5 | 0 |
| movers | MOM_K5_24h | train 2023-24 | 5.13 | 1.52 | 0.17 | 1.5 | 98.5 | 0 |
| movers | MOM_K5_24h_stop | train 2023-24 | 5.13 | 1.53 | 0.17 | 1.5 | 98.5 | 0 |
| movers | MOM_K5_72h | train 2023-24 | 5.13 | 1.52 | 0.17 | 1.6 | 98.4 | 0 |
| movers | REV_K2_24h | train 2023-24 | 5.31 | 1.57 | 0.16 | 1.5 | 98.5 | 0 |
| movers | REV_K5_24h | train 2023-24 | 5.13 | 1.52 | 0.17 | 1.5 | 98.5 | 0 |
| movers | REV_K5_24h_stop | train 2023-24 | 5.13 | 1.53 | 0.17 | 1.5 | 98.5 | 0 |
| movers | REV_K5_72h | train 2023-24 | 5.13 | 1.52 | 0.17 | 1.6 | 98.4 | 0 |
| s1hist | V0_replication | train 2023-24 | 1 | 0.01 | 0 | 1.5 | 98.5 | 0 |
| s1hist | V1_strong_burst | train 2023-24 | 1 | 0.01 | 0 | 1.4 | 98.6 | 0 |
| s1hist | V2_long_hold | train 2023-24 | 1 | 0.01 | 0 | 1.4 | 98.6 | 0 |
| s1hist | V3_cross_asset | train 2023-24 | 1 | 0.01 | 0 | 1.2 | 98.8 | 0 |
| s1hist | V4_spot_agrees | train 2023-24 | 1 | 0.01 | 0 | 1.2 | 98.8 | 0 |
| s1hist | V5_strong_and_long | train 2023-24 | 1 | 0.01 | 0 | 1.4 | 98.6 | 0 |


## 2. The volbot family's train gates, charged and with the model

Check 2 of each gate is "mean net per trade > 0" in each window but the pooled one, check 3 the pooled mean (net − twin) > 0. Means over all the window's trades (volbot2: over its attempts, as its gate counts them); a trade with no measured book cost keeps its charged numbers. 2022 has no bookDepth, so a window with 2022 in it adds the version's mean 2023 change per trade to its 2022 trades (marked "2022 estimated").

| Study | Version | Window | Trades | Divided by | Recharged | Before 2023 | No book cost | Net charged | Net, model | Net − twin charged | Net − twin, model | 2022 estimated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| volbot | D_hold | 2024 | 45,642 | 45,642 | 45,396 | 0 | 246 | 3.84 | 10.5 | 23.49 | 23.49 |  |
| volbot | D_hold | 2022-24 | 127,169 | 127,169 | 86,119 | 39,357 | 1,693 | -5.27 | -0.15 | 13.73 | 13.73 | yes |
| volbot | E_bracket | 2024 | 65,615 | 65,615 | 65,358 | 0 | 257 | -25.61 | -17.95 | 8.86 | 8.86 |  |
| volbot | E_bracket | 2022-24 | 176,192 | 176,192 | 111,653 | 62,467 | 2,072 | -24.67 | -18.52 | 7.1 | 7.1 | yes |
| volbot2 | D_hold_taker | 2022-23 | 81,527 | 81,527 | 40,723 | 39,357 | 1,447 | -10.38 | -6.12 | 8.26 | 8.26 | yes |
| volbot2 | D_hold_taker | 2024 | 45,642 | 45,642 | 45,396 | 0 | 246 | 3.84 | 10.5 | 23.49 | 23.49 |  |
| volbot2 | D_hold_taker | 2022-24 | 127,169 | 127,169 | 86,119 | 39,357 | 1,693 | -5.27 | -0.15 | 13.73 | 13.73 | yes |
| volbot2 | xs_hold12 | 2022-23 | 46,710 | 46,710 | 23,757 | 21,974 | 979 | -6.31 | -2.07 | 12.34 | 12.34 | yes |
| volbot2 | xs_hold12 | 2024 | 27,690 | 27,690 | 27,453 | 0 | 237 | 25.36 | 32.07 | 45.11 | 45.11 |  |
| volbot2 | xs_hold12 | 2022-24 | 74,400 | 74,400 | 51,210 | 21,974 | 1,216 | 5.48 | 10.63 | 24.53 | 24.53 | yes |
| volbot2 | xs_hold24 | 2022-23 | 30,038 | 30,038 | 15,239 | 13,966 | 833 | -8.72 | -4.5 | 9.95 | 9.95 | yes |
| volbot2 | xs_hold24 | 2024 | 18,863 | 18,863 | 18,659 | 0 | 204 | 35.36 | 42.08 | 55.13 | 55.13 |  |
| volbot2 | xs_hold24 | 2022-24 | 48,901 | 48,901 | 33,898 | 13,966 | 1,037 | 8.28 | 13.46 | 27.38 | 27.38 | yes |
| volbot2 | xs_maker | 2022-23 | 80,688 | 82,527 | 40,422 | 39,035 | 1,231 | -6.46 | -4.32 | 5.8 | 5.79 | yes |
| volbot2 | xs_maker | 2024 | 45,322 | 46,008 | 45,130 | 0 | 192 | 8.8 | 12.12 | 21.3 | 21.3 |  |
| volbot2 | xs_maker | 2022-24 | 126,010 | 128,535 | 85,552 | 39,035 | 1,423 | -1 | 1.57 | 11.35 | 11.34 | yes |
| volbot2 | xs_strong | 2022-23 | 40,430 | 40,430 | 18,689 | 21,011 | 730 | -9.6 | -5.05 | 9.45 | 9.45 | yes |
| volbot2 | xs_strong | 2024 | 22,150 | 22,150 | 22,037 | 0 | 113 | 19.19 | 26.42 | 39.37 | 39.38 |  |
| volbot2 | xs_strong | 2022-24 | 62,580 | 62,580 | 40,726 | 21,011 | 843 | 0.59 | 6.09 | 20.04 | 20.05 | yes |
| volbot2 | mkt_taker | 2022-23 | 1,634 | 1,634 | 345 | 1,265 | 24 | -20.97 | -16.88 | -6.68 | -6.68 | yes |
| volbot2 | mkt_taker | 2024 | 602 | 602 | 600 | 0 | 2 | -7.89 | -3.73 | 6.33 | 6.33 |  |
| volbot2 | mkt_taker | 2022-24 | 2,236 | 2,236 | 945 | 1,265 | 26 | -17.45 | -13.34 | -3.18 | -3.18 | yes |
| volbot2 | mkt_maker | 2022-23 | 1,627 | 1,637 | 345 | 1,262 | 20 | -16.53 | -14.5 | -7.23 | -7.23 | yes |
| volbot2 | mkt_maker | 2024 | 600 | 603 | 600 | 0 | 0 | -2.97 | -0.89 | 6.14 | 6.14 |  |
| volbot2 | mkt_maker | 2022-24 | 2,227 | 2,240 | 945 | 1,262 | 20 | -12.88 | -10.83 | -3.63 | -3.63 | yes |
| volbot3 | base | 2023 | 41,453 | 41,453 | 40,500 | 0 | 953 | -10.92 | -6.69 | 7.4 | 7.4 |  |
| volbot3 | base | 2024 | 45,555 | 45,555 | 45,360 | 0 | 195 | 3.86 | 10.53 | 23.5 | 23.5 |  |
| volbot3 | base | 2023-24 | 87,008 | 87,008 | 85,860 | 0 | 1,148 | -3.18 | 2.32 | 15.83 | 15.83 |  |
| volbot3 | metrics | 2023 | 44,003 | 44,003 | 42,863 | 0 | 1,140 | -18.07 | -13.76 | 0.34 | 0.34 |  |
| volbot3 | metrics | 2024 | 45,404 | 45,404 | 45,194 | 0 | 210 | -0.08 | 6.54 | 19.54 | 19.54 |  |
| volbot3 | metrics | 2023-24 | 89,407 | 89,407 | 88,057 | 0 | 1,350 | -8.93 | -3.45 | 10.09 | 10.09 |  |
| volbot3 | book | 2023 | 39,964 | 39,964 | 39,773 | 0 | 191 | -11.04 | -6.73 | 7.25 | 7.26 |  |
| volbot3 | book | 2024 | 45,121 | 45,121 | 45,093 | 0 | 28 | 2.97 | 9.67 | 22.61 | 22.61 |  |
| volbot3 | book | 2023-24 | 85,085 | 85,085 | 84,866 | 0 | 219 | -3.61 | 1.97 | 15.39 | 15.4 |  |
| volbot3 | all | 2023 | 42,312 | 42,312 | 42,097 | 0 | 215 | -16.84 | -12.43 | 1.54 | 1.54 |  |
| volbot3 | all | 2024 | 44,994 | 44,994 | 44,973 | 0 | 21 | -0.98 | 5.67 | 18.63 | 18.63 |  |
| volbot3 | all | 2023-24 | 87,306 | 87,306 | 87,070 | 0 | 236 | -8.67 | -3.1 | 10.35 | 10.35 |  |


## 3. Scored test variants: where the slippage line could move the arithmetic

From the published test numbers in out/alltrades_2026-11-29.json (73 variants); no test trade was read or recharged. "Stays a fail while slippage ≥": below this slippage per trade the test mean would be above zero. "Check 1 holds if slippage <": below this the net interval's low end would clear zero. The other 70 variants have neither bound above zero: not even zero slippage would move them.

| Study | Variant | Coin | Trades | Verdict as scored | Net | Slippage charged | Net interval, low end | Stays a fail while slippage ≥ | Check 1 holds if slippage < |
|---|---|---|---|---|---|---|---|---|---|
| movers | REV_K5_24h | top-50 alts | 6,673 | fail | -20.36 | 23.63 | -109.2 | 3.27 |  |
| movers | MOM_K5_24h_stop | top-50 alts | 6,673 | fail | -22.27 | 23.58 | -96 | 1.32 |  |
| crowd | B4_sum7d_72h | BTCUSDT | 40 | inconclusive | 110.15 | 2 | -0.8 |  | 1.21 |


## 4. By year (recharged trades only)

| Study | Version | Year | Trades | Cost charged | Cost measured | Net charged | Net measured | Net − twin charged | Net − twin measured |
|---|---|---|---|---|---|---|---|---|---|
| volbot | D_hold | 2023 | 40,723 | 18.31 | 13.97 | -10.26 | -5.92 | 8.05 | 8.05 |
| volbot | D_hold | 2024 | 45,396 | 19.65 | 12.95 | 4.06 | 10.75 | 23.7 | 23.7 |
| volbot | D_hold | 2025 | 40,950 | 22.6 | 15.62 | -8.76 | -1.78 | 13.84 | 12.77 |
| volbot | D_hold | 2026 | 32,633 | 25.22 | 18.22 | -19.37 | -12.37 | 5.85 | 5.25 |
| volbot | E_bracket | 2023 | 46,295 | 19.33 | 13.99 | -17.53 | -12.19 | 7.95 | 7.95 |
| volbot | E_bracket | 2024 | 65,358 | 20.72 | 13.02 | -25.47 | -17.77 | 9.02 | 9.02 |
| volbot | E_bracket | 2025 | 44,743 | 24.61 | 15.47 | -33.24 | -24.1 | 9.09 | 9.16 |
| volbot | E_bracket | 2026 | 30,929 | 28.63 | 17.6 | -40.6 | -29.56 | 4.74 | 4.77 |
| volbot2 | D_hold_taker | 2023 | 40,723 | 18.31 | 13.97 | -10.26 | -5.92 | 8.05 | 8.05 |
| volbot2 | D_hold_taker | 2024 | 45,396 | 19.65 | 12.95 | 4.06 | 10.75 | 23.7 | 23.7 |
| volbot2 | D_hold_taker | 2025 | 40,950 | 22.6 | 15.62 | -8.76 | -1.78 | 13.84 | 12.77 |
| volbot2 | D_hold_taker | 2026 | 32,633 | 25.22 | 18.22 | -19.37 | -12.37 | 5.85 | 5.25 |
| volbot2 | xs_hold12 | 2023 | 23,757 | 18.4 | 14.07 | -16.43 | -12.1 | 1.97 | 1.97 |
| volbot2 | xs_hold12 | 2024 | 27,453 | 19.75 | 12.99 | 25.37 | 32.14 | 45.13 | 45.12 |
| volbot2 | xs_hold12 | 2025 | 23,849 | 22.12 | 15.09 | 8.33 | 15.37 | 30.45 | 26.56 |
| volbot2 | xs_hold12 | 2026 | 17,820 | 24.61 | 17.64 | -9.77 | -2.77 | 14.86 | 14.32 |
| volbot2 | xs_hold24 | 2023 | 15,239 | 18.47 | 14.13 | -28.09 | -23.76 | -9.63 | -9.63 |
| volbot2 | xs_hold24 | 2024 | 18,659 | 19.79 | 13 | 36.9 | 43.7 | 56.69 | 56.69 |
| volbot2 | xs_hold24 | 2025 | 16,168 | 21.76 | 14.74 | 11.2 | 18.24 | 32.97 | 27.16 |
| volbot2 | xs_hold24 | 2026 | 11,249 | 24.27 | 17.19 | -16.22 | -9.12 | 8.07 | 6.18 |
| volbot2 | xs_maker | 2023 | 40,422 | 11.16 | 8.94 | -6.31 | -4.09 | 5.91 | 5.9 |
| volbot2 | xs_maker | 2024 | 45,130 | 11.83 | 8.44 | 9.26 | 12.65 | 21.96 | 21.96 |
| volbot2 | xs_maker | 2025 | 41,000 | 13.3 | 9.77 | -4.59 | -1.05 | 10.41 | 9.2 |
| volbot2 | xs_maker | 2026 | 32,751 | 14.6 | 11.06 | -11.6 | -8.05 | 4.41 | 3.34 |
| volbot2 | xs_strong | 2023 | 18,689 | 18.59 | 13.95 | -5.05 | -0.42 | 13.53 | 13.53 |
| volbot2 | xs_strong | 2024 | 22,037 | 20.19 | 12.92 | 19.23 | 26.49 | 39.41 | 39.41 |
| volbot2 | xs_strong | 2025 | 22,246 | 23.26 | 15.67 | -9.3 | -1.71 | 13.96 | 12.25 |
| volbot2 | xs_strong | 2026 | 17,168 | 25.87 | 18.14 | -9.58 | -1.84 | 16.28 | 15.59 |
| volbot2 | mkt_taker | 2023 | 345 | 14.21 | 10.06 | -0.22 | 3.93 | 13.99 | 13.99 |
| volbot2 | mkt_taker | 2024 | 600 | 14.21 | 10.04 | -7.93 | -3.75 | 6.28 | 6.28 |
| volbot2 | mkt_taker | 2025 | 321 | 14.24 | 10.05 | 19.51 | 23.7 | 33.75 | 32.19 |
| volbot2 | mkt_taker | 2026 | 92 | 14.24 | 10.05 | -12.45 | -8.26 | 1.8 | 1.8 |
| volbot2 | mkt_maker | 2023 | 345 | 9.11 | 7.03 | 3.88 | 5.96 | 12.69 | 12.69 |
| volbot2 | mkt_maker | 2024 | 600 | 9.11 | 7.02 | -2.98 | -0.9 | 6.17 | 6.17 |
| volbot2 | mkt_maker | 2025 | 349 | 9.12 | 7.02 | 17.72 | 19.82 | 27.73 | 30.66 |
| volbot2 | mkt_maker | 2026 | 90 | 9.12 | 7.02 | -16.76 | -14.67 | -7.64 | -7.64 |
| volbot3 | base | 2023 | 40,500 | 18.3 | 13.97 | -10.19 | -5.86 | 8.11 | 8.11 |
| volbot3 | base | 2024 | 45,360 | 19.65 | 12.95 | 4.03 | 10.73 | 23.67 | 23.67 |
| volbot3 | base | 2025 | 40,905 | 22.6 | 15.63 | -8.74 | -1.77 | 13.85 | 12.77 |
| volbot3 | base | 2026 | 32,091 | 25.22 | 18.24 | -19.31 | -12.33 | 5.9 | 5.29 |
| volbot3 | metrics | 2023 | 42,863 | 18.4 | 13.97 | -17.56 | -13.13 | 0.83 | 0.83 |
| volbot3 | metrics | 2024 | 45,194 | 19.62 | 12.97 | -0.08 | 6.57 | 19.54 | 19.54 |
| volbot3 | metrics | 2025 | 41,162 | 22.6 | 15.7 | -12.86 | -5.96 | 9.74 | 8.5 |
| volbot3 | metrics | 2026 | 31,591 | 25.21 | 18.25 | -15.42 | -8.46 | 9.79 | 8.81 |
| volbot3 | book | 2023 | 39,773 | 18.29 | 13.96 | -10.87 | -6.55 | 7.41 | 7.41 |
| volbot3 | book | 2024 | 45,093 | 19.64 | 12.94 | 3.01 | 9.71 | 22.65 | 22.65 |
| volbot3 | book | 2025 | 40,427 | 22.52 | 15.58 | -9.85 | -2.9 | 12.67 | 11.95 |
| volbot3 | book | 2026 | 31,597 | 25.18 | 18.19 | -19.69 | -12.69 | 5.48 | 4.96 |
| volbot3 | all | 2023 | 42,097 | 18.39 | 13.96 | -16.64 | -12.2 | 1.75 | 1.75 |
| volbot3 | all | 2024 | 44,973 | 19.61 | 12.96 | -0.98 | 5.67 | 18.63 | 18.63 |
| volbot3 | all | 2025 | 40,685 | 22.54 | 15.65 | -13.44 | -6.54 | 9.1 | 8.22 |
| volbot3 | all | 2026 | 31,150 | 25.17 | 18.2 | -16 | -9.03 | 9.17 | 8.65 |
| movers | MOM_K2_24h | 2023 | 1,384 | 19.64 | 13.79 | 3.27 | 9.12 | 22.92 | 22.92 |
| movers | MOM_K2_24h | 2024 | 1,443 | 21.4 | 13.04 | -20.45 | -12.09 | 0.96 | 0.96 |
| movers | MOM_K5_24h | 2023 | 3,420 | 19.4 | 13.79 | 3.02 | 8.63 | 22.43 | 22.43 |
| movers | MOM_K5_24h | 2024 | 3,569 | 20.98 | 12.94 | -32.41 | -24.37 | -11.42 | -11.42 |
| movers | MOM_K5_24h_stop | 2023 | 3,420 | 19.39 | 13.81 | -9.7 | -4.11 | 21.71 | 21.71 |
| movers | MOM_K5_24h_stop | 2024 | 3,570 | 20.96 | 12.95 | -34.4 | -26.39 | -4.32 | -4.31 |
| movers | MOM_K5_72h | 2023 | 3,386 | 19.47 | 13.82 | 22.54 | 28.2 | 42.02 | 42.03 |
| movers | MOM_K5_72h | 2024 | 3,549 | 21.03 | 12.96 | -41.3 | -33.23 | -20.27 | -20.27 |
| movers | REV_K2_24h | 2023 | 1,384 | 19.64 | 13.79 | -42.57 | -36.71 | -22.92 | -22.91 |
| movers | REV_K2_24h | 2024 | 1,443 | 21.4 | 13.04 | -22.36 | -14 | -0.96 | -0.95 |
| movers | REV_K5_24h | 2023 | 3,420 | 19.4 | 13.8 | -41.84 | -36.22 | -22.43 | -22.43 |
| movers | REV_K5_24h | 2024 | 3,569 | 20.98 | 12.94 | -9.56 | -1.52 | 11.42 | 11.43 |
| movers | REV_K5_24h_stop | 2023 | 3,418 | 19.4 | 13.81 | -52.63 | -47.04 | -21.38 | -21.38 |
| movers | REV_K5_24h_stop | 2024 | 3,570 | 20.96 | 12.95 | -26.28 | -18.27 | 3.95 | 3.96 |
| movers | REV_K5_72h | 2023 | 3,386 | 19.47 | 13.82 | -61.5 | -55.85 | -42.02 | -42.02 |
| movers | REV_K5_72h | 2024 | 3,549 | 21.03 | 12.95 | -0.76 | 7.32 | 20.27 | 20.28 |
| s1hist | V0_replication | 2023 | 12,605 | 12 | 10.05 | -12.22 | -10.27 | -0.22 | -0.22 |
| s1hist | V0_replication | 2024 | 13,452 | 12 | 10.03 | -12.32 | -10.35 | -0.32 | -0.32 |
| s1hist | V1_strong_burst | 2023 | 8,120 | 12 | 10.05 | -12.22 | -10.27 | -0.22 | -0.22 |
| s1hist | V1_strong_burst | 2024 | 8,622 | 12 | 10.03 | -12.01 | -10.04 | -0.01 | -0.01 |
| s1hist | V2_long_hold | 2023 | 6,751 | 12 | 10.05 | -12.46 | -10.51 | -0.46 | -0.46 |
| s1hist | V2_long_hold | 2024 | 7,642 | 12 | 10.03 | -12.45 | -10.48 | -0.45 | -0.45 |
| s1hist | V3_cross_asset | 2023 | 1,203 | 12 | 10.05 | -11.45 | -9.5 | 0.55 | 0.55 |
| s1hist | V3_cross_asset | 2024 | 1,200 | 12 | 10.03 | -12.13 | -10.16 | -0.13 | -0.13 |
| s1hist | V4_spot_agrees | 2023 | 4,760 | 12 | 10.05 | -12.06 | -10.11 | -0.06 | -0.06 |
| s1hist | V4_spot_agrees | 2024 | 5,100 | 12 | 10.03 | -12.41 | -10.44 | -0.41 | -0.41 |
| s1hist | V5_strong_and_long | 2023 | 5,267 | 12 | 10.05 | -11.57 | -9.62 | 0.43 | 0.43 |
| s1hist | V5_strong_and_long | 2024 | 5,902 | 12 | 10.03 | -12.16 | -10.19 | -0.16 | -0.16 |


## 5. By coin group, every version of a study pooled (variant-trades)

| Study | Group | Variant-trades | Cost charged | Cost measured | Slippage charged a side | Half-spread a side | Walk a side | Spread floor % |
|---|---|---|---|---|---|---|---|---|
| volbot | BTC and ETH | 1,904 | 14.25 | 10.05 | 2.12 | 0.02 | 0 | 0 |
| volbot | rest of top 10 | 15,773 | 16.81 | 11.72 | 3.4 | 0.73 | 0.13 | 0 |
| volbot | top 11-50 | 66,859 | 18.81 | 13.4 | 4.4 | 1.4 | 0.3 | 0 |
| volbot | smaller | 205,014 | 23.48 | 15.5 | 6.73 | 2.1 | 0.65 | 0 |
| volbot | new listing (first 90 days) | 57,477 | 21.89 | 14.76 | 5.94 | 1.89 | 0.49 | 0 |
| volbot2 | BTC and ETH | 6,054 | 12.44 | 8.99 | 2.11 | 0.02 | 0 | 0 |
| volbot2 | rest of top 10 | 24,743 | 14.87 | 10.66 | 3.31 | 0.74 | 0.14 | 0 |
| volbot2 | top 11-50 | 105,106 | 16.46 | 12.15 | 4.23 | 1.42 | 0.31 | 0 |
| volbot2 | smaller | 332,139 | 19.8 | 13.94 | 6.23 | 2.11 | 0.7 | 0 |
| volbot2 | new listing (first 90 days) | 88,039 | 18.76 | 13.11 | 5.69 | 1.85 | 0.52 | 0 |
| volbot3 | BTC and ETH | 2,779 | 14.25 | 10.05 | 2.12 | 0.02 | 0 | 0 |
| volbot3 | rest of top 10 | 27,250 | 16.74 | 11.83 | 3.37 | 0.77 | 0.15 | 0 |
| volbot3 | top 11-50 | 115,834 | 18.53 | 13.53 | 4.26 | 1.43 | 0.33 | 0 |
| volbot3 | smaller | 381,575 | 22.32 | 15.7 | 6.16 | 2.13 | 0.72 | 0 |
| volbot3 | new listing (first 90 days) | 108,023 | 21.17 | 14.75 | 5.58 | 1.87 | 0.51 | 0 |
| movers | BTC and ETH | 20 | 14.6 | 10.26 | 2.11 | 0.03 | 0 | 0 |
| movers | rest of top 10 | 1,930 | 16.62 | 11.67 | 3.32 | 0.79 | 0.06 | 0 |
| movers | top 11-50 | 8,334 | 17.67 | 12.93 | 3.81 | 1.38 | 0.08 | 0 |
| movers | smaller | 25,789 | 21.59 | 13.72 | 5.82 | 1.68 | 0.2 | 0 |
| movers | new listing (first 90 days) | 11,407 | 19.78 | 13.2 | 4.91 | 1.43 | 0.19 | 0 |


## 6. The cost bar: round trip at one moment, by coin group

Every half-hour point from 1 Jan 2023 to 31 Oct 2026 where both sides are measured: 2 × 5 bp fee + 2 × half-spread + the walk of a buy and a sell of Q USDT. Groups by the previous month's volume rank; new listings are coins in their first 90 days. "Slippage" is the median round trip less the 10 bp fee. "No book cost" is the share of points where a side isn't measured.

| Group | Points | Coins | Median, 1k | Mean, 1k | 90th pct, 1k | Slippage, 1k | Median, 10k | Mean, 10k | 90th pct, 10k | Slippage, 10k | Half-spread median | No book cost % | Spread floor % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC and ETH | 133,218 | 2 | 10.04 | 10.04 | 10.06 | 0.04 | 10.05 | 10.05 | 10.08 | 0.05 | 0.02 | 4.4 | 0 |
| rest of top 10 | 479,601 | 68 | 10.7 | 11.17 | 12.29 | 0.7 | 11.04 | 12.17 | 13.71 | 1.04 | 0.33 | 3.6 | 0 |
| top 11-50 | 2,290,226 | 316 | 11.72 | 13.24 | 17.74 | 1.72 | 13 | 16.92 | 24.56 | 3 | 0.76 | 3.1 | 0 |
| smaller | 18,099,112 | 636 | 15.59 | 18.47 | 27.95 | 5.59 | 25.87 | 37.28 | 75.29 | 15.87 | 1.78 | 3.2 | 0.1 |
| new listing (first 90 days) | 2,178,556 | 514 | 14.28 | 16.06 | 22.15 | 4.28 | 23.08 | 30.54 | 55.87 | 13.08 | 1.43 | 3.7 | 0.5 |


### By group and year

| Group | Year | Coins | Median, 1k | Mean, 1k | 90th pct, 1k | Median, 10k | Mean, 10k | 90th pct, 10k | Half-spread median | Round-trip walk median, 1k | Round-trip walk median, 10k | No book cost % | Spread measured % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC and ETH | 2023 | 2 | 10.05 | 10.05 | 10.07 | 10.07 | 10.06 | 10.09 | 0.03 | 0.001 | 0.015 | 0.1 | 2.1 |
| BTC and ETH | 2024 | 2 | 10.03 | 10.03 | 10.05 | 10.04 | 10.05 | 10.07 | 0.01 | 0.001 | 0.014 | 0 | 0.8 |
| BTC and ETH | 2025 | 2 | 10.02 | 10.03 | 10.05 | 10.03 | 10.03 | 10.06 | 0.01 | 0.001 | 0.007 | 15 | 0 |
| BTC and ETH | 2026 | 2 | 10.03 | 10.03 | 10.06 | 10.04 | 10.04 | 10.07 | 0.01 | 0.001 | 0.008 | 1.9 | 0 |
| rest of top 10 | 2023 | 33 | 11.21 | 11.47 | 12.58 | 11.62 | 12.1 | 14.17 | 0.57 | 0.037 | 0.366 | 0.2 | 2 |
| rest of top 10 | 2024 | 24 | 10.58 | 10.87 | 11.93 | 11 | 11.33 | 12.51 | 0.27 | 0.033 | 0.331 | 0 | 0.9 |
| rest of top 10 | 2025 | 23 | 10.54 | 10.83 | 11.49 | 10.66 | 11.2 | 11.92 | 0.26 | 0.016 | 0.162 | 11.3 | 0 |
| rest of top 10 | 2026 | 22 | 10.92 | 11.52 | 13.57 | 11.11 | 14.13 | 24.4 | 0.41 | 0.023 | 0.227 | 2.2 | 0 |
| top 11-50 | 2023 | 124 | 11.97 | 13.5 | 18.34 | 13.41 | 14.91 | 20.41 | 0.9 | 0.108 | 1.084 | 0.1 | 2.1 |
| top 11-50 | 2024 | 109 | 11.18 | 11.99 | 13.3 | 12.23 | 13.13 | 15.27 | 0.52 | 0.091 | 0.914 | 0 | 0.8 |
| top 11-50 | 2025 | 123 | 11.4 | 12.21 | 14.7 | 12.49 | 13.97 | 18.7 | 0.63 | 0.078 | 0.781 | 10.9 | 0 |
| top 11-50 | 2026 | 151 | 13.54 | 15.36 | 22.03 | 17.34 | 26.62 | 58.3 | 1.26 | 0.225 | 2.254 | 2 | 0 |
| smaller | 2023 | 175 | 13.8 | 15.29 | 20.9 | 18.58 | 19.95 | 27.38 | 1.6 | 0.469 | 4.693 | 0.1 | 2.3 |
| smaller | 2024 | 291 | 12.76 | 13.93 | 17.43 | 17.72 | 18.82 | 25.27 | 1.08 | 0.479 | 4.789 | 0 | 0.7 |
| smaller | 2025 | 504 | 14.96 | 16.99 | 23.75 | 24.96 | 30.15 | 50.26 | 1.8 | 1.004 | 10.042 | 9 | 0 |
| smaller | 2026 | 557 | 20.36 | 23.06 | 34.44 | 53.69 | 58.25 | 97.23 | 2.27 | 4.505 | 37.739 | 0.6 | 0 |
| new listing (first 90 days) | 2023 | 99 | 13.38 | 13.92 | 17.15 | 18.53 | 19.47 | 25.74 | 1.37 | 0.515 | 5.149 | 0.1 | 2.5 |
| new listing (first 90 days) | 2024 | 171 | 12.78 | 13.54 | 17.05 | 17.16 | 18.7 | 26.65 | 1.12 | 0.447 | 4.469 | 0 | 0.9 |
| new listing (first 90 days) | 2025 | 292 | 14.9 | 16.52 | 22.65 | 27.85 | 32.47 | 54.52 | 1.57 | 1.27 | 12.697 | 7.3 | 0 |
| new listing (first 90 days) | 2026 | 97 | 19.12 | 21.52 | 32.67 | 50.7 | 58.42 | 100.23 | 1.98 | 3.88 | 35.379 | 0.6 | 0 |


### By year, every coin

| Year | Coins | Points | Median, 1k | Mean, 1k | Median, 10k | Mean, 10k | No book cost % | Spread measured % | fitted % | floor % |
|---|---|---|---|---|---|---|---|---|---|---|
| 2023 | 239 | 3,147,853 | 13.19 | 14.58 | 17.36 | 18.49 | 0.1 | 2.2 | 97.7 | 0.1 |
| 2024 | 367 | 4,769,519 | 12.46 | 13.54 | 16.75 | 17.85 | 0 | 0.8 | 99.2 | 0.1 |
| 2025 | 580 | 7,678,543 | 14.56 | 16.46 | 23.94 | 28.96 | 9 | 0 | 99.9 | 0.1 |
| 2026 | 580 | 7,584,798 | 19.65 | 22.27 | 50.95 | 55.27 | 0.8 | 0 | 99.8 | 0.2 |


## 7. Side check: the ±0.2% level (in the files from 15 Jan 2026)

On 2026 points with ±0.2% on both sides: the round-trip walk read with it (the model) and without it (the 1% first band every earlier file has), bp; the ratio is the median of the per-point ratios.

| Group | Points | With ±0.2%, median 1k | 1% band only, median 1k | Median ratio, 1k | With ±0.2%, median 10k | 1% band only, median 10k | Median ratio, 10k |
|---|---|---|---|---|---|---|---|
| BTC and ETH | 27,504 | 0.001 | 0.001 | 0.95 | 0.008 | 0.009 | 0.95 |
| rest of top 10 | 108,241 | 0.023 | 0.019 | 1.12 | 0.231 | 0.191 | 1.12 |
| top 11-50 | 493,723 | 0.234 | 0.167 | 1.35 | 2.341 | 1.674 | 1.29 |
| smaller | 6,314,105 | 4.728 | 2.521 | 1.82 | 38.821 | 25.207 | 1.4 |
| new listing (first 90 days) | 248,420 | 4.27 | 2.808 | 1.55 | 37.599 | 28.02 | 1.26 |

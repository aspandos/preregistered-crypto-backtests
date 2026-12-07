# Risk brake: load check (before any reading)

Run 3 Dec 2026, 18:21 and 18:23 UTC, by `.venv\Scripts\python.exe -I -X utf8 -m lmap.riskbrake.loadcheck`, after the pre-registration commit 58968e9 and before any reading, rank, level or return was computed. Full output: `riskbrake/loadcheck.json`. BTCUSDT and ETHUSDT, files through 31 Oct 2026, read in memory and never extracted; 24 seconds.

The first run found a bug in the new loader, not in the data: it dropped premium-index bars that were zero or negative, but the premium index is a signed fraction. Fixed (prices must be positive, the premium only finite) and run again; the numbers below are from the second run.

| Dataset | Files | Columns and stamps | Spacing | Missing |
|---|---|---|---|---|
| 1m perp klines (b5) | 82 monthly a coin, 2020-01 .. 2026-10 | the 12 kline columns; a header row in 58 files (the 2022+ ones), none before; epoch ms | on the 1-minute grid, no duplicates | 369 (BTC) and 302 (ETH) bars with no trades, counted as missing; no day has fewer than 1,341 bars |
| metrics (b2) | 2,252 daily (BTC from 2020-09-01), 1,796 (ETH from 2021-12-01), none missing | `create_time, symbol, sum_open_interest, sum_open_interest_value, count_toptrader_long_short_ratio, sum_toptrader_long_short_ratio, count_long_short_ratio, sum_taker_long_short_vol_ratio`; header in every file; text stamps `YYYY-MM-DD HH:MM:SS` | all on the 5-minute grid, every stamp inside its file's day; BTC has 75,255 duplicated stamps, all with identical values | open interest: 10 BTC days and 2 ETH days under 259 snapshots. Long/short ratio empty 31 Dec 2021 .. 18 Jan 2022 (both coins). Taker buy/sell ratio empty 31 Dec 2021 .. 29 Jan 2022 and 31 Jan .. 8 May 2022 (both coins) |
| premium index 1h (b1) | 82 monthly | kline columns, header in 55 files; ms | hourly grid | 193 hours a coin; 8 whole days (e.g. 24 to 27 Jul 2021) |
| mark price 1h (b1) | 82 monthly | as premium | hourly | 216 (BTC) and 72 (ETH) hours; 9 and 3 whole days |
| index price 1h (b1) | 82 monthly | as premium | hourly | 312 (BTC) and 96 (ETH) hours; 13 and 4 whole days |
| spot 1h (b6) | 82 monthly | kline columns, no header; ms until 2024, microseconds from 2025 (16,056 rows, converted) | hourly | 34 hours a coin, 3 with no trades; no day under 19 bars |
| bookDepth cost tables | 46 months a coin, 2023-01 .. 2026-10, all table version 2 | 12 levels, half-hour points | no duplicate or off-grid points; last point 1 Nov 2026 00:00 (the 31 Oct 24:00 point) | no measured side at 2.5% of points (9.1% in 2025: 16 Apr .. 18 May 2025 has none), one side only at 0.6% (BTC) and 3.2% (ETH), mostly Oct 2025's frozen bids and Sep 2026. Days with under 24 measured points: 45 (BTC), 44 (ETH), runs 16 Apr .. 18 May 2025 and 7 .. 8 Oct 2026, the rest single days in 2023-2024 |

Every column and level the readings name exists. Nothing needs a change of rule. How the code reads the points the text leaves open is recorded as amendment 2 in `riskbrake/preregistration.toml`, committed with this note, before any reading is computed.

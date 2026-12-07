# Design notes (decided 27 Nov 2026, before any historical data was looked at)

These implement `preregistration.toml`. Where this file and the pre-registration differ, the pre-registration wins.

## Data and alignment
- 5m klines (traded price) and 5m mark-price klines, monthly zips; metrics daily zips (5-min OI snapshot); funding monthly. All under `data/raw/<dataset>/`, SHA-256 checked, read straight from the zips (never extracted). Kline CSVs: newer files have a header row, older ones don't; handle both.
- OI alignment: a metrics row at `create_time` T is the OI snapshot at T (checked live: REST `openInterestHist` timestamps are snapshot times). The change during bar [t, t+5m) is OI(t+5m) − OI(t). Verify on the files (288 rows/day, no shifted first row) and log gaps.
- Safety lag: features at decision time τ use the map state after the bar that closed at τ − 5m (one bar of publication delay). The reference price p is the close of the bar ending at τ. Outcomes use bars starting at τ.

## Map reconstruction (per assumption set in config.toml)
- Log-price grid, bin width 0.0005 (so a 0.25% band is exactly 5 bins). Arrays L (long-liquidation mass) and S (short-liquidation mass) in BTC.
- Per bar, in this order:
  1. Clear: long bins with level ≥ the bar's mark low, short bins with level ≤ the bar's mark high.
  2. OI up (ΔOI > 0): new contracts at the bar VWAP (quote volume / volume). Each contract has a long and a short. Side weights: `even` = 1/1; `taker` = 2·taker_buy_share / 2·(1 − taker_buy_share) (average 1, tilted toward the aggressor). Spread over the leverage tiers; liquidation price entry·(1 − 1/L + mm) for longs, entry·(1 + 1/L − mm) for shorts.
  3. OI down: decay both sides by c / OI_before (c = closed contracts). Liquidations in the same bar may be double-counted; accepted and documented.
- Decay as a lazy global scale factor (O(1) per bar); renormalize when it gets small. `leveraged_share` cancels in every feature (all are ratios).
- Map starts empty on 2020-09-01; burn-in to 2020-11-30.

## H1 features and outcome
- Bands: 0.25% on a fixed log grid. Notable band: mass ≥ 3 × the mean band mass (L+S) over bands whose centre is in [0.85p, 1.15p].
- Up cluster: nearest notable short-liquidation band with centre in [1.003p, 1.08p]; down cluster: nearest notable long-liquidation band in [p/1.08, p/1.003]. Need both, else no sample.
- a = ln(up/p), b = ln(p/down); P0(up first) = b/(a+b). Larger side by band mass.
- Outcome: first 5m bar from τ with high ≥ up vs low ≤ down, within 7 days (2016 bars). Same bar = tie (excluded, counted); neither = unresolved (excluded, counted).
- Refits in the test period: at quarter start Q, fit only on samples whose outcome resolved before Q (resolution time, not sample time). Same rule for H2 (τ + 24h ≤ Q).
- Primary: mean(1{larger first} − P0(larger side)) on test, moving-block bootstrap (7-day blocks = 42 samples), 2000 reps.

## H2
- Daily 00:00 UTC. Target ln(max high / min low) over the next 24h. Map feature ln(mass within [0.98p, 1.02p] / total mass); alt ±1%.
- Controls: ln(range past 24h), ln(std of 5m log returns over past 7d), |last settled funding|, sign of it, ln(OI(τ−5m)/OI(τ−24h−5m)), weekend dummy for the target day.
- OLS (numpy lstsq). Primary: 1 − MSE(controls+map)/MSE(controls) on test with quarterly expanding refits, 14-day block bootstrap.

## Synthetic checks
- Null: shuffle whole 5m bars (keep each bar's high/low/vwap/mark ratios to its open), rebuild the price path, keep OI and taker series in real order. Expect excess hit rate ≈ 0 and no Brier skill.
- Planted: same synthetic path, but each hour add a drift μ per bar toward the larger notable cluster (μ = 0.1 × median |5m return|), on ~2 years. Expect a positive excess with the interval above 0. If the planted test fails, the method has no power and a null on real data means nothing.

## Paper scalper (running since 27 Nov 2026 21:28 UTC)
- Rules S1 (flow momentum) and S2 (liquidation fade) are in `preregistration.toml`. A map-based rule S3 must be added there and committed before it starts.
- Twin trades (random direction, seed 20261127) at the same moments with the same exits are the baseline.

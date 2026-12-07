# S1 rule changes screened on the train period (exploration)

**This screen only decides whether a candidate earns a pre-registered test.** It gives no verdict and changes no pre-registration. The owner asked on 28 Nov 2026 to change the rules so that they are profitable in the long run. Here a short list of rule changes is run on the train period only, 2020-12-01 to 2024-12-31. No bar after 2024-12-31 is read.

## Candidates and bar, fixed before any of them was computed

Written and committed on 28 Nov 2026 before the screen ran. Nothing below is changed after the results.

**Common to all.** BTCUSDT perp 1m bars and the s1hist signal and fill code (`lmap.s1hist.engine`):
- **Signal:** z of the 1m taker net flow against the previous 30 bars, as in s1hist V0, with no book condition.
- **Entry:** at the next bar's open, with 1 bp of slippage.
- **Exits:** target and stop from the 1m high and low, with the stop first when both fall in one bar. A time stop exits at the close.
- **Costs:** 1 bp exit slippage, a 0.05% fee per side, and funding where a position is held over a settlement. The round trip costs 12 bp.
- **Positions:** one at a time; a new signal counts only from the minute after the last exit.
- **Direction:** "follow" trades sign(z); "fade" trades against it.
- **Conditions,** all known at the signal bar's close:
  - **High volatility:** the 24 h realised volatility is at least 3.30% a day. That is the train 2/3 quantile from [drift_train.md](drift_train.md), computed over every train minute, so it is in-sample.
  - **With the trend:** the trade's direction has the sign of the 24 h return.

| # | Signal | Condition | Direction | Exits | Why it is on the list |
|---|---|---|---|---|---|
| C1 | \|z\| ≥ 3 | high volatility | fade | time only, 240 min | the drift study's lead: in high volatility, bursts reversed by 2.5–7 bp |
| C2 | \|z\| ≥ 4 | high volatility | fade | time only, 240 min | the same lead, with stronger bursts |
| C3 | \|z\| ≥ 3 | high volatility | fade | time only, 60 min | the same lead, with a shorter hold |
| C4 | \|z\| ≥ 4 | none | fade | time only, 240 min | checks whether the volatility condition matters |
| C5 | \|z\| ≥ 3 | with the 24 h trend | follow | live exits: +0.30% / −0.20% / 10 min | the one live lead: with-trend trades made +0.5 bp gross and against-trend ones −8.0 (one down day) |
| C6 | \|z\| ≥ 3 | with the 24 h trend | follow | time only, 240 min | the same lead, held long enough for a move to outgrow the fee (live 10-minute moves were about the fee's size) |

"Time only" means no target or stop.

Two leads from the live trades are left out. A higher book-imbalance threshold can't be screened, because the train data have no order book. Holding live trades longer showed nothing: the hour after a time stop moved +0.1 bp. The s1hist V2 bracket (0.6% / 0.4% / 60 min) already made −0.5 to 0 bp gross in train ([report.md](report.md)).

**Bar to go further,** fixed here. A candidate passes the screen only if both hold:
1. its mean gross per trade is at least 20 bp, twice the 10 bp of taker fees;
2. the lower end of its 99.17% interval of mean gross (1 − 0.05/6, for 6 candidates) is above the 12 bp cost line.

The interval is a moving-block bootstrap over calendar days of entry, with 7-day blocks, 2,000 reps and seed 0, the same as `lmap.s1hist.score`. Net, the random-direction twin, rule minus twin, the trade count and gross per year are reported next to it.

If no candidate passes, that is the answer. One that passes goes to a pre-registration with a dated CRITERIA amendment and the owner's yes before any held-out scoring. That record has to disclose two things:
- 2025-01 to 2026-10 was already scored for S1 V0–V5;
- 1–26 Nov 2026 was used by s1sec.

## Results (run 28 Nov 2026 at 22:24:20 UTC, 41 s after commit dfb13c0 fixed the list)

**No candidate passes.** The best mean gross is +5.1 bp (C1), a quarter of the 20 bp bar. The low ends of all six 99.17% intervals are at or below zero, against a needed 12 bp. Even C1's high end, +14.5, is under 20.

Mean per trade in bp, train 2020-12-01 to 2024-12-31 (99.17% interval, moving 7-day blocks):

| # | Rule | Trades | Gross | Net | Rule − twin | Hit rate (net > 0) | Passes |
|---|---|---|---|---|---|---|---|
| C1 | fade \|z\| ≥ 3, high vol, 240 min | 2,774 | +5.1 (−6.2, +14.5) | −7.0 (−18.3, +2.4) | +5.0 (−6.3, +14.4) | 49% | no |
| C2 | fade \|z\| ≥ 4, high vol, 240 min | 2,602 | +4.8 (−4.1, +14.0) | −7.2 (−16.1, +2.0) | +4.8 (−4.1, +14.0) | 50% | no |
| C3 | fade \|z\| ≥ 3, high vol, 60 min | 8,281 | +1.5 (−0.8, +3.7) | −10.6 (−12.8, −8.3) | +1.4 (−0.8, +3.7) | 45% | no |
| C4 | fade \|z\| ≥ 4, any vol, 240 min | 7,554 | +0.3 (−3.6, +4.3) | −11.8 (−15.6, −7.7) | +0.3 (−3.6, +4.3) | 45% | no |
| C5 | follow \|z\| ≥ 3 with the 24 h trend, live exits | 33,464 | −0.4 (−0.7, −0.1) | −12.4 (−12.7, −12.1) | −0.4 (−0.7, −0.1) | 25% | no |
| C6 | follow \|z\| ≥ 3 with the 24 h trend, 240 min | 7,325 | −0.4 (−4.2, +3.9) | −12.5 (−16.3, −8.3) | −0.5 (−4.3, +3.8) | 39% | no |

Mean gross per year in bp (trades in brackets):

| # | 2020 (Dec) | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|
| C1 | +7.1 (111) | +8.6 (1,371) | −9.0 (692) | +15.4 (189) | +11.7 (411) |
| C2 | +10.6 (104) | +2.5 (1,288) | +1.9 (655) | +13.9 (174) | +12.2 (381) |
| C3 | +9.8 (339) | +0.3 (4,103) | +3.1 (2,073) | +2.6 (542) | −0.4 (1,224) |
| C4 | +9.0 (159) | −1.0 (1,848) | +0.4 (1,862) | −1.5 (1,837) | +2.4 (1,848) |
| C5 | +0.2 (712) | −1.0 (8,327) | −0.1 (8,306) | −0.1 (7,945) | −0.3 (8,174) |
| C6 | +0.3 (155) | −3.4 (1,777) | −1.2 (1,804) | +0.7 (1,784) | +2.3 (1,805) |

- **Fading in high volatility (C1, C2)** is the only lead that survives as a direction. It makes about +5 bp before costs, close to the drift study's +5.8 and +6.8 at 4 hours. But the 4-hour price moves have a standard deviation of about 186 bp, so the interval spans roughly ±9 to ±10 bp. The net is −7 bp, and one year in five (2022) is negative for C1. After the 12 bp cost, it loses money in four of the five years.
- **A shorter hold (C3)** or no volatility condition (C4) leaves about 0 to +1.5 bp. So whatever there is sits in the high-volatility, 4-hour corner, and it is far smaller than the cost.
- **Following with the trend (C5, C6),** the one lead from the live trades, is about −0.4 bp. The live "with the trend" trades were one down day.
- **The random-direction twin** of a time-only rule is the cost, exactly −12.0 bp. Rule minus twin therefore equals gross plus funding.

**Read as:** none of the six changes comes near paying for taker fees on the train period. Fading high-volatility bursts would need about four times its train edge to clear the bar. A paper version of any candidate would be expected to lose about 7 to 12 bp a trade, as R1–R3 did. Step 3 (a pre-registration and the owner's yes) does not apply.

## Not tested

- **Other conditions:** other volatility windows or cut points, and combined conditions. Each would be more search on the same train data.
- **Other fills and markets:** maker fills, the book condition (no history in the 1m data), and ETH or SOL history for these candidates.
- **Other rule shapes:** target and stop brackets on the fade candidates. On a price path with no drift a bracket doesn't add expected value, so it was left out to keep the list short.
- **The held-out period** (2025-01 onward): not read, and not to be read for these candidates unless one had passed.

## Reproduce

`.venv\Scripts\python.exe -I -X utf8 -m lmap.s1hist.rescreen` (about 20 s after loading; writes `out/s1hist_rescreen_train.json`).

Derived from Binance Vision data, CC BY-NC-SA 4.0.

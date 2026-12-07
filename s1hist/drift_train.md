# S1 drift after the signal, train period only (28 Nov 2026)

**This is an exploration.** It gives no verdict, changes no pre-registration and reads no data from 2025 onward. The owner asked for it (28 Nov, about 19:15 UTC) after seeing two live trades where the big move came after S1's 10-minute exit.

**Does holding longer help on average? No.** After an S1 signal, BTC drifts about 1 bp *against* the signal from 5 minutes to 4 hours. For V0 and V1, the top of every 95% interval is still more than 11 bp below the 12 bp round-trip cost. Holding longer makes the moves bigger in both directions, but it doesn't change their average.

**Does it work in some market situations? Not well enough to cover costs.** I split the signals by volatility, trend and session (see "By market situation" below). No cell comes within 8 bp of the cost. When the past 24 hours were in the most volatile third, the bursts reverse by about 2.5 to 7 bp from 10 minutes on.

![Mean move in the signal's direction after S1 signals, 1 to 240 minutes, for V0 and V1, with a random-direction band and the 12 bp cost line](drift_train.png)

## What was measured
- **Data:**
  - Binance Vision 1m klines for the BTCUSDT perp, the same files as `s1hist/`.
  - Loaded only through 2024-12-31 23:59 UTC; the last bar read is 2024-12-31 23:59.
  - Train period 2020-12-01 .. 2024-12-31, with no missing perp bars.
- **Signals:** the s1hist signal code, unchanged. A bar is a signal when its 1m taker flow (2 × taker buy volume − volume) has a z-score against the previous 30 bars of at least 3 (**V0**) or 4 (**V1**). The direction is the burst's. There is no book condition.
- **Counting:**
  - Every signal minute counts, with no position or cooldown blocking.
  - V0 has 75,169 signals (50 a day, 50% long), in 68,083 runs of back-to-back minutes.
  - V1 has 42,656 signals (29 a day).
  - Signals whose 240-minute window would run past the train period are dropped, so every hold uses the same signals.
- **Move:** the entry is the open of the next minute (time T). The move at hold h is the close h minutes after T, relative to the entry, in the signal's direction. It is measured before any cost, with no target and no stop.
- **Twin:** the same entries and the same price paths with a random direction, one draw per signal (numpy default_rng(0)). Its expected value is exactly 0. The band shows how far a mean lands from 0 by chance.
- **Intervals:** 95% bootstrap over whole UTC days of entry, so overlapping signals on the same day are resampled together (2,000 reps, seed 0). As a check, 7-day moving blocks give nearly the same intervals; see the last table.
- **Cost line:** 12 bp, which is fees of 2 × 5 bp plus 1 bp slippage per side. Funding over long holds is not in the line (see Not tested).

## Results (bp per signal, mean and 95% interval)

| Hold | V0 rule | V0 twin | V1 rule | V1 twin | Every train minute, long |
|---|---|---|---|---|---|
| 1 min | +0.0 (−0.1, +0.1) | −0.0 (−0.1, +0.1) | +0.1 (−0.1, +0.3) | +0.1 (−0.0, +0.3) | +0.01 |
| 5 min | −0.7 (−0.9, −0.5) | +0.0 (−0.2, +0.2) | −0.6 (−0.9, −0.3) | −0.1 (−0.4, +0.2) | +0.06 |
| 10 min | −1.0 (−1.3, −0.7) | +0.2 (−0.1, +0.5) | −1.0 (−1.4, −0.6) | +0.0 (−0.4, +0.4) | +0.11 |
| 30 min | −1.3 (−1.8, −0.8) | −0.0 (−0.5, +0.4) | −1.1 (−1.7, −0.4) | +0.0 (−0.5, +0.6) | +0.34 |
| 60 min | −1.3 (−1.9, −0.6) | −0.0 (−0.5, +0.5) | −1.3 (−2.2, −0.4) | −0.2 (−0.9, +0.6) | +0.67 |
| 120 min | −1.0 (−1.9, −0.1) | +0.1 (−0.6, +0.8) | −1.1 (−2.2, +0.1) | +0.1 (−0.9, +1.0) | +1.34 |
| 240 min | −0.9 (−2.2, +0.5) | +0.3 (−0.7, +1.3) | −1.2 (−2.9, +0.4) | +0.4 (−0.9, +1.8) | +2.66 |

Long and short signals separately (the move in the signal's direction):

| Hold | V0 long | V0 short | V1 long | V1 short |
|---|---|---|---|---|
| 1 min | +0.1 (−0.1, +0.2) | −0.1 (−0.2, +0.1) | +0.1 (−0.1, +0.4) | +0.1 (−0.2, +0.3) |
| 5 min | −0.6 (−0.9, −0.2) | −0.8 (−1.1, −0.5) | −0.5 (−0.9, −0.1) | −0.6 (−1.1, −0.2) |
| 10 min | −0.8 (−1.2, −0.4) | −1.2 (−1.6, −0.7) | −0.8 (−1.4, −0.3) | −1.1 (−1.7, −0.5) |
| 30 min | −0.7 (−1.4, −0.0) | −1.8 (−2.5, −1.0) | −0.4 (−1.3, +0.5) | −1.7 (−2.7, −0.7) |
| 60 min | −0.4 (−1.5, +0.7) | −2.1 (−3.2, −1.0) | −0.1 (−1.4, +1.2) | −2.4 (−3.7, −1.1) |
| 120 min | +0.3 (−1.5, +2.1) | −2.3 (−4.1, −0.5) | +0.5 (−1.5, +2.6) | −2.6 (−4.6, −0.6) |
| 240 min | +1.2 (−1.8, +4.5) | −3.0 (−6.2, +0.3) | +1.0 (−2.3, +4.6) | −3.5 (−6.8, −0.1) |

How big the moves get (V0), and the 7-day-block check:

| Hold | V0 sd | V0 share above +12 bp | V0 share below −12 bp | V0, 7-day blocks | V1, 7-day blocks |
|---|---|---|---|---|---|
| 1 min | 15 | 9.5% | 9.7% | (−0.1, +0.1) | (−0.1, +0.3) |
| 5 min | 28 | 18.0% | 22.2% | (−0.9, −0.5) | (−0.9, −0.3) |
| 10 min | 36 | 22.0% | 28.3% | (−1.3, −0.7) | (−1.4, −0.6) |
| 30 min | 56 | 28.8% | 36.3% | (−1.8, −0.7) | (−1.7, −0.4) |
| 60 min | 73 | 33.1% | 40.4% | (−1.9, −0.6) | (−2.1, −0.5) |
| 120 min | 99 | 36.8% | 43.4% | (−1.8, −0.1) | (−2.0, −0.0) |
| 240 min | 138 | 40.0% | 45.5% | (−2.1, +0.4) | (−2.7, +0.3) |

## In plain words
- **No momentum to wait for.**
  - The move after a burst is about 0 after 1 minute.
  - From 5 to 60 minutes it is about 1 bp against the signal, and the intervals exclude 0.
  - At 2 to 4 hours it stays near −1 bp, with wider intervals.
  - V1's stronger bursts look the same as V0's.
  - Breaking even would need about +12 bp.
- **The twin sits at 0, as it should.** It confirms that the measurement adds no bias of its own.
  - Its band is narrower than the rule's intervals, because random directions don't cluster the way real bursts do.
  - The test is the rule's own interval, not the band.
- **Long vs short is BTC's uptrend.**
  - BTC rose about fivefold in the train period, so any long gained +2.7 bp per 4 hours on average, and any short lost the same.
  - Long signals turn positive after 2 hours only because of that drift. Short signals fall for the same reason.
  - Measured against the market's own drift, both directions trail it by about 1 bp at most holds.
- **The big moves after the exit are real, but they go both ways.**
  - The spread of the move grows from 36 bp at 10 minutes to 138 bp at 4 hours.
  - At 4 hours, 40% of signals are more than 12 bp in the signal's favour and 45.5% are more than 12 bp against it.
  - So a trade that would have won big by holding is common, and a trade that would have lost big is slightly more common.
- **Targets and stops can't fix a zero average.** Brackets change how the outcomes are spread, not their average, when the path has no drift in the trade's direction. The pre-registered 60-minute versions V2 and V5 (0.6% target, 0.4% stop) agree: their scored test gross was −0.8 and −0.6 bp a trade (`s1hist/report.md`).

## By market situation
The owner asked whether the situation matters. Read as: does S1, or its best hold, work in some market conditions and not in others?

**These three splits were fixed and committed before any split result existed.** They use the train period only, with the same signals, holds, twin draws and intervals as above.
1. **Volatility regime.**
   - Realised volatility is the sd of the 1m log close returns over the 24 h up to the signal bar's close (bars t − 1439 .. t), so it is known at entry.
   - Signals are split into terciles: low, mid and high.
   - The two cut points are the 1/3 and 2/3 quantiles over every train minute, not only over signal minutes. That makes them in-sample cut points; a forward test would freeze them.
2. **Trend.** A signal is "with" the trend if its direction has the sign of the 24 h return C[t] / C[t − 1440] − 1, and "against" it otherwise.
3. **Session.** This is the UTC hour of the entry time T (the signal bar's close): 00–08, 08–16 or 16–24.

**Multiple testing:** that is 3 + 2 + 3 = 8 cells per signal set, 16 in all, each with 7 holds. At least one will probably look good by chance. A cell above costs therefore counts only as a hypothesis for a pre-registered forward test, never as a result.

### Results by situation
These were run after the definitions above were committed (d96570b). The volatility cut points came out at 2.3% and 3.3% a day (sd of 1m returns × √1440). Every signal fell into exactly one cell of each split.

![S1 drift by volatility tercile, 24 h trend and UTC session, V0 and V1, each with its random-direction band and the 12 bp cost line](drift_train_splits.png)

| Split | Cell | V0 signals | V0 10 min | V0 60 min | V0 240 min | V1 signals | V1 10 min | V1 60 min | V1 240 min |
|---|---|---|---|---|---|---|---|---|---|
| volatility | low | 25,576 | +0.1 (−0.2, +0.4) | +0.4 (−0.3, +1.2) | +1.7 (+0.2, +3.2) | 14,740 | +0.1 (−0.3, +0.5) | +0.7 (−0.2, +1.8) | +1.9 (−0.0, +3.8) |
| volatility | mid | 25,418 | −0.6 (−1.1, −0.1) | +0.0 (−1.1, +1.2) | +1.2 (−0.9, +3.6) | 14,525 | −0.4 (−1.0, +0.2) | +0.2 (−1.2, +1.7) | +0.7 (−2.0, +3.6) |
| volatility | high | 24,175 | −2.5 (−3.2, −1.9) | −4.3 (−5.7, −2.9) | −5.8 (−8.6, −2.9) | 13,391 | −2.7 (−3.6, −1.7) | −5.1 (−7.0, −3.1) | −6.8 (−10.3, −3.2) |
| trend | with | 42,508 | −0.8 (−1.2, −0.3) | −1.4 (−2.4, −0.3) | −1.3 (−4.1, +1.6) | 25,055 | −0.8 (−1.4, −0.2) | −1.4 (−2.7, −0.1) | −1.2 (−4.0, +1.8) |
| trend | against | 32,661 | −1.3 (−1.7, −0.9) | −1.1 (−2.1, −0.0) | −0.3 (−3.0, +2.4) | 17,601 | −1.2 (−1.7, −0.7) | −1.1 (−2.4, +0.2) | −1.3 (−4.2, +1.7) |
| session | 00-08 | 25,239 | −0.4 (−0.9, +0.1) | +0.4 (−0.6, +1.5) | +0.2 (−1.9, +2.3) | 14,285 | −0.3 (−0.9, +0.5) | +0.9 (−0.4, +2.4) | +0.9 (−1.8, +3.7) |
| session | 08-16 | 25,693 | −1.5 (−2.0, −1.0) | −2.2 (−3.4, −1.1) | −2.0 (−4.2, +0.4) | 14,382 | −1.7 (−2.4, −1.0) | −2.8 (−4.5, −1.2) | −3.3 (−6.1, −0.3) |
| session | 16-24 | 24,237 | −1.1 (−1.6, −0.5) | −2.0 (−3.1, −0.8) | −0.8 (−3.1, +1.7) | 13,989 | −1.0 (−1.7, −0.3) | −2.0 (−3.5, −0.4) | −1.3 (−4.3, +1.8) |

In plain words:
- **No situation brings S1 near its cost.**
  - The best cell is V1 in low volatility at 4 hours, at +1.9 bp (−0.0, +3.8).
  - The highest upper end of any of the 112 rule intervals is +3.8 bp, about 8 bp short of the 12 bp cost.
  - Choosing when to trade by these three splits can't make S1 pay.
- **Volatility is the only split that changes the shape.**
  - In the high tercile (24 h vol ≥ 3.3% a day), bursts reverse: V0 is at −2.5 bp after 10 minutes, −4.3 after an hour and −5.8 after 4 hours, and V1 is a little worse.
  - In the low tercile the drift is about 0 up to 2 hours and +1.7 bp at 4 hours. That is the only one of V0's 56 rule intervals above 0.
- **Trend makes no difference.** Signals with and against the 24 h return both drift about −1 bp.
- **Session matters a little.**
  - 00–08 UTC is about 0.
  - 08–16 UTC is the weakest: −2.2 bp at an hour for V0 and −2.8 for V1.
  - 16–24 UTC sits between the two.
- **Chance alone produces cells like the best ones.**
  - The twins' true value is 0, yet 2 of their 112 intervals sit above 0, including +2.0 bp (+0.2, +3.7) for V0's twin at 16–24 UTC and 4 hours.
  - Of the 112 rule intervals, 3 sit above 0, all under +2 bp: V0 low volatility at 4 hours, and V1 at 1 minute in "against" and in 00–08 UTC.
  - None is stronger than what the twins show by chance, so each is a hypothesis at most.
- **Fading the burst in high volatility** is the mirror image of the worst cell: +2.5 to +6.8 bp before costs from 10 minutes on, still under 12. Fading wasn't one of the fixed questions, so it's only a hypothesis too. Testing it would need a pre-registered forward test with these cut points frozen.

<details>
<summary>Every hold, every cell (rule and twin, V0 and V1)</summary>

V0 rule:

| Split | Cell | 1 min | 5 min | 10 min | 30 min | 60 min | 120 min | 240 min |
|---|---|---|---|---|---|---|---|---|
| volatility | low | −0.0 (−0.1, +0.1) | −0.1 (−0.3, +0.1) | +0.1 (−0.2, +0.4) | +0.4 (−0.1, +1.0) | +0.4 (−0.3, +1.2) | +0.6 (−0.4, +1.7) | +1.7 (+0.2, +3.2) |
| volatility | mid | −0.0 (−0.2, +0.1) | −0.4 (−0.8, −0.1) | −0.6 (−1.1, −0.1) | −0.5 (−1.2, +0.4) | +0.0 (−1.1, +1.2) | +0.3 (−1.3, +2.0) | +1.2 (−0.9, +3.6) |
| volatility | high | +0.0 (−0.2, +0.3) | −1.5 (−2.1, −1.0) | −2.5 (−3.2, −1.9) | −3.9 (−4.9, −2.7) | −4.3 (−5.7, −2.9) | −4.1 (−6.1, −2.1) | −5.8 (−8.6, −2.9) |
| trend | with | +0.0 (−0.2, +0.2) | −0.6 (−0.9, −0.3) | −0.8 (−1.2, −0.3) | −1.1 (−1.9, −0.3) | −1.4 (−2.4, −0.3) | −1.2 (−2.9, +0.5) | −1.3 (−4.1, +1.6) |
| trend | against | −0.0 (−0.1, +0.1) | −0.8 (−1.1, −0.5) | −1.3 (−1.7, −0.9) | −1.5 (−2.1, −0.8) | −1.1 (−2.1, −0.0) | −0.8 (−2.4, +0.9) | −0.3 (−3.0, +2.4) |
| session | 00-08 | +0.1 (−0.0, +0.3) | −0.3 (−0.7, +0.0) | −0.4 (−0.9, +0.1) | +0.1 (−0.7, +0.9) | +0.4 (−0.6, +1.5) | +0.4 (−1.1, +1.9) | +0.2 (−1.9, +2.3) |
| session | 08-16 | −0.1 (−0.3, +0.1) | −1.0 (−1.4, −0.6) | −1.5 (−2.0, −1.0) | −2.3 (−3.2, −1.5) | −2.2 (−3.4, −1.1) | −2.2 (−3.8, −0.6) | −2.0 (−4.2, +0.4) |
| session | 16-24 | −0.0 (−0.2, +0.2) | −0.7 (−1.1, −0.3) | −1.1 (−1.6, −0.5) | −1.6 (−2.4, −0.7) | −2.0 (−3.1, −0.8) | −1.3 (−2.8, +0.5) | −0.8 (−3.1, +1.7) |

V0 twin:

| Split | Cell | 1 min | 5 min | 10 min | 30 min | 60 min | 120 min | 240 min |
|---|---|---|---|---|---|---|---|---|
| volatility | low | +0.1 (−0.0, +0.2) | +0.1 (−0.1, +0.3) | +0.2 (−0.1, +0.4) | −0.1 (−0.4, +0.3) | −0.3 (−0.8, +0.3) | −0.3 (−1.0, +0.5) | −0.4 (−1.5, +0.7) |
| volatility | mid | +0.1 (−0.1, +0.3) | +0.0 (−0.3, +0.3) | +0.1 (−0.3, +0.5) | +0.0 (−0.6, +0.6) | +0.3 (−0.5, +1.1) | −0.1 (−1.2, +1.1) | +0.4 (−1.1, +2.0) |
| volatility | high | −0.2 (−0.5, +0.0) | +0.0 (−0.5, +0.5) | +0.3 (−0.4, +1.0) | −0.1 (−1.3, +0.9) | −0.0 (−1.3, +1.2) | +0.8 (−0.8, +2.5) | +1.1 (−1.1, +3.3) |
| trend | with | +0.0 (−0.1, +0.2) | +0.0 (−0.3, +0.3) | +0.2 (−0.2, +0.5) | −0.0 (−0.6, +0.5) | +0.0 (−0.6, +0.8) | +0.1 (−0.8, +1.1) | +0.3 (−1.1, +1.6) |
| trend | against | −0.1 (−0.2, +0.1) | +0.1 (−0.2, +0.3) | +0.3 (−0.1, +0.6) | −0.0 (−0.6, +0.5) | −0.1 (−0.8, +0.6) | +0.2 (−0.9, +1.2) | +0.4 (−1.1, +1.9) |
| session | 00-08 | −0.1 (−0.2, +0.1) | +0.1 (−0.2, +0.4) | +0.4 (−0.0, +0.8) | −0.2 (−0.8, +0.5) | +0.3 (−0.5, +1.1) | +0.1 (−1.0, +1.2) | +0.7 (−0.7, +2.3) |
| session | 08-16 | +0.1 (−0.1, +0.3) | −0.1 (−0.5, +0.3) | +0.2 (−0.3, +0.7) | +0.1 (−0.6, +0.8) | −0.5 (−1.5, +0.4) | −0.6 (−1.9, +0.8) | −1.6 (−3.5, +0.2) |
| session | 16-24 | −0.1 (−0.3, +0.1) | +0.1 (−0.3, +0.5) | +0.0 (−0.4, +0.5) | −0.1 (−0.8, +0.6) | +0.2 (−0.8, +1.1) | +0.9 (−0.4, +2.3) | +2.0 (+0.2, +3.7) |

V1 rule:

| Split | Cell | 1 min | 5 min | 10 min | 30 min | 60 min | 120 min | 240 min |
|---|---|---|---|---|---|---|---|---|
| volatility | low | −0.1 (−0.2, +0.1) | −0.1 (−0.4, +0.2) | +0.1 (−0.3, +0.5) | +0.5 (−0.2, +1.2) | +0.7 (−0.2, +1.8) | +1.0 (−0.4, +2.4) | +1.9 (−0.0, +3.8) |
| volatility | mid | +0.1 (−0.1, +0.3) | −0.3 (−0.7, +0.2) | −0.4 (−1.0, +0.2) | −0.1 (−1.1, +1.1) | +0.2 (−1.2, +1.7) | +0.4 (−1.5, +2.4) | +0.7 (−2.0, +3.6) |
| volatility | high | +0.3 (−0.1, +0.7) | −1.4 (−2.2, −0.6) | −2.7 (−3.6, −1.7) | −3.9 (−5.4, −2.3) | −5.1 (−7.0, −3.1) | −4.9 (−7.5, −2.3) | −6.8 (−10.3, −3.2) |
| trend | with | +0.0 (−0.2, +0.3) | −0.6 (−1.0, −0.1) | −0.8 (−1.4, −0.2) | −0.8 (−1.7, +0.2) | −1.4 (−2.7, −0.1) | −0.9 (−2.6, +1.0) | −1.2 (−4.0, +1.8) |
| trend | against | +0.2 (+0.0, +0.4) | −0.6 (−1.0, −0.2) | −1.2 (−1.7, −0.7) | −1.5 (−2.4, −0.6) | −1.1 (−2.4, +0.2) | −1.3 (−3.1, +0.7) | −1.3 (−4.2, +1.7) |
| session | 00-08 | +0.3 (+0.0, +0.6) | −0.2 (−0.7, +0.3) | −0.3 (−0.9, +0.5) | +0.5 (−0.6, +1.7) | +0.9 (−0.4, +2.4) | +0.9 (−1.0, +2.9) | +0.9 (−1.8, +3.7) |
| session | 08-16 | −0.0 (−0.3, +0.3) | −1.1 (−1.6, −0.6) | −1.7 (−2.4, −1.0) | −2.4 (−3.5, −1.2) | −2.8 (−4.5, −1.2) | −2.8 (−4.9, −0.7) | −3.3 (−6.1, −0.3) |
| session | 16-24 | +0.0 (−0.2, +0.3) | −0.5 (−1.0, +0.1) | −1.0 (−1.7, −0.3) | −1.4 (−2.5, −0.2) | −2.0 (−3.5, −0.4) | −1.3 (−3.3, +0.7) | −1.3 (−4.3, +1.8) |

V1 twin:

| Split | Cell | 1 min | 5 min | 10 min | 30 min | 60 min | 120 min | 240 min |
|---|---|---|---|---|---|---|---|---|
| volatility | low | −0.0 (−0.2, +0.1) | −0.2 (−0.4, +0.1) | −0.1 (−0.4, +0.3) | −0.3 (−0.9, +0.2) | −0.6 (−1.3, +0.2) | −0.5 (−1.5, +0.4) | −0.6 (−1.9, +0.8) |
| volatility | mid | +0.0 (−0.2, +0.3) | +0.0 (−0.4, +0.4) | +0.1 (−0.4, +0.7) | +0.2 (−0.5, +1.0) | +0.6 (−0.5, +1.7) | +1.3 (−0.2, +2.9) | +1.6 (−0.5, +3.9) |
| volatility | high | +0.4 (+0.0, +0.8) | −0.0 (−0.7, +0.7) | −0.0 (−1.0, +0.9) | +0.3 (−1.1, +1.7) | −0.6 (−2.3, +1.2) | −0.6 (−2.9, +1.5) | +0.2 (−2.7, +3.3) |
| trend | with | +0.1 (−0.1, +0.3) | −0.0 (−0.4, +0.4) | +0.1 (−0.5, +0.6) | +0.4 (−0.4, +1.1) | +0.3 (−0.6, +1.2) | +0.7 (−0.6, +1.9) | +1.5 (−0.3, +3.2) |
| trend | against | +0.2 (−0.0, +0.4) | −0.1 (−0.5, +0.2) | −0.1 (−0.6, +0.4) | −0.4 (−1.2, +0.4) | −0.9 (−1.9, +0.2) | −0.8 (−2.2, +0.6) | −1.1 (−3.0, +0.9) |
| session | 00-08 | +0.1 (−0.1, +0.4) | +0.2 (−0.3, +0.7) | +0.6 (−0.0, +1.2) | +0.4 (−0.5, +1.3) | +0.8 (−0.2, +1.9) | +1.5 (−0.0, +3.0) | +1.9 (−0.1, +4.0) |
| session | 08-16 | −0.0 (−0.3, +0.3) | −0.2 (−0.7, +0.3) | −0.3 (−1.0, +0.3) | −0.3 (−1.3, +0.6) | −0.9 (−2.2, +0.3) | −0.8 (−2.5, +0.9) | −0.3 (−2.7, +2.0) |
| session | 16-24 | +0.3 (−0.0, +0.5) | −0.2 (−0.7, +0.3) | −0.3 (−0.9, +0.3) | +0.0 (−0.9, +0.9) | −0.4 (−1.7, +0.8) | −0.4 (−2.1, +1.3) | −0.3 (−2.6, +1.9) |

</details>

## Not tested
- **The test period (2025 – Oct 2026)** wasn't read, as the brief required. The train years were mostly a strong uptrend, and other regimes could differ.
- **The live book condition.** Only the live runs R1–R3 test it.
- **Per-second timing beyond 10 minutes.** The signal is a 1m bar close and the entry is the next open. The per-second study (`s1sec/report.md`) covered only live's 10-minute bracket on Nov 2026.
- **Funding** over long holds isn't in the cost line. At the usual 0.01% per 8 hours it is about 0.5 bp per 4 hours, paid by longs when the rate is positive.
- **Mid prices.** The closes are last-trade prices, not the mid of bid and ask; at BTC's spread the difference is far below 1 bp.
- **Holds over 4 hours**, other z thresholds or windows, and fading the burst. Picking one from this chart would be tuning on train.
- **ETH and SOL.**
- **Other situations and combinations.** Volatility windows other than 24 h, combined splits (high volatility *and* 08–16 UTC, say), and funding, open interest or liquidations as conditions were not tested. They were not among the fixed splits, so a look now would be a search for a cell that works.
- **One position at a time.** Every signal minute is counted here, while a strategy holding one position sees a subset. The day-clustered intervals account for the overlap, but there is no correction for looking at 7 holds × 2 variants; each interval stands alone.

## Reproduce
`.venv\Scripts\python.exe -I -X utf8 -m lmap.s1hist.drift` (runs at BelowNormal priority). Code: `src/lmap/s1hist/drift.py`. The numbers go to `out/s1hist_drift_train.json` (not committed), and the charts to `s1hist/drift_train.png` and `s1hist/drift_train_splits.png`.

Derived from Binance Vision public data (USD-M BTCUSDT 1m klines). Shared under CC BY-NC-SA 4.0 with credit to Binance Vision (Vision Dataset Terms cl. 2.4, 4.5). This is a historical paper study, not advice to buy or trade anything.

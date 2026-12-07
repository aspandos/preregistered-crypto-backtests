# Chart-pattern backtest: report (28 Nov 2026)

Do classic chart patterns predict BTC returns after costs? The test used head-and-shoulders, double tops and bottoms, triangles and rectangles, found by an exact published rule (Lo, Mamaysky and Wang 2000), on 4h and daily bars of the Binance USD-M BTCUSDT perp. Each trade was held for 20 bars. **No pattern passed.** The two tests with enough trades to judge, head-and-shoulders and double tops on 4h bars, fail: they lost money before costs, not only after. The other six are inconclusive: BTC formed too few of these shapes in 22 months to tell anything. The same eight tests on the ETH and SOL perps, a pre-registered replication, found no pass either: double tops failed on both, and head-and-shoulders 4h failed on SOL and was inconclusive on ETH (see "Replication on ETH and SOL").

The test period (1 Jan 2025 – 31 Oct 2026) was scored once. The cost is 12 bp per round trip (0.05% taker fee plus 1 bp slippage, each side), plus funding.

| Test | Verdict | Test trades | Net per trade, bp (99.375% interval) | Gross before costs, bp | Rule − timing twin, bp (interval) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | **fail** | 56 | −62.9 (−174, +52) | −50.3 | −50.5 (−162, +65) |
| Double top/bottom 4h | **fail** | 76 | −54.7 (−185, +91) | −42.7 | −42.4 (−174, +103) |
| Triangle breakout 4h | **inconclusive** | 13 | −47.7 (−350, +280) | −36.9 | −36.1 (−341, +289) |
| Rectangle breakout 4h | **inconclusive** | 13 | −161.6 (−430, −13) | −152.1 | −151.9 (−421, −5) |
| Head-and-shoulders 1d | **inconclusive** | 6 | +404.4 (−780, +1,983) | +401.7 | +405.8 (−786, +2,005) |
| Double top/bottom 1d | **inconclusive** | 9 | −227.2 (−1,369, +789) | −216.6 | −211.7 (−1,340, +816) |
| Triangle breakout 1d | **inconclusive** | 1 | −147.6 | −136.1 | −167.2 |
| Rectangle breakout 1d | **inconclusive** | 0 | no trade | | |

In plain words:
- **The two testable patterns lost money before any fee.** Head-and-shoulders lost about 50 bp per 80-hour trade before costs, and double tops about 43 bp. The intervals run from about −180 to +50 or +90 bp, so this is "no edge found at this precision". It doesn't show that the patterns reliably point the wrong way. Cheaper trading wouldn't help: with no fee or slippage at all, both still lose (−51 and −43 bp).
- **Nothing in the next bar either.** Lo, Mamaysky and Wang measured the one-day return after a pattern. Here the next-bar return after a pattern, in the pattern's direction, averaged −2 bp (head-and-shoulders 4h, 81 patterns) and −8 bp (double tops 4h, 126 patterns), against a spread of 70–95 bp per bar.
- **The other six can't be judged.** In 22 months BTC gave 0–13 trades for triangles, rectangles and every daily test. The pass bar needs at least 30. That was predicted before any data was seen (see "Power"). The daily head-and-shoulders' +404 bp comes from 6 trades, and 2025 lost money. The 4h rectangle's interval sits below zero, but on 13 trades a bootstrap interval can't be trusted, which is why the floor exists.
- **The swings are large.** Each position is BTC at 1x for 3.3 days (4h bars) or 20 days (daily bars). The two testable patterns fell 49% and 54% from their equity peak, well over the 20% limit.

The verdicts follow the bar fixed before any result existed (`CRITERIA.md` section 7, agreed by the owner at about 14:03 UTC on 28 Nov 2026). Inconclusive is a valid verdict, and it is not a pass. This is a historical paper test, not advice to buy or trade anything.

---

## What was tested
Everything below was fixed in `patterns/preregistration.toml` (commit f39eb04) before any BTC close was smoothed or searched for patterns. The definitions come from the literature, not the data: `research/patterns-literature-2026-11-28.md`.

- **Detection** follows Lo, Mamaysky and Wang (2000), read in the Journal of Finance text.
  - The window is 38 bars: 35 for the pattern plus 3 of detection lag, rolled forward one bar at a time.
  - A Gaussian kernel regression smooths the closes. Its turning points are mapped to the highest or lowest actual close within one bar.
  - The extremum that completes a pattern must sit exactly on the 35th bar. The decision comes 3 bars later, at a close, and uses no later price.
- **One change from the paper:** the bandwidth is fixed at 1.5 bars. LMW use 0.3 × the cross-validated bandwidth. On a random walk that rule collapses to almost no smoothing: in 400 synthetic windows its minimum sat at the grid floor in 53% of them. A bandwidth of 1.5 gives about five smoothed turning points per 35 bars, the number a five-point pattern needs. That was shown on random walks only (`patterns/synthetic.json`).
- **Four families, LMW's definitions:**
  - Head-and-shoulders: shoulders within 1.5% of each other, troughs too. Short; the inverse is long.
  - Double top or bottom: two tops within 1.5% and more than 22 bars apart. Short the top, long the bottom.
  - Triangle: trade the decision close's breakout beyond the lines through the last two highs and the last two lows.
  - Rectangle: tops within 0.75% and bottoms within 0.75%. Trade a close beyond the highest top or the lowest bottom.
  - Broadening formations were left out, because they have no agreed direction.
- **Trades:**
  - Entry at the open of the next 4h or daily bar. Exit at the close 20 bars later: 80 hours, or 20 days. That is Savin, Weller and Zvingelis's (2007) shortest horizon.
  - No target and no stop.
  - One position per test; a pattern that appears while one is open is skipped.
- **Fills and costs:** 1 bp adverse slippage on each fill and the 0.05% fee on both sides. Funding is paid or received at every settlement inside the hold. Every trade has a fixed notional of 10,000 USDT (1x of 10,000 USDT capital), with no compounding.
- **Two no-skill twins per trade:**
  - A random direction with the same entry and exit. Its expected value is minus the costs.
  - The same direction and hold, entered at a random bar of the same period. This removes BTC's drift over multi-day holds, so a mostly-long rule can't win just because BTC rose.
- **Periods:** train, 1 Dec 2020 – 31 Dec 2024, for code checks only, with no parameter chosen on it. Test, 1 Jan 2025 – 31 Oct 2026, scored once.
- **Inference:** a moving-block bootstrap over calendar days, with 30-day blocks, 10,000 reps and seed 0. Intervals are 99.375%: a 5% error rate split over 8 tests (Bonferroni).
- **Data:** Binance Vision monthly files already on disk (perp 5m klines, mark-price 5m klines and funding), read in memory with the day-trade loader. 4h and daily bars are built from the 5m bars. There was no new download, no 1m data and no Tardis data. The perp series has no missing 5m bar. Where a funding settlement inside a trade fell on a missing mark bar, the previous perp close was used: in 14 trade settlements on train (5 head-and-shoulders 4h, 9 double tops 4h) and none on test.

## Variants tried and every scoring run
- **Variants:** 8 tests, 1 version each. No definition was changed after the pre-registration. The only amendment is the owner's yes to the pass bar. The three cost sensitivities were pre-registered and are reported, not scored.
- **Scoring runs:** 1 train-only run and 1 test scoring on BTC, then 1 replication scoring each on ETH and SOL. The test scoring also recomputes train, and every train field came out identical to the train-only run. Logs: `patterns/results_train.json`, `patterns/results_test.json`, `patterns/replication_ETHUSDT.json`, `patterns/replication_SOLUSDT.json` and `out/patterns_test_runs.jsonl`.

| When (UTC, 28 Nov 2026) | Commit or event | What |
|---|---|---|
| 13:58:55 | f39eb04 | Pre-registration: definitions, costs, periods, twins, power check, proposed pass bar; literature notes; `CRITERIA.md` amendment |
| 13:58:55 | 6bc71b8 | Backtest code and 18 synthetic tests. No real-data return computed |
| about 14:03 | owner's answer | The chart-pattern pass bar agreed as written |
| 14:03:23 | 5bf53e6 | Amendment 1 and `CRITERIA.md` section 7 |
| 14:03:38 | train-only run, at 5bf53e6 | Code checks; data cut at 31 Dec 2024 23:59 UTC |
| 14:04:47 | b2c65ba | Train results and the table renderer committed |
| 14:04:54 – 14:05:02 | test scoring, `out/patterns_test_runs.jsonl` | The one test scoring, at b2c65ba with no uncommitted changes, note "first scoring" |
| 14:05:57 | 2ba6f68 | Test results and the log committed |
| 14:31:25 | e7891b4 | The `replicate` command and a loader test. No return computed |
| 14:31:33 – 14:31:42 | ETH replication scoring, `out/patterns_test_runs.jsonl` | At e7891b4 with no uncommitted pattern code, note "replication, first scoring" |
| 14:31:58 | d4b0ab9 | ETH result committed |
| 14:59:05 – 14:59:11 | SOL replication scoring, `out/patterns_test_runs.jsonl` | At f8a4a18, a later commit by another session in this folder. The pattern code, pre-registration and loader are identical to e7891b4. Note "replication, first scoring" |
| 14:59:43 | f449e9f | SOL result committed |

## Test period, 1 Jan 2025 – 31 Oct 2026
Capital is 10,000 USDT. "Detections in period" counts every pattern found; trades are fewer, because only one position is open at a time. Timing twins: a random-time long over 20 bars netted −18.0 bp on 4h and −43.6 bp on daily; a short netted −6.0 and +19.7 bp.

| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | SD, bp | Hit rate | Long share | Total net, USDT | 2025, USDT | Jan–Oct 2026, USDT | Worst month, USDT | Max drawdown, USDT | Min. detectable edge, bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | 56 (81; 25 / 0) | HS 26, IHS 30 | −50.3 / 12.0 / +0.6 | 320 | 39% | 54% | −3,522 | −921 | −2,601 | 2025-12: −1,490 | 4,866 (48.7%) | 107 |
| Double top/bottom 4h | 76 (126; 49 / 1) | DBOT 40, DTOP 36 | −42.7 / 12.0 / −0.0 | 435 | 47% | 53% | −4,157 | −1,536 | −2,621 | 2026-08: −2,140 | 5,392 (53.9%) | 125 |
| Triangle breakout 4h | 13 (14; 1 / 0) | TBOT 6, TTOP 7 | −36.9 / 12.1 / −1.3 | 454 | 46% | 46% | −619 | −267 | −353 | 2025-09: −745 | 1,635 (16.4%) | 315 |
| Rectangle breakout 4h | 13 (14; 0 / 1) | RBOT 4, RTOP 9 | −152.1 / 12.0 / −2.5 | 245 | 31% | 31% | −2,101 | −1,649 | −452 | 2025-12: −772 | 2,290 (22.9%) | 170 |
| Head-and-shoulders 1d | 6 (6; 0 / 0) | HS 4, IHS 2 | +401.7 / 12.3 / −14.9 | 1,225 | 50% | 33% | +2,426 | −994 | +3,420 | 2025-07: −547 | 1,666 (16.7%) | 1,250 |
| Double top/bottom 1d | 9 (14; 5 / 0) | DBOT 5, DTOP 4 | −216.6 / 11.8 / −1.2 | 1,203 | 56% | 56% | −2,045 | +2,841 | −4,887 | 2026-01: −2,448 | 6,172 (61.7%) | 1,002 |
| Triangle breakout 1d | 1 (2; 1 / 0) | TTOP 1 | −136.1 / 12.1 / −0.6 | n/a | 0% | 0% | −148 | no trade | −148 | 2026-02: −148 | 1,672 (16.7%) | n/a |
| Rectangle breakout 1d | 0 (0; 0 / 0) | none | n/a | n/a | n/a | n/a | 0 | no trade | no trade | n/a | 0 | n/a |

"Funding" is positive when paid. The cost is a little above or below 12.0 bp because the exit fee is charged on the exit notional, which moves with the price over a 20-bar hold.

**Pass-bar checks on test:**

| Check | HS 4h | DT 4h | TRI 4h | RECT 4h | HS 1d | DT 1d | TRI 1d | RECT 1d |
|---|---|---|---|---|---|---|---|---|
| 1. Net interval above 0 | no | no | no | no | no | no | no | no |
| 2. Rule − direction twin interval above 0 | no | no | no | no | no | no | no | no |
| 3. Rule − timing twin interval above 0 | no | no | no | no | no | no | no | no |
| 4. Positive in 2025 and in 2026, each | no | no | no | no | no | no | no | no |
| 5. Train mean net above 0 | yes | no | no | no | no | yes | no | yes |
| 6. Max drawdown under 20% | no | no | yes | no | yes | no | yes | yes |
| 7. At least 30 test trades | yes | yes | no | no | no | no | no | no |
| Verdict | fail (mean ≤ 0) | fail (mean ≤ 0) | inconclusive | inconclusive | inconclusive | inconclusive | inconclusive | inconclusive |

The 1-trade and 0-trade tests are marked "yes" on drawdown only because they barely traded. A test with no trades also counts as "no" on every interval check.

## Train period, 1 Dec 2020 – 31 Dec 2024 (code checks only)

| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | Next-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 112 | +12.5 (−109, +128) | +25.3 (−95, +143) | +23.7 | +7.7 (153) |
| Double top/bottom 4h | 147 | −95.6 (−226, +30) | −86.6 (−216, +38) | −81.7 | −2.6 (208) |
| Triangle breakout 4h | 50 | −2.5 (−209, +199) | +12.9 (−190, +215) | +7.2 | −1.6 (60) |
| Rectangle breakout 4h | 17 | −53.9 (−492, +295) | −44.3 (−474, +301) | −38.3 | +38.4 (18) |
| Head-and-shoulders 1d | 5 | −708.7 (−2,244, +1,216) | −749.2 (−2,496, +964) | −626.4 | −92.2 (8) |
| Double top/bottom 1d | 7 | +52.7 (−1,236, +1,057) | −48.2 (−1,488, +1,017) | +74.6 | −43.1 (9) |
| Triangle breakout 1d | 2 | −427.4 (−1,251, +397) | −679.1 (−1,503, +145) | −311.0 | +95.3 (2) |
| Rectangle breakout 1d | 1 | +1,195.7 (one trade) | +944.0 (one trade) | +1,285.2 | +6.6 (1) |

- **Head-and-shoulders 4h was the one testable pattern positive on train:** +12.5 bp net, +24 bp gross, on 112 trades. Its interval ran from −109 to +128, and on test it turned to −63 bp. That is what noise looks like.
- **Double tops lost on train too:** −96 bp net.
- **Drawdowns at 1x:** 56% for head-and-shoulders on train, and 151% for double tops. The latter is fixed-notional arithmetic past the capital: a real 10,000 USDT account would have been emptied.
- Per-year sums and the full train detail are in `patterns/tables.md`.

## Cost sensitivity (test, mean net per trade in bp; pre-registered, reported, not scored)

| Test | As scored | 0 bp slippage | 2 bp slippage | 0.04% fee | No fee or slippage (funding still paid) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | −62.9 | −60.9 | −64.9 | −60.9 | −50.9 |
| Double top/bottom 4h | −54.7 | −52.7 | −56.7 | −52.7 | −42.7 |
| Triangle breakout 4h | −47.7 | −45.6 | −49.7 | −45.6 | −35.6 |
| Rectangle breakout 4h | −161.6 | −159.6 | −163.6 | −159.6 | −149.6 |
| Head-and-shoulders 1d | +404.4 | +406.4 | +402.3 | +406.4 | +416.6 |
| Double top/bottom 1d | −227.2 | −225.3 | −229.2 | −225.3 | −215.4 |
| Triangle breakout 1d | −147.6 | −145.5 | −149.6 | −145.6 | −135.5 |

No cost assumption changes the sign of any test. Costs are small next to a 20-bar move; the result is decided by the direction, not the fee.

## Power
The minimum detectable edge, 2.5 × SD / √trades, is about the smallest true edge a clean pass could show.
- **The pre-registration predicted this, from random walks:**
  - head-and-shoulders 4h: about 56 test trades, detectable edge about 137 bp;
  - double tops 4h: about 67 trades, about 132 bp;
  - the other six: under 15 trades each.
- **What happened:** 56 trades at 107 bp and 76 trades at 125 bp. The other six had 0–13 trades.
- **What that means:** a true edge of, say, 30 bp per 80-hour trade (about 0.6% for every week held) would need roughly (2.5 × 380 / 30)² ≈ 1,000 trades to reach this precision. At about 35 trades a year per pattern, that is decades of 4h data. This is Claude's arithmetic after the fact, not a pre-registered number.
- **The daily tests can't answer the question at all:** BTC formed 0–14 of these daily patterns in 22 months.
- **Real BTC formed more 4h patterns than a random walk:** 112 head-and-shoulders trades on train against about 78 expected. The shuffled-train check, the same bars with their 5m returns in random order, gave 93, close to the random-walk number. A likely reason is volatility clustering: in quiet stretches, prices stay within the 0.75–1.5% tolerances more easily. That reading is Claude's, not tested. More shapes did not mean more predictive shapes.

## Code checks done on train before the test scoring
- **The random-direction twin nets −11.8 to −12.9 bp.** That is the 12 bp cost, scaled by the exit notional, as defined.
- **The shuffled-train check finds nothing.** With the train bars' 5m returns permuted (seed 0), no rule-minus-timing-twin interval is above zero.
- **Counts:** trade and detection counts are in the range of the power check on 4h, and above it, as the previous section explains. Daily counts are under 10.
- **Skip rules work as defined.**
  - Patterns during an open position: 41 head-and-shoulders and 61 double tops on train.
  - Exits past the period end: 1 on train.
  - Missing bars: none.
- **No real-data lookahead.** The train-only run (data cut at 31 Dec 2024 23:59 UTC) and the train part of the test run (data through Oct 2026) agree in every scored field.
- **Synthetic tests pass:** 18 in `tests/test_patterns.py`, all passing at 6bc71b8. A 19th, for the replication loader, was added at e7891b4. All 19 pass at f449e9f.
  - the kernel derivative against a finite difference;
  - planted shapes of every family are found, and near-misses are not;
  - a scrambled-future no-lookahead test for signals and trades;
  - costs and the strict funding interval across days;
  - one position at a time and the period edge;
  - the equity path;
  - a planted head-and-shoulders effect is found with all three intervals above zero;
  - a pure random walk shows no edge in any family;
  - the verdict rule.
- **Reporting slip, no scored number affected:** the `detections` field in the results JSON counts patterns over the whole series loaded, not the period. The tables above use the in-period count instead (detections whose next bar is in the period).

## Replication on ETH and SOL (pre-registered, not in the 8-way split)
The same eight tests, unchanged, ran on the Binance USD-M ETHUSDT and SOLUSDT perps over the same periods. Each symbol was scored once and logged. Under `[patterns.replication]`, a replication can't turn a BTC fail or inconclusive into a pass. It shows whether BTC's result is special to BTC.

**Disclosure on timing:** the pre-registration ran the replication only if the files were complete "before this study's report is written". The first version of this report (235da92, 14:08 UTC) came before them, and listed the replication as not tested. The owner then agreed to run the ETH/SOL replication once their files arrived. That answer came after 14:08 and before the ETH scoring. No amendment was recorded for it before the runs. Nothing else changed: same definitions, periods, costs and pass bar, and the BTC verdicts were already committed.

| Test | ETH verdict | ETH trades | ETH net per trade, bp (99.375% interval) | SOL verdict | SOL trades | SOL net per trade, bp (99.375% interval) |
|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | **inconclusive** | 49 | +59.9 (−157, +381) | **fail** | 41 | −51.0 (−325, +259) |
| Double top/bottom 4h | **fail** | 67 | −112.2 (−395, +206) | **fail** | 50 | −53.7 (−264, +139) |
| Triangle breakout 4h | **inconclusive** | 16 | +9.8 (−289, +388) | **inconclusive** | 19 | −39.2 (−457, +378) |
| Rectangle breakout 4h | **inconclusive** | 8 | −48.8 (−408, +485) | **inconclusive** | 5 | −402.8 (−703, −52) |
| Head-and-shoulders 1d | **inconclusive** | 5 | −645.4 (−3,079, +1,239) | **inconclusive** | 2 | +599.4 (−682, +1,881) |
| Double top/bottom 1d | **inconclusive** | 4 | +386.3 (−270, +1,070) | **inconclusive** | 6 | −601.8 (−2,295, +959) |
| Triangle breakout 1d | **inconclusive** | 4 | +853.8 (−36, +1,674) | **inconclusive** | 4 | −342.5 (−1,989, +518) |
| Rectangle breakout 1d | **inconclusive** | 1 | −1,277.0 (one trade) | **inconclusive** | 0 | no trade |

In plain words:
- **Double tops failed on all three coins:** −55 bp per trade on BTC, −112 on ETH and −54 on SOL. They lost before costs too: gross −43, −100 and −41 bp.
- **Head-and-shoulders 4h failed on BTC and SOL, and is inconclusive on ETH.**
  - ETH's +60 bp on 49 trades was positive in 2025, in 2026 and on train (+27 bp). But its interval runs from −157 to +381, and it fell 54% from its peak. So it fails checks 1–3 and 6.
  - The next-bar return after an ETH head-and-shoulders, in the pattern's direction, averaged −12 bp (71 patterns). Whatever it made came later in the 80-hour hold.
  - With intervals this wide, a no-edge test has close to even odds of a positive mean. One positive mean out of the six 4h head-and-shoulders and double-top tests on three coins is about what chance alone gives. That reading is Claude's, not pre-registered.
- **The other twelve have too few trades, as on BTC:** 0–19 test trades each. ETH's daily triangle (+854 bp on 4 trades) and SOL's 4h rectangle (−403 bp on 5, interval below zero) are the handful-of-trades results the 30-trade floor exists for.
- **ETH and SOL swing more than BTC,** so the intervals are about twice as wide. The minimum detectable edge on the 4h head-and-shoulders and double-top tests is 228–254 bp, against 107–125 bp on BTC.
- **ETH double tops' drawdown was 10,698 USDT, or 107%.** That is fixed-notional arithmetic past the capital, as on BTC's train.

Data and code:
- The data is the same Binance Vision monthly files (perp 5m klines, mark-price 5m klines and funding), downloaded by the ETH/SOL history session to `data/alt/<SYM>/raw`. They were read in memory with the same loader, pointed at that folder.
- ETH has no missing perp 5m bar in the grid.
- SOL's perp trades from 14 Sep 2020 07:00 UTC, so train (from 1 Dec 2020) starts after a 2.5-month warm-up.
- SOL is missing 1,440 perp 5m bars after its first: 26–28 Feb 2022 and 1–2 Apr 2022. Both gaps are in train and fall under the pre-registered missing-bar rule. No trade had a missing entry or exit bar, and the test period has no gap.
- Mark-price bars missing after the first perp bar: 879 on ETH and 2,313 on SOL. A funding settlement on one of them uses the previous perp close, as on BTC.
- Per-test detail, the pass-bar checks and the train part for both symbols are in `patterns/tables.md`.

## Not tested
- **The paper's own bandwidth rule** (0.3 × the cross-validated bandwidth) and SWZ's multiples weren't tried. Only the fixed 1.5 bars was run.
- **Other ways to trade these patterns:**
  - waiting for a neckline break (SWZ, Edwards and Magee);
  - SWZ's extra shape filters;
  - LMW's volume conditioning;
  - measured-move targets and stops;
  - other holds (SWZ's 40 and 60 days; LMW's one day is reported gross only);
  - SWZ's 63-bar window;
  - broadening formations.

  A fail here is a fail of this version, and trying others now would be tuning on the test period.
- **Breakouts only count at the detection bar.** The breakout had to show by the decision close, 3 bars after the pattern completed. While writing the tests it turned out that a sharp breakout inside those 3 bars moves the smoothed turning point off the required bar, so such breakouts are rare by construction. Waiting for a later breakout wasn't tested.
- **Some sources weren't read:** Edwards and Magee, and Bulkowski. The directions follow LMW's summary of the textbook reading.
- **Other coins, and pooling:** only the BTC, ETH and SOL perps were run. Pooling the three coins' trades into one test wasn't pre-registered and wasn't done.
- **Fees:** today's VIP0 taker fee (0.05%) is applied to every year. There are no maker fills, no BNB discount and no fee tiers.
- **Slippage is a flat 1 bp.** There is no order-book depth, latency, outages, auto-deleveraging or margin model.
- **Market exposure:** each position is BTC at 1x for days. The timing twin removes the period's average drift, not month-to-month trends.
- **Other markets and data:** spot, other exchanges and 1m data are not covered. The brief mentioned 1m klines; only 5m files were on disk, and 4h/daily closes built from 5m bars are exact.
- **This is a backtest on history.** Live fills and future crowding aren't in it. Even a pass would not have been advice to trade.

## Data credit and licence
All numbers are derived from Binance Vision public data (USD-M BTCUSDT, ETHUSDT and SOLUSDT 5m klines, mark-price 5m klines and funding rates). They are shared under CC BY-NC-SA 4.0 with credit to Binance Vision (Vision Dataset Terms cl. 2.4, 4.5). No Tardis or Deribit data was used.

# Pass criteria: what counts as a "solid result"

Written 27 Nov 2026, about 22:00 UTC (first committed 22:00:48 UTC), before any of the results it judges. At that moment:
- the paper trader had made zero trades;
- no funding-carry code or result existed;
- the liquidation-map backtest had train-period numbers only. Its held-out test period (2025–2026) was not yet scored.

The funding-rate files had already been downloaded for the liquidation-map study. They were used there as one control variable, and nobody had looked at them for carry.

The owner has not yet agreed to the thresholds marked **proposed**. Their OK, or a changed number, will be added under "Amendments" with the date, before anyone sees the data it affects. The original text above it stays unchanged. The git history shows when each line was written.

**Experiment window:** 27 Nov 2026 to 27 Jan 2027, paper only. The window covers the paper trader, the live funding-carry tracker, and the order-book and liquidation recorders. There's a short status each week with no tuning in between (new versions only as logged variants), a fuller review around 25 Dec, and the final report on 27 Jan 2027.

**Verdicts:** every strategy ends as **pass**, **fail** or **inconclusive**. Inconclusive is a valid verdict, and it is not a pass.

**What a pass means:** "the paper test passed its pre-set bar". It isn't a recommendation to buy or trade anything, and decisions about real money stay with the owner. A pass still can't show:
- exchange failure or frozen withdrawals (FTX in Nov 2022);
- future crowding that shrinks the edge;
- tax;
- anything about simply holding BTC. Funding carry is market-neutral by design, and a short-term trade result is a different bet from holding BTC.

## 1. Liquidation-map backtest (H1 direction, H2 volatility)
Fixed in `preregistration.toml` `[h1]`, `[h2]`, `[robustness]` (commit 3b3be25):
- **Pass:** "beats baseline" on the held-out test period in all six assumption sets, the shuffled-data check finds nothing, and the planted-effect check finds the planted effect.
- **Inconclusive:** the planted check misses at the pre-registered strength. On the train period it missed in 5 of 6 sets, so a null on the test period would then mean "inconclusive (the test has too little power)", not "the map doesn't work".

## 2. Paper short-term trader (S1, S2 and any later version)
Fixed in `preregistration.toml` `[paper.loop]` (commit 2bbe1ff). The rules in plain words are in `docs/paper-loop.md`.
- **Pass:** after exactly the planned trade count (S1 189, S2 377), the 95% intervals of both of these are above zero: profit per trade after fees, funding and slippage, and rule minus the random-direction twin with the same exits.
- **Solid:** a pass that is then **confirmed** by a second run of the identical version. A first-version pass is not solid on its own, because run R1 tests two rules at once.
- **Inconclusive:** the planned count isn't reached by the test's deadline. With 377 trades, S2 may well end inconclusive inside the window.
- **Proposed: drawdown limit.** On the scored trades, the paper loss from the running peak stays under 20% of paper capital (200 USDT on 1,000 USDT per rule). If it is breached, the result fails.
- Every result reports the number of versions tried. The stop rule is proposed: after 5 tests in a row without a pass, go back to research.
- S1 and S2 are order-flow rules, not map rules, so the held-out map backtest doesn't bear on them. For a future map-based rule (S3), the held-out H1 result has to point the same way.

## 3. Funding carry, historical (Binance BTCUSDT, Sep 2019 – Oct 2026)
The variants (at most 4), the fees, the margin and rebalancing rule, and the tuning and held-out split are fixed in the carry study's own pre-registration, which must be committed before it is run.

**Proposed split:** tune variant (b) on 10 Sep 2019 – 31 Dec 2022 only, and judge it on 1 Jan 2023 – 31 Oct 2026. Variant (a), always on, has nothing to tune, so it is judged on all years.

**Pass, with every number measured on total capital tied up (spot plus perp margin, including any reserve for top-ups), after fees on both legs at entry and exit, every funding payment, and basis at entry and exit:**
- **Proposed:** the net return is positive in at least 5 of the 7 calendar years 2020–2026 (2026 runs to October), and positive over the held-out period as a whole.
- **Proposed:** the annualized net return over the held-out period is at least 5% a year. That's about what cash earned, so the risk is paid for.
- **Proposed:** no liquidation at 2x short leverage under the rebalancing rule fixed in the carry pre-registration. The number of top-ups is reported.
- Always reported: worst year, worst month, longest stretch of negative funding, maximum drawdown, and liquidation or top-up events at 1x, 2x and 3x.

## 4. Funding carry, live paper (27 Nov 2026 – 27 Jan 2027)
Variant (a) starts as soon as the tracker runs. Variant (b) starts only after the historical study has fixed its threshold and N.

**Pass:**
- **Proposed:** net return after all costs is above 0 and at least 5% a year annualized, as if closed on 27 Jan 2027 with exit fees and the spread paid.
- **Proposed:** no liquidation at 2x, from the live mark price, with top-ups counted.
- **Proposed:** at least 90% of the roughly 180 funding payments in the window (3 a day) are seen live. Any payments missed during gaps are filled in from Binance's public funding history and flagged. Below 90%, the live verdict is inconclusive. Uptime % is reported.
- **Proposed agreement check:** the live annualized return falls between the 10th and 90th percentile of all 2-month windows in the historical held-out period. If it doesn't, the two disagree and the verdict is inconclusive.

Two months of carry is a short sample, and the report says so next to the number.

## Amendments
Each one gets a date and a reason, and must be made before the data it affects is seen.

- **27 Nov 2026, 22:02 UTC: stop rule agreed.** The owner agreed: after 5 finished paper tests in a row without a pass, go back to research. At that time, zero paper trades. Recorded in `preregistration.toml` (`stop_rule_agreed = true`). The other proposed thresholds above are still waiting for the owner's OK.
- **27 Nov 2026, 22:03 UTC: the other proposed thresholds were accepted as written.** The owner accepted them. That covers sections 2 to 4: the 20% paper-drawdown limit, the 5% a year floor, 2x with no liquidation, at least 90% of live funding payments seen, positive in at least 5 of 7 years, and the 10th–90th percentile agreement check. At that time there were zero paper trades and no carry code, data or results. Nothing is "proposed" any more.
- **27 Nov 2026, 22:03 UTC: correction to the header.** The header says the held-out test period "was not yet scored". In fact the backtest session's first `lmap all` scored part of it around 22:00 UTC, about when this file was first committed (`out/test_runs.jsonl`: the run crashed partway through). The main session hadn't seen those numbers. Section 1 adds no thresholds of its own: it only restates `preregistration.toml` from commit 3b3be25, so nothing here was set after the test results.
- **27 Nov 2026, 23:44 UTC: disclosure, nothing changed.** The strategies research session reports (`research/REPORT-strategies-2026-11-27.md`) that one of its researchers computed gross funding by calendar year from Binance's public API, held-out years 2023–2026 included, between about 22:05 and 22:30 UTC. That was after the carry pre-registration (commit 448c6f5, 22:12:36 UTC; its header says "~22:15") and before carry amendment 2 (9a14237, 22:32:18 UTC, which fixed variant (b)'s threshold and N) and the held-out scoring (22:34:13 UTC). By that session's account, the notes stayed in its own `research/` folder and reached no other session; the carry session picked (b) on the tuning period only. Any later carry amendment counts those yearly figures as seen.
- **27 Nov 2026, 23:44 UTC: forecast for the live carry, written before the first live funding payment (00:00 UTC 28 Nov). It is not a pass criterion.** At the mean funding of Binance's last 500 payments (5.70% a year on notional), variant (a) would earn about 2.2% a year net on total capital. Reaching section 4's 5% floor would take about 10.5% a year on notional: the 0.01% per 8 h baseline at almost every payment, which hasn't held since 2024. Variant (b)'s threshold (about 4.1% a year) is below current funding, so (b) should track (a). The estimate is the research session's; Claude didn't recompute it. The 27 Jan report compares the live result with this number as well as with the 5% bar.
- **28 Nov 2026, about 11:42 UTC: section 5 added, the day-trade backtest.** The owner agreed to the pass bar proposed in `daytrade/preregistration.toml` (commit 8637c87, 00:20:46 UTC). At that moment no day-trade number on real data existed. The only real-data contact had been a load-only check of the train period: bar, missing-bar and funding counts, with no return computed. Recorded in the pre-registration as amendment 1 (`pass_bar_agreed = true`).
- **28 Nov 2026, about 12:50 UTC: S1 on ETH and SOL, before any ETH or SOL paper trade.** The owner asked for it. S1 runs unchanged on ETHUSDT and SOLUSDT as two more tests under section 2, each with 189 planned trades, the same pass bar and the 200 USDT drawdown fail. Each counts as one version tried and toward the stop rule. A pass on ETH or SOL needs its own confirmation run on the same symbol. S2 isn't run there, because its trigger was set for BTC. Recorded in `preregistration.toml` `[paper_alt]`. At that time, R1 on BTC had 23 S1 trades (interim, about −10.5 bp net per trade) and 1 S2 trade.
- **28 Nov 2026, about 13:45 UTC: the three historical studies on ETHUSDT and SOLUSDT, before any ETH or SOL historical file was downloaded.** The owner asked for the same scan of ETH and SOL history and agreed to about 300 MB of downloads. `alt/preregistration.toml` applies every BTC definition of sections 1, 3 and 5 unchanged to each symbol: parameters, costs, pass bars, and carry variant (b)'s threshold and N from BTC's tuning period, with no re-tuning. Only what the data forces changes. Vision's open-interest files for both start on 1 Dec 2021, so the map study's train period is 1 Mar 2022 – 31 Dec 2024. The carry study starts on 1 Jan 2020 for ETH and at SOL's first funding after its Sep 2020 listing. The map's price grid gets per-symbol bounds. The test periods are unchanged. That gives 16 extra verdicts, 8 per symbol, and all of them are reported next to BTC's. A pass on one symbol confirms nothing for another. At that time only the bucket listing (file names and sizes) had been read.
- **28 Nov 2026, about 13:55 UTC: S1 history backtest pre-registered, before any 1m file was downloaded.** The owner saw the paper account at about −42 USDT and asked to edit the rules; they agreed to backtest first instead of retuning live. `s1hist/preregistration.toml` fixes 6 versions of S1 on Binance 1m history (BTCUSDT perp), with the day-trade method: V0 a replication without the book condition (Vision has no book history), V1 |z| ≥ 4, V2 a 60 min hold with 0.6% / 0.4% exits, V3 ETH and SOL bursting the same way, V4 spot bursting the same way, V5 = V1 + V2. Costs are 12 bp a round trip plus funding, the stop counts first when both exits fall in one bar, the twin is a random direction with the same exits, and intervals are 99.17% (5% split over 6) from a 7-day block bootstrap. Train (Dec 2020 – 2024) is for code checks; test (2025 – Oct 2026) is scored once and logged in `out/s1hist_test_runs.jsonl`. **Disclosure:** the live R1 interim had been seen when the variants were chosen (S1: 28 trades, −34.49 USDT net, −6.56 gross, 21 of 28 on the time stop, twins +3.7 gross). The variants come from the cost structure (12 bp against a 30/20 bp bracket), not from which live trades won; the time-stop share is one reason a longer hold is tested. The pass bar is **proposed**: the five day-trade conditions with the 20% drawdown limit, plus a 30-test-trade floor below which the verdict is inconclusive. It becomes binding only with the owner's yes, as a later amendment. Live R1–R3 and `paper.py` are unchanged.
- **28 Nov 2026, about 13:56 UTC: section 6 added, the S1 history backtest.** The owner agreed to the 543 MB download and the pass bar as written (the question listed all six variants, the 99.17% intervals and the 30-trade floor). At that moment no 1m file had been downloaded and no S1-style number on real data existed. Recorded in `s1hist/preregistration.toml` as amendment 1 (`pass_bar_agreed = true`). Correction, nothing changed: the amendment above says "about 13:55 UTC"; its commit (781333b) was at 13:49:55 UTC.
- **28 Nov 2026, about 14:05 UTC: chart-pattern backtest pre-registered, before any pattern return on real data.** The owner asked about chart patterns. `patterns/preregistration.toml` fixes 4 pattern families from Lo, Mamaysky and Wang (2000) on 4h and daily BTCUSDT perp bars, 8 tests in all: head-and-shoulders (HS short, inverse long), double top/bottom, and triangles and rectangles traded on the breakout. Detection is LMW's kernel method, except that the bandwidth is fixed at 1.5 bars, because LMW's cross-validation rule degenerates on random walks (shown on synthetic data only). Each trade holds 20 bars (Savin, Weller and Zvingelis 2007), with the day-trade costs (12 bp a round trip plus funding) at 1x of 10,000 USDT. Each trade gets two no-skill twins: a random direction with the same exits, and the same direction at a random time in the same period, which removes BTC's drift over multi-day holds. Intervals are 99.375% (5% split over 8) from a 30-day block bootstrap. Train (Dec 2020 – 2024) is for code checks; test (2025 – Oct 2026) is scored once and logged in `out/patterns_test_runs.jsonl`. **Power check, on random walks:** only HS 4h and DT 4h are expected to reach 30 test trades (about 56 and 67), and they can detect only about 130–140 bp per trade. The other six tests are expected to be inconclusive for lack of trades. The pass bar is **proposed**: 7 conditions, namely the day-trade five (with the 20% drawdown limit), the timing twin and a 30-test-trade floor. Fail needs at least 30 trades and a mean at or below zero. The bar becomes binding only with the owner's yes, as a later amendment. ETH and SOL are pre-registered as a replication only, run if their files from the alt study are complete. **Disclosure:** the session had read `daytrade/report.md`, including BTC's day-level spread on test. The power check uses that spread; no pattern-level number on BTC existed.
- **28 Nov 2026, about 14:03 UTC: section 7 added, the chart-pattern backtest.** The owner agreed to the chart-pattern pass bar as written. The question listed all 7 conditions, the 99.375% intervals, the 30-trade floor and the power check (6 of 8 tests expected inconclusive). At that moment no pattern number on real data existed: no BTC close had been smoothed or searched for patterns. Recorded in `patterns/preregistration.toml` as amendment 1 (`pass_bar_agreed = true`). Correction, nothing changed: the amendment above says "about 14:05 UTC"; its commit (f39eb04) was at 13:58:55 UTC.
- **28 Nov 2026, about 14:40 UTC: per-second S1 test pre-registered, before any aggTrades file was downloaded.** The 1m study (section 6) found no gross edge, but 1m bars can't show live S1's timing. The owner agreed. `s1sec/preregistration.toml` rebuilds live S1 second by second from Binance Vision's trade files for 1–26 Nov 2026, days no study has scored and before R1's first trade. It copies the sliding 60 s window checked every second, the 250 ms fills, the target, stop and time stop, the fees and the cooldown. It drops only the book condition, because no book history exists. It is one test, so the intervals are 95%. **Disclosure:** the section 6 result and the R1 interim were known. The pass bar is **proposed**: the bar live S1 faces (section 2: both 95% intervals above zero, the 20% drawdown fail), on all trades of the period, with a 30-trade floor. It becomes binding only with the owner's yes. About 638 MB to download, which also waits for that yes.
- **28 Nov 2026, about 14:51 UTC: section 8 added, the per-second S1 test.** The owner agreed to the 638 MB download and the per-second pass bar as written. At that moment no trade file had been downloaded and no number on real data existed. Recorded in `s1sec/preregistration.toml` as amendment 2 (`pass_bar_agreed = true`). Correction, nothing changed: the amendment above says "about 14:40 UTC"; its commit (0fa09c3) was at 14:38:11 UTC.

- **28 Nov 2026, about 16:00 UTC: S2 on 9 more pairs as one pooled paper test (proposed), before any S2 trade on a pair other than BTC.** The owner agreed to plan S2 on more pairs. S2 is the one live rule that history can't test, and on BTC alone (R1: 2 trades in 18 hours at that time, interim) it can't reach its 377 planned trades inside the window. `preregistration.toml` `[paper_s2pool]` (selection and trigger rules committed in b2ad63a before any volume or open-interest number was fetched) fixes it:
  - **Pairs:** the top 9 Binance USD-M crypto perpetuals by quote volume over 29 Oct – 27 Nov 2026. BTC is left out (R1 has it), and so are stablecoins, tokenized gold, and every stock, commodity, FX, pre-market and index contract. The rule gave ETH, ZEC, SOL, HYPE, XRP, NEAR, BNB, 1000PEPE and DOGE.
  - **Trigger:** 1,000,000 USDT × the pair's 30-day mean open interest ÷ BTC's, rounded to 1,000 USDT and fixed at registration. That gives 694,000 (ETH), 108,000 (SOL), 69,000 (ZEC), 53,000 (HYPE), 52,000 (BNB), 47,000 (XRP), 25,000 (NEAR), 24,000 (DOGE) and 13,000 (1000PEPE). Every other S2 setting, the fills, fees, twin, notional and `paper.py` are unchanged.
  - **Pass:** at exactly the first 377 pooled trades in time order, the 95% intervals of net per trade and of rule minus twin are both above zero. If the 377th trade comes within the first 10 days, the test waits and is scored on every trade of those 10 days. The intervals come from a bootstrap of whole UTC days in moving 2-day blocks, because liquidation waves hit all coins at once.
  - **Fail:** as section 2. An interval reaches zero at the planned count, or the pooled loss from the running peak reaches 200 USDT at any time.
  - **Inconclusive:** the count isn't reached by the earlier of 60 days and 27 Jan 2027.
  - **Counting:** one test and one version tried, toward the stop rule. Per-pair numbers are descriptive only. R1's S2 on BTC stays its own test, and neither confirms the other.
  - **Disclosure:** R1's two S2 trades and the R1–R3 S1 interims were known. The pair and trigger rules use only contract metadata, volume and open interest. No S2 outcome on any of these pairs existed. One rule changed after the triggers were computed and before any S2 outcome: a pool that reaches 377 trades within 10 days now waits for day 10 instead of ending inconclusive, because the small triggers may fire often.
  - It becomes binding only with the owner's yes, as a later amendment.
- **28 Nov 2026, about 16:19 UTC: the S2 pool accepted as written.** The owner agreed to start the pooled S2 paper test as committed (119eef3). The question listed the 9 pairs, the open-interest triggers, the pass bar, the 200 USDT drawdown fail, the deadline and the stop-rule count. At that moment no S2 paper trade on any of the 9 pairs existed. Recorded in `preregistration.toml` as `[paper_s2pool]` amendment 1 (`owner_agreed = true`).
- **28 Nov 2026, about 16:55 UTC: top-movers backtest pre-registered, before any of its files was downloaded.** The owner sent Binance's 24 h top-gainers and top-losers lists and asked for a test. `movers/preregistration.toml` fixes the test on Binance Vision 1h history:
  - **Universe:** all 676 crypto USDT-M perpetuals in Vision, the 161 delisted ones included (frozen in `movers/universe.json` from folder names and contract metadata only). TradFi, index, stablecoin and tokenized-gold contracts are left out. A coin is eligible at 00:00 UTC if it has about 7 days of bars and at least 5M USDT of quote volume in the last 24 h.
  - **Signal:** the K biggest gainers and losers by 24 h change at 00:00 UTC.
  - **Variants:** 8, each in two directions. Momentum (long gainers, short losers) and reversal (the opposite), each with 4 settings: K = 5 held 24 h; the same with a stop at 1 × the coin's 24 h realized volatility; K = 5 held 72 h; K = 2 held 24 h.
  - **Costs:** 1,000 USDT per trade, 0.05% taker fee per side, slippage of 2 bp plus a square-root impact term from the coin's volatility and volume, and actual funding from Vision's funding files.
  - **Test:** a random-direction twin at the same coins and times. Intervals are 99.375% (5% over 8) from a 7-day block bootstrap over decision days. Train (Dec 2020 – 2024) is for code checks; test (2025 – Oct 2026) is scored once and logged in `out/movers_test_runs.jsonl`.
  - **Power guess, before any data:** about 75–250 bp per trade can be detected, depending on the variant.
  - **Pass bar, proposed:** the S1-history bar (section 6) at 99.375%, with each variant's drawdown limit at 20% of its own capital (10,000, 30,000 or 4,000 USDT) and a 30-test-trade floor. It becomes binding only with the owner's yes. The download (41,589 files, 651 MB) also waits for that yes.
  - **Disclosure:** the owner's screenshots (28 Nov, outside both periods) and every other study's results were known. No price, volume or funding number of any coin had been read.
- **28 Nov 2026, about 16:40 UTC: top-movers download and pass bar agreed, with the drawdown not scored.** The owner agreed to the 651 MB download and this pass bar, with the drawdown not scored. Checks 1–4 and 6 decide each variant's verdict. Check 5, the test drawdown below 20% of the variant's capital, is reported but not scored. At that moment no file of the study had been downloaded. Recorded as amendment 1 in `movers/preregistration.toml`.
  - Correction, nothing changed: the amendment above says "about 16:55 UTC"; its commit (5c559dc) was at 16:33:05 UTC.
  - Still open: whether to run the 8 variants as registered, or a grid of setups with train used to pick finalists (the owner's later wish to find which setup holds up in the long run). A change would be a further amendment, made before any result is seen.
- **28 Nov 2026, about 16:50 UTC: section 9 added, the top-movers backtest; the design question settled with nothing changed.** The main session chose to run the 8 variants exactly as registered (5c559dc plus amendment 1). The grid of setups with finalists picked on train is not run. One-sided books (gainers only, losers only) are therefore not tested, and scoring this study uses up the 2025–2026 test period for them. At that moment the download was running and no downloaded file had been read. Recorded as amendment 2 in `movers/preregistration.toml`.
- **28 Nov 2026, about 16:24 UTC: a rolling S2 pool to replace R4 (proposed, 193a43b), before R4 made any trade.** The owner asked for more liquid coins and chose a rolling 7-day volume list. `preregistration.toml` `[paper_s2roll]` fixes it:
  - **Pairs:** Binance USD-M crypto perpetuals, re-ranked every day at 00:05 UTC by the last 7 days' quote volume. A coin joins at rank 20 or better and leaves below rank 25. It must be listed for 90 days. BTC, stablecoins, gold and every TradFi or index contract are left out.
  - **Trigger:** BTC's 1,000,000 USDT scaled by the coin's 7-day mean open interest over BTC's, recomputed daily.
  - **Counted trades:** a coin that leaves finishes its open trade and takes no new one. A trade counts only under the decision its process was running, and at most 76 trades per coin count.
  - **Pass, fail and counting:** the same as the S2 pool (377 trades, or 10 days, with 2-day day-block intervals; 200 USDT drawdown fail; 27 Jan 2027 deadline). It is one test and one version toward the stop rule.
  - R4 paused at 16:23 UTC with zero S2 signals, and it counts for nothing if it stays at zero trades.
- **28 Nov 2026, about 16:57 UTC: the rolling S2 pool accepted with an open-interest floor (option B).** The owner chose option B as written. Option B is the rolling rule, limited to coins whose open interest is at least 0.5% of BTC's:
  - **Floor:** a coin joins at 0.5% of BTC's open interest and leaves below 0.4%. The ranks count eligible coins only.
  - **Trigger:** at least 5,000 USDT for every member. A member staying between 0.4% and 0.5% gets 5,000, not the formula's 4,000; that last point is this session's reading of "trigger at least 5,000 USDT".
  - **Option A** (no floor, triggers down to 1,000 USDT) was turned down.
  - At that moment no S2 paper trade existed on any coin other than BTC. Recorded as `[paper_s2roll]` amendment 1 (`owner_agreed = true`).
- **28 Nov 2026, about 22:05 UTC: top-movers forward test pre-registered (proposed), before any 1h kline, funding or book number after 31 Oct 2026 was read for it.** The owner chose to paper-test the backtest's three inconclusive variants plus the "reverse coins that moved 40%+ in 24 h" idea on new data. `movers/forward/preregistration.toml` fixes it:
  - **Rules scored (4):** REV_K5_24h_stop, MOM_K5_72h and REV_K2_24h, frozen as in `movers/preregistration.toml`; and REV40_K5_24h, new: of the day's K5 gainers and losers, only coins with |r24| ≥ 40% are traded, reversed, for 24 h, no stop. REV40 is a hypothesis from the backtest's test period, where its bucket made +81 bp a trade, all of it from buying coins that had crashed (+594 bp on 201 trades; shorting pumped coins made −31 bp on 920). Both legs are kept, as offered to the owner. The other five variants are reported without a verdict.
  - **Same as the backtest:** universe rule (the frozen 676 plus new listings by the same rule), eligibility, signal, fills, costs, funding, twin, and the 7-day block bootstrap, from the unchanged engine.
  - **Data:** Binance Vision daily 1h files from November 2026 on, funding from Vision monthly files where published and from Binance's public REST history otherwise. A book snapshot at 00:00 UTC on the VPS, to check the slippage model, is reported only and runs only after the owner's yes.
  - **Period:** decision days from 1 Nov or 29 Nov 2026 (the owner's answer, recorded before any November file is read) to 25 Jan 2027 (23 Jan for the 72 h rule), with data to 26 Jan, scored once on or after 27 Jan 2027. No early stop; more data later is a separate registration on later days only.
  - **Pass bar, proposed:** 98.75% intervals (5% over 4 rules); the forward net and the rule minus its twin both have intervals above zero, net is positive in each half of the period, and there are at least 30 trades. Drawdown is reported, not scored. Fail needs at least 30 trades and a mean at or below zero. Inconclusive is everything else. It becomes binding only with the owner's yes.
  - **Power, before any data:** MDE80 about 240–290 bp a trade for REV_K5_24h_stop, 560–680 for REV_K2_24h, 660–800 for MOM_K5_72h, 970–1,180 for REV40, against backtest means of +8 to +81 bp. The likely verdicts are fail or inconclusive.
- **28 Nov 2026, about 22:01 UTC: section 10 added, the top-movers forward test; design, November and pass bar agreed.** The owner settled three points: the data, a mix of Vision files and server books (scoring from Vision daily files on the PC, the book snapshot on the VPS reported only, its deploy asked separately), the start (1 Nov 2026), and the pass bar of b956afd as written. At that moment no 1h kline, funding or book number of any day after 31 Oct 2026 had been read for this study. Recorded as amendment 1 in `movers/forward/preregistration.toml`.
  - Correction, nothing changed: the amendment above says "about 22:05 UTC"; its commit (b956afd) was at 22:00:31 UTC.
- **28 Nov 2026, 22:17:04 UTC: the three live S1 tests stopped early by the owner, with no verdict.** The owner stopped all three S1 tests after seeing that the losses were the fees. At that moment:
  - R1 S1 BTC had 41 of 189 trades, R2 S1 ETH 17 and R3 S1 SOL 12;
  - net per trade was about −11 to −18 bp against 10 bp of fees, so the price moves after the signals averaged about zero;
  - none had reached the 200 USDT drawdown fail, and none was at its planned count.
  - **The record.** Each stop is an appended `[[stop]]` entry in `paper_runs.toml`, written with `lmap paper-stop`. `lmap paper-summary` and the chart show these tests as "stopped early by the owner": interim numbers, not a result. Trades signalled after the stop don't count.
  - **Stop rule.** The three tests count as finished tests without a pass (section 2's stop rule, `docs/paper-loop.md`).
  - **Processes.** R2 and R3 were stopped and disabled on the VPS at 22:17:20 UTC, with no position open. R1's process keeps running unchanged, because its S2 test (R1 S2 BTC) runs in the same process; its S1 trades after the stop are ignored.
  - **Unchanged.** The S1 history studies (sections 6 and 8) had already failed all their versions. R1 S2, R5 and the carry tracker go on unchanged.
  - **S1 closed completely (about 22:40 UTC).** The train rescreen of 6 changed S1 rules (`s1hist/rescreen_train.md`, 43c157a) found none near its 20 bp bar; the best, fading high-volatility bursts for 4 hours, made +5.1 bp gross. Told that a paper test of it couldn't reach a verdict by 27 Jan, the owner agreed to close it completely. No S1-type rule gets another paper test, held-out scoring or study in this experiment. R1's process still computes S1 trades, because removing them would change `paper.py`, which R1 S2 and R5 run on; they don't count.
- **28 Nov 2026, about 23:30 UTC: daily trend + ML backtest pre-registered (proposed), before any of its code existed and before any trend, feature, model or book number on real data.** The owner asked for a trained model and chose a daily trend + ML design. `trendml/preregistration.toml` fixes it on the movers files already on disk (676 USDT perpetuals, delisted ones included, no download):
  - **Book:** each Monday 00:00 UTC, the top 50 eligible coins by 28-day median quote volume (at least 10M USDT, 91 days of history). Fills at the 01:00 open, held a week. Each coin gets 1/50 of a 10,000 USDT book, scaled down to a 50% yearly volatility target, so gross exposure stays at or below 1x. Costs are 5 bp taker plus 1 bp slippage per side on traded notional, plus actual funding. A delisted or halted coin exits at its last close.
  - **Variants (4):** a trend baseline (the average of 1, 4 and 12 week trend votes) and a gradient-boosted tree model (a small numpy GBT, because scikit-learn isn't installed). Each is run long/short and long/flat. Both direction modes are scored, so the analyst's general knowledge of 2025–26 prices can't steer the choice between them.
  - **ML:** 15 features (multi-horizon returns, volatility, funding, volume, market trend). The target is the next week's vol-scaled return after funding. It is refit each January on an expanding, purged window: walk-forward inside train (2022 and 2023 out of sample), then 4 grid settings chosen on 2024 by prediction correlation. An ML variant counts only if its 2024 net beats the same-mode baseline.
  - **Periods:** train 1 Feb 2021 – 2023 (warm-up from Dec 2020), validation 2024, test 2025-01-06 – 2026-10-19 (94 weeks), scored once and logged in `out/trendml_test_runs.jsonl`.
  - **Pass bar, proposed:** 98.75% intervals (5% over 4) from a 4-week block bootstrap of weekly net. The checks are: net above zero; rule minus the random-direction twin; rule minus the random-time twin (the timing part); each test year positive; train and 2024 positive; ML above the baseline on test; at least 30 weeks with a position. Drawdown is reported against 20% of capital, not scored.
  - **Power, before any data:** only an annualized Sharpe of about 2.5 is detected 80% of the time; a true Sharpe of 1 passes check 1 about 12% of the time. Inconclusive is the likely verdict even for a real edge.
  - **Disclosure:** 2025–26 was already scored by the movers, patterns, S1 and day-trade studies, and their aggregate results are known. The analyst's training data covers most of the test period's prices.
  - It becomes binding only with the owner's yes, as a later amendment.
- **28 Nov 2026, 23:22 UTC: section 11 added, the trend + ML backtest; pass bar agreed as written, drawdown reported only.** The owner agreed as written (relayed at about 23:15 UTC) and confirmed it at 23:22 UTC. The question listed the 7 checks, the 98.75% intervals and the power caveat. At that moment the train (984ccaf) and validation (ca07515) runs existed, and no test-period number had been computed. Recorded as amendment 1 in `trendml/preregistration.toml`. A lookahead double check (`docs/double-check-trendml-2026-11-28.md`) runs before the one test scoring.
  - Correction, nothing changed: the amendment above says "about 23:30 UTC"; its commit (6c4e3b0) was at 22:58:12 UTC.
- **28 Nov 2026, about 23:50 UTC: trend + ML forward run pre-registered (proposed), before any kline, funding or other market number of a day after 31 Oct 2026 was read or computed for it.**
  - **Origin:** the backtest's one test scoring (65a5a60) found no pass; ML_LS was inconclusive at +47.0 bp a week, almost all of it in 2025. The owner agreed to plan a forward paper run of the ML long/short bot.
  - **Where it's fixed:** `trendml/forward/preregistration.toml`.
  - **Rule:** ML_LS exactly as scored (d3_t300, the same features, sizing, costs and code). The yearly refit is part of the rule:
    - the backtest's 2026 model decides the Mondays of Nov–Dec 2026;
    - a refit with cutoff 1 Jan 2027 on every sample through 24 Dec 2026 decides 2027.
  - **Reproduction check:** before any forward week is computed, the forward loader must reproduce the committed 2026 test weeks.
  - **Data and where it runs:** on the PC, after the fact. It uses the top-movers forward collector's Vision daily files, plus REST funding for months Vision hasn't published. There is no live process and no VPS deploy: each decision is a deterministic function of public data up to its Monday.
  - **Start, the owner's answer:** Monday 2 Nov 2026 (12 demonstration weeks to the 18 Jan decision) or 30 Nov 2026 (8 weeks).
  - **Horizon, the owner's answer, one of three:**
    - the 27 Jan 2027 demonstration only, with no verdict;
    - a verdict on the first 52 forward weeks (last decision in late Oct or Nov 2027);
    - a verdict on the first 104 forward weeks (2028).
  - **Pass bar, proposed, verdict horizons only:** 95% intervals, since one rule is scored. The checks are:
    1. the forward mean weekly net and its interval are above zero;
    2. the rule minus its random-time twin has an interval above zero;
    3. net is positive in each half of the forward weeks;
    4. at least 30 weeks have a position.

    Drawdown is reported against 20% of capital, not scored. Fail is at least 30 weeks with a mean at or below zero. Inconclusive is everything else.
  - **Power, before any data:** at 52 weeks, an annual Sharpe of about 2.8 is detected 80% of the time. If ML_LS truly earns its test mean (47 bp a week), check 1 passes about 1 time in 4; at its 2026 level (2 bp), about 3 in 100. The 8–12 demonstration weeks decide nothing.
  - **Stop rule:** a verdict horizon is one test toward section 2's stop rule, finished on its verdict day. The demonstration alone counts for nothing.
  - It becomes binding only with the owner's answers, as a later amendment.
- **28 Nov 2026, about 23:49 UTC: the trend + ML forward run agreed: from 2 Nov, demo plus a 52-week verdict, pass bar as written.** The owner settled four points:
  - The start is Monday 2 Nov 2026.
  - A demo plus a 52-week verdict: the demonstration on or after 27 Jan 2027 has no verdict. One verdict follows on the first 52 forward weeks (decisions 2 Nov 2026 – 25 Oct 2027), scored once after the 1 Nov 2027 exit.
  - The pass bar as proposed above, with drawdown reported only.
  - Reuse of the top-movers forward files, and small public REST fetches.

  The download for the verdict is asked again before it runs. At that moment no market number of a day after 31 Oct 2026 had been read for this study. Recorded as amendment 1 in `trendml/forward/preregistration.toml`. It counts as one test toward the stop rule, finished in Nov 2027.
  - Correction, nothing changed: the amendment above says "about 23:50 UTC"; its commit (d8994c1) was at 23:44:39 UTC.
- **29 Nov 2026, about 13:10 UTC: crowded-funding backtest pre-registered (proposed), before any return conditional on a funding signal was computed on real data.** The owner picked it from the parked round-two ideas. The question: when perpetual funding is extreme, does fading the crowded side pay after costs? `crowd/preregistration.toml` fixes it:
  - **"Extreme":** at a funding settlement, the statistic is above the 95th percentile of its last 90 days and above zero (fade with a short), or below the 5th percentile and below zero (fade with a long).
  - **Variants (8, counted):**
    - six on the BTCUSDT perp, decided at each settlement: the settled rate held 24 h (B1); the 24 h funding sum held 24 h (B2) or 72 h (B3); the 7-day sum held 72 h (B4); B2 confirmed by open interest rising over the last 24 h (B5) or by the top-trader long/short ratio leaning the crowded way (B6);
    - two cross-sectional books on the top 50 liquid coins of the movers set (the trend + ML universe rule): each day at 00:00 UTC, short the 5 highest and long the 5 lowest 24 h (X1, held 24 h) or 7-day (X2, held 72 h) funding sums, only where the sign agrees.
  - **No lookahead:** Vision has settled rates only, and the rate settled at T is known only at T. B fills at the open of the 5m bar that starts at T + 5 min; metrics are read at the snapshot stamped T − 5 min, as in `lmap.extra`. X decides at 00:00 and fills at the 01:00 open.
  - **Costs:** 12 bp a round trip (0.05% taker fee plus 1 bp slippage per side), plus funding at each settlement inside the hold. Fixed notional: 10,000 USDT for B, 1,000 USDT per X position.
  - **Twins:** a random direction with the same exits, and the same direction entered after a random settlement (X: the same coin on a random day it was in the universe).
  - **Inference:** 99.375% intervals (5% over 8) from a 30-day moving-block bootstrap. Train (Dec 2020 – 2024) is for code checks; test (2025 – Oct 2026) is scored once and logged in `out/crowd_test_runs.jsonl`. ETH and SOL replicate B1–B6, not counted.
  - **Power, before any return on real data:** real train funding placed the trades and random walks gave the returns. The 24 h BTC variants (59–128 trades in a test-length window) detect about 100 bp per trade; the 72 h ones (40–51 trades) about 200 bp; the cross-section books (about 5,700 trades) between 25 and 50 bp.
  - **Pass bar, proposed:** the pattern study's seven checks (section 7) at 99.375%: net above zero, rule minus each twin above zero, both test years positive, train mean above zero, test drawdown under 20% of the variant's capital, and at least 30 test trades. Fail needs at least 30 trades and a mean at or below zero; anything else is inconclusive. It becomes binding only with the owner's yes, as a later amendment. Backtests don't count toward the stop rule.
  - **Disclosure:** the carry study read BTC funding levels for 2019–2026; the trend + ML study used 1-day and 7-day funding as model features, and its test results were seen; recent live funding readings were seen; other studies' 2025–26 results are known. No earlier study computed a return conditional on a funding extreme.
  - Correction, nothing changed: the amendment above says "about 13:10 UTC"; its commit (6c54a24) was at 13:07:13 UTC.
- **29 Nov 2026, about 13:18 UTC: section 12 added, the crowded-funding backtest; pass bar agreed as written.** The owner agreed to use this bar and score the 2025–Oct 2026 test period once. The question listed the 7 checks, the 99.375% intervals, the fail and inconclusive rules and the power check. The other option was to report the drawdown only. At that moment no test-period number existed. The train run (code checks) had finished at 13:08:58 UTC, and its numbers had not been read in the session or shown to the owner. Recorded as amendment 1 in `crowd/preregistration.toml` (`pass_bar_agreed = true`).
- **29 Nov 2026, 15:38 UTC: the owner stopped R1's S2 test and both carry trackers early.** Looking at the chart (R1 S2 on BTC, R5, Carry a and b), the owner asked to stop them and keep the data.
  - `lmap-paper` (R1) and `lmap-carry` were stopped and disabled on the VPS at 15:38:13 UTC. `lmap-record` and `lmap-movers-book.timer` keep running.
  - R1's S2 test is recorded with `lmap paper-stop` as **stopped**, not a result: 6 of 377 trades, −3.63 USDT after costs.
  - **Stop rule reached.** Like the S1 stops (see "Stop rule" under the 28 Nov S1 stop above), it counts as a finished test without a pass. With R1, R2 and R3 S1 and R5, that makes 5 in a row. Section 2's rule now says: go back to research instead of trying another version. The volatile-coin bot's forward run (section 13) was registered as the 5th test, so it would now be the 6th. It starts only if the owner amends the stop rule or runs it as an unscored demo.
  - **The owner's answer (about 15:45 UTC):** a demo on the chart, not scored. The other options were to change the stop rule and score it, or to keep it off. So the stop rule stands, and the bot's forward trades are shown on the chart labelled demo. They get no pass, fail or inconclusive verdict, and they count neither as a test nor toward the stop rule. A scored test can only come from new research, under a new registration.
  - Carry (a) and (b) end at day 1.7 of 60, at −15.45 and −15.69 USDT interim, mostly the entry fees. Carry has no 27 Jan verdict now. The carry history backtest (`carry/report.md`) stands as it is.
  - Not stopped: the top-movers forward test (section 10), the trend + ML forward run, and the recorder. R5 had already ended as a fail.

### 5. Day-trade backtest (Binance USD-M BTCUSDT perp, taker fills, 2020–2026)
Fixed in `daytrade/preregistration.toml` (commit 8637c87). It holds 4 rules taken from the literature, each held for minutes to hours and flat by 24:00 UTC: D1 first→last half-hour, D2 noise-area momentum, D3 fade a 2-sigma 4 h move, D4 Monday long. Costs are 12 bp per round trip (0.05% taker fee plus 1 bp slippage per side) plus funding, on a fixed 1x notional of 10,000 USDT. The train period, 1 Dec 2020 – 31 Dec 2024, is for code checks only. The test period, 1 Jan 2025 – 31 Oct 2026, is scored once and logged in `out/daytrade_test_runs.jsonl`. Each rule gets its own verdict. Intervals are 98.75%, a 5% error rate split over 4 rules, from a 7-day block bootstrap.
- **Pass, all five:**
  1. On test, the mean net per trade is above zero, and so is its interval.
  2. On test, the rule beats its no-skill twin (a random direction with the same exits; for D4, a long on another day of the same week), with that interval above zero too.
  3. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  4. The train mean net per trade is above zero.
  5. The test max drawdown stays under 20% of capital (2,000 USDT).
- **Fail:** a test mean net per trade at or below zero.
- **Inconclusive:** a positive test mean that misses any of 1–5.
- A pass here means the same as in the header: a historical test passed its pre-set bar. It is no advice to trade, and it says nothing about live fills, latency or future fee levels.

### 6. S1 history backtest (Binance USD-M BTCUSDT perp, 1m bars, taker fills, 2020–2026)
Fixed in `s1hist/preregistration.toml` (commit 781333b). It holds 6 versions of the live paper rule S1, which follows a burst of 1m taker net flow (z-score against the previous 30 bars):
- V0: a replication without the book condition;
- V1: |z| ≥ 4;
- V2: a 60 min hold with 0.6% / 0.4% exits;
- V3: ETH and SOL bursting the same way;
- V4: spot bursting the same way;
- V5: V1 and V2 together.

Costs are 12 bp per round trip plus funding, on a fixed 1x notional of 10,000 USDT. Entry is at the next 1m open, and exits come from 1m high/low with the stop counted first. The train period, 1 Dec 2020 – 31 Dec 2024, is for code checks only. The test period, 1 Jan 2025 – 31 Oct 2026, is scored once and logged in `out/s1hist_test_runs.jsonl`. Each version gets its own verdict. Intervals are 99.17%, a 5% error rate split over 6, from a 7-day block bootstrap.
- **Pass, all five:** the same five conditions as section 5, at 99.17%:
  1. The test net per trade is above zero, and so is its interval.
  2. The rule minus its random-direction twin (same exits) has an interval above zero.
  3. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  4. The train mean net is above zero.
  5. The test max drawdown stays under 20% of capital.
- **Fail:** at least 30 test trades and a test mean net per trade at or below zero.
- **Inconclusive:** fewer than 30 test trades, or a positive test mean that misses any of 1–5.
- A pass changes nothing live by itself. Going live would take a new `paper.py` version and a newly registered paper run with its own pass bar, decided by the owner.

### 7. Chart-pattern backtest (Binance USD-M BTCUSDT perp, 4h and daily bars, taker fills, 2020–2026)
Fixed in `patterns/preregistration.toml` (commit f39eb04). It holds 4 pattern families from Lo, Mamaysky and Wang (2000), each tested on 4h and on daily bars, so 8 tests:
- head-and-shoulders: short, or long on the inverse;
- double top or bottom: short on the top, long on the bottom;
- triangles: traded in the direction of the breakout;
- rectangles: traded in the direction of the breakout.

Detection is LMW's kernel method with a fixed 1.5-bar bandwidth. Each trade holds 20 bars, with costs of 12 bp per round trip plus funding, on a fixed 1x notional of 10,000 USDT. The train period, 1 Dec 2020 – 31 Dec 2024, is for code checks only. The test period, 1 Jan 2025 – 31 Oct 2026, is scored once and logged in `out/patterns_test_runs.jsonl`. Each test gets its own verdict. Intervals are 99.375%, a 5% error rate split over 8, from a 30-day block bootstrap.
- **Pass, all seven:**
  1. The test net per trade is above zero, and so is its interval.
  2. The rule minus its random-direction twin (same exits) has an interval above zero.
  3. The rule minus its random-timing twin (same direction and hold, a random entry bar in the same period) has an interval above zero.
  4. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  5. The train mean net is above zero.
  6. The test max drawdown stays under 20% of capital.
  7. The test period has at least 30 trades.
- **Fail:** at least 30 test trades and a test mean net per trade at or below zero.
- **Inconclusive:** anything else, including every test with fewer than 30 trades.
- ETH and SOL are a replication only. They can't turn a BTC fail or inconclusive into a pass.

### 8. Per-second S1 test (Binance USD-M BTCUSDT perp trades, 1–26 Nov 2026)
Fixed in `s1sec/preregistration.toml` (commit 0fa09c3; amendments 1 and 2). Live S1 is rebuilt second by second from Binance Vision's trade files: a 60 s taker-flow window checked every second against its previous 1,800 values, fills 250 ms after each decision, the 0.3% / 0.2% / 10 min exits, 12 bp per round trip plus funding, the 60 s cooldown and live's twin-blocking rule. Only the book condition is left out, because no book history exists. It is one test on 26 days no study had scored, with a fixed 1,000 USDT notional.
- **Pass, all three:**
  1. The net per trade is above zero, and so is its 95% interval.
  2. The rule minus live's random-direction twin has a 95% interval above zero.
  3. The loss from the running peak stays under 20% of capital (200 USDT).

  Intervals use live's bootstrap: moving blocks of 10 trades.
- **Fail:** at least 30 trades and a net per trade at or below zero, or check 3 breached.
- **Inconclusive:** fewer than 30 trades, or a positive mean that misses check 1 or 2.

### 9. Top-movers backtest (Binance USD-M USDT perpetuals, 1h bars, taker fills, 2020–2026)
Fixed in `movers/preregistration.toml` (commit 5c559dc; amendments 1 and 2). Each day at 00:00 UTC it ranks all eligible crypto USDT perpetuals by their 24 h change. There are 676 in Vision, the 161 delisted ones included. A coin is eligible with about 7 days of bars and at least 5M USDT of quote volume in the last 24 h. Then it trades the K biggest gainers and losers. There are 8 variants:
- Momentum (long gainers, short losers) and reversal (the opposite), each in four settings:
  - K = 5 held 24 h;
  - K = 5 held 24 h with a stop at 1 × the coin's 24 h realized volatility;
  - K = 5 held 72 h;
  - K = 2 held 24 h.

Each trade is 1,000 USDT. The taker fee is 0.05% per side. Slippage per side is 2 bp plus σ24 × √(1,000 / V7), where V7 is the coin's mean daily quote volume. Funding is the actual funding from Vision's files. The train period, 1 Dec 2020 – 31 Dec 2024, is for code checks only. The test period, 1 Jan 2025 – 31 Oct 2026, is scored once and logged in `out/movers_test_runs.jsonl`. Each variant gets its own verdict. Intervals are 99.375% (5% over 8), from a 7-day block bootstrap over decision days.
- **Pass, all five:**
  1. The test net per trade is above zero, and so is its interval.
  2. The variant minus its random-direction twin (same coin, entry, exit rule and costs) has an interval above zero.
  3. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  4. The train mean net is above zero.
  5. The test period has at least 30 trades.
- **Reported, not scored:** the test drawdown against 20% of the variant's capital (10,000, 30,000 or 4,000 USDT). The owner agreed to that.
- **Fail:** at least 30 test trades and a test mean net per trade at or below zero.
- **Inconclusive:** anything else.
- Not tested: one-sided books (gainers only, losers only), other decision times, filters on funding or volume surges.

### 10. Top-movers forward test (Binance USD-M USDT perpetuals, 1 Nov 2026 – 26 Jan 2027, paper)
Fixed in `movers/forward/preregistration.toml` (commit b956afd; amendment 1). Four rules run on data no study had scored, through the unchanged backtest engine (section 9's universe rule, eligibility, signal, fills, costs, funding and twin):
- REV_K5_24h_stop, MOM_K5_72h and REV_K2_24h, frozen from section 9;
- REV40_K5_24h, new: of the day's K5 gainers and losers, only coins with |r24| ≥ 40%, reversed, held 24 h, no stop. It is a hypothesis from section 9's test period.

The other five section 9 variants are reported without a verdict. Decision days run from 1 Nov 2026 to 25 Jan 2027 (23 Jan for the 72 h rule), with data to 26 Jan, scored once on or after 27 Jan 2027 and logged in `out/movers_forward_runs.jsonl`. Intervals are 98.75% (5% over 4), from a 7-day block bootstrap over decision days.
- **Pass, all four:**
  1. The forward net per trade is above zero, and so is its interval.
  2. The rule minus its random-direction twin has an interval above zero.
  3. Net is positive in the first half and in the second half of the rule's decision days, each on its own.
  4. There are at least 30 forward trades.
- **Reported, not scored:** drawdown against 20% of the rule's capital; the five other variants; the real cost of a 1,000 USDT order from the VPS book snapshot, if it runs.
- **Fail:** at least 30 forward trades and a forward mean net per trade at or below zero.
- **Inconclusive:** anything else.
- Power is low (MDE80 about 240 to 970 bp a trade), so fail or inconclusive is the likely verdict. More data after 26 Jan 2027 would be a separate registration on later days only.

### 11. Trend + ML backtest (Binance USD-M USDT perpetuals, weekly rebalance, taker fills, 2021–2026)
Fixed in `trendml/preregistration.toml` (commit 6c4e3b0; amendment 1). Each Monday at 00:00 UTC it takes the top 50 eligible coins by 28-day median quote volume. A coin needs at least 10M USDT a day and 91 days of history, and the 676 symbols include the delisted ones. Fills are at the 01:00 open and each book is held a week. A coin gets 1/50 of a 10,000 USDT book, scaled down to a 50% yearly volatility target, so gross exposure stays at or below 1x. Costs are 5 bp taker plus 1 bp slippage per side on traded notional, plus actual funding. A delisted or halted coin exits at its last close. There are 4 variants:
- TREND_LS and TREND_LF: the average of the 1, 4 and 12 week trend votes, long/short and long/flat;
- ML_LS and ML_LF: a numpy gradient-boosted tree model on 15 features. Its target is the next week's vol-scaled return after funding. It is refit each January on an expanding, purged window, and one of 4 settings is chosen on 2024. An ML variant counts only if its 2024 net beats the same-mode baseline (the gate); otherwise it is "not counted".

Train runs 1 Feb 2021 – 2023 and is used for fitting and code checks. Validation 2024 picks the ML setting and applies the gate. The test, 6 Jan 2025 – 19 Oct 2026 (94 weeks), is scored once and logged in `out/trendml_test_runs.jsonl`. Each variant gets its own verdict. Intervals are 98.75% (5% over 4), from a 4-week moving-block bootstrap of weekly net.
- **Pass, all seven:**
  1. The test net per week is above zero, and so is its interval.
  2. The rule minus its random-direction twin has an interval above zero.
  3. The rule minus its random-time twin (the same position at a random week of the period: the timing part) has an interval above zero.
  4. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  5. The mean net is above zero in train (ML: its 2022–23 walk-forward) and in 2024, each on its own.
  6. ML only: the gate passed, and the test mean beats the same-mode baseline's.
  7. At least 30 test weeks have a position.
- **Reported, not scored:** the test drawdown against 20% of capital (2,000 USDT). The owner agreed to that.
- **Fail:** at least 30 test weeks with a position and a test mean net per week at or below zero.
- **Inconclusive:** anything else.
- Power is low: 94 weeks detect an annualized Sharpe of about 2.5 with 80% probability, and a true Sharpe of 1 passes check 1 about 12% of the time.

### 12. Crowded-funding backtest (Binance USD-M BTCUSDT perp and the liquid USDT-perp cross-section, taker fills, 2020–2026)
Fixed in `crowd/preregistration.toml` (commit 6c54a24; amendment 1). It fades extreme funding: a short when the funding statistic is above the 95th percentile of its last 90 days and above zero, a long when it is below the 5th percentile and below zero. There are 8 variants:
- B1–B6 on the BTCUSDT perp, decided at each funding settlement T and filled at the open of the 5m bar that starts at T + 5 min: the settled rate held 24 h (B1); the 24 h funding sum held 24 h (B2) or 72 h (B3); the 7-day sum held 72 h (B4); B2 confirmed by open interest rising over 24 h (B5) or by the top-trader long/short ratio leaning the crowded way (B6). Metrics are read at the snapshot stamped T − 5 min. Each B variant has one position at a time with a fixed 10,000 USDT notional (1x).
- X1 and X2 on the top 50 liquid coins of the movers set (the trend + ML universe rule), decided at 00:00 UTC and filled at the 01:00 open: short the 5 highest and long the 5 lowest 24 h (X1, held 24 h) or 7-day (X2, held 72 h) funding sums, only where the sign agrees. Each position is 1,000 USDT, with 10,000 (X1) and 30,000 (X2) USDT of capital.

Costs are 12 bp per round trip (0.05% taker fee plus 1 bp slippage per side) plus funding at each settlement inside the hold. The train period, 1 Dec 2020 – 31 Dec 2024, is for code checks only. The test period, 1 Jan 2025 – 31 Oct 2026, is scored once and logged in `out/crowd_test_runs.jsonl`. Each variant gets its own verdict. Intervals are 99.375%, a 5% error rate split over 8, from a 30-day block bootstrap. ETH and SOL replicate B1–B6 and are not counted.
- **Pass, all seven:**
  1. On test, the mean net per trade is above zero, and so is its interval.
  2. The rule minus its random-direction twin (same exits) has an interval above zero.
  3. The rule minus its random-timing twin (same direction and hold after a random settlement; X: the same coin on a random day in the universe) has an interval above zero.
  4. Net is positive in 2025 and in Jan–Oct 2026, each on its own.
  5. The train mean net per trade is above zero.
  6. The test max drawdown stays under 20% of the variant's capital.
  7. At least 30 test trades.
- **Fail:** at least 30 test trades and a test mean net per trade at or below zero.
- **Inconclusive:** anything else.
- Power on random walks: the 24 h BTC variants detect about 100 bp per trade, the 72 h ones about 200 bp, the cross-section books about 25–50 bp. A pass would mean proposing a new paper registration to the owner, never starting one; backtests don't count toward the stop rule.

### 13. Volatile-coin learning bot (Binance USD-M USDT perpetuals, 1h decisions, taker fills; forward paper after the owner's yes)
Fixed in `volbot/preregistration.toml`, written 29 Nov 2026 about 14:15–14:45 UTC before any volbot number existed. It answers the owner's request for a model that learns to trade highly volatile coins and moments (candidate D of `research/all-trades-2026-11-29.md`, with exit E-b).
- **Rows.** Every hour, the liquid perps (at least 20M USDT a day over 7 days, about 30 days listed) that are among the day's 20 most volatile, or in a moment: the last 4 h at least twice as volatile as the coin's 7-day norm, or the last hour's volume at least 4 times its 7-day hourly mean.
- **Model.** The house numpy GBT (`lmap.trendml.gbt`) predicts the next 4 h return after funding, scaled by the coin's volatility, from 21 inputs known at the hour. It is refit on 1 Jan each year on an expanding, purged window, and one of 4 settings is chosen by its 2024 correlation.
- **Trades.** Long or short when the predicted move beats the round-trip cost (10 bp fee plus the movers slippage model), at most one position per coin. Two versions share the entries: D_hold exits after 4 h; E_bracket exits at +0.30% or −1.70% scaled by the coin's volatility relative to BTC, with the stop first on two-sided bars and gap fills at the bar open.
- **Gate, before any forward proposal, per version:** at least 30 trades in 2024, a 2024 mean net above zero, and a 2022–24 mean net minus the random-direction twin above zero. 2025–Oct 2026 is read once afterwards as "seen, not evidence" (the all-trades analysis made it seen).
- **Verdict: forward days only**, from the first day after the owner's explicit yes to 26 Jan 2027, computed after the fact from the movers forward collector's daily files. It is the 5th test toward the stop rule, one test for both versions. Intervals are 97.5% (5% over 2), from a 3-day block bootstrap.
  - **Pass, all five:** net above zero with its interval; version minus twin with its interval above zero; net positive in each half of the forward days; the gate passed; at least 30 trades.
  - **Fail:** at least 30 forward trades and a mean net at or below zero.
  - **Inconclusive:** anything else.
- **After a pass:** the four challenges, in this order: the identical version again on fresh data (`--confirms`); a blind second code read plus `local-review`; the robustness reads (costs, halves, coins, top-5 trades); no change after a pass. Only a confirmed pass counts as an edge.
- **Power** (a guess before data): the forward window detects only about 60–150 bp a trade, so fail or inconclusive is the likely verdict.
- **29 Nov 2026, about 15:50 UTC: the forward run is a demo, not scored.** After the stop rule was reached at 15:38 UTC, the owner chose a demo on the chart, not scored. volbot D_hold runs forward on the live chart from 30 Nov 2026, labelled "Demo, not scored". The "Verdict: forward days only" scoring above doesn't apply: there is no pass, fail or inconclusive, and it counts neither as a test nor toward the stop rule. Recorded as amendment 1 in `volbot/preregistration.toml`.

### 14. Funding carry across coins (Binance spot + USD-M perps, weekly, taker fills, 2020–2026)
Fixed in `fundcarry/preregistration.toml`, written 29 Nov 2026 about 16:40–17:10 UTC before any return of these rules existed. It answers the owner's question about funding rates with candidates A and B of `research/all-trades-2026-11-29.md` section 8. Every book is long spot and short the same coin's perp (1:1, isolated margin at 2x scored, 1x and 3x reported, a shared USDT reserve of 25% of spot notional, the carry study's top-up rule), and every number is on total capital after fees, slippage, funding and basis in and out.
- **A1:** BTC, ETH and SOL, reweighted each Monday 00:00 UTC by the funding settled in the 7 days before; a coin at or below zero is closed. Twins: equal weight across the three, and the carry study's BTC variant (a). 5m data on disk.
- **B1:** each Monday, of the top 50 perps by volume that have a Binance spot USDT pair, the 5 with the highest positive 7-day funding, equal notional. Spot 0.10% and perp 0.05% taker, the movers slippage model on both legs. Twins: 5 random eligible coins with the same hedge, and BTC. The spot 1h klines need a download, asked of the owner with its exact size first.
- **Periods:** train 2020–2024 (B from 2021). 2025–Oct 2026 was read in aggregate by the all-trades analysis, so it is read once, labelled "seen, not evidence". Every year of A's coins has also been seen through single-coin carry, so no backtest number here is evidence of an edge.
- **Gate, train, 2x:** A1 passes with a CAGR of at least 5% a year, at least 4 of 5 years positive, no liquidation, and A1 − BTC above zero with its 97.5% interval (8-week block bootstrap over weeks, 5% split over the 2 versions). B1 passes with a CAGR of at least 5%, its weekly mean and B1 − random twin above zero with their intervals, every train year positive, no liquidation, and a drawdown under 20%. Missing the 5% bar, a liquidation or (B) the drawdown is a fail; the rest is inconclusive.
- **Forward:** the stop rule is reached, so a forward run would be an unscored demo unless the owner amends the rule; the owner is asked after the train results.
- **After a pass:** the four challenges, in this order: the identical version on fresh data (`--confirms`); a blind second code read plus `local-review`; the robustness reads (costs, years, coins, top-5 share); no change after a pass.
- **29 Nov 2026, 17:45 UTC: time correction.** `fundcarry/preregistration.toml` was finished by 16:43:07 UTC (commit fa7f629), so "about 16:40–17:10" above overstates its end. No rule changed. Recorded as amendment a1.
- **29 Nov 2026, 17:45 UTC: B1's readings, before any B1 return.** Points the file leaves open are fixed as amendment a2: hourly instants valued at the bar's open (else the last close), the liquidation test on the hour just ended, the week's slippage estimate for every trade and the exit value, a "stop" as a missing bar in the hold's last hour, the RANDOM draw and its mean over seeds, and the drawdown check as the fall from peak over the 10,000 USDT capital. No rule changed.

### 14. volbot2: cheaper ways to trade the volbot D_hold signal (Binance USD-M USDT perpetuals, history 2020–2024, seen read 2025–Oct 2026)
Fixed in `volbot2/preregistration.toml`, written 29 Nov 2026 about 16:15–16:55 UTC before any volbot2 number existed, after the owner's yes. It asks whether volbot's D_hold signal, which beat its random-direction twin before costs on train but lost about 19 bp a trade to costs, can be traded cheaply enough to pay.
- **Six versions**, all on volbot's rows, inputs and chosen 4 h model (d3_t300), imported unchanged: `mkt_taker` (the hour's mean prediction traded on BTCUSDT and ETHUSDT, 4 h, taker); `mkt_maker` (the same signals with a post-only entry); `xs_strong` (the volatile coins, only when the predicted move is at least twice the round-trip cost); `xs_maker` (D_hold's own entries with a post-only entry); `xs_hold12` and `xs_hold24` (the model refit on the 12 h or 24 h target, held that long).
- **Maker entries:** a limit at the decision hour's open, filled only if that hour trades through it by at least one tick (a tick estimated from the past 30 days of prices); a missed signal is counted. Maker fee 0.02%, exits taker.
- **Train read only, no pass possible:** 2022–23 and 2024 with 99.17% intervals (5% over 6), a 7-day block bootstrap, the random-direction and timing twins. **Gate, per version:** at least 30 trades and a mean net above zero in 2022–23 and in 2024, each, and a 2022–24 mean version minus twin above zero. 2025–Oct 2026 is read once for all six, "seen, not evidence".
- **Forward:** the stop rule is reached, so a forward run of a gate-passing version is a chart demo unless the owner explicitly changes the stop rule to score it; the owner is asked after the train results and the answer is recorded as a dated amendment. A scored pass would need the house five checks and then the four challenges.


### 15. Funding-change long (Binance USD-M USDT perpetuals, small coins outside the top 50, 1h bars, taker fills, 2020–2026)
Fixed in `fundchg/preregistration.toml`, written 29 Nov 2026 about 17:20–18:10 UTC before any return at a signal time existed. It answers the owner's idea of opening and closing positions on funding-rate changes, with their chosen direction (funding drops, price jumps) and their belief that it works best on tiny coins. The direction is the owner's prior, not evidence.
- **Signal.** At a coin's funding settlement T: the settled rate scaled to 8 h falls by more than the 5% quantile of its own changes over the previous 90 days (at least 200), and is below zero after the fall. Long 1,000 USDT at the open of the first 1h bar after T.
- **Exits.** Flip: sell after the first later settlement at which funding stopped falling or turned up, at most 72 h. Fixed: 24 h.
- **Coins.** S: outside the top 50 by 7-day volume and at least 2M USDT a day (the movers panel, delisted coins included). T50 and BTC are contrasts.
- **Costs.** 0.05% taker a side, the movers slippage model on each coin's own volume and volatility, funding at every settlement in the hold (a long receives negative funding), gap fills at bar opens, a missing exit bar sells at the last close.
- **Four counted versions:** S_flip (primary), S_24h, T50_flip, BTC_flip. ETH and SOL replicate BTC_flip and aren't counted. At most 10 positions of 1,000 on 10,000 USDT (BTC: one on 1,000).
- **Periods.** Train 2020-11 to 2024 for code checks and the counts shown to the owner: 12,807 S_flip trades on 312 small coins, from funding and volume only. The test, 2025-01 to 2026-10, is scored once after the owner's yes, logged in `out/fundchg_test_runs.jsonl`. Funding levels and one model input of volbot were studied on that period before; changes as a trading rule were not.
- **Pass, all seven** (the crowd study's bar, 98.75% intervals from a 7-day block bootstrap): test net above zero with its interval; net minus the random-direction twin and net minus the random-timing twin (the same coin at random settlements) above zero with their intervals; net positive in 2025 and in Jan–Oct 2026; train net above zero; test drawdown under 20% of capital; at least 30 test trades. **Fail:** at least 30 test trades and a test net at or below zero. **Inconclusive:** anything else.
- **Power** (random-time returns): S_flip detects about 10 bp a trade on train, S_24h and T50_flip about 20, BTC_flip about 63.
- **Also reported, not scored:** the owner's base rate (how often a drop was followed by a +10/20/50% high within 24 h, against any settlement), and EVAA, FIGHT and ICNT around their 29 Nov pumps, labelled hand-picked, not evidence.
- **After a pass:** a proposal to the owner, never a start; the stop rule is reached, so a forward run is an unscored demo unless the owner amends it. Then the four challenges: the identical version on fresh data (`--confirms`), a blind code read plus `local-review`, the robustness reads, no change after a pass.
- **29 Nov 2026, 17:14 UTC: time correction.** `fundchg/preregistration.toml` was written about 16:58–17:11 UTC (commit 233a654 at 17:11:53 UTC), not 17:20–18:10 as stated above. No rule changed and no signal-time return existed. Recorded as amendment a1.

### 16. Pump prediction (Binance USD-M USDT perpetuals, 1h bars, daily picks at 00:00 UTC, taker fills, train 2022–2024, seen read 2025–Oct 2026)
Fixed in `pumps/preregistration.toml`, written 29 Nov 2026 from about 17:45 UTC before any model was fitted or any prediction scored. It answers the owner's question of why and when pumps happen and whether they can be predicted. Phase 1 (`pumps/anatomy.md`, descriptive, train only) chose the inputs, so nothing on train is evidence.
- **Label:** a close at least +50% above the last close within the next 24 h (also +30% and +100%, reported).
- **Model:** the house GBT on 23 phase-1 inputs (volatility, range, volume trend, returns, distance from the 30-day low and listing high, coin age, funding level and change, BTC and market breadth), one fixed setting, refit each 1 Jan on everything before (purged 24 h). M50 learns the +50% label, M30 the +30% label.
- **Picks:** each day at 00:00 UTC, the top 10, 20 or 50 eligible coins by score. Precision against the base rate, and the same lists from 24 h volatility alone as a contrast.
- **Four counted versions** (98.75% intervals): M50 and M30, top 10, long at the 00:00 open, held 24 h (H24) or sold after the first close at +30% (TP). Costs: 0.05% taker a side, the movers slippage model, funding, gap fills at bar opens. Twins: random direction and 20 random coins on the same day.
- **Gate on train (2022–24), all four:** top-10 precision above the base rate (lift interval above 1); net above zero in 2022, 2023 and 2024 each; net minus the random-coin twin above zero with its interval; 30+ trades a year.
- **Seen read:** 2025–Oct 2026 once for all versions, whatever the gate, labelled seen, not evidence.
- **No pass is possible here.** A gate pass with a positive seen read leads only to a proposal: the same version forward on data after 31 Oct 2026, an unscored demo unless the owner amends the stop rule, then the four challenges.
- **29 Nov 2026, 17:39 UTC (committed 17:39:07 UTC as 5c28f25): time correction.** `pumps/preregistration.toml` was written about 17:37–17:38 UTC and committed as 8d0b532 at 17:38:49 UTC, not from 17:45 as stated above. No rule changed; no model had been fitted. Recorded as amendment a1.

### 17. volbot3: D_hold with more Vision data (Binance USD-M USDT perpetuals, 1h decisions, taker fills, train 2023–2024, seen read 2025–Oct 2026)
Fixed in `volbot3/preregistration.toml`, written 29 Nov 2026 from about 18:15 UTC, after the owner's yes. No metrics, bookDepth or premium file of the volatile coins had been downloaded or opened, and no volbot3 input, signal or return existed. It asks whether open interest, long/short ratios, the premium index and order-book depth make volbot's D_hold pay after costs. It builds on D_hold itself, because no volbot2 version cleared its gate.
- **Four counted versions,** on volbot's rows, inputs, chosen setting d3_t300 (not chosen again), costs and 4 h hold, all on the same coverage (coin-hours with metrics, premium and bookDepth files): `base` (D_hold unchanged), `metrics` (10 more inputs: open interest changes and level, the top-trader and all-account long/short ratios, the premium index, BTC's open interest and premium), `book` (base's signals, skipped when the book on the trade side is thin), `all` (metrics's signals with the same skip).
- **Lags:** a metrics value at hour T is the snapshot stamped T − 5 min; premium bars closed by T; the book is the median of the snapshots stamped from T − 30 min to T − 1 min.
- **Thin book:** the trade side's depth within 1% or within 2% is under half its median over the previous 24 h.
- **Train read only, no pass possible:** 2023 and 2024 (bookDepth starts on 1 Jan 2023), 98.75% intervals (5% over 4), a 7-day block bootstrap, the random-direction and timing twins. **Gate, per version:** at least 30 trades and a mean net above zero in 2023 and in 2024, each, and a 2023–24 mean version minus twin above zero. MDE80 is about 16 bp in 2023, 19 bp in 2024 and 12 bp pooled. 2025–Oct 2026 is read once for all four, "seen, not evidence".
- **Forward:** the stop rule is reached, so a forward run of a gate-passing version is a chart demo unless the owner explicitly changes the stop rule to score it; the answer is recorded as a dated amendment. A scored pass would need the house five checks and then the four challenges.

### 18. Dumps and the pump/dump watchlist (Binance USD-M USDT perpetuals, 1h bars, train 2022–2024, seen read 2025–Oct 2026)
Fixed in `pumps/watchlist.toml`, written 29 Nov 2026 from 18:19 UTC before any dump was counted, any dump model fitted, or any recall or false-alarm count computed. It answers the owner's added question of whether large pumps and dumps can be spotted beforehand.
- **Dumps, descriptive, train only:** the first close at −30% (primary), −50% or −70% under the close 24 h before, with the pump anatomy's controls and tables. Each −30% dump is put in one class: market-wide, after a pump (a +30% day in the week before), fresh from quiet trading, or other. Crowded longs come from funding alone (top decile of the 7-day mean); open interest isn't on disk, so "OI jump" isn't tested.
- **Watchlist, the main output:** pump models M50 and M30 unchanged, two dump models D30 and D50 built the same way, scored every hour. Daily top 10 and 20 at 00:00 UTC: hits, false alarms, recall of all events, lift over the base rate, against a 24 h volatility ranking. Hourly: the share of pump and dump events whose coin was on the list before the move began, or only during it. A calibration table checks the chances.
- **Short books, counted, family of 2 (97.5% intervals):** short the D30 or D50 top 10 at 00:00 for 24 h, with the pump study's costs, twins and gate G1–G4 on 2022–24.
- **Seen read:** 2025–Oct 2026 once, logged at its start, labelled seen, not evidence. No pass is possible here; a gate pass leads only to a proposal, and a forward run is an unscored demo unless the owner amends the stop rule.

### 19. Slow trend on BTC and ETH (Binance spot, long or cash, weekly, train 2018–2024, seen read 2025–Oct 2026, forward from 30 Nov 2026)
Fixed in `slowtrend/preregistration.toml`, written 29 Nov 2026 from about 19:15 UTC, before any return of these rules was computed and before the 2017–2020 spot files were downloaded. It follows the owner's yes to a slow, cheap design whose goal is lower than the other studies': beat cash after costs, with much smaller drops than holding. The owner was told it probably earns less than holding in strong bull years and can't be proven by 27 Jan 2027.
- **Book:** 10,000 USDT, compounding, half for BTC and half for ETH each week. Long spot or USDT cash: no leverage, no shorts. Each Monday 00:00 UTC it decides from daily closes up to Sunday and fills at the 01:00 open. A coin is traded only if its share of NAV changes by at least 10%, but an exit to cash always executes. Costs are 0.10% fee plus 2 bp slippage (unmeasured) a side. Cash earns 0%.
- **Four variants, Bonferroni over 4 (98.75% intervals):**
  - V1, the primary: the average of three votes (close above its 50-, 100- and 200-day average), sized so each coin aims at 40% a year of volatility, capped at fully invested;
  - V2: V1 without the sizing;
  - V3: the 200-day average alone;
  - V4: long when the close is above its level 182 days ago.
- **Benchmarks:** cash; HOLD (50/50 bought once and held); TWIN_TIME (the rule's own signal series placed at random weeks by a circular shift, traded by the same rules, mean of 1,000 draws), which removes the drift so rule − twin is the timing; TWIN_SIGNAL (weekly coin flips with the same sizing, reported).
- **Periods:** train from the first Monday with 200 days of history (about 5 Mar 2018) to 2024, 356 weeks, scored once after the owner's yes to the bar. 2025–Oct 2026 is read once if the owner wants it, labelled "seen, not evidence".
- **Pass bar, proposed, per variant, on train, net of costs:**
  1. CAGR above zero, and the 98.75% interval of the mean weekly log return above zero.
  2. Max drawdown (hourly marks) at most half of HOLD's.
  3. CAGR per unit of max drawdown at least HOLD's.
  4. Rule minus TWIN_TIME above zero with its 98.75% interval (13-week block bootstrap).
  - **Fail:** CAGR at or below zero, or check 2 or 3 missed.
  - **Inconclusive:** anything else.
  - It becomes binding only with the owner's yes, as a dated amendment.
- **Power:** 356 weeks detect an annualized Sharpe of about 1.3 with 80% probability. Check 4 needs the timing alone to be that strong, so it's the check most likely to miss.
- **Not clean evidence, said plainly:** the rules are textbook, and the analyst knows the 2018–2024 path of BTC and ETH and that the 200-day rule is widely reported to have cut drawdowns then. A train pass says how textbook rules did on a known history. Only the forward run is clean.
- **Forward, proposed (`slowtrend/forward/preregistration.toml`, same commit):** V1 exactly as registered, from Monday 30 Nov 2026, whatever the train ranking, scored on the PC after the fact from Vision spot files. No live process and no VPS. A demo of the first 8 weeks comes on or after 27 Jan 2027, marked "not a verdict". The verdict is given once, on the first 52 weeks (decisions to 22 Nov 2027), with the same four checks at 95%. It is one scored test toward the stop rule, from new research under a new registration. It starts only with the owner's yes.
- **After a pass:** the four challenges: V1's forward run as the identical version on fresh data; a blind code read plus `local-review`; the robustness reads (costs ×2, each year, each coin, the other weekdays, the best-5-weeks share); no change after a pass.
- **29 Nov 2026, about 19:29 UTC: the owner's yes, before any slowtrend return.** The owner agreed to the 3.2 MB download; to the pass bar above as written, which is now binding; to one seen read; and to registering V1's forward run from 30 Nov 2026. The forward run uses the same four checks at 95%. Its verdict comes after 52 weeks and counts as one test toward the stop rule. Recorded as amendment 1 in both slowtrend pre-registrations.

### 20. Risk brake on BTC and ETH (Binance spot, long or cash, daily, train about Sep 2021–2024, seen read 2025–Oct 2026, forward from 7 Dec 2026)
Fixed in `riskbrake/preregistration.toml` and `riskbrake/forward/preregistration.toml`, written 3 Dec 2026 at about 18:10 UTC. At that moment no riskbrake code existed, no file of the signal datasets had been opened (only file names and sizes were listed), and no reading, rank, level or return had been computed. It follows the owner's wish to use the unused data as fully as possible (3 Dec 2026): the datasets no bot reads get one pre-written test at a slow horizon. The goal is smaller drops than holding at a fair return.
- **Book:** 10,000 USDT, compounding, Binance spot BTC and ETH, half each. Long or USDT cash: no shorts, no hedge, no leverage. One brake level for the whole book: full, half or cash. It decides every day at 00:00 UTC from data stamped before then and fills at the 01:00 open. Costs are the spot fee of 0.10% a side plus the measured half-spread and depth walk of `lmap.costs.book.cost()`. The perpetual's book stands in for spot, and the 2 bp floor applies where nothing is measured (every fill before 2023).
- **Readings:** eight, each over the last 7 days and ranked against its own last 365 days, in five families, one per dataset:
  - candles: volatility from 1m bars;
  - futures stats: open interest, the all-account long/short ratio, taker selling;
  - order book: thin depth within 1%;
  - premium: the perpetual rich to its index;
  - spot against futures: the mark price away from spot, spot away from the index.
- **Brake:** the score is the mean of the family ranks. Above its own 80th percentile of the last 365 days the book is at half; above the 95th it is in cash. The applied level is the lowest of the last 7 days, so the full holding returns after 7 calm days. Every reading can only cut the holding.
- **Three versions, Bonferroni over 3 (98.33% intervals):**
  - VOL, the yardstick: volatility alone;
  - ALL: all five families with equal votes;
  - EARNED: volatility plus each family that earned its place. Each 1 Jan, on data before that day only, the family's two-family brake must show a smaller max drawdown and at least VOL's total return in both halves of its history, which must be at least 730 days.
- **Loss limits:** at most half the book per coin, with a 10% drift band. A coin whose last close is 25% or more under its average fill price is sold and stays out 7 days. Each coin makes half of the brake's trades by construction. The report gives the shares of the 5 best and 5 worst brake episodes and weeks, and the bigger coin's share.
- **Benchmarks:** cash; HOLD (50/50 bought once and held); TWIN (the version's own level series shifted to random days, traded by the same rules, mean of 1,000 draws); ALWAYS_IN (the book with the level fixed at full); VOL for the other two; slow trend V1 over the same weeks, computed read-only.
- **Periods:** history is not evidence, because BTC and ETH through Oct 2026 were already scored at this horizon by section 19. Train, from the first Monday VOL has a level (about Sep 2021) to 2024, is for code checks. 2025–Oct 2026 is read once, labelled "seen, not evidence". The four checks are shown on both as a read.
- **Verdict, forward weeks only:** all three versions run from Monday 7 Dec 2026, whatever train and seen show, scored on the PC after the fact from Vision files. A 7-week demo comes on or after 27 Jan 2027, marked "not a verdict". The verdict is given once, on the first 52 weeks (Monday decisions to 29 Nov 2027), on or after 7 Dec 2027. It is one scored test toward the stop rule, three versions together, from new research under a new registration.
- **Pass, all four, per version, net of costs:**
  1. CAGR above zero, and the 98.33% interval of the mean weekly log return above zero.
  2. Max drawdown (hourly marks) at most three quarters of HOLD's.
  3. CAGR per unit of max drawdown at least HOLD's.
  4. Version minus TWIN above zero with its 98.33% interval (4-week block bootstrap).
  - **Fail:** CAGR at or below zero, or check 2 or 3 missed.
  - **Inconclusive:** anything else.
- **Why three quarters in check 2,** against section 19's half: this book holds its full size most of the time, where slow trend was 35% invested on average. A random brake with the same time off is expected near 0.8 to 0.95 of HOLD's drop (a guess, before data).
- **Extra data:** ALL and EARNED are each judged against VOL on the same weeks. "Helped" needs a smaller max drawdown, a CAGR per drawdown at least VOL's, and the 97.5% interval of the weekly return difference above zero. A drawdown that isn't smaller, or a lower CAGR per drawdown, is "no sign". Anything else is "can't tell".
- **Power:** 52 weeks detect an annualized Sharpe of about 3.2 with 80% probability; a true Sharpe of 1 passes check 1 about 8 times in 100. The likely verdicts are inconclusive, or fail if BTC and ETH fall over the year: a long-or-cash book loses money in a falling year whatever its timing.
- **After a pass:** the four challenges: a second forward year of the identical version under a new registration; a blind code read plus `local-review`; the robustness reads; no change after a pass. If a version meets all four checks on both train and seen, the work stops for a blind read before the forward run is built.
- **3 Dec 2026, about 18:12 UTC: the owner's yes, before any reading was computed.** The rules were shown in plain words, and the owner agreed to register them as written. Three choices were named as open to change and accepted as written: spot and not the perpetual; a losing forward year is a fail even if it fell less than holding; three quarters in check 2. So the bar above is binding, the seen read is run once, and the forward run is registered. Its data downloads are asked separately with their sizes. Recorded as amendment 1 in both riskbrake pre-registrations.

### 21. bookfilter: the order book as a filter on volbot D_hold (Binance USD-M USDT perpetuals, 50 coins, 1h decisions, taker fills, forward from 1 Jan 2027)
Fixed in `bookfilter/preregistration.toml` (a2e967d), written on 4 Dec 2026 from the plan `research/bookfilter-plan-2026-12-04.md` (311d109). At that moment no bookfilter code existed and no recorder value had been read for it. It follows the conclusion of `research/self-learning-bot-2026-12-04.md` that new information matters more than a new learner: the VPS recorders' `depth20@500ms` book is information volbot's model never had.
- **Trades:** volbot D_hold's frozen rule from the PC's daily recompute (`lmap.volbot forward-update`) only, on the 50 coins of `live_multi.toml` `[coins] book` plus BTCUSDT, fixed as of 29 Nov 2026. It continues past the end of volbot's demo on 26 Jan 2027.
- **Timing and measure:** entry at the first aggTrade at or after T + 15 min, exit at the first at or after T + 4 h. The book is read in [T + 14 min, T + 15 min) by exchange time E. The lean is (bid − ask) / (bid + ask) notional within ±10 bp of mid, averaged over the window's snapshots. A trade "agrees" when the lean's sign matches its direction. Exclusions are counted.
- **Q1, a measurement (one ledger try, not counted toward the stop rule):** agree minus disagree in market-adjusted gross bp, with day fixed effects and a 97.5% interval from a two-way (days × coins) bootstrap.
- **Q2, a test (one ledger try, counted toward the stop rule):** agree-only trades, net after the per-coin measured costs at the 1.7x signal-time spread stress. It runs on a 10,000 USDT paper account with at most 10 positions of 1,000 USDT, a 15% stop per trade and at most 550 counted trades per coin.
  - **Pass, all six:** at least 30 trades; the net's 97.5% interval above zero; net above the random-direction copy; net above the 97.5th percentile of random same-size subsets of the covered trades; both halves of the window above zero; max drawdown smaller than buy-and-hold of the 50 coins.
  - **Fail:** the net's 97.5% interval below zero, or a 2,000 USDT drop from the account's peak.
  - **Inconclusive:** anything else.
- **Window:** 26 weeks from day one, 1 Jan 2027 (amendment a1 says when it moves). An interim read on 27 Jan 2027 is labelled "no power" and changes nothing.
- **Power:** about 25 bp at best over 26 weeks, scaled by days from volbot's 2024 numbers. For Q2's subset and Q1's difference it may be several times that.
- **After a pass:** the four challenges: the identical version on fresh days (`--confirms`); a blind code read plus `local-review`; the robustness reads; no change after a pass.
- **4 Dec 2026, relayed at about 22:20 UTC: the owner's yes, after the stop rule was reached.** The owner agreed to register bookfilter as written. The question came after a summary: day one not before 1 Jan 2027, the power caveat, and the points the plan left open as the pre-registration fills them. With this yes, Q2 is a scored test counted toward section 2's stop rule, and Q1 is a measurement and one ledger try. The yes covers registration only: the VPS summary job's build and its deploy each need their own yes. Recorded as amendment a1 in `bookfilter/preregistration.toml`.

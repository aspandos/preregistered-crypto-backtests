# Funding drops, price jumps? A long on small coins after a sharp funding drop (fundchg)

Status, 29 Nov 2026: **closed. Test scored once, at 18:39 UTC: the owner's idea fails.** The owner said yes to scoring the test period after seeing the train counts, about 18:40 UTC. The run is logged in `out/fundchg_test_runs.jsonl`, with results in `fundchg/results_test.json` and 6 entries in `research/ledger.toml`. Pre-registration: `fundchg/preregistration.toml` (commit 233a654, 17:11 UTC, before any return at a signal time; amendment a1 corrects only its time window), CRITERIA.md section 15. Code: `src/lmap/fundchg/` (commit 2f7a0f7, 14 synthetic tests). Train results: `fundchg/results_train.json`; tables below are printed by `python -I -X utf8 -m lmap.fundchg.report`.

Paper research only. No account, no keys, no orders, and nothing here is advice to buy or trade anything. Data: Binance Vision, CC BY-NC-SA 4.0.

## The question

The owner wanted to open and close positions on funding-rate changes and chose the direction "funding drops, price jumps": when funding turns sharply negative because shorts pile in, the price squeezes up, so go long. They believed it works very well on tiny coins. That direction is the owner's prior and was fixed before any data was read.

The rule, in plain words:
- **Signal:** at one of a coin's funding settlements, the rate (scaled to 8 h, so 1 h and 4 h coins compare) falls further than 95% of that coin's own changes over the last 90 days did, and it is below zero after the fall.
- **Trade:** buy 1,000 USDT at the open of the next full hour.
- **Exit:** sell an hour after the first later settlement at which funding stopped falling or turned up (`flip`), at most 72 h; or after a fixed 24 h.
- **Coins:** "small" means outside the top 50 by 7-day volume and trading at least 2M USDT a day. Delisted coins are included.
- **Costs:** 0.05% fee per side, slippage that grows with the coin's volatility and shrinks with its volume (5.5 bp per side for the median trade), funding received or paid at every settlement in the hold.

## Verdict on the test period (2025-01 to 2026-10, scored once): fail

| Small coins | Period | Trades | Before costs | Costs (fees + slippage) | Funding received | After costs (98.75% interval) | Verdict |
|---|---|---|---|---|---|---|---|
| S_flip (primary) | train 2020-11 to 2024 | 12,855 | +9.0 bp | −22.0 bp | +4.3 bp | −8.8 bp (−25.1, +7.1) | |
| S_flip (primary) | **test 2025 to Oct 2026** | 22,353 | **−12.1 bp** | −29.1 bp | +11.6 bp | **−29.6 bp (−41.0, −18.3)** | **fail** |
| S_24h | train | 7,508 | +6.0 bp | −22.1 bp | +10.3 bp | −5.8 bp (−43.1, +31.3) | |
| S_24h | **test** | 6,561 | **−60.0 bp** | −31.4 bp | +54.9 bp | **−36.4 bp (−84.6, +14.3)** | **fail** |

- **The primary rule fails.** On the test period it lost before costs as well as after: −12.1 bp a trade on price. Its whole interval is below zero. It is no better than a coin flip (−0.5 bp, interval −12.0 to +11.0), nor than the same coins bought at random settlements (−0.4 bp, −11.4 to +10.7).
- **It could not have passed anyway.** Check 5 of the pre-registered bar needs a train mean above zero, and S_flip and S_24h had already missed it on train.
- **On test, S_24h lost 60 bp a trade on price**, and the funding received (+54.9 bp) didn't make up for it.
- **The contrasts:** T50_flip (top 50) fails at −19.6 bp (−39.2, +1.4). BTC_flip is inconclusive at +0.4 bp over 57 trades. Of the replications, ETH_flip fails at −42.5 bp and SOL_flip is inconclusive at +1.5 bp.
- **Each year on its own:** S_flip lost −34.7 bp a trade in 2025 and −24.1 bp in Jan–Oct 2026.
- **The base rate repeats train's pattern.** After a sharp drop, a +20% high within 24 h came 5.1% of the time, against 3.3% after any settlement. A −20% low came 2.3% of the time, against 1.5%. The price was higher 24 h later less often than after any settlement (45.1% against 46.4%). So the drops mark coins about to move a lot in either direction, and the long side doesn't pay.

The test tables and the test base rate are at the end, after the train tables.

## Answer on train (2020-11 to 2024): no

| Small coins, train | Trades | Before costs | Costs (fees + slippage) | Funding received | After costs (98.75% interval) |
|---|---|---|---|---|---|
| S_flip (primary) | 12,855 | +9.0 bp | −22.0 bp | +4.3 bp | **−8.8 bp** (−25.1, +7.1) |
| S_24h | 7,508 | +6.0 bp | −22.1 bp | +10.3 bp | **−5.8 bp** (−43.1, +31.3) |

- **Before costs, the long earned about +9 bp a trade on small coins**, plus about 4 bp of funding. A coin flip with the same entries and exits pays the same costs and earns neither, so it comes out 13.3 bp worse. That gap's interval includes zero (−3.2, +29.1), so the drop may not pick the direction any better than chance. Against the same coin bought at random settlements, the gap is +6.9 bp (−9.8, +23.0).
- **About 22 bp of costs a round trip take that and more.** Funding received while long gives back 4 bp. The book lost 11,305 USDT over 12,855 trades, which is more than its 10,000 USDT of capital. Its worst month was August 2024, at −4,417 USDT; 23 of its 48 months were positive.
- **The primary rule can't pass any more**, whatever the test shows. Check 5 of the pre-registered bar needs a train mean above zero.
- **The top 50 and BTC are a little above zero**: T50_flip +1.8 bp, BTC_flip +3.0 bp. Both intervals are wide, and they are contrasts, not the owner's idea. ETH and SOL replicate BTC_flip at −48.5 and −53.1 bp.

### The base rate the owner asked for

How often a sharp negative-funding drop on a small coin was followed by a jump, against how often the same coins jumped after any settlement. The jump is measured on bar highs, which no order is sure to sell at. So this counts moves that happened, not money a rule makes.

| Small coins (S), 2020-11-01 to 2024-12-31 | After a sharp funding drop (18,617) | After any settlement (643,253) |
|---|---|---|
| High at least +10% within 24 h | 11.3% | 9.9% |
| High at least +20% | 2.6% | 1.9% |
| High at least +50% | 0.3% | 0.2% |
| Low at least −10% within 24 h | 9.9% | 8.9% |
| Low at least −20% | 2.1% | 1.6% |
| Price higher 24 h later | 51.1% | 49.6% |
| Median 24 h change | +0.13% | -0.02% |
| Settlements followed by a +20% high that were signals | | 4.1% of 12,005 |

- After a drop, a +20% high within 24 h came 2.6% of the time, against 1.9% after any settlement. So drops come before a jump a little more often than average.
- **Dumps also come more often:** a −20% low within 24 h followed 2.1% of drops, against 1.6% of all settlements. The drop marks coins about to move a lot in either direction, not coins about to go up.
- Of all 12,005 settlements followed by a +20% high within 24 h, 4.1% were signals. This counts settlements, so one jump is counted at every settlement in the 24 h before it (the tests show 3 per jump on 8 h coins). Either way, most jumps came with no sharp funding drop before them.

## The owner's examples: EVAA, FIGHT and ICNT (hand-picked by the owner, not evidence)

From `fundchg/examples.json` (`python -I -X utf8 -m lmap.fundchg.examples`), written after the pre-registration commit. It uses only data already on disk: 1h bars through 27 Nov 2026 from the movers forward collector, funding through 28 Nov 20:00 UTC for EVAA and ICNT, and through 31 Oct for FIGHT. **The pump window itself (28 Nov about 16:36 to 29 Nov 16:36 UTC, from the owner's screenshots) has no 1h bars on disk yet**, so whether the price jumped after a funding drop inside that window can't be checked here.

| Coin | 7-day volume on 28 Nov 00:00 | Counts as "small" here? | Funding before the pump | Signals in November | The rule's November trades |
|---|---|---|---|---|---|
| EVAAUSDT | rank 7 of 515, 391M USDT a day | no: a top-10 coin by volume | Positive at 167 of 168 November settlements (4 h interval), up to +0.091%; one dip to −0.014% on 27 Nov 16:00, too small for its own history; rising during 28 Nov from +0.005% to +0.058% by 20:00 | none | none |
| FIGHTUSDT | rank 424, 1.2M USDT a day | no: under the 2M floor | no November funding on disk (the screenshot showed +0.0365%) | can't tell | none |
| ICNTUSDT | rank 82, 20.4M USDT a day | yes | Negative at 11 of 168 November settlements (down to −0.212%), then flat at +0.005% from 26 Nov 12:00 through 28 Nov 20:00 | 9 (3–23 Nov), none after 23 Nov | 5 as a small coin: −2.0%, −0.6%, −1.1%, −0.7%, −8.2% after costs; 4 more while it was in the top 50: +2.1%, −5.4%, −3.3%, +0.3%. All held 4 h |

- **EVAA's November run went the other way from the owner's idea.** It climbed from 1.05 (11 Nov) to 6.46 (21 Nov) while funding stayed positive: longs paid shorts the whole way up. It then fell back to 1.35 by 27 Nov. On 28 Nov, the start of the new pump, funding rose; it didn't drop.
- **ICNT's multi-week run** (0.175 on 1 Nov, 0.425 on 19 Nov) had sharp negative-funding drops on the way. The rule bought after 9 of them and lost on 7, because each hold ended at the next 4 h settlement and the price swung both ways within those 4 hours. Its last signal was on 23 Nov; nothing fired before the 29 Nov pump.
- **FIGHT** traded near 0.003 through 27 Nov at about 1.2M USDT a day, under the floor. A coin that small would only enter with a lower floor, where the movers slippage model already charges much more.
- In short: through 28 Nov 20:00 UTC, neither EVAA nor ICNT had a sharp funding drop that this rule could have bought before its pump. FIGHT can't be told. The 29 Nov settlements, inside the pump window, are not on disk; ICNT's screenshot shows its funding at −0.0065% by then. In the screenshots, two of the three pumped with positive funding. Once the 28–29 Nov 1h bars and the missing funding are on disk, this section can be finished. The 1h bars arrive with the forward collector's next daily Vision fetch, and FIGHT's November funding with Vision's monthly file in early December. A public Binance REST read of about 50 KB would get both now, but it needs the owner's yes.

## Things the numbers don't show by themselves

- **The power check was too optimistic.** Before the data, random-time returns suggested S_flip could detect about 10 bp a trade. Its real interval is twice as wide (MDE80 21.6 bp), because signals cluster. When funding drops, it drops on many coins at the same settlement, so their trades move together.
- **The flip exit almost always fires at the next settlement**: median hold 8 h, no trade reached 72 h. After a sharp drop, funding rises back at the next settlement nearly every time. So "exit when funding stops falling" means "hold one funding period".
- **Without the 10-position cap, S_24h made +16.6 bp a trade on train.** That is a reported sensitivity, never scored. The extra trades are the ones skipped when many coins' funding dropped at the same settlement, so they are the market-wide events, which the block bootstrap treats as one bunch. This was not looked at further, and changing the cap now would be a new version fitted on train.
- **Entering at the settlement hour itself** instead of an hour later changes little (−9.1 against −8.8 bp), so the first hour holds no squeeze the rule misses.
- **Twice the slippage** gives −20.8 bp; **no slippage at all** gives +3.2 bp. The result depends on costs; on train, no cost level that small coins can really be traded at makes it pay.

## Tables (train)

Net a trade in bp of 1,000 USDT notional after fees, slippage and funding; intervals are 98.75% (5% split over the 4 counted versions), from a 7-day block bootstrap. "Coin flip" is the mean of a long and a short with the same entries and exits; "random time" is the same coin and hold after 20 random settlements at which it was in the version's coins.

| Version | Trades | Coins | Net a trade, bp (98.75% interval) | Before costs | Fees | Slippage | Funding | Net − coin flip (interval) | Net − random time (interval) | MDE80 | Win rate (break-even) | Max drawdown |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S_flip (primary): small coins, flip exit | 12,855 | 311 | -8.8 (-25.1, +7.1) | +9.0 | -10.0 | -12.0 | +4.3 | +13.3 (-3.2, +29.1) | +6.9 (-9.8, +23.0) | 21.6 | 45.5% (47.3%) | 162% of 10,000 |
| S_24h: small coins, 24 h | 7,508 | 300 | -5.8 (-43.1, +31.3) | +6.0 | -10.0 | -12.1 | +10.3 | +16.2 (-21.0, +53.5) | +1.6 (-35.1, +38.6) | 48.8 | 45.7% (46.4%) | 123% of 10,000 |
| T50_flip: top 50, flip exit | 6,567 | 243 | +1.8 (-25.1, +27.7) | +9.5 | -10.0 | -7.5 | +9.7 | +19.2 (-7.6, +45.2) | +15.3 (-11.8, +41.0) | 35.1 | 46.1% (45.8%) | 71% of 10,000 |
| BTC_flip | 87 | 1 | +3.0 (-58.5, +62.6) | +16.9 | -10.0 | -4.2 | +0.4 | +17.2 (-44.4, +76.8) | +5.2 (-60.2, +67.8) | 79.4 | 37.9% (36.8%) | 20% of 1,000 |
| ETH_flip (replication) | 85 | 1 | -48.5 (-160.6, +45.6) | -35.4 | -10.0 | -4.3 | +1.2 | -34.2 (-146.4, +59.9) | -43.7 (-161.6, +54.8) | 135.7 | 47.1% (58.0%) | 54% of 1,000 |
| SOL_flip (replication) | 124 | 1 | -53.1 (-183.8, +65.0) | -49.5 | -10.0 | -5.4 | +11.8 | -37.8 (-168.3, +80.4) | -50.9 (-182.5, +68.0) | 166.7 | 47.6% (55.9%) | 107% of 1,000 |

| Version | Signals in its coins | Skipped: coin already held | Skipped: no free slot | Trades | Median hold | Exit: flip / max hold / gap |
|---|---|---|---|---|---|---|
| S_flip | 18,569 | 969 | 4,745 | 12,855 | 8 h | 100% / 0% / 0.0% |
| S_24h | 18,617 | 1,689 | 9,420 | 7,508 | 24 h | 0% / 100% / 0.1% |
| T50_flip | 7,820 | 598 | 655 | 6,567 | 8 h | 100% / 0% / 0.0% |
| BTC_flip | 90 | 3 | 0 | 87 | 8 h | 100% / 0% / 0.0% |
| ETH_flip | 87 | 2 | 0 | 85 | 8 h | 100% / 0% / 0.0% |
| SOL_flip | 136 | 12 | 0 | 124 | 8 h | 100% / 0% / 0.0% |

Small coins in the universe on an average day: 60.5 in 2021, 85.6 in 2022, 131.9 in 2023, 219.6 in 2024 (pre-registration [counts_before]).

Net a trade by year, bp (trades):

| Version | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|
| S_flip | -8.4 (502) | -1.1 (3,655) | -15.5 (3,446) | -9.8 (5,252) |
| S_24h | +109.5 (463) | -19.4 (2,476) | -6.8 (2,165) | -13.2 (2,404) |
| T50_flip | +63.0 (389) | +0.9 (2,565) | +19.2 (1,931) | -31.1 (1,682) |
| BTC_flip | -206.1 (4) | +47.2 (39) | -15.3 (24) | -19.2 (20) |
| ETH_flip | -613.9 (3) | -58.0 (50) | +19.1 (23) | +20.0 (9) |
| SOL_flip | -745.4 (3) | -95.8 (65) | +26.2 (33) | +43.9 (23) |

By the coin's 7-day volume (terciles of the version's own trades), net / before costs in bp (trades):

| Version | low | mid | high |
|---|---|---|---|
| S_flip | -14.2 / +7.1 (4,285) | +2.9 / +20.4 (4,285) | -15.0 / -0.6 (4,285) |
| S_24h | -7.0 / +10.7 (2,503) | +4.4 / +15.5 (2,502) | -14.9 / -8.3 (2,503) |
| T50_flip | -9.0 / +2.5 (2,189) | +10.5 / +20.4 (2,189) | +3.8 / +5.7 (2,189) |

By the coin's funding interval at the signal (no 1 h coin had a signal on train), net / before costs:

| Version | 4 h | 8 h |
|---|---|---|
| S_flip | -13.5 / +4.8 (2,626) | -7.6 / +10.0 (10,229) |
| S_24h | -26.3 / -20.6 (1,097) | -2.3 / +10.5 (6,411) |
| T50_flip | -30.6 / -28.0 (904) | +6.9 / +15.5 (5,663) |

By the size of the drop (terciles of the scaled drop), net / before costs:

| Version | largest | middle | smallest |
|---|---|---|---|
| S_flip | -3.5 / +12.1 (4,285) | -13.0 / +6.5 (4,285) | -9.9 / +8.3 (4,285) |
| S_24h | +23.6 / +26.6 (2,503) | -33.7 / -16.6 (2,502) | -7.4 / +7.9 (2,503) |
| T50_flip | +8.9 / +10.4 (2,189) | -15.4 / -2.1 (2,189) | +11.8 / +20.2 (2,189) |

Sensitivity, mean net bp (reported, never scored):

| Version | Registered | slippage x 2 | slippage x 0 | entry at the bar starting at T | V7 floor 1M | V7 floor 5M | no slot cap |
|---|---|---|---|---|---|---|---|
| S_flip | -8.8 | -20.8 | +3.2 | -9.1 | -8.9 | -8.3 | -3.9 |
| S_24h | -5.8 | -17.9 | +6.2 | -7.4 | -6.0 | -4.6 | +16.6 |
| T50_flip | +1.8 | -5.7 | +9.2 | +3.1 | – | – | -2.9 |
| BTC_flip | +3.0 | -1.1 | +7.2 | +14.3 | – | – | +3.0 |

S_flip's 5 best coins made +3,515 USDT and its 5 worst lost −4,811 USDT of the −11,305 total.

## Tables (test, scored once)

| Version | Trades | Coins | Net a trade, bp (98.75% interval) | Before costs | Fees | Slippage | Funding | Net − coin flip (interval) | Net − random time (interval) | MDE80 | Win rate (break-even) | Max drawdown |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S_flip (primary): small coins, flip exit | 22,353 | 582 | -29.6 (-41.0, -18.3) | -12.1 | -10.0 | -19.1 | +11.6 | -0.5 (-12.0, +11.0) | -0.4 (-11.4, +10.7) | 15.2 | 42.5% (47.9%) | 671% of 10,000 |
| S_24h: small coins, 24 h | 6,561 | 561 | -36.4 (-84.6, +14.3) | -60.0 | -10.0 | -21.4 | +54.9 | -5.0 (-53.2, +45.9) | +4.3 (-44.2, +55.6) | 65.5 | 41.5% (44.2%) | 307% of 10,000 |
| T50_flip: top 50, flip exit | 9,108 | 423 | -19.6 (-39.2, +1.4) | -24.6 | -10.0 | -10.5 | +25.4 | +0.9 (-18.7, +22.1) | +0.6 (-19.5, +21.3) | 27.4 | 43.3% (45.9%) | 182% of 10,000 |
| BTC_flip | 57 | 1 | +0.4 (-53.2, +58.6) | +14.5 | -10.0 | -4.1 | +0.0 | +14.6 (-39.2, +72.8) | +12.1 (-41.2, +69.7) | 74.5 | 40.4% (40.2%) | 14% of 1,000 |
| ETH_flip (replication) | 74 | 1 | -42.5 (-126.5, +43.4) | -28.5 | -10.0 | -4.2 | +0.2 | -28.3 (-112.4, +57.7) | -29.5 (-114.8, +55.9) | 112.6 | 47.3% (58.8%) | 43% of 1,000 |
| SOL_flip (replication) | 100 | 1 | +1.5 (-72.2, +87.0) | +15.1 | -10.0 | -4.5 | +0.9 | +16.0 (-57.8, +101.7) | +16.7 (-55.7, +102.1) | 106.8 | 52.0% (51.6%) | 36% of 1,000 |

| Version | Verdict | Checks missed (of the seven in [pass_bar]) |
|---|---|---|
| S_flip | fail | 1 net interval, 2 coin-flip twin, 3 random-time twin, 4 both years positive, 5 train net, 6 drawdown |
| S_24h | fail | 1, 2, 3, 4, 5, 6 |
| T50_flip | fail | 1, 2, 3, 4, 6 |
| BTC_flip | inconclusive | 1, 2, 3, 4 |
| ETH_flip (replication) | fail | |
| SOL_flip (replication) | inconclusive | |

| Version | Signals in its coins | Skipped: coin already held | Skipped: no free slot | Trades | Median hold | Exit: flip / max hold / gap |
|---|---|---|---|---|---|---|
| S_flip | 47,212 | 2,894 | 21,964 | 22,353 | 4 h | 100% / 0% / 0.0% |
| S_24h | 47,409 | 4,566 | 36,282 | 6,561 | 24 h | 0% / 100% / 0.2% |
| T50_flip | 11,613 | 2,278 | 227 | 9,108 | 4 h | 100% / 0% / 0.0% |
| BTC_flip | 57 | 0 | 0 | 57 | 8 h | 100% / 0% / 0.0% |
| ETH_flip | 76 | 2 | 0 | 74 | 8 h | 100% / 0% / 0.0% |
| SOL_flip | 103 | 3 | 0 | 100 | 8 h | 100% / 0% / 0.0% |

Net a trade by year, bp (trades):

| Version | 2025 | Jan–Oct 2026 |
|---|---|---|
| S_flip | -34.7 (11,758) | -24.1 (10,595) |
| S_24h | -20.4 (3,545) | -55.3 (3,016) |
| T50_flip | -19.2 (4,506) | -20.1 (4,602) |
| BTC_flip | +14.7 (30) | -15.4 (27) |
| ETH_flip | -18.0 (36) | -65.8 (38) |
| SOL_flip | +1.2 (62) | +2.1 (38) |

By the coin's 7-day volume (terciles), net / before costs:

| Version | low | mid | high |
|---|---|---|---|
| S_flip | -24.6 / +0.7 (7,451) | -28.5 / -9.6 (7,451) | -35.8 / -27.5 (7,451) |
| S_24h | -24.3 / -23.7 (2,187) | -47.1 / -68.4 (2,187) | -37.9 / -87.9 (2,187) |
| T50_flip | -6.6 / -7.6 (3,036) | -20.6 / -22.1 (3,036) | -31.8 / -44.0 (3,036) |

By funding interval, net / before costs:

| Version | 1 h | 4 h | 8 h |
|---|---|---|---|
| S_flip | -80.9 / -73.6 (473) | -33.6 / -16.3 (16,494) | -13.2 / +5.9 (5,386) |
| S_24h | +196.6 / -11.2 (35) | -47.8 / -76.9 (4,928) | -6.4 / -8.8 (1,598) |
| T50_flip | +5.1 / -18.7 (2,343) | -32.5 / -35.9 (4,442) | -19.9 / -8.8 (2,323) |

By the size of the drop, net / before costs:

| Version | largest | middle | smallest |
|---|---|---|---|
| S_flip | -43.0 / -29.7 (7,451) | -15.5 / +5.1 (7,451) | -30.4 / -11.8 (7,451) |
| S_24h | -65.4 / -140.3 (2,187) | -20.5 / -21.7 (2,187) | -23.4 / -17.9 (2,187) |
| T50_flip | -28.7 / -40.7 (3,036) | -14.0 / -12.1 (3,036) | -16.2 / -20.8 (3,036) |

Sensitivity, mean net bp (reported, never scored):

| Version | Registered | slippage x 2 | slippage x 0 | entry at the bar starting at T | V7 floor 1M | V7 floor 5M | no slot cap |
|---|---|---|---|---|---|---|---|
| S_flip | -29.6 | -48.7 | -10.6 | -43.8 | -28.8 | -31.4 | -23.8 |
| S_24h | -36.4 | -57.8 | -15.0 | -57.7 | -35.6 | -36.2 | -16.3 |
| T50_flip | -19.6 | -30.2 | -9.1 | -20.6 | – | – | -19.0 |
| BTC_flip | +0.4 | -3.7 | +4.6 | -11.1 | – | – | +0.4 |

Base rate on the test period:

| Small coins (S), 2025-01-01 to 2026-10-31 | After a sharp funding drop (47,407) | After any settlement (1,203,216) |
|---|---|---|
| High at least +10% within 24 h | 15.4% | 11.9% |
| High at least +20% | 5.1% | 3.3% |
| High at least +50% | 0.9% | 0.5% |
| Low at least −10% within 24 h | 13.6% | 10.0% |
| Low at least −20% | 2.3% | 1.5% |
| Price higher 24 h later | 45.1% | 46.4% |
| Median 24 h change | -0.54% | -0.36% |
| Settlements followed by a +20% high that were signals | | 6.1% of 39,184 |

None of the sensitivities turns S_flip positive, even with no slippage at all (−10.6 bp). Entering at the settlement hour itself is worse (−43.8 bp). S_24h's +16.6 bp without the slot cap on train was −16.3 bp on test.

## What's next

- **The idea is closed** for these rules: every small-coin and top-50 version failed on the test period. The next step would be a new, differently defined idea, registered before any data, not a tweak of these rules after seeing the result.
- **No forward demo is proposed.** The stop rule is reached, so a forward run could only be an unscored demo, and both small-coin versions failed.

## Not tested

- No blind second read of this code, and no `local-review`, has been done. Nothing passed, so the pre-registered challenges don't apply.
- The examples miss the pump window itself (see that section): no 1h bars for 28–29 Nov are on disk yet, and FIGHT has no November funding on disk.
- The synthetic tests cover no-lookahead, fills, the flip exit, funding sign, gap exits, slots, the coin-flip twin and a planted jump. The random-time twin and the base-rate recall are covered only by the planted-jump test.
- The slippage model is the movers model, not measured order books for these coins. The base-rate table uses bar highs and lows, not fills.
- Exchange-specific events are not modelled: funding-interval switches are taken as they appear in the files, and there are no price limits or trading halts beyond missing bars.

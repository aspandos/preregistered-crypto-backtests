# Funding carry across coins (fundcarry): report, 29 Nov 2026

Simulated, paper only, and not advice to buy or trade anything. Definitions: `fundcarry/preregistration.toml` (commit fa7f629, finished by 16:43:07 UTC, before any code or return of this study; amendments a1 and a2 were committed at 17:46:19 UTC, before any B1 return). Pass bar: `CRITERIA.md` section 14. Data: Binance Vision (spot and USD-M perp 5m klines, mark-price klines and funding for A1; perp 1h klines and funding from the movers panel and spot 1h klines for B1), plus Binance public REST for BTC's Sep–Dec 2019 funding (no checksum, flagged in the carry study). Derived figures are CC BY-NC-SA 4.0, credit Binance Vision.

The owner asked about funding rates. This study tests two ways to earn more from funding than BTC-only carry: **A1** spreads the hedged book over BTC, ETH and SOL by their trailing funding; **B1** holds the five liquid alts with the highest funding, each hedged with its spot.

## The answer in one screen

B1's return after all costs (fees, slippage, funding, basis in and out) on the whole 10,000 USDT, 2x book. 2021–2024 is one continuous book; 2025–26 is a fresh book opened Monday 6 Jan 2025 at 01:00 UTC.

| Book (2x) | 2021 | 2022 | 2023 | 2024 | 2025 (seen) | Jan–Oct 2026 (seen) | Train CAGR 2021–24 | Seen CAGR 2025–26 | 5% bar met (train / seen) |
|---|---|---|---|---|---|---|---|---|---|
| B1, top 5 by funding | +12.3% | -6.7% | -1.8% | -0.2% | -13.8% | -12.3% | +0.66% | -14.28% | no / no |
| Twin: 5 random eligible coins (mean of 100 seeds) | +3.9% | -14.5% | -12.8% | -4.9% | -15.2% | -18.1% | -7.39% | -18.19% | no / no |
| Twin: BTC only, same engine | +19.0% | +2.0% | +4.3% | +7.0% | +2.4% | +1.4% | +7.86% | +2.09% | yes / no |
| The gate (train) | > 0 | > 0 | > 0 | > 0 | not scored | not scored | ≥ +5.00% | not scored | |

- **B1's train gate is a fail.** On 2021–2024 it made +0.66% a year, against the 5% bar. Its shorts were liquidated 3 times at 2x, and it fell 22.5% of capital from its peak. Each of those three misses means fail on its own (checks 1, 5 and 6). It also lost money in 2022, 2023 and 2024.
- **It lost to plain BTC carry by a clear margin.** The same engine holding only BTC made +7.86% a year. B1 − BTC was −13.05 bp a week, with the whole 97.5% interval below zero (−22.58 to −2.71 bp). This comparison is reported, not scored.
- **It beat a random choice of hedged alts.** Five random eligible coins (100 seeds) lost −7.39% a year, and none of the 100 seeds reached 5%; B1 beat all 100. B1 − RANDOM was +16.11 bp a week (97.5% interval +8.37 to +22.76 bp). Picking the highest funding does collect more funding, but it is the only one of the six checks B1 passed.
- **Costs ate the funding.** B1 received +5,131 USDT of funding on train and paid 2,669 in fees and 1,512 in slippage. It replaced 3.4 of its 5 coins in an average week, a turnover of 83 times the book a year. The funding also faded after each pick: the 7-day funding that chose a coin averaged 51 bp, and the next week it paid 39 bp.
- **Wicks did the rest.** On 15 Dec 2021, NEAR printed +90% in one hour on both perp and spot (perp high 17.56 from a 9.24 open, close 10.78). The registered liquidation test uses the last-price high, so the 2x short was bought back at 15.35 and the spot fell back. That one hour cost about 690 USDT, more than B1's whole net of +266. Even with it added back, B1 would be at about +2.3% a year, still under the bar.
- **The seen period was worse** (2025 – Oct 2026, read once, labelled "seen, not evidence"). B1 made −14.28% a year, RANDOM −18.19% and BTC carry +2.09%. The top-funding alts paid much less: their trailing funding averaged 16 bp a week, and the next week paid 6.5 bp, against about 33 bp a week of trading costs. Two wick liquidations (BANANAS31, HEMI) and BNX's delisting, with its perp 18.5% above spot, lost another 1,281 USDT on price and basis.
- **A1 (BTC, ETH and SOL weighted by funding) was inconclusive**, as reported before. It made +7.58% a year on 2020–24 but didn't beat BTC carry, and on the seen period it lost money (section "A1 in one screen" below).
- **No forward run is proposed.** Neither version passed, and the stop rule is reached (`CRITERIA.md` section 2), so any forward run would be an unscored demo.
- **Ledger:** 102 versions scored, plus 58 train-only candidates, 160 tries in all (`-m lmap.ledger`). The chance of at least one lucky pass is at most 56% across the 32 families. This study adds four train-screen entries (A1 and B1, train and seen), which can't pass anything on their own.

---

## B1: what was tested

Everything below was fixed before any B1 return was computed: `[b]`, `[b.twins]`, `[periods]`, `[scoring]` and `[gate]` of the pre-registration, plus amendment a2, which fixes how the code reads points the file leaves open. Nothing was tuned, and B1 has no parameter chosen on data.

- **Universe.** Each Monday D, the top 50 perps of `lmap.trendml.data.build`'s order (28-day median quote volume of at least 10M USDT, 80 of 91 days, no stablecoins, delisted coins included). It is intersected with the coins that have a Binance spot USDT pair: the same symbol, or the symbol without a 1000/10000/… multiplier, with the spot leg holding k times the perp quantity.
- **Spot checks at D.** At least 20 of the 24 spot 1h bars before D exist, and the median of perp close / (k × spot close) over those hours lies in 0.95–1.05. The latter guards against name clashes and redenominations.
- **Pick.** The 5 eligible coins with the highest positive funding settled in [D − 7 d, D), ties by name. Each gets 1/5 of the book at equal notional. If fewer than 5 are positive, the rest stays in USDT.
- **Fill.** At the 01:00 UTC open of both legs. A pick whose spot or perp 01:00 bar is missing is skipped for the week.
- **Book.** Long spot and short the perp, 1:1, isolated margin at 2x (1x and 3x reported), and a shared USDT pool of 25% of spot notional for top-ups. It uses the carry study's top-up, resize and re-open rule at each coin's own funding settlements. Maintenance margin is 2%. Liquidation is tested on the perp's 1h last-price high, which is more conservative than Binance's mark price.
- **Costs.** Spot taker 0.10%, perp taker 0.05%, and the movers slippage model on each leg's own bars before D: s = 0.0002 + sigma24 × sqrt(1000 / V7). NAV is the value if everything were closed at that hour, so every return includes the exit.
- **Delisting.** When a leg stops trading in a held week, both legs close at that leg's last close and the other leg's close in the same hour. The slot stays in USDT until the next Monday.
- **Twins.** **RANDOM** draws 5 coins each Monday from the same eligible universe, whatever their funding sign, with the same sizing, hedge and costs. It uses 100 seeds (0–99), and its weekly return is the mean over seeds. **BTC** is the same engine holding BTCUSDT alone at full weight.
- **Grid (amendment a2).** Hourly instants. A leg's value at t is the open of its bar starting at t, or else the last close. The liquidation test at t uses the perp high of the hour that ends at t. Gate check 6 is the largest fall from the running peak divided by the 10,000 USDT capital, as in `CRITERIA.md` section 2.
- **Inference.** Weekly returns run from Monday 01:00 to Monday 01:00, after that Monday's trades; the train book's opening Friday stub is left out. The bootstrap is a moving block over weeks: 8-week blocks, 10,000 reps, seed 0, 97.5% intervals (5% split over A1 and B1), and MDE80 = 3.08 × SE.

## B1: where the money went

Train, 2021–2024, USDT on 10,000:

| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | Liquidations | Top-ups | Resizes | Max fall from peak (of capital) | Worst month |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B1, top 5 by funding | +5,131 | 2,669 | 1,512 | -683 | +266 | 82.6x | 3 | 360 | 28 | 22.49% (2023-12-31) | 2021-12 -5.91% |
| Twin: BTC only | +3,715 | 132 | 37 | -12 | +3,534 | 3.3x | 0 | 19 | 3 | 1.37% (2021-02-11) | 2021-07 -0.12% |
| Twin: RANDOM (100 seeds) | | | | | | | mean 3.9 (98 seeds) | | | mean 40.06% | |

Seen, 6 Jan 2025 – 31 Oct 2026:

| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | Liquidations | Top-ups | Resizes | Max fall from peak (of capital) | Worst month |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B1, top 5 by funding | +363 | 988 | 564 | -1,253 | -2,442 | 81.8x | 2 | 142 | 11 | 24.43% (2026-10-28) | 2026-09 -7.90% |
| Twin: BTC only | +439 | 44 | 12 | +1 | +383 | 2.6x | 0 | 0 | 0 | 0.30% (2026-05-08) | 2026-04 -0.11% |
| Twin: RANDOM (100 seeds) | | | | | | | mean 1.2 (76 seeds) | | | mean 30.43% | |

- **Fees and slippage** include the exit at the period end. "Price and basis" is the rest: the hedge leaves only basis moves, losses at liquidation and the unhedged hours after one.
- **Funding fades after the pick.** On train the 1,018 picks had a trailing 7-day funding of 51.3 bp on average (median 21.0 bp), and in the week held they paid 38.7 bp (median 20.2 bp). 5% of picks paid net negative funding that week, and trailing and next-week funding correlated at 0.53. On the seen period the 470 picks had a trailing 16.3 bp (median 15.6 bp) and paid 6.5 bp (median 11.7 bp); 10% paid negative, and the correlation was 0.20.
- **Turnover is the cost.** About 81–83 times the book a year, because 3.4 of the 5 coins change in an average week on both periods. Trading costs came to about 33 bp a week of short notional on train, close to the 39 bp of funding the picks then paid.
- **The hedge held except at wicks and delistings.** Without NEAR, train's price-and-basis sum is +5 USDT. Without HEMI, BANANAS31 and BNX, the seen period's is +27 USDT.

By coin, B1 at 2x (best and worst by net), train:

| Coin (of 159 held) | Net | Funding | Fees + slippage | Price and basis | Weeks held | Liquidations |
|---|---|---|---|---|---|---|
| XLMUSDT | +202 | +250 | 48 | -0 | 12 | 0 |
| 1000PEPEUSDT | +147 | +212 | 65 | -1 | 26 | 0 |
| AVAXUSDT | +146 | +191 | 50 | +4 | 12 | 0 |
| ENJUSDT | +137 | +168 | 38 | +7 | 8 | 0 |
| RENUSDT | +117 | +142 | 17 | -7 | 3 | 0 |
| XRPUSDT | +99 | +111 | 18 | +6 | 6 | 0 |
| ALICEUSDT | +87 | +123 | 35 | -1 | 16 | 0 |
| 1000SHIBUSDT | +83 | +155 | 82 | +9 | 28 | 0 |
| … | | | | | | |
| EOSUSDT | -43 | +58 | 97 | -4 | 27 | 0 |
| TRBUSDT | -43 | -72 | 67 | +96 | 31 | 1 |
| WAVESUSDT | -66 | -43 | 24 | +1 | 6 | 0 |
| LINAUSDT | -108 | +35 | 32 | -110 | 7 | 1 |
| NEARUSDT | -722 | +25 | 59 | -688 | 13 | 1 |
| Top 5 by net (XLMUSDT, 1000PEPEUSDT, AVAXUSDT, ENJUSDT, RENUSDT) | +748 | | | | | 281% of the net |

Seen:

| Coin (of 85 held) | Net | Funding | Fees + slippage | Price and basis | Weeks held | Liquidations |
|---|---|---|---|---|---|---|
| 币安人生USDT | +7 | +29 | 23 | +1 | 10 | 0 |
| ACTUSDT | +5 | +11 | 6 | +0 | 5 | 0 |
| ZENUSDT | +1 | +5 | 5 | +1 | 2 | 0 |
| FTMUSDT | -1 | +1 | 5 | +4 | 1 | 0 |
| ZROUSDT | -1 | +3 | 5 | +1 | 3 | 0 |
| FORMUSDT | -2 | +3 | 4 | -0 | 2 | 0 |
| PROMUSDT | -2 | +5 | 6 | -2 | 3 | 0 |
| MEMEUSDT | -3 | +2 | 5 | +0 | 1 | 0 |
| … | | | | | | |
| LINKUSDT | -63 | +9 | 69 | -4 | 17 | 0 |
| MASKUSDT | -80 | -75 | 5 | +0 | 1 | 0 |
| BNXUSDT | -224 | +41 | 10 | -254 | 4 | 0 |
| BANANAS31USDT | -458 | -23 | 13 | -422 | 2 | 1 |
| HEMIUSDT | -620 | -7 | 8 | -605 | 1 | 1 |
| Top 5 by net (币安人生USDT, ACTUSDT, ZENUSDT, FTMUSDT, ZROUSDT) | +10 | | | | | -0% of the net |

- **The top-5 coins' share** (a challenge step, reported here anyway). On train the 5 best coins made +748 USDT, 281% of B1's net of +266, so the rest of the book lost money. On the seen period the 5 best made +10 USDT against a net of −2,442.

## B1: counts, exclusions and delistings

Train:

- Decisions: 210 (208 whole weeks scored). Top-50 universe on average 48.8 coins, of which 0.2 had no spot pair and 48.3 passed the spot checks; 37.1 of those had positive 7-day funding.
- Picks: 1023 in all; coins held per week {'0': 5, '3': 1, '5': 204}; 5 decisions left the book all in USDT (5 of them with an empty universe). 159 coins were ever picked.
- Skipped picks (01:00 bar missing): 0.
- Spot checks: 68 coin-weeks had fewer than 20 of 24 spot bars, 0 had no ratio, and the ratio guard excluded 0 coin-weeks of 0 coins.
- Delistings during a hold: 3 (LUNAUSDT 2022-02-26 00:00 perp stopped; BONDUSDT 2024-07-22 03:00 spot stopped; MATICUSDT 2024-09-04 09:00 perp stopped).

Seen:

- Decisions: 95 (94 whole weeks scored). Top-50 universe on average 50.0 coins, of which 4.9 had no spot pair and 43.8 passed the spot checks; 28.4 of those had positive 7-day funding.
- Picks: 475 in all; coins held per week {'5': 95}; 0 decisions left the book all in USDT (0 of them with an empty universe). 85 coins were ever picked.
- Skipped picks (01:00 bar missing): 0.
- Spot checks: 122 coin-weeks had fewer than 20 of 24 spot bars, 0 had no ratio, and the ratio guard excluded 0 coin-weeks of 0 coins.
- Delistings during a hold: 2 (FTMUSDT 2025-01-06 10:00 perp stopped; BNXUSDT 2025-03-17 10:00 perp stopped).

- **LUNA's "perp stopped" on 26 Feb 2022 is a data gap, not a delisting.** Vision has no LUNAUSDT perp bars from 26 Feb 00:00 to 1 Mar 00:00 2022 (72 hours), and the perp traded again until 12 May 2022. The registered rule treats a missing bar in the hold's last hour as a stop, so both legs closed at 73.13 / 73.02 and the slot sat in USDT for two days. The gap is in Vision's file itself: read again from the checksummed zip on disk, `LUNAUSDT-1h-2022-02.zip` has 600 hourly rows ending at 25 Feb 23:00, while March's file has all 744.
- **The others are real ends.** BOND's spot pair ended on 22 Jul 2024 at 02:00. MATIC's perp ended on 4 Sep 2024 at 08:00 (the move to POL). FTM's perp ended on 6 Jan 2025 (the move to S). BNX's perp ended on 17 Mar 2025 at 2.000 while its spot was at 1.687, and closing the short there cost about 254 USDT.
- **The ratio guard never fired.** With the same symbol or a clean 1000× map, every pair in this universe traded within 5% of its perp. The 20-of-24-bars check excluded 68 coin-weeks on train and 122 on the seen period.
- **Liquidations at 2x.** On train: LINA (7 Nov 2021), NEAR (15 Dec 2021) and TRB (31 Dec 2023). On the seen period: BANANAS31 (11 Jul 2025) and HEMI (2 Sep 2026). Each lost only 28–46 USDT of margin. The cost came from buying the short back at the wick's price while the spot fell back. NEAR's, the costliest, holds on the mark price too: that hour's mark-price high was 17.31 against a liquidation price of 15.35 (`python -I -X utf8 -m lmap.fundcarry.checks mark-check`, results in `fundcarry/checks.json`). The other four months' mark files weren't on disk yet.
- **The first five decisions of 2021 held nothing.** The universe needs 84 days of history on the movers grid, which starts on 1 Nov 2020.

## B1: leverage

Train:

| B1 leverage | CAGR | Liquidations | Top-ups | Resizes | Max fall from peak (of capital) |
|---|---|---|---|---|---|
| 1x | +1.71% | 1 | 65 | 16 | 12.44% |
| 2x | +0.66% | 3 | 360 | 28 | 22.49% |
| 3x | +1.10% | 9 | 769 | 33 | 23.23% |

Seen:

| B1 leverage | CAGR | Liquidations | Top-ups | Resizes | Max fall from peak (of capital) |
|---|---|---|---|---|---|
| 1x | -8.66% | 1 | 19 | 3 | 15.20% |
| 2x | -14.28% | 2 | 142 | 11 | 24.43% |
| 3x | -15.05% | 4 | 304 | 13 | 25.66% |

- **No leverage passes.** 1x avoids most liquidations but holds less of the book in the trade. It made +1.71% a year on train, still under the bar.

## B1: weekly series and intervals

Train (208 whole weeks):

| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |
|---|---|---|---|---|---|
| B1 | 208 | +1.47 bp | (-12.95, +17.03) bp | +0.76% | 20.68 bp |
| RANDOM twin (mean of seeds) | 208 | -14.65 bp | (-25.00, -3.76) bp | -7.64% | 14.77 bp |
| BTC twin | 208 | +14.52 bp | (+7.20, +21.32) bp | +7.57% | 9.97 bp |
| B1 − RANDOM | 208 | +16.11 bp | (+8.37, +22.76) bp | +8.41% | 9.83 bp |
| B1 − BTC (not scored) | 208 | -13.05 bp | (-22.58, -2.71) bp | -6.81% | 13.34 bp |

Seen (94 whole weeks):

| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |
|---|---|---|---|---|---|
| B1 | 94 | -29.13 bp | (-55.08, -12.82) bp | -15.20% | 29.70 bp |
| RANDOM twin (mean of seeds) | 94 | -38.41 bp | (-49.65, -31.25) bp | -20.04% | 12.73 bp |
| BTC twin | 94 | +4.14 bp | (+2.20, +5.61) bp | +2.16% | 2.35 bp |
| B1 − RANDOM | 94 | +9.28 bp | (-12.93, +28.55) bp | +4.84% | 28.91 bp |
| B1 − BTC (not scored) | 94 | -33.26 bp | (-59.71, -15.94) bp | -17.36% | 30.71 bp |

- **The test could see an edge of this size.** On train the smallest gap it could detect was 20.7 bp a week for B1's mean and 9.8 bp for B1 − RANDOM. B1's weekly mean was +1.47 bp, far below the roughly 9.4 bp a week that 5% a year needs.

## B1: cost and bootstrap sensitivities (reported, never scored)

Train:

| Costs (reported, never scored) | B1 CAGR | RANDOM CAGR (mean) | BTC CAGR | B1 − RANDOM a week (97.5% interval) |
|---|---|---|---|---|
| Registered (spot 0.10%, perp 0.05%, movers slippage) | +0.66% | -7.39% | +7.86% | +16.11 (+8.37, +22.76) bp |
| slippage_x0 | +4.26% | -3.44% | +7.95% | +14.85 (+7.01, +21.53) bp |
| slippage_x2 | -2.82% | -11.19% | +7.77% | +17.37 (+9.71, +24.12) bp |
| perp_taker_0.04% | +1.08% | -6.89% | +7.88% | +15.87 (+8.12, +22.53) bp |
| bootstrap blocks 1w | | | | +16.11 (+8.42, +21.30) bp |
| bootstrap blocks 4w | | | | +16.11 (+8.36, +22.34) bp |
| bootstrap blocks 26w | | | | +16.11 (+8.04, +21.66) bp |

Seen:

| Costs (reported, never scored) | B1 CAGR | RANDOM CAGR (mean) | BTC CAGR | B1 − RANDOM a week (97.5% interval) |
|---|---|---|---|---|
| Registered (spot 0.10%, perp 0.05%, movers slippage) | -14.28% | -18.19% | +2.09% | +9.28 (-12.93, +28.55) bp |
| slippage_x0 | -11.20% | -14.62% | +2.16% | +7.86 (-13.99, +26.66) bp |
| slippage_x2 | -17.25% | -21.61% | +2.02% | +10.72 (-11.88, +30.46) bp |
| perp_taker_0.04% | -13.92% | -17.75% | +2.11% | +9.04 (-13.14, +28.22) bp |
| bootstrap blocks 1w | | | | +9.28 (-13.20, +24.54) bp |
| bootstrap blocks 4w | | | | +9.28 (-12.67, +26.94) bp |
| bootstrap blocks 26w | | | | +9.28 (-6.97, +36.06) bp |

- **No cost setting changes the verdict.** Even with no slippage at all, B1 made +4.26% a year on train, under the bar, and still had its liquidations and drawdown.
- **The BTC twin cross-checks the engine, and its gap to carry (a) is hedge size.** Each year it sits within 0.2–2.1 points of the carry study's BTC variant (a), which is A1's twin: 2021 +19.0% against +18.8%, 2022 +2.0% against +1.2%, 2023 +4.3% against +2.2%, 2024 +7.0% against +6.8%. Traced with `python -I -X utf8 -m lmap.fundcarry.checks btc-exposure` (results in `fundcarry/checks.json`): both books receive the same settlements, with rates summing to 4.16% of notional in 2022 and 7.87% in 2023. But in those two years carry (a) hedged on average only 0.26 of its NAV, against 0.50 and 0.56 for the B engine (the 2x target is 0.57). Carry (a) re-sizes only when its short runs short of margin, which happens when the price rises. After BTC fell from its Nov 2021 high, the short kept its gains as margin and was never sized back up: carry (a) had no resize from Feb 2021 to Nov 2024. So it collected 155 and 298 USDT of funding in 2022 and 2023, against the B engine's 260 and 551. Starting carry (a) on B's first fill (1 Jan 2021) moves its years by at most 0.5 points. Neither book is wrong; they size differently.
- **The same difference touches A1's twin comparison.** A1 and its equal-weight twin run in the weekly re-levering engine, while A1's pre-registered BTC twin is carry (a), unchanged. So in 2022–23, A1 − BTC set a book hedged to its target against a half-hedged one, which favoured A1 by roughly the 0.8 and 2.1 points above. A1 still didn't beat it. In every year both cover, the same-engine BTC twin earned more than carry (a), so it would make A1's comparison worse, not better. A1's gate stays as scored.

## A1 in one screen

Return after all costs (fees, slippage, funding, basis in and out) on the whole 10,000 USDT, 2x book. 2020–2024 is one continuous book, and 2025–26 is a fresh book opened 1 Jan 2025.

| Book (2x) | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 (seen) | Jan–Oct 2026 (seen) | Train CAGR 2020–24 | Seen CAGR 2025–26 | 5% bar met (train / seen) |
|---|---|---|---|---|---|---|---|---|---|---|
| A1, weighted by funding | +12.8% | +21.5% | -4.0% | +2.9% | +6.5% | +0.2% | -1.0% | +7.58% | -0.45% | yes / no |
| Twin: equal weight | +11.1% | +21.3% | -1.5% | +3.5% | +7.4% | +1.6% | +0.7% | +8.10% | +1.22% | yes / no |
| Twin: BTC only (carry a) | +10.8% | +18.8% | +1.2% | +2.2% | +6.8% | +2.7% | +0.9% | +7.76% | +1.96% | yes / no |
| The gate (train) | > 0 in 4 of 5 | > 0 in 4 of 5 | > 0 in 4 of 5 | > 0 in 4 of 5 | > 0 in 4 of 5 | not scored | not scored | ≥ +5.00% (the carry bar) | not scored | |

- **A1's train gate is inconclusive.** On 2020–2024 it made +7.58% a year, was positive in 4 of 5 years and was never liquidated, so it meets the 5% bar there. It did not beat BTC-only carry: A1 − BTC was −0.36 bp a week (97.5% interval −3.50 to +2.72 bp; the smallest gap this test could detect is 4.3 bp). Equal weight, which uses no signal, made more than A1 (+8.10%).
- **On the seen period A1 lost money and lost to both twins** (2025 – Oct 2026, read once, labelled "seen, not evidence"). A1 made −0.45% a year, BTC carry +1.96% and equal weight +1.22%. A1 − BTC was −4.67 bp a week, with the whole interval below zero (−5.99 to −3.56 bp). No book came near 5% a year in those 22 months.
- **Why weighting by funding didn't pay: turnover.** A1 did collect more funding than BTC carry: +5,876 against +4,601 USDT on train, and +402 against +378 on the seen period. But the weekly funding ranking moves 19–26% of the book every Monday. That is a turnover of 24–31 times the book a year, and the fees and slippage (1,308 USDT on train, 496 seen) cost as much as the extra funding, or more.
- **The 5% bar was met mostly because of the early bull years.** Every book, A1 and both twins, cleared 5% on 2020–24 because 2020 and 2021 paid +11% to +21%. Since then only 2024 paid more than 5% (+6.5% to +7.4%). 2022, 2023, 2025 and Jan–Oct 2026 were each below 4% for every book.


## A1: what was tested

Everything below was fixed in the pre-registration before any return was computed. Nothing was tuned: A1 has no parameter chosen on data.

- **Book.** 10,000 USDT. Per coin, long spot and short the same coin's USD-M perp, 1:1 in coin units, so the price leg cancels. Each short has isolated margin at 2x (1x and 3x reported). One shared USDT pool holds 25% of the spot notional as the top-up reserve.
- **Fills and costs.** Taker fills at the 5m close: spot 0.10% and perp 0.05% (VIP0, as in the carry study), plus 1 bp of slippage per leg per trade. NAV is the value if everything were closed at that bar, so every return includes the cost of getting out.
- **A1's rule.** Each Monday 00:00 UTC, and once at the period start, each coin's weight is its funding settled in the 7 days before. A coin at or below zero is closed. If all three are at or below zero, the whole book is in USDT. Coins that shrink trade first, then coins that grow. Each short's margin is then reset to lev 2; unrealized profit stays on the short, as on Binance.
- **Between Mondays.** The carry study's rule runs at every funding settlement of each coin. A short at lev 3 or more is topped up from the pool. If the pool can't cover it, every coin is resized to the week's weights. A liquidated short is re-opened at its coin's next settlement. Liquidation is tested on every 5m mark-price high.
- **Twins.** **EQ** uses the same engine and Mondays with equal weights, every eligible coin on whatever its funding. **BTC** is the carry study's variant (a), run with `lmap.carry.backtest.simulate` unchanged.
- **Coins and starts.** BTC and ETH from 1 Jan 2020. SOL from 15 Sep 2020, by the alt study's start rule. A coin needs 7 days of settled funding before it can be weighted.
- **Periods.** Train is 1 Jan 2020 – 31 Dec 2024, and the run loads no bar or settlement after 31 Dec 2024 23:59:59. The seen period is 1 Jan 2025 – 31 Oct 2026, read once after the train run, as registered.
- **Seen.** Every year of A1's coins had already been seen through the single-coin carry studies (`carry/report.md`, `alt/report.md`). The all-trades analysis also read 2025–26 in aggregate. A1's weighting had never been computed on any of it.
- **Inference.** Weekly returns run from Monday to Monday, after that Monday's trades. A moving-block bootstrap over weeks uses 8-week blocks (funding regimes last months), 10,000 reps and seed 0. The intervals are 97.5%: a 5% error rate split over the 2 versions, A1 and B1. MDE80 is 3.08 × the bootstrap SE.

## A1: where the money went

Train, 2020–2024, USDT on 10,000:

| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | Liquidations | Top-ups | Resizes | Max drawdown | Worst month |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A1, weighted by funding | +5,876 | 1,154 | 154 | -156 | +4,411 | 23.6x | 0 | 152 | 11 | 8.17% | 2022-11 -2.43% |
| Twin: equal weight | +4,982 | 244 | 33 | +56 | +4,761 | 4.8x | 1 | 133 | 14 | 6.10% | 2022-11 -2.28% |
| Twin: BTC only (carry a) | +4,601 | 32 (trades) | – | – | +4,531 | – | 0 | 15 | 10 | 1.87% | 2021-07 -0.06% |

Seen, 2025 – Oct 2026:

| Book (2x) | Funding received | Fees | Slippage | Price and basis (rest) | Net P&L | Turnover a year | Liquidations | Top-ups | Resizes | Max drawdown | Worst month |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A1, weighted by funding | +402 | 438 | 58 | +11 | -83 | 31.4x | 0 | 18 | 2 | 2.20% | 2026-04 -0.47% |
| Twin: equal weight | +286 | 55 | 7 | +0 | +224 | 3.3x | 0 | 10 | 0 | 2.97% | 2026-02 -0.26% |
| Twin: BTC only (carry a) | +378 | 11 (trades) | – | – | +361 | – | 0 | 2 | 1 | 0.60% | 2026-04 -0.07% |

- Fees and slippage include the exit at the period end. For the BTC twin, the carry book counts its trade fees only, and its exit is inside its NAV.
- "Price and basis" is what is left: the spot–perp gap moving between fills, and any liquidation loss. It stays small, so the hedge held.
- **Drawdowns.** A1's and EQ's largest falls (8.2% and 6.1%) bottomed on 14 Jan 2023, after a 2022 of negative funding.
  - ETH's trailing funding was at or below zero on 17 of 2022's 52 Mondays, and SOL's on 22. Around the Merge (Sep 2022), ETH's reached −117 bp a week.
  - After FTX, SOL's reached −2,858 bp a week (Monday 14 Nov 2022). A1 held 30% in SOL into that week, because its weights look back a week.
  - A1 paid its turnover all year while it closed and reopened coins a week late.
- **EQ's one liquidation.** EQ's SOL short was liquidated on 8 Jan 2021 at 10:10 UTC, in SOL's early-January rally, and lost 12 USDT of margin. A1 held no SOL then: SOL's trailing funding was negative (−117 to −490 bp a week from late Dec 2020 to mid-Jan 2021).
- **Scaled-down weeks.** EQ couldn't fully fund a reweight 76 times on train and 30 times on the seen period. After falls, the shorts' profit is unrealized and stays on the short (Binance doesn't let it leave), so the spot purchase was scaled down to the cash in the pool. A1 had none.

## A1: by coin

Train:

| Coin | Mean weight | Weeks held (of 261) | Funding received | Fees and slippage | Liquidations |
|---|---|---|---|---|---|
| BTCUSDT | 35% | 241 | +1,807 | 505 | 0 |
| ETHUSDT | 39% | 239 | +2,788 | 440 | 0 |
| SOLUSDT | 24% | 176 | +1,280 | 363 | 0 |
| All in USDT | | 6 | | | |

Seen:

| Coin | Mean weight | Weeks held (of 95) | Funding received | Fees and slippage | Liquidations |
|---|---|---|---|---|---|
| BTCUSDT | 41% | 82 | +200 | 192 | 0 |
| ETHUSDT | 35% | 81 | +159 | 169 | 0 |
| SOLUSDT | 17% | 57 | +43 | 136 | 0 |
| All in USDT | | 7 | | | |

On the seen period every coin's trading costs were close to or above the funding it brought. SOL's were three times its funding.

## A1: leverage (reported; 2x is scored)

| A1 leverage | Train CAGR | Liquidations | Top-ups | Resizes | Max drawdown |
|---|---|---|---|---|---|
| 1x | +5.89% | 0 | 16 | 9 | 6.43% |
| 2x | +7.58% | 0 | 152 | 11 | 8.17% |
| 3x | +8.36% | 0 | 372 | 14 | 8.98% |

On the seen period: 1x −0.35%, 2x −0.45%, 3x −0.50%, with no liquidations. The resets to lev 2 each Monday are why A1 has ten times the BTC book's top-ups. A top-up is a free transfer, so it costs nothing, but it uses the pool.

## A1: weekly series and intervals

Train (260 whole weeks):

| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |
|---|---|---|---|---|---|
| A1 | 260 | +14.11 bp | (+5.43, +24.10) bp | +7.36% | 12.70 bp |
| EQ twin | 260 | +15.10 bp | (+7.31, +23.80) bp | +7.88% | 11.27 bp |
| BTC twin | 260 | +14.47 bp | (+7.78, +22.18) bp | +7.55% | 9.88 bp |
| A1 − BTC | 260 | -0.36 bp | (-3.50, +2.72) bp | -0.19% | 4.28 bp |
| A1 − EQ | 260 | -0.99 bp | (-3.21, +1.91) bp | -0.52% | 3.44 bp |

Seen (94 whole weeks; seen, not evidence):

| Weekly series | Weeks | Mean a week | 97.5% interval | Annualized (simple) | MDE80 a week |
|---|---|---|---|---|---|
| A1 | 94 | -0.84 bp | (-3.57, +1.15) bp | -0.44% | 3.26 bp |
| EQ twin | 94 | +2.41 bp | (+0.54, +4.00) bp | +1.26% | 2.40 bp |
| BTC twin | 94 | +3.82 bp | (+2.13, +5.16) bp | +1.99% | 2.09 bp |
| A1 − BTC | 94 | -4.67 bp | (-5.99, -3.56) bp | -2.43% | 1.69 bp |
| A1 − EQ | 94 | -3.25 bp | (-4.72, -2.18) bp | -1.70% | 1.76 bp |

The power check before data guessed that A1's gain over BTC would be at most 0.5–1% a year, about 1–2 bp a week. The train test could detect 4.3 bp, so an inconclusive check 4 was the likely outcome. The measured gain was below zero anyway.

## A1: cost and bootstrap sensitivities (reported, never scored)

Train:

| Costs | A1 CAGR | EQ CAGR | BTC CAGR | A1 − BTC a week (97.5% interval) |
|---|---|---|---|---|
| Registered (spot 0.10%, perp 0.05%, 1 bp) | +7.58% | +8.10% | +7.76% | -0.36 (-3.50, +2.72) bp |
| slippage_x0 | +7.83% | +8.15% | +7.77% | +0.08 (-3.03, +3.12) bp |
| slippage_x2 | +7.32% | +8.04% | +7.75% | -0.81 (-3.99, +2.32) bp |
| perp_taker_0.04% | +7.71% | +8.12% | +7.76% | -0.14 (-3.26, +2.92) bp |
| bootstrap blocks 1w | | | | -0.36 (-3.17, +1.80) bp |
| bootstrap blocks 4w | | | | -0.36 (-3.39, +2.41) bp |
| bootstrap blocks 26w | | | | -0.36 (-4.40, +3.34) bp |

Seen:

| Costs | A1 CAGR | EQ CAGR | BTC CAGR | A1 − BTC a week (97.5% interval) |
|---|---|---|---|---|
| Registered (spot 0.10%, perp 0.05%, 1 bp) | -0.45% | +1.22% | +1.96% | -4.67 (-5.99, -3.56) bp |
| slippage_x0 | -0.14% | +1.26% | +1.97% | -4.07 (-5.26, -3.06) bp |
| slippage_x2 | -0.77% | +1.18% | +1.94% | -5.26 (-6.74, -4.05) bp |
| perp_taker_0.04% | -0.30% | +1.24% | +1.96% | -4.37 (-5.63, -3.31) bp |
| bootstrap blocks 1w | | | | -4.67 (-5.92, -3.50) bp |
| bootstrap blocks 4w | | | | -4.67 (-5.90, -3.62) bp |
| bootstrap blocks 26w | | | | -4.67 (-5.86, -4.00) bp |

No sensitivity changes a verdict. Even with no slippage at all, A1 only ties BTC carry on train and stays far behind it on the seen period. Both legs trade about the same notional, so the 0.10% spot fee is about two thirds of A1's fees.

## B1's data

The plan is in `fundcarry/b_plan_summary.json`, made by `-m lmap.fundcarry b-plan` from the movers panel's volumes, the Vision bucket listing and the public spot exchangeInfo.

- **Universe.** 344 perps were in the top 50 by 28-day median volume on at least one of the 304 Mondays from Jan 2021 to Oct 2026.
- **Spot pairs.** 278 have a Binance spot USDT pair. By exchangeInfo today, 224 of those are trading and 54 are in BREAK, which is how Binance shows a delisted pair. Six map through a multiplier: 1000BONK, 1000FLOKI, 1000LUNC, 1000PEPE, 1000SHIB and 1000XEC, each to its spot pair with k = 1000.
- **No spot pair (66).** Among them are many of the highest-funding meme perps that the crowd cross-section shorted: FARTCOIN, PIPPIN, POPCAT, SPX, MOODENG, GOAT, AI16Z, CHILLGUY and EVAA. B1 couldn't hold them. On the seen period 4.9 of the 50 coins in an average week's universe had no pair; on train, 0.2.
- **Download** (with the owner's yes to 228 MB). 6,737 spot 1h zips (228.0 MB) were fetched into `data/raw/fundcarry_spot_1h`, each checked against its .CHECKSUM, read in memory and never extracted. The first pass got 6,730 and refused the 7 zips of 币安人生USDT (Jan–Jul 2026), because the shared downloader writes ASCII names only. A fix in `bplan.py` stores them under `u_<hex>` names, as the movers panel does, and the resumed run fetched those 7 with 0 failures. It covers each pair from one month before its first top-50 Monday to one month after its last, and BTCUSDT for the whole grid.
- **Data checks.** No spot bar was off the hour or duplicated. 180 (train) and 185 (seen) spot rows with zero trades counted as missing. No settlement was off the hour, and none after the period end reached the engine. The train load had no spot file for 33 mapped pairs. Vision has no spot klines for them in their top-50 months up to Dec 2024: most entered the top 50 later, and some, like ONDO (from Apr 2024) and BIGTIME (from Jan 2024), were in the perp top 50 before their spot pair existed, so they failed the spot-bar check in those weeks. The seen load read all 6,737 files; BIGTIMEUSDT has a Vision spot folder but no 1h file in its top-50 months.
- **Risks named before any number** (all four happened): basis spikes at the exit (BNX), delistings (LUNA's gap, BOND, MATIC, FTM, BNX), thin and volatile alts liquidated on wicks (NEAR, TRB, LINA, BANANAS31, HEMI), and rotation cost (83x a year).

## No lookahead

`tests/test_fundcarry.py` has 20 synthetic tests (14 for the engine and A1, 6 for B1), with no network and no real data. The full suite is 380 tests, all passing at commit 1489116.

B1 (the last `[tests]` item):
- **Picks use only data before D.** The picks and the slippage at D don't change when every bar from D on is scaled at random and every rate settled at or after D is replaced. Changing one rate settled at D − 8 h does change the picks. The trailing sum is exactly the 21 settlements in [D − 7 d, D).
- **The 01:00 fill.** Each opening trade is at the 01:00 open, and the test market makes that open differ from the 00:00 close. A missing 01:00 bar on one leg skips that pick for the week, and the skip is counted.
- **The multiplier map and the ratio guard.** A 1000BBB perp against BBB spot (k = 1000) is eligible with a ratio of 1.0. With zero costs and funding, a perfect hedge keeps the book at its capital (to 1e-10) at every hour while the price moves. A spot 3x the perp is excluded by the ratio guard, 19 of 24 spot bars fail the bar check, and a coin without a pair is listed as such.
- **Delisting closes both legs.** When a spot stops mid-week, both legs close at the hour after its last bar: the spot at its last close, the perp at the same hour's close (not the next open). The coin is flat after that and not held the next week. The coins' nets add up to the book's P&L (to 1e-6).
- **The engine's A1 path is unchanged.** Slippage arrays equal to the scalar give the same NAV (1e-12). Before commit, the old and new engine gave identical NAVs, bit for bit, on 36 synthetic A-type books with 323 liquidations and 689 resizes.

A1:
- **The trailing window ends before T.** Weights at Monday T don't change when any rate settled at or after T, or any later price, is changed. The settlement at T itself is excluded, and changing a rate at T − 8 h does change them.
- **The decision-time payment.** The settlement at a decision time is paid to the position held before the trade.
- **Causality.** NAV and decisions before a time X are identical when every price and rate after X is changed.
- **The hedge.** On a random walk with zero funding and spot equal to perp, the book loses exactly its fees and slippage (to 1e-6 USDT), so price cancels.
- **A planted rate.** A constant positive rate on one coin gives it weight 1 and the expected funding. Positive rates credit the short and negative rates debit it.
- **The carry book.** On one coin with no Monday trades, the engine's NAV equals `lmap.carry.backtest.simulate` to 1e-10, with top-ups on the path.
- **Edge cases.** A liquidation loses the margin and re-opens at the next check. The pool never goes negative.

Data checks for the train load (all from the carry studies' files):
- BTC is missing 462 spot bars, carried forward as in the carry study. 93 of its funding rows are REST rows from Dec 2019, used only in the first trailing window.
- ETH has no 2019 bars. It starts 1 Jan 2020 and was first weighted on 13 Jan 2020.
- SOL's perp starts 14 Sep 2020, and its carry start is 15 Sep 2020 00:00.
- No settlement after the period end reached the engine.


## Runs and commits

| UTC, 29 Nov 2026 | Commit or run | What |
|---|---|---|
| 16:43:07 | fa7f629 | Pre-registration and `CRITERIA.md` section 14, before any code |
| 16:45–16:48 | B plan (no return) | Universe count, spot-pair map, Vision sizes |
| 16:52:44 | b78db46 | Engine, A1, twins, scoring, B plan code, 14 synthetic tests |
| 16:52:50 – 16:53:03 | train run at b78db46 | The only A1 train run (`out/fundcarry_runs.jsonl`) |
| 16:54:15 | c191993 | Train results, gate inconclusive |
| 16:54:24 – 16:54:33 | seen run at c191993 | The only seen read |
| 17:27:26 | 3872c15 | B1 download step (with the owner's yes to 228 MB) |
| 17:27–18:06 | download | 6,737 spot zips: 6,730 then the 7 non-ASCII ones, 0 failures |
| 17:46:19 | 1489116 | B1 code, 6 B1 tests, amendments a1 (time correction) and a2 (B1 readings), before any B1 return |
| 17:47:23 | 3a752e4 | B1 report tables |
| 18:06:25 – 18:14:19 | train run at 50c15f2 | The only B1 train run. 50c15f2 is a later commit by another session; the fundcarry, movers, trendml and loader code is identical to 3a752e4 |
| 18:16:34 – 18:22:35 | seen run at 6b569cd | The only B1 seen read, the same code (checked the same way) |
| about 18:28–18:37 | checks, committed in b6ac6ac (`src/lmap/fundcarry/checks.py`) | After-the-fact checks, reported and never scored: LUNA's zip, BTC twin vs carry (a) hedge size, NEAR's mark price. No B1 or A1 number changed |

## What this can't capture

- **Exchange failure** or frozen withdrawals (FTX, Nov 2022). This is the biggest risk of any carry book, and no backtest prices it.
- **Auto-deleveraging** in a crash can close the profitable short and leave the spot unhedged.
- **Crowding.** More capital in carry lowers funding. 2025–26 already paid 1–3% a year.
- **Cross or portfolio margin** would tie up less capital, a different account type. The isolated 2x book keeps only about 57% of its capital in the trade.
- **Fills.** A1's are 5m closes plus 1 bp, with no order-book history, which is fine for 10,000 USDT on these three coins and not for size.
- **Fees.** Today's VIP0 rates are used for every year, with no BNB discount.
- **Tax** isn't included.
- **Mark price.** B1 tests liquidation on the 1h last-price high, because Vision's movers panel has no mark klines for alts. Binance liquidates on the mark price, which follows a one-exchange wick less, so B1's liquidations (all on wicks) may be harsher than real ones. The pre-registration chose this on purpose as the conservative side. For NEAR's 15 Dec 2021 wick, the largest loss, the mark-price high was 13% above the liquidation price, so the same short would have been liquidated on the mark price as well.
- **Delisting exits.** Binance announces delistings days ahead, so a real book would close earlier and usually at a smaller basis than BNX's 18.5%. The registered rule closes at the last close.
- **Alt spot books.** No order-book history exists, so slippage on thin spot pairs is a model, checked here only by doubling it.

## Not tested

- **No independent review of B1's code.** No blind second read and no `local-review` pass. Nothing passed, so the challenge steps weren't triggered. The 6 B1 tests cover the `[tests]` items, not every path. For example, a resize after a delisting and a funding settlement at the fill hour run only on real data.
- **Four of five liquidations not checked against the mark price.** NEAR's, the largest, holds on the mark price. The mark files for LINA (Nov 2021), TRB (Dec 2023), BANANAS31 (Jul 2025) and HEMI (Sep 2026) are in data-plan batch b1, which another session is downloading under the owner's yes for that batch. Once they are on disk, `python -I -X utf8 -m lmap.fundcarry.checks mark-check` fills them in. Until then it is unknown whether those four wicks would have liquidated a real 2x isolated short.
- **A lower-turnover B (or A).** For example, holding a pick until it leaves the top 10, or a no-trade band. Designing it now would be fitted to this result, so it would be a new version, counted in the ledger, with only fresh data as evidence.
- **Real delisting dates.** Announcements weren't collected. The rule uses the last bar, and LUNA's 72-hour gap in Vision's own file counted as a stop.
- **The 2-month-window agreement check** of `CRITERIA.md` section 4 wasn't computed, as there is no live run.

## User stories

1. **The owner's first screen.** B1 by year against both twins and the 5% bar, with one verdict line (fail) and why, is at the top. A1's own screen follows below. Done.
2. **The reader's audit.**
   - fa7f629 and the amendments (1489116) are older than every B1 result file, and B1 has no parameter chosen on data.
   - 2025–26 is labelled seen, and all four runs are in `out/fundcarry_runs.jsonl`, each with its commit. Done.
3. **Synthetic tests.** `tests/test_fundcarry.py` runs offline in under a second and covers every `[tests]` item, B1's included. Done.
4. **Challenges written in advance.** They are in `[challenge]`. Nothing passed, so none ran, though the top-5 coins' share is reported anyway.

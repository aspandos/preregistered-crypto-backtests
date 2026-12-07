# Can pumps be predicted well enough to pay? (phase 2)

Paper research on public Binance Vision data. No account, no keys, no orders, and nothing here is advice to buy or trade anything. Derived figures: CC BY-NC-SA 4.0, credit Binance Vision.

Dumps, and the pump/dump watchlist (how many pumps and dumps a top-10 list caught, with its false alarms), are in `pumps/watchlist.md`.

- **Pre-registered** in `pumps/preregistration.toml` (commit 8d0b532, before any model was fitted). Amendments a1 and a2 correct times only; a3 changes the wording of one synthetic test. CRITERIA.md section 16 has the summary.
- **Phase 1**, the description of pumps on train, is in `pumps/anatomy.md`.
- **Code:** `src/lmap/pumps/` (`predict.py`, `book.py`, `run.py`), with 13 synthetic tests in `tests/test_pumps.py`.
- **Results:** `pumps/results_train.json` and `pumps/results_seen.json`. The tables come from `.venv\Scripts\python.exe -I -X utf8 -m lmap.pumps.report`.

## The answer in one screen

**No: not on train, and the model is a volatility screen.**

- **A model can point at coins more likely to pump, but only as well as "pick the most volatile coins".**
  - Each day at 00:00 UTC the model ranked the eligible coins by their chance of closing +50% higher within 24 h.
  - Its top 10 did so **0.61%** of the time in 2022–24. The base rate is 0.09%, so that is 6.5× (95% interval 5.4–7.9×).
  - That is about **one real pump per 165 picks**.
  - Ranking by the last 24 h volatility alone did the same: 0.60%, 6.4×.
  - The models leaned on volatility, the 7-day return, distance from the listing high and the volume trend. Phase 1 found these same inputs.
- **Buying the picks lost money, and no more or less than buying random coins.** Top 10 a day, 1,000 USDT each, 24 h hold, 2022–24, 10,941 trades:

  | Per trade, bp | Gross | Fees | Slippage | Funding | **Net (98.75%)** | 20 random coins the same day | Net − random coins (98.75%) |
  |---|---|---|---|---|---|---|---|
  | M50 top 10, 24 h hold (primary) | −11.3 | −10.0 | −11.1 | +9.4 | **−23.0** (−63.2, +16.2) | −22.0 | −1.0 (−25.7, +25.7) |

  - All four counted versions lost 23–30 bp a trade. 2023 was the only positive year, for three of them. Net minus the random-coin twin was −1 to −8 bp, and every interval spans zero.
  - The take-profit exit at +30% made it worse. Capping the rare big winners removes the trades that pay for the rest.
- **Gate: missed by all four versions.** The model's picks beat the base rate (G1 yes). But net was not positive in each of 2022, 2023 and 2024 (G2 no), and net minus random coins was not above zero (G3 no).
- **Timing is not the problem; selection is.** When a pick did pump, the +50% close came a median 16 h after the 00:00 entry, and none had already jumped 30% in the first hour. The loss comes from the other 99.4% of picks. Volatile coins pump more often, but they also fall more often, and on average the long earned nothing before costs.
- **Buying after the pump is detected is worse.** Buying the first close at +20% over 24 h and holding a day (CHASE20) lost **−51.9 bp a trade** after costs (−42.4 before), over 3,167 trades.
- **2025 – Oct 2026, read once, seen, not evidence:**
  - Pumps were 4× as common: a 0.35% base rate.
  - The top-10 picks closed +50% within 24 h 4.8% of the time, and the volatility screen 4.7%.
  - The 24 h books came out about zero (−0.7 bp a trade, interval −83 to +83). Price −28.5 bp and costs −31.5 were offset by +59 bp of funding paid to longs.
  - Without the ten best trades, the book lost about 29,000 USDT.
- **Versions tried in the project, with these:** 102 scored, 0 passed; 159 tries in all (`-m lmap.ledger`). This study adds 4 train-screen entries (tries 1 each) and 1 seen entry (tries 0) to `research/ledger.toml`. Train screens can't pass anything.

**In plain words:** with public price, volume and funding data, a pump is about 6× more likely in the most volatile coins than in an average coin, and that is all a model finds here. Buying those coins every day loses the fees and slippage, the same as picking coins at random. The few huge winners don't make up for the many coins that fall back. To do better, a model would need information that these candles don't hold: listing and news timing, open-interest build-ups, order-book thinness. Phase 1, section 8, lists them.

## 1. Picks: how often they really pumped (train walk-forward 2022–24)

The models are refitted each 1 Jan on every eligible coin-hour before it, purged so that no label window crosses the cutoff, and scored on that year's 00:00 rows. There are 1,095 days. The base rate is the share of all eligible coins at the same 00:00 rows (median 137–260 coins a day) that closed at least +X above the last close within 24 h.

| Picks a day | Scorer | +30% within 24 h: hit rate (base) | +50%: hit rate (base) | Lift at +50% (95%) | +100%: hit rate (base) |
|---|---|---|---|---|---|
| 10 | M50 model | 2.20% (0.40%) | 0.61% (0.09%) | 6.5× (5.4, 7.9) | 0.037% (0.006%) |
| 10 | M30 model | 2.32% (0.40%) | 0.60% (0.09%) | 6.4× (5.2, 7.8) | 0.046% (0.006%) |
| 10 | 24 h volatility alone | 2.19% (0.40%) | 0.60% (0.09%) | 6.4× (5.2, 7.7) | 0.046% (0.006%) |
| 20 | M50 model | 1.47% (0.40%) | 0.39% (0.09%) | 4.2× (3.6, 4.9) | 0.018% (0.006%) |
| 20 | M30 model | 1.59% (0.40%) | 0.40% (0.09%) | 4.3× (3.7, 4.9) | 0.027% (0.006%) |
| 20 | 24 h volatility alone | 1.59% (0.40%) | 0.43% (0.09%) | 4.6× (4.0, 5.2) | 0.027% (0.006%) |
| 50 | M50 model | 0.85% (0.40%) | 0.22% (0.09%) | 2.3× (2.1, 2.6) | 0.015% (0.006%) |
| 50 | M30 model | 0.96% (0.40%) | 0.24% (0.09%) | 2.5× (2.3, 2.8) | 0.016% (0.006%) |
| 50 | 24 h volatility alone | 0.95% (0.40%) | 0.23% (0.09%) | 2.4× (2.2, 2.7) | 0.011% (0.006%) |

- **M50** learns the +50% label, **M30** the +30% label. Both use the house numpy GBT with one fixed setting and no search: depth 3, 200 trees, learning rate 0.05, half-sample, at least 200 rows a leaf, 32 bins.
- **Their strongest inputs** (split gain share, 2024 fit):
  - M50: distance from the highest price since listing 0.11, 24 h volatility 0.10, distance from the 30-day high 0.08, 7-day return 0.08, 7-day / 30-day volume 0.07.
  - M30: 24 h volatility 0.28, then 7-day range, distance from the 30-day low and from the 30-day high, and the 7-day return.
- **A limit of the model, found while testing:** the GBT splits each input at 32 quantiles. It can't separate values finer than the top 1/32 of an input on its own, only through combinations. Pumps are rarer than that (0.09% of rows). A finer model might rank a little better, but it would still be ranking on the same inputs.

## 2. The four counted books (train walk-forward 2022–24)

Each pick is a long of 1,000 USDT at the 00:00 UTC open.
- **Costs:** 0.05% taker fee a side, plus the movers slippage model, 0.02% + 24 h volatility × √(1,000 / 7-day daily volume) a side. The median was 5.0 bp a side and higher for thin coins. Funding is paid or received at every settlement in the hold.
- **Exits:**
  - **H24** sells at the open 24 h later.
  - **TP** sells at the open after the first hourly close at +30% over the entry, otherwise at 24 h.
  - Every fill is at a bar open, so a gap fills at the open after it.
- **Twins:**
  - **Random coins:** 20 eligible coins drawn at random that same day, traded with the same rule.
  - **Direction:** the mean of a long and a short with the same entry and exit, which comes to minus the costs.
- **Intervals:** 98.75% (5% split over 4), from a 7-day block bootstrap over days.

| Version | Trades | Gross | Fees | Slippage | Funding | Net (98.75%) | Random-coin twin | Net − twin (98.75%) | Win / break-even | MDE80 |
|---|---|---|---|---|---|---|---|---|---|---|
| M50 top 10, 24 h hold (primary) | 10,941 | −11.3 | −10.0 | −11.1 | +9.4 | **−23.0** (−63.2, +16.2) | −22.0 | −1.0 (−25.7, +25.7) | 42% / 44% | 53 |
| M50 top 10, take profit +30% or 24 h | 10,941 | −16.2 | −10.0 | −11.1 | +7.9 | **−29.4** (−67.1, +8.0) | −22.1 | −7.3 (−28.8, +15.4) | 42% / 45% | 50 |
| M30 top 10, 24 h hold | 10,936 | −13.0 | −10.0 | −10.4 | +9.9 | **−23.5** (−64.9, +18.0) | −22.0 | −1.5 (−28.8, +27.6) | 42% / 44% | 55 |
| M30 top 10, take profit +30% or 24 h | 10,936 | −18.4 | −10.0 | −10.4 | +8.5 | **−30.3** (−70.1, +9.0) | −22.1 | −8.1 (−32.1, +17.7) | 42% / 44% | 52 |

| Version | 2022: net (net − twin) | 2023 | 2024 | Slippage × 2 | Max drawdown, not scored |
|---|---|---|---|---|---|
| M50 top 10, 24 h hold (primary) | −51.0 (+7.4) | +2.2 (−5.2) | −20.2 (−5.3) | −34.1 | 28,740 USDT (287% of 10,000) |
| M50 top 10, take profit +30% or 24 h | −66.1 (−8.2) | −2.8 (−9.5) | −19.5 (−4.3) | −40.5 | 36,455 USDT (365%) |
| M30 top 10, 24 h hold | −63.4 (−4.7) | +8.5 (+1.1) | −15.7 (−0.8) | −33.9 | 29,388 USDT (294%) |
| M30 top 10, take profit +30% or 24 h | −76.9 (−18.9) | +3.1 (−3.7) | −17.1 (−1.9) | −40.6 | 36,524 USDT (365%) |

| Version | G1 precision above base | G2 net > 0 each year | G3 net − random coins > 0 | G4 30+ trades a year | Gate |
|---|---|---|---|---|---|
| M50 top 10, 24 h hold (primary) | yes | no | no | yes | **missed** |
| M50 top 10, take profit +30% or 24 h | yes | no | no | yes | **missed** |
| M30 top 10, 24 h hold | yes | no | no | yes | **missed** |
| M30 top 10, take profit +30% or 24 h | yes | no | no | yes | **missed** |

- **Where the money went** (primary book, −25,153 USDT in all):
  - The five best coins made +10,582 USDT: UNFI +2,929, 1000BONK +2,250, 1000FLOKI +2,170, BLZ +1,902 and UXLINK +1,332.
  - The ten best trades made +12,537 USDT.
  - The other 10,931 trades lost about 37,700 USDT.
- **By coin size** (7-day volume terciles): the thinnest third lost −41.6 bp a trade, the middle −31.6 and the biggest third made +4.2. Thin coins pay the most slippage and fell more.
- **Funding was received (+9.4 bp a trade).** The picked coins often had negative funding, which a long collects. It didn't cover the price loss and the costs.
- **The take-profit exit** fired on 240 of 10,941 trades. It caps the rare large winners, and those are the trades that pay for the rest.
- **The drawdown** passed the 10,000 USDT capital within the period. A real account would have run out of margin.
- **Power:** MDE80 is about 50–55 bp a trade. A real edge of 20 bp a trade would usually not show here, but the point estimates sit next to random coins, not above them.

## 3. Reported, not counted

| Version | Trades | Gross | Net | Net − random coins |
|---|---|---|---|---|
| M50 top 20, 24 h | 21,885 | −6.2 | −23.0 | −1.0 |
| M50 top 20, TP | 21,885 | −8.3 | −26.0 | −3.9 |
| M50 top 50, 24 h | 54,713 | +0.9 | −19.6 | +2.4 |
| M50 top 50, TP | 54,713 | −0.3 | −21.2 | +0.9 |
| M30 top 20, 24 h | 21,881 | −8.7 | −24.3 | −2.3 |
| M30 top 20, TP | 21,881 | −11.9 | −28.4 | −6.3 |
| M30 top 50, 24 h | 54,711 | −0.2 | −19.6 | +2.3 |
| M30 top 50, TP | 54,711 | −2.2 | −22.1 | +0.0 |
| 24 h volatility screen top 10, 24 h | 10,939 | −15.7 | −27.5 | −5.5 |
| 24 h volatility screen top 10, TP | 10,939 | −21.5 | −34.7 | −12.6 |
| CHASE20: buy the first close at +20% over 24 h, hold 24 h | 3,167 | −42.4 | −51.9 (−173.5, +60.2) | direction twin −24.8 |

- **CHASE20 by year:** 2022 −128.9 bp a trade (718 trades), 2023 +5.4 (687), 2024 −42.9 (1,762). It received +15.3 bp of funding a trade and paid 14.8 bp of slippage: coins mid-pump trade thin and often have negative funding.
- **When a pick did pump** (M50 top 10, 67 picks in 3 years): the first +50% close came a median 16 h after the 00:00 entry (interquartile 13–21 h). None had already closed +30% in the first hour. Entering at 00:00 was early enough. Choosing the right coin was the problem.

## Seen period (2025 – Oct 2026): seen, not evidence

The seen read ran once, as registered and whatever the gate: 29 Nov 2026 from 17:52:01 to 18:09:40 UTC at commit bb4541d, logged in `out/pumps_seen_runs.jsonl`.
- The models were refit on 1 Jan 2025 and 1 Jan 2026 on everything before.
- The panel holds all 676 symbols through 31 Oct 2026, with no later bar.
- The all-trades analysis had already read this period in aggregate, so **nothing here is evidence**. It only shows whether the train picture held in the market of the screenshot coins.

**Pumps were far more common.** The base rate of a +50% close within 24 h was **0.35%** of eligible coins a day, against 0.09% in 2022–24. For +100% it was 0.074%, against 0.006%.

| Picks a day | Scorer | +30% within 24 h: hit rate (base) | +50%: hit rate (base) | Lift at +50% (95%) | +100%: hit rate (base) |
|---|---|---|---|---|---|
| 10 | M50 model | 10.73% (1.00%) | 4.81% (0.35%) | 13.6× (12.4, 15.0) | 1.256% (0.074%) |
| 10 | M30 model | 10.96% (1.00%) | 4.89% (0.35%) | 13.8× (12.6, 15.2) | 1.271% (0.074%) |
| 10 | 24 h volatility alone | 10.63% (1.00%) | 4.68% (0.35%) | 13.2× (11.9, 14.7) | 1.241% (0.074%) |
| 20 | M50 model | 8.23% (1.00%) | 3.44% (0.35%) | 9.7× (9.0, 10.5) | 0.874% (0.074%) |
| 20 | 24 h volatility alone | 8.06% (1.00%) | 3.37% (0.35%) | 9.5× (8.7, 10.4) | 0.859% (0.074%) |
| 50 | M50 model | 5.10% (1.00%) | 1.95% (0.35%) | 5.5× (5.2, 5.8) | 0.445% (0.074%) |
| 50 | 24 h volatility alone | 5.05% (1.00%) | 1.87% (0.35%) | 5.3× (5.0, 5.6) | 0.457% (0.074%) |

| Version | Trades | Gross | Fees | Slippage | Funding | Net (98.75%) | Random-coin twin | Net − twin (98.75%) | Win / break-even | MDE80 |
|---|---|---|---|---|---|---|---|---|---|---|
| M50 top 10, 24 h hold (primary) | 6,680 | −28.5 | −10.0 | −21.5 | +59.2 | **−0.7** (−82.8, +83.3) | −36.7 | +36.0 (−40.7, +117.3) | 40% / 40% | 111 |
| M50 top 10, take profit +30% or 24 h | 6,680 | −43.7 | −10.0 | −21.4 | +43.6 | **−31.5** (−96.3, +33.6) | −37.7 | +6.2 (−55.2, +72.5) | 41% / 42% | 86 |
| M30 top 10, 24 h hold | 6,680 | −32.2 | −10.0 | −21.0 | +57.6 | **−5.5** (−93.2, +82.1) | −36.7 | +31.2 (−54.3, +114.0) | 39% / 40% | 117 |
| M30 top 10, take profit +30% or 24 h | 6,680 | −54.8 | −10.0 | −20.9 | +42.2 | **−43.4** (−114.4, +21.9) | −37.7 | −5.7 (−71.5, +60.1) | 40% / 42% | 90 |
| 24 h volatility screen top 10, 24 h (contrast) | 6,680 | −22.0 | −10.0 | −28.1 | +59.4 | **−0.7** (−83.7, +90.5) | −36.7 | +36.0 (−38.3, +117.0) | 39% / 39% | 117 |

| Version | 2025: net (net − twin) | Jan–Oct 2026 | Slippage × 2 | Max drawdown, not scored |
|---|---|---|---|---|
| M50 top 10, 24 h hold (primary) | −2.0 (+49.1) | +0.8 (+20.2) | −22.2 | 25,931 USDT (259%) |
| M50 top 10, take profit +30% or 24 h | −25.3 (+25.6) | −38.9 (−17.1) | −53.0 | 23,393 USDT (234%) |
| M30 top 10, 24 h hold | −12.4 (+38.7) | +2.8 (+22.2) | −26.5 | 24,966 USDT (250%) |
| M30 top 10, take profit +30% or 24 h | −31.3 (+19.6) | −58.0 (−36.2) | −65.1 | 31,082 USDT (311%) |

- **The picks hit far more often, but the price still fell on average.**
  - 322 of 6,690 top-10 picks closed +50% within 24 h, about 1 in 21. 84 closed +100%.
  - The average pick still lost −28.5 bp on price before costs.
- **Funding carried the 24 h books to about zero.** Longs on these coins received **+59 bp a trade** in funding over 24 h, because the shorts in them were paying heavily. That about covered the price loss and 31.5 bp of fees and slippage, for a net of −0.7 bp.
  - The take-profit versions leave a trade before most of its funding is paid and cap the winners. They lost 31–43 bp.
  - **That funding is a few squeezes, not a steady stream.** This was checked by hand after the seen read, on the volatility screen's book, which has the same net; it is an arithmetic check, not a new result.
    - The median pick paid 2.7 bp of funding.
    - The 13% of picks that received more than 1% carried all of the total.
    - The largest was MYXUSDT, entered 5 Aug 2025 00:00 UTC. Its funding sat at the −2% hourly cap for 16 of 24 hourly settlements. A long received 129% of its notional in one day, because funding is paid on the position's current value and the price rose +216% at the same time.
    - These are short squeezes of the kind phase 1 could only call "squeeze possible". They are the trades that held the book up.
- **The result rests on a handful of trades.** In the primary book the ten best trades made +28,767 USDT. The five best coins were ALPACA +7,809, MYX +7,641, PIPPIN +4,481, RAVE +4,018 and COAI +3,444. The book's total was −490 USDT, so **the other 6,670 trades lost about 29,000 USDT**.
- **The model is again a volatility screen.** Ranking by 24 h volatility alone gave the same picks' quality (4.68% against 4.81%) and the same net (−0.7 bp).
- **Random coins lost −36.7 bp a trade**, so the picks were +36 bp better than random. The interval runs from −41 to +117, and the volatility screen shows the same +36.
- **CHASE20** (buying the first +20% close and holding 24 h) lost **−73.6 bp a trade** over 5,668 trades. That is −86.5 before costs and funding, with +52.8 of funding received; 2025 −76.2, 2026 −70.6.
- **When a pick did pump:** the +50% close came a median 14 h after the 00:00 entry (interquartile 8–18 h). Only 1.2% had already closed +30% in the first hour.
- **Slippage was higher than in train:** a median 8.3 bp a side, against 5.0, because more of the picks were thin new coins.

**Reading it:** no version passed the train gate, so the registration proposes nothing forward ([after_gate]). The seen numbers don't change that. A net of about zero, held up by funding and ten trades, with an MDE80 of 111 bp, is not a result one could trade on. The funding pattern is worth noting, though. In 2025–26 the most volatile small coins paid longs about 0.6% a day, and the crowded-funding and carry studies only touched that unhedged. Any study of it would need its own registration, and fresh data after 31 Oct 2026 for evidence.

## What this does and doesn't show

- **Shows:** on Binance USD-M perps with at least 1M USDT a day, 2022–24, public candles, volume and funding rank pump chances only as well as recent volatility does. Buying the top-ranked coins daily for a day loses about the costs, the same as random coins.
- **Doesn't show:**
  - **Inputs the panel lacks.** Open interest and long/short ratios aren't on disk for alts, nor are order books, listings, announcements, unlocks or social data. A model with them might rank better; this one can't tell.
  - **Listing-week pumps.** Coins need 7 days of bars to be eligible.
  - **Shorts.** This study only goes long. The phase 1 after-pump table and the movers reversal books cover fading pumps: the price falls, but funding on shorts takes back much of it.
  - **Other holds and exits.** Only H24 and TP at +30% were registered; anything else would be a new version.
- **Next, if wanted:** a version with open interest (needs the alt `metrics` download, sized by the data-collection session and the owner's yes), or a version on listing-week coins. Each would need its own pre-registration. Both would be new tries, and the stop rule means any forward run is an unscored demo unless the owner amends it.

## Provenance

- **Pre-registration:** 8d0b532 at 17:38:49 UTC, before any fit. Amendments a1 and a2 correct its time; a3 is the test wording, committed with the code in 1504293. The code didn't change after that.
- **Train run:** 29 Nov 2026, 17:43–17:51 UTC, 478 s, at BelowNormal.
  - It recorded HEAD 3a752e4, another session's commit made while it ran; the pumps code was that of 1504293.
  - The "code_dirty" flag in `results_train.json` marks the then-uncommitted `report.py`, a table printer the run doesn't import.
  - Results were committed in bb4541d.
- **Seen read:** once, 17:52:01–18:09:40 UTC, started at bb4541d with a clean code tree, logged in `out/pumps_seen_runs.jsonl`.
  - The log row is written when the run ends, so a crash would have left no trace. A rerun without a reason is refused only once a row exists. This follows the project's lesson "log a held-out scoring at its start" only in part; fix it before any later seen command.
  - The result file's "commit" field (50c15f2) is HEAD at the end of the run, another session's commit.

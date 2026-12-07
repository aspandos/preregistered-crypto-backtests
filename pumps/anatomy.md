# Pump anatomy: when do small-coin pumps happen, and what comes before them? (phase 1, train 2020-11 to 2024)

Descriptive only, on public Binance Vision data. No trades, no accounts, and nothing here is advice to buy or trade anything. Derived figures: CC BY-NC-SA 4.0, credit Binance Vision.

## The answer in one screen

The owner asked on 29 Nov 2026 why and when pumps happen, and whether they can be predicted. A **pump** here is a coin whose hourly close is at least **+50% above its close 24 hours earlier** (the 24 h change on Binance's gainers list). The data is every Binance USD-M USDT perpetual trading at least 1M USDT a day, delisted coins included, Nov 2020 to Dec 2024. The rules were fixed in `pumps/anatomy_plan.toml` (commit 6cb27ff) before anything was counted.

- **How often:** 541 pumps on 215 coins in 4 years. 2021 had 227 of them. In 2022–24 it was about 1.5 per 1,000 coin-days, so with about 260 eligible coins a day in 2024, **one +50% pump every two to three days**. Any coin at any hour had a **0.12% chance** of closing +50% higher within the next 24 h (0.55% for +30%, 0.009% for +100%).
- **The week before a pump looks loud, not quiet.** Compared with the same coins at random times, pump coins were already moving.
  - 24 h volatility was 9.0% a day against 4.7%.
  - The 7-day price range was 49% against 24%.
  - Volume was rising: 7-day volume was 1.13× the 30-day level, against 0.84×.
  - They were younger: a median 181 days since listing, against 402.
  - The most volatile 10% of coin-hours had **5.5×** the base pump rate (0.67%). The quietest 10% had 0.1×.
- **The setup from the screenshots (quiet, low volume, negative funding) pumped less, not more.** Those coin-hours had a 0.03% chance of a +50% pump in the next 24 h, 0.28× the base rate (95% interval 0.06–0.57). Only 1% of the pumps started from it. Quiet alone: 0.36×. Negative funding alone: 1.28× (0.95–1.68), so it can't be told apart from no effect. Very negative and very positive funding both come with more pumps, because both come with volatile coins.
- **Time of day doesn't change the odds** of a pump in the next 24 h: 0.11–0.13% at every hour, and 0.10–0.15% on every weekday. Within a pump, though, the biggest hourly candle clusters at **00:00 UTC** (8% of pumps, against 4% if spread evenly) and **13:00–16:59 UTC** (29%, against 17%). Mondays have the fewest (11%, against 14%).
- **Most of the gain is given back.** From the close that first showed +50%:
  - the median coin was **−7% a day later**, and 68% were lower;
  - after 7 days, 61% had given back half the 24 h gain;
  - within 30 days, 46% were back at or below the pre-pump price.
  - The peak came a median 12 h after that close.
- **Catching it after it starts doesn't pay on average.** Of every coin that first closed +20% up on the day, 10% went on to +50%. Buying at the next open and holding 24 h made −0.5% on average **before** costs (median −2.6%; 38% ended higher). From +30%: 33% reached +50%, the mean was −0.4% and the median −3.8%. Pumps are rarely a single candle: 16% made half their move in one hour, and only 3% went from under +10% to +50% within one hourly bar. So the problem is not the speed. Most +20% days simply stop there.
- **Why they happen can't be read from price.** Listings, news, squeezes, market makers and token unlocks leave no label in candles and funding. Signatures only: 38% of pumps were market-wide days (BTC +5%, or 5+ coins pumping), 21% were rebounds after a fall of 20%+ in the week before, 18% started with negative funding (a squeeze was possible), 17% were volume-led and 9% were in a coin's first 30 days. 58% showed none of the one-candle, squeeze or volume-led shapes.

**What this means for prediction (phase 2):** the inputs that separate pump coins from ordinary hours are mostly volatility, range, rising volume, coin age and distance from the 30-day low. A model will therefore mostly pick coins that are already moving. Whether those picks earn more than they lose after costs is the open question. Phase 2 answers it in its own pre-registration, before any prediction is scored. **Result** (`pumps/report.md`): the model's top 10 picks a day pumped 6.5× the base rate in 2022–24, exactly as a 24 h volatility screen did, and buying them lost 23–30 bp a trade, the same as random coins. 2025 – Oct 2026 (seen, not evidence) came out about zero, carried by funding and a few trades.

## 1. How many pumps, and where

| Year | Coins eligible a day (median) | +30% pumps | +50% | +100% | +50% per 1,000 coin-days |
|---|---|---|---|---|---|
| 2020 (Nov–Dec) | 76 | 23 | 3 | 0 | 0.7 |
| 2021 | 114 | 711 | 227 | 21 | 5.6 |
| 2022 | 137 | 283 | 73 | 11 | 1.5 |
| 2023 | 180 | 270 | 79 | 4 | 1.2 |
| 2024 | 260 | 575 | 159 | 13 | 1.6 |
| All | | 1,862 | 541 | 49 | |

- **Eligible** means the coin had at least 150 of the 168 hourly bars before the decision hour, wasn't a stablecoin-like flat line, and traded at least 1M USDT a day over the last 7 days. These are the movers study's rules.
- 42 more +50% crossings happened on coins that weren't eligible; 41 of them were in the coin's first week after listing (2024 memecoin listings among them). They are counted, not studied, so **listing-week spikes are not in these numbers**.
- A coin's later closes at +50% within 7 days count as the same pump: 3,803 such closes were merged.
- At a 5M USDT a day floor, 535 of the 541 remain. Lowering the floor to 0.25M adds none: in these years almost no Binance USDT perpetual traded under 1M USDT a day outside its first week.
- The median pumping coin had 2 pumps in the 4 years, and the 90th percentile 5.
- **Bigger-volume coins pumped more often, not less.** Within the eligible coins, the top 10% by 7-day volume had a 0.26% chance of a +50% day, against 0.04% for the bottom 10%. Part of this is that volume follows activity: a coin that is moving trades more.
- The single largest move was UNFIUSDT on 7 Jun 2022: +465% in 24 h, most of it in one hour.

## 2. The week before: pump coins against the same coins at random times

Each pump is compared with 20 random hours of the same coin, each more than a week from any +30% move of that coin. The comparison starts at the **decision hour**: the start of the 24 h in which the pump happened. Every input is read from bars that had closed by then.

**AUC** is the chance that a pump coin shows a higher value than the same coin at a random time. 0.50 means no difference; above 0.5 means pumps come with higher values, below 0.5 with lower. Intervals are 95%, from a bootstrap over 7-day blocks of calendar days.

| Before the pump (decision hour) | Pump coins, median (IQR) | Same coins, random times, median (IQR) | AUC (95%) |
|---|---|---|---|
| Volatility, last 24 h (daily) | +9.0% (+5.9% to +14%) | +4.7% (+3.3% to +6.6%) | 0.80 (0.76, 0.84) |
| Volatility, 7 days (daily) | +8.6% (+6.2% to +13%) | +5.2% (+4.0% to +7.0%) | 0.78 (0.73, 0.83) |
| 7-day high/low range | +49% (+28% to +84%) | +24% (+17% to +35%) | 0.77 (0.72, 0.82) |
| Volatility, 30 days (daily) | +8.1% (+5.7% to +12%) | +5.7% (+4.4% to +7.4%) | 0.71 (0.65, 0.77) |
| Volatility 7 d / 30 d | 1.12 (0.88 to 1.40) | 0.90 (0.75 to 1.08) | 0.69 (0.63, 0.74) |
| 7-day / 30-day volume | 1.13 (0.81 to 1.69) | 0.84 (0.63 to 1.11) | 0.68 (0.65, 0.71) |
| Above 30-day low | +43% (+19% to +92%) | +23% (+12% to +40%) | 0.67 (0.61, 0.74) |
| Days since listing | 181 (56 to 477) | 402 (173 to 779) | 0.35 (0.30, 0.38) |
| Below the highest price since listing | −63% (−85% to −27%) | −81% (−92% to −58%) | 0.65 (0.61, 0.69) |
| Volatility 24 h / 7 d | 1.05 (0.83 to 1.45) | 0.89 (0.71 to 1.13) | 0.63 (0.59, 0.68) |
| Last 24 h volume / 7-day daily mean | 1.09 (0.76 to 1.66) | 0.87 (0.66 to 1.15) | 0.63 (0.59, 0.66) |
| Funding, 7-day mean (8 h rate) | +1.3 bp (+0.4 to +4.2) | +0.9 bp (+0.4 to +1.2) | 0.61 (0.55, 0.67) |
| Volume, 7-day daily mean (log10 USDT) | 7.78 (7.41 to 8.27) | 7.54 (7.18 to 8.01) | 0.61 (0.57, 0.64) |
| Funding, last (8 h rate) | +1.0 bp (+1.0 to +3.8) | +1.0 bp (+0.9 to +1.0) | 0.59 (0.54, 0.65) |
| Return, last 7 days | +4.9% (−12% to +23%) | −1.2% (−9.1% to +6.6%) | 0.59 (0.48, 0.69) |
| Volume rank (1 = biggest) | 69 (32 to 110) | 89 (47 to 136) | 0.41 (0.38, 0.45) |
| BTC return, last 24 h | −0.3% (−3.4% to +1.5%) | +0.1% (−1.2% to +1.6%) | 0.44 (0.36, 0.51) |
| Share of coins up over 24 h | 38% (8% to 77%) | 48% (14% to 85%) | 0.44 (0.36, 0.50) |
| Funding change over 24 h | +0.0 bp (−1.8 to +1.0) | +0.0 bp (−0.2 to +0.2) | 0.47 (0.44, 0.50) |
| Below 30-day high | −18% (−40% to −9.5%) | −22% (−33% to −13%) | 0.52 (0.42, 0.60) |
| Return, last 24 h | +0.4% (−6.7% to +6.2%) | −0.1% (−3.0% to +2.7%) | 0.51 (0.42, 0.59) |
| Funding interval (h) | 8 (8 to 8) | 8 (8 to 8) | 0.51 (0.47, 0.53) |
| BTC return, last 7 days | +0.8% (−6.6% to +8.7%) | +0.6% (−3.1% to +5.2%) | 0.50 (0.38, 0.59) |

- **Funding changes over 24 h** are spread wider before pumps (−1.8 to +1.0 bp against −0.2 to +0.2) but not shifted. Funding moves more when the price moves more, in either direction.
- The last 24 h return has no median shift, but both tails matter. See the next table.

## 3. Base rates: the chance of a +50% day by each input

Every eligible coin-hour (6.2 million) is sorted into ten equal groups by each input. Each cell is the share that closed at least +50% above the last close within the next 24 h. The base rate is 0.12%.

| Input | Lowest 10% | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Highest 10% | Top / base |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Volatility, last 24 h | 0.01% | 0.03% | 0.04% | 0.04% | 0.04% | 0.05% | 0.07% | 0.10% | 0.17% | 0.67% | 5.5× |
| Volatility, 7 days | 0.02% | 0.03% | 0.04% | 0.05% | 0.05% | 0.08% | 0.09% | 0.11% | 0.18% | 0.55% | 4.6× |
| 7-day high/low range | 0.02% | 0.05% | 0.04% | 0.04% | 0.06% | 0.07% | 0.08% | 0.11% | 0.18% | 0.55% | 4.5× |
| Return, last 7 days | 0.14% | 0.04% | 0.04% | 0.05% | 0.05% | 0.06% | 0.07% | 0.09% | 0.12% | 0.55% | 4.6× |
| Above 30-day low | 0.02% | 0.04% | 0.05% | 0.07% | 0.05% | 0.07% | 0.09% | 0.12% | 0.17% | 0.52% | 4.3× |
| Return, last 24 h | 0.19% | 0.06% | 0.06% | 0.05% | 0.05% | 0.05% | 0.06% | 0.08% | 0.12% | 0.49% | 4.0× |
| Last 24 h volume / 7-day mean | 0.06% | 0.07% | 0.07% | 0.07% | 0.09% | 0.09% | 0.09% | 0.09% | 0.13% | 0.45% | 3.7× |
| 7-day / 30-day volume | 0.07% | 0.06% | 0.04% | 0.05% | 0.05% | 0.07% | 0.08% | 0.12% | 0.15% | 0.44% | 3.7× |
| Below the highest price since listing | 0.09% | 0.09% | 0.06% | 0.09% | 0.08% | 0.08% | 0.09% | 0.10% | 0.13% | 0.40% | 3.3× |
| Funding, 7-day mean | 0.22% | 0.07% | 0.06% | 0.05% | 0.05% | 0.04% | 0.04% | 0.13% | 0.18% | 0.37% | 3.0× |
| Volatility 7 d / 30 d | 0.06% | 0.05% | 0.05% | 0.08% | 0.05% | 0.08% | 0.09% | 0.12% | 0.18% | 0.37% | 3.1× |
| Days since listing | 0.34% | 0.18% | 0.15% | 0.10% | 0.14% | 0.06% | 0.14% | 0.06% | 0.11% | 0.09% | 2.8× (youngest) |
| Volume, 7-day daily mean | 0.04% | 0.07% | 0.09% | 0.10% | 0.12% | 0.11% | 0.13% | 0.14% | 0.16% | 0.26% | 2.1× |
| BTC return, last 7 days | 0.18% | 0.07% | 0.09% | 0.10% | 0.09% | 0.08% | 0.08% | 0.11% | 0.14% | 0.26% | 2.1× |
| BTC return, last 24 h | 0.21% | 0.10% | 0.11% | 0.10% | 0.10% | 0.10% | 0.10% | 0.11% | 0.11% | 0.17% | 1.8× (lowest) |

Group edges for the main rows:
- 24 h volatility: the top 10% is above 10% a day.
- 7-day range: the top 10% is above 58%.
- 7-day return: the bottom 10% is below −17% and the top 10% above +19%.
- Days since listing: the youngest 10% is 6 to 61 days.
- 7-day mean funding: the bottom 10% is below −0.8 bp per 8 h and the top 10% above +3.5 bp.

Both tails of the 7-day return, the 24 h return, funding and BTC's move carry more pumps. These are rebounds after falls and continuations after rises. The lowest group of BTC's 24 h return (a market drop) has 1.8× the base rate.

**By year** (the share of coin-hours followed by a +50% close within 24 h): 2021 0.30%, 2022 0.09%, 2023 0.07%, 2024 0.10%.

## 4. The setups from the screenshots, and how often a quiet coin pumps

| Setup at the decision hour | Share of coin-hours | +30% within 24 h | +50% | +100% | Lift at +50% (95%) | Share of +50% pumps that had it |
|---|---|---|---|---|---|---|
| Any eligible coin-hour (6,212,952) | 100% | 0.55% | 0.12% | 0.009% | 1.0× | 100% |
| Quiet: 7-day volatility ≤ 75% of the 30-day, 7-day move within ±10% | 15.4% | 0.18% | 0.04% | 0.006% | 0.36× (0.24, 0.53) | 6% |
| Quiet + low volume (7-day volume ≤ 80% of the 30-day) | 13.3% | 0.17% | 0.04% | 0.003% | 0.36× (0.22, 0.53) | 5% |
| Quiet + low volume + negative funding (7-day mean) | 1.8% | 0.13% | 0.03% | 0.000% | 0.28× (0.06, 0.57) | 1% |
| Negative funding alone (7-day mean) | 17.1% | 0.75% | 0.16% | 0.015% | 1.28× (0.95, 1.68) | 21% |

- **How often a quiet coin pumps in the next 24 h:** 0.04% of quiet coin-hours, about 1 in 2,500, against 1 in 830 for any coin-hour.
- The shape on the daily chart (weeks of flat trading, then one huge candle) does happen. But on train it is the minority: 6% of +50% pumps started from a quiet week.
- The funding-change study (`fundchg/report.md`) found the same: after sharp negative funding drops on small coins, a +20% high within 24 h came 2.6% of the time, against 1.9% after any settlement.

## 5. After the pump

| From the close that first showed +X | +30% | +50% | +100% |
|---|---|---|---|
| Pumps | 1,862 | 541 | 49 |
| Highest close in the next 24 h, median (90th percentile) | +6% (+26%) | +6% (+30%) | +9% (+46%) |
| Return after 1 h, median (share lower) | −1% (58%) | −1% (60%) | −2% (61%) |
| Return after 24 h, median (share lower) | −4% (63%) | −7% (68%) | −12% (65%) |
| Return after 72 h, median (share lower) | −4% (61%) | −10% (66%) | −17% (65%) |
| Return after 7 days, median (share lower) | −4% (56%) | −9% (62%) | −23% (65%) |
| Gave back half the 24 h gain within 1 day | 23% | 20% | 23% |
| … within 3 days | 48% | 45% | 41% |
| … within 7 days | 62% | 61% | 59% |
| … within 30 days | 81% | 79% | 77% |
| Back to the pre-pump price within 3 days | 10% | 8% | 2% |
| … within 30 days | 52% | 46% | 30% |

- **The mean is less negative than the median:** −2.6% after 24 h and +0.7% after 7 days, for the +50% pumps. A few pumps kept running a long way, and they pull the mean up. A short after a pump therefore loses big on a few coins, and it pays funding while that funding is high. The movers study's reversal books (`movers/report.md`) found the same: gainers fell after selection, but a short on them paid about as much funding as the fall gave.
- The highest close came a median 12 h after the first +50% close (interquartile 1 to 39 h). It was a median +73% above the pre-pump price.

## 6. Can a pump be caught after it starts?

**Hindsight view, only coins that did reach +50%.**
- The first +10% close came a median 15 h before the +50% close, and the first +20% close 10 h before.
- Only 2.6% went from under +10% to +50% within one hourly bar.
- So most pumps give hours of warning, if one knew which +10% move would continue.

**Fair view, every first +10/20/30% close, pump or not** (added after the first run as amendment a1, because the view above is hindsight):

| First close at +D over 24 h (pump or not) | Cases | Went on to +50% within 24 h | Further +20% within 24 h | 24 h hold from the next open, before costs: mean (median) | Share up |
|---|---|---|---|---|---|
| +10% | 15,448 | 2.0% | 4.1% | +0.1% (−0.7%) | 45% |
| +20% | 4,819 | 10.2% | 9.5% | −0.5% (−2.6%) | 38% |
| +30% | 1,862 | 33.0% | 16.5% | −0.4% (−3.8%) | 36% |

Buying a coin because it is already up 20–30% on the day loses on the median trade. The few that keep running only bring the average to about zero, and that is before fees, slippage and funding. This is the hourly version of the movers study's momentum books, which also lost.

## 7. Shapes (signatures, not causes)

| Signature (+50% pumps, train) | Share | Of those, back to the pre-pump price within 72 h (others) |
|---|---|---|
| Market-wide: BTC +5% over the same 24 h, or 5+ other coins pumped within a day | 38% | 11% (6%) |
| Rebound: the coin had fallen at least 20% in the week before | 21% | |
| Squeeze possible: funding was negative (shorts paying) at the start | 18% | 10% (7%) |
| Volume-led: volume in the 24 h before was at least 2× the 7-day mean | 17% | 7% (8%) |
| One candle: the biggest 1h bar made at least half of the 24 h move | 16% | 13% (7%) |
| Young: listed 30 days or less before | 9% | 2% (8%) |
| Round trip: back to the pre-pump price within 72 h | 8% | |
| None of one candle, squeeze possible, volume-led | 58% | |

- **Market-wide days carry many of the biggest pumps.** On 20 May 2021, the day after the May 2021 crash, SUSHI, DGB, XLM, DENT, OGN, ICP, 1INCH and ALPHA each closed +85% to +125% over 24 h. Those were rebounds from the crash, not coin-specific news.
- **The biggest candle's hour, over all pumps:** 00:00 UTC had 8%, and 13:00–16:59 UTC 29% (17% if spread evenly). Without the market-wide pumps: 8% and 26%.
  - 00:00 UTC is when the daily candle and the 00:00 funding settlement turn over.
  - 13:00–16:59 UTC covers the US market open.
  - These are associations: the cause can't be seen here.
- **By weekday:** Monday 11% of bursts, Wednesday 20%. Without the market-wide pumps, Monday 9% and every other day 14–16%.

## 8. What price data can't show, and what would be needed

- **The cause.** Binance listing or futures-launch announcements, exchange news, token unlocks, project news, social media campaigns, low-float market-maker activity and coordinated pump groups leave no label in candles or funding.
  - This study can only sort pumps by their signature: market-wide or alone, rebound or not, one candle or gradual, negative funding before or not, volume ramp or not.
  - A cause needs an outside source of dated events, for example Binance's announcement archive or a token-unlock calendar. That would need the owner's OK, a check of the source's terms (scraping and reuse), and no paid data.
- **Open interest and long/short ratios.** A real squeeze shows open interest building while funding goes negative, then falling as shorts close. Binance Vision publishes this per coin (`metrics`), but only BTC's is on disk.
  - The data-collection session is sizing that download; this study asked it, and downloaded nothing.
  - With it, the "squeeze possible" signature (18%) could be split into squeezes and non-squeezes.
- **Order books and the size of trades.** Thin books make pumps cheap to start. Book depth (`bookDepth`) and trade files exist on Vision, but not on disk for alts.
- **Listing-week pumps.** Coins in their first 7 days are left out (at least 150 hourly bars are needed for the inputs), so the listing spike on the owner's chart is outside this study.
- **The 2025–26 market.** The screenshot coins (FIGHT, EVAA, ICNT, ROBO, TAG) were listed in 2025–26, when Binance listed far more small coins (the movers study counted a median 253 eligible coins a day in the test years, against 141 in train). This report reads only 2020-11 to 2024. Phase 2 reads 2025 – Oct 2026 once and labels it seen, so it will show whether the picture held.

## Method notes

- **Data:** the movers panel (`lmap.movers.data.load('2024-12-31')`): Binance Vision monthly 1h klines and funding files for 387 symbols with files up to Dec 2024. It holds no bar or settlement after 31 Dec 2024. Zero-trade bars are missing.
  - Large hourly moves were checked by hand: LUNA, ANC and FTT in 2022, SUSHI in May 2021, UNFI and FIO. They are real market events, not bad ticks.
- **Inputs** at a decision hour read only bars that closed before it, and funding settled strictly before it. Synthetic tests check this: `tests/test_pumps.py`, `.venv\Scripts\python.exe -I -X utf8 -m pytest -q tests/test_pumps.py`.
- **Pump event:** the first hourly close with C[t] / C[t − 24] − 1 ≥ X. The coin must be eligible at the decision hour t − 23, and later closes within 168 h are merged into the same event.
- **Label for base rates:** the highest close in the next 24 h at least X above the last close.
- **Intervals:** 95%, moving-block bootstrap over calendar days (7-day blocks). They are 2,000 reps for setups and 300 for AUC.
- **Not studied:** pumps on coins under 1M USDT a day, listing-week pumps, and anything after 2024.
- **Code:** `src/lmap/pumps/` (`features.py`, `anatomy.py`, `tables.py`). Run `.venv\Scripts\python.exe -I -X utf8 -m lmap.pumps anatomy` (about 2 minutes at BelowNormal; it writes `pumps/anatomy.json`), then `-m lmap.pumps.tables` for the tables.
- **Plan:** `pumps/anatomy_plan.toml`, commit 6cb27ff, before any count. Amendment a1 (commit after the first run) added the fair "catch it" table, the rebound signature and the burst hours without market-wide days; no definition changed.

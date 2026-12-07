# Risk brake on BTC and ETH: report

3 Dec 2026. A paper backtest on public Binance Vision data. It is not advice to buy or sell anything. Every history number here is **not evidence**: the price path was known before the rules were written, so the verdict comes only from 52 forward weeks starting Monday 7 Dec 2026. Full tables: [tables.md](tables.md). Rules: [preregistration.toml](preregistration.toml) and [forward/preregistration.toml](forward/preregistration.toml). Load check: [loadcheck.md](loadcheck.md).

## In one screen

The book holds spot BTC and ETH, half each, in coins or in USDT cash. Every day at 00:00 UTC one brake level for the whole book is set: full, half or cash. The fills happen an hour later. The level comes from eight 7-day readings in five families: candles (volatility), futures (open interest, crowding, taker selling), book depth, premium, and spot gaps. Each reading is ranked against its own past year. **VOL** uses the candles only. **ALL** uses all five families. **EARNED** adds a family only after it has earned its place on past data at a 1 Jan refit. Each coin also has a stop 25% under its average fill price. All numbers are **after measured costs**: the 0.10% fee, plus the half-spread and depth walk from the perpetual's order book (standing in for spot), with a 2 bp floor where nothing was measured and a flat 0.12% a side before 2023.

| Book | Train (Sep 2021 – Dec 2024): return a year | Train: worst drop | Seen (2025 – Oct 2026): return a year | Seen: worst drop | Read (not evidence) |
|---|---|---|---|---|---|
| **VOL** | −4.6% | 73.2% | −5.6% | 55.6% | fail / fail |
| **ALL** | −1.8% | 68.2% | −8.9% | 50.2% | fail / fail |
| **EARNED** | −3.4% | 73.2% | −5.6% (same as VOL) | 55.6% | fail / fail |
| Hold 50/50 BTC/ETH | +9.0% | 77.5% | −16.1% | 60.6% | benchmark |
| Hold BTC | +19.5% | 77.2% | −10.8% | 53.7% | benchmark |
| Hold ETH | −4.5% | 81.3% | −21.8% | 69.1% | benchmark |
| Random brake (VOL's levels on shuffled days, 1,000 draws) | +11.2% | 67.2% (median) | −9.8% | 54.9% (median) | the twin |
| Level fixed at full (only the band and the stop act) | +19.0% | 68.5% | −11.9% | 58.2% | reported |
| Slow trend V1, same weeks | +7.9% | 40.4% | +1.7% | 25.6% | reported |
| Cash (USDT, 0%) | 0% | 0% | 0% | 0% | benchmark |

- **Did it beat cash?** No. All three lost money in both periods. On train they lost 2–5% a year while holding made +9%.
- **Did it fall less than holding?** A little, not enough. Check 2 asks for at most ¾ of holding's worst drop. That bar was 58.2% on train, and the brakes fell 68–73%. On seen it was 45.5%, and they fell 50–56%.
- **Was it timing?** On train, no. The same levels placed on random days made about +11% a year, 10–11 points more than the rule. On seen, VOL beat its random twin by +7.3% a year, but the interval (−14% to +27%) can't tell that from luck.
- **Why did it lose on train?** The brake cut after a crash had started (LUNA, 11 May 2022; FTX, 9–10 Nov 2022) and bought back higher. With the level fixed at full, the same book made +19.0% a year; the brake's cuts took VOL down to −4.6%.
- **Did the extra data add anything beyond volatility?** No sign of it. ALL against VOL: "can't tell" on train (+2.6% a year, interval −9.0% to +15.6%) and "no sign" on seen (−4.2% a year). EARNED took in only the spot family, and only for 2024. Nothing earned a place for 2025 or 2026, so on seen EARNED is VOL.
- **Slow trend V1** did better than all three brakes over the same weeks, in both periods: a higher return and a much smaller drop.

**In short:** as a read on known history, all three brakes fail in both periods. They gave up much of 2023 and 2024 (VOL +65% and +46% against holding's +124% and +91%) and cut too late in the 2022 crashes to make it back. This decides nothing; the forward year is the test. Unless the brake behaves differently there, the likely forward verdict is a fail.

![The three brakes against holding, train, after costs](charts/train_brakes_vs_hold.png)

![The three brakes against holding, 2025 – Oct 2026, seen](charts/seen_brakes_vs_hold.png)

On the seen chart EARNED lies on top of VOL, because no family earned a place for those years.

## The four checks, as a read

A version passes only if all four hold. It fails if it loses money (return a year ≤ 0), or if check 2 or check 3 is missed. Otherwise it is inconclusive. The intervals are 98.33% wide (three versions), from a moving-block bootstrap with 13-week blocks and 10,000 draws.

| Version | Period | 1. beats cash (low end of interval) | 2. drop ≤ ¾ of holding's | 3. return per drop ≥ holding's | 4. rule − random twin, % a year | Read |
|---|---|---|---|---|---|---|
| VOL | train | no (−53.4%) | no (73.2% vs 58.2%) | no (−0.06 vs 0.12) | no (−11.4%; −31.3 to +5.2) | fail |
| ALL | train | no (−47.6%) | no (68.2%) | no (−0.03) | no (−10.1%; −26.5 to +4.0) | fail |
| EARNED | train | no (−52.7%) | no (73.2%) | no (−0.05) | no (−10.7%; −30.3 to +5.7) | fail |
| VOL | seen | no (−57.9%) | no (55.6% vs 45.5%) | yes (−0.10 vs −0.27) | no (+7.3%; −14.3 to +26.9) | fail |
| ALL | seen | no (−57.3%) | no (50.2%) | yes (−0.18) | no (+3.6%; −12.0 to +32.4) | fail |
| EARNED | seen | = VOL | = VOL | = VOL | = VOL | fail |

On seen, check 3 passes only because holding lost even more per unit of drop. The smallest effect these weeks could have shown with 80% power is large: an annual Sharpe of about 1.8 (train) and 2.7 (seen) for check 1, and 21–30% a year for check 4. A real but modest edge would not show up in either period.

## The house research rules

| Rule | What this study shows |
|---|---|
| Costs from measured order books | Costs were VOL 0.95% a year on train (fitted half-spreads 0.53, flat pre-2023 0.40, measured 0.02) and 1.03% a year on seen (fitted 0.87, 2 bp floor 0.16). That is about 32–38 fills a year. Doubling costs moves VOL by about 1 point a year. The signal-time spread stress (half-spread ×1.7 and ×2.5) changes nothing to 0.1 point, because it applies only to measured half-spreads and almost every fill used a fitted one. |
| Most one trade may lose | The stop at 25% under the coin's average fill price, on a coin's half of the book. Stop exits ran −22.7% to −37.3% after costs on train (the worst was ETH on 14 Jun 2022: the stop is checked once a day, so a fast fall can pass the line before it acts) and −24.7% to −27.4% on seen. VOL stopped 6 times on train and 4 times on seen, all ETH on seen. |
| Largest share for one coin | Fixed by design at half the book a coin. The top coin made 51–53% of the fills. The bigger coin's share of profit was 88% (train) and 95% (seen) for VOL, and 64% / 56% for ALL. |
| Worst drop against buy-and-hold | In the table above: train 68–73% against 77.5%, seen 50–56% against 60.6%. |
| Return against cash | Negative in both periods. Paying 4% a year on the cash part would lift VOL to −3.7% (train) and −4.9% (seen). |
| Random twin | Check 4 above: the brake's levels kept, its days shuffled in a circle, 1,000 draws. |
| 5 best and 5 worst | VOL's whole train result was a small loss, so a few weeks dominate it. The 5 best weeks were worth about 5 times the period's whole log return, and the 5 worst about 6.6 times. Across brake episodes (runs of days below full, valued against the level fixed at full), the 5 worst made up 103% of the episode loss on train (sum −0.69 in log terms). On seen the episodes summed to +0.12, and the 5 best made up 2.5 times that. |

## Other checks (reported, decide nothing)

- **Decision hour.** Deciding at 06:00, 12:00 or 18:00 UTC instead of 00:00 made VOL worse in both periods: train −5.5% to −6.6% a year (against −4.6%), seen −12.1% to −12.3% (against −5.6%). On seen, the registered hour is on the lucky side.
- **Each coin alone** (one-coin book, band 0.20): on train, BTC made +3.1% a year with VOL against +19.5% for holding BTC, and ETH made −13.2% against −4.5%. On seen, BTC made −6.5% against −10.8%, and ETH −9.4% against −21.8%.
- **Per year (VOL against holding):** 2022 −61% against −66%; 2023 +65% against +124%; 2024 +46% against +91%; 2025 +2% against −14%; 2026 to Oct −11% against −15%.
- **The readings.** The spot gaps move with volatility (rank correlation 0.61–0.70 with candles), so the spot family mostly repeats what VOL already knows. The book family was in the score on only 125 train days: the depth tables start in 2023, and a family needs most of a year of ranks before it counts. The brake sat at full on 67–77% of days, at half on 17–23% and in cash on 5–14%.
- **EARNED refits.** A family earns its place at a 1 Jan refit if the pair (candles + that family) beats VOL on both return and worst drop, in both halves of a window of at least 730 in-score days, using data before that 1 Jan only. Spot earned a place for 2024. Futures, premium and spot were candidates for 2025 and 2026 and failed. Book never had 730 days. The full refit table is in [tables.md](tables.md).

## Record (for a reader checking that nothing was tuned)

| When (UTC, 3 Dec 2026) | Commit | What |
|---|---|---|
| 18:13:45 | 58968e9 | Pre-registration of the three versions, the four checks and the forward run, before any signal file was opened (the owner's yes) |
| 18:24:18 | 1262493 | Load check: columns, gaps, duplicates and units only, no reading computed. Amendment 2: how the code reads 12 points the text leaves open, with no rule changes |
| 18:34:48 | 268d95c | Code and 34 synthetic tests (no lookahead for every reading, rank, score, threshold, level, refit and stop; a planted effect is found; pure noise is not) |
| 18:34:52 – 18:36:06 | – | Train run once at 268d95c; `out/riskbrake_runs.jsonl` has one started and one finished line |
| 18:36:53 | 3fbb06d | Train results, run log, ledger entry `riskbrake/train` (train-screen, tries 3) |
| 18:37:07 | 53d0ab5 | Report tables and charts code, from the committed result files (no new numbers) |
| 18:37:08 – 18:37:47 | – | Seen read once at 53d0ab5, all three versions together; run log started and finished lines |
| this commit | – | Seen results, ledger entry `riskbrake/seen` (tries 0), tables, charts and this report |

- Nothing was chosen from either period. The three versions, the readings, the thresholds, the stop and the checks were fixed before any reading existed. The only data-driven choice, which families EARNED uses, is made by a fixed rule from data before each 1 Jan.
- One loader bug was found and fixed during the load check, before any reading: premium-index bars at or below zero were dropped as bad prices. The premium is a signed spread, so they are now kept ([loadcheck.md](loadcheck.md)).
- What can't be removed: the analyst knew both coins' 2021–2026 path and slow trend's results on it ([preregistration.toml](preregistration.toml), disclosure).
- The ledger counts **113 versions scored, 178 tries in all** (37 train-screen entries, 39 families), and none has passed on held-out data. At that many tries, the chance of at least one lucky pass is up to 63%. This study adds 3 tries (train) and 0 (seen). The ledger's "trades" field for this study is the fills of all three versions added together (311 on train, 193 on seen).

## Forward run

All three versions run forward on paper from the decision on Monday 7 Dec 2026 00:00 UTC, whatever train and seen showed. A demo of the first 7 weeks (decisions 7 Dec 2026 to 18 Jan 2027) goes next to slow trend's on 27 Jan 2027, marked "demo, not a verdict". The verdict comes once, on or after 7 Dec 2027, after 52 weeks, with 4-week bootstrap blocks. The three versions count as one test toward the project's stop rule. The forward code, its weekly task and the data top-up (BTC and ETH only, under the owner's yes) are the next step.

## Checked against the four user stories

1. **The owner opens this file and sees, on the first screen, each brake's return a year and worst drop on train and seen, next to holding, cash, the random twin and slow trend V1, all after measured costs and marked "not evidence", plus one line on the extra data.** Met: the first table and the "extra data" bullet.
2. **A reader finds a commit dated before any signal file was opened, three versions, the earning rule, and a run log showing 2025 – Oct 2026 was read once.** Met: the Record section, `out/riskbrake_runs.jsonl` (one started and one finished line for each period) and [preregistration.toml](preregistration.toml).
3. **On 27 Jan 2027 the final report shows 7 forward weeks next to slow trend's, marked "demo, not a verdict".** Not yet: the forward run is the next step.
4. **A weekly run tops up the forward files under the owner's yes and writes one screen: the level now, which readings are high, the paper book against holding, no verdict.** Not yet: same next step, then the owner's yes and their task registration.

## Not tested

- **Forward weeks:** none exist yet. The first decision is Mon 7 Dec 2026.
- **Real spot costs:** the perpetual's order book stands in for spot, and fills are assumed at the 01:00 open. Costs before 2023 are a flat 0.12% a side. The spread stress hardly applies, because almost no fill used a measured half-spread.
- **Data gaps:** the taker ratio is empty from 31 Dec 2021 to 8 May 2022, the long/short ratio from 31 Dec 2021 to 18 Jan 2022, and book depth from 16 Apr to 18 May 2025. On those days the affected readings drop out under the registered rules.
- **Other parameters:** other windows, thresholds, levels, stops or coin splits were deliberately not tried. Each would be a new version.
- **Exchange and money risks:** exchange failure, frozen withdrawals, a USDT de-peg and tax aren't modelled.
- **Review:** no blind code review or `local-review` was run. The house rule runs them after a pass, and nothing passed. The 34 synthetic tests are the only check of the code.
- **History depth:** one market path. The intervals use 13-week blocks over it, and the random twin uses 1,000 shifts of it.

Derived statistics and charts: CC BY-NC-SA 4.0, credit Binance Vision.

# Slow trend on BTC and ETH: report

29 Nov 2026. This is a paper backtest on public Binance Vision data. It is not advice to buy or sell anything. Full tables are in [tables.md](tables.md). The rules are in [preregistration.toml](preregistration.toml) (CRITERIA.md section 19).

## In one screen

The book is spot BTC and ETH, half each, long or in USDT cash. It decides every Monday and fills an hour later. All numbers are **after costs**: 0.10% fee plus 2 bp slippage a side.

| Book | 2018–2024: return a year | 2018–2024: worst drop | 2025–Oct 2026: return a year | 2025–Oct 2026: worst drop | Verdict (2018–2024) |
|---|---|---|---|---|---|
| **V1** (primary: three trend votes, volatility-sized) | **+32.5%** | **40.7%** | **+1.7%** | **25.6%** | **inconclusive** |
| V2 (V1 without the sizing) | +44.6% | 51.2% | +7.8% | 29.7% | fail |
| V3 (200-day average) | +35.1% | 65.1% | −3.0% | 25.1% | fail |
| V4 (6-month return) | +28.4% | 64.5% | −16.1% | 33.7% | fail |
| Hold 50/50 BTC/ETH | +30.1% | 81.5% | −16.1% | 60.6% | benchmark |
| Cash (USDT) | 0% | 0% | 0% | 0% | benchmark |

- **Did it beat cash?** On 2018–2024 every variant ended far above cash. V1 made +32.5% a year. But none clears its 98.75% interval: V1's runs from −6.8% to +106% a year. A few years of crypto swings can't tell a real edge from luck at that level.
- **Did it fall less than holding?** Yes, by a lot. V1's worst drop was 40.7% against holding's 81.5%. In 2018 V1 lost 17% while holding lost 76%; in 2022, 28% against 66%. V1 passes the "at most half of holding's drop" check by only **0.09 points** (40.67% against 40.76%). At double costs (40.9%), or deciding on Friday, Saturday or Sunday (44–45%), it would miss.
- **Was the drop paid for?** Yes. V1 earned 0.80 a year per unit of worst drop, against holding's 0.37.
- **Was it timing, or just holding less?** Not shown. V1 beat the same exposure placed at random weeks by +12.8% a year, with an interval of −6.6% to +37%. Most of the smaller drop comes from being only 35% invested on average. Placed at random weeks, that exposure dropped 47% on average (5th–95th percentile 33–59%). V1's 40.7% is better than average but inside that range.
- **2025 to Oct 2026 (seen, not evidence):** holding lost 16% a year and fell 61%. V1 was about flat (+1.7% a year) and fell 26%. That market path was known before this study, so it decides nothing.
- **Costs barely matter here.** V1 makes about 24 trades a year and pays about 0.5% a year in costs; V3 and V4 make about 9. Doubling costs moves V1's return by 0.7 points.

**In short:** it behaved as the design said it would. It gave up much of the bull years (2020: +150% against +337%; 2023: +43% against +124%) and avoided much of the crashes. Over 2018–2024 that ended a little above holding, with half the drop. That's a description of a known history, not proof of an edge. Only the forward year can be clean evidence, and even that is one market path.

![V1 against holding, 2018–2024](charts/train_v1_vs_hold.png)

![V1 against holding, 2025–Oct 2026, seen](charts/seen_v1_vs_hold.png)

## The pass bar on 2018–2024 (scored once)

The owner agreed to the bar on 29 Nov 2026 at 19:29 UTC, before any return was computed. A variant passes only if all four checks hold. It fails if it loses money or misses check 2 or 3. Anything else is inconclusive.

| Variant | 1. Beats cash, interval above 0 | 2. Worst drop ≤ half of holding's (40.76%) | 3. Return per drop ≥ holding's (0.37) | 4. Beats random timing, interval above 0 | Verdict |
|---|---|---|---|---|---|
| V1 | no (low end −6.8%) | yes (40.67%) | yes (0.80) | no (+12.8%; −6.6% .. +37.0%) | **inconclusive** |
| V2 | no (−10.8%) | **no** (51.2%) | yes (0.87) | no (+17.6%; −10.0% .. +52.2%) | **fail** |
| V3 | no (−16.8%) | **no** (65.1%) | yes (0.54) | no (+12.2%; −18.0% .. +52.3%) | **fail** |
| V4 | no (−18.9%) | **no** (64.5%) | yes (0.44) | no (+5.7%; −24.8% .. +44.4%) | **fail** |

**Power, said plainly:**
- Before the data, check 1 was expected to detect an annual Sharpe of about 1.3 four times in five.
- Measured with 13-week blocks, V1 would have needed about **70% a year** to pass check 1 that often, and about 30% a year of pure timing to pass check 4.
- So "inconclusive" here means "too little history to tell", not "it doesn't work".

## Per year, V1 against holding

| Year | 2018 (from March) | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 (seen) | 2026 to Oct (seen) |
|---|---|---|---|---|---|---|---|---|---|
| V1 return | −17% | +44% | +150% | +67% | −28% | +43% | +33% | +3% | 0% |
| Hold return | −76% | +64% | +337% | +144% | −66% | +124% | +91% | −14% | −15% |
| V1 worst drop in the year | 18% | 30% | 21% | 20% | 30% | 20% | 33% | 19% | 11% |
| Hold worst drop in the year | 82% | 56% | 62% | 55% | 70% | 23% | 38% | 44% | 47% |

## What else was checked (reported, decides nothing)

- **Each coin alone, V1:**
  - BTC: +34.9% a year with a 40% drop, against holding BTC at +35.9% with a 77% drop.
  - ETH: +22.6% with a 44% drop, against holding ETH at +22.1% with a 91% drop.
- **Without the trend filter:** the same volatility sizing, always long, made +33.0% a year with a 61% drop. So the sizing alone took the drop from 82% to 61% at about the same return, and the trend votes took it to 41%.
- **Other decision days (2018–2024):** V1 makes +32% to +40% a year with drops of 35% to 45%. Monday, the registered day, is among the lower returns. Check 2 would pass on Tuesday to Thursday and miss on Friday to Sunday.
- **Cash at 4% a year:** V1 rises to +36.3% a year with a 38.5% drop.
- **Luck of a few weeks:** V1's best 5 of 356 weeks made 40% of its log return.

## How few trades

| | V1 | V2 | V3 | V4 |
|---|---|---|---|---|
| Trades a year (one coin bought or sold) | 24 | 29 | 9 | 9 |
| Costs, % of NAV a year | 0.50 | 0.70 | 0.46 | 0.42 |
| Average share of capital invested | 35% | 54% | 54% | 60% |

## Forward run: V1 from Monday 30 Nov 2026

The forward run is registered in [forward/preregistration.toml](forward/preregistration.toml) with the owner's yes (29 Nov 2026, 19:29 UTC).
- **What runs:** V1 exactly as above, whatever the train ranking said. So the train results can't have picked it.
- **How it's scored:** on the PC after the fact, from Vision spot files. There is no live process and nothing on the VPS.
- **27 Jan 2027:** a demo of the first 8 weeks (decisions 30 Nov to 18 Jan) is shown next to this backtest, marked **"not a verdict"**.
- **Verdict:** given once, on the first 52 weeks (decisions to 22 Nov 2027), after 29 Nov 2027. It uses the same four checks at 95% and counts as one test toward the stop rule.
- **Power:** 52 weeks detect an annual Sharpe of about 2.8 four times in five. A real but modest edge would most likely end inconclusive.
- **Scorer:** built in 8b0fa1e (`check`, `status`, `demo`, `score`; not in this copy). Its reproduction check rebuilds the 94 seen weeks of V1 within 1e-9 of NAV.
- **Forward data:** the first batch (1–28 Nov 2026, 56 small files, 87 KB) was downloaded after the owner's yes, and the check passes on it. Later batches through 26 Jan 2027 download under the owner's standing yes, up to 0.5 MB in all (amendment 2). Anything past that is asked again.
- **Where to see it:** the "Slow trend V1 (paper, demo)" panel on the local chart (45a89d2) shows the paper position and NAV against holding. It reads files only and decides nothing.

## Record (for a reader checking that nothing was tuned)

| When (UTC, 29 Nov 2026) | Commit | What |
|---|---|---|
| 19:11 | – | Download sized: 80 zips, 3.24 MB (nothing downloaded) |
| 19:17:36 | cafe491 | Pre-registration, forward plan and CRITERIA section 19 (proposed bar). No return computed, 2017–2020 files not downloaded |
| 19:29:58 | 604936c | The owner's yes to the download, the bar as written, the seen read and the forward run (amendment 1) |
| 19:30–19:31 | – | Download: 80 of 80 verified, 0 failures |
| 19:37:49 | aa0d877 | Code and 16 synthetic tests (no lookahead, next-open fills, band, sizing, costs, twins, end to end) |
| 19:38:45 | – | Train scored once at 4bf5fb4 (a comment-only fix after aa0d877); `out/slowtrend_runs.jsonl` has one started and one finished line |
| 19:40:02 | 22b10a7 | Train results, run log, 4 ledger entries |
| 19:40:20 | – | Seen read once at 22b10a7 |
| 19:40:54 | b15e854 | Seen results; 4 seen ledger entries (tries 0) and the forward entry |

- Nothing was chosen from 2018–2024, 2025–26 or the forward weeks. The four variants, their parameters and the bar were fixed before any return existed.
- One thing is known and can't be removed: the analyst knew BTC's and ETH's history and the 200-day rule's reputation ([preregistration.toml](preregistration.toml), disclosure).
- The ledger counts 113 versions scored across this project, and none has passed on held-out data.

## Not tested

- **Forward weeks:** none exist yet; the first ends on 7 Dec 2026.
- **Real spot costs:** slippage is a flat, unmeasured 2 bp a side, with fills exactly at the 01:00 open. Doubling costs barely changes anything, but real queue and gap risk at that hour weren't measured.
- **Other parameters:** other moving-average lengths, volatility targets, bands or BTC/ETH splits were deliberately not tried, because each would be a new version.
- **Exchange and money risks:** exchange failure, frozen withdrawals, a USDT de-peg and tax aren't modelled.
- **Robustness of check 2:** it passed by 0.09 points on the registered day and costs, and misses on three other weekdays and at double costs.
- **Review:** no blind code review or `local-review` was run. The house rule runs them after a pass, and nothing passed. The synthetic tests are the only check of the code.
- **History depth:** two crashes and two bull runs in one history. The intervals use 13-week blocks over that one path.

Derived statistics and charts: CC BY-NC-SA 4.0, credit Binance Vision.

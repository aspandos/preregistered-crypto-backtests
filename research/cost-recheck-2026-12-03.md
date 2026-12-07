# Measured-cost recheck of the scored strategies (3 Dec 2026)

The owner asked for it on 3 Dec 2026. This is
a descriptive read. No verdict changes, nothing is tuned, and no ledger try is added. Paper money on public Binance
data; not advice. Derived numbers are CC BY-NC-SA 4.0, credit Binance Vision. Code: `src/lmap/costrecheck.py`. All
tables: [cost-recheck-2026-12-03-tables.md](cost-recheck-2026-12-03-tables.md).

## In plain words

**What was done.** Every trade the registered rules took on their train (2023–24) and seen (2025 – Oct 2026) periods,
where the trade list was saved to disk, was charged again with the measured cost model of `lmap.costs`: the 5 bp
taker fee, the per-coin half-spread, and a walk through the bookDepth levels at the half-hour point before each entry
and exit. That came to 1,666,673 trade rows from five studies (volbot, volbot2, volbot3, the movers train period,
s1hist train). The studies' saved nets are reproduced to 1e-15 with the costs they charged, so only the cost line
moves. The already-scored test periods were left out at first. For them, the published numbers show the slippage at
which each verdict's arithmetic would change (section 3). Two variants sat close to that line, and the owner then agreed to
recharge both (3 Dec 2026): the test trades of crowd B4 (BTC) and movers REV_K5_24h were read and charged
with the model too (section 3a). Every other test period stays unopened.

**Did any verdict depend on the slippage guess?** One did, and one more sits close to the line.

1. **crowd B4_sum7d_72h on BTC (scored inconclusive) meets all seven of its checks under measured costs.** As scored
   it met six and missed check 1, because its net interval reached −0.8 bp. The study charged 1 bp of slippage a side,
   2 bp a trade. Its 40 test trades, priced again with crowd's own code, give back every published number exactly.
   With the model's costs (0.02 bp a round trip where BTC's book is measured) the mean net is +111.7 bp and the
   interval runs from +1.2 to +266.1 bp, so check 1 holds and the other six still do. Check 1 still holds (low end
   +1.05 bp) when the 15 trade sides the model can't measure pay the 2 bp floor. The verdict stays inconclusive: the
   pre-registration fixed 1 bp a side, and this recharge is descriptive. The crowd report had already shown the zero
   slippage case and judged it no evidence: 40 trades, the best 5 made 80% of the profit, three of four train years
   lost money, and SOL lost 195 bp a trade on the same rule.
2. **movers REV_K5_24h (scored fail) stays a fail, by 0.1 bp.** On the 6,198 test trades the model can measure, the
   net goes from −16.2 to −0.1 bp a trade. The model's slippage on them is 7.7 bp a round trip (5.8 in 2025, 9.9 in
   2026), against 23.8 charged and 3.0–3.8 on the train trades. With the 475 unmeasured trades kept at their charged
   cost the mean is −5.4 bp. The margin is inside the model's error, but both known biases (see below) read low, and
   correcting either lowers the net. It couldn't pass at any cost: 2026 loses 16 bp a trade with the model, the train
   mean stays negative (−18.5 bp on the measured train trades), and the net interval's low end, shifted by the
   cost change, would be about −94 bp.
3. **Nothing else moves.** 70 of the 73 scored test variants would keep their verdict at any slippage, including
   none. MOM_K5_24h_stop would need under 1.3 bp, less than half of what the model measured on its train trades. No train
   gate of volbot, volbot2 or volbot3 changes (section 2): every volbot2 version stays negative in 2022–23 and every
   volbot3 version in 2023. The studies without a saved trade list give the same answer from their own sensitivity
   runs (section 7): fundcarry B1 makes 4.3% a year even with no slippage, under its 5% bar.

**The premise needs one correction.** Not every scored study charged a flat 2 bp half-spread. The BTC, ETH and SOL
studies (s1hist, s1sec, daytrade, patterns, crowd, the alt replications) and crowd's alt cross-section charged 1 bp a
side, 2 bp a round trip. The other alt-coin studies (movers, volbot, volbot2, volbot3, pumps, fundcarry) charged the
movers model: 2 bp a side plus a volatility × √(1,000 / 7-day volume) term, which came to 4.5–5.3 bp a side on the
train trades and 6.5–8.1 bp a side on the seen ones. The measured model is cheaper than both:

| Trades (taker entries) | Charged a side | Measured a side (half-spread + walk) | Round trip, charged → measured (fee included) |
|---|---|---|---|
| volbot family and movers, train 2023–24 | 4.5–5.3 bp | 1.7 bp | 19.0–20.5 → 13.4–13.5 bp |
| volbot family, seen 2025 – Oct 2026 | 6.5–8.1 bp | 2.9–3.4 bp | 22.8–26.2 → 15.7–16.8 bp |
| BTC (s1hist) and BTC/ETH market timing (volbot2 mkt) | 1.0–2.1 bp | 0.01–0.02 bp | 12.0 → 10.0 and 14.2 → 10.1 bp |

So nets rise by 5–10 bp a trade on the alt studies' taker trades (2–4 bp where the entry was a maker order) and by
about 2 bp on BTC. On the seen period the volbot family stays negative except volbot2's xs_hold12 (+7.6 bp), xs_hold24
(+7.0) and the two BTC/ETH market-timing versions. The seen period was looked at before these versions were built, so
none of that is evidence.

**The cost bar: the edge a trade needs just to pay its costs.** Median round trip at one moment, 2023 – Oct 2026,
taker fee included (10 bp of it), for a buy and a sell of 1,000 or 10,000 USDT:

| Coin group | 1,000 USDT | 10,000 USDT | 2026 alone, 1k / 10k |
|---|---|---|---|
| BTC and ETH | 10.0 bp | 10.1 bp | 10.0 / 10.0 |
| rest of the top 10 | 10.7 | 11.0 | 10.9 / 11.1 |
| top 11–50 | 11.7 | 13.0 | 13.5 / 17.3 |
| smaller coins | 15.6 | 25.9 | 20.4 / 53.7 |
| new listings (first 90 days) | 14.3 | 23.1 | 19.1 / 50.7 |

At 1,000 USDT the fee is most of it in every group. At 10,000 USDT on small coins and new listings the book walk
takes over, and in 2026 the round trip passes 50 bp. On the top 11–50, smaller coins and new listings the mean sits
1.5–11 bp above the median and the 90th percentile 6–49 bp above it (tables file, section 6). A maker entry saves 3 bp
of fee and the entry's half-spread.

**What reads low in the model.** Three things make these costs optimistic for thin coins, so treat the smaller-coin and
new-listing rows as floors:

- **The half-spread is fitted, not measured.** 98.4–100% of the recharged trade sides use the fitted half-spread. The
  measured one exists only where the bookTicker sample covers (2.2% of 2023's points, 0.8% of 2024's, none after),
  and the 2 bp floor covers 0–0.2%. The fit runs low where it matters most: wider-spread coins get 0.74 of their
  measured mean and new listings 0.71 (`docs/data-plan.md`).
- **The walk before 15 Jan 2026 is coarse.** Earlier bookDepth files start at ±1%, not ±0.2%. On the 2026 points that
  have both, reading only the 1% band understates the 1,000 USDT walk by a median factor of 1.8 on smaller coins,
  1.55 on new listings and 1.35 on the top 11–50 (tables, section 7). Part of the 2026 jump in the bar is this finer
  level; the rest is thinner books or a different mix of coins.
- **The book is a snapshot.** The model walks the visible book averaged over the 30 minutes before the point. It has
  no execution delay and no impact beyond the visible depth.

**What couldn't be recharged** (section 7 lists each with its reason): trades before 2023 (no bookDepth; 381,848 rows,
counted); 61,336 trades from 2023 on with no measured book cost (3.5%), counted by cause and never filled in; every
scored test period but the two in section 3a (left out by the brief); and the studies whose trade lists weren't saved
per trade (crowd train,
daytrade, patterns, pumps, fundchg, fundcarry, carry, trendml, slowtrend). The running forward tests (early movers,
trendml ML_LS, slowtrend V1, the volbot demo) were not touched.

## 1. Every recharged file, per period

bp of notional a trade. Cost, net and net − twin are on the recharged trades only. Twins pay the same cost as their
trade, so net − twin barely moves; where it moves on the seen period, that comes from book asymmetry between the
buy and the sell side.

| Study | Version | Period | Trades | Recharged | No book point | Frozen or stuck side | Cost charged → measured | Net charged → measured | Net − twin charged → measured | Half-spread fitted / measured / floor % |
|---|---|---|---|---|---|---|---|---|---|---|
| volbot | D_hold | train 2023–24 | 87,812 | 86,119 | 1,645 | 48 | 19.0 → 13.4 | −2.7 → +2.9 | +16.3 → +16.3 | 98.6 / 1.4 / 0.0 |
| volbot | D_hold | seen 2025–Oct 2026 | 79,565 | 73,583 | 426 | 5,556 | 23.8 → 16.8 | −13.5 → −6.5 | +10.3 → +9.4 | 100.0 / 0.0 / 0.0 |
| volbot | E_bracket | train 2023–24 | 113,725 | 111,653 | 2,023 | 49 | 20.1 → 13.4 | −22.2 → −15.5 | +8.6 → +8.6 | 98.7 / 1.3 / 0.0 |
| volbot | E_bracket | seen 2025–Oct 2026 | 81,857 | 75,672 | 468 | 5,717 | 26.2 → 16.3 | −36.2 → −26.3 | +7.3 → +7.4 | 100.0 / 0.0 / 0.0 |
| volbot2 | D_hold_taker | train 2023–24 | 87,812 | 86,119 | 1,645 | 48 | 19.0 → 13.4 | −2.7 → +2.9 | +16.3 → +16.3 | 98.6 / 1.4 / 0.0 |
| volbot2 | D_hold_taker | seen 2025–Oct 2026 | 79,565 | 73,583 | 426 | 5,556 | 23.8 → 16.8 | −13.5 → −6.5 | +10.3 → +9.4 | 100.0 / 0.0 / 0.0 |
| volbot2 | xs_hold12 | train 2023–24 | 52,426 | 51,210 | 1,167 | 49 | 19.1 → 13.5 | +6.0 → +11.6 | +25.1 → +25.1 | 98.7 / 1.3 / 0.0 |
| volbot2 | xs_hold12 | seen 2025–Oct 2026 | 45,300 | 41,669 | 331 | 3,300 | 23.2 → 16.2 | +0.6 → +7.6 | +23.8 → +21.3 | 100.0 / 0.0 / 0.0 |
| volbot2 | xs_hold24 | train 2023–24 | 34,935 | 33,898 | 997 | 40 | 19.2 → 13.5 | +7.7 → +13.4 | +26.9 → +26.9 | 98.6 / 1.4 / 0.0 |
| volbot2 | xs_hold24 | seen 2025–Oct 2026 | 29,862 | 27,417 | 273 | 2,172 | 22.8 → 15.7 | −0.1 → +7.0 | +22.8 → +18.5 | 100.0 / 0.0 / 0.0 |
| volbot2 | xs_maker | train 2023–24 | 86,975 | 85,552 | 1,389 | 34 | 11.5 → 8.7 | +1.9 → +4.7 | +14.4 → +14.4 | 98.6 / 1.4 / 0.0 |
| volbot2 | xs_maker | seen 2025–Oct 2026 | 78,955 | 73,751 | 405 | 4,799 | 13.9 → 10.3 | −7.7 → −4.2 | +7.7 → +6.6 | 100.0 / 0.0 / 0.0 |
| volbot2 | xs_strong | train 2023–24 | 41,569 | 40,726 | 815 | 28 | 19.4 → 13.4 | +8.1 → +14.1 | +27.5 → +27.5 | 98.8 / 1.2 / 0.0 |
| volbot2 | xs_strong | seen 2025–Oct 2026 | 42,644 | 39,414 | 253 | 2,977 | 24.4 → 16.7 | −9.4 → −1.8 | +15.0 → +13.7 | 100.0 / 0.0 / 0.0 |
| volbot2 | mkt_taker | train 2023–24 | 971 | 945 | 26 | 0 | 14.2 → 10.1 | −5.1 → −0.9 | +9.1 → +9.1 | 99.2 / 0.9 / 0.0 |
| volbot2 | mkt_taker | seen 2025–Oct 2026 | 508 | 413 | 2 | 93 | 14.2 → 10.1 | +12.4 → +16.6 | +26.6 → +25.4 | 100.0 / 0.0 / 0.0 |
| volbot2 | mkt_maker | train 2023–24 | 965 | 945 | 20 | 0 | 9.1 → 7.0 | −0.5 → +1.6 | +8.6 → +8.6 | 99.2 / 0.9 / 0.0 |
| volbot2 | mkt_maker | seen 2025–Oct 2026 | 500 | 439 | 2 | 59 | 9.1 → 7.0 | +10.7 → +12.8 | +20.5 → +22.2 | 100.0 / 0.0 / 0.0 |
| volbot3 | base | train 2023–24 | 87,008 | 85,860 | 1,105 | 43 | 19.0 → 13.4 | −2.7 → +2.9 | +16.3 → +16.3 | 98.6 / 1.4 / 0.0 |
| volbot3 | base | seen 2025–Oct 2026 | 78,684 | 72,996 | 167 | 5,521 | 23.8 → 16.8 | −13.4 → −6.4 | +10.4 → +9.5 | 100.0 / 0.0 / 0.0 |
| volbot3 | metrics | train 2023–24 | 89,407 | 88,057 | 1,295 | 55 | 19.0 → 13.5 | −8.6 → −3.0 | +10.4 → +10.4 | 98.6 / 1.4 / 0.0 |
| volbot3 | metrics | seen 2025–Oct 2026 | 78,418 | 72,753 | 157 | 5,508 | 23.7 → 16.8 | −14.0 → −7.0 | +9.8 → +8.6 | 100.0 / 0.0 / 0.0 |
| volbot3 | book | train 2023–24 | 85,085 | 84,866 | 208 | 11 | 19.0 → 13.4 | −3.5 → +2.1 | +15.5 → +15.5 | 98.6 / 1.4 / 0.0 |
| volbot3 | book | seen 2025–Oct 2026 | 72,828 | 72,024 | 79 | 725 | 23.7 → 16.7 | −14.2 → −7.2 | +9.5 → +8.9 | 100.0 / 0.0 / 0.0 |
| volbot3 | all | train 2023–24 | 87,306 | 87,070 | 222 | 14 | 19.0 → 13.4 | −8.6 → −3.0 | +10.5 → +10.5 | 98.6 / 1.5 / 0.0 |
| volbot3 | all | seen 2025–Oct 2026 | 72,678 | 71,835 | 80 | 763 | 23.7 → 16.8 | −14.6 → −7.6 | +9.1 → +8.4 | 100.0 / 0.0 / 0.0 |
| movers | MOM_K2_24h | train 2023–24 | 2,897 | 2,827 | 45 | 25 | 20.5 → 13.4 | −8.8 → −1.7 | +11.7 → +11.7 | 98.5 / 1.5 / 0.0 |
| movers | MOM_K5_24h | train 2023–24 | 7,158 | 6,989 | 109 | 60 | 20.2 → 13.4 | −15.1 → −8.2 | +5.1 → +5.1 | 98.5 / 1.5 / 0.0 |
| movers | MOM_K5_24h_stop | train 2023–24 | 7,158 | 6,990 | 108 | 60 | 20.2 → 13.4 | −22.3 → −15.5 | +8.4 → +8.4 | 98.5 / 1.5 / 0.0 |
| movers | MOM_K5_72h | train 2023–24 | 7,138 | 6,935 | 131 | 72 | 20.3 → 13.4 | −10.1 → −3.2 | +10.1 → +10.2 | 98.4 / 1.6 / 0.0 |
| movers | REV_K2_24h | train 2023–24 | 2,897 | 2,827 | 45 | 25 | 20.5 → 13.4 | −32.3 → −25.1 | −11.7 → −11.7 | 98.5 / 1.5 / 0.0 |
| movers | REV_K5_24h | train 2023–24 | 7,158 | 6,989 | 109 | 60 | 20.2 → 13.4 | −25.4 → −18.5 | −5.1 → −5.1 | 98.5 / 1.5 / 0.0 |
| movers | REV_K5_24h_stop | train 2023–24 | 7,158 | 6,988 | 115 | 55 | 20.2 → 13.4 | −39.2 → −32.3 | −8.4 → −8.4 | 98.5 / 1.5 / 0.0 |
| movers | REV_K5_72h | train 2023–24 | 7,138 | 6,935 | 131 | 72 | 20.3 → 13.4 | −30.4 → −23.5 | −10.1 → −10.1 | 98.4 / 1.6 / 0.0 |
| s1hist | V0_replication | train 2023–24 | 26,466 | 26,057 | 381 | 28 | 12.0 → 10.0 | −12.3 → −10.3 | −0.3 → −0.3 | 98.5 / 1.5 / 0.0 |
| s1hist | V1_strong_burst | train 2023–24 | 17,003 | 16,742 | 238 | 23 | 12.0 → 10.0 | −12.1 → −10.2 | −0.1 → −0.1 | 98.6 / 1.4 / 0.0 |
| s1hist | V2_long_hold | train 2023–24 | 14,651 | 14,393 | 236 | 22 | 12.0 → 10.0 | −12.5 → −10.5 | −0.5 → −0.5 | 98.6 / 1.4 / 0.0 |
| s1hist | V3_cross_asset | train 2023–24 | 2,449 | 2,403 | 42 | 4 | 12.0 → 10.0 | −11.8 → −9.8 | +0.2 → +0.2 | 98.8 / 1.2 / 0.0 |
| s1hist | V4_spot_agrees | train 2023–24 | 10,022 | 9,860 | 151 | 11 | 12.0 → 10.0 | −12.2 → −10.3 | −0.2 → −0.2 | 98.8 / 1.2 / 0.0 |
| s1hist | V5_strong_and_long | train 2023–24 | 11,356 | 11,169 | 169 | 18 | 12.0 → 10.0 | −11.9 → −9.9 | +0.1 → +0.1 | 98.6 / 1.4 / 0.0 |

volbot D_hold and volbot2 D_hold_taker are the same trades, saved by both studies. No trade lacked a book level that
fits ("no level fits": 0 everywhere). Where the trades with no measured book cost fall:

| Cause | Trades | When, mostly |
|---|---|---|
| No book point at entry or exit | 17,636 | Jan–Mar 2023 (11,158), Oct 2026 (2,192), Jun 2024 (1,740, BTC's missing 12 Jun file among them) |
| A side frozen or stuck (the a2/a3 rules) | 43,700 | May 2025 (17,087), Apr 2025 (13,652), Oct 2025 (5,768), Sep 2026 (4,153) |

## 2. Train gates of the volbot family

Check 2 of each gate is "mean net per trade > 0" in each window but the pooled one. Means are over all of a window's
trades (volbot2: its attempts, as its gate counts them). A trade with no measured book cost keeps its charged
numbers. 2022 has no bookDepth, so in a window that holds 2022 the 2022 trades get the version's mean 2023 change per
trade, an estimate.

| Study | Version | Window | Net charged | Net, model | Net − twin charged | Net − twin, model |
|---|---|---|---|---|---|---|
| volbot | D_hold | 2024 | +3.84 | +10.50 | +23.49 | +23.49 |
| volbot | D_hold | 2022-24 (2022 estimated) | −5.27 | −0.15 | +13.73 | +13.73 |
| volbot | E_bracket | 2024 | −25.61 | −17.95 | +8.86 | +8.86 |
| volbot | E_bracket | 2022-24 (2022 estimated) | −24.67 | −18.52 | +7.10 | +7.10 |
| volbot2 | D_hold_taker | 2022-23 (2022 estimated) | −10.38 | −6.12 | +8.26 | +8.26 |
| volbot2 | D_hold_taker | 2024 | +3.84 | +10.50 | +23.49 | +23.49 |
| volbot2 | xs_hold12 | 2022-23 (2022 estimated) | −6.31 | −2.07 | +12.34 | +12.34 |
| volbot2 | xs_hold12 | 2024 | +25.36 | +32.07 | +45.11 | +45.11 |
| volbot2 | xs_hold24 | 2022-23 (2022 estimated) | −8.72 | −4.50 | +9.95 | +9.95 |
| volbot2 | xs_hold24 | 2024 | +35.36 | +42.08 | +55.13 | +55.13 |
| volbot2 | xs_maker | 2022-23 (2022 estimated) | −6.46 | −4.32 | +5.80 | +5.79 |
| volbot2 | xs_maker | 2024 | +8.80 | +12.12 | +21.30 | +21.30 |
| volbot2 | xs_strong | 2022-23 (2022 estimated) | −9.60 | −5.05 | +9.45 | +9.45 |
| volbot2 | xs_strong | 2024 | +19.19 | +26.42 | +39.37 | +39.38 |
| volbot2 | mkt_taker | 2022-23 (2022 estimated) | −20.97 | −16.88 | −6.68 | −6.68 |
| volbot2 | mkt_taker | 2024 | −7.89 | −3.73 | +6.33 | +6.33 |
| volbot2 | mkt_maker | 2022-23 (2022 estimated) | −16.53 | −14.50 | −7.23 | −7.23 |
| volbot2 | mkt_maker | 2024 | −2.97 | −0.89 | +6.14 | +6.14 |
| volbot3 | base | 2023 | −10.92 | −6.69 | +7.40 | +7.40 |
| volbot3 | base | 2024 | +3.86 | +10.53 | +23.50 | +23.50 |
| volbot3 | metrics | 2023 | −18.07 | −13.76 | +0.34 | +0.34 |
| volbot3 | metrics | 2024 | −0.08 | +6.54 | +19.54 | +19.54 |
| volbot3 | book | 2023 | −11.04 | −6.73 | +7.25 | +7.26 |
| volbot3 | book | 2024 | +2.97 | +9.67 | +22.61 | +22.61 |
| volbot3 | all | 2023 | −16.84 | −12.43 | +1.54 | +1.54 |
| volbot3 | all | 2024 | −0.98 | +5.67 | +18.63 | +18.63 |

The pooled rows are in the tables file. Read against each gate:

- **volbot:** D_hold passed and still passes. E_bracket still misses (2024 at −18 bp).
- **volbot2:** every version still misses check 2, on 2022–23. The closest, xs_hold12 at −2.1 bp, would need its
  2022 trades to cost about 8.7 bp less than charged, twice the 2023 change. That means 0.2 bp of slippage a round trip
  in 2022, against the model's 4.1 bp on the same rule in 2023.
- **volbot3:** metrics and all turn positive in 2024 (+6.5, +5.7), but every version stays negative in 2023 (−6.7 to
  −13.8), so all four still miss. Base and book turn positive pooled (+2.3, +2.0 bp). The pooled net isn't a gate
  check, and its interval was nowhere near zero.

## 3. Scored test variants: which verdicts the slippage line could move

From the published test numbers (`out/alltrades_2026-11-29.json`, 73 variants). No test trade was read for this
table; section 3a then recharges the two variants in it that the owner named. A constant cost change moves a mean and its bootstrap interval by the same amount, so for each variant two bounds
follow. A fail (≥ 30 trades, mean net ≤ 0) stays a fail while the slippage is at least net + charged slippage. Check 1
(net interval above zero) holds only while the slippage is below the low end + charged slippage.

| Study | Variant | Coin | Trades | Verdict as scored | Net | Slippage charged | Net interval, low end | Stays a fail while slippage ≥ | Check 1 holds if slippage < | The model on these coins |
|---|---|---|---|---|---|---|---|---|---|---|
| movers | REV_K5_24h | alt perps | 6,673 | fail | −20.36 | 23.63 | −109.2 | 3.27 | | 7.7 on its measured test trades, where the bound is 7.6 (section 3a) |
| movers | MOM_K5_24h_stop | alt perps | 6,673 | fail | −22.27 | 23.58 | −96.0 | 1.32 | | 3.8 (2023), 3.0 (2024) on its train trades |
| crowd | B4_sum7d_72h | BTC | 40 | inconclusive | +110.15 | 2.00 | −0.8 | | 1.21 | 0.02 on its measured test trades (section 3a) |

The other 70 have neither bound above zero, so zero slippage wouldn't move them either. That covers s1hist, s1sec,
daytrade and patterns (every fail at least 4.8 bp below zero even with no slippage), the other crowd versions, the
other movers versions, and trendml (costs 0.16–0.38 bp of capital a week against nets of −21.7 and −8.4).

B4's other six checks held at the charged cost, and a lower cost can only help them. The two twin intervals don't
move with the cost (+11.2 to +276.4 and +10.4 to +274.1 bp, both above zero). The year, train, drawdown and count
checks all held as scored (`crowd/report.md`, "B4, a closer look"). At 0.05 bp of slippage its interval's low end
would be about +1.2 bp. Whether the BTC half-spread is 0.01 bp or ten times that, the answer is the same. Section 3a
checks both statements on the trades themselves.

### 3a. B4 and REV_K5_24h test trades, recharged

Read after the first version of this report, with the owner's yes (3 Dec 2026) to recharging the
test trades of crowd B4 (BTC) and movers REV_K5_24h. Descriptive: both scored verdicts stand, nothing was written to
`crowd/results_test.json`, the movers results or either study's test log, and no ledger try was added. Code:
`crowd_test_recharge` and `movers_test_recharge` in `costrecheck.py` (`testtrades`); output
`out/costrecheck/test_recharge.json`.

**crowd B4_sum7d_72h, BTC, 1 Jan 2025 – 31 Oct 2026.** crowd's results keep each test trade's time, side and signal
value, not its net, so the 40 trades were priced again with crowd's own engine, twins, drawdown and interval (10,000
resamples, 30-day blocks, 99.375%). At the charged 1 bp a side the rerun gives back every published number with a
difference of 0.0, and the same verdict. Then each side was charged the model's half-spread and walk at 10,000 USDT
(the exit at its own notional). 65 of the 80 sides are measured: a fitted half-spread of 0.007 bp and a walk of
0.003 bp a side, 0.02 bp a round trip (at most 0.03). The other 15 sides (9 trades: 7 in Apr–May 2025, 2 in Apr
2026) fall on half-hour points where BTC's book side is frozen or stuck. They keep the charged 1 bp; a sensitivity
charges them the 2 bp floor. The twins get the model's costs too: the direction twin at each direction's own cost,
and the timing twin at all 1,998 settlements of the period (154 per direction unmeasured, kept the same way).

| | As scored (1 bp a side) | Model, unmeasured sides at 1 bp | Model, unmeasured sides at 2 bp |
|---|---|---|---|
| Fees + slippage a trade | 11.96 bp | 10.36 bp | 10.74 bp |
| Mean net | +110.15 bp | +111.74 bp | +111.36 bp |
| Net interval (check 1) | −0.79 to +264.52 | **+1.16** to +266.12 | **+1.05** to +265.60 |
| Rule − direction twin interval (check 2) | +11.21 to +276.37 | +11.21 to +276.37 | +11.21 to +276.37 |
| Rule − timing twin interval (check 3) | +10.40 to +274.10 | +10.32 to +273.93 | +10.35 to +273.80 |
| 2025 / 2026, USDT on 10,000 (check 4) | +1,785 / +2,621 | +1,807 / +2,662 | +1,794 / +2,660 |
| Max drawdown (check 6, under 20%) | 9.9% | 9.9% | 9.9% |
| crowd's pass bar (train +17.1 bp and 40 trades hold throughout) | 6 of 7: inconclusive | 7 of 7 | 7 of 7 |

The one check B4 missed is met at the measured cost, with about 1 bp to spare at the interval's low end. The verdict
stays inconclusive as scored: the pre-registration fixed 1 bp a side and the test was scored once. Nothing about the
rule's evidence changes either. It is 40 trades, the best 5 made 80% of the profit, three of four train years lost
money, and SOL lost 195 bp a trade on the same rule (`crowd/report.md`). The cost line was the only check between B4
and the bar, and at BTC's measured cost it isn't one.

**movers REV_K5_24h, alt perps, 1 Jan 2025 – 31 Oct 2026.** Charged like the train and seen files (`charge`); the
saved nets are reproduced to 9e-16. 6,198 of 6,673 trades are measured at entry and exit. The other 475 are counted:
400 with a frozen or stuck side, 75 with no book point. On the measured trades the model charges a fitted half-spread
of 2.36 bp (99.98% of sides fitted) and a walk of 1.53 bp a side. Net and slippage in bp a trade, slippage a round
trip:

| Period | Trades | Measured | Net charged, all | Net charged, measured | Net with the model, measured | Net, unmeasured kept at charged | Slippage charged, measured | Slippage, model |
|---|---|---|---|---|---|---|---|---|
| 2025 – Oct 2026 | 6,673 | 6,198 | −20.36 | −16.19 | **−0.10** | −5.42 | 23.76 | 7.72 |
| 2025 | 3,643 | 3,259 | −2.31 | +0.82 | +14.46 | +9.89 | 19.39 | 5.79 |
| 2026 (Jan–Oct) | 3,030 | 2,939 | −42.05 | −35.05 | −16.26 | −23.82 | 28.60 | 9.85 |

The fail rule (at least 30 trades and a mean net ≤ 0) holds by 0.1 bp on the measured trades and by 5.4 bp with the
unmeasured ones at their charged cost. The earlier bound of 3.27 bp was on all trades; on the measured trades alone
it is 7.57 bp, and the model measures 7.72. A 0.1 bp margin is inside the model's error, so the honest reading is
"at break-even under the model as it stands". Both of its known biases push the net down: the fitted half-spread
reads 0.71–0.74 of the measured one on wide-spread coins and new listings, and the 2025 trades' walk reads only the
±1% band (1.35–1.8 times low on thin coins). Either correction lowers the net. The rule couldn't pass at any cost:
2026 loses money with the model (check 3 needs each test year positive), its train mean stays negative (check 4), and
its net interval's low end, −109.2 bp as scored, moves up only by about the cost change, to around −94.

By coin group, for where the cost and the loss sit. This split was made after the test period was scored and seen,
so it is not evidence for any rule; a version built on it would need data this study hasn't used.

| Group | Trades | Measured | Net charged, all | Net with the model, measured | Slippage charged, measured | Slippage, model |
|---|---|---|---|---|---|---|
| rest of top 10 | 95 | 91 | +158.86 | +149.47 | 11.65 | 3.22 |
| top 11–50 | 535 | 492 | +131.53 | +134.38 | 16.16 | 5.26 |
| smaller | 4,164 | 3,878 | −44.18 | −13.78 | 27.60 | 8.96 |
| new listing (first 90 days) | 1,879 | 1,737 | −19.88 | −15.51 | 17.96 | 5.87 |

## 4. The cost bar by coin group and year

Median round trip, bp, at one moment (every half-hour point where both sides are measured), fee included:

| Group | Q | 2023 | 2024 | 2025 | 2026 (Jan–Oct) |
|---|---|---|---|---|---|
| BTC and ETH | 1k | 10.1 | 10.0 | 10.0 | 10.0 |
| BTC and ETH | 10k | 10.1 | 10.0 | 10.0 | 10.0 |
| rest of top 10 | 1k | 11.2 | 10.6 | 10.5 | 10.9 |
| rest of top 10 | 10k | 11.6 | 11.0 | 10.7 | 11.1 |
| top 11-50 | 1k | 12.0 | 11.2 | 11.4 | 13.5 |
| top 11-50 | 10k | 13.4 | 12.2 | 12.5 | 17.3 |
| smaller | 1k | 13.8 | 12.8 | 15.0 | 20.4 |
| smaller | 10k | 18.6 | 17.7 | 25.0 | 53.7 |
| new listing (first 90 days) | 1k | 13.4 | 12.8 | 14.9 | 19.1 |
| new listing (first 90 days) | 10k | 18.5 | 17.2 | 27.9 | 50.7 |

Mean / 90th percentile, same units:

| Group | Q | 2023 | 2024 | 2025 | 2026 (Jan–Oct) |
|---|---|---|---|---|---|
| BTC and ETH | 1k | 10.1 / 10.1 | 10.0 / 10.1 | 10.0 / 10.1 | 10.0 / 10.1 |
| BTC and ETH | 10k | 10.1 / 10.1 | 10.1 / 10.1 | 10.0 / 10.1 | 10.0 / 10.1 |
| rest of top 10 | 1k | 11.5 / 12.6 | 10.9 / 11.9 | 10.8 / 11.5 | 11.5 / 13.6 |
| rest of top 10 | 10k | 12.1 / 14.2 | 11.3 / 12.5 | 11.2 / 11.9 | 14.1 / 24.4 |
| top 11-50 | 1k | 13.5 / 18.3 | 12.0 / 13.3 | 12.2 / 14.7 | 15.4 / 22.0 |
| top 11-50 | 10k | 14.9 / 20.4 | 13.1 / 15.3 | 14.0 / 18.7 | 26.6 / 58.3 |
| smaller | 1k | 15.3 / 20.9 | 13.9 / 17.4 | 17.0 / 23.8 | 23.1 / 34.4 |
| smaller | 10k | 19.9 / 27.4 | 18.8 / 25.3 | 30.1 / 50.3 | 58.2 / 97.2 |
| new listing (first 90 days) | 1k | 13.9 / 17.1 | 13.5 / 17.1 | 16.5 / 22.6 | 21.5 / 32.7 |
| new listing (first 90 days) | 10k | 19.5 / 25.7 | 18.7 / 26.6 | 32.5 / 54.5 | 58.4 / 100.2 |

Groups are by the previous calendar month's quote volume rank among all 676 USDT perps in the movers 1h klines, so a
month's group uses nothing from that month. New listings are any coin but BTC and ETH in the 90 days after its first
1h bar. 23,180,713 points of 655 coins. 3–4% of the points have a frozen or stuck side or no point and are left out
(9% in 2025, the Apr–May 2025 spell and the Oct 2025 crash).

How to read it with the caveats in the summary: before 2026 the smaller-coin and new-listing walks read about 1.5–1.8
times low at 1,000 USDT and 1.3–1.4 times at 10,000 USDT, and their fitted half-spreads about 0.7 of measured. For
smaller coins in 2025 that would add roughly 2 bp at 1,000 USDT and 5 bp at 10,000 USDT to the medians above. That is
a rough scaling, not a measurement.

## 5. Method

- **Trades.** The saved files in `out/` (volbot, volbot2, volbot3 train and seen; movers and s1hist train). The
  hour or minute index in each file is checked against the time column. A time or gap exit is read at its bar's
  close. A stop or target inside a bar is read at that bar's open, because the second inside the bar isn't saved.
- **Recharge.** The studies' own fill arithmetic: entry fill o(1 + d·c), exit fill raw(1 − d·c), the fee on both fill
  notionals, funding scaled with the size. Charging each file's own cost gives back its saved net to 1e-15 on every
  file. volbot2's maker entries keep their maker fee and no slippage, as charged. Twins pay the trade's cost, so the
  twin is moved by the same change (with the walk averaged over both directions).
- **Model.** `lmap.costs` as data-collection built it, read and never changed: the latest half-hour point at or before
  the moment, levels with at least 30 snapshots, frozen or stuck sides unmeasured, the half-spread from the applied
  table (measured, fitted or the 2 bp floor). The bulk reader in `costrecheck.py` agrees with `book.cost` on 1,040
  real trade sides (178 of them unmeasured), and the tests check it on synthetic books. The spread model's SHA-256
  was 09a34ad7908f… at both runs and at the end. The data-collection session had an uncommitted edit to
  `lmap/costs/spread.py` during the runs; it changes how new months' 1m klines and the live check are read, not the
  applied tables up to Oct 2026 that this recheck reads.
- **Test periods.** Published aggregates, and the shift of a mean and its interval under a constant cost change. The
  two exceptions (section 3a, with the owner's yes): B4's trades are priced again on crowd's 5m BTC grid with crowd's
  engine, twins, drawdown and interval (`price2` is crowd's `price` with a cost per side; equal to it at one cost,
  tested); the entry is read at the open of the bar after the settlement, the exit at the close of the last bar.
  REV_K5_24h's file goes through the same `load` and `charge` as the train and seen files.

Run, all at BelowNormal (`.venv\Scripts\python.exe -I -X utf8 -m lmap.costrecheck ...`), each a few minutes or less:
`volume` (monthly volume ranks), `trades`, `bar`, `gates`, `bounds`, `tables`, `testtrades`. Tests:
`tests/test_costrecheck.py`.

## 6. Unmeasured trades and points

Counted, never filled in. 381,848 trade rows from before 2023 (no bookDepth). From 2023 on, 61,336 of 1,728,009
(3.5%): 17,636 with no book point at entry or exit, 43,700 with a frozen or stuck side, 0 where no level fits. Their
months are in section 1. The cost bar leaves out 3–4% of points the same way.

## 7. What couldn't be recharged, and what the published numbers say

| Study or period | Why not recharged | What the published numbers say |
|---|---|---|
| Every scored test period (movers, s1hist, s1sec, daytrade, patterns, crowd, fundchg, trendml, alt) except crowd B4 on BTC and movers REV_K5_24h | Left out by the brief; the owner's yes covered only those two (section 3a) | Section 3: nothing else moves at any slippage |
| Trades before 2023 in the recharged files (381,848) | No bookDepth before 1 Jan 2023 | Used only as an estimate in volbot2's 2022–23 gate window |
| crowd train (BTC, ETH, SOL; X on alts) | Trade lists sit inside results JSON without the cost split, and X's without the coin | On BTC and ETH the change is a near-constant +1.95 bp a trade; train isn't scored |
| daytrade, patterns, s1sec (BTC, ETH, SOL) | Results JSON only; s1sec saves two code-check days | 1 bp a side charged, so the same +1.95 bp shift as s1hist (12.0 → 10.0) |
| pumps (alts, 2022–24) | No saved trade list | Its gate fails on 2022, which has no bookDepth, by 51–77 bp a trade |
| fundchg | No saved trade list | At zero slippage S_flip −10.6, S_24h −15.0, T50_flip −9.1 bp: still fails |
| fundcarry (weekly books) | Book NAVs, no per-trade list | Zero slippage: B1 4.3% a year, under the 5% bar, 2022 negative, so still a fail. A1 − BTC interval −3.0 to +3.1 bp a week, so still inconclusive |
| carry (BTC funding carry) | NAV only | Fees, not slippage, decide it; it stays under the 5% bar |
| trendml | Weekly books; ML_LS runs forward | Costs 0.16–0.38 bp of capital a week; nothing moves |
| slowtrend | Spot coins (the model covers USD-M perps only); V1 runs forward | A few trades a year; the cost line is small against the bar |
| Live paper runs R1–R5 | Fills came from the live book already | Their slippage is measured, not modelled |
| early movers, trendml ML_LS, slowtrend V1, volbot demo | Running forward tests | Not touched |
| map study, usdtd, stocks | No trading costs, or not a strategy | — |
| s2small | Registered, no result in the repo | — |

Tardis- and Deribit-derived results are not used anywhere here.

## Not tested

- Only two test periods were recharged (B4 BTC, REV_K5_24h). The other 71 rest on published aggregates and the shift
  argument. REV_K5_24h's interval at the model's cost is that shift too, not a rerun of movers' bootstrap.
- REV_K5_24h's margin (0.1 bp) is smaller than the model's error. Its sign rests on the direction of the model's two
  known biases, not on a measurement of their size on these trades.
- B4's 15 unmeasured sides were charged 1 bp or 2 bp, not measured. The bulk reader agrees with `book.cost` on all
  80 B4 sides and on 600 sides of 300 random REV_K5_24h trades (49 of the 680 unmeasured by both), but the B4 check
  used 10,000 USDT for the exits rather than each exit's own notional.
- volbot2's 2022 trades are estimated from 2023's change per trade.
- The model's walk before 15 Jan 2026 and its fitted half-spread both read low for thin coins. The scaling in section
  4 is rough.
- The model has no execution delay and no impact beyond the visible book.
- The studies in section 7 were not recharged trade by trade.
- No blind review of this recheck.

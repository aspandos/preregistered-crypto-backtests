# S1 history backtest: report (28 Nov 2026)

Do any of six versions of the live paper rule S1 beat their costs on Binance history? S1 follows a burst of taker flow. The test used 1m bars of the BTCUSDT perp with taker fills. **No version passes. All six fail.**

Each version loses almost exactly its 12 bp cost per trade. Before costs, every one makes between −0.8 and −0.1 bp a trade, which is no edge at all. The live run R1 shows the same thing on its 28 trades: about zero gross, minus the fees.

The test period (1 Jan 2025 – 31 Oct 2026) was scored once. The cost is 12 bp per round trip (0.05% taker fee plus 1 bp slippage, each side), plus funding.

| Variant | Verdict | Test net per trade, bp (99.17% interval) | Gross before costs, bp | Variant − no-skill twin, bp (interval) | Test trades | Time-stop share |
|---|---|---|---|---|---|---|
| V0 replication (\|z\| ≥ 3, 0.3% / 0.2% / 10 min) | **fail** | −12.1 (−12.4, −11.8) | −0.1 | −0.1 (−0.4, +0.2) | 25,073 | 68% |
| V1 strong burst (\|z\| ≥ 4) | **fail** | −12.2 (−12.5, −11.8) | −0.2 | −0.2 (−0.5, +0.2) | 16,951 | 66% |
| V2 long hold (0.6% / 0.4% / 60 min) | **fail** | −12.8 (−13.4, −12.1) | −0.8 | −0.8 (−1.4, −0.1) | 13,347 | 56% |
| V3 ETH and SOL burst the same way | **fail** | −12.4 (−13.2, −11.6) | −0.4 | −0.4 (−1.2, +0.4) | 2,814 | 48% |
| V4 spot bursts the same way | **fail** | −12.5 (−13.0, −12.1) | −0.5 | −0.5 (−1.0, −0.1) | 8,931 | 60% |
| V5 = V1 + V2 | **fail** | −12.6 (−13.5, −11.9) | −0.6 | −0.6 (−1.5, +0.1) | 10,861 | 57% |

In plain words:
- **Following a 1m flow burst has no edge on BTC, before or after fees, in either period.** The train period (Dec 2020 – 2024) gives the same picture: gross −0.5 to 0.0 bp for every version.
- **None of the cost-motivated changes fixes it, because there's no gross edge for them to protect.** A stronger burst, a longer hold with wider exits, and agreement from ETH, SOL or spot each still make about zero before costs. Two of them (V2 and V4) did slightly *worse* than a random direction, by under 1 bp.
- **This is a firm negative, not a lack of data.** With 2,800 to 25,000 test trades, each version could have detected a true net edge of about 0.4 to 1.1 bp a trade (see "Power" below). Breaking even would need 12 bp gross, more than ten times the smallest edge the test could see.
- **No month was positive** for any version: 0 of 22 test months and 0 of 49 train months.
- **No cost assumption changes this.** With zero slippage or a 0.04% fee, every version still nets about −10 bp.

The verdicts follow the bar fixed before any result existed (`CRITERIA.md` section 6, agreed by the owner at 13:56 UTC on 28 Nov 2026). This is a historical paper test, not advice to buy or trade anything.

**For the live rule:** no version passed, so there is nothing here to take into a new `paper.py` version. The live runs R1 (BTC), R2 (ETH) and R3 (SOL) keep running unchanged. They still test the parts history can't: the per-second signal and the order-book condition. This history gives no reason to expect them to pass.

---

## What was tested
Everything below was fixed in `s1hist/preregistration.toml` (commit 781333b, 13:49:55 UTC) before any 1m file was downloaded. The method is copied from the day-trade backtest (`daytrade/`, `CRITERIA.md` section 5).

**The signal** follows live S1 as closely as 1m history allows:
- Each 1m bar's taker net volume is taker buy minus taker sell, in BTC. That's 2 × the taker-buy column minus the volume.
- Its z-score is taken against the previous 30 bars: mean, and sample SD with ddof 1.
- A signal at |z| ≥ the variant's threshold follows the burst's direction.

**Six variants**, each one position at a time, no signal until 60 s after an exit:

| Variant | Burst | Extra condition | Target / stop / time stop | Why (from the cost structure) |
|---|---|---|---|---|
| V0 replication | \|z\| ≥ 3 | none (live S1 also needs the book to agree; Vision has no book history) | 0.30% / 0.20% / 10 min | the control: expected near zero gross, like live |
| V1 strong burst | \|z\| ≥ 4 | | 0.30% / 0.20% / 10 min | fewer, stronger signals against the same fixed cost |
| V2 long hold | \|z\| ≥ 3 | | 0.60% / 0.40% / 60 min | the 12 bp cost is half of S1's mean bracket; doubling the bracket halves that share |
| V3 cross-asset | \|z\| ≥ 3 | ETH and SOL perp \|z\| ≥ 3, same sign, same minute | 0.30% / 0.20% / 10 min | a market-wide burst is less likely to be one order being absorbed |
| V4 spot agrees | \|z\| ≥ 3 | BTC spot \|z\| ≥ 3, same sign, same minute | 0.30% / 0.20% / 10 min | spot-vs-perp flow (CoinGlass list): spot joins the perp burst |
| V5 strong + long | \|z\| ≥ 4 | | 0.60% / 0.40% / 60 min | the one combination: V1 and V2 |

**Fills and costs:**
- The entry fills at the open of the next 1m bar after the signal bar.
- The exits come from each 1m bar's high and low, measured from the entry fill. When the stop and the target fall in the same bar, the stop counts. A bar that opens beyond the stop fills at its open; the target never fills better than its level. The time stop exits at the close of the bar ending hold minutes after the entry.
- Every fill is moved 1 bp against the trade, and the 0.05% fee is charged on both sides: 12 bp per round trip.
- Funding is paid or received at every settlement strictly inside the hold.
- Every trade has a fixed notional of 10,000 USDT (1x of 10,000 USDT capital), with no compounding.

**No-skill twin:** a random direction with the same entry, the same exit time and the same exit price, as its expected value. That's about −12 bp on every trade, so "variant − twin" is about the gross. Reported only: the **bracket twin**, a random direction with its own target, stop and time stop, which is how the live twin works.

**Periods:**
- Train, 1 Dec 2020 – 31 Dec 2024: code checks only, with no parameter chosen on it.
- Test, 1 Jan 2025 – 31 Oct 2026: scored once.

**Inference:** a moving-block bootstrap over calendar days, with 7-day blocks, 2,000 reps and seed 0. Intervals are 99.17%, the 5% error rate split over 6 variants. **Power:** MDE80 = 3.48 × the bootstrap SE of the mean net per trade. It's the smallest true net edge the test would detect 80% of the time, and since it uses the bootstrap, clustered bursts count.

**Data:** Binance Vision monthly 1m klines, 2020-11 to 2026-10, downloaded for this study (543 MB, each zip checked against its SHA-256): BTCUSDT perp, BTCUSDT spot, ETHUSDT perp and SOLUSDT perp. BTC funding and 5m mark-price files were already on disk. Everything is read in memory; nothing is extracted.

## What had been seen before the variants were chosen
- The live paper run R1 (BTC, S1), interim: 28 trades at −34.49 USDT net. That's −6.56 gross (about zero) minus 28.00 in fees, with 21 of 28 on the 10 min time stop. The random twins made +3.7 USDT gross.
- The variants come from the cost structure, a 12 bp round trip against a 30/20 bp bracket. None was chosen by looking at which live trades won. The time-stop share is one reason a longer hold is tested.
- No 1m bar had been read by anyone in this project. The day-trade study's test result (zero gross edge on 5m bars) was known.

## Variants tried and every scoring run
- **Variants:** 6, 1 version each. No parameter was changed after the pre-registration. There are two amendments: the owner's yes (1), and a correction to a comment after the scoring (2: live S1's latency is 250 ms, not 200 ms; no history fill used it). The four cost sensitivities below were pre-registered and are reported, not scored.
- **Scoring runs:** 1 train-only run and 1 test scoring. The test scoring also recomputes train, and every train field came out identical to the train-only run. Logs: `s1hist/results_train.json`, `s1hist/results_test.json` and `out/s1hist_test_runs.jsonl`.
- These historical variants are not paper versions: none made a paper trade, so none counts toward the paper loop's stop rule (`preregistration.toml` `[paper.loop]`).

| When (UTC, 28 Nov 2026) | Commit or event | What |
|---|---|---|
| 13:49:55 | 781333b | Pre-registration: variants, fills, costs, periods, twins, power check, proposed pass bar, what had been seen; `CRITERIA.md` amendment |
| 13:55:56 | ae20668 | Backtest code and 15 synthetic tests (all 142 in the suite pass). No real-data number computed |
| 13:56:56 | 3bf9d66 | The owner's yes to the download and the pass bar: amendment 1 and `CRITERIA.md` section 6 |
| 13:57 – 14:02:23 | download | 288 zips, 543.1 MB, every SHA-256 checked, no failure (`data/raw/s1hist_manifest.json`) |
| 14:04:55 | f3b51b2 | Train results committed (code checks) |
| 14:05:01 – 14:06:44 | test scoring, `out/s1hist_test_runs.jsonl` | The one test scoring, at f3b51b2 with no uncommitted changes, note "first scoring" |
| 14:07:55 | e3b3845 | Test results and the log committed |

## Test period, 1 Jan 2025 – 31 Oct 2026
Capital is 10,000 USDT, and every trade has a 10,000 USDT notional.

| | V0 | V1 | V2 | V3 | V4 | V5 |
|---|---|---|---|---|---|---|
| Trades | 25,073 | 16,951 | 13,347 | 2,814 | 8,931 | 10,861 |
| Signals (blocked by an open position or the cooldown) | 35,557 (10,484) | 21,129 (4,178) | 35,554 (22,207) | 3,013 (199) | 10,180 (1,249) | 21,127 (10,266) |
| Trades per day | 37.5 | 25.3 | 20.0 | 4.2 | 13.3 | 16.2 |
| Net per trade, bp | −12.1 | −12.2 | −12.8 | −12.4 | −12.5 | −12.6 |
| Gross / costs / funding, bp | −0.1 / 12.0 / 0.0 | −0.2 / 12.0 / 0.0 | −0.8 / 12.0 / 0.0 | −0.4 / 12.0 / 0.0 | −0.5 / 12.0 / 0.0 | −0.6 / 12.0 / 0.0 |
| Twin (same exits), bp | −12.0 | −12.0 | −12.0 | −12.0 | −12.0 | −12.0 |
| Bracket twin (own exits, like live), bp | −12.0 | −11.9 | −12.0 | −11.7 | −12.0 | −12.0 |
| SD of net per trade, bp | 15 | 16 | 34 | 19 | 17 | 34 |
| Hit rate | 19% | 19% | 32% | 25% | 21% | 31% |
| Long share | 49% | 49% | 49% | 48% | 49% | 48% |
| Exits: target / stop / time stop | 11 / 21 / 68% | 11 / 23 / 66% | 15 / 29 / 56% | 19 / 33 / 48% | 13 / 27 / 60% | 15 / 28 / 57% |
| Stop and target in one bar (stop counted) | 0.2% | 0.2% | 0.0% | 0.8% | 0.3% | 0.0% |
| Mean hold | 8.3 min | 8.2 min | 44.7 min | 6.8 min | 7.7 min | 45.1 min |
| Total net, USDT | −302,933 | −206,635 | −170,349 | −35,000 | −111,860 | −137,377 |
| 2025, USDT | −165,252 | −110,565 | −96,402 | −15,445 | −63,811 | −75,810 |
| Jan–Oct 2026, USDT | −137,680 | −96,070 | −73,947 | −19,556 | −48,049 | −61,567 |
| Worst month, USDT | 2025-08: −15,672 | 2025-08: −10,867 | 2025-01: −9,495 | 2026-06: −2,498 | 2025-12: −6,382 | 2026-02: −7,240 |
| Months positive | 0 of 22 | 0 of 22 | 0 of 22 | 0 of 22 | 0 of 22 | 0 of 22 |
| Max drawdown, USDT | 302,942 | 206,644 | 170,418 | 35,024 | 111,879 | 137,641 |
| Power: MDE80, bp | 0.36 | 0.44 | 0.91 | 1.08 | 0.62 | 1.05 |

**Pass-bar checks on test:** every version misses all five. The net and variant − twin intervals aren't above zero, both years are negative, the train mean is negative, and every drawdown is far over 20%. With at least 2,814 test trades each, the 30-trade floor never applied. Each verdict is **fail** because the test mean net is ≤ 0.

The drawdowns are many times the capital. That's the pre-registered fixed-notional arithmetic: every trade keeps a 10,000 USDT notional after losses. A real 10,000 USDT account would have been emptied within weeks (V0 lost about 13,800 USDT a month) or, for V3, within about six months.

## Train period, 1 Dec 2020 – 31 Dec 2024 (code checks only)

| | V0 | V1 | V2 | V3 | V4 | V5 |
|---|---|---|---|---|---|---|
| Trades | 55,624 | 35,463 | 33,229 | 4,917 | 20,697 | 24,969 |
| Net per trade, bp (interval) | −12.5 (−12.7, −12.2) | −12.4 (−12.7, −12.1) | −12.5 (−13.1, −11.9) | −12.0 (−12.8, −11.3) | −12.5 (−12.9, −12.1) | −12.1 (−12.7, −11.3) |
| Gross per trade, bp | −0.5 | −0.4 | −0.5 | −0.0 | −0.5 | −0.1 |
| Variant − twin interval, bp | (−0.7, −0.2) | (−0.7, −0.1) | (−1.1, +0.1) | (−0.8, +0.7) | (−0.9, −0.1) | (−0.7, +0.7) |
| Twin, bp | −12.0 | −12.0 | −12.0 | −12.0 | −12.0 | −12.0 |
| Time-stop share | 48% | 47% | 35% | 33% | 40% | 37% |
| Months positive | 0 of 49 | 0 of 49 | 0 of 49 | 0 of 49 | 0 of 49 | 0 of 49 |
| Worst month | 2021-05 | 2021-05 | 2021-05 | 2022-08 | 2021-05 | 2021-05 |
| Power: MDE80, bp | 0.33 | 0.41 | 0.77 | 1.04 | 0.55 | 0.89 |

## Cost sensitivity (test, mean net per trade in bp; pre-registered, reported, not scored)

| | V0 | V1 | V2 | V3 | V4 | V5 |
|---|---|---|---|---|---|---|
| As scored (1 bp slippage, 0.05% fee, stop first) | −12.1 | −12.2 | −12.8 | −12.4 | −12.5 | −12.6 |
| 0 bp slippage | −10.1 | −10.2 | −10.7 | −10.5 | −10.6 | −10.6 |
| 2 bp slippage | −14.1 | −14.2 | −14.8 | −14.5 | −14.5 | −14.8 |
| 0.04% fee | −10.1 | −10.2 | −10.8 | −10.4 | −10.5 | −10.7 |
| Target counted first in a shared bar | −12.0 | −12.1 | −12.7 | −12.1 | −12.4 | −12.6 |
| Zero cost (the gross row above) | −0.1 | −0.2 | −0.8 | −0.4 | −0.5 | −0.6 |

No cost assumption changes the sign of any version. Even trading for free, every version loses a fraction of a bp.

## Power
MDE80 is the smallest true net edge per trade that the test would detect 80% of the time at its 99.17% interval. It's computed from the bootstrap's own spread, so clustered bursts are accounted for.
- On test, every version could detect an edge of 0.4–1.1 bp a trade, and on train 0.3–1.0 bp.
- The cost is 12 bp. So a version would need about 12 bp gross just to break even, and that would have shown up many times over.
- What the data shows instead is gross between −0.8 and +0.0 bp in both periods.
- These are precise negatives. More history would not change them.

## Comparison with the live run R1
- **Live S1 on BTC (28 trades, 1,000 USDT notional):** −6.56 USDT gross, which is −2.3 bp a trade, and −34.49 USDT net, −12.3 bp a trade. 21 of 28 trades (75%) ended on the time stop.
- **V0 on test:** −0.1 bp gross and −12.1 bp net a trade, with 68% on the time stop. On train it was 48%.
- **Trade rate:** about 37 a day on test. Live made about 40 a day over its first 15 hours.
- **The twins:** the live twins made +3.7 USDT gross, +1.3 bp a trade, well inside the noise of 28 trades (about ±3 bp). V0's bracket twin, which works the same way, nets −12.0 bp, so it is about zero gross.
- History and live agree. Live's 28 trades were far too few to say this on their own, but 25,000 historical trades can.

## Code checks done on train before the test scoring
- **The twin nets −12.0 bp for every version in both periods**, and the cost is 12.0 bp, as the definitions require.
- **Counts add up.** Signals minus signals blocked by an open position or the cooldown equal the trades, for every version.
- **Funding is about zero.** Few settlements fall inside holds of 7–45 min, so it averages under 0.01 bp a trade.
- **Missing bars:**
  - None in the BTC perp or ETH series.
  - SOL misses 7,200 bars (5 days) and BTC spot misses 1,423, all before 2025. V3 and V4 can't fire in those minutes.
  - No trade needed the missing-time-stop rule or the period-end rule.
  - The 5m mark price misses 2,601 bars, which only affects which mark a funding settlement uses.
- **No real-data lookahead.** The train-only run (data cut at 31 Dec 2024 23:59 UTC) and the train part of the test run (data through Oct 2026) agree in every field.
- **Synthetic tests pass** (`tests/test_s1hist.py`, 15 tests; all 142 in the suite at ae20668, with the code unchanged since). They cover:
  - the z-score;
  - the exits: target, stop, stop first in a shared bar, a gap through the stop, the time stop, a missing time-stop bar;
  - costs, and funding's strict interval;
  - one position and the cooldown;
  - period bounds and the agreement filters;
  - a scrambled-future no-lookahead test for three versions;
  - a planted edge, which is found, against a random walk, where none is found;
  - the equity path, the loader's period cut, the bootstrap and the verdict.

## Not tested
- **The live signal's timing.**
  - Live S1 checks a sliding 60 s window every second and fills 250 ms later.
  - History only has fixed 1m bars. It enters at the next minute's open, which can be up to a minute after the burst began, and it misses bursts that straddle two minutes.
  - If S1's edge lived in the first seconds after a burst, this test couldn't see it. Live R1's gross is about zero too, but on 28 trades.
  - **Update, same day:** tested afterwards on trade data, second by second, in `s1sec/report.md` (1–26 Nov 2026, pre-registered, scored once). It fails: 1,321 trades, −11.4 bp net and +0.6 bp gross a trade.
- **The order-book condition.** Live S1 also needs the top-10 book imbalance to agree. Binance Vision has no book history, so no version here has it.
- **Live blocks new signals until its twin closes.** Here the twin always closes with the trade, so the signal sequence differs slightly from live.
- **Fills:**
  - next-bar open plus a flat 1 bp, with no spread, queue or latency;
  - the target never fills better than its level;
  - the stop counts first in a shared bar. That happened on under 1% of trades, and counting the target first changed nothing.
  - There's no market impact at 10,000 USDT, and no maker or limit entries.
- **Fees:** today's VIP0 taker fee (0.05%) is applied to every year, with no BNB discount or fee tiers. A maker-entry version would save fees but face adverse selection, and it isn't tested.
- **Not covered at all:**
  - other z thresholds, windows or brackets (testing them now on the same test period would be tuning after seeing it);
  - fading the burst instead of following it (V2 and V4's slightly negative gross is far too small to pay costs the other way);
  - trading ETH or SOL themselves (the live runs R2 and R3 do that, with the live signal);
  - other exchanges;
  - other bootstrap block lengths.
- **This is a backtest on history.** Live fills, future crowding and fee changes aren't in it. Even a pass would not have been advice to trade.

## What a passing variant would have needed before going live
No version passed, so this is moot for now. It records what a pass would and wouldn't have meant. A pass here changes nothing live:
- `paper.py` hard-codes S1's z threshold (3) and has no spot, ETH or SOL condition. S1's target, stop and time stop live in `preregistration.toml` `[paper.rules]`.
- Going live would need a new `paper.py` version and rule parameters, registered with `lmap paper-register` as a new version. It counts as a version tried under `[paper.loop]`.
- The live run would get its own planned trade count, 60-day deadline and pass bar.
- It can't start while R1, R2 and R3 run unless the owner abandons them.
- The live book condition is untested here.
- The owner decides all of this later.

## Data credit and licence
All numbers are derived from Binance Vision public data: USD-M BTCUSDT, ETHUSDT and SOLUSDT 1m klines, spot BTCUSDT 1m klines, mark-price 5m klines and funding rates. They are shared under CC BY-NC-SA 4.0 with credit to Binance Vision (Vision Dataset Terms cl. 2.4, 4.5). No Tardis or Deribit data was used.

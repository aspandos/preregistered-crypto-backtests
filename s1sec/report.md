# Per-second S1 test: report (28 Nov 2026)

Does live S1, rebuilt second by second from Binance trades, beat its costs? **No. The verdict is fail.**

The test ran on 1–26 Nov 2026, days no study had scored, all before R1's first trade, and it was scored once. Over 1,321 trades, S1 lost **−11.4 bp a trade** after costs. Before costs it made **+0.6 bp**, which is no edge: the cost is 12 bp per round trip.

This closes the gap the 1m study (`s1hist/report.md`) left open. Following the burst within a second, with fills 250 ms later as live does, doesn't create an edge.

| | Value |
|---|---|
| Verdict | **fail** (all three checks missed) |
| Trades | 1,321 (51 a day) |
| Net per trade, bp (95% interval) | −11.4 (−12.5, −10.3) |
| Gross per trade, bp | +0.6 |
| Cost / funding per trade, bp | 12.0 / 0.0 |
| Live's twin (random direction, own exits), bp | −11.8 |
| Rule − twin, bp (95% interval) | +0.4 (−0.6, +1.4) |
| Exits: target / stop / time stop | 17% / 29% / 54% |
| Total net at 1,000 USDT notional | −1,508 USDT |
| Max loss from the running peak | 1,508 USDT. The 200 USDT limit was hit at trade 170 |
| 1–13 Nov / 14–26 Nov | −799 / −709 USDT |
| Power: MDE80 | 1.6 bp |

In plain words:
- **The gross edge is about zero.** +0.6 bp a trade is well inside the noise. The test could have detected about 1.6 bp, and breaking even needs about 12.
- **Timing isn't the problem.** Filling instantly (0 ms) gives −11.2 bp and filling after a full second gives −11.6 bp, against −11.4 at live's 250 ms. Even an instant fill shows no gross edge, so faster execution wouldn't help.
- **It matches the live run.** R1's S1 made −12.3 bp net and −2.3 bp gross a trade on its first 28 trades. History and live agree.
- **Cheaper trading wouldn't rescue it.** At zero slippage the net is −9.6 bp, and at a 0.04% fee it's −9.4 bp.

The verdict follows the bar fixed before the data was read (`CRITERIA.md` section 8; the owner agreed at 14:51 UTC). This is a historical paper test, not advice to buy or trade anything.

**For the live rule:** this is the strongest evidence so far that S1 has no edge without its book condition. The live runs R1–R3 keep going unchanged; they are the only test of the book condition. Nothing here supports a new `paper.py` version of S1.

---

## What was tested
Fixed in `s1sec/preregistration.toml` (commit 0fa09c3, amendments 1 and 2), before any trade file was downloaded.
- **Data:** Binance Vision daily aggTrades for the BTCUSDT perp, 26 days, 49.3 million trades with their taker side, each zip SHA-256 checked. There was no gap over 60 s; 4.3% of seconds had no trade. Funding: 78 settled rates from one public Binance request.
- **Signal:** `paper.py`'s `tick()` on exchange trade times. It takes the net taker volume of the last 60 s at every whole second, and its z-score against the previous 1,800 such values. It enters at |z| ≥ 3 in the burst's direction. The live **book-imbalance condition is left out**, because no book history exists for these days.
- **Fills:**
  - the entry is the first trade at least 250 ms after the decision;
  - target 0.3%, stop 0.2% and a 10 min time stop are checked on every later trade;
  - each exit fills at the first trade at least 250 ms after its trigger;
  - every fill moves 1 bp against the trade, and the 0.05% fee is charged on both sides.

  The median delays came out at 314 ms on entry and 342 ms on exit.
- **Blocking:** one position at a time and a 60 s cooldown. As in live, no new signal is taken while the twin is still open. That blocked 72,937 of 74,258 seconds with |z| ≥ 3.
- **Twin:** live's twin, a random direction with its own exits from the same entry, as its expected value. The same-exit twin used by the other studies nets −12.0 bp, exactly the costs.
- **Inference:** live's bootstrap, moving blocks of 10 trades, 2,000 reps, seed 0, 95%. Blocks of 2 or 3 whole days give about the same interval, −12.8 to −10.1 bp.

## Runs, in order (UTC, 28 Nov 2026)

| When | Commit or event | What |
|---|---|---|
| 14:38:11 | 0fa09c3 | Pre-registration and `CRITERIA.md` amendment |
| 14:41:58 | bb0eb24 | Code and 9 synthetic tests (whole suite 153 passed); amendment 1, code details |
| 14:51:23 | 91a5120 | The owner's yes: amendment 2 and `CRITERIA.md` section 8 |
| 14:51 – 14:53:23 | download | 28 zips, every SHA-256 checked, no failure |
| 14:54:00 | 03ca57a | Code checks on 30–31 Dec 2024 (96 trades; same-exit twin −12.0 bp; fills ≥ 250 ms) |
| 14:54:08 – 14:54:51 | scoring, `out/s1sec_test_runs.jsonl` | The one scoring, at 03ca57a with no uncommitted changes |
| 14:55:19 | 03b3b57 | Result and log committed |

## Sensitivity (mean net per trade, bp; reported, not scored)

| As scored | 0 bp slippage | 2 bp slippage | 0.04% fee | 0 ms latency | 1,000 ms latency |
|---|---|---|---|---|---|
| −11.4 | −9.6 | −13.2 | −9.4 | −11.2 | −11.6 |

## Not tested
- **The book condition.** Live S1 also needs the top-10 book imbalance to agree with the burst. Only the live runs test it.
- **Trades stand in for bid and ask.** The 1 bp slippage per side is far above BTC's spread, about 0.01 bp. Queue position and partial fills aren't modelled.
- **Exchange time, not receive time.** Live sees trades a few milliseconds to tens of milliseconds later. Latency from 0 to 1,000 ms changed the result by under 0.5 bp.
- **Only 26 days, one month.** Other market regimes are covered only by the 1m study (Dec 2020 – Oct 2026), which found the same zero gross edge.
- **Other thresholds, windows, brackets or fading the burst** weren't tested. Choosing one now would be tuning after seeing the result.
- **Not ETH or SOL.** The live runs R2 and R3 cover them.

## Data credit and licence
Derived from Binance Vision public data (USD-M BTCUSDT aggTrades) and Binance's public funding-rate endpoint. Shared under CC BY-NC-SA 4.0 with credit to Binance Vision (Vision Dataset Terms cl. 2.4, 4.5).

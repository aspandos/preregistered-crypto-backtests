# The liquidation-map study: method and lookahead checks

A liquidation map estimates the prices at which leveraged positions would be closed by force. This study rebuilds one for BTC from free Binance data (Sep 2020 to Oct 2026), using at each moment only what was known then, and tests two hypotheses:

- **H1 (magnet):** price reaches the larger of the two nearby liquidation clusters first more often than their distances alone predict.
- **H2 (volatility):** a dense cluster near price is followed by a bigger next-24h range than standard controls predict.

Result on the test period (1 Jan 2025 to 31 Oct 2026): H1 is inconclusive and H2 fails. The rules are in [`preregistration.toml`](../preregistration.toml), and the full report is [`report/index.html`](../report/index.html), a single page to download and open in a browser. The rest of this page is from the project's private README.

Data: Binance Vision, CC BY-NC-SA 4.0. Paper research, not advice.

## Method

**The map** (`src/lmap/build.py`). Bar by bar, on 5-minute bars:
1. *Clear:* a long level with centre at or above the bar's mark-price low is liquidated, as is a short level at or below the mark high (traded high/low if a mark bar is missing).
2. *OI up:* the increase is new contracts at the bar's VWAP. Each has a long and a short side, weighted evenly or by the taker buy share (`side_split`), spread over leverage tiers 5/10/25/50/100x (`leverage_weights`), and placed at the liquidation price `entry·(1 − 1/L + 0.4%)` for longs and `entry·(1 + 1/L − 0.4%)` for shorts.
3. *OI down:* every open position shrinks by the share of contracts closed.

The grid is log-spaced, 0.05% bins; H1 bands are 0.25% (5 bins). Six assumption sets in `config.toml` vary the leverage mix (default / low / high) and the side split (taker / even). The map starts empty on 1 Sep 2020; Sep to Nov 2020 is burn-in.

**H1.** Every 4 hours: the nearest *notable* short band 0.3–8% above price and the nearest notable long band 0.3–8% below (notable = at least 3× the mean band mass within ±15%). Outcome: which one the traded high/low touches first within 7 days. Primary statistic: mean of 1{larger cluster first} − P0(larger side) on the test period, with a 7-day moving-block bootstrap. Secondary: Brier skill of logit(P) = c0 + c1·logit(b/(a+b)) + c2·ln(mass up / mass down) over the same model without the mass term, refitted every quarter.

**H2.** Every day at 00:00 UTC: OLS of the next-24h ln(high/low) on six controls (past 24h ln range, ln 7-day realised volatility, |funding|, sign of funding, ln OI change over 24h, weekend), with and without ln(share of map mass within ±2% of price). Primary statistic: out-of-sample MSE reduction on the test period, 14-day block bootstrap.

**Verdicts.** An effect counts only if its whole 95% interval is above zero in all six assumption sets (`preregistration.toml`, `[robustness]`).

**Synthetic checks** (`src/lmap/synthetic.py`). *Null:* shuffle whole 5-minute bars, keep OI and taker share in real order; nothing should be found. *Planted:* the same path plus a drift toward the larger cluster whenever the generator's own map shows a pair; the pipeline should find it. The pre-registered drift is 0.1 × the median absolute 5m return; ×3 and ×10 were added later as a power curve.

**Too few samples.** The owner's scoring rules (27 Nov 2026, after registration, before the final test scoring) add a label: an H1 set with fewer resolved samples than the observed effect needs (80% power, two-sided 5%) is *inconclusive*. Claude added a second condition, fewer than 30 resolved samples, at 22:06 UTC (commit a6e50b7). That was after the first, crashed test scoring at 22:00 UTC had printed the test results of default_taker, default_even and low_lev_taker. The floor alone labels default_taker inconclusive: it has 16 resolved samples (+35 pp), and the owner's rule needs 16 for an effect that size. Both labels only describe the results. They change no estimate and no pre-registered verdict. (Found by the lookahead double check, 28 Nov 2026.)

**Map validity** (`src/lmap/validity.py`, not pre-registered, added at the owner's request). Does the rebuilt map put liquidations where they really happen? For each 5m bar, the map built from earlier bars says whether the bar's mark range reaches a notable band. Those bars are compared with bars of the same size and direction that reach none (cells of ln(range) in 0.05 steps × |return|/range in quarters × direction; the output reports the remaining size gap, which is about 0). A first version matched on deciles, left crossing bars with twice their controls' range, and was replaced before anything was reported. Outcomes: (1) the OI drop in the bar, over the full history, with 5-minute OI changes beyond ±20% treated as data errors, and (2) seconds with a Binance COIN-M liquidation on the predicted side (Vision snapshots, 2023-06-25 to 2024-10-14; capped at one per second, so sizes are not summed). A cross-check on another provider's data isn't published, because that provider's terms forbid it.

**Extra checks** (`src/lmap/extra.py`, not pre-registered, owner-approved 28 Nov 2026, logged in `backtest_variants.toml` before they ran). *h1_ls_crowding:* the 30-day z-score of ln(top-trader long/short position ratio) at τ − 5m added to the H1 map model (Brier skill vs the map model; expected c3 < 0). Vision's metrics leave that ratio blank for most of 2022, so those train samples are dropped and counted. *h2_dvol_control:* Deribit DVOL as a seventh H2 control. Deribit's terms (s2.10) allow personal use only, so its results aren't published. Neither changes the H1/H2 verdicts.

## No lookahead: a 10-minute check

The timeline at a decision time τ (bars are named by their open time; a bar's row is known when it closes):

```
 ... | bar τ-10m | bar τ-5m | τ | bar τ | bar τ+5m | ...
       map uses it   price p = its close    outcomes start here
       (OI snapshot  (and its high/low for  (labels only, used
        at τ-5m)      the 24h range)         after they resolve)
```

1. **One-bar safety lag.** After processing bar k the loop records features for τ = t_k + 10 min, with p = close of bar k+1 (`src/lmap/build.py:248` and `:267`). So the map at τ has seen OI only up to the snapshot at τ − 5m, and bar [τ−5m, τ) adds nothing to it.
2. **OI changes are causal.** Bar k's change is `oi_end[k]` minus the last earlier snapshot; nothing is interpolated across gaps, and changes across gaps over 1 hour are dropped (`build.py:137`).
3. **Controls look back only.** Range and volatility use bars that closed at or before τ; OI uses snapshots at τ − 5m and τ − 24h − 5m; funding uses the last rate settled at or before τ − 5m (`build.py:324`–`:345`).
4. **Labels look forward only and stay labels.** H1 outcomes and the H2 target start at the first bar opening at or after τ (`build.py:298`, `:357`). They are stored beside the features but not used by them.
5. **Refits use only resolved outcomes.** A model that predicts quarter [Q, Q') is fitted on samples whose outcome resolved before Q, by resolution time, not sample time (`src/lmap/evaluate.py:70`–`:91`). H1 samples from just before Q whose touch comes after Q are left out.
6. **The held-out period is scored once.** Development used `evaluate --period train` only. Every test scoring writes a `started` line to `out/test_runs.jsonl` before it scores and a `finished` line after, so a crashed attempt stays on record; the report lists them all. The first attempt crashed (a set with no resolved test samples) and is logged by hand with what it printed.

The tests that enforce this (`tests/test_lookahead.py`):
- `test_features_ignore_everything_from_tau_on` perturbs every input stamped at or after τ (prices, VWAP, mark, taker share, volume of bars opening ≥ τ; OI snapshots ≥ τ; funding ≥ τ), rebuilds from scratch, and asserts every feature at every decision time ≤ τ is bit-identical, while some label did change.
- `test_safety_lag_last_bar_never_reaches_the_map` changes the VWAP, taker share, mark range and OI snapshot of bar [τ−5m, τ): features at τ are unchanged. As a positive control, changing the snapshot at τ − 5m does change them.
- `test_oi_snapshot_lands_on_the_bar_it_closes`: `load.assemble` puts the snapshot stamped T on the bar [T−5m, T). The tests above assume this convention, so they couldn't catch a shift in `load.py` itself (added 28 Nov 2026).
- `test_refit_uses_only_outcomes_resolved_before_the_quarter` flips every outcome that resolved after a quarter start and asserts that quarter's predictions do not move.
- `tests/test_validity.py::test_crossing_flag_ignores_the_bar_and_later_oi_and_flow`: a bar's crossing flag in the validity check does not change when that bar's own OI, VWAP and taker share, or anything later, change.

- `tests/test_extra.py`: DVOL at τ ignores every hourly bar that ends after τ − 5m (the last bar that ended by then does count), and z_ls at τ ignores every metrics snapshot stamped after τ − 5m (the τ − 5m snapshot does count; a missing one gives no value). Versions without the 5-minute lag fail these tests (checked 28 Nov 2026). Both extra statistics refit only on outcomes resolved before each quarter, and a set with fewer than 30 scored samples never counts as support (both tests added by the extra.py double check).

These tests were checked against two deliberately broken copies of `build.py` (27 Nov 2026): one without the safety lag (decision at t_k + 5m, p = close of bar k) failed 3 of 5 lookahead tests; one whose H2 controls included the bar opening at τ failed 2 of 5.

The double check of 28 Nov 2026 had two readers: a sceptical Claude read, then a local model (Gemma 4 12B) on the same seven files without seeing that read. It found no lookahead. It found one label chosen after test output had been seen (see "Too few samples") and one missing test (above). Details: [lookahead-review-2026-11-28.md](lookahead-review-2026-11-28.md). A second double check the same day covered `src/lmap/extra.py`. It found no lookahead, one wrong "supported" flag on a one-sample set that the report already showed as inconclusive, and two missing tests.

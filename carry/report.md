# Funding carry, historical backtest: BTCUSDT on Binance

Simulated, paper only, and not advice to buy or trade anything. Definitions: `carry/preregistration.toml`. Pass bar: `CRITERIA.md` section 3. Method: `docs/carry.md`.
Data: Binance Vision (spot and USDⓈ-M perp 5m klines, mark-price klines, funding history), plus Binance public REST for Sep-Dec 2019 (no checksum, flagged). Derived figures are CC BY-NC-SA 4.0, credit Binance Vision.

Period 2019-09-10 00:00 to 2026-11-01 00:00 UTC. Held-out 2023-01-01 00:00 to 2026-11-01 00:00. Scored run 2026-11-27T22:34:13Z at commit be37d9e. Every scoring run is listed in `out/carry_test_runs.jsonl`.

Data checks: 751,392 5m bars; 514 spot bars missing (last close carried forward); 32,701 bars without a mark-price kline (Vision's mark data starts late Dec 2019 and REST has little before that), where the perp's last-price high stands in for the mark high in the liquidation test (it spikes at least as far, so this is conservative); 338 of 7,826 funding rows from REST.

## Verdicts (CRITERIA section 3, thresholds accepted by the owner on 27 Nov 2026, 2x book)

| Variant | Years positive (2020-2026) | Held-out return positive | Held-out CAGR | No liquidation at 2x | Top-ups / resizes | Verdict |
|---|---|---|---|---|---|---|
| a_always_on | 7 of 7 | yes | +3.94% | yes | 15 / 9 | **fail** |
| b_on_off | 7 of 7 | yes | +4.07% | yes | 29 / 18 | **fail** |

A pass means the historical test cleared its pre-set bar. It says nothing about exchange failure, future crowding, tax, or simply holding BTC.

## Returns on total capital, 2x book (after fees, slippage, funding, basis in and out)

| Variant | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Held-out CAGR | Worst month | Max drawdown |
|---|---|---|---|---|---|---|---|---|---|---|---|
| a_always_on | +1.1% | +10.1% | +19.2% | +1.2% | +2.1% | +6.5% | +2.8% | +0.9% | +3.94% | 2026-04 -0.07% | -2.04% (2020-12-21 16:45) |
| b_on_off | +0.7% | +11.2% | +19.6% | +1.4% | +4.5% | +7.2% | +2.8% | +1.3% | +4.07% | 2020-04 -0.17% | -2.22% (2021-08-13 06:20) |

2019 is a part year and isn't scored. 2026 runs to 31 Oct. Years are from one continuous book opened at the start; the held-out column is a fresh book opened 1 Jan 2023 (entry and exit costs included).

## Margin risk by short leverage

| Variant | Leverage | Rule: top-ups (USDT) | Rule: resizes | Rule: liquidations | No top-ups: liquidations | First liquidation without top-ups | Largest extra margin that would have prevented one |
|---|---|---|---|---|---|---|---|
| a_always_on | 1x | 7 (8,767) | 7 | 0 | 2 | 2020-12-17 08:05 | 504 USDT |
| a_always_on | 2x | 15 (14,229) | 9 | 0 | 4 | 2020-11-17 12:55 | 693 USDT |
| a_always_on | 3x | 23 (17,097) | 9 | 0 | 6 | 2020-11-05 22:20 | 272 USDT |
| b_on_off | 1x | 13 (17,101) | 13 | 0 | 3 | 2020-11-12 22:10 | 421 USDT |
| b_on_off | 2x | 29 (30,352) | 18 | 0 | 8 | 2020-08-02 03:50 | 377 USDT |
| b_on_off | 3x | 52 (39,769) | 18 | 0 | 13 | 2020-02-08 21:45 | 824 USDT |

Without any top-ups (all): a short opened at 10,328 needed initial margin of **7.97x its notional** to stay alive to the end (funding received counted), worst at 2025-10-06 18:55 (mark high 126,180). At 1x, 2x and 3x it has 1, 0.5 and 0.33x.

Without any top-ups (held_out): a short opened at 16,529 needed initial margin of **5.76x its notional** to stay alive to the end (funding received counted), worst at 2025-10-06 18:55 (mark high 126,180). At 1x, 2x and 3x it has 1, 0.5 and 0.33x.

Rule = the pre-registered check at every funding time (top up from the reserve at lev >= L+1, resize when the reserve runs out). No top-ups = the short is never touched after entry, re-opened at the next check after each liquidation. Liquidation is tested on every 5m mark-price high. Extra margin = how much more margin the short needed at the worst mark high before the next check.

## Funding

| Span | Payments | Negative share | Mean, annualized on notional | Longest negative run |
|---|---|---|---|---|
| all | 7826 | +14.2% | +11.46% | 24 payments (8.0 days, 2020-03-12 16:00 to 2020-03-20 08:00) |
| tuning | 3626 | +14.9% | +16.42% | 24 payments (8.0 days, 2020-03-12 16:00 to 2020-03-20 08:00) |
| held_out | 4200 | +13.6% | +7.19% | 18 payments (6.0 days, 2024-09-08 08:00 to 2024-09-14 00:00) |

## Two-month windows (feeds the live agreement check, CRITERIA section 4)

2x, a fresh book opened every day in the held-out period and held 61 days, simple-annualized (entry and exit costs included).

| Variant | Windows | 10th pct | Median | 90th pct | Below 5% a year | Negative |
|---|---|---|---|---|---|---|
| a | 1340 | -0.14% | +2.26% | +7.92% | +83% | +12% |
| b | 1340 | -0.06% | +2.20% | +7.88% | +83% | +11% |

## Variant (b): threshold and N, picked on the tuning period only (2019-09-10 00:00 to 2023-01-01 00:00)

Picked: H=30 (theta 0.000038 per 8 h), N = 9. All 15 combinations, 2x book, tuning period:

| theta | N | CAGR | Trades | Max drawdown |
|---|---|---|---|---|
| H=7 (0.000162) | 1 | +7.28% | 50 | -2.48% |
| H=7 (0.000162) | 3 | +8.29% | 34 | -1.68% |
| H=7 (0.000162) | 9 | +8.86% | 32 | -1.87% |
| H=14 (0.000081) | 1 | +7.22% | 154 | -3.32% |
| H=14 (0.000081) | 3 | +8.68% | 74 | -2.36% |
| H=14 (0.000081) | 9 | +9.34% | 42 | -2.44% |
| H=30 (0.000038) | 1 | +1.60% | 572 | -11.00% |
| H=30 (0.000038) | 3 | +8.14% | 152 | -2.48% |
| H=30 (0.000038) | 9 | +9.70% | 44 | -2.22% |
| H=90 (0.000013) | 1 | -2.58% | 874 | -19.65% |
| H=90 (0.000013) | 3 | +7.05% | 232 | -2.88% |
| H=90 (0.000013) | 9 | +9.60% | 48 | -2.32% |
| H=inf (0.000000) | 1 | -4.24% | 994 | -22.88% |
| H=inf (0.000000) | 3 | +6.55% | 268 | -3.04% |
| H=inf (0.000000) | 9 | +9.63% | 48 | -2.32% |

## What this backtest can't capture

- **Exchange failure or frozen withdrawals.** This is the biggest risk. In Nov 2022, FTX froze withdrawals, and carry traders there lost both legs at once, whatever the funding paid. A backtest on the exchange's own data can't price that.
- **Auto-deleveraging (ADL).** In a crash, Binance can close profitable positions against bankrupt ones. A hedged short is in profit in a crash, so it can be closed and the spot leg left unhedged. That's not modelled.
- **Crowding.** When more capital runs this trade, funding falls. Past rates are no promise of future ones.
- **Tax.** Not included. Funding and the closing of each leg may be taxed differently.
- **Fills.** There are no historical order books, so each fill is the 5m close plus 1 bp. That's fine for 10,000 USDT on BTCUSDT; it is not fine for size.
- **Fees.** Today's VIP0 fees are used for every year. The futures rate is from Binance's FAQ, because the live table didn't render on 27 Nov 2026.
- **Margin mode.** The short is isolated margin with a separate USDT reserve. Portfolio margin would use the spot BTC as collateral and tie up less capital, but that's a different account type.

![NAV](nav.png)

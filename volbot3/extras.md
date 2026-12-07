# volbot3: two numbers the pre-registration doesn't have

Written on 2 Dec 2026 while the train run was loading its data, before any volbot3 result existed. The owner asked
for these two numbers through the main session, after the research rule of 29 Nov 2026: every new pre-registration
reports the max drawdown against buy-and-hold of the same coins and the return against cash.
`volbot3/preregistration.toml` (6cd8735, before that rule took effect for it) reports only the max drawdown of
cumulative net in USDT. So these are descriptive. They never change the gate or a verdict, and they're defined here,
before the numbers, so they can't be chosen to suit them.

Per version, train period 2023-01-01 to 2024-12-31 only, from the version's trades (`out/volbot3_train_trades_<version>.csv`)
and volbot's hourly panel:

1. **Capital.** 1,000 USDT (the fixed notional of one trade) times the most positions the version held at the same
   time in 2023-24. A trade is open from its entry bar to its exit bar.
2. **Return against cash.** The version's total net in USDT (after fees, slippage and funding, as scored) divided by
   that capital. Cash is USDT held idle, with a return of 0.
3. **Max drawdown of the version.** The largest peak-to-trough fall of cumulative net USDT (closed trades, in exit
   order; open positions not marked, as the pre-registration reports it), as a share of the capital.
4. **Buy-and-hold of the same coins.** The coins the version traded in 2023-24, equal weight: the capital is split
   evenly, each share stays in cash until the coin's first hourly close in the period, then buys it and holds it to
   the last close of 2024. No fees, no funding, long only. Reported: total return and the max drawdown of the
   basket's value (peak to trough, hourly closes), both as a share of the capital.

Both read only 2023-24. Nothing here touches the seen period (2025 - Oct 2026).

## Added 2 Dec 2026, after the seen read

The same four numbers, with the same definitions, for the seen period 2025-01-01 to 2026-10-31
(`python -I -X utf8 -m lmap.volbot3.extras seen` writes `volbot3/extras_seen.json`). This was added after the seen
read had printed its per-trade numbers, so it is labelled seen, not evidence. Nothing in it was chosen: the period is
the pre-registration's seen period, and the definitions above are unchanged.

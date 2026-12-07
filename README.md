# Pre-registered crypto backtests

Do common crypto trading ideas make money after costs? This project tested 118 versions of them on public Binance data, with paper money. **None has passed.**

By 7 December 2026, 56 had failed, 42 were inconclusive, and 11 forward tests had no verdict yet. The other 9 were stopped early, never traded, or were side checks.

Each test's rules and pass mark were written down before it was scored.

Paper money only: there is no exchange account, no order and no key. Nothing here is advice to buy or trade anything.

[Read the case study](https://aspandos.com/work/trading-research/)

## What was tested

| Idea | Failed | Inconclusive |
|---|---:|---:|
| Price is drawn to liquidation levels, or swings more near them ([BTC](docs/map-method.md), [ETH and SOL](alt/report.md)) | 3 | 3 |
| [Day-trading rules](daytrade/report.md) | 10 | 2 |
| [Chart patterns](patterns/report.md) | 5 | 19 |
| [Funding carry](carry/report.md), collecting funding while hedged | 6 | 0 |
| Fast momentum, by [minute](s1hist/report.md) and by [second](s1sec/report.md) | 7 | 0 |
| [Biggest daily gainers and losers](movers/report.md) | 5 | 3 |
| [Trend following and machine learning](trendml/report.md) | 2 | 2 |
| [Crowded funding rates](crowd/report.md) | 10 | 10 |
| [Sudden funding drops](fundchg/report.md) | 4 | 2 |
| [Slow trend on BTC and ETH](slowtrend/report.md) | 3 | 1 |
| A paper test of buying and selling after liquidation bursts ([CRITERIA.md](CRITERIA.md)) | 1 | 0 |

Another 65 candidates were only screened on training data: a [volatile-coin model](volbot/report.md) and its [second](volbot2/report.md) and [third](volbot3/report.md) versions, [pump prediction](pumps/report.md), [funding carry on more coins](fundcarry/report.md), a [risk brake](riskbrake/report.md) and some smaller screens. One of them met its screening bar, then lost money on later data.

The forward tests are registered, and the first is scored on or after 27 January 2027. Their interim numbers are left out. Every version tried is in [research/ledger.toml](research/ledger.toml).

## How a test works

1. A `preregistration.toml` fixes the rules, costs, periods and pass mark.
2. The code is checked on a training period.
3. The test period is scored once. The run is logged in `out/`.
4. The result goes into the ledger, whatever it is.

Most trading tests are also compared with a twin that trades at the same moments in a random direction. In the fast tests, costs decided the result: the average gain per trade before costs was smaller than the fees and the spread. Some rules were amended, always with a date, and [HISTORY.md](HISTORY.md) lists when each study was fixed and scored.

## Who did what

AI agents (Claude Code) wrote the code, ran the tests and wrote the reports under the author's direction. The author chose the questions and made the stop and go decisions. No code review by the author and no outside audit is claimed. The double checks and rechecks in the files were also done by AI models.

## Run the tests

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.14 if you don't have it.

```
uv sync
uv run pytest -q
```

The tests use made-up data, so nothing has to be downloaded from Binance. They take a few minutes, and one is skipped because it needs the private history. They have been run on Windows 11 only.

## Get the data

No market data is included, because Binance Vision's terms don't allow hosting it. The files are free at [data.binance.vision](https://data.binance.vision) and need no account. This fetches the files of the liquidation study into `data/` and checks them:

```
uv run python -X utf8 -m lmap download
```

Some other studies have their own download step, for example `uv run python -X utf8 -m lmap.s1hist download` (543 MB). Each `preregistration.toml` names its files. Avoid `lmap.dataplan` unless you want many gigabytes.

The studies on many coins can't be rerun from this copy, because their file lists aren't included: gainers and losers, machine learning, funding drops, pumps, the volatile-coin models, and parts of the funding studies.

The code only reads public data. A few commands also contact Binance's public API, Deribit or Tardis, whose own terms apply.

## Reading the files

- "The owner" is the author of this project. "Claude" and "a session" are the AI agents.
- Short commit ids in the files point to a private history that isn't published.
- The wording of the rule files was cleaned for this copy, mainly by removing quoted chat messages. No rule, date or number in them changed.
- The live recorder, the paper bots, the local chart and the forward-test code are left out, so some files mention scripts and documents that aren't here. One section of the map report is also left out because of data terms. So are the daily and weekly series and funding rates in some result files, which could stand in for the market data.

## Licence

The code is under the [MIT licence](LICENSE). The reports, charts, rule files and result files are under [CC BY-NC-SA 4.0](LICENSE-results.txt). Data: Binance Vision, CC BY-NC-SA 4.0. This project isn't connected with Binance.

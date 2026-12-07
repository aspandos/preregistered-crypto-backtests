# When each study was fixed and scored

This is the author's own record, taken from a private git history and the run logs in `out/`. It isn't proof: commit times can be set by whoever makes the commit, and the history behind these ids isn't published.

All times are UTC, in 2026. "Rules fixed" is the commit that added the rules. "Pass mark agreed" is the commit that recorded the owner's yes, where that was a separate step. "Scored" is the start of the run and the code it ran on.

## Backtests

| Study | Rules fixed | Pass mark agreed | Scored | Result |
|---|---|---|---|---|
| Liquidation map, BTC | 27 Nov 21:14 `3b3be25` | 27 Nov 22:00 `1df637e` | 27 Nov 22:00 `96c6a1e` (crashed), 22:23 `c98a3e3` | 1 inconclusive, 1 fail |
| Funding carry, BTC | 27 Nov 22:12 `448c6f5` | 27 Nov 22:03 `f300214` | 27 Nov 22:32 `4d42dec`, 22:34 `be37d9e` | 2 fail |
| Day-trading rules, BTC | 28 Nov 00:20 `8637c87` | 28 Nov 11:41 `0df7523` | 28 Nov 11:42 `a4397cf` | 3 fail, 1 inconclusive |
| Map, carry and day-trading rules, ETH and SOL | 28 Nov 13:43 `b52d260` | same | 28 Nov 15:03 to 15:04 `32d5221`, `a37f767` | 13 fail, 3 inconclusive |
| Fast momentum, 1-minute data | 28 Nov 13:49 `781333b` | 28 Nov 13:56 `3bf9d66` | 28 Nov 14:05 `f3b51b2` | 6 fail |
| Chart patterns, BTC | 28 Nov 13:58 `f39eb04` | 28 Nov 14:03 `5bf53e6` | 28 Nov 14:04 `b2c65ba` | 2 fail, 6 inconclusive |
| Chart patterns, ETH and SOL | same | same | 28 Nov 14:31 `e7891b4`, 14:59 `f8a4a18` | 3 fail, 13 inconclusive |
| Fast momentum, per second | 28 Nov 14:38 `0fa09c3` | 28 Nov 14:51 `91a5120` | 28 Nov 14:54 `03ca57a` | 1 fail |
| Biggest gainers and losers | 28 Nov 16:33 `5c559dc` | 28 Nov 16:41 `07c16b4` | 28 Nov 21:37 `8d9bdc2` | 5 fail, 3 inconclusive |
| Trend and machine learning | 28 Nov 22:58 `6c4e3b0` | 28 Nov 23:23 `8373388` | 28 Nov 23:29 `953abf4` | 2 fail, 2 inconclusive |
| Crowded funding, BTC, ETH and SOL | 29 Nov 13:07 `6c54a24` | 29 Nov 13:21 `78caf42` | 29 Nov 13:21 to 13:24 `78caf42` | 10 fail, 10 inconclusive |
| Sudden funding drops | 29 Nov 17:11 `233a654` | same | 29 Nov 18:37 `b63bf3b` | 4 fail, 2 inconclusive |
| Slow trend, BTC and ETH | 29 Nov 19:17 `cafe491` | 29 Nov 19:29 `604936c` | 29 Nov 19:38 `4bf5fb4` | 3 fail, 1 inconclusive |

Two side checks of the liquidation map were scored on 28 Nov at 00:20 (`da8034d`). One found no support. The other's result isn't published, because its data source doesn't allow it.

Some points a reader should know:

- The first scoring of the liquidation map crashed after it had printed part of the test results, about when `CRITERIA.md` was committed. One "too few samples" label was chosen after that. Both are explained in [docs/map-method.md](docs/map-method.md) and [CRITERIA.md](CRITERIA.md).
- The carry backtest was run twice, and both runs are in its log. On ETH it crashed at 15:03:26 while saving a file, and was run again at 15:04:06.
- For sudden funding drops, the files give the owner's yes as "about 18:40". That time is rough: the run was started at 18:37 with the yes already written in its log entry.
- Slow trend was scored on 2018 to 2024 prices that were already well known.

## Screens on training data

These could not pass. A candidate that met its bar could only move on to a further test. "Later data" is January 2025 to October 2026, read once and labelled "seen, not evidence".

| Study | Rules fixed | Training run | Later data | Result |
|---|---|---|---|---|
| Volatile-coin model | 29 Nov 14:14 `c8c0fb4` | 29 Nov 14:26 `984ba26` | 29 Nov 15:32 `85b9b45` | one version met the bar, then lost money on later data |
| Volatile-coin model 2 | 29 Nov 16:43 `9583aeb` | 29 Nov 16:51 `7329169` | 29 Nov 17:05 `4842a87` | missed the bar |
| Funding carry on BTC, ETH and SOL | 29 Nov 16:43 `fa7f629` | 29 Nov 16:52 `b78db46` | 29 Nov 16:54 `c191993` | inconclusive |
| Funding carry on the top 50 coins | 29 Nov 16:43 `fa7f629` | 29 Nov 18:06 `50c15f2` | 29 Nov 18:16 `6b569cd` | missed the bar |
| Pump prediction | 29 Nov 17:38 `8d0b532` | 29 Nov 17:43 `1504293` | 29 Nov 17:52 `bb4541d` | missed the bar |
| Volatile-coin model 3 | 29 Nov 18:16 `6cd8735` | 2 Dec 17:20 `6ba24c0` | 2 Dec 19:01 `c544c71` | missed the bar |
| Risk brake | 3 Dec 18:13 `58968e9` | 3 Dec 18:34 `268d95c` | 3 Dec 18:37 `53d0ab5` | no verdict from history |

## Paper tests that ended

| Test | Started | Ended | Result |
|---|---|---|---|
| Fast momentum on BTC | 27 Nov | 28 Nov 22:17 | stopped by the owner, no verdict |
| Fast momentum on ETH and SOL (two tests) | 28 Nov 12:51 | 28 Nov 22:17 | stopped by the owner, no verdict |
| Liquidation bursts, pool of 9 coins | 28 Nov 16:19 | 28 Nov 16:23 | replaced before any trade |
| Liquidation bursts, rolling top 20 coins | 28 Nov 17:00 | 29 Nov 10:53 | fail |
| Liquidation bursts on BTC | 27 Nov | 29 Nov 15:38 | stopped by the owner, no verdict |
| Funding carry (two tests) | 27 Nov | 29 Nov 15:38 | stopped by the owner, no verdict |

## Forward tests without a verdict

| Test | Rules fixed | Agreed | Verdict due |
|---|---|---|---|
| Biggest gainers and losers (4) | 28 Nov 22:00 `b956afd` | 28 Nov 22:01 `e8bb7a8` | on or after 27 Jan 2027 |
| Trend and machine learning (1) | 28 Nov 23:44 `d8994c1` | 28 Nov 23:50 `0bd07fc` | after 1 Nov 2027 |
| Slow trend (1) | 29 Nov 19:17 `cafe491` | 29 Nov 19:29 `604936c` | after 29 Nov 2027 |
| Risk brake (3) | 3 Dec 18:13 `58968e9` | same | on or after 7 Dec 2027 |
| Order book as a filter (2) | 4 Dec 22:19 `a2e967d` | 4 Dec 22:23 `4be7e32` | 26 weeks from 1 Jan 2027 |

The rules of the last one are in [CRITERIA.md](CRITERIA.md), section 21.

## Verdicts
| Test | Verdict | Trades | Net per trade, bp (99.375% interval) | Gross, bp | Rule − timing twin, bp (interval) | Rule − direction twin, bp (interval) |
|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | **fail** | 56 | −62.9 (−174, +52) | −50.3 | −50.5 (−162, +65) | −50.9 (−162, +64) |
| Double top/bottom 4h | **fail** | 76 | −54.7 (−185, +91) | −42.7 | −42.4 (−174, +103) | −42.7 (−173, +103) |
| Triangle breakout 4h | **inconclusive** | 13 | −47.7 (−350, +280) | −36.9 | −36.1 (−341, +289) | −35.6 (−338, +291) |
| Rectangle breakout 4h | **inconclusive** | 13 | −161.6 (−430, −13) | −152.1 | −151.9 (−421, −5) | −149.6 (−417, −1) |
| Head-and-shoulders 1d | **inconclusive** | 6 | +404.4 (−780, +1,983) | +401.7 | +405.8 (−786, +2,005) | +416.6 (−768, +1,996) |
| Double top/bottom 1d | **inconclusive** | 9 | −227.2 (−1,369, +789) | −216.6 | −211.7 (−1,340, +816) | −215.4 (−1,358, +801) |
| Triangle breakout 1d | **inconclusive** | 1 | −147.6 (−148, −148) | −136.1 | −167.2 (−167, −167) | −135.5 (−135, −135) |
| Rectangle breakout 1d | **inconclusive** | 0 | n/a n/a | n/a | n/a n/a | n/a n/a |

## Test period detail
| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | Twins: direction; timing long / short, bp | SD, bp | Hit rate | Long share | Total net, USDT | 2025, USDT | 2026, USDT | Worst month, USDT | Max drawdown, USDT | MDE, bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | 56 (81; 25 / 0) | HS 26, IHS 30 | −50.3 / 12.0 / +0.6 | −12.0; −18.0 / −6.0 | 320 | 39% | 54% | −3,522 | −921 | −2,601 | 2025-12: −1,490 | 4,866 (48.7%) | 107 |
| Double top/bottom 4h | 76 (126; 49 / 1) | DBOT 40, DTOP 36 | −42.7 / 12.0 / −0.0 | −12.0; −18.0 / −6.0 | 435 | 47% | 53% | −4,157 | −1,536 | −2,621 | 2026-08: −2,140 | 5,392 (53.9%) | 125 |
| Triangle breakout 4h | 13 (14; 1 / 0) | TBOT 6, TTOP 7 | −36.9 / 12.1 / −1.3 | −12.1; −18.0 / −6.0 | 454 | 46% | 46% | −619 | −267 | −353 | 2025-09: −745 | 1,635 (16.4%) | 315 |
| Rectangle breakout 4h | 13 (14; 0 / 1) | RBOT 4, RTOP 9 | −152.1 / 12.0 / −2.5 | −12.0; −18.0 / −6.0 | 245 | 31% | 31% | −2,101 | −1,649 | −452 | 2025-12: −772 | 2,290 (22.9%) | 170 |
| Head-and-shoulders 1d | 6 (6; 0 / 0) | HS 4, IHS 2 | +401.7 / 12.3 / −14.9 | −12.3; −43.6 / +19.7 | 1,225 | 50% | 33% | +2,426 | −994 | +3,420 | 2025-07: −547 | 1,666 (16.7%) | 1,250 |
| Double top/bottom 1d | 9 (14; 5 / 0) | DBOT 5, DTOP 4 | −216.6 / 11.8 / −1.2 | −11.8; −43.6 / +19.7 | 1,203 | 56% | 56% | −2,045 | +2,841 | −4,887 | 2026-01: −2,448 | 6,172 (61.7%) | 1,002 |
| Triangle breakout 1d | 1 (2; 1 / 0) | TTOP 1 | −136.1 / 12.1 / −0.6 | −12.1; −43.6 / +19.7 | n/a | 0% | 0% | −148 | no trade | −148 | 2026-02: −148 | 1,672 (16.7%) | n/a |
| Rectangle breakout 1d | 0 (0; 0 / 0) | none | n/a / n/a / n/a | n/a; −43.6 / +19.7 | n/a | n/a | n/a | +0 | no trade | no trade | n/a | 0 (0.0%) | n/a |

## Pass-bar checks
| Check | Head-and-shoulders 4h | Double top/bottom 4h | Triangle breakout 4h | Rectangle breakout 4h | Head-and-shoulders 1d | Double top/bottom 1d | Triangle breakout 1d | Rectangle breakout 1d |
|---|---|---|---|---|---|---|---|---|
| 1 test net ci above 0 | no | no | no | no | no | no | no | no |
| 2 rule minus direction twin ci above 0 | no | no | no | no | no | no | no | no |
| 3 rule minus timing twin ci above 0 | no | no | no | no | no | no | no | no |
| 4 each test year positive | no | no | no | no | no | no | no | no |
| 5 train mean net above 0 | yes | no | no | no | no | yes | no | yes |
| 6 test drawdown below limit | no | no | yes | no | yes | no | yes | yes |
| 7 at least 30 test trades | yes | yes | no | no | no | no | no | no |
| **Verdict** | **fail** | **fail** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** |

## Train part of the test run
| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 112 | +12.5 (−109, +128) | +25.3 (−95, +143) | +23.7 | +7.7 (153) |
| Double top/bottom 4h | 147 | −95.6 (−226, +30) | −86.6 (−216, +38) | −81.7 | −2.6 (208) |
| Triangle breakout 4h | 50 | −2.5 (−209, +199) | +12.9 (−190, +215) | +7.2 | −1.6 (60) |
| Rectangle breakout 4h | 17 | −53.9 (−492, +295) | −44.3 (−474, +301) | −38.3 | +38.4 (18) |
| Head-and-shoulders 1d | 5 | −708.7 (−2,244, +1,216) | −749.2 (−2,496, +964) | −626.4 | −92.2 (8) |
| Double top/bottom 1d | 7 | +52.7 (−1,236, +1,057) | −48.2 (−1,488, +1,017) | +74.6 | −43.1 (9) |
| Triangle breakout 1d | 2 | −427.4 (−1,251, +397) | −679.1 (−1,503, +145) | −311.0 | +95.3 (2) |
| Rectangle breakout 1d | 1 | +1,195.7 (+1,196, +1,196) | +944.0 (+944, +944) | +1,285.2 | +6.6 (1) |

## Cost sensitivity, test (mean net per trade, bp)
| Test | As scored | 0 bp slippage | 2 bp slippage | 0.04% fee | No fee or slippage (funding still paid) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | −62.9 | −60.9 | −64.9 | −60.9 | −50.9 |
| Double top/bottom 4h | −54.7 | −52.7 | −56.7 | −52.7 | −42.7 |
| Triangle breakout 4h | −47.7 | −45.6 | −49.7 | −45.6 | −35.6 |
| Rectangle breakout 4h | −161.6 | −159.6 | −163.6 | −159.6 | −149.6 |
| Head-and-shoulders 1d | +404.4 | +406.4 | +402.3 | +406.4 | +416.6 |
| Double top/bottom 1d | −227.2 | −225.3 | −229.2 | −225.3 | −215.4 |
| Triangle breakout 1d | −147.6 | −145.5 | −149.6 | −145.6 | −135.5 |
| Rectangle breakout 1d | n/a | n/a | n/a | n/a | n/a |

## Train-only run (code checks)
| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | Twins: direction; timing long / short, bp | SD, bp | Hit rate | Long share | Total net, USDT | 2020, USDT | 2021, USDT | 2022, USDT | 2023, USDT | 2024, USDT | Worst month, USDT | Max drawdown, USDT | MDE, bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | 112 (153; 41 / 0) | HS 57, IHS 55 | +23.7 / 12.0 / −0.8 | −12.0; +29.1 / −53.2 | 480 | 56% | 49% | +1,400 | −1,238 | −3,533 | +2,643 | +621 | +2,906 | 2021-09: −2,120 | 5,618 (56.2%) | 113 |
| Double top/bottom 4h | 147 (208; 61 / 0) | DBOT 79, DTOP 68 | −81.7 / 12.1 / +1.8 | −12.1; +29.1 / −53.2 | 562 | 47% | 54% | −14,048 | −1,527 | −515 | −7,040 | −205 | −4,761 | 2022-01: −2,550 | 15,108 (151.1%) | 116 |
| Triangle breakout 4h | 50 (60; 10 / 0) | TBOT 29, TTOP 21 | +7.2 / 12.0 / −2.4 | −12.0; +29.1 / −53.2 | 516 | 54% | 46% | −123 | +277 | −2,155 | +2,107 | +952 | −1,305 | 2022-09: −1,149 | 3,198 (32.0%) | 182 |
| Rectangle breakout 4h | 17 (18; 1 / 0) | RBOT 8, RTOP 9 | −38.3 / 12.1 / +3.4 | −12.1; +29.1 / −53.2 | 527 | 41% | 53% | −916 | no trade | −346 | −1,697 | +489 | +638 | 2022-09: −1,328 | 2,825 (28.3%) | 320 |
| Head-and-shoulders 1d | 5 (8; 2 / 1) | HS 2, IHS 3 | −626.4 / 12.0 / +70.2 | −12.0; +251.7 / −276.2 | 1,260 | 20% | 60% | −3,543 | no trade | −1,027 | −3,290 | +774 | no trade | 2022-01: −2,244 | 6,155 (61.6%) | 1,409 |
| Double top/bottom 1d | 7 (9; 2 / 0) | DBOT 5, DTOP 2 | +74.6 / 11.8 / +10.1 | −11.8; +251.7 / −276.2 | 1,021 | 71% | 71% | +369 | no trade | no trade | +44 | −1,148 | +1,473 | 2022-10: −1,411 | 4,172 (41.7%) | 965 |
| Triangle breakout 1d | 2 (2; 0 / 0) | TBOT 2 | −311.0 / 11.8 / +104.6 | −11.8; +251.7 / −276.2 | 1,165 | 50% | 100% | −855 | no trade | −1,251 | no trade | +397 | no trade | 2021-09: −1,251 | 2,824 (28.2%) | 2,060 |
| Rectangle breakout 1d | 1 (1; 0 / 0) | RTOP 1 | +1,285.2 / 12.9 / +76.6 | −12.9; +251.7 / −276.2 | n/a | 100% | 100% | +1,196 | no trade | no trade | no trade | +1,196 | no trade | 2023-11: +1,196 | 1,167 (11.7%) | n/a |

## Train-only run, short
| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 112 | +12.5 (−109, +128) | +25.3 (−95, +143) | +23.7 | +7.7 (153) |
| Double top/bottom 4h | 147 | −95.6 (−226, +30) | −86.6 (−216, +38) | −81.7 | −2.6 (208) |
| Triangle breakout 4h | 50 | −2.5 (−209, +199) | +12.9 (−190, +215) | +7.2 | −1.6 (60) |
| Rectangle breakout 4h | 17 | −53.9 (−492, +295) | −44.3 (−474, +301) | −38.3 | +38.4 (18) |
| Head-and-shoulders 1d | 5 | −708.7 (−2,244, +1,216) | −749.2 (−2,496, +964) | −626.4 | −92.2 (8) |
| Double top/bottom 1d | 7 | +52.7 (−1,236, +1,057) | −48.2 (−1,488, +1,017) | +74.6 | −43.1 (9) |
| Triangle breakout 1d | 2 | −427.4 (−1,251, +397) | −679.1 (−1,503, +145) | −311.0 | +95.3 (2) |
| Rectangle breakout 1d | 1 | +1,195.7 (+1,196, +1,196) | +944.0 (+944, +944) | +1,285.2 | +6.6 (1) |

## Shuffled-train check (5m returns permuted, seed 0)
| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 93 | −6.0 (−207, +186) | +1.7 (−203, +195) | +6.2 | +4.2 (117) |
| Double top/bottom 4h | 112 | +4.8 (−144, +168) | +25.1 (−128, +189) | +15.8 | −12.1 (161) |
| Triangle breakout 4h | 26 | +38.2 (−367, +501) | +63.7 (−337, +529) | +45.3 | +2.7 (29) |
| Rectangle breakout 4h | 7 | −215.0 (−1,008, +533) | −194.7 (−969, +487) | −207.0 | +27.8 (8) |
| Head-and-shoulders 1d | 7 | +128.3 (−1,039, +1,659) | +88.7 (−1,015, +1,595) | +193.8 | −110.3 (8) |
| Double top/bottom 1d | 6 | +194.8 (−3,999, +4,399) | +85.9 (−3,623, +4,048) | +237.7 | −24.8 (6) |
| Triangle breakout 1d | 7 | −412.0 (−1,338, +908) | −347.8 (−1,045, +674) | −402.2 | −105.6 (8) |
| Rectangle breakout 1d | 0 | n/a n/a | n/a n/a | n/a | n/a (0) |

## Replication ETHUSDT: verdicts (scored 2026-11-28T14:31:33Z at e7891b4)
| Test | Verdict | Trades | Net per trade, bp (99.375% interval) | Gross, bp | Rule − timing twin, bp (interval) | Rule − direction twin, bp (interval) |
|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | **inconclusive** | 49 | +59.9 (−157, +381) | +73.3 | +71.9 (−145, +393) | +72.0 (−145, +393) |
| Double top/bottom 4h | **fail** | 67 | −112.2 (−395, +206) | −100.3 | −100.2 (−383, +219) | −100.2 (−383, +218) |
| Triangle breakout 4h | **inconclusive** | 16 | +9.8 (−289, +388) | +22.5 | +22.3 (−277, +402) | +21.9 (−277, +400) |
| Rectangle breakout 4h | **inconclusive** | 8 | −48.8 (−408, +485) | −38.1 | −38.7 (−397, +494) | −36.9 (−396, +497) |
| Head-and-shoulders 1d | **inconclusive** | 5 | −645.4 (−3,079, +1,239) | −644.5 | −636.5 (−3,051, +1,236) | −633.0 (−3,065, +1,252) |
| Double top/bottom 1d | **inconclusive** | 4 | +386.3 (−270, +1,070) | +390.3 | +414.0 (−242, +1,097) | +398.0 (−258, +1,081) |
| Triangle breakout 1d | **inconclusive** | 4 | +853.8 (−36, +1,674) | +856.9 | +881.5 (−8, +1,702) | +865.2 (−24, +1,685) |
| Rectangle breakout 1d | **inconclusive** | 1 | −1,277.0 (−1,277, −1,277) | −1,299.6 | −1,249.3 (−1,249, −1,249) | −1,264.1 (−1,264, −1,264) |

## Replication ETHUSDT: test detail
| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | Twins: direction; timing long / short, bp | SD, bp | Hit rate | Long share | Total net, USDT | 2025, USDT | 2026, USDT | Worst month, USDT | Max drawdown, USDT | MDE, bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | 49 (71; 22 / 0) | HS 25, IHS 24 | +73.3 / 12.0 / +1.4 | −12.0; −15.8 / −8.2 | 676 | 51% | 49% | +2,937 | +2,432 | +505 | 2025-01: −1,915 | 5,424 (54.2%) | 241 |
| Double top/bottom 4h | 67 (105; 37 / 1) | DBOT 34, DTOP 33 | −100.3 / 12.0 / −0.1 | −12.0; −15.8 / −8.2 | 832 | 48% | 51% | −7,519 | −5,131 | −2,388 | 2026-06: −3,285 | 10,698 (107.0%) | 254 |
| Triangle breakout 4h | 16 (21; 5 / 0) | TBOT 9, TTOP 7 | +22.5 / 12.0 / +0.6 | −12.0; −15.8 / −8.2 | 521 | 44% | 56% | +157 | −492 | +649 | 2025-01: −1,076 | 2,538 (25.4%) | 326 |
| Rectangle breakout 4h | 8 (9; 0 / 1) | RBOT 2, RTOP 6 | −38.1 / 11.9 / −1.2 | −11.9; −15.8 / −8.2 | 441 | 38% | 25% | −391 | +426 | −817 | 2026-09: −693 | 2,479 (24.8%) | 389 |
| Head-and-shoulders 1d | 5 (6; 1 / 0) | HS 2, IHS 3 | −644.5 / 12.4 / −11.5 | −12.4; +3.7 / −27.7 | 1,674 | 40% | 60% | −3,227 | −3 | −3,225 | 2026-08: −3,079 | 5,476 (54.8%) | 1,872 |
| Double top/bottom 1d | 4 (5; 0 / 1) | DTOP 4 | +390.3 / 11.7 / −7.7 | −11.7; +3.7 / −27.7 | 685 | 50% | 0% | +1,545 | +1,070 | +476 | 2026-04: −270 | 2,359 (23.6%) | 857 |
| Triangle breakout 1d | 4 (4; 0 / 0) | TBOT 1, TTOP 3 | +856.9 / 11.4 / −8.3 | −11.4; +3.7 / −27.7 | 709 | 75% | 0% | +3,415 | +2,708 | +708 | 2026-02: −36 | 2,271 (22.7%) | 886 |
| Rectangle breakout 1d | 1 (1; 0 / 0) | RTOP 1 | −1,299.6 / 12.9 / −35.5 | −12.9; +3.7 / −27.7 | n/a | 0% | 0% | −1,277 | no trade | −1,277 | 2026-09: −1,277 | 1,792 (17.9%) | n/a |

## Replication ETHUSDT: pass-bar checks
| Check | Head-and-shoulders 4h | Double top/bottom 4h | Triangle breakout 4h | Rectangle breakout 4h | Head-and-shoulders 1d | Double top/bottom 1d | Triangle breakout 1d | Rectangle breakout 1d |
|---|---|---|---|---|---|---|---|---|
| 1 test net ci above 0 | no | no | no | no | no | no | no | no |
| 2 rule minus direction twin ci above 0 | no | no | no | no | no | no | no | no |
| 3 rule minus timing twin ci above 0 | no | no | no | no | no | no | no | no |
| 4 each test year positive | yes | no | no | no | no | yes | yes | no |
| 5 train mean net above 0 | yes | yes | yes | no | no | yes | yes | no |
| 6 test drawdown below limit | no | no | no | no | no | no | no | yes |
| 7 at least 30 test trades | yes | yes | no | no | no | no | no | no |
| **Verdict** | **inconclusive** | **fail** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** |

## Replication ETHUSDT: train part
| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 95 | +26.5 (−143, +209) | +44.8 (−128, +232) | +36.1 | +1.9 (123) |
| Double top/bottom 4h | 110 | +46.5 (−113, +211) | +58.5 (−100, +226) | +59.6 | +29.2 (159) |
| Triangle breakout 4h | 43 | +7.9 (−269, +288) | +11.2 (−268, +289) | +26.1 | +5.3 (54) |
| Rectangle breakout 4h | 14 | −7.4 (−342, +323) | −10.7 (−360, +341) | +14.9 | +51.3 (17) |
| Head-and-shoulders 1d | 8 | −103.9 (−1,271, +921) | −91.6 (−1,136, +1,086) | −82.1 | +40.5 (9) |
| Double top/bottom 1d | 11 | +696.6 (−1,099, +2,852) | +739.7 (−974, +2,720) | +710.8 | +142.5 (14) |
| Triangle breakout 1d | 5 | +1,069.5 (−792, +3,829) | +1,014.1 (−1,118, +4,180) | +1,153.4 | +283.4 (5) |
| Rectangle breakout 1d | 0 | n/a n/a | n/a n/a | n/a | n/a (0) |

## Replication SOLUSDT: verdicts (scored 2026-11-28T14:59:05Z at f8a4a18)
| Test | Verdict | Trades | Net per trade, bp (99.375% interval) | Gross, bp | Rule − timing twin, bp (interval) | Rule − direction twin, bp (interval) |
|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | **fail** | 41 | −51.0 (−325, +259) | −39.5 | −41.3 (−315, +267) | −39.1 (−313, +271) |
| Double top/bottom 4h | **fail** | 50 | −53.7 (−264, +139) | −41.2 | −42.3 (−252, +152) | −41.7 (−252, +151) |
| Triangle breakout 4h | **inconclusive** | 19 | −39.2 (−457, +378) | −27.6 | −27.9 (−439, +390) | −27.2 (−445, +390) |
| Rectangle breakout 4h | **inconclusive** | 5 | −402.8 (−703, −52) | −388.6 | −383.0 (−678, −53) | −391.1 (−691, −40) |
| Head-and-shoulders 1d | **inconclusive** | 2 | +599.4 (−682, +1,881) | +631.8 | +534.6 (−747, +1,816) | +611.0 (−670, +1,892) |
| Double top/bottom 1d | **inconclusive** | 6 | −601.8 (−2,295, +959) | −616.9 | −589.8 (−2,237, +894) | −590.3 (−2,285, +970) |
| Triangle breakout 1d | **inconclusive** | 4 | −342.5 (−1,989, +518) | −320.8 | −292.2 (−1,900, +454) | −330.9 (−1,978, +530) |
| Rectangle breakout 1d | **inconclusive** | 0 | n/a n/a | n/a | n/a n/a | n/a n/a |

## Replication SOLUSDT: test detail
| Test | Trades (detections in period; skipped: open / edge) | Types | Gross / cost / funding, bp | Twins: direction; timing long / short, bp | SD, bp | Hit rate | Long share | Total net, USDT | 2025, USDT | 2026, USDT | Worst month, USDT | Max drawdown, USDT | MDE, bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Head-and-shoulders 4h | 41 (54; 13 / 0) | HS 24, IHS 17 | −39.5 / 11.9 / −0.3 | −11.9; −25.1 / +1.1 | 620 | 44% | 41% | −2,092 | −1,010 | −1,082 | 2025-05: −1,286 | 4,005 (40.0%) | 242 |
| Double top/bottom 4h | 50 (77; 26 / 1) | DBOT 24, DTOP 26 | −41.2 / 12.1 / +0.5 | −12.1; −25.1 / +1.1 | 644 | 52% | 48% | −2,686 | −3,768 | +1,082 | 2025-04: −1,672 | 5,735 (57.4%) | 228 |
| Triangle breakout 4h | 19 (23; 4 / 0) | TBOT 7, TTOP 12 | −27.6 / 12.0 / −0.4 | −12.0; −25.1 / +1.1 | 602 | 47% | 47% | −745 | −1,076 | +332 | 2025-01: −2,154 | 3,617 (36.2%) | 345 |
| Rectangle breakout 4h | 5 (5; 0 / 0) | RBOT 3, RTOP 2 | −388.6 / 11.7 / +2.5 | −11.7; −25.1 / +1.1 | 309 | 0% | 80% | −2,014 | −759 | −1,256 | 2026-10: −703 | 2,361 (23.6%) | 346 |
| Head-and-shoulders 1d | 2 (2; 0 / 0) | HS 2 | +631.8 / 11.6 / +20.9 | −11.6; −88.7 / +64.8 | 1,812 | 50% | 0% | +1,199 | no trade | +1,199 | 2026-03: −682 | 2,041 (20.4%) | 3,204 |
| Double top/bottom 1d | 6 (8; 2 / 0) | DBOT 3, DTOP 3 | −616.9 / 11.5 / −26.6 | −11.5; −88.7 / +64.8 | 1,420 | 33% | 50% | −3,611 | −3,793 | +182 | 2025-02: −2,834 | 6,137 (61.4%) | 1,449 |
| Triangle breakout 1d | 4 (4; 0 / 0) | TBOT 1, TTOP 3 | −320.8 / 11.6 / +10.2 | −11.6; −88.7 / +64.8 | 1,143 | 50% | 75% | −1,370 | −1,702 | +332 | 2025-10: −1,989 | 4,760 (47.6%) | 1,429 |
| Rectangle breakout 1d | 0 (0; 0 / 0) | none | n/a / n/a / n/a | n/a; −88.7 / +64.8 | n/a | n/a | n/a | +0 | no trade | no trade | n/a | 0 (0.0%) | n/a |

## Replication SOLUSDT: pass-bar checks
| Check | Head-and-shoulders 4h | Double top/bottom 4h | Triangle breakout 4h | Rectangle breakout 4h | Head-and-shoulders 1d | Double top/bottom 1d | Triangle breakout 1d | Rectangle breakout 1d |
|---|---|---|---|---|---|---|---|---|
| 1 test net ci above 0 | no | no | no | no | no | no | no | no |
| 2 rule minus direction twin ci above 0 | no | no | no | no | no | no | no | no |
| 3 rule minus timing twin ci above 0 | no | no | no | no | no | no | no | no |
| 4 each test year positive | no | no | no | no | no | no | no | no |
| 5 train mean net above 0 | no | yes | no | no | yes | no | yes | no |
| 6 test drawdown below limit | no | no | no | no | no | no | no | yes |
| 7 at least 30 test trades | yes | yes | no | no | no | no | no | no |
| **Verdict** | **fail** | **fail** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** | **inconclusive** |

## Replication SOLUSDT: train part
| Test | Trades | Net per trade, bp (interval) | Rule − timing twin, bp (interval) | Gross, bp | LMW one-bar return after detection, bp (n) |
|---|---|---|---|---|---|
| Head-and-shoulders 4h | 53 | −0.1 (−599, +487) | −28.2 (−603, +447) | +14.2 | +28.3 (66) |
| Double top/bottom 4h | 82 | +66.9 (−299, +496) | +59.0 (−303, +489) | +70.1 | −41.7 (111) |
| Triangle breakout 4h | 42 | −103.4 (−540, +367) | −145.9 (−577, +302) | −87.6 | −35.2 (53) |
| Rectangle breakout 4h | 4 | −403.1 (−1,263, +779) | −555.0 (−1,415, +627) | −396.0 | −13.0 (5) |
| Head-and-shoulders 1d | 3 | +2,215.7 (−242, +4,559) | +1,819.4 (−1,457, +5,800) | +2,087.3 | +345.2 (4) |
| Double top/bottom 1d | 4 | −3,545.9 (−11,942, +1) | −4,146.9 (−10,701, −1,213) | −3,577.6 | −509.4 (4) |
| Triangle breakout 1d | 4 | +711.3 (−455, +1,181) | +1,338.0 (−33, +2,325) | +734.7 | +40.2 (5) |
| Rectangle breakout 1d | 1 | −1,400.7 (−1,401, −1,401) | −160.2 (−160, −160) | −795.9 | +96.1 (1) |

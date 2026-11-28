# Daily ETF rules vs just holding (next-open fills, 5 bp a side)

| Window | Rule | Beats hold? | Win rate | PF | Trades | In market | CAGR | Sharpe | Worst drop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | buy_hold | - | - | - | 0 | 100% | +6.2% | 0.36 | -34.5% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | rsi2 | yes | 73% | 1.64 | 78 | 9% | +2.4% | 0.4 | -8.9% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | ibs | yes | 72% | 1.83 | 386 | 43% | +18.8% | 1.05 | -24.9% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | double7 | no | 70% | 1.31 | 88 | 23% | +2.4% | 0.28 | -14.4% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | tom | yes | 57% | 1.74 | 140 | 14% | +6.0% | 0.71 | -10.8% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | trend200 | yes | 23% | 1.96 | 53 | 63% | +5.5% | 0.47 | -16.6% |
| 4-ETF book 2020-2022 (covid crash, 2022 bear) | trend40w | no | 20% | 2.43 | 20 | 62% | +6.8% | 0.56 | -17.0% |
| 4-ETF book 2023-2026 (holdout) | buy_hold | - | - | - | 0 | 100% | +22.4% | 1.33 | -20.2% |
| 4-ETF book 2023-2026 (holdout) | rsi2 | no | 72% | 2.19 | 152 | 14% | +4.9% | 1.01 | -4.1% |
| 4-ETF book 2023-2026 (holdout) | ibs | no | 66% | 1.39 | 388 | 41% | +5.3% | 0.53 | -14.3% |
| 4-ETF book 2023-2026 (holdout) | double7 | no | 75% | 2.25 | 167 | 36% | +8.2% | 0.95 | -10.8% |
| 4-ETF book 2023-2026 (holdout) | tom | no | 56% | 1.16 | 172 | 14% | +1.3% | 0.23 | -11.7% |
| 4-ETF book 2023-2026 (holdout) | trend200 | no | 44% | 5.63 | 34 | 89% | +15.7% | 1.21 | -10.7% |
| 4-ETF book 2023-2026 (holdout) | trend40w | no | 59% | 7.02 | 17 | 87% | +15.8% | 1.21 | -9.5% |
| SPY 2001-2008 (before the RSI(2) book) | buy_hold | - | - | - | 0 | 100% | -2.6% | -0.02 | -50.8% |
| SPY 2001-2008 (before the RSI(2) book) | rsi2 | yes | 74% | 1.51 | 43 | 8% | +0.9% | 0.25 | -6.7% |
| SPY 2001-2008 (before the RSI(2) book) | ibs | no | 63% | 1.19 | 217 | 50% | +2.8% | 0.25 | -32.8% |
| SPY 2001-2008 (before the RSI(2) book) | double7 | yes | 75% | 1.57 | 59 | 22% | +2.1% | 0.33 | -10.5% |
| SPY 2001-2008 (before the RSI(2) book) | tom | no | 53% | 0.87 | 95 | 14% | -1.6% | -0.17 | -24.7% |
| SPY 2001-2008 (before the RSI(2) book) | trend200 | yes | 22% | 1.53 | 37 | 56% | +1.8% | 0.25 | -18.2% |
| SPY 2001-2008 (before the RSI(2) book) | trend40w | no | 33% | 1.44 | 18 | 56% | +1.4% | 0.2 | -16.9% |
| SPY 2009-2015 (after it) | buy_hold | - | - | - | 0 | 100% | +14.2% | 0.84 | -27.1% |
| SPY 2009-2015 (after it) | rsi2 | no | 69% | 2.1 | 58 | 12% | +3.8% | 0.56 | -15.0% |
| SPY 2009-2015 (after it) | ibs | yes | 73% | 1.84 | 182 | 38% | +11.2% | 0.87 | -17.8% |
| SPY 2009-2015 (after it) | double7 | no | 66% | 1.78 | 77 | 32% | +4.7% | 0.48 | -16.0% |
| SPY 2009-2015 (after it) | tom | no | 60% | 1.39 | 83 | 14% | +2.3% | 0.4 | -13.1% |
| SPY 2009-2015 (after it) | trend200 | no | 28% | 3.21 | 18 | 82% | +7.2% | 0.64 | -24.4% |
| SPY 2009-2015 (after it) | trend40w | no | 38% | 2.6 | 13 | 82% | +4.9% | 0.45 | -22.1% |
| 26-ETF book 2020-2022 | buy_hold | - | - | - | 0 | 100% | +3.2% | 0.26 | -28.4% |
| 26-ETF book 2020-2022 | rsi2 | yes | 66% | 1.31 | 467 | 9% | +1.4% | 0.37 | -6.1% |
| 26-ETF book 2020-2022 | ibs | yes | 66% | 1.41 | 2454 | 45% | +10.4% | 0.85 | -18.3% |
| 26-ETF book 2020-2022 | double7 | no | 68% | 1.12 | 576 | 25% | +0.9% | 0.14 | -16.6% |
| 26-ETF book 2020-2022 | tom | yes | 57% | 1.79 | 910 | 14% | +6.4% | 0.98 | -4.8% |
| 26-ETF book 2020-2022 | trend200 | yes | 23% | 1.4 | 351 | 58% | +2.7% | 0.34 | -12.4% |
| 26-ETF book 2020-2022 | trend40w | yes | 24% | 1.43 | 157 | 58% | +2.4% | 0.3 | -13.8% |
| 26-ETF book 2023-2026 | buy_hold | - | - | - | 0 | 100% | +17.5% | 1.35 | -13.1% |
| 26-ETF book 2023-2026 | rsi2 | no | 66% | 1.51 | 797 | 12% | +2.4% | 0.82 | -3.1% |
| 26-ETF book 2023-2026 | ibs | no | 64% | 1.31 | 2686 | 43% | +6.0% | 0.78 | -9.2% |
| 26-ETF book 2023-2026 | double7 | no | 69% | 1.69 | 982 | 34% | +5.2% | 0.92 | -6.2% |
| 26-ETF book 2023-2026 | tom | no | 53% | 1.08 | 1118 | 14% | +0.6% | 0.14 | -8.2% |
| 26-ETF book 2023-2026 | trend200 | no | 26% | 2.03 | 449 | 79% | +9.4% | 1.0 | -8.8% |
| 26-ETF book 2023-2026 | trend40w | no | 31% | 2.11 | 207 | 78% | +8.7% | 0.94 | -8.5% |

## Verdict

- rsi2: FAIL (beat holding in 3 of 6 windows)
- ibs: FAIL (beat holding in 3 of 6 windows)
- double7: FAIL (beat holding in 1 of 6 windows)
- tom: FAIL (beat holding in 2 of 6 windows)
- trend200: FAIL (beat holding in 3 of 6 windows)
- trend40w: FAIL (beat holding in 1 of 6 windows)

Win rates of 65-80% are real for rsi2, ibs and double7 in every window. They lose because they sit in cash most of the time, so they trail holding in rising markets. trend200 keeps most of the upside and roughly halves the worst drop, but its Sharpe trails holding in the 2023-2026 rally and in 2009-2015.

HYPOTHETICAL backtest results on third-party data; not advice.

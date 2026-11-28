# Volatility targeting on top of the 40-week trend rule

Target 15% a year per asset, 63-day realized vol, shrink only (no leverage).
Weekly decisions, next-open fills, 5 bp a side. Settings fixed before running.

| Universe | Book | Window | Per year | Sharpe | Worst drop | Invested | Turnover/yr |
|---|---|---|---:|---:|---:|---:|---:|
| SPY alone | hold | 2020-2022 | +7.7% | 0.42 | -33.8% | 100% | 0.3x |
| SPY alone | hold | 2023-2026 | +22.0% | 1.41 | -18.7% | 100% | 0.3x |
| SPY alone | vol target only | 2020-2022 | +2.3% | 0.22 | -26.7% | 77% | 1.4x |
| SPY alone | vol target only | 2023-2026 | +18.1% | 1.31 | -18.2% | 94% | 0.7x |
| SPY alone | trend 40-week | 2020-2022 | +9.4% | 0.75 | -13.0% | 65% | 3.3x |
| SPY alone | trend 40-week | 2023-2026 | +16.6% | 1.34 | -10.0% | 91% | 2.5x |
| SPY alone | trend + vol target | 2020-2022 | +7.2% | 0.68 | -12.4% | 58% | 3.0x |
| SPY alone | trend + vol target | 2023-2026 | +15.2% | 1.29 | -10.0% | 87% | 2.5x |
| GTAA-5 | hold | 2020-2022 | +4.9% | 0.37 | -26.6% | 100% | 0.3x |
| GTAA-5 | hold | 2023-2026 | +12.4% | 1.3 | -10.5% | 100% | 0.3x |
| GTAA-5 | vol target only | 2020-2022 | +0.4% | 0.09 | -21.3% | 80% | 1.3x |
| GTAA-5 | vol target only | 2023-2026 | +9.8% | 1.16 | -10.1% | 92% | 0.8x |
| GTAA-5 | trend 40-week | 2020-2022 | +6.6% | 0.86 | -9.5% | 57% | 3.5x |
| GTAA-5 | trend 40-week | 2023-2026 | +6.3% | 0.94 | -9.0% | 75% | 4.2x |
| GTAA-5 | trend + vol target | 2020-2022 | +5.3% | 0.8 | -9.1% | 50% | 3.3x |
| GTAA-5 | trend + vol target | 2023-2026 | +5.2% | 0.84 | -8.8% | 71% | 4.2x |
| all 42 ETFs | hold | 2020-2022 | +5.2% | 0.38 | -27.8% | 100% | 0.3x |
| all 42 ETFs | hold | 2023-2026 | +14.8% | 1.38 | -10.6% | 100% | 0.3x |
| all 42 ETFs | vol target only | 2020-2022 | -0.3% | 0.02 | -20.8% | 73% | 1.3x |
| all 42 ETFs | vol target only | 2023-2026 | +10.6% | 1.32 | -8.7% | 83% | 0.9x |
| all 42 ETFs | trend 40-week | 2020-2022 | +3.2% | 0.44 | -11.9% | 58% | 4.0x |
| all 42 ETFs | trend 40-week | 2023-2026 | +7.6% | 1.0 | -6.9% | 77% | 4.4x |
| all 42 ETFs | trend + vol target | 2020-2022 | +1.8% | 0.34 | -10.1% | 46% | 3.5x |
| all 42 ETFs | trend + vol target | 2023-2026 | +5.9% | 0.99 | -5.7% | 65% | 4.1x |

HYPOTHETICAL backtest results on third-party data; not advice.

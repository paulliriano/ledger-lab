# Hidden Markov regime model on SPY: honest walk-forward vs the video's look-ahead version

Long only, no leverage, next-open fills, 5 bp a side, 2-day confirmation and 2-day cooldown.

| Era | Model | Per year | Sharpe | Worst drop | In market | Trades | Win rate |
|---|---|---:|---:|---:|---:|---:|---:|
| SPY 2004-2015 | just hold SPY | +7.3% | 0.46 | -55.2% | 100% | 0 | - |
| SPY 2004-2015 | trend 40-week (our plan) | +3.3% | 0.35 | -22.1% | 77% | 26 | 38% |
| SPY 2004-2015 | HMM 3 states (honest) | +3.2% | 0.43 | -12.0% | 53% | 160 | 50% |
| SPY 2004-2015 | HMM 3 states + 200-day trend (honest) | +1.9% | 0.28 | -14.5% | 52% | 148 | 49% |
| SPY 2004-2015 | HMM 3 states, video way (LOOK-AHEAD, not real) | +2.5% | 0.42 | -12.3% | 41% | 210 | 48% |
| SPY 2004-2015 | HMM 7 states (honest) | -2.1% | -0.19 | -41.6% | 48% | 289 | 46% |
| SPY 2004-2015 | HMM 7 states + 200-day trend (honest) | -1.1% | -0.1 | -29.7% | 44% | 246 | 46% |
| SPY 2004-2015 | HMM 7 states, video way (LOOK-AHEAD, not real) | +0.7% | 0.12 | -26.6% | 52% | 353 | 50% |
| SPY 2022-2026 | just hold SPY | +12.2% | 0.75 | -24.5% | 100% | 0 | - |
| SPY 2022-2026 | trend 40-week (our plan) | +10.2% | 0.92 | -15.3% | 76% | 8 | 38% |
| SPY 2022-2026 | HMM 3 states (honest) | +13.4% | 0.97 | -20.5% | 85% | 38 | 50% |
| SPY 2022-2026 | HMM 3 states + 200-day trend (honest) | +5.1% | 0.5 | -24.3% | 75% | 20 | 35% |
| SPY 2022-2026 | HMM 3 states, video way (LOOK-AHEAD, not real) | +11.5% | 1.0 | -16.2% | 76% | 33 | 52% |
| SPY 2022-2026 | HMM 7 states (honest) | -1.4% | -0.09 | -22.1% | 47% | 140 | 49% |
| SPY 2022-2026 | HMM 7 states + 200-day trend (honest) | -2.4% | -0.26 | -23.9% | 41% | 115 | 47% |
| SPY 2022-2026 | HMM 7 states, video way (LOOK-AHEAD, not real) | -0.1% | 0.06 | -26.1% | 48% | 158 | 49% |

The LOOK-AHEAD rows fit the model on the whole period and label each day with knowledge of later days, as
the video does; they cannot be traded. On daily SPY without leverage even that version is not impressive:
the video's 3x curve came from two years of Bitcoin with 2.5x leverage and tuned confirmations, not from
the HMM. Seven states (the video's choice) loses money here once look-ahead is removed. Three states is
a usable drawdown filter but sensitive to the random seed (2004-2015 Sharpe 0.16 to 0.48 across seeds).

HYPOTHETICAL backtest results; not advice.

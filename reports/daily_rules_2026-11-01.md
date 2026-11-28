# Famous daily ETF rules: high win rates, tested honestly

Costs 5 bp per side. 'close' = fill at the signal day's close (what the books assume); 'open' = next day's open (what an assisted trader can actually get). Pass = beats holding on Sharpe in EVERY era with next-open fills, 30+ trades and profit factor 1.3+ each time.

| Symbol | Era | Rule | Fill | Win rate | Profit factor | Trades | Time in market | CAGR | Sharpe | Max DD |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 2001-2008, before the RSI(2) book | buy_hold | close | - | - | 0 | 100% | -2.6% | -0.02 | -50.8% |
| SPY | 2001-2008, before the RSI(2) book | rsi2 | close | 79% | 2.0 | 43 | 8% | +1.7% | 0.44 | -6.3% |
| SPY | 2001-2008, before the RSI(2) book | rsi2 | open | 74% | 1.51 | 43 | 8% | +0.9% | 0.25 | -6.7% |
| SPY | 2001-2008, before the RSI(2) book | ibs | close | 68% | 1.36 | 217 | 50% | +5.6% | 0.41 | -30.6% |
| SPY | 2001-2008, before the RSI(2) book | ibs | open | 63% | 1.19 | 217 | 50% | +2.8% | 0.25 | -32.8% |
| SPY | 2001-2008, before the RSI(2) book | double7 | close | 76% | 1.91 | 59 | 22% | +3.0% | 0.46 | -9.7% |
| SPY | 2001-2008, before the RSI(2) book | double7 | open | 75% | 1.57 | 59 | 22% | +2.1% | 0.33 | -10.5% |
| SPY | 2001-2008, before the RSI(2) book | tom | close | 58% | 0.92 | 95 | 14% | -1.2% | -0.11 | -23.4% |
| SPY | 2001-2008, before the RSI(2) book | tom | open | 53% | 0.87 | 95 | 14% | -1.6% | -0.17 | -24.7% |
| SPY | 2009-2015, after the book | buy_hold | close | - | - | 0 | 100% | +14.2% | 0.84 | -27.1% |
| SPY | 2009-2015, after the book | rsi2 | close | 71% | 2.0 | 58 | 12% | +3.3% | 0.5 | -14.8% |
| SPY | 2009-2015, after the book | rsi2 | open | 69% | 2.1 | 58 | 12% | +3.8% | 0.56 | -15.0% |
| SPY | 2009-2015, after the book | ibs | close | 69% | 1.71 | 182 | 38% | +9.8% | 0.77 | -16.2% |
| SPY | 2009-2015, after the book | ibs | open | 73% | 1.84 | 182 | 38% | +11.2% | 0.87 | -17.8% |
| SPY | 2009-2015, after the book | double7 | close | 74% | 2.16 | 77 | 32% | +6.0% | 0.59 | -15.6% |
| SPY | 2009-2015, after the book | double7 | open | 66% | 1.78 | 77 | 32% | +4.7% | 0.48 | -16.0% |
| SPY | 2009-2015, after the book | tom | close | 64% | 1.75 | 83 | 14% | +4.3% | 0.67 | -12.5% |
| SPY | 2009-2015, after the book | tom | open | 60% | 1.39 | 83 | 14% | +2.3% | 0.4 | -13.1% |
| SPY | 2020-2026, recent | buy_hold | close | - | - | 0 | 100% | +15.4% | 0.81 | -33.7% |
| SPY | 2020-2026, recent | rsi2 | close | 75% | 3.21 | 60 | 12% | +6.0% | 1.0 | -8.2% |
| SPY | 2020-2026, recent | rsi2 | open | 70% | 2.29 | 60 | 12% | +4.2% | 0.71 | -8.8% |
| SPY | 2020-2026, recent | ibs | close | 74% | 2.09 | 198 | 39% | +14.9% | 1.03 | -17.8% |
| SPY | 2020-2026, recent | ibs | open | 70% | 1.59 | 198 | 39% | +8.5% | 0.64 | -26.8% |
| SPY | 2020-2026, recent | double7 | close | 78% | 1.93 | 63 | 30% | +5.5% | 0.59 | -12.8% |
| SPY | 2020-2026, recent | double7 | open | 78% | 2.0 | 63 | 30% | +5.7% | 0.61 | -11.9% |
| SPY | 2020-2026, recent | tom | close | 53% | 1.5 | 79 | 14% | +3.5% | 0.52 | -14.0% |
| SPY | 2020-2026, recent | tom | open | 57% | 1.48 | 79 | 14% | +3.4% | 0.5 | -12.0% |
| QQQ | 2020-2026, recent | buy_hold | close | - | - | 0 | 100% | +20.4% | 0.87 | -35.1% |
| QQQ | 2020-2026, recent | rsi2 | close | 74% | 2.8 | 57 | 12% | +6.0% | 0.78 | -8.3% |
| QQQ | 2020-2026, recent | rsi2 | open | 75% | 2.29 | 57 | 12% | +4.3% | 0.58 | -8.6% |
| QQQ | 2020-2026, recent | ibs | close | 72% | 2.16 | 190 | 40% | +20.2% | 1.11 | -18.1% |
| QQQ | 2020-2026, recent | ibs | open | 71% | 1.77 | 190 | 40% | +14.4% | 0.86 | -24.0% |
| QQQ | 2020-2026, recent | double7 | close | 73% | 2.2 | 67 | 31% | +9.2% | 0.75 | -14.0% |
| QQQ | 2020-2026, recent | double7 | open | 73% | 2.32 | 67 | 31% | +9.5% | 0.77 | -13.8% |
| QQQ | 2020-2026, recent | tom | close | 54% | 1.31 | 79 | 14% | +3.2% | 0.38 | -12.9% |
| QQQ | 2020-2026, recent | tom | open | 57% | 1.24 | 79 | 14% | +2.6% | 0.31 | -17.1% |
| DIA | 2020-2026, recent | buy_hold | close | - | - | 0 | 100% | +11.7% | 0.67 | -36.7% |
| DIA | 2020-2026, recent | rsi2 | close | 64% | 1.45 | 62 | 13% | +2.0% | 0.36 | -12.7% |
| DIA | 2020-2026, recent | rsi2 | open | 68% | 1.72 | 62 | 13% | +3.0% | 0.51 | -9.8% |
| DIA | 2020-2026, recent | ibs | close | 74% | 1.8 | 200 | 44% | +11.4% | 0.8 | -18.5% |
| DIA | 2020-2026, recent | ibs | open | 70% | 1.82 | 200 | 44% | +12.4% | 0.87 | -26.4% |
| DIA | 2020-2026, recent | double7 | close | 75% | 1.97 | 68 | 30% | +5.6% | 0.68 | -12.9% |
| DIA | 2020-2026, recent | double7 | open | 76% | 1.94 | 68 | 30% | +6.0% | 0.72 | -14.8% |
| DIA | 2020-2026, recent | tom | close | 58% | 1.68 | 79 | 14% | +4.2% | 0.65 | -15.8% |
| DIA | 2020-2026, recent | tom | open | 57% | 1.81 | 79 | 14% | +4.5% | 0.68 | -13.1% |
| IWM | 2020-2026, recent | buy_hold | close | - | - | 0 | 100% | +10.4% | 0.51 | -41.1% |
| IWM | 2020-2026, recent | rsi2 | close | 67% | 1.26 | 51 | 11% | +1.3% | 0.2 | -20.2% |
| IWM | 2020-2026, recent | rsi2 | open | 76% | 1.7 | 51 | 11% | +3.5% | 0.47 | -10.5% |
| IWM | 2020-2026, recent | ibs | close | 66% | 1.45 | 187 | 47% | +9.8% | 0.59 | -32.4% |
| IWM | 2020-2026, recent | ibs | open | 64% | 1.44 | 187 | 47% | +9.3% | 0.57 | -31.2% |
| IWM | 2020-2026, recent | double7 | close | 71% | 0.98 | 58 | 30% | -1.9% | -0.04 | -40.2% |
| IWM | 2020-2026, recent | double7 | open | 67% | 1.17 | 58 | 30% | +0.4% | 0.11 | -38.4% |
| IWM | 2020-2026, recent | tom | close | 54% | 1.23 | 79 | 14% | +2.4% | 0.29 | -26.1% |
| IWM | 2020-2026, recent | tom | open | 53% | 1.23 | 79 | 14% | +2.4% | 0.3 | -28.1% |

## Verdict (next-open fills)

- rsi2: FAIL (1 of 6 eras beat holding)
- ibs: FAIL (3 of 6 eras beat holding)
- double7: FAIL (2 of 6 eras beat holding)
- tom: FAIL (1 of 6 eras beat holding)

## How to read it

- Win rate is real: these rules win 65-80% of trades in every era, before and after they were published.
- But they sit in cash 60-90% of the time, so total return is usually below just holding. They shine on drawdown: roughly a third of holding's worst drop.
- Fill timing matters a lot for IBS: the edge is mostly in buying AT the close. Next-morning fills give much of it back.
- Several rules and fills were tried, so a single good cell can be luck. Only the all-eras test counts.

HYPOTHETICAL backtest results on third-party data; not advice.

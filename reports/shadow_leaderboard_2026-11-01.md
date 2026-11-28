# Paper leaderboard: every strategy with its own $200

Forward books opened 2026-10-30. Weeks traded so far: 1 (last weekly close 2026-10-30), 41 tickers. PAPER only, fills at the next weekly open with costs.

Behind the newest close (unfinished week dropped, these sit out the latest week): AAPL, AMD, AVGO, MU, NVDA, QQQ, SMCI, SMH, SOXX, SPY, TSM

| # | Strategy | Equity | P/L | Closed trades | Win rate | Avg R | Profit factor | Max DD | Holding |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | breakout(n_entry=20,n_exit=10) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 2 | breakout(n_entry=13,n_exit=6) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 3 | pullback(trend=30,rsi_n=3,lo=30.0,hi=70.0) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 4 | pullback(trend=20,rsi_n=2,lo=20.0,hi=65.0) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 5 | momentum(n=26,trend=30) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 6 | momentum(n=13,trend=20) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 7 | ma_cross(fast=10,slow=30) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 8 | high52(window=52,near=0.05,trend=30) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 9 | rotation(lookback=26,top=4,trend=30,keep=8) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 10 | rotation(lookback=13,top=4,trend=20,keep=8) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 11 | buy_hold (equal weight, benchmark) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |

How to read it: a few weeks prove nothing. Win rate alone misleads (trend rules often win under half their trades and still make money on bigger winners), so judge by P/L, profit factor and drawdown together, and give it at least 10 closed trades before trusting a rank. Past prices can shift slightly when the data provider adjusts for dividends.

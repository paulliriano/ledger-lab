# Paper leaderboard: every strategy with its own $200

Forward books opened 2026-10-30. Weeks traded so far: 2 (last weekly close 2026-11-06), 48 tickers. PAPER only, fills at the next weekly open with costs.

Behind the newest close (unfinished week dropped, these sit out the latest week): CAT, COST, CRM, JPM, LLY, NFLX, ORCL, PLTR, QCOM, TSLA, UNH, XBI, XLB, XLI, XLP, XLU, XLV, XLY, XOM

| # | Strategy | Equity | P/L | Closed trades | Win rate | Avg R | Profit factor | Max DD | Holding |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | momentum(n=13,trend=20) | $200.91 | +0.91 | 1 | 0% | -1.01 | - | 0.0% | AAPL, MSFT, TLT, V |
| 2 | pullback(trend=20,rsi_n=2,lo=20.0,hi=65.0) | $200.53 | +0.53 | 0 | - | - | - | 0.0% | MSFT |
| 3 | rotation(lookback=13,top=4,trend=20,keep=8) | $200.00 | +0.00 | 0 | - | - | - | 0.0% | - |
| 4 | high52(window=52,near=0.05,trend=30) | $199.20 | -0.80 | 0 | - | - | - | -0.4% | AAPL, SPY, V, XLF |
| 5 | breakout(n_entry=20,n_exit=10) | $195.82 | -4.18 | 1 | 0% | -1.01 | - | -2.1% | - |
| 6 | breakout(n_entry=13,n_exit=6) | $195.82 | -4.18 | 1 | 0% | -1.01 | - | -2.1% | - |
| 7 | ma_cross(fast=10,slow=30) | $195.74 | -4.26 | 0 | - | - | - | -2.1% | AAPL, AMD, ANET, DIA, HOOD, META, MSFT |
| 8 | buy_hold (equal weight, benchmark) | $192.72 | -7.28 | 0 | - | - | - | -3.6% | AAPL, AMD, AMZN, ANET, AVGO, DIA, GE, GLD, GOOGL, HOOD, IWM, META, MSFT, MU, NVDA, QQQ, SMCI, SMH, SOXX, SPY, TLT, TSM, UBER, V, XLC, XLE, XLF, XLK, XLRE |
| 9 | rotation(lookback=26,top=4,trend=30,keep=8) | $192.54 | -7.46 | 1 | 0% | -1.0 | - | -3.7% | AMD |
| 10 | pullback(trend=30,rsi_n=3,lo=30.0,hi=70.0) | $191.43 | -8.57 | 1 | 0% | -1.0 | - | -4.3% | AMD, MSFT, SPY |
| 11 | momentum(n=26,trend=30) | $191.14 | -8.86 | 1 | 0% | -1.0 | - | -4.4% | AAPL, AMD, DIA, MSFT, SPY |

How to read it: a few weeks prove nothing. Win rate alone misleads (trend rules often win under half their trades and still make money on bigger winners), so judge by P/L, profit factor and drawdown together, and give it at least 10 closed trades before trusting a rank. Past prices can shift slightly when the data provider adjusts for dividends.

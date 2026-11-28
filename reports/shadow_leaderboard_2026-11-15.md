# Paper leaderboard: every strategy with its own $200

Forward books opened 2026-10-30. Weeks traded so far: 3 (last weekly close 2026-11-13), 48 tickers. PAPER only, fills at the next weekly open with costs.

Behind the newest close (unfinished week dropped, these sit out the latest week): ANET, AVGO, DIA, GE, GLD, GOOGL, HOOD, META, MSFT, MU, TLT, TSM, UBER, V, XLC, XLE, XLF, XLK, XLRE

| # | Strategy | Equity | P/L | Closed trades | Win rate | Avg R | Profit factor | Max DD | Holding |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | momentum(n=13,trend=20) | $206.79 | +6.79 | 0 | - | - | - | -0.4% | AAPL, COST, CRM, LLY, MSFT |
| 2 | pullback(trend=20,rsi_n=2,lo=20.0,hi=65.0) | $204.15 | +4.15 | 0 | - | - | - | 0.0% | AAPL, CRM, MSFT, XOM |
| 3 | high52(window=52,near=0.05,trend=30) | $204.06 | +4.06 | 1 | 0% | -0.57 | - | -1.0% | AAPL, LLY, V, XLF, XLP |
| 4 | momentum(n=26,trend=30) | $203.42 | +3.42 | 1 | 0% | -0.3 | - | -1.8% | AAPL, COST, CRM, DIA, JPM, LLY, PLTR |
| 5 | ma_cross(fast=10,slow=30) | $200.01 | +0.01 | 0 | - | - | - | -3.2% | AAPL, AMD, ANET, CRM, DIA, HOOD, JPM |
| 6 | breakout(n_entry=20,n_exit=10) | $196.36 | -3.64 | 2 | 0% | -1.01 | - | -5.0% | COST, LLY, XLV |
| 7 | rotation(lookback=26,top=4,trend=30,keep=8) | $195.95 | -4.05 | 2 | 0% | -0.65 | - | -4.3% | LLY, XLV |
| 8 | rotation(lookback=13,top=4,trend=20,keep=8) | $195.01 | -4.99 | 2 | 0% | -0.83 | - | -5.7% | COST, CRM, LLY, XLV |
| 9 | buy_hold (equal weight, benchmark) | $193.13 | -6.87 | 0 | - | - | - | -5.2% | AAPL, AMD, AMZN, ANET, AVGO, CAT, COST, CRM, DIA, GE, GLD, GOOGL, HOOD, IWM, JPM, LLY, META, MSFT, MU, NFLX, NVDA, ORCL, PLTR, QCOM, QQQ, SMCI, SMH, SOXX, SPY, TLT, TSLA, TSM, UBER, UNH, V, XBI, XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY, XOM |
| 10 | pullback(trend=30,rsi_n=3,lo=30.0,hi=70.0) | $192.35 | -7.65 | 3 | 0% | -0.62 | - | -6.0% | CRM, MSFT, PLTR, XOM |
| 11 | breakout(n_entry=13,n_exit=6) | $191.30 | -8.70 | 3 | 0% | -1.01 | - | -7.6% | COST, LLY, XLV |

How to read it: a few weeks prove nothing. Win rate alone misleads (trend rules often win under half their trades and still make money on bigger winners), so judge by P/L, profit factor and drawdown together, and give it at least 10 closed trades before trusting a rank. Past prices can shift slightly when the data provider adjusts for dividends.

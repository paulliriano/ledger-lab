# Ticker scan, weekly bars as of 2026-11-13

- Tickers tested: 48 (skipped, too little history: none)
- Rule picked for the whole list (in sample only): `rotation(lookback=26,top=4,trend=30,keep=8)` -> holdout verdict **REJECTED**
- Tickers where that rule beat just holding, before AND after 2024-11-15: none (0; about 12.0 would pass by luck alone)
- The universe rule FAILED its holdout: no setups are listed. Keep it on paper.
- Monte Carlo (10,000 reshuffles of 63 holdout trades, next 20 trades at $5 risk each): chance of losing money 14%, median $26.65, bad case $-12.8, good case $74.75, deep drawdown $-25.9. Assumes the future looks like the past two years.
- STALE, last bar before 2026-11-13 (unfinished week dropped, no setup until re-pulled): ANET, AVGO, DIA, GE, GLD, GOOGL, HOOD, META, MSFT, MU, TLT, TSM, UBER, V, XLC, XLE, XLF, XLK, XLRE

## Setups at the last weekly close

None this week.

## Read these before trusting any number above

- Survivorship and selection bias: the list was picked knowing which companies exist and matter TODAY (NVDA, PLTR, HOOD...). Companies that faded or were delisted are missing, so history looks better than it was.
- Weekly bars: the backtest assumes a resting stop fills at the stop price inside the week (or at the open on a gap). A fractional position is only watched at the daily close and sold the next morning, which can be worse.
- Costs: 10 bp per side is assumed. Small fractional orders and fast markets can cost more.
- No earnings filter in the backtest: live buys are blocked within 7 days of earnings, so live trades differ.
- Two years of holdout is a short window: one market regime (mostly rising) can flatter trend rules.

HYPOTHETICAL backtest results; not advice. Live orders only through `ledger live-check`.

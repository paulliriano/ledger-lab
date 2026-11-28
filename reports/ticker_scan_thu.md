# Ticker scan, weekly bars as of 2026-10-28

- Tickers tested: 3 (skipped, too little history: none)
- Rule picked for the whole list (in sample only): `momentum(n=26,trend=30)` -> holdout verdict **REJECTED**
- Tickers where that rule beat just holding, before AND after 2024-11-01: none (0; about 0.8 would pass by luck alone)
- The universe rule FAILED its holdout: no setups are listed. Keep it on paper.
- Monte Carlo (10,000 reshuffles of 19 holdout trades, next 20 trades at $5 risk each): chance of losing money 0%, median $89.5, bad case $30.95, good case $155.6, deep drawdown $-16.35. Assumes the future looks like the past two years.

## Setups at the last weekly close

None this week.

## Read these before trusting any number above

- Survivorship and selection bias: the list was picked knowing which companies exist and matter TODAY (NVDA, PLTR, HOOD...). Companies that faded or were delisted are missing, so history looks better than it was.
- Weekly bars: the backtest assumes a resting stop fills at the stop price inside the week (or at the open on a gap). A fractional position is only watched at the daily close and sold the next morning, which can be worse.
- Costs: 10 bp per side is assumed. Small fractional orders and fast markets can cost more.
- No earnings filter in the backtest: live buys are blocked within 7 days of earnings, so live trades differ.
- Two years of holdout is a short window: one market regime (mostly rising) can flatter trend rules.

HYPOTHETICAL backtest results; not advice. Live orders only through `ledger live-check`.

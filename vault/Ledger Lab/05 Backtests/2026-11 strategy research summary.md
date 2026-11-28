---
type: backtest-summary
date: 2026-11-05
tags: [backtest, summary]
---
# Strategy research, Oct 30 to Nov 5 2026 (what we know)

All tests: decisions at a close with data up to that close, fills at the next open, 5 bp a side, no leverage.

| Test | Scope | Verdict |
|---|---|---|
| SPY monthly shoot-out (14 rules) | 1999-2026 | Nothing beats holding on return; trend rules cut the worst drop |
| Weekly swing scan (10 rules) | 41 tickers, 2-year holdout | Best rule failed its holdout; 0 fits vs ~10 by luck |
| Daily ETF rules (RSI 2, IBS, Double 7s, turn of month, trend) | SPY 2001-2015, 4 and 26 ETF books 2020-2026 | Win rates 55-80% are real; none beats holding in every window |
| HMM regimes (from the video) | SPY 2004-2015, 2022-2026, walk-forward | 7 states loses money; 3 states is a seed-sensitive drawdown filter |
| Multi-asset (42 ETFs incl. gold, silver, oil, bonds) | 2020-2022, 2023-2026 | Trend books cut worst drops by over half; trail holding in rallies; momentum rotation worse than holding |

Reports: reports/daily_rules_2026-11-02.md, reports/hmm_regimes_2026-11-04.md, reports/multi_asset_2026-11-05.md,
reports/ticker_scan_2026-11-01.md, reports/live_plan_trend40w_spy_2026-11-02.md.

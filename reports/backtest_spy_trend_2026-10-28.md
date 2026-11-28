---
type: backtest
tags: [backtest, spy, trend]
---

> **SUPERSEDED 2026-10-28 (Robinhood migration audit).** Kept unchanged below as a historical record. Its verdict text said the rule could be kept as a crash seatbelt, but that rested on the 2008 drawdown, which is in-sample. The walk-forward here also reset the position at each fold boundary, adding phantom costs. Corrected study: `reports/backtest_spy_trend_2026-10-27.md` (verdict REJECTED_NO_EDGE). See `docs/BACKTEST_REVIEW.md`.

# Backtest: SPY trend filter vs buy and hold

> **HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS.** Past performance does not predict future results.

## Question
Does a simple long-or-cash trend rule on SPY beat just holding SPY after costs, and is the answer robust?

## Data
- source=Alpha Vantage TIME_SERIES_MONTHLY_ADJUSTED via Claude MCP connector; retrieved=2026-10-28T14:05:00-04:00; columns=date,adj_close,close,dividend; NOTE last row 2026-10-27 is a PARTIAL month
- Monthly adjusted closes (dividends reinvested). The partial current month is dropped (look-ahead guard).
- One instrument (SPY), so survivorship bias is not a factor here; it would be for stock-picking tests.

## Method
- Decision at each month-end close using only data up to that close; position earns the NEXT month.
- Costs per unit of turnover: half-spread 1.0 bp + slippage 2.0 bp + commission 0.0 bp.
- Cash earns 0% in the main runs (conservative; T-bills paid more in many years, see cash sensitivity).
- Walk-forward: choose the SMA length on a 10-year training window by Sharpe, trade it 3 years unseen, roll.
- Final 36 months are a LOCKED holdout, scored once.

## Full-period results
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| buy and hold | +9.0% | 15.0% | 0.65 | -50.8% | 100% | 1 | 0.04 |
| SMA 10m trend | +8.0% | 9.9% | 0.82 | -23.1% | 75% | 19 | 1.44 |
| 12m abs momentum | +9.2% | 11.0% | 0.86 | -19.5% | 78% | 8 | 0.58 |

## Parameter sensitivity (SMA length in months)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 4m | +6.7% | 9.3% | 0.75 | -16.2% | 70% | 39 | 3.01 |
| SMA 6m | +8.4% | 9.6% | 0.90 | -14.3% | 72% | 27 | 2.07 |
| SMA 8m | +9.2% | 9.7% | 0.96 | -23.1% | 74% | 18 | 1.37 |
| SMA 10m | +8.0% | 10.0% | 0.82 | -23.1% | 76% | 19 | 1.45 |
| SMA 12m | +9.1% | 10.0% | 0.92 | -16.7% | 76% | 14 | 1.06 |
| SMA 14m | +8.6% | 10.5% | 0.84 | -19.5% | 77% | 12 | 0.90 |

## Cash yield sensitivity (SMA 10)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 10m, cash 0% | +8.0% | 9.9% | 0.82 | -23.1% | 75% | 19 | 1.44 |
| SMA 10m, cash 2% | +8.5% | 9.9% | 0.87 | -21.9% | 75% | 19 | 1.44 |
| SMA 10m, cash 3% | +8.8% | 9.9% | 0.90 | -21.4% | 75% | 19 | 1.44 |

## Walk-forward (out of sample only)
| Train end | Test end | Chosen | OOS Sharpe | OOS CAGR |
|---|---|---|---:|---:|
| 2009-12-31 | 2012-12-31 | SMA 12m | 0.258 | +2.4% |
| 2012-12-31 | 2015-12-31 | SMA 8m | 1.31 | +12.8% |
| 2015-12-31 | 2018-12-31 | SMA 8m | 1.093 | +9.5% |
| 2018-12-31 | 2021-12-31 | SMA 8m | 1.445 | +20.1% |
| 2021-12-31 | 2023-10-31 | SMA 8m | -0.865 | -10.2% |

| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| walk-forward stitched OOS | +7.9% | 11.2% | 0.74 | -23.1% | 84% | 11 | 1.52 |
| buy and hold, same OOS months | +12.4% | 14.7% | 0.87 | -23.9% | 100% | 1 | 0.07 |

## Locked holdout (2023-10-31 to 2026-09-30)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 8m (chosen pre-holdout) | +14.5% | 9.9% | 1.43 | -6.8% | 89% | 3 | 1.71 |
| buy and hold | +24.4% | 12.4% | 1.84 | -7.6% | 100% | 1 | 0.34 |

## Verdict (rule-based, computed)
- [ ] Beats buy-and-hold Sharpe out of sample
- [ ] Beats buy-and-hold CAGR out of sample
- [ ] Beats buy-and-hold Sharpe in locked holdout
- [x] Robust across parameters (6/6 beat B&H full-period Sharpe)
- [x] Cuts full-period max drawdown by at least a third

**REJECTED as a way to beat the market.** Out of sample and in the holdout it trailed simply holding SPY. What it *does* show: a trend rule can roughly halve the worst crash drawdown (2008) at the cost of lower returns in strong bull markets. Treat it as a crash seatbelt idea for research, not a profit engine.

## Known limitations
- Monthly bars only: intra-month crashes (e.g. March 2020) are seen late; daily data would change exits.
- 0% cash in main runs; dividends are included via adjusted closes; taxes on switching are ignored (in a Roth IRA they would not apply, in a taxable account they would hurt the trend rule).
- One market, one 27-year sample containing two crashes; a different sample could rank the rules differently.


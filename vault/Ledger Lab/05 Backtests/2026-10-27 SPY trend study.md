---
type: backtest
tags: [backtest, spy, trend]
---
# Backtest: SPY trend filter vs buy and hold

> **HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS.** Past performance does not predict future results.
> Every number below is produced by `ledger.study.run_study`; the tests re-check this file against it.

## Question
Does a simple long-or-cash trend rule on SPY beat just holding SPY after costs, and is the answer robust?

## Data
- source=Alpha Vantage TIME_SERIES_MONTHLY_ADJUSTED via Claude MCP connector; retrieved=2026-10-28T14:05:00-04:00; columns=date,adj_close,close,dividend; NOTE last row 2026-10-27 is a PARTIAL month
- Monthly adjusted closes (dividends reinvested). The partial current month is dropped (look-ahead guard).
- One instrument (SPY), so survivorship bias is not a factor here; it would be for stock-picking tests.

## Method
- Decision at each month-end close using only data up to that close; position earns the NEXT month.
- Costs per unit of turnover: half-spread 1.0 bp + slippage 2.0 bp + commission 0.0 bp.
- Every run starts after a 14-month warm-up so all rows cover the same months.
- Cash earns 0% in the main runs (conservative; see cash sensitivity).
- Walk-forward: choose the SMA length on a 10-year training window by Sharpe, trade it up to 3 years unseen, roll. The position carries across fold boundaries, so no phantom entry or skipped exit costs.
- Locked holdout: the final 36 monthly returns, scored once.

## Full-period results (Mar 2001 to Sep 2026) - IN SAMPLE
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| buy and hold | +9.3% | 14.9% | 0.67 | -50.8% | 100% | 1 | 0.04 | 307 |
| SMA 10m trend | +8.0% | 10.0% | 0.82 | -23.1% | 76% | 19 | 1.45 | 307 |
| 12m abs momentum | +9.3% | 11.0% | 0.87 | -19.5% | 78% | 8 | 0.59 | 307 |

## Parameter sensitivity (SMA length in months) - IN SAMPLE
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SMA 4m | +6.7% | 9.3% | 0.75 | -16.2% | 70% | 39 | 3.01 | 307 |
| SMA 6m | +8.4% | 9.6% | 0.90 | -14.3% | 72% | 27 | 2.07 | 307 |
| SMA 8m | +9.2% | 9.7% | 0.96 | -23.1% | 74% | 18 | 1.37 | 307 |
| SMA 10m | +8.0% | 10.0% | 0.82 | -23.1% | 76% | 19 | 1.45 | 307 |
| SMA 12m | +9.1% | 10.0% | 0.92 | -16.7% | 76% | 14 | 1.06 | 307 |
| SMA 14m | +8.6% | 10.5% | 0.84 | -19.5% | 77% | 12 | 0.90 | 307 |

## Cash yield sensitivity (SMA 10) - IN SAMPLE
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SMA 10m, cash 0% | +8.0% | 10.0% | 0.82 | -23.1% | 76% | 19 | 1.45 | 307 |
| SMA 10m, cash 2% | +8.5% | 9.9% | 0.88 | -21.9% | 76% | 19 | 1.45 | 307 |
| SMA 10m, cash 3% | +8.8% | 9.9% | 0.90 | -21.4% | 76% | 19 | 1.45 | 307 |

## Walk-forward folds (out of sample only)
| Train end | Test end | Chosen | OOS Sharpe | OOS CAGR | Months |
|---|---|---|---:|---:|---:|
| 2009-12-31 | 2012-12-31 | SMA 12m | 0.258 | +2.4% | 36 |
| 2012-12-31 | 2015-12-31 | SMA 8m | 1.31 | +12.8% | 36 |
| 2015-12-31 | 2018-12-31 | SMA 8m | 1.095 | +9.5% | 36 |
| 2018-12-31 | 2021-12-31 | SMA 8m | 1.445 | +20.1% | 36 |
| 2021-12-31 | 2023-09-29 | SMA 8m | -0.783 | -9.6% | 21 |

| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| walk-forward stitched OOS | +8.2% | 11.2% | 0.76 | -23.1% | 84% | 11 | 1.53 | 165 |
| buy and hold, same OOS months | +12.4% | 14.7% | 0.87 | -23.9% | 100% | 1 | 0.07 | 165 |

## Locked holdout (2023-09-29 close to 2026-09-30)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SMA 8m (chosen pre-holdout) | +13.3% | 9.9% | 1.31 | -6.8% | 89% | 4 | 2.33 | 36 |
| buy and hold | +22.7% | 12.4% | 1.72 | -7.6% | 100% | 1 | 0.33 | 36 |

## Gates (computed)
- [ ] Beats buy-and-hold Sharpe out of sample
- [ ] Beats buy-and-hold yearly return out of sample
- [ ] Beats buy-and-hold Sharpe in the locked holdout
- [ ] Cuts the worst drop by at least a third OUT OF SAMPLE
- [x] In-sample only: 6/6 SMA lengths beat buy-and-hold full-history Sharpe *(informational, cannot pass the rule)*
- [x] In-sample only: SMA 10m cut the full-history worst drop by at least a third *(informational, cannot pass the rule)*

## Verdict: REJECTED_NO_EDGE
Rejected. It trailed buy and hold out of sample and in the holdout, and its out-of-sample worst drop was not meaningfully smaller. The big drawdown cut in the full history comes from 2008, inside the in-sample years, so it is not evidence. Not used as a signal.

## Known limitations
- Monthly bars only: intra-month crashes (e.g. March 2020) are seen late; daily data would change exits.
- 0% cash in main runs; taxes on switching ignored (none in a Roth IRA; they hurt in a taxable account).
- One market, one 27-year sample containing two crashes; a different sample could rank the rules differently.


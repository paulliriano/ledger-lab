# Backtest review (SPY trend filter), re-audited 2026-10-28

Current report: `reports/backtest_spy_trend_2026-10-27.md`. Every number in it comes from `ledger.study.run_study`.
The old report `reports/backtest_spy_trend_2026-10-28.md` is kept unchanged under a SUPERSEDED banner.

## Verdict
**REJECTED_NO_EDGE.** The SMA trend rule trailed buy-and-hold out of sample and in the locked holdout. Its
out-of-sample worst drop was not meaningfully smaller either. It is not used as a signal. 12-month absolute momentum is
**not validated**: it runs only as a forward PAPER test ($150 SPY ticket per signal change, `config/strategies.toml`).

## Problems found in the first build and how they were fixed
| # | Problem | Effect | Fix | Proof |
|---|---|---|---|---|
| B1 | **Contradictory verdict.** It said "REJECTED", then recommended keeping the rule as a "crash seatbelt" because it "halved the 2008 drawdown". Two of its five gate boxes were ticked on full-history (in-sample) evidence. | Read as a partial pass on evidence that cannot pass the rule | Gates are computed in one place (`study.Gate`). In-sample gates are labelled *informational, cannot pass the rule*. The verdict code is derived from the decisive gates only | `test_verdict_is_consistent_with_gates`, `test_report_numbers_match_study_metrics` |
| B2 | **Walk-forward cost reset.** Each fold started flat, so every boundary charged a phantom entry trade, or skipped a real exit | Distorted out-of-sample turnover and returns (OOS CAGR 7.9% then, 8.2% now) | `backtest.run(start_index, initial_weight)`; the position carries across folds | `test_walk_forward_carries_position_across_folds` |
| B3 | **Holdout length off by one.** Labelled 36 months, scored 35 returns (from 2023-10-31) | Holdout B&H 24.4% vs 22.7% on the correct 36 | `pre_end = n - 1 - holdout`; holdout has exactly 36 returns from the 2023-09-29 close | `test_walk_forward_keeps_holdout_separate_and_exact` |
| B4 | **Unequal windows.** Each strategy started scoring when its own lookback was full, so rows covered different months | Buy-and-hold 9.0% vs 9.3% on the common window | 14-month warm-up for every row; a Months column in every table | `Months` = 307 in every full-history row |
| B5 | Brief and report each computed the signal on their own | Possible drift between brief, report and dashboard | `study.py` is the single source; the brief and dashboard read it | `test_report_numbers_match_study_metrics`, `test_scorecard_rows_equal_metrics` |

## Independent recomputation
`tests/test_independent_recompute.py` recomputes the main rows straight from the raw CSV. It does not use the ledger
backtest code. The full-history buy-and-hold and SMA 10 rows (CAGR, Sharpe, max drawdown, 307 months) and the 36-month
holdout buy-and-hold row match `run_study` within rounding. The test passes.

| Row | Naive recompute | Report |
|---|---|---|
| Buy and hold, Mar 2001 to Sep 2026 | CAGR +9.3%, Sharpe 0.67, max DD -50.8% | same |
| SMA 10m | CAGR +8.0%, Sharpe 0.82, max DD -23.1% | same |
| 12m abs momentum | CAGR +9.3%, Sharpe 0.87, max DD -19.5% | same |

## Corrected headline numbers (hypothetical, not actual returns)
| Window | Strategy | CAGR | Sharpe | Max DD |
|---|---|---:|---:|---:|
| Out of sample, Jan 2010 to Sep 2023 (165 mo) | walk-forward trend | +8.2% | 0.76 | -23.1% |
| same | buy and hold | +12.4% | 0.87 | -23.9% |
| Locked holdout, Oct 2023 to Sep 2026 (36 mo) | SMA 8m (chosen before the holdout) | +13.3% | 1.31 | -6.8% |
| same | buy and hold | +22.7% | 1.72 | -7.6% |

## Still true and still limiting
- Monthly bars only; one instrument; one 25-year sample with two crashes.
- Cash earns 0% in the main runs (sensitivity table shows 2% and 3%).
- Insider and congress signals are **not backtested**. Alpha Vantage's insider feed has no Form 4 filing date, and the
  code refuses to treat a trade date as public knowledge without flagging it.

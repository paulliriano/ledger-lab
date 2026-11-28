# Ledger Lab master plan (Oct 28 2026, updated after the Robinhood migration)

## The one-line version
Index funds are the engine, the $200 sleeve is the classroom, and nothing automated can touch real money.

## Do these three things this week
1. **Webull Claude access -> Non-Trading (or disconnect)** and set Clear Street / Composio write tools to Never allow.
   The scheduler gives every task every connector; the three scheduled tasks stay disabled until this is done.
2. **Approve the paper risk policy yourself** (Runtime page for the cloud runs, `ledger policy approve` on your laptop),
   then enable the EOD and Sunday tasks.
3. **Export Fidelity positions to CSV** and run `ledger import-portfolio`, so exposure stops being UNVERIFIED.

## How the money is organized
| Layer | What | Rule |
|---|---|---|
| 1 Safety | Read-only AI access, kill switch, no margin / options / shorting | Nothing automated moves money |
| 2 Core | Roth IRA: VTI + VXUS, planned buys Dec 1 2026 and Apr 1 2027 | No timing, no trend rule (it lost to holding in the backtest) |
| 3 Sleeve | $200 total in single stocks, at cost | Paper first for 4 weeks; written thesis + exit before any real dollar |
| 4 Skills | Backtests, journals, reviews | Interview material for risk-management internships |

## 90-day roadmap
| When | Do | Done when |
|---|---|---|
| Week 1 (Oct 28 - Nov 3) | Fix S1/S2, approve policy, enable the 2 tasks, import Fidelity CSV, private GitHub repo | Runtime page shows nightly runs OK; Webull Non-Trading confirmed |
| Weeks 2-3 (Nov 4 - Nov 17) | Nightly brief each market day; paper-trade ideas inside the $200 sleeve with written exits (tickets on the Runtime page) | 10 EOD runs + paper journal entries |
| Weeks 4-6 (Nov 18 - Dec 8) | Weekly reviews vs SPY; Dec 1 Roth VTI + VXUS buys; test 12-month momentum out of sample | 3 weekly reviews; Roth buys verified in Fidelity |
| Weeks 7-9 (Dec 9 - Dec 29) | Filing-date-based test of "buy after congress / insider buys" across many stocks; ChatGPT review packet answered | Backtest note + review findings answered |
| Weeks 10-13 (Dec 30 - Jan 26) | Decision point: did any rule beat SPY on paper after costs for 8+ weeks? | Decision Log entry either way |

## What the evidence says so far
- SPY trend rule: **REJECTED_NO_EDGE** (out of sample 8.2%/yr vs 12.4% holding; 36-month holdout 13.3% vs 22.7%).
  The earlier "keep it as a crash seatbelt" line rested on 2008, which is in-sample; it is withdrawn (docs/BACKTEST_REVIEW.md).
- 12-month momentum: not validated; forward PAPER test only.
- Robinhood: future venue only. Its MCP order tools cannot be gated by this code; see docs/ROBINHOOD_MIGRATION.md.
- SMCI: stance **watch**. Two insiders reported 600,000 shares sold since Sep 3 at $36.60 to $45.02; close $35.09 (Oct 27); zero insider buys.
- The HMM regime-trader repo you sent reports the same lesson in its own README: fancy models failed to beat holding SPY.

Live version of this plan, with charts and live quotes: the "Ledger Lab Master Plan" dashboard in Claude.

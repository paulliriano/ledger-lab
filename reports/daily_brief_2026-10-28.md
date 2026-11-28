---
type: daily-brief
date: 2026-10-28
tags: [daily, market]
---

> **SUPERSEDED 2026-10-28.** Kept unchanged below as a historical record. Two problems were found later. Its prices came from the retired Webull connector. It also called the Nov 6 jobs report the biggest upcoming event, but Webull's calendar had returned only its first page. FOMC (Oct 28) and PCE/GDP (Oct 29) came first. Current brief: `reports/daily_brief_2026-10-27.md`.

# Daily market brief, Wednesday Oct 28 2026

> Quotes as of **2026-10-28T10:08:40-04:00** from Webull get_stock_snapshot (read-only market data). Market status: US equities OPEN. Observations are labelled; interpretation lines start with *Read:*. Nothing here is an instruction to trade.

## 1. Market overview (observed)

| Symbol | Price | Day | vs 52w high | Bucket |
|---|---:|---:|---:|---|
| SPY | 770.53 | +0.11% | -1.4% | core |
| QQQ | 721.71 | +0.06% | -5.4% | core |
| VTI | 378.28 | +0.10% | -1.5% | core |
| VXUS | 83.47 | +0.21% | -5.6% | core |
| NVDA | 217.96 | +0.01% | -10.4% | speculative |
| SMCI | 35.05 | -0.10% | -35.2% | speculative |

- SPY vs 50-day average (767.53): **+0.4%** (computed from Alpha Vantage daily bars)
- SPY vs 10-month average of month-end closes (717.66): **+7.4%** -> trend filter says **RISK-ON (above)**
- *Read:* SPY is within 3% of its 52-week high and above 2 of 2 trend averages. Trend filters lag; they are a seatbelt, not a forecast.

## 2. New disclosures and events (observed, with filing lag)

- **SMCI** insider transaction on 2026-10-07: Charles Liang (Director, President and CEO, 10% owner) SELL 100,000 sh @ ~$45.02. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** insider transaction on 2026-10-07: Sara Liu (Director, 10% owner) SELL 100,000 sh @ ~$45.02. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** insider transaction on 2026-09-03: Charles Liang and Sara Liu (combined) SELL 400,000 sh @ ~$38.59. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** congress trade on 2026-07-20: Rep. Ro Khanna (D-CA), spouse account BUY $1,001-$15,000. Disclosure lag: 18 days. Freshness: stale. Source: Alpha Vantage CONGRESS_TRADES.
  - note: STOCK Act allows up to 45 days to disclose; ranges are wide; not proof of a current holding
- *Read:* SMCI at $35.05 is -22.1% vs the ~$45.02 insider sale price on 2026-10-07. Insider selling is common and often pre-planned; insider open-market buys in the pulled window: 0.

## 3. Upcoming macro events (observed)

- 2026-11-04 10:00 ET: ISM Services PMI (Oct) (prior 54.9)
- 2026-11-05 08:30 ET: Productivity and Unit Labor Costs prelim (Q3) (prior 1.4 / 1.2)
- 2026-11-06 08:30 ET: Jobs report: Non-farm payrolls (Oct) (prior 29K)
- 2026-11-06 08:30 ET: Unemployment rate (Oct) (prior 4.2%)
- 2026-11-06 10:00 ET: UMich sentiment prelim (Nov) (prior 48.0)
- *Read:* the Nov 6 jobs report is the biggest scheduled volatility event in the next 10 days.

## 4. Paper trading (PAPER - simulated, not real money)

- Equity **$999.80** (start $1,000.00), cash $600.00, fills 4, rejections 4
- Speculative exposure at cost: **$200.00 of $200 cap**
- Reconciliation: OK
  - NVDA (speculative): 0.366856 sh, cost $80.0, value $79.96, P/L $-0.04
  - SMCI (speculative): 3.421481 sh, cost $120.0, value $119.94, P/L $-0.06
  - VTI (core): 0.396334 sh, cost $150.0, value $149.93, P/L $-0.07
  - VXUS (core): 0.598682 sh, cost $50.0, value $49.98, P/L $-0.02

## 5. Strategy signals

- SMA 10-month trend filter on SPY as of 2026-09-30: **IN (risk-on)**. Backtest verdict: REJECTED as a return enhancer (trailed buy-and-hold out of sample), kept only as a crash-risk indicator. See backtest note.

## 6. Risk warnings

- Webull connector is authorized for TRADING and the daily agent runs with auto-approval. Switch the connector to Non-Trading (docs/00_AUDIT.md, finding S1).
- Portfolio exposure is UNVERIFIED: no authorized holdings import yet.

## 7. Data quality and integrations

- Alpha Vantage (MCP): WORKING: quotes, daily/monthly bars, congress trades, insider trades
- Webull (MCP): WORKING for market data; account authorized for TRADING (risk, see audit)
- Financial Datasets (MCP): BLOCKED: $0 credit balance
- Era Context (MCP): CONNECTED but accounts hidden on free plan (4 hidden)
- Quiver Quantitative: NOT CONNECTED (optional; Alpha Vantage covers congress + insider)
- Liquid Co-Invest: NOT CONNECTED (no paper mode documented; not needed)

## 8. Suggested research actions

1. Switch Webull's Claude authorization to Non-Trading.
2. Export Fidelity positions to CSV and run `ledger import-portfolio` so exposure is verified.
3. Read the SMCI research note before any real-money swing trade; it is a WATCH, not a buy.

<sub>Generated 2026-10-28T14:25:13+00:00 by ledger-lab. HYPOTHETICAL and PAPER figures are simulations.</sub>

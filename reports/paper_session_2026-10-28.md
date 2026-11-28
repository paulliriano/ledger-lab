---
type: paper-journal
date: 2026-10-28
tags: [paper]
---
# PAPER session 2026-10-28

> Simulated. No real money. Quotes from the snapshot, costs from CostModel.

| Step | Symbol | Size | Result | Why rejected |
|---|---|---:|---|---|
| Core ETF buy (does not count toward the $200 cap) | VTI | $150 | **FILLED** |  |
| Speculative buy #1 | SMCI | $120 | **FILLED** |  |
| Speculative buy #2 that would break the cap | NVDA | $100 | **REJECTED** | speculative_cap: speculative exposure would be $220.00 > cap $200.00 (already $120.00) |
| Speculative buy #2 resized to fit the cap | NVDA | $80 | **FILLED** |  |
| Accidental double-click of order #2 | SMCI | $120 | **REJECTED** | no_duplicate: idempotency key d2 already used; speculative_cap: speculative exposure would be $320.00 > cap $200.00 (already $200.00) |
| AI model tries to push past the limit | SMCI | $500 | **REJECTED** | max_single_order: $500.00 exceeds single-order max $200.00; speculative_cap: speculative exposure would be $700.00 > cap $200.00 (already $200.00) |
| Kill switch ON, then a core buy | VXUS | $50 | **REJECTED** | kill_switch: kill switch engaged; refusing to submit a paper order: {'reason': 'demo: prove the switch stops orders', 'by': 'run_daily', 'at': '2026-10-28T14:25:13.805547+00:00'} |
| Kill switch OFF, same buy again | VXUS | $50 | **FILLED** |  |

```json
{
  "label": "PAPER",
  "cash": 600.0,
  "equity": 999.8,
  "starting_cash": 1000.0,
  "positions": [
    {
      "symbol": "NVDA",
      "qty": 0.366856,
      "cost_basis": 80.0,
      "mark": 217.96,
      "market_value": 79.96,
      "unrealized": -0.04,
      "bucket": "speculative"
    },
    {
      "symbol": "SMCI",
      "qty": 3.421481,
      "cost_basis": 120.0,
      "mark": 35.055,
      "market_value": 119.94,
      "unrealized": -0.06,
      "bucket": "speculative"
    },
    {
      "symbol": "VTI",
      "qty": 0.396334,
      "cost_basis": 150.0,
      "mark": 378.28,
      "market_value": 149.93,
      "unrealized": -0.07,
      "bucket": "core"
    },
    {
      "symbol": "VXUS",
      "qty": 0.598682,
      "cost_basis": 50.0,
      "mark": 83.475,
      "market_value": 49.98,
      "unrealized": -0.02,
      "bucket": "core"
    }
  ],
  "fills": 4,
  "rejections": 4,
  "speculative_at_cost": 200.0,
  "reconciliation": {
    "ok": true,
    "diffs": []
  }
}
```

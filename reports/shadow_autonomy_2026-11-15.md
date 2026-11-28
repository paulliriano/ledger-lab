# Shadow autonomy, week of Mon Nov 16 2026 (Stage 1, PAPER ONLY)

What an autonomous system WOULD do on Monday under the DRAFT policy in section 5 of
reports/system_audit_2026-11-09.md. That policy is NOT approved and NOT active. Nothing here was placed, reviewed or
sent to any broker. Its only job is to build a record we can compare with what Paul actually does.

Rule: Trend 40-week. A finished Friday close above the average of the last 40 weekly closes means LONG, below means CASH.
Data: daily bars spliced with the Alpha Vantage pull from Sun Nov 15. Last finished week: Fri Nov 13.

| Symbol | Fri Nov 13 close | 40-week line | Gap | Rule | Next Friday's break-even |
|---|---:|---:|---:|---|---:|
| SPY | 754.37 | 732.16 | +3.03% | LONG | 733.45 |
| QQQ | 679.89 | 682.99 | -0.45% | CASH | 685.07 |
| IWM | 277.54 | 279.60 | -0.74% | CASH | 280.02 |
| VTI | - | - | - | no data (not in the inbox), skipped | - |

## Orders the shadow system would place Mon Nov 16, 10:00-11:30 AM ET

The shadow book starts flat: this is the first shadow file, and nothing is recorded as held.

1. **SPY BUY $50, dollar-based market, regular hours, day.** At Friday's close that is about 0.0663 shares. Exposure
   after the order: $50 of $200. It uses the day's 1 new entry and 1 of 2 orders.
2. QQQ: no order. Friday's close is under its 40-week line (CASH).
3. IWM: no order. Friday's close is under its 40-week line (CASH).
4. VTI: no order, no data.

Fail-closed checks the shadow would run first: quote younger than 120 s, kill switch OFF, reconcile clean, daily loss
under $10. None can be tested on paper on a Sunday, so they are assumed to pass.

## Problem the shadow exposes in the draft policy

The draft says "dollar-based market". That exact order type failed in this Agentic account on Tue Nov 10, and the
fractional limit on Nov 9 failed before it. So as written, the shadow's SPY order would most likely NOT fill. The draft
should switch to the path that is verified in tests: SPY as the signal, 1 whole share of SCHB as the order (limit at the
ask, $50 cap). Changing the draft is Paul's call (section 5: any change needs his edit and approval). It is noted here,
not changed.

## Compared with last week and with Paul

- Last week's shadow file: none. This is the first one.
- Paul's plan (reports/live_plan_trend40w_spy_2026-11-02.md): SPY has been LONG since the Nov 6 close and still is. The
  live buy has not happened yet: Nov 9 fractional limit and Nov 10 dollar order both failed, and the replacement
  (1 whole SCHB share via `/trend-buy` on the laptop) is still open.
- Cloud live journal (`ledger live-status`): no holdings, no orders recorded here. Laptop records may differ; they are not
  in this repo.
- Same call: both the shadow and Paul's plan say "be long SPY exposure". They differ on the order: the shadow's order
  type is the one that already failed, and Paul's is the one that should work.

HYPOTHETICAL. Not advice. No real order was placed, reviewed or sent.

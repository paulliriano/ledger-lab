---
description: Live Trend 40-week buy - SPY is the signal, 1 whole share of SCHB is the order - through the full assisted procedure
argument-hint: "[shares, default 1]"
---

Run the assisted live ENTRY procedure in CLAUDE.md for the Trend 40-week rule. SPY is the SIGNAL. The ORDER is
WHOLE shares of SCHB (Schwab US Broad Market ETF, a core fund in the live policy), because this Agentic account could
not buy a fraction of SPY: the Nov 9 fractional limit could not be completed and the Nov 10 dollar order did not go
through. Shares: $ARGUMENTS (use 1 if none given; never more than the $50 per-order cap allows).

Plan: reports/live_plan_trend40w_spy_2026-11-02.md (newest "Update" section has the 40-week line).
Idea text for live-check, exactly: "trend40w via SCHB: SPY weekly close above the 40-week average; exit on a weekly
close below it".

Steps, in order. Stop at the first problem and tell Paul plainly.
1. Read with Robinhood's read-only tools: the Agentic account's buying power and total value, SPY's live quote and
   SCHB's live quote with timestamps. If buying power is below one SCHB share, stop.
2. Check the plan: SPY's last Friday close must be above the 40-week line. If the newest update says EXIT or CASH, stop.
3. Shares N = the whole number asked (default 1); N x SCHB ask must be at or under $50. Dollars = N x ask.
4. Run `ledger live-check SCHB buy <dollars> --idea "<idea text>" --price <SCHB ask> --quote-time <ISO>
   --cash <buying power> --equity <total value> --next-earnings none`. REJECTED or BLOCKED: stop, list every reason,
   and do not work around a BLOCKED duplicate with new idea text.
5. Order: LIMIT buy of exactly N whole shares of SCHB at the ask (never above it), regular hours, day.
   `review_equity_order` first; show Paul a short table (symbol, side, shares, limit, dollars, account, live-check key).
   Wait. Place nothing until Paul types yes.
6. After Paul's yes: `place_equity_order` for exactly the reviewed order. Tell Paul to approve it in the Robinhood app.
7. When Paul says done: read the order status and fill with read-only tools. Never resubmit before the status is known.
   Then `ledger live-record <key> filled --qty N --price P` (or rejected / canceled), save the Agentic account's share
   counts to state/rh_positions.json and run `ledger live-reconcile state/rh_positions.json`.
8. SCHB stop line = P x (SPY 40-week line / SPY price at entry), rounded to cents. Whole shares, so a protective stop is
   possible: follow CLAUDE.md step 7 with a GTC stop sell of N shares at 98% of that SCHB stop line (a safety net under
   the weekly rule), only after its own live-check CLEARED and Paul's yes. If Robinhood refuses it, say so and skip it.
9. Print one line for Paul's cloud Ledger Lab chat: `WATCH SCHB shares <N> stop <SCHB stop line> entry <P>`
Never show account numbers or balances in the summary.

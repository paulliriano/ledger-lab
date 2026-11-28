---
type: decision
date: 2026-10-28
tags: [decision, broker, migration]
---
# Decisions, 2026-10-28 (Robinhood migration)

| # | Decision | Why | Revisit when |
|---|---|---|---|
| D9 | Webull retired as broker and data source | Paul's instruction; Webull was trading-authorized and attached to auto-approved tasks | Never for this project |
| D10 | Robinhood is the intended future live venue, behind a disabled gate | Paul's instruction | After the gates in docs/GO_NO_GO.md |
| D11 | Robinhood MCP is NOT added as a claude.ai connector | The scheduler attaches every connector to every task; MCP order tools bypass ledger-lab's risk engine | A per-task connector setting exists, or a credential-holding gateway is built |
| D12 | Market data: Alpha Vantage + Bigdata.com calendar | Read-only, impact-rated calendar fixed a wrong event claim | Rate limits become a problem |
| D13 | Scheduled EOD + weekly tasks created but disabled | Connectors with order tools are attached to them | Paul fixes S1/S2 and approves the policy |
| D14 | SPY trend rule verdict corrected to REJECTED_NO_EDGE; "crash seatbelt" withdrawn | It rested on in-sample 2008 evidence | New rule = new test, never re-tuned on the holdout |
| D8 (update) | Webull -> Non-Trading | Still OPEN: not verified in Webull's settings | Paul confirms; then read-only check closes it |

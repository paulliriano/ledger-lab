# Connector inventory (2026-10-28, after the Robinhood migration)

"Attached to tasks" means the claude.ai scheduler attached the connector to every scheduled task. It does that for
**all** account connectors, and there is no per-task setting to remove one.

| Connector | Used by ledger-lab | Tested this session | Can it move money or place orders? | Attached to tasks | Recommendation |
|---|---|---|---|---|---|
| **Alpha Vantage** | YES: quotes, daily bars, insider, congress, market status | **PASS** (13 calls 11:13 to 11:16 ET; free key: 1/sec, 25/day) | No | yes | Keep. Primary data source |
| **Bigdata.com** | YES: US economic calendar with impact ratings | **PASS** (112 US events, Oct 28 to Nov 11) | No (has watchlist write tools) | yes | Keep |
| SEC EDGAR | Primary source to confirm Form 4s (link in research notes) | NOT TESTED (shell has no route to sec.gov) | No | n/a | Keep as manual confirmation |
| **Webull** | **NO. Retired 2026-10-28** | not called after migration | **YES**: `place_stock_instruction`, options, futures, crypto, algo orders; account was **Trading**-authorized at the Phase 1 check | **yes** | **You:** switch to Non-Trading or disconnect; set `place_*` to Never allow. Then I verify read-only |
| **Robinhood Trading MCP** | Future live venue only, behind a disabled gate | **BLOCKED**: endpoint not reachable from this workspace; sign-in is yours | YES (equities, options, crypto order tools) | **no** (not connected) | Connect only in local Claude Code, approvals ON, $0 Agentic account. Never as a claude.ai connector while scheduled tasks exist |
| **Clear Street** | No | not called | YES (order tools on its trading endpoint) | **yes** | Disconnect, or set write tools to Never allow |
| **Composio** | No | not called | Can run arbitrary remote tools | **yes** | Disconnect if unused |
| Era Context | No (morning agent reads it) | not called | billing upgrade/cancel, connect/disconnect | yes | Set billing and connect tools to Needs approval |
| Financial Datasets | No | earlier: $0 balance, failing | No | yes | Do not top up |
| TEXT TO QUANT | No | earlier: free tier, crypto only | No (billed backtests) | yes | Skip |
| Gmail, Google Calendar, Drive, Sheets, Docs, Slides | No (morning agent uses them) | not called | send email, edit files and events | yes | Fine for the morning agent; the ledger-lab task prompts forbid them |
| LunarCrush, Indeed, Apollo, Canva, Evernote, Expedia, Booking, Ramp, QuickBooks, Microsoft Learn, Economic Index, Claude Docs | No | not called | some have write or billing tools (QuickBooks invoices and payroll, Apollo email sends) | yes | Not needed by ledger-lab; prune the ones you don't use |
| Ledger Lab Runtime artifact DB | YES: code bundle, state snapshots, runs, reports, controls, tickets | **PASS**: read/write, access rules (view read OK, interact write to lab_control refused) | No | n/a | Keep |
| Quiver / Liquid Co-Invest | No | not connected | Liquid: yes (perps, leverage) | no | Unchanged: skip |

## How data flows now
1. Alpha Vantage and Bigdata (read-only MCP)
2. raw answers in the inbox (byte-for-byte)
3. `mcp_ingest`: parse and flag stale or missing data
4. `pipeline`: events, signals, risk engine, then the paper broker
5. Runtime artifact DB
6. Runtime page

No broker connector is in that path.

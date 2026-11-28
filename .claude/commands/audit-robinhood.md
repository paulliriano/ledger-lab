---
description: Read-only audit of the Robinhood MCP connection (tools, permissions, approvals). Places nothing.
---

Audit the Robinhood MCP connection on this laptop. READ-ONLY: never call a tool that places, reviews, modifies or
cancels an order, and never call anything that moves money. If unsure whether a tool is read-only, do not call it.

1. List every tool the robinhood-trading MCP server exposes (ToolSearch or /mcp). For each, write one line: name,
   what it does, and whether it is READ, ORDER (place/modify/cancel/review), or MONEY (transfers). Do not call ORDER
   or MONEY tools.
2. Call only READ tools to confirm: the accounts visible (type only, e.g. "individual", "agentic"; never numbers or
   balances), whether quotes work for SPY (price and timestamp), whether positions and order history can be read,
   and whether an earnings calendar is available.
3. From the tool descriptions and account data (not guesses), answer:
   - Can an agent place orders in the Agentic account? Do trade approvals appear to be ON (orders wait for an in-app
     approval)? Is there any tool or field that shows the approval setting?
   - Are fractional, dollar-based, limit, stop and good-til-canceled orders supported for the Agentic account?
   - Can open orders and fills be read back (for confirming a fill after submission)?
   - Is there any client order id / ref_id field for duplicate prevention?
4. Check this project's own gates and report their state: .claude/settings.json (defaultMode, ask and deny rules),
   the PreToolUse hook .claude/hooks/robinhood_guard.py, `ledger doctor`, config/execution.toml mode, and whether
   state/KILL_SWITCH exists.
5. Write the result to reports/robinhood_audit_<today>.md with no account numbers, balances or order ids, and print a
   short summary table. Paul will paste the summary into his cloud Ledger Lab chat.

---
type: risk-incident
date: 2026-10-28
severity: high
status: open
tags: [risk, security, webull]
---
# S1: Webull connector authorized for TRADING

**Found:** Phase 1 audit, `get_account_authorization` returned category *Trading* for the one connected account.
**Why it matters:** the 9:45 AM scheduled agent runs with auto-approval and reads emails and web pages. Its prompt says
never trade, but a prompt is not a lock. Text planted in an email or article could try to trigger an order tool.
**Fix (you):** in Webull's AI / Claude authorization settings, change the account to *Non-Trading*. Optionally set the
Webull order tools to "Never allow" in claude.ai connector settings.
**Not done automatically:** the brief said not to change permissions during the audit.
**Close this note when:** `get_account_authorization` reports Non-Trading.

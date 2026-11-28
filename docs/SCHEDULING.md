# Scheduling and alerts

**Current, verified state lives in `docs/AUTOMATION_RUNBOOK.md`.** Summary (2026-10-28):

| Run | When (ET) | What | State |
|---|---|---|---|
| Ledger Lab EOD paper run | 7:13 PM Mon-Fri | Data, events, signals, paper fills at close, reconciliation, brief, EOD review | created, **disabled** |
| Ledger Lab Sunday weekly review | 1:23 PM Sunday | Week vs SPY, alerts, ChatGPT packet | created, **disabled** |
| Daily Autonomous Finance Agent | 9:45 AM daily | Morning report (school, money, news) | **disabled**; Webull removed from its prompt |

Why 7:13 PM: the free Alpha Vantage quote is end of day, and at 11 AM it still showed the prior session.
Guards: kill switch and pause on the Runtime page stop a run before any data call. The run id per session makes
reruns no-ops, even across fresh cloud sessions. Each data call is retried at most twice. Stale or missing data is
flagged and never traded.

## Market calendar
US equities 9:30-16:00 ET. Holidays are not modelled; a holiday shows up as no new session, so the run is skipped as a duplicate.

## Local option (laptop)
```
13 19 * * 1-5 cd ~/ledger-lab && .venv/bin/python scripts/run_daily.py --inbox <folder of saved MCP answers>
```
The laptop has no MCP connectors by itself, so the cloud task is the practical scheduler.

## GitHub Actions
`.github/workflows/ci.yml` runs lint, types and tests only. It never holds API keys and never trades.

# Go / no-go (2026-10-28)

| Stage | Decision | Why |
|---|---|---|
| **RESEARCH** | **GO** | Real data pipeline verified end to end on Oct 27 data. Briefs, disclosures, calendar and backtests reproduce from source. 126 tests pass |
| **PAPER** (attended, on your laptop) | **GO after one step** | You must run `ledger policy approve` yourself. Until then every paper order is blocked, as designed |
| **PAPER** (scheduled, unattended) | **NO-GO for now** | The code is ready and dry-run verified. But the scheduler attaches trading-capable connectors (Webull, Clear Street, Composio) to every task. Go when S1 and S2 in `SECURITY_FINDINGS.md` are fixed and you approve the policy on the Runtime page |
| **LIVE** (any real money via an agent) | **NO-GO** | Live transport not implemented, by design. Robinhood's MCP can't be gated by ledger-lab's risk engine. No strategy has an edge: SPY trend REJECTED_NO_EDGE, momentum unvalidated, insider/congress untested. Fewer than the 60 forward paper days the live gate list requires |

## What would move LIVE toward "go" (not soon)
1. 60+ trading days of scheduled paper results for one named strategy, reviewed against SPY.
2. A strategy that passes the decisive out-of-sample gates in `ledger.study`, not the in-sample ones.
3. A control path the model cannot bypass. Either Robinhood-side limits that bind every order (approvals ON, a
   small funded balance), or an API-key gateway where only `LiveGateway` holds the credential.
4. Your written decision in the vault Decision Log, then `ledger policy approve --live` typed by you.
5. Everything in `docs/LIVE_EXECUTION_FUTURE.md`.

## Acceptance criteria from the migration brief
| Criterion | Status |
|---|---|
| Webull no longer the active broker | **PASS**: `broker = "none"`; no code path or task prompt calls Webull |
| Robinhood connection verified or blocker documented | **BLOCKED (documented)**: endpoint not reachable from this workspace; sign-in is yours. Steps in `ROBINHOOD_MIGRATION.md` |
| Paper broker isolated from Robinhood | **PASS**: non-paper account label rejected; banned-string and import tests |
| Tests rerun | **PASS**: 126/126, ruff clean, mypy strict clean, clean-venv install passes |
| Backtest reports agree with metrics | **PASS**: report from `run_study`; independent recompute matches |
| Automation verified or marked blocked | **PARTIAL**: full pipeline dry-run verified with real data and the real store. Tasks created and **disabled** (REQUIRES YOUR APPROVAL after connector cleanup). A real scheduled firing is NOT TESTED |
| Live flag disabled | **PASS**: `live_execution_enabled = false`; `ledger live-gate-test` PASS |
| Report states readiness | this file |

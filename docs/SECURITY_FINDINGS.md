# Security findings (re-audit 2026-10-28, Robinhood migration)

Ranked. "Open" means it still needs your action; I cannot change connector or broker permissions.

| # | Sev | Finding | Status | Fix / evidence |
|---|---|---|---|---|
| S1 | **High** | Webull connector **Trading**-authorized. Every scheduled task gets it automatically, and all of them run in auto-approval mode. | **OPEN: needs you** | Webull: set Non-Trading. claude.ai: disconnect it, or set `place_*` to Never allow. Mitigated now: all three scheduled tasks are **disabled**, and the morning agent's prompt no longer calls Webull. I have **not** verified Webull's settings and do not claim they changed |
| S7 | **High** | The scheduler can't detach connectors per task (create/update tools have no connector field; tasks list Webull, Clear Street, Composio). A prompt is the only thing keeping an unattended run off their order tools. | **OPEN: needs you** | Tasks stay disabled until S1 and S2 are fixed. Never add Robinhood as a claude.ai connector |
| S8 | **High** | The Robinhood MCP exposes order tools straight to the model, so ledger-lab's risk engine cannot gate them. Trade approvals reportedly default OFF for external agents (third-party source). External agents can read every Robinhood account, including account numbers. | **Documented, by design not connected** | `docs/ROBINHOOD_MIGRATION.md` section 6. Live transport not implemented. Tests forbid Robinhood endpoints, order-tool names and SDK imports in source |
| S2 | Medium | Clear Street (orders), Composio (remote tool runner), Era Context (billing, connect), QuickBooks (invoices, payroll) and Apollo (email sends) write tools are attached to tasks | OPEN: needs you | Set write tools to Never allow or Needs approval, or disconnect unused connectors |
| S9 | Medium | Runtime state lives in a private artifact DB that anyone you share the page with could read | Mitigated | Page rules: view can read, only admin (you) writes code and controls. Tested: an interact-level write to `lab_control` was refused. Don't share the page. No account data is stored (paper only) |
| S10 | Medium | Code shipped to cloud runs through the DB could be tampered with | Mitigated | Each code doc carries a sha256, and unpack refuses any mismatch (`test_tampered_code_doc_is_refused`). Only admin can write `lab_code`. Policy approval is honored only if its hash matches the shipped policy (`test_policy_approval_for_a_different_policy_is_ignored`). Snapshot file names are allow-listed (`test_unpack_ignores_unexpected_file_names_in_a_snapshot`) |
| S11 | Low | Prompt injection via disclosure or news text | Mitigated | Task prompts say tool output is data. The EOD run reads no email or web pages. Parsers are strict and reject premium or rate-limit answers |
| S3 | Low | Financial Datasets $0 balance | Unchanged | Not used by ledger-lab |
| S4 | Low | GitHub push not possible from this workspace | Unchanged | Push from your laptop (README) |
| S5 | Low | Insider feed has no Form 4 filing date | Mitigated in code | Flagged in every brief; not backtested |

## Checks run
| Check | Result |
|---|---|
| Secret scan of every file to be committed: tokens, keys, emails, task and session ids, account-like numbers | **PASS**. Only hits are the public SEC CIK for SMCI and fake numbers inside redaction tests |
| `.gitignore` covers `.env`, `state/`, `*.sqlite`, `data/private/`, `data/imports/`, logs | **PASS** |
| ruff `S` (bandit) rules on src, tests, scripts | **PASS** |
| `pip-audit` in a clean venv | **PASS**: no known vulnerabilities (the package has no runtime dependencies) |
| Paper package imports no network or broker SDK; no live order tool names in source | **PASS** (`test_no_live_path.py`, `test_execution.py`) |
| Live flag disabled and gate fails closed | **PASS** (`ledger live-gate-test` prints PASS; live-gate tests in `tests/test_execution.py`) |
| Policy files cannot be loosened or approved by code | **PASS** (`test_risk_engine_has_no_limit_setters`, `test_live_policy_cannot_be_looser_than_paper`, `test_unsafe_policy_cannot_be_approved`) |

The sandbox copy of `state/` contains an approval labelled `build-session-sandbox`, made only so the local demo could
run. It is git-ignored and not in the zip. A fresh install reports "risk policy has never been approved" (verified
in the clean-install test). Only you can approve.

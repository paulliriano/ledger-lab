# Master audit: Robinhood migration and automation (2026-10-28)

Status words: **PASS** (done and verified), **FAIL** (checked, broken), **BLOCKED** (cannot be done from here; the
reason is given), **NOT TESTED**, **REQUIRES YOUR APPROVAL** (your account action or decision).

## Results
| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Backup before changes | PASS | git tag `pre-robinhood-migration-2026-10-28`, plus a tarball in the build workspace |
| 2 | Webull removed from active config, research agent prompt and execution routing | PASS | `config/execution.toml` `broker = "none"`; morning agent prompt rewritten; router has no Webull path |
| 3 | Webull external Claude permissions revoked | **REQUIRES YOUR APPROVAL** | I can't see or change them. Steps: `ROBINHOOD_MIGRATION.md` section 4 |
| 4 | Robinhood MCP configured | BLOCKED | Duplicate check PASS (none). Endpoint unreachable from this workspace (proxy 403). Sign-in must be yours. Local steps documented |
| 5 | Robinhood non-mutating capability check | BLOCKED | Depends on 4. Tool categories taken from Robinhood's official onboarding page (fetched today) |
| 6 | Risk engine preserved and strengthened | PASS | Live policy (`risk_policy.live.toml`) must be no looser than paper and requires per-order approval; broker locks and reloads state per order; non-paper accounts rejected |
| 7 | Paper cannot route to Robinhood | PASS | `test_paper_broker_refuses_any_non_paper_account`, `test_no_robinhood_endpoint_or_order_tool_in_source`, `test_paper_package_never_mentions_robinhood`, `test_blocked_live_never_silently_falls_back_to_paper` |
| 8 | Future live architecture, inactive | PASS | Covered pieces: mode banner, live flag (off), env acknowledgement, separate live policy with human approval, `LiveGateway` (journals then blocks), idempotent order journal and state machine, fill reconciliation, `emergency-stop`, alerts. Options, crypto, leverage, shorting and transfers are off by default. `ledger live-gate-test` PASS |
| 9 | Independent gateway over the official MCP | BLOCKED by design of MCP | Stated plainly in `ROBINHOOD_MIGRATION.md` section 6. Nothing claims the code limits Robinhood |
| 10 | Automation: pipeline (brief, events, filing-date-aware disclosures, signals, paper, risk, reconciliation, EOD review, weekly review, ChatGPT packet, alerts, logs) | PASS (attended dry run) | `AUTOMATION_RUNBOOK.md` section 3: real data, real store, idempotency across sessions |
| 11 | Automation: scheduled tasks | **REQUIRES YOUR APPROVAL** | Created and confirmed **disabled** by the scheduler. Enable after the connector cleanup. A real firing is NOT TESTED |
| 12 | Tests | PASS | 126 passed, 0 failed (pytest) |
| 13 | Lint / types | PASS | ruff (incl. bandit S rules) clean on src, tests and scripts; mypy strict clean (33 files + 4 scripts) |
| 14 | Clean install | PASS | Fresh venv from tracked files, `pip install -e ".[dev]"`, 126 pass; `ledger doctor` reports the policy unapproved (correct) |
| 15 | Dependency audit | PASS | `pip-audit`: no known vulnerabilities |
| 16 | Secret scan | PASS | `SECURITY_FINDINGS.md` |
| 17 | Backtest verdict contradiction | PASS (fixed) | `BACKTEST_REVIEW.md` B1 |
| 18 | Walk-forward cost resets | PASS (fixed) | B2, `test_walk_forward_carries_position_across_folds` |
| 19 | Metrics recomputed from source | PASS | `tests/test_independent_recompute.py` (no ledger math) |
| 20 | Missing credentials | PASS | `ledger doctor`: every optional key "not set (feature skipped)" |
| 21 | Missing data | PASS | `test_missing_source_is_partial_with_alert`, `test_ingest_builds_snapshot_and_flags_gaps` |
| 22 | Stale quotes | PASS | `test_stale_quote_is_never_traded`, `test_stale_quote_rejected`, `test_stale_quote_alert_path` |
| 23 | Rejected orders | PASS | Risk rejections (cap, size, penny, short, margin) plus `BROKER_REJECTED` journal path and alert |
| 24 | Duplicate orders | PASS | `test_duplicate_order_prevented`, `test_router_duplicate_intent`, `test_concurrent_same_key_fills_once` |
| 25 | Concurrency | PASS | `test_concurrent_submitters_cannot_break_the_cap` (file lock and reload) |
| 26 | Kill switch | PASS | `test_kill_switch_stops_new_orders`, `test_kill_switch_and_pause_skip_the_run`, reconciliation failure engages it |
| 27 | Account mismatch | PASS | `test_paper_broker_refuses_any_non_paper_account`, `test_refuses_to_load_non_paper_state`, reconciliation mismatch tests |
| 28 | Disabled live flag | PASS | `test_shipped_config_is_paper_and_live_is_off`, `test_each_live_switch_is_independently_required` |
| 29 | GitHub | BLOCKED | No GitHub repo exists for this account, and the workspace token is invalid. Committed locally, **not pushed**. `.gitignore` verified |

## Bugs found and fixed during this audit
1. **Run records lost between cloud sessions.** Idempotency would have failed day to day. Fixed and tested.
2. **Newest-snapshot choice used the run id.** "weekly-…" would have shadowed every later EOD run. Fixed: chosen by finish time.
3. **Brief unreadable on real data.** It printed 34 insider lines and 112 calendar rows. Fixed: grouped, filtered and tested.
4. **Wrong event claim.** The earlier brief named the Nov 6 jobs report as the biggest event, from a truncated Webull calendar page. Fixed: the brief names the next HIGH-impact release from a rated calendar. The old brief carries a SUPERSEDED banner.
5. **Backtest issues B1 to B5** (`BACKTEST_REVIEW.md`).
6. **Store document size cap.** The store limits a document to 256 KiB, and the snapshot will grow. Fixed: pack refuses before writing anything.

## Commands run (main ones)
```
git tag pre-robinhood-migration-2026-10-28 ; tar czf ../backups/ledger-lab-pre-robinhood-20261028-1046.tgz .
python -m pytest -q ; python -m ruff check src tests scripts ; python -m mypy ; mypy --strict scripts/*.py
python -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/pytest && .venv/bin/pip-audit
claude mcp list ; curl https://agent.robinhood.com/mcp/trading   (-> proxy 403, nothing sent)
ledger doctor ; ledger live-gate-test
python scripts/inbox_from_transcript.py --inbox …   (real MCP answers, byte for byte)
python scripts/scheduled_run.py unpack|eod|pack|weekly …   (fresh tree rebuilt from the store)
python scripts/run_daily.py --demo-paper
```
Plus the connector calls listed in `CONNECTOR_INVENTORY.md` and the scheduler calls in `AUTOMATION_RUNBOOK.md`.

## Files changed (since tag `pre-robinhood-migration-2026-10-28`)
- **New:** `config/execution.toml`, `config/risk_policy.live.toml`, `config/strategies.toml`, `src/ledger/execution/*`
  (mode, router, live gateway, journal, alerts), `src/ledger/study.py`, `src/ledger/pipeline.py`, `src/ledger/runtime.py`,
  `src/ledger/filelock.py`, `src/ledger/data/mcp_ingest.py`, `scripts/scheduled_run.py`, `scripts/inbox_from_transcript.py`,
  `automation/*.md`, `runtime/ledger_lab_runtime.html`, `data/inbox/2026-10-27/*`, 5 new test files, 8 docs in this folder
- **Changed:** `config.py`, `backtest.py`, `reports.py`, `cli.py`, `models.py`, `paper/broker.py`, `events.py`, `risk.py`,
  `research.py`, `portfolio.py`, `audit.py`, data adapters, `scripts/run_daily.py`, `scripts/make_review_packet.py`,
  existing tests, README, MASTER_PLAN, DATA_SOURCES, COSTS, SCHEDULING, LIVE_EXECUTION_FUTURE
- **Historical, kept:** 2026-10-28 reports, snapshot and vault notes (two now carry SUPERSEDED banners)

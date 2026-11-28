# Automation runbook

Everything here is research + PAPER. No scheduled task can place a real order through ledger-lab code. Section 6
covers the one thing that is *not* under ledger-lab's control: connectors attached to the scheduler.

## 1. Scheduled tasks (claude.ai scheduler, verified 2026-10-28 11:21 ET)
| Task | Schedule | Time zone | State | Approval mode | Next run if enabled |
|---|---|---|---|---|---|
| **Ledger Lab EOD paper run** | weekdays 7:13 PM | America/New_York (`CRON_TZ`) | **DISABLED** | auto | 2026-10-28 23:13 UTC |
| **Ledger Lab Sunday weekly review** | Sundays 1:23 PM | America/New_York | **DISABLED** | auto | 2026-11-01 18:23 UTC |
| Daily Autonomous Finance Agent (existing morning report) | daily 9:45 AM | America/New_York | **DISABLED** (Webull removed from its prompt) | auto | n/a |

None of these have run. All three are disabled because the scheduler attaches **every** claude.ai connector to
every task, including Webull (trading-authorized), Clear Street and Composio, and there is no setting to remove one
(the create/update tools have no connector field). Enable them only after section 6 is done.

The EOD run is at 7:13 PM, not 4:20 PM, because the free Alpha Vantage quote is end-of-day. At 11 AM on Oct 28 it
still reported Oct 27 as the latest session. Running in the evening gives the feed time to roll. If it hasn't rolled,
the run id is the same as the night before, and the run stops as `DUPLICATE_SKIPPED`.

Exact prompts: `automation/eod_task_prompt.md`, `automation/weekly_task_prompt.md`.

## 2. What one EOD run does
1. Reads `lab_control/control` on the Ledger Lab Runtime page. Kill switch or pause on: stop before any data call.
2. Downloads the code (`lab_code`, checksummed), the newest **real** state snapshot (dry runs are ignored),
   the controls and the paper tickets. It rebuilds the repo with `runtime.unpack`.
3. Calls the read-only tools **one at a time**, retrying each at most 2 more times:
   - `MARKET_STATUS`
   - `GLOBAL_QUOTE` for 6 symbols
   - `TIME_SERIES_DAILY` for SPY
   - `INSIDER_TRANSACTIONS` and `CONGRESS_TRADES` for SMCI and NVDA
   - the Bigdata.com US economic calendar (14 days)
4. `scripts/inbox_from_transcript.py` copies the raw answers out of the session transcript byte for byte, so nothing is retyped.
5. `scheduled_run.py eod` runs `pipeline.run_eod`:
   - **Idempotency:** run id `eod-<session date>`. A finished run id stops as `DUPLICATE_SKIPPED`. Run records now survive between fresh sessions.
   - **Ingest:** every source is recorded OK or failed. A quote older than the expected session by more than 3 days is flagged STALE and never traded.
   - **Events:** de-duplicated by fingerprint; only new, fresh disclosures raise an alert.
   - **Paper fills:** orders queued *after* a close fill at the *next* session's close. No look-ahead.
   - **Mark-to-market, reconciliation and breakers:** a reconciliation mismatch engages the kill switch and raises a CRITICAL alert.
   - **Outputs:** brief, EOD review, `run.json`.
6. `scheduled_run.py pack` builds create-only writes (`lab_state`, `lab_runs`, `lab_reports`). It refuses any
   document over 240 KB, under the store's 256 KiB cap, and writes nothing in that case.
7. One `ArtifactData` batch uploads them. The page shows the run, alerts and reports.

Alpha Vantage budget: about 12 calls per EOD run, plus about 7 for the morning agent, against **25 per day** on the free key.
Do not add symbols without dropping others.

## 3. Verification done (2026-10-28, attended, in this build session)
| Check | Result |
|---|---|
| Code bundle uploaded to the store, then downloaded and compared file by file with the repo | **PASS**: 44 files, 0 checksum mismatches |
| Fresh rebuild from the store, then EOD on real data (all 13 sources OK) | **PASS**: run `eod-2026-10-27` status OK, 37 events, 1 fresh disclosure alert, 1 policy alert |
| Same run again | **PASS**: `DUPLICATE_SKIPPED` |
| Fresh session B starting from session A's snapshot, same run | **PASS**: `DUPLICATE_SKIPPED` (this failed before the fix, see BACKTEST/SECURITY docs) |
| Policy approved via the page doc (simulated), real data | **PASS**: SPY $150 paper buy queued for next close; nothing executed same day |
| Weekly run after an EOD run | **PASS**: review + ChatGPT packet written |
| Dry-run upload to the real store | **PASS**: `dryrun-eod-2026-10-27-…` in lab_state / lab_runs / lab_reports, labelled `dry_run: true` so real runs never start from it |
| Page access rules: a view-only user reads runs; an interact-level user tries to write `lab_control` | **PASS**: read OK, write refused |
| Transcript extractor vs hand-saved inbox | **PASS**: byte-identical for all 13 files |
| A real scheduled firing | **NOT TESTED**: tasks deliberately disabled (section 6) |

Real-data problems found by the dry run and fixed:
- The brief listed 34 insider lines and 112 calendar rows. It now groups insiders per person, collapses identical congress rows, prints each caveat once, and lists HIGH-impact events for 14 days and MEDIUM for 3.
- Run records weren't saved between sessions, so idempotency would have broken across days.
- The newest snapshot was picked by name, so "weekly-…" would have beaten every later "eod-…" forever. It is now picked by `finished` time.
- Alpha Vantage refuses parallel calls ("1 request per second"), so the prompt now says one call at a time.

## 4. Turning it on (your steps)
1. Finish section 6.
2. Open the **Ledger Lab Runtime** page and approve the paper policy (type the phrase). Until you do, every run
   says "paper orders blocked: risk policy has never been approved". That is by design.
3. In claude.ai > Scheduled tasks, enable **Ledger Lab EOD paper run** and **Ledger Lab Sunday weekly review**.
4. After the first evening, check the page: one new run, status OK, sources all OK.

## 5. Stopping it
| Need | Do |
|---|---|
| Stop paper orders and all runs now | Runtime page: **Kill switch** (runs stop before any data call) |
| Skip runs for a while | Runtime page: **Pause** |
| Stop the scheduler | claude.ai > Scheduled tasks > disable both |
| Everything, including local | `ledger emergency-stop` on your laptop (prints the full checklist, incl. connector disconnects) |

## 6. Before enabling anything: connector exposure
The scheduler attached these to the new tasks:
- **Webull** (trading-authorized at last check)
- **Clear Street** (has order tools)
- **Composio**
- Era Context (has billing and connect tools)
- Gmail, Calendar and Drive (write tools)

Neither task needs any of them. Do at least one of:
- Set Webull to Non-Trading and set Clear Street, Webull and Composio write tools to **Never allow** in claude.ai connector settings, **or**
- disconnect the connectors you don't use.

Never add Robinhood as a claude.ai connector while these tasks exist.

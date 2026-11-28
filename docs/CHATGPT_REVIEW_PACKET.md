# ChatGPT independent review packet

## How to use it
1. Build the packet: `python scripts/make_review_packet.py` -> `reports/review_packet_<date>.md`. The weekly
   scheduled run also saves one to the Runtime page (lab_reports, file `chatgpt_packet.md`).
2. Open ChatGPT. Paste `docs/CHATGPT_REVIEW_PROMPT.md` first, then the packet, or upload the file.
3. Save ChatGPT's answer in the vault under `09 ChatGPT Review Packets`. Answer each finding in the Decision Log.
   Never paste account numbers, statements or screenshots of your broker into ChatGPT.

## What this migration asks the reviewer to attack
1. **Bypass:** can any code path reach a broker without `ExecutionRouter` -> `RiskEngine` -> journal? Check
   `src/ledger/execution/` and the tests that ban Robinhood endpoints, order-tool names and broker SDK imports.
2. **The MCP limitation:** is `docs/ROBINHOOD_MIGRATION.md` section 6 honest? Is anything claimed that Robinhood's
   own permissions don't enforce?
3. **Look-ahead:** next-close fills in `pipeline.run_eod`; fold carryover and the exact holdout in `backtest.walk_forward`.
4. **Report drift:** do report numbers come only from `ledger.study`? See `tests/test_independent_recompute.py`.
5. **Idempotency across fresh sessions:** `runtime.pack` and `unpack` with run records, and dry-run snapshots ignored.
6. **Store integrity:** checksums on code docs; a policy approval honored only for a matching hash; allow-listed state file names.
7. **Data honesty:** stale or missing data flagged rather than filled; insider trade dates vs filing dates.

## Included in the packet automatically
The newest report of each kind, then MASTER_AUDIT, SECURITY_FINDINGS, GO_NO_GO, BACKTEST_REVIEW,
ROBINHOOD_MIGRATION, DATA_SOURCES and the last test summary.

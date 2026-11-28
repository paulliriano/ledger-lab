# Future live execution: design only, disabled (Part 13)

Live trading is **not implemented**. As of 2026-10-28 the intended venue is Robinhood (Webull retired). The
execution layer exists in `src/ledger/execution/` but `LIVE_TRANSPORT_IMPLEMENTED = False`, so `LiveGateway` journals and
blocks every live intent. **Important:** an MCP connector exposes order tools directly to the model, bypassing this
code; see `docs/ROBINHOOD_MIGRATION.md` section 6. A binding gate needs a credential only the gateway holds.

Live requires ALL of: `mode = "LIVE"`, `live_execution_enabled = true`, env `LEDGER_LIVE_EXECUTION=I_ACCEPT_REAL_MONEY_RISK`,
`broker = "robinhood_mcp"`, a non-numeric account label, an approved `risk_policy.live.toml` (per-order human approval,
no transfers, no looser than paper), kill switch off, and the transport implemented. `ledger live-gate-test` proves the block.

 `LiveBroker()` raises on construction and tests prove the paper package cannot
import any network or broker library. A positive backtest, a good paper month, or an AI review is **not** permission.

## Gate list before any live work starts
1. A written decision in the Decision Log naming the broker and the single account, with the reason.
2. Broker-side protections switched on first (broker's own spending limit / max order size / kill switch).
3. API keys stored in the OS keychain or a secrets manager, never in chat, files in the repo, or logs.
4. A separate `risk_policy.live.toml` with its own approval, smaller limits than paper.
5. 60+ trading days of forward paper results for the exact strategy, reviewed against SPY.
6. Independent review packet run through ChatGPT and read by you, with every finding answered.
7. Human approval of each order (no auto-approval) for at least the first 30 orders.
8. Reconciliation against broker statements daily; any mismatch engages the kill switch automatically.
9. Monitoring + alert if a run fails or a position appears that the system did not create.
10. A new security review of the adapter code before the first real order.

## Interface every venue must implement
```python
class ExecutionVenue(Protocol):
    is_paper: bool
    def submit(self, order: OrderRequest) -> dict[str, object]: ...
```
The risk engine sits in front of every venue. Swapping paper for live would change nothing about the checks.

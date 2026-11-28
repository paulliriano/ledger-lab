"""Live gateway: the ONLY place a real order could ever start, and it is closed in this build.

Order of checks for every live request (all deterministic, no model in the loop):
  1. record the intent in the journal (duplicate key -> refused)
  2. execution_status(): mode LIVE + feature flag + env acknowledgement + approved live policy + kill switch off
     + transport implemented. Any blocker -> BLOCKED_BY_MODE, alert, no transport call.
  3. account must equal the dedicated live account label (never the paper account, never a number)
  4. RiskEngine with the LIVE policy (stricter than paper)
  5. per-order human approval token (live policy requires it)
  6. transport.submit()  <- no implementation exists in this repository

IMPORTANT LIMITATION (see docs/ROBINHOOD_MIGRATION.md): this gateway only governs orders that go THROUGH it.
If a Robinhood MCP connector is attached directly to a Claude chat or scheduled task, Claude can call its order
tools without touching this code. Only Robinhood's own controls (dedicated Agentic account, its funding level,
its trade-approval setting) and Claude's per-tool permissions can stop that. This code cannot.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from ledger.execution.alerts import AlertKind, AlertLog, Severity
from ledger.execution.journal import DuplicateIntent, OrderJournal, OrderState
from ledger.execution.mode import ExecutionStatus, execution_status
from ledger.models import OrderRequest, Quote
from ledger.paper.live_guard import LiveExecutionDisabled


class LiveTransport(Protocol):
    """What a future broker adapter must implement. Nothing in this repo implements it."""

    def submit(self, order: OrderRequest) -> dict[str, Any]: ...


class RecordingTransport:
    """Test double: records any call and then fails. Used to PROVE the gate sends nothing."""

    def __init__(self) -> None:
        self.calls: list[OrderRequest] = []

    def submit(self, order: OrderRequest) -> dict[str, Any]:
        self.calls.append(order)
        raise AssertionError("live transport was called; the gate failed open")


class LiveGateway:
    def __init__(
        self,
        journal: OrderJournal,
        alerts: AlertLog,
        *,
        status_fn: Callable[[], ExecutionStatus] = execution_status,
        transport: LiveTransport | None = None,
    ) -> None:
        self.journal = journal
        self.alerts = alerts
        self.status_fn = status_fn
        self.transport = transport

    def submit(self, order: OrderRequest, quote: Quote | None) -> dict[str, Any]:
        try:
            self.journal.intend(order, venue="live")
        except DuplicateIntent:
            self.alerts.raise_alert(
                AlertKind.REJECTED_ORDER, Severity.WARN, "duplicate live intent refused", key=order.idempotency_key
            )
            return {"status": "REJECTED", "reasons": ["duplicate idempotency key"], "venue": "live"}

        st = self.status_fn()
        if not st.live_allowed:
            self.journal.transition(
                order.idempotency_key, OrderState.BLOCKED_BY_MODE, "live gate closed", blockers=list(st.blockers)
            )
            self.alerts.raise_alert(
                AlertKind.BLOCKED_BY_MODE,
                Severity.INFO,
                "live order blocked by gate",
                symbol=order.symbol,
                blockers=list(st.blockers),
            )
            return {"status": "BLOCKED", "venue": "live", "blockers": list(st.blockers), "transport_called": False}

        # Everything below is unreachable while LIVE_TRANSPORT_IMPLEMENTED is False (a blocker above).
        if order.account != st.live_account_label:  # pragma: no cover
            self.journal.transition(order.idempotency_key, OrderState.RISK_REJECTED, "account mismatch")
            return {"status": "REJECTED", "reasons": ["account_mismatch"], "venue": "live"}
        raise LiveExecutionDisabled("live risk check, human approval and transport are not built")  # pragma: no cover

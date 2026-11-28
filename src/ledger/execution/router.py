"""Single entry point for orders. Picks the venue from the EFFECTIVE mode; journals everything."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from ledger.execution.alerts import AlertKind, AlertLog, Severity
from ledger.execution.journal import DuplicateIntent, OrderJournal, OrderState
from ledger.execution.live import LiveGateway
from ledger.execution.mode import ExecutionStatus, Mode, execution_status
from ledger.models import OrderRequest, Quote
from ledger.paper.broker import PaperBroker


class ExecutionRouter:
    def __init__(
        self,
        paper: PaperBroker,
        live: LiveGateway,
        journal: OrderJournal,
        alerts: AlertLog,
        *,
        status_fn: Callable[[], ExecutionStatus] = execution_status,
    ) -> None:
        self.paper = paper
        self.live = live
        self.journal = journal
        self.alerts = alerts
        self.status_fn = status_fn

    def route(
        self,
        order: OrderRequest,
        quote: Quote | None,
        *,
        now: datetime | None = None,
        marks: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        st = self.status_fn()
        if st.effective is Mode.LIVE:  # never true in this build
            return self.live.submit(order, quote)
        if st.configured is Mode.LIVE:
            # LIVE was asked for but is blocked: record it on the live side as BLOCKED, do NOT silently paper-trade
            return self.live.submit(order, quote)
        try:
            self.journal.intend(order, venue="paper")
        except DuplicateIntent:
            return {"status": "REJECTED", "venue": "paper", "reasons": ["no_duplicate: intent already recorded"]}
        if st.effective is Mode.RESEARCH:
            self.journal.transition(order.idempotency_key, OrderState.BLOCKED_BY_MODE, "RESEARCH mode")
            return {"status": "BLOCKED", "venue": "none", "blockers": ["RESEARCH mode: no orders, not even paper"]}
        self.journal.transition(order.idempotency_key, OrderState.SUBMITTED, "to paper broker")
        res = self.paper.submit(order, quote, now=now, marks=marks)
        if res["status"] == "FILLED":
            self.journal.transition(
                order.idempotency_key, OrderState.FILLED, "paper fill", price=res["price"], qty=res["qty"]
            )
        else:
            self.journal.transition(
                order.idempotency_key,
                OrderState.BROKER_REJECTED,
                "paper risk/broker rejection",
                reasons=res.get("reasons", []),
            )
            self.alerts.raise_alert(
                AlertKind.REJECTED_ORDER,
                Severity.INFO,
                f"paper order rejected: {order.symbol}",
                reasons=res.get("reasons", []),
            )
        return {**res, "venue": "paper"}

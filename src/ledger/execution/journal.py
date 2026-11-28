"""Order-state journal: every intent is recorded before anything else happens.

States and legal transitions:

    INTENDED ──> RISK_REJECTED
             ──> BLOCKED_BY_MODE            (RESEARCH mode, or LIVE blocked by the gate)
             ──> SUBMITTED ──> FILLED
                           ──> WORKING ──> FILLED | CANCELED | BROKER_REJECTED   (a resting order, e.g. a stop)
                           ──> BROKER_REJECTED
                           ──> CANCELED
                           ──> UNKNOWN ──> FILLED | BROKER_REJECTED | CANCELED   (after reconciliation)

Idempotency: the idempotency key is the primary key, so the same intent can never be recorded twice.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from ledger.models import OrderRequest


class OrderState(StrEnum):
    INTENDED = "INTENDED"
    RISK_REJECTED = "RISK_REJECTED"
    BLOCKED_BY_MODE = "BLOCKED_BY_MODE"
    SUBMITTED = "SUBMITTED"
    WORKING = "WORKING"  # accepted by the broker and resting (protective stop); not yet filled
    FILLED = "FILLED"
    BROKER_REJECTED = "BROKER_REJECTED"
    CANCELED = "CANCELED"
    UNKNOWN = "UNKNOWN"


LEGAL: dict[OrderState, set[OrderState]] = {
    OrderState.INTENDED: {OrderState.RISK_REJECTED, OrderState.BLOCKED_BY_MODE, OrderState.SUBMITTED},
    OrderState.SUBMITTED: {
        OrderState.FILLED,
        OrderState.BROKER_REJECTED,
        OrderState.CANCELED,
        OrderState.UNKNOWN,
        OrderState.WORKING,
    },
    OrderState.WORKING: {OrderState.FILLED, OrderState.BROKER_REJECTED, OrderState.CANCELED, OrderState.UNKNOWN},
    OrderState.UNKNOWN: {OrderState.FILLED, OrderState.BROKER_REJECTED, OrderState.CANCELED},
}
TERMINAL = {
    OrderState.RISK_REJECTED,
    OrderState.BLOCKED_BY_MODE,
    OrderState.FILLED,
    OrderState.BROKER_REJECTED,
    OrderState.CANCELED,
}


class DuplicateIntent(RuntimeError):
    pass


class IllegalTransition(RuntimeError):
    pass


@dataclass(frozen=True)
class JournalEntry:
    key: str
    venue: str
    symbol: str
    side: str
    notional: float
    state: OrderState
    detail: dict[str, Any]


class OrderJournal:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                 key TEXT PRIMARY KEY, venue TEXT NOT NULL, symbol TEXT, side TEXT, notional REAL,
                 state TEXT NOT NULL, detail TEXT, created_at TEXT, updated_at TEXT)"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS transitions (
                 key TEXT, from_state TEXT, to_state TEXT, at TEXT, note TEXT)"""
        )

    def intend(self, order: OrderRequest, venue: str) -> None:
        now = datetime.now(UTC).isoformat()
        with self._lock:
            try:
                self.db.execute(
                    "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        order.idempotency_key,
                        venue,
                        order.symbol.upper(),
                        order.side.value,
                        order.notional_usd,
                        OrderState.INTENDED.value,
                        json.dumps(
                            {"reason": order.reason, "signal_id": order.signal_id, "requested_by": order.requested_by}
                        ),
                        now,
                        now,
                    ),
                )
            except sqlite3.IntegrityError:
                raise DuplicateIntent(order.idempotency_key) from None
            self.db.execute(
                "INSERT INTO transitions VALUES (?,?,?,?,?)",
                (order.idempotency_key, None, OrderState.INTENDED.value, now, venue),
            )

    def transition(self, key: str, to: OrderState, note: str = "", **detail: Any) -> None:
        now = datetime.now(UTC).isoformat()
        with self._lock:
            row = self.db.execute("SELECT state, detail FROM orders WHERE key=?", (key,)).fetchone()
            if row is None:
                raise IllegalTransition(f"{key}: no such intent")
            cur = OrderState(row[0])
            if to not in LEGAL.get(cur, set()):
                raise IllegalTransition(f"{key}: {cur} -> {to} is not allowed")
            merged = {**json.loads(row[1] or "{}"), **detail}
            self.db.execute(
                "UPDATE orders SET state=?, detail=?, updated_at=? WHERE key=?",
                (to.value, json.dumps(merged, default=str), now, key),
            )
            self.db.execute("INSERT INTO transitions VALUES (?,?,?,?,?)", (key, cur.value, to.value, now, note))

    def get(self, key: str) -> JournalEntry | None:
        r = self.db.execute(
            "SELECT key, venue, symbol, side, notional, state, detail FROM orders WHERE key=?", (key,)
        ).fetchone()
        if r is None:
            return None
        return JournalEntry(r[0], r[1], r[2], r[3], r[4], OrderState(r[5]), json.loads(r[6] or "{}"))

    def entries(self, venue: str | None = None) -> list[JournalEntry]:
        q = "SELECT key, venue, symbol, side, notional, state, detail FROM orders"
        rows = self.db.execute(q + (" WHERE venue=?" if venue else ""), (venue,) if venue else ()).fetchall()
        return [JournalEntry(r[0], r[1], r[2], r[3], r[4], OrderState(r[5]), json.loads(r[6] or "{}")) for r in rows]

    def history(self, key: str) -> list[tuple[str | None, str]]:
        return [
            (r[0], r[1])
            for r in self.db.execute("SELECT from_state, to_state FROM transitions WHERE key=? ORDER BY rowid", (key,))
        ]


def reconcile_day(
    journal: OrderJournal,
    *,
    venue: str,
    fills: list[dict[str, Any]],
    positions: dict[str, float],
    cash: float,
    starting_cash: float,
) -> dict[str, Any]:
    """Intended vs submitted vs filled vs positions vs cash. Any mismatch is a finding, never auto-fixed."""
    findings: list[str] = []
    entries = {e.key: e for e in journal.entries(venue)}
    fill_keys = {f["idempotency_key"] for f in fills}
    for f in fills:
        e = entries.get(f["idempotency_key"])
        if e is None:
            findings.append(f"UNEXPECTED fill {f['symbol']} {f['side']} key={f['idempotency_key']} has no intent")
        elif e.state is not OrderState.FILLED:
            findings.append(f"fill for {e.key} but journal state is {e.state}")
    for k, e in entries.items():
        if e.state is OrderState.FILLED and k not in fill_keys:
            findings.append(f"journal says FILLED but no fill exists for {k}")
        if e.state in (OrderState.SUBMITTED, OrderState.UNKNOWN):
            findings.append(f"{k} still {e.state}: needs broker confirmation")
    rebuilt: dict[str, float] = {}
    rebuilt_cash = starting_cash
    for f in fills:
        sign = 1 if f["side"] == "buy" else -1
        rebuilt[f["symbol"]] = rebuilt.get(f["symbol"], 0.0) + sign * f["qty"]
        rebuilt_cash -= sign * f["gross"] + f.get("commission", 0.0)
    for s in set(rebuilt) | set(positions):
        if abs(rebuilt.get(s, 0.0) - positions.get(s, 0.0)) > 1e-6:
            findings.append(
                f"position {s}: fills say {rebuilt.get(s, 0.0):.6f}, account says {positions.get(s, 0.0):.6f}"
            )
    if abs(rebuilt_cash - cash) > 0.01:
        findings.append(f"cash: fills say {rebuilt_cash:.2f}, account says {cash:.2f}")
    return {"ok": not findings, "findings": findings, "intents": len(entries), "fills": len(fills)}

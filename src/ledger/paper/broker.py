"""Simulated broker. Cash, positions, fills, rejections, reconciliation, restart recovery.

Everything it produces is labelled PAPER. It talks to nothing outside this process.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ledger.audit import AuditLog
from ledger.filelock import locked
from ledger.killswitch import KillSwitchEngaged, guard
from ledger.models import OrderRequest, Quote, Side
from ledger.risk import AccountState, Holding, RiskDecision, RiskEngine

LABEL = "PAPER"
PAPER_ACCOUNT = "paper"  # the only account this broker will ever accept orders for


@dataclass(frozen=True)
class CostModel:
    """Documented, conservative-ish retail costs. Change only with a decision-log entry."""

    commission_usd: float = 0.0  # most US retail brokers: $0 stock/ETF commissions
    half_spread_bps: float = 2.0  # liquid ETFs ~0.5-1 bp; single stocks wider. 2 bps is a cautious default
    slippage_bps: float = 3.0  # market-impact / timing for a small market order

    def fill_price(self, mid: float, side: Side) -> float:
        adj = (self.half_spread_bps + self.slippage_bps) / 10_000
        return mid * (1 + adj) if side is Side.BUY else mid * (1 - adj)


class PaperBroker:
    is_paper = True

    def __init__(
        self,
        state_path: Path,
        risk: RiskEngine,
        *,
        starting_cash: float = 1_000.0,
        costs: CostModel | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.state_path = state_path
        self.risk = risk
        self.costs = costs or CostModel()
        self.audit = audit or AuditLog(state_path.parent / "paper_audit.jsonl")
        self.state: dict[str, Any] = self._load(starting_cash)

    # ---------- persistence / recovery ----------
    def _load(self, starting_cash: float) -> dict[str, Any]:
        if self.state_path.exists():
            data: dict[str, Any] = json.loads(self.state_path.read_text(encoding="utf-8"))
            if data.get("label") != LABEL:
                raise RuntimeError("state file is not a PAPER account; refusing to load")
            return data
        now = datetime.now(UTC).isoformat()
        return {
            "label": LABEL,
            "created_at": now,
            "starting_cash": starting_cash,
            "cash": starting_cash,
            "positions": {},
            "fills": [],
            "rejections": [],
            "idempotency_keys": [],
            "peak_equity": starting_cash,
            "day": now[:10],
            "day_start_equity": starting_cash,
            "orders_today": 0,
        }

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)  # atomic: a crash never leaves a half-written account

    # ---------- valuation ----------
    def equity(self, marks: dict[str, float] | None = None) -> float:
        marks = marks or {}
        value = 0.0
        for sym, pos in self.state["positions"].items():
            px = marks.get(sym, pos["cost_basis"] / pos["qty"] if pos["qty"] else 0.0)
            value += pos["qty"] * px
        return float(self.state["cash"]) + value

    def _roll_day(self, now: datetime, marks: dict[str, float]) -> None:
        today = now.date().isoformat()
        if self.state["day"] != today:
            self.state["day"] = today
            self.state["day_start_equity"] = self.equity(marks)
            self.state["orders_today"] = 0

    def account_state(self, marks: dict[str, float] | None = None) -> AccountState:
        marks = marks or {}
        eq = self.equity(marks)
        self.state["peak_equity"] = max(self.state["peak_equity"], eq)
        return AccountState(
            cash_usd=float(self.state["cash"]),
            holdings={s: Holding(p["qty"], p["cost_basis"]) for s, p in self.state["positions"].items()},
            equity_usd=eq,
            peak_equity_usd=float(self.state["peak_equity"]),
            day_start_equity_usd=float(self.state["day_start_equity"]),
            orders_today=int(self.state["orders_today"]),
            used_idempotency_keys=frozenset(self.state["idempotency_keys"]),
            reconciled=self.reconcile()["ok"],
        )

    # ---------- reconciliation ----------
    def reconcile(self) -> dict[str, Any]:
        """Rebuild cash and positions from the fill ledger and compare with stored state."""
        cash = float(self.state["starting_cash"])
        pos: dict[str, dict[str, float]] = {}
        for f in self.state["fills"]:
            p = pos.setdefault(f["symbol"], {"qty": 0.0, "cost_basis": 0.0})
            if f["side"] == "buy":
                cash -= f["gross"] + f["commission"]
                p["qty"] += f["qty"]
                p["cost_basis"] += f["gross"] + f["commission"]
            else:
                cash += f["gross"] - f["commission"]
                frac = f["qty"] / p["qty"] if p["qty"] else 1.0
                p["cost_basis"] -= p["cost_basis"] * frac
                p["qty"] -= f["qty"]
        pos = {s: p for s, p in pos.items() if p["qty"] > 1e-9}
        diffs = []
        if abs(cash - self.state["cash"]) > 0.005:
            diffs.append(f"cash ledger {cash:.4f} vs state {self.state['cash']:.4f}")
        for s in set(pos) | set(self.state["positions"]):
            a, b = pos.get(s, {"qty": 0.0}), self.state["positions"].get(s, {"qty": 0.0})
            if abs(a["qty"] - b["qty"]) > 1e-6:
                diffs.append(f"{s} qty ledger {a['qty']:.6f} vs state {b['qty']:.6f}")
        if self.state["cash"] < -0.005:
            diffs.append("negative cash")
        return {"ok": not diffs, "diffs": diffs}

    # ---------- orders ----------
    def submit(
        self,
        order: OrderRequest,
        quote: Quote | None,
        *,
        now: datetime | None = None,
        marks: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """Serialised across threads and processes; state is re-read from disk inside the lock so two
        concurrent submitters can never both spend the same cash or the same slice of the $200 cap."""
        with locked(self.state_path.with_suffix(".lock")):
            if self.state_path.exists():
                self.state = self._load(float(self.state.get("starting_cash", 0.0)))
            return self._submit_locked(order, quote, now=now, marks=marks)

    def _submit_locked(
        self, order: OrderRequest, quote: Quote | None, *, now: datetime | None, marks: dict[str, float] | None
    ) -> dict[str, Any]:
        now = now or datetime.now(UTC)
        if order.account != PAPER_ACCOUNT:
            return self._reject(
                order,
                [f"account_mismatch: paper broker only accepts account '{PAPER_ACCOUNT}', got '{order.account}'"],
                now,
            )
        marks = dict(marks or {})
        if quote is not None:
            marks[quote.symbol.upper()] = quote.price
        try:
            guard("submit a paper order")
        except KillSwitchEngaged as exc:
            return self._reject(order, [f"kill_switch: {exc}"], now)

        self._roll_day(now, marks)
        decision: RiskDecision = self.risk.check(order, quote, self.account_state(marks), now)
        if not decision.approved or quote is None:
            return self._reject(order, decision.reasons or ["no quote"], now)

        sym = order.symbol.upper()
        px = self.costs.fill_price(quote.price, order.side)
        if order.side is Side.BUY:
            qty = order.notional_usd / px
        else:
            held = self.state["positions"][sym]["qty"]
            qty = min(order.notional_usd / px, held)
        gross = qty * px
        fill = {
            "label": LABEL,
            "ts": now.isoformat(),
            "symbol": sym,
            "side": order.side.value,
            "qty": qty,
            "price": px,
            "mid": quote.price,
            "gross": gross,
            "commission": self.costs.commission_usd,
            "reason": order.reason,
            "signal_id": order.signal_id,
            "idempotency_key": order.idempotency_key,
            "quote_source": quote.provenance.source,
            "quote_as_of": quote.as_of.isoformat(),
        }
        pos = self.state["positions"].setdefault(sym, {"qty": 0.0, "cost_basis": 0.0})
        if order.side is Side.BUY:
            self.state["cash"] -= gross + self.costs.commission_usd
            pos["qty"] += qty
            pos["cost_basis"] += gross + self.costs.commission_usd
        else:
            self.state["cash"] += gross - self.costs.commission_usd
            pos["cost_basis"] -= pos["cost_basis"] * (qty / pos["qty"])
            pos["qty"] -= qty
            if pos["qty"] <= 1e-9:
                del self.state["positions"][sym]
        self.state["fills"].append(fill)
        self.state["idempotency_keys"].append(order.idempotency_key)
        self.state["orders_today"] += 1
        self._save()
        self.audit.write("paper_fill", **fill)
        return {"status": "FILLED", **fill}

    def _reject(self, order: OrderRequest, reasons: list[str], now: datetime) -> dict[str, Any]:
        rec = {
            "label": LABEL,
            "ts": now.isoformat(),
            "status": "REJECTED",
            "order": order.to_dict(),
            "reasons": reasons,
        }
        self.state["rejections"].append(rec)
        self._save()
        self.audit.write("paper_reject", **rec)
        return rec

    def summary(self, marks: dict[str, float] | None = None) -> dict[str, Any]:
        marks = marks or {}
        rows = []
        for s, p in sorted(self.state["positions"].items()):
            mark = marks.get(s)
            mv = p["qty"] * mark if mark else None
            rows.append(
                {
                    "symbol": s,
                    "qty": round(p["qty"], 6),
                    "cost_basis": round(p["cost_basis"], 2),
                    "mark": mark,
                    "market_value": round(mv, 2) if mv else None,
                    "unrealized": round(mv - p["cost_basis"], 2) if mv else None,
                    "bucket": "core" if self.risk.policy and self.risk.policy.is_core(s) else "speculative",
                }
            )
        return {
            "label": LABEL,
            "cash": round(self.state["cash"], 2),
            "equity": round(self.equity(marks), 2),
            "starting_cash": self.state["starting_cash"],
            "positions": rows,
            "fills": len(self.state["fills"]),
            "rejections": len(self.state["rejections"]),
            "speculative_at_cost": round(sum(r["cost_basis"] for r in rows if r["bucket"] == "speculative"), 2),
            "reconciliation": self.reconcile(),
        }

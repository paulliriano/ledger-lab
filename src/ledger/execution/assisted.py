"""Assisted live trading: ledger-lab checks, a human places and approves.

This is NOT automated execution. ledger-lab never talks to Robinhood. The flow for one real order is:

    1. ``ledger live-check``   -> runs the order through the approved LIVE risk policy and records the intent.
    2. Claude Code (on Paul's laptop, attended) calls Robinhood's review tool, then its place tool, ONLY if step 1
       printed CLEARED. Robinhood's trade approvals stay ON, so Paul still taps approve in the app.
    3. ``ledger live-record``  -> records what Robinhood actually did (filled / rejected / canceled).
    4. ``ledger live-reconcile`` -> compares ledger-lab's book with the positions Robinhood reports.

Honest limit: step 2 is a procedure, not a lock. Robinhood's MCP gives the model its order tools directly, so the
binding controls are Robinhood's trade approvals, the small funded balance, and Claude Code's per-tool "ask"
permission. This module makes the check, the record and the reconciliation exact; it cannot stop a session that
skips step 1. See docs/ROBINHOOD_MIGRATION.md section 6.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ledger.config import PolicyError, RiskPolicy, load_live_policy, load_risk_policy, state_dir
from ledger.execution.journal import DuplicateIntent, OrderJournal, OrderState
from ledger.filelock import locked
from ledger.models import DataStatus, OrderRequest, Provenance, Quote, Side
from ledger.risk import AccountState, Holding, RiskEngine

VENUE = "robinhood"
ACCOUNT_LABEL = "robinhood-agentic"
# Extra rules that only ever make the live policy STRICTER (the human-approved policy file is never loosened here).
EARNINGS_BLACKOUT_DAYS = 7  # no new speculative buy within 7 days before earnings: a gap jumps right over a stop
STOP_MIN_GAP = 0.0025  # Robinhood wants a stop at least 0.25% away from the last price
STOP_MAX_GAP = 0.35  # a "protective" stop more than 35% below the price is a typo, not protection


@dataclass(frozen=True)
class LivePaths:
    book: Path
    journal: Path

    @staticmethod
    def default() -> LivePaths:
        d = state_dir()
        return LivePaths(d / "live_book.json", d / "live_orders.sqlite")


def _load_book(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"fills": [], "peak_equity": 0.0, "day": None, "day_start_equity": 0.0, "reconciled": True}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _save_book(path: Path, book: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(book, indent=1), encoding="utf-8")
    tmp.replace(path)


def holdings_from_fills(fills: list[dict[str, Any]]) -> dict[str, Holding]:
    """Average-cost book: a sell reduces cost basis pro rata, so the cap is always measured at cost."""
    qty: dict[str, float] = {}
    cost: dict[str, float] = {}
    for f in fills:
        s = f["symbol"]
        q0, c0 = qty.get(s, 0.0), cost.get(s, 0.0)
        if f["side"] == "buy":
            qty[s], cost[s] = q0 + f["qty"], c0 + f["qty"] * f["price"]
        else:
            frac = 0.0 if q0 <= 0 else min(1.0, f["qty"] / q0)
            qty[s], cost[s] = q0 - f["qty"], c0 * (1 - frac)
    return {s: Holding(round(qty[s], 9), round(cost[s], 4)) for s in qty if qty[s] > 1e-9}


def idempotency_key(day: date, symbol: str, side: str, usd: float, idea: str) -> str:
    raw = json.dumps([day.isoformat(), symbol.upper(), side, round(usd, 2), idea.strip().lower()])
    return "live-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _policy() -> RiskPolicy:
    return load_live_policy(require_approval=True, paper=load_risk_policy(require_approval=False))


def live_check(
    *,
    symbol: str,
    side: str,
    usd: float,
    idea: str,
    price: float,
    quote_time: datetime,
    cash: float,
    equity: float,
    now: datetime | None = None,
    paths: LivePaths | None = None,
    stop_price: float | None = None,
    shares: float | None = None,
    next_earnings: str | None = None,
) -> dict[str, Any]:
    """Run one proposed real order through the approved LIVE policy. Never sends anything anywhere.

    ``stop_price`` + ``shares`` check a PROTECTIVE stop sell for shares already held (its dollar size is
    shares x stop). ``next_earnings`` (YYYY-MM-DD, or "none" for funds without earnings) is required for
    speculative buys: buying into an earnings report risks a gap that no stop can catch."""
    now = now or datetime.now(UTC)
    paths = paths or LivePaths.default()
    try:
        policy = _policy()
    except PolicyError as exc:
        return {"verdict": "BLOCKED", "reasons": [f"live policy: {exc}"], "key": None}
    if not idea.strip():
        return {"verdict": "BLOCKED", "reasons": ["every live order needs a written reason (--idea)"], "key": None}
    if side not in ("buy", "sell"):
        return {"verdict": "BLOCKED", "reasons": ["side must be buy or sell"], "key": None}
    is_stop = stop_price is not None
    if is_stop:
        if side != "sell":
            return {"verdict": "BLOCKED", "reasons": ["a stop check is only for a protective SELL"], "key": None}
        if not shares or shares <= 0:
            return {"verdict": "BLOCKED", "reasons": ["a stop check needs --shares (how many you hold)"], "key": None}
        usd = round(shares * float(stop_price or 0.0), 2)
    if side == "buy" and not policy.is_core(symbol) and next_earnings is None:
        return {
            "verdict": "BLOCKED",
            "reasons": ["speculative buy: pass --next-earnings YYYY-MM-DD from Robinhood's earnings calendar, or none"],
            "key": None,
        }
    today = now.astimezone(UTC).date()
    key = idempotency_key(today, symbol, side, usd, idea)
    order = OrderRequest(
        symbol.upper(), Side(side), float(usd), idea.strip(), f"user:{idea.strip()[:40]}", key, "user", ACCOUNT_LABEL
    )
    with locked(paths.book.with_suffix(".lock")):
        book = _load_book(paths.book)
        if book.get("day") != today.isoformat():
            book["day"], book["day_start_equity"] = today.isoformat(), equity
        book["peak_equity"] = max(float(book.get("peak_equity") or 0.0), equity)
        journal = OrderJournal(paths.journal)
        entries = journal.entries(VENUE)
        orders_today = sum(
            1 for e in entries if e.detail.get("day") == today.isoformat() and e.state is not OrderState.RISK_REJECTED
        )
        # Cash account: sale proceeds settle T+1. Buying with them and selling before they settle is a good-faith
        # violation, so unsettled proceeds don't count as cash here (weekends counted as days: conservative).
        unsettled = sum(
            f["usd"]
            for f in book["fills"]
            if f["side"] == "sell" and (now - datetime.fromisoformat(f["at"])).total_seconds() < 3 * 86400
        )
        state = AccountState(
            cash_usd=max(0.0, cash - unsettled),
            holdings=holdings_from_fills(book["fills"]),
            equity_usd=equity,
            peak_equity_usd=book["peak_equity"],
            day_start_equity_usd=book["day_start_equity"],
            orders_today=orders_today,
            used_idempotency_keys=frozenset(e.key for e in entries),
            reconciled=bool(book.get("reconciled", True)),
        )
        quote = Quote(
            order.symbol,
            price,
            quote_time,
            Provenance("Robinhood quote (manual)", quote_time, None, DataStatus.VERIFIED),
        )
        decision = RiskEngine(policy).check(order, quote, state, now=now)
        extra = _extra_live_rules(
            side=side,
            core=policy.is_core(order.symbol),
            price=price,
            today=today,
            stop_price=stop_price,
            shares=shares,
            held=state.holdings.get(order.symbol),
            next_earnings=next_earnings,
        )
        reasons = decision.reasons + extra
        try:
            journal.intend(order, VENUE)
        except DuplicateIntent:
            return {"verdict": "BLOCKED", "reasons": [f"duplicate: {key} was already checked today"], "key": key}
        if decision.approved and not extra:
            journal.transition(
                key,
                OrderState.SUBMITTED,
                "cleared by live-check; awaiting human placement",
                day=today.isoformat(),
                price_at_check=price,
                order_type="stop" if is_stop else "regular",
                stop_price=stop_price,
                shares=shares,
            )
            verdict = "CLEARED"
        else:
            journal.transition(key, OrderState.RISK_REJECTED, "; ".join(reasons), day=today.isoformat())
            verdict = "REJECTED"
        _save_book(paths.book, book)
    return {
        "verdict": verdict,
        "key": key,
        "order": {
            "symbol": order.symbol,
            "side": side,
            "usd": usd,
            "idea": idea.strip(),
            **({"type": "stop", "stop_price": stop_price, "shares": shares} if is_stop else {}),
        },
        "reasons": reasons,
        "speculative_at_cost_after": None
        if verdict != "CLEARED" or policy.is_core(order.symbol) or side == "sell"
        else round(RiskEngine(policy).speculative_exposure_at_cost(state) + usd, 2),
        "cap": policy.speculative_exposure_cap_usd,
        "next": (
            "Place this STOP sell in Robinhood (type stop, the exact stop price and shares), then run "
            "ledger live-record KEY working"
            if is_stop
            else "Place it in Robinhood with approvals ON, then run ledger live-record"
        )
        if verdict == "CLEARED"
        else "Do not place this order",
    }


def _extra_live_rules(
    *,
    side: str,
    core: bool,
    price: float,
    today: date,
    stop_price: float | None,
    shares: float | None,
    held: Holding | None,
    next_earnings: str | None,
) -> list[str]:
    """Rules on top of the policy. They can only reject, never approve."""
    out: list[str] = []
    if stop_price is not None:
        if not (price * (1 - STOP_MAX_GAP) <= stop_price <= price * (1 - STOP_MIN_GAP)):
            out.append(
                f"stop ${stop_price} must sit between {STOP_MIN_GAP:.2%} and {STOP_MAX_GAP:.0%} "
                f"below the price ${price}"
            )
        if held is None or (shares or 0) > held.qty + 1e-9:
            out.append(f"stop is for {shares} shares but the live book holds {held.qty if held else 0}")
    if side == "buy" and not core and next_earnings and next_earnings.strip().lower() != "none":
        try:
            when = date.fromisoformat(next_earnings.strip())
        except ValueError:
            out.append(f"--next-earnings '{next_earnings}' is not YYYY-MM-DD or none")
        else:
            days = (when - today).days
            if days < 0:
                out.append(f"--next-earnings {when} is in the past; pass the NEXT earnings date")
            elif days <= EARNINGS_BLACKOUT_DAYS:
                out.append(
                    f"earnings in {days} days ({when}): no new speculative buys within {EARNINGS_BLACKOUT_DAYS} days "
                    "of earnings (a gap can jump straight past the stop)"
                )
    return out


def live_record(
    *, key: str, status: str, qty: float = 0.0, price: float = 0.0, broker_ref: str = "", paths: LivePaths | None = None
) -> dict[str, Any]:
    """Record what Robinhood actually did with a CLEARED order."""
    paths = paths or LivePaths.default()
    to = {
        "filled": OrderState.FILLED,
        "rejected": OrderState.BROKER_REJECTED,
        "canceled": OrderState.CANCELED,
        "working": OrderState.WORKING,
    }.get(status)
    if to is None:
        raise ValueError("status must be filled, working, rejected or canceled")
    if to is OrderState.FILLED and (qty <= 0 or price <= 0):
        raise ValueError("a fill needs --qty and --price from Robinhood")
    with locked(paths.book.with_suffix(".lock")):
        journal = OrderJournal(paths.journal)
        e = journal.get(key)
        if e is None or e.venue != VENUE:
            raise ValueError(f"no live-check on record for {key}: never place an order that was not checked")
        journal.transition(
            key, to, f"recorded from Robinhood {broker_ref}".strip(), qty=qty, price=price, broker_ref=broker_ref
        )
        book = _load_book(paths.book)
        if to is OrderState.FILLED:
            book["fills"].append(
                {
                    "key": key,
                    "symbol": e.symbol,
                    "side": e.side,
                    "qty": qty,
                    "price": price,
                    "usd": round(qty * price, 2),
                    "at": datetime.now(UTC).isoformat(),
                }
            )
            book["reconciled"] = False  # until the next live-reconcile confirms Robinhood agrees
        _save_book(paths.book, book)
    return {"key": key, "state": to.value, "holdings": _holdings_json(book["fills"])}


def live_reconcile(*, positions: dict[str, float], paths: LivePaths | None = None) -> dict[str, Any]:
    """Compare ledger-lab's book with Robinhood's reported share counts. Any mismatch blocks new live checks."""
    paths = paths or LivePaths.default()
    with locked(paths.book.with_suffix(".lock")):
        book = _load_book(paths.book)
        mine = {s: h.qty for s, h in holdings_from_fills(book["fills"]).items()}
        findings = [
            f"{s}: ledger-lab {mine.get(s, 0.0):.6f} vs Robinhood {positions.get(s, 0.0):.6f}"
            for s in sorted(set(mine) | set(positions))
            if abs(mine.get(s, 0.0) - positions.get(s, 0.0)) > 1e-6
        ]
        open_orders = [e.key for e in OrderJournal(paths.journal).entries(VENUE) if e.state is OrderState.SUBMITTED]
        if open_orders:
            findings.append(f"{len(open_orders)} cleared order(s) never recorded: {', '.join(open_orders)}")
        book["reconciled"] = not findings
        book["last_reconcile"] = {"at": datetime.now(UTC).isoformat(), "ok": not findings, "findings": findings}
        _save_book(paths.book, book)
    return {"ok": not findings, "findings": findings}


def live_status(paths: LivePaths | None = None) -> dict[str, Any]:
    paths = paths or LivePaths.default()
    book = _load_book(paths.book)
    try:
        policy: RiskPolicy | None = _policy()
        policy_msg = "approved"
    except PolicyError as exc:
        policy, policy_msg = None, str(exc)
    hold = holdings_from_fills(book["fills"])
    spec = sum(h.cost_basis_usd for s, h in hold.items() if policy is None or not policy.is_core(s))
    return {
        "live_policy": policy_msg,
        "holdings": _holdings_json(book["fills"]),
        "speculative_at_cost": round(spec, 2),
        "cap": policy.speculative_exposure_cap_usd if policy else None,
        "reconciled": book.get("reconciled", True),
        "last_reconcile": book.get("last_reconcile"),
        "orders": [
            {"key": e.key, "symbol": e.symbol, "side": e.side, "usd": e.notional, "state": e.state.value}
            for e in OrderJournal(paths.journal).entries(VENUE)
        ],
    }


def _holdings_json(fills: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    return {s: {"qty": h.qty, "cost_basis_usd": h.cost_basis_usd} for s, h in holdings_from_fills(fills).items()}

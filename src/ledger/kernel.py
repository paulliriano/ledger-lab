"""The Ledger Brain kernel: one loop, eight steps, every tick, even when nothing happens.

    clock -> ingest -> validate -> decide -> risk -> paper -> reconcile -> report

Spec: Paul's "Ledger Brain" operator brief (Nov 11 2026). The only decision is a rule, not a model: SPY's finished
weekly close above its 40-week average -> LONG, else CASH. An unfinished week keeps the previous decision (STALE).
A decision fills on PAPER at the next finished week's open, 5 bp a side. Every step writes one log line
(seq, step, status, text), so a tick always leaves eight lines and the sequence has no holes.

Fails closed: a missing price, a stale week, the kill switch, or a journal/account mismatch means no order, and the
log still advances. `assess` judges a live ticket; `ticket` prints it as text. Nothing here imports a broker or
touches the network, and nothing here can approve a limit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STEPS = ("clock", "ingest", "validate", "decide", "risk", "paper", "reconcile", "report")
COST = 0.0005
LIMITS = {"order_usd": 50.0, "cap_usd": 200.0, "orders_per_day": 2, "quote_age_s": 120}
# The signal is SPY's weekly close vs its 40-week line. The Agentic account could not buy a fraction of SPY (Nov 9
# limit failed, Nov 10 dollar order refused), so live orders buy WHOLE shares of SCHB (Schwab US Broad Market ETF,
# about $29, a core fund in the live policy) as the stand-in for SPY.
PROXY = "SCHB"


@dataclass
class Week:
    monday: str
    friday: str
    open: float | None
    close: float | None
    line: float | None  # 40-week average of finished weekly closes, including this one
    complete: bool  # True only once Friday's close is final


@dataclass
class State:
    kill_file: Path
    seq: int = 0
    decision: str | None = None  # LONG / CASH from the last finished week
    pending: str | None = None  # decision waiting for the next finished week's open
    cash: float = 200.0
    shares: float = 0.0
    journal_shares: float = 0.0
    account_shares: float = 0.0
    last_friday: str | None = None
    orders: dict[str, dict[str, Any]] = field(default_factory=dict)  # order id -> order, one per Friday at most
    log: list[tuple[int, str, str, str]] = field(default_factory=list)


def decide(close: float | None, line: float | None, week_complete: bool, prev: str | None) -> tuple[str | None, str]:
    if not week_complete or line is None or close is None:
        return prev, "STALE"
    return ("LONG" if close > line else "CASH"), "OK"


def run_tick(state: State, week: Week | None, at: str) -> State:
    """One tick. Always writes eight log lines with the same seq, in STEPS order."""
    state.seq += 1
    lines: dict[str, tuple[str, str]] = {}
    killed = state.kill_file.exists()
    new = week is not None and week.complete and week.friday != state.last_friday

    lines["clock"] = ("OK", f"tick at {at}")
    if week is None:
        lines["ingest"] = ("SKIP", "no bar on the tape")
    else:
        lines["ingest"] = ("OK", f"SPY week {week.monday} to {week.friday}, finished={week.complete}")

    if week is None or week.open is None or week.close is None:
        lines["validate"] = ("BLOCK", "missing price: no decision, no order")
    elif not week.complete:
        lines["validate"] = ("STALE", f"week ending {week.friday} is unfinished: dropped")
    elif not new:
        lines["validate"] = ("STALE", f"week ending {week.friday} was already processed")
    else:
        lines["validate"] = ("OK", "finished week, usable")

    usable = lines["validate"][0] == "OK"
    prev = state.decision
    if usable and week is not None:
        state.decision, why = decide(week.close, week.line, True, prev)
        if why == "STALE":  # line not ready yet (fewer than 40 weeks)
            lines["decide"] = ("STALE", f"no 40-week line yet: keep {prev}")
        else:
            lines["decide"] = ("OK", f"close {week.close:.2f} vs line {week.line:.2f} -> {state.decision}")
    else:
        lines["decide"] = ("STALE", f"keep {prev}")

    flip = (state.pending == "LONG" and state.shares == 0) or (state.pending == "CASH" and state.shares > 0)
    fill_due = usable and flip and week is not None
    if killed:
        lines["risk"] = ("BLOCK", "kill switch is ON: no order")
    elif state.journal_shares != state.account_shares:
        lines["risk"] = ("BLOCK", "journal and account disagree: no order until they match")
    elif fill_due:
        lines["risk"] = ("OK", f"paper fill of {state.pending} allowed at this week's open")
    else:
        lines["risk"] = ("OK", "nothing to size")

    lines["paper"] = ("SKIP", "no fill")
    if fill_due and lines["risk"][0] == "OK" and week is not None and week.open is not None:
        oid = f"paper-{week.friday}"
        if oid not in state.orders:  # idempotent: one order per finished week, ever
            want_long = state.pending == "LONG"
            if want_long and state.shares == 0:
                state.shares = state.cash / (week.open * (1 + COST))
                state.cash = 0.0
                state.orders[oid] = {"side": "buy", "price": week.open}
                lines["paper"] = ("OK", f"{oid} BUY at open {week.open:.2f}")
            elif not want_long and state.shares > 0:
                state.cash = state.shares * week.open * (1 - COST)
                state.shares = 0.0
                state.orders[oid] = {"side": "sell", "price": week.open}
                lines["paper"] = ("OK", f"{oid} SELL at open {week.open:.2f}")
            state.journal_shares = state.account_shares = state.shares
    if usable and week is not None:
        state.pending = state.decision  # acted on at the NEXT finished week's open
        state.last_friday = week.friday

    if state.journal_shares != state.account_shares:
        lines["reconcile"] = ("BLOCK", f"journal {state.journal_shares:g} vs account {state.account_shares:g}")
    else:
        lines["reconcile"] = ("OK", f"book {'long' if state.shares > 0 else 'flat'}, journal matches")

    mark = week.close if week is not None and week.close is not None else 0.0
    equity = state.cash + state.shares * mark
    lines["report"] = ("OK", f"{state.decision or 'NO CALL'} · paper equity {equity:.2f} · orders {len(state.orders)}")

    for step in STEPS:
        status, text = lines[step]
        state.log.append((state.seq, step, status, text))
    return state


def assess(order: dict[str, Any], state: State, limits: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    """Judge a LIVE ticket: CLEARED, REJECTED or BLOCKED, with every reason. It never sends anything."""
    lim = {**LIMITS, **(limits or {})}
    blocked, rejected = [], []
    if state.kill_file.exists():
        blocked.append("kill switch is ON")
    if state.journal_shares != state.account_shares:
        blocked.append("journal and account disagree; reconcile first")
    if str(order.get("symbol", "")).upper() != PROXY:
        rejected.append(f"live orders are whole shares of {PROXY} (SPY itself is the signal, not the order)")
    shares = order.get("shares")
    if not isinstance(shares, int) or isinstance(shares, bool) or shares < 1:
        rejected.append("whole shares only: fractional and dollar-based orders failed in this account (Nov 9, 10)")
    if order.get("type") not in ("limit", "market"):
        rejected.append("order type must be limit (preferred) or market, for whole shares")
    usd = float(shares) * float(order.get("price") or 0) if isinstance(shares, int) else 0.0
    if not usd > 0:
        rejected.append("size is not a positive dollar amount")
    if usd > lim["order_usd"]:
        rejected.append(f"over the ${lim['order_usd']:.0f} per-order cap")
    if usd > float(order.get("buying_power", 0)):
        rejected.append("buying power is below the order")
    if int(order.get("orders_today", 0)) >= lim["orders_per_day"]:
        rejected.append("daily order count is used up")
    if float(order.get("quote_age_s", 1e9)) > lim["quote_age_s"]:
        rejected.append(f"quote older than {lim['quote_age_s']}s")
    side = order.get("side")
    if side == "buy" and state.decision != "LONG":
        rejected.append("last finished week is not LONG")
    if side == "sell" and state.decision != "CASH":
        rejected.append("last finished week is still LONG; no sell before a weekly close under the line")
    verdict = "BLOCKED" if blocked else "REJECTED" if rejected else "CLEARED"
    return verdict, blocked + rejected


def ticket(order: dict[str, Any], state: State, limits: dict[str, Any] | None = None) -> str:
    """The ticket as text, or the reasons it can't be written. NOT SENT, ever."""
    verdict, reasons = assess(order, state, limits)
    if verdict != "CLEARED":
        return f"{verdict}\n" + "\n".join(f"- {r}" for r in reasons)
    return (
        f"{PROXY} {order['side'].upper()} {order['shares']} share(s) · {order['type']} "
        f"at {float(order['price']):.2f} · regular hours · day\n"
        "Exit the human watches: a finished Friday close under the 40-week line.\n"
        "NOT SENT. Needs Paul's yes in chat and his tap in the Robinhood app."
    )

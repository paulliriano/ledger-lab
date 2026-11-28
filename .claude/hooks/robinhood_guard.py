"""Claude Code PreToolUse hook: no Robinhood order without a matching CLEARED `ledger live-check`.

Runs on Paul's laptop before any `mcp__robinhood-trading__*` tool call. Standard library only.
- Read-only tools (quotes, positions, review, history, cancel) pass through to the normal "ask" prompt.
- Options, crypto and money-movement tools are always blocked.
- An order-placing tool is blocked (exit 2) unless today's live journal holds a CLEARED, not-yet-recorded check for
  the same symbol and side, for at least the dollar amount being sent. If the dollars can't be read from the call,
  it is blocked: fail closed.
This makes the check binding inside Claude Code on this laptop. It does not bind other apps or other Claude
clients, which is why Robinhood's own trade approvals must stay ON.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ALWAYS_BLOCK = ("option", "crypto", "transfer", "withdraw", "deposit", "margin", "short")
ORDERING = ("place", "submit", "buy", "sell", "order", "trade")
READ_ONLY = ("review", "get", "list", "history", "cancel", "status", "quote", "search", "watchlist", "account")
CHECK_TTL_MINUTES = 15  # a cleared check is good for 15 minutes; prices move
PRICE_COLLAR = 0.03  # a limit price more than 3% away from the checked price is treated as a fat finger
SYMBOL_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")


def _walk(obj: Any, key: str = "") -> list[tuple[str, Any]]:
    if isinstance(obj, dict):
        return [kv for k, v in obj.items() for kv in _walk(v, str(k).lower())]
    if isinstance(obj, list):
        return [kv for v in obj for kv in _walk(v, key)]
    return [(key, obj)]


def _num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_order(tool: str, args: dict[str, Any]) -> tuple[str | None, str | None, float | None]:
    pairs = _walk(args)
    symbol = next((str(v).upper() for k, v in pairs if any(w in k for w in ("symbol", "ticker")) and v), None)
    if symbol is None:
        symbol = next((str(v).upper() for _, v in pairs if isinstance(v, str) and SYMBOL_RE.match(v.upper())), None)
    side = next((str(v).lower() for k, v in pairs if k in ("side", "action", "direction") and v), None)
    if side not in ("buy", "sell"):
        side = "buy" if "buy" in tool else ("sell" if "sell" in tool else None)
    usd = next((_num(v) for k, v in pairs if any(w in k for w in ("amount", "notional", "dollar")) and _num(v)), None)
    if usd is None:
        qty = next((_num(v) for k, v in pairs if any(w in k for w in ("quantity", "qty", "shares")) and _num(v)), None)
        px = stop_price(args) or limit_price(args)
        usd = qty * px if qty and px else None
    return symbol, side, usd


def limit_price(args: dict[str, Any]) -> float | None:
    """The limit price: the exact field first, then any other *price* field that is not a stop."""
    pairs = _walk(args)
    exact = next((_num(v) for k, v in pairs if k in ("limit_price", "price") and _num(v)), None)
    if exact is not None:
        return exact
    return next((_num(v) for k, v in pairs if "price" in k and "stop" not in k and _num(v)), None)


def stop_price(args: dict[str, Any]) -> float | None:
    return next((_num(v) for k, v in _walk(args) if k in ("stop_price", "stop", "trigger_price") and _num(v)), None)


def decide(payload: dict[str, Any], state: Path) -> tuple[bool, str]:
    tool = str(payload.get("tool_name", "")).lower()
    short = tool.rsplit("__", 1)[-1]
    if any(w in short for w in ALWAYS_BLOCK):
        return False, f"{short}: options, crypto, margin, shorting and money movement are never allowed here"
    places = "place" in short or "submit" in short
    if not places and (not any(w in short for w in ORDERING) or any(w in short for w in READ_ONLY)):
        return True, "read-only or review tool"
    if (state / "KILL_SWITCH").exists():
        return False, "ledger-lab kill switch is ON"
    symbol, side, usd = parse_order(short, payload.get("tool_input") or {})
    if not symbol or not side or usd is None:
        return False, f"could not read symbol/side/dollars from the order ({symbol}, {side}, {usd}); blocked"
    db = state / "live_orders.sqlite"
    if not db.exists():
        return False, "no ledger live-check on record. Run: ledger live-check ... first"
    today = datetime.now(UTC).date().isoformat()
    with sqlite3.connect(db) as con:
        rows = con.execute(
            "SELECT key, notional, created_at, detail FROM orders WHERE venue='robinhood' AND state='SUBMITTED' "
            "AND symbol=? AND side=?",
            (symbol, side),
        ).fetchall()
    now = datetime.now(UTC)
    inp = payload.get("tool_input") or {}
    sp = stop_price(inp)
    wanted = "stop" if sp else "regular"
    # a stop check can't be spent on a market/limit order, and a regular check can't be spent on a stop
    rows = [r for r in rows if json.loads(r[3] or "{}").get("order_type", "regular") == wanted]
    ok = [r for r in rows if str(r[2]).startswith(today) and usd <= float(r[1]) + 0.01]
    if not ok:
        return False, (
            f"no CLEARED live-check today for {side} {symbol} ${usd:,.2f} (or the amount is larger than cleared). "
            "Run ledger live-check first; never raise the amount after a check."
        )
    fresh = [r for r in ok if (now - datetime.fromisoformat(str(r[2]))).total_seconds() <= CHECK_TTL_MINUTES * 60]
    if not fresh:
        return False, f"the live-check is older than {CHECK_TTL_MINUTES} minutes; prices moved. Run it again."
    key, _, _, detail = fresh[0]
    d = json.loads(detail or "{}")
    if sp:
        checked_stop = _num(d.get("stop_price"))
        if not checked_stop or abs(sp / checked_stop - 1) > 0.01:
            return False, f"stop price ${sp} does not match the checked stop ${checked_stop}"
        return True, f"matches cleared stop check {key}"
    lp = limit_price(inp)
    checked = _num(d.get("price_at_check"))
    if lp and checked and abs(lp / checked - 1) > PRICE_COLLAR:
        return False, f"limit price ${lp} is more than {PRICE_COLLAR:.0%} from the checked price ${checked}"
    return True, f"matches cleared check {key}"


def main() -> int:
    payload = json.loads(sys.stdin.read() or "{}")
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    state = Path(os.environ.get("LEDGER_STATE_DIR") or root / "state")
    allowed, why = decide(payload, state)
    if not allowed:
        print(f"ledger-lab guard blocked this Robinhood call: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

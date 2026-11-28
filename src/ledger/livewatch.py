"""Nightly stop watch for REAL positions (read-only: it alerts, it never trades).

Robinhood's stop orders need whole shares, and a $50 position in a $500 stock is a fraction of a share. So a live
position's stop may exist only on paper. Every weeknight the cloud run reads the live positions Paul confirmed
(``lab_control/live_watch``: symbol, shares, stop), checks each end-of-day close against its stop and raises:

- STOP_HIT   close at or below the stop: sell at the next open through ledger live-check (CRITICAL, push)
- NEAR_STOP  close within 3% above the stop (WARN)
- NO_QUOTE   no usable quote tonight, so the stop was not checked (WARN)

Checking at the daily close is looser than a resting stop: a stock can fall through the stop during the day and
the sale happens the next morning, possibly lower. The scan's backtest assumes a resting stop, so live results can
be worse than the backtest when the stop is only watched.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from ledger.data.mcp_ingest import _load, parse_global_quote

NEAR_STOP_PCT = 3.0


def load(state: Path) -> list[dict[str, Any]]:
    p = state / "live_watch.json"
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    out = []
    for pos in raw.get("positions", []):
        sym = str(pos.get("symbol", "")).upper()
        stop = float(pos.get("stop") or 0)
        if sym and stop > 0:
            out.append({**pos, "symbol": sym, "stop": stop})
    return out


def check(positions: list[dict[str, Any]], inbox: Path, now: datetime) -> list[dict[str, Any]]:
    results = []
    for pos in positions:
        sym, stop = pos["symbol"], pos["stop"]
        qp = inbox / f"quote_{sym}.json"
        try:
            raw = _load(qp)
            if isinstance(raw, str):  # a JSON answer wrapped as text
                raw = json.loads(raw)
            q = parse_global_quote(raw)
            ltd = date.fromisoformat(q["latest_trading_day"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            results.append({"symbol": sym, "level": "NO_QUOTE", "stop": stop, "why": str(exc)[:120]})
            continue
        if ltd < now.date() - timedelta(days=4):
            results.append({"symbol": sym, "level": "NO_QUOTE", "stop": stop, "why": f"stale quote from {ltd}"})
            continue
        close = float(q["price"])
        gap_pct = round(100 * (close / stop - 1), 2)
        level = "STOP_HIT" if close <= stop else ("NEAR_STOP" if gap_pct <= NEAR_STOP_PCT else "OK")
        results.append(
            {"symbol": sym, "level": level, "close": close, "stop": stop, "pct_above_stop": gap_pct, "day": str(ltd)}
        )
    return results


def message(r: dict[str, Any]) -> str:
    if r["level"] == "STOP_HIT":
        return (
            f"LIVE STOP HIT: {r['symbol']} closed ${r['close']:,.2f}, at or below its stop ${r['stop']:,.2f}. "
            "Sell at the next open: ledger live-check SELL on the laptop, unless a resting stop already filled."
        )
    if r["level"] == "NEAR_STOP":
        return (
            f"live {r['symbol']} closed ${r['close']:,.2f}, only {r['pct_above_stop']}% above its stop "
            f"${r['stop']:,.2f}"
        )
    if r["level"] == "NO_QUOTE":
        return f"live {r['symbol']}: stop ${r['stop']:,.2f} NOT checked tonight ({r['why']})"
    return f"live {r['symbol']} ok: ${r['close']:,.2f}, {r['pct_above_stop']}% above stop ${r['stop']:,.2f}"

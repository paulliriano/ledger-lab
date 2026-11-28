"""Turn raw MCP tool outputs (saved verbatim to an inbox folder by the scheduled agent) into a validated snapshot.

The agent is only a courier: it calls read-only data tools and writes each answer to a file without editing it.
Every decision after that is made here, in code. Anything missing or malformed becomes a data-quality finding,
never a guess.

Inbox file names (all optional; missing ones are reported):
    market_status.json        Alpha Vantage MARKET_STATUS
    quote_<SYM>.json          Alpha Vantage GLOBAL_QUOTE (datatype=json), one per watchlist symbol
    spy_daily.json            Alpha Vantage TIME_SERIES_DAILY (compact, csv) - raw tool answer
    spy_monthly.json          Alpha Vantage TIME_SERIES_MONTHLY_ADJUSTED (csv) - optional, month starts
    insider_<SYM>.json        Alpha Vantage INSIDER_TRANSACTIONS
    congress_<SYM>.json       Alpha Vantage CONGRESS_TRADES
    econ_calendar.json        Bigdata.com bigdata_events_calendar (economic_calendar)
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ledger.data.alphavantage import parse_congress_trades, parse_insider_transactions
from ledger.models import Bar, DataStatus, Provenance

AV = "Alpha Vantage (MCP)"


@dataclass
class Ingest:
    snapshot: dict[str, Any]
    spy_daily: list[Bar]
    spy_monthly: list[tuple[date, float, float]]  # (date, adjusted close, raw close)
    findings: list[str] = field(default_factory=list)  # data-quality problems, each also an alert
    sources_ok: list[str] = field(default_factory=list)
    sources_failed: list[str] = field(default_factory=list)


def _load(path: Path) -> Any:
    text = path.read_text(encoding="utf-8").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text  # some tools answer with bare CSV
    if isinstance(data, dict) and set(data) == {"result"} and isinstance(data["result"], str):
        return data["result"]  # MCP wrapper around CSV text
    if isinstance(data, dict) and (data.get("preview") is True or data.get("max_tokens_exceeded") is True):
        # Alpha Vantage MCP answers over ~32k tokens with a short sample instead of the data. Treating that as
        # "ok" silently hid all but 2 congress trades (Oct 29 run). Fail loudly; the fix is return_full_data=true.
        raise ValueError("truncated preview, not the full answer (call again with return_full_data=true)")
    if isinstance(data, dict) and data.get("trades_truncated") is True:
        raise ValueError("provider marked trades_truncated=true (call again with return_full_data=true)")
    return data


def _csv_rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text.replace("\r\n", "\n"))))


def parse_global_quote(data: Any) -> dict[str, Any]:
    q = data.get("Global Quote", data) if isinstance(data, dict) else {}
    if not isinstance(q, dict) or "05. price" not in q:
        raise ValueError("not a GLOBAL_QUOTE answer (rate-limited or premium message?)")
    price, prev = float(q["05. price"]), float(q["08. previous close"])
    if price <= 0 or prev <= 0:
        raise ValueError("non-positive price")
    return {
        "symbol": q["01. symbol"].upper(),
        "price": price,
        "prev_close": prev,
        "latest_trading_day": q["07. latest trading day"],
        "volume": float(q.get("06. volume") or 0),
    }


def parse_daily_csv(text: str) -> list[Bar]:
    bars = [
        Bar(
            date.fromisoformat(r["timestamp"]),
            float(r["open"]),
            float(r["high"]),
            float(r["low"]),
            float(r["close"]),
            float(r["volume"]),
        )
        for r in _csv_rows(text)
    ]
    return sorted(bars, key=lambda b: b.day)


def parse_monthly_adjusted_csv(text: str) -> list[tuple[date, float, float]]:
    rows = [
        (date.fromisoformat(r["timestamp"]), float(r["adjusted close"]), float(r["close"])) for r in _csv_rows(text)
    ]
    return sorted(rows)


def parse_econ_calendar(data: Any) -> list[dict[str, Any]]:
    events = data.get("events", []) if isinstance(data, dict) else []
    out = []
    for e in events:
        if e.get("country") not in (None, "US"):
            continue
        out.append(
            {
                "when_utc": e["date"],
                "event": e["name"],
                "impact": e.get("impact"),
                "category": e.get("category"),
                "prior": e.get("previous"),
                "consensus": e.get("consensus"),
            }
        )
    return sorted(out, key=lambda m: m["when_utc"])


def last_completed_session(now: datetime) -> date:
    """Most recent weekday whose 4 PM ET close has passed (holidays not modelled: flagged, not assumed)."""
    et = now.astimezone(UTC) - timedelta(hours=4)  # EDT approximation; good enough for a staleness flag
    d = et.date() if et.hour >= 16 else et.date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def build(
    inbox: Path,
    *,
    core: set[str],
    speculative: list[str],
    now: datetime,
    fixture_monthly: list[tuple[date, float, float]] | None = None,
) -> Ingest:
    retrieved = now.isoformat()
    prov = Provenance(AV, now, None, DataStatus.VERIFIED)
    findings: list[str] = []
    ok: list[str] = []
    failed: list[str] = []

    def fail(source: str, why: str) -> None:
        failed.append(source)
        findings.append(f"{source}: {why}")

    # market status
    status_val = "not checked"
    p = inbox / "market_status.json"
    if p.exists():
        try:
            us = next(m for m in _load(p)["markets"] if m["region"] == "United States")
            status_val = f"US equities {us['current_status'].upper()}"
            ok.append("market_status")
        except (KeyError, StopIteration, TypeError, ValueError):
            fail("market_status", "unreadable")

    # quotes
    items = []
    expect = last_completed_session(now)
    for sym in sorted(core | set(speculative)):
        qp = inbox / f"quote_{sym}.json"
        if not qp.exists():
            fail(f"quote_{sym}", "missing")
            continue
        try:
            q = parse_global_quote(_load(qp))
        except (ValueError, KeyError, TypeError) as exc:
            fail(f"quote_{sym}", str(exc))
            continue
        if q["symbol"] != sym:
            fail(f"quote_{sym}", f"file holds {q['symbol']}")
            continue
        ltd = date.fromisoformat(q["latest_trading_day"])
        if ltd > now.date():
            fail(f"quote_{sym}", "future-dated")
            continue
        stale = ltd < expect - timedelta(days=3)
        if stale:
            findings.append(f"quote_{sym}: STALE (latest trading day {ltd}, expected about {expect})")
        items.append({**q, "bucket": "core" if sym in core else "speculative", "stale": stale})
        ok.append(f"quote_{sym}")

    # daily bars
    spy_daily: list[Bar] = []
    p = inbox / "spy_daily.json"
    if p.exists():
        try:
            spy_daily = parse_daily_csv(str(_load(p)))
            ok.append("spy_daily")
        except (KeyError, ValueError) as exc:
            fail("spy_daily", str(exc))
    else:
        fail("spy_daily", "missing")

    # monthly (optional; fixture fills in)
    monthly = list(fixture_monthly or [])
    p = inbox / "spy_monthly.json"
    if p.exists():
        try:
            monthly = parse_monthly_adjusted_csv(str(_load(p)))
            ok.append("spy_monthly")
        except (KeyError, ValueError) as exc:
            fail("spy_monthly", str(exc))

    # events
    events: list[dict[str, Any]] = []
    since = now.date() - timedelta(days=60)
    for sym in speculative:
        for kind, parser in (("insider", "insider"), ("congress", "congress")):
            ep = inbox / f"{kind}_{sym}.json"
            if not ep.exists():
                fail(f"{kind}_{sym}", "missing")
                continue
            try:
                raw = _load(ep)
                evs = (
                    list(parse_insider_transactions(raw, provenance=prov))
                    if parser == "insider"
                    else list(parse_congress_trades(raw, since=since, provenance=prov))
                )
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                fail(f"{kind}_{sym}", str(exc))
                continue
            ok.append(f"{kind}_{sym}")
            for ev in evs:
                if ev.event_date < since:
                    continue
                if parser == "insider" and "non-market" in ev.summary:
                    continue  # compensation mechanics are not disclosures worth surfacing
                action = "SELL" if " SELL" in ev.summary else ("BUY" if " BUY" in ev.summary else "?")
                actor = ev.summary.split(f" {action}")[0] if action != "?" else ev.summary
                if ev.kind.value == "congress_trade" and "owner=" in ev.summary:
                    actor += ", " + ev.summary.split("owner=")[1].lower() + " account"
                events.append(
                    {
                        "kind": ev.kind.value,
                        "symbol": ev.symbol,
                        "actor": actor,
                        "action": action,
                        "shares": ev.raw.get("shares"),
                        "price": ev.raw.get("price"),
                        "amount_range": (
                            f"${ev.amount_usd_min:,.0f}-${ev.amount_usd_max:,.0f}"
                            if ev.kind.value == "congress_trade" and ev.amount_usd_min
                            else None
                        ),
                        "event_date": ev.event_date.isoformat(),
                        "filing_date": ev.filing_date.isoformat() if ev.filing_date else None,
                        "source": ev.provenance.source,
                        "source_url": None,
                        "retrieved_at": retrieved,
                        "verification": "provider-reported",
                    }
                )

    # macro
    macro: list[dict[str, Any]] = []
    p = inbox / "econ_calendar.json"
    if p.exists():
        try:
            macro = parse_econ_calendar(_load(p))
            ok.append("econ_calendar")
        except (KeyError, TypeError, ValueError) as exc:
            fail("econ_calendar", str(exc))
    else:
        fail("econ_calendar", "missing")

    as_of = max((i["latest_trading_day"] for i in items), default="unknown")
    snap = {
        "schema": 2,
        "snapshot_id": f"{now.date()}-eod",
        "retrieved_at": retrieved,
        "market_status": {"value": status_val, "source": AV, "retrieved_at": retrieved},
        "quotes": {"source": "Alpha Vantage GLOBAL_QUOTE (end of day / delayed)", "as_of": as_of, "items": items},
        "events": events,
        "macro_calendar": {"source": "Bigdata.com economic calendar", "retrieved_at": retrieved, "items": macro},
    }
    return Ingest(snap, spy_daily, monthly, findings, ok, failed)

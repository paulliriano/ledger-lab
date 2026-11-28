"""Alpha Vantage adapter: prices, congressional trades, insider transactions.

Free tier is ~25 requests/day and ~1/second, so we rate-limit and the caller should cache.
Without ALPHAVANTAGE_API_KEY every method raises AdapterUnavailable (the app keeps working).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

from ledger.data.base import AdapterUnavailable, RateLimiter, http_get_json
from ledger.models import Bar, DataStatus, EventKind, MarketEvent, Provenance, Quote

BASE = "https://www.alphavantage.co/query"


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _to_float(s: Any) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


class AlphaVantage:
    name = "alphavantage"

    def __init__(self, api_key: str | None = None, min_interval_s: float = 1.2) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("ALPHAVANTAGE_API_KEY", "")
        self.limiter = RateLimiter(min_interval_s)

    def _get(self, **params: str) -> dict[str, Any]:
        if not self.api_key:
            raise AdapterUnavailable("ALPHAVANTAGE_API_KEY not set")
        data: dict[str, Any] = http_get_json(BASE, {**params, "apikey": self.api_key}, limiter=self.limiter)
        for k in ("Note", "Information", "Error Message"):
            if k in data:
                raise AdapterUnavailable(f"Alpha Vantage: {str(data[k])[:160]}")
        return data

    def _prov(self, fn: str) -> Provenance:
        return Provenance(f"Alpha Vantage {fn}", datetime.now(UTC), BASE, DataStatus.VERIFIED)

    def daily_bars(self, symbol: str, start: date | None = None, end: date | None = None) -> list[Bar]:
        data = self._get(function="TIME_SERIES_DAILY", symbol=symbol, outputsize="compact")
        series = data.get("Time Series (Daily)", {})
        bars = []
        for d, v in series.items():
            day = date.fromisoformat(d)
            if (start and day < start) or (end and day > end):
                continue
            bars.append(
                Bar(
                    day,
                    float(v["1. open"]),
                    float(v["2. high"]),
                    float(v["3. low"]),
                    float(v["4. close"]),
                    float(v["5. volume"]),
                )
            )
        return sorted(bars, key=lambda b: b.day)

    def quote(self, symbol: str) -> Quote:
        q = self._get(function="GLOBAL_QUOTE", symbol=symbol).get("Global Quote", {})
        price = _to_float(q.get("05. price"))
        if price is None:
            raise AdapterUnavailable(f"no quote for {symbol}")
        latest = _parse_date(q.get("07. latest trading day")) or date.today()
        as_of = datetime(latest.year, latest.month, latest.day, 20, 0, tzinfo=UTC)  # end of session, conservative
        return Quote(symbol.upper(), price, as_of, self._prov("GLOBAL_QUOTE"))

    def events(self, symbol: str, since: date | None = None) -> Iterator[MarketEvent]:
        yield from self.congress_trades(symbol, since)
        yield from self.insider_transactions(symbol, since)

    def congress_trades(self, symbol: str, since: date | None = None) -> Iterator[MarketEvent]:
        data = self._get(function="CONGRESS_TRADES", symbol=symbol)
        yield from parse_congress_trades(data, since=since, provenance=self._prov("CONGRESS_TRADES"))

    def insider_transactions(self, symbol: str, since: date | None = None) -> Iterator[MarketEvent]:
        params = {"function": "INSIDER_TRANSACTIONS", "symbol": symbol}
        if since:
            params["from_date"] = since.isoformat()
        data = self._get(**params)
        yield from parse_insider_transactions(data, provenance=self._prov("INSIDER_TRANSACTIONS"))


def parse_congress_trades(data: dict[str, Any], *, since: date | None, provenance: Provenance) -> Iterator[MarketEvent]:
    for t in data.get("trades", []):
        ev_date = _parse_date(t.get("transaction_date"))
        if ev_date is None or (since and ev_date < since):
            continue
        filed = _parse_date(t.get("filed_date")) or _parse_date(t.get("notification_date"))
        who = t.get("politician_canonical") or t.get("politician") or "unknown member"
        yield MarketEvent(
            kind=EventKind.CONGRESS,
            symbol=str(t.get("symbol", "")).upper(),
            event_date=ev_date,
            filing_date=filed,
            summary=f"{who} ({t.get('party', '?')}-{t.get('state', '?')}) {t.get('transaction_type', '?')} "
            f"owner={t.get('owner_code', '?')}",
            provenance=provenance,
            amount_usd_min=_to_float(t.get("amount_min")),
            amount_usd_max=_to_float(t.get("amount_max")),
            raw={k: t.get(k) for k in ("chamber", "transaction_type", "owner_code", "extraction_confidence")},
        )


def parse_insider_transactions(data: dict[str, Any], *, provenance: Provenance) -> Iterator[MarketEvent]:
    for t in data.get("data", []):
        ev_date = _parse_date(t.get("transaction_date"))
        if ev_date is None:
            continue
        shares = _to_float(t.get("shares")) or 0.0
        px = _to_float(t.get("share_price"))
        code = t.get("acquisition_or_disposal", "?")
        # Only open-market style buys/sells are signals. Grants (A), option exercises (M) and
        # tax withholding (F) are mostly compensation mechanics, so we tag them as such.
        nature = {"S": "SELL", "P": "BUY"}.get(code, f"non-market:{code}")
        notional = shares * px if px else None
        yield MarketEvent(
            kind=EventKind.INSIDER,
            symbol=str(t.get("ticker", "")).upper(),
            event_date=ev_date,
            filing_date=None,  # provider does not return the Form 4 filing date; flagged in reports
            summary=f"{t.get('executive', '?')} ({t.get('executive_title', '?')}) {nature} "
            f"{shares:,.0f} {t.get('security_type', '')}".strip(),
            provenance=provenance,
            amount_usd_min=notional,
            amount_usd_max=notional,
            raw={"code": code, "price": px, "shares": shares},
        )

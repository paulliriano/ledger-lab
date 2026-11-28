"""Optional adapters: SEC EDGAR (free, primary source) and Quiver Quantitative (paid, optional).

Both degrade to AdapterUnavailable without configuration so nothing upstream breaks.
Never scrape paywalled pages; these only call documented public APIs.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

from ledger.data.base import AdapterUnavailable, RateLimiter, http_get_json
from ledger.models import DataStatus, EventKind, MarketEvent, Provenance


class SecEdgar:
    """Recent filings for a company from data.sec.gov (10 requests/second max per SEC fair-access policy)."""

    name = "sec_edgar"
    BASE = "https://data.sec.gov/submissions"

    def __init__(self, user_agent: str | None = None) -> None:
        self.user_agent = user_agent or os.environ.get("SEC_USER_AGENT", "")
        self.limiter = RateLimiter(0.15)

    def recent_filings(
        self, cik: str, forms: tuple[str, ...] = ("4", "8-K", "10-Q", "10-K", "13D", "13G")
    ) -> list[dict[str, Any]]:
        if "@" not in self.user_agent:
            raise AdapterUnavailable("SEC_USER_AGENT must include a contact email (SEC requirement)")
        data = http_get_json(
            f"{self.BASE}/CIK{int(cik):010d}.json", {}, headers={"User-Agent": self.user_agent}, limiter=self.limiter
        )
        rec = data.get("filings", {}).get("recent", {})
        out = []
        for i, form in enumerate(rec.get("form", [])):
            if form in forms:
                out.append(
                    {
                        "form": form,
                        "filing_date": rec["filingDate"][i],
                        "accession": rec["accessionNumber"][i],
                        "primary_doc": rec["primaryDocument"][i],
                    }
                )
        return out


class Quiver:
    """Quiver Quantitative API. Most datasets need a paid token; do not buy one without a decision log entry."""

    name = "quiver"
    BASE = "https://api.quiverquant.com/beta"

    def __init__(self, token: str | None = None) -> None:
        self.token = token if token is not None else os.environ.get("QUIVER_API_TOKEN", "")
        self.limiter = RateLimiter(1.0)

    def events(self, symbol: str, since: date | None = None) -> Iterator[MarketEvent]:
        if not self.token:
            raise AdapterUnavailable("QUIVER_API_TOKEN not set (optional; Alpha Vantage covers congress + insider)")
        rows = http_get_json(
            f"{self.BASE}/historical/congresstrading/{symbol.upper()}",
            {},
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            limiter=self.limiter,
        )
        prov = Provenance(
            "Quiver congresstrading", datetime.now(UTC), "https://www.quiverquant.com", DataStatus.VERIFIED
        )
        for r in rows or []:
            ev = r.get("TransactionDate") or r.get("Date")
            if not ev:
                continue
            ev_d = date.fromisoformat(str(ev)[:10])
            if since and ev_d < since:
                continue
            filed = r.get("ReportDate")
            yield MarketEvent(
                EventKind.CONGRESS,
                symbol.upper(),
                ev_d,
                date.fromisoformat(str(filed)[:10]) if filed else None,
                f"{r.get('Representative', '?')} {r.get('Transaction', '?')}",
                prov,
                raw={"range": r.get("Range")},
            )

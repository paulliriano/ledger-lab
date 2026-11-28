"""Plain data types shared across the system. Every observation carries provenance."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any


class DataStatus(StrEnum):
    VERIFIED = "verified"  # pulled from an authoritative or connected source and validated
    MANUAL = "manual"  # typed or imported by the user
    HYPOTHETICAL = "hypothetical"  # what-if portfolios
    PAPER = "paper"  # simulated positions
    STALE = "stale"  # older than the freshness limit
    UNVERIFIED = "unverified"  # could not be validated


@dataclass(frozen=True)
class Provenance:
    source: str  # e.g. "Alpha Vantage CONGRESS_TRADES"
    retrieved_at: datetime  # when WE got it (timezone-aware)
    source_url: str | None = None
    status: DataStatus = DataStatus.UNVERIFIED

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "retrieved_at": self.retrieved_at.isoformat(),
            "source_url": self.source_url,
            "status": self.status.value,
        }


@dataclass(frozen=True)
class Bar:
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: float
    as_of: datetime
    provenance: Provenance


class EventKind(StrEnum):
    INSIDER = "insider_transaction"
    CONGRESS = "congress_trade"
    INSTITUTIONAL = "institutional_filing"
    EARNINGS = "earnings"
    FILING = "sec_filing"
    PRICE_MOVE = "price_move"
    NEWS = "news"
    MACRO = "macro_release"
    REGIME = "regime_change"


@dataclass(frozen=True)
class MarketEvent:
    kind: EventKind
    symbol: str
    event_date: date  # when the thing happened (trade date)
    filing_date: date | None  # when the public could know (disclosure date)
    summary: str
    provenance: Provenance
    amount_usd_min: float | None = None
    amount_usd_max: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def known_date(self) -> date:
        """The first date this event was public. Backtests must use this, never event_date."""
        return self.filing_date or self.event_date

    @property
    def disclosure_lag_days(self) -> int | None:
        if self.filing_date is None:
            return None
        return (self.filing_date - self.event_date).days

    def fingerprint(self) -> str:
        """Stable id used for de-duplication across providers and re-runs."""
        key = {
            "kind": self.kind.value,
            "symbol": self.symbol.upper(),
            "event_date": self.event_date.isoformat(),
            "summary": " ".join(self.summary.lower().split()),
            "amin": self.amount_usd_min,
            "amax": self.amount_usd_max,
        }
        return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:24]


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True)
class OrderRequest:
    symbol: str
    side: Side
    notional_usd: float
    reason: str  # human-readable thesis / rule that produced this
    signal_id: str  # fingerprint of the triggering signal (dedupe + provenance)
    idempotency_key: str  # same key twice = same order, never two orders
    requested_by: str = "strategy"  # "strategy" | "user" | "model"
    account: str = "paper"  # target account; the paper broker accepts only "paper"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["side"] = self.side.value
        return d

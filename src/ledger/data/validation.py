"""Data validation. Bad or stale data is flagged, never silently used."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from ledger.models import Bar, Quote


@dataclass
class ValidationReport:
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, msg: str) -> None:
        self.ok = False
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def validate_bars(bars: list[Bar], *, max_gap_days: int = 7, symbol: str = "?") -> ValidationReport:
    rep = ValidationReport()
    if not bars:
        rep.error(f"{symbol}: no bars")
        return rep
    seen: set[date] = set()
    prev: date | None = None
    for b in bars:
        if b.day in seen:
            rep.error(f"{symbol}: duplicate bar {b.day}")
        seen.add(b.day)
        if prev and b.day < prev:
            rep.error(f"{symbol}: bars not in ascending date order at {b.day}")
        if prev and (b.day - prev).days > max_gap_days:
            rep.warn(f"{symbol}: gap of {(b.day - prev).days} days before {b.day}")
        prev = b.day
        vals = (b.open, b.high, b.low, b.close)
        if any(math.isnan(v) or v <= 0 for v in vals):
            rep.error(f"{symbol}: non-positive or NaN price on {b.day}")
            continue
        if b.high < max(b.open, b.close) - 1e-9 or b.low > min(b.open, b.close) + 1e-9:
            rep.error(f"{symbol}: OHLC inconsistent on {b.day}")
    return rep


def is_partial_month(last_bar_day: date, today: date) -> bool:
    """A monthly bar dated inside the current month is not finished. Trading it is look-ahead."""
    return (last_bar_day.year, last_bar_day.month) == (today.year, today.month)


def quote_age_seconds(q: Quote, now: datetime | None = None) -> float:
    now = now or datetime.now(UTC)
    return (now - q.as_of).total_seconds()


def is_stale(q: Quote, max_age_s: int, now: datetime | None = None) -> bool:
    return quote_age_seconds(q, now) > max_age_s or quote_age_seconds(q, now) < -60  # future-dated = suspect


def staleness_label(as_of: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    age = now - as_of
    if age < timedelta(minutes=20):
        return "fresh"
    if age < timedelta(days=1):
        return "today"
    if age < timedelta(days=4):
        return "recent (check: weekend or holiday?)"
    return "STALE"

"""Event-driven research engine: ingest -> validate -> dedupe -> assess -> store."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ledger.models import EventKind, MarketEvent

# How long after the public knew about it an event is still "actionable news" rather than history.
FRESH_WINDOW_DAYS = {
    EventKind.INSIDER: 5,
    EventKind.CONGRESS: 7,
    EventKind.INSTITUTIONAL: 10,
    EventKind.EARNINGS: 2,
    EventKind.FILING: 3,
    EventKind.PRICE_MOVE: 1,
    EventKind.NEWS: 1,
    EventKind.MACRO: 1,
    EventKind.REGIME: 5,
}


@dataclass(frozen=True)
class Assessment:
    fingerprint: str
    is_new: bool
    freshness: str  # "fresh" | "aging" | "stale"
    disclosure_lag_days: int | None
    is_signal: bool  # False for compensation mechanics (grants, exercises, tax withholding)
    notes: tuple[str, ...]


def assess(ev: MarketEvent, *, today: date, already_seen: bool) -> Assessment:
    notes: list[str] = []
    age = (today - ev.known_date).days
    window = FRESH_WINDOW_DAYS.get(ev.kind, 3)
    freshness = "fresh" if age <= window else ("aging" if age <= window * 4 else "stale")
    lag = ev.disclosure_lag_days
    if ev.filing_date is None and ev.kind in (EventKind.INSIDER, EventKind.CONGRESS):
        notes.append("filing date unknown: using trade date as known date, which may overstate how early it was public")
    if lag is not None and lag > 30:
        notes.append(f"disclosed {lag} days after the trade: price may already reflect it")
    if ev.kind is EventKind.CONGRESS:
        notes.append("STOCK Act allows up to 45 days to disclose; ranges are wide; not proof of a current holding")
    is_signal = True
    if ev.kind is EventKind.INSIDER and "non-market" in ev.summary:
        is_signal = False
        notes.append("grant / exercise / tax withholding: compensation mechanics, not a view on the stock")
    if ev.kind is EventKind.INSIDER and "SELL" in ev.summary:
        notes.append("insider sales are common for diversification and planned 10b5-1 programs; buys are rarer")
    return Assessment(ev.fingerprint(), not already_seen, freshness, lag, is_signal, tuple(notes))


class EventStore:
    """SQLite store keyed by fingerprint. Re-ingesting the same event is a no-op."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS events (
                fingerprint TEXT PRIMARY KEY, kind TEXT, symbol TEXT, event_date TEXT, filing_date TEXT,
                summary TEXT, source TEXT, source_url TEXT, retrieved_at TEXT, amount_min REAL, amount_max REAL,
                raw TEXT, first_seen TEXT)"""
        )

    def seen(self, fp: str) -> bool:
        return self.db.execute("SELECT 1 FROM events WHERE fingerprint=?", (fp,)).fetchone() is not None

    def ingest(self, events: Iterable[MarketEvent], *, today: date) -> list[tuple[MarketEvent, Assessment]]:
        out = []
        for ev in events:
            fp = ev.fingerprint()
            a = assess(ev, today=today, already_seen=self.seen(fp))
            if a.is_new:
                self.db.execute(
                    "INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        fp,
                        ev.kind.value,
                        ev.symbol,
                        ev.event_date.isoformat(),
                        ev.filing_date.isoformat() if ev.filing_date else None,
                        ev.summary,
                        ev.provenance.source,
                        ev.provenance.source_url,
                        ev.provenance.retrieved_at.isoformat(),
                        ev.amount_usd_min,
                        ev.amount_usd_max,
                        json.dumps(ev.raw, default=str),
                        today.isoformat(),
                    ),
                )
            out.append((ev, a))
        self.db.commit()
        return out

    def count(self) -> int:
        row = self.db.execute("SELECT COUNT(*) FROM events").fetchone()
        return int(row[0])

    def close(self) -> None:
        self.db.close()

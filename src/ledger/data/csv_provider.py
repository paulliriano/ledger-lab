"""Local CSV provider: works with no internet and no API keys (fixtures, exports, cached pulls)."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from ledger.models import Bar


def _rows(path: Path) -> list[dict[str, str]]:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    return list(csv.DictReader(lines))


def source_comment(path: Path) -> str:
    first = path.read_text(encoding="utf-8").splitlines()[0]
    return first.lstrip("# ").strip() if first.startswith("#") else ""


def load_daily_bars(path: Path) -> list[Bar]:
    bars = [
        Bar(
            day=date.fromisoformat(r["date"]),
            open=float(r["open"]),
            high=float(r["high"]),
            low=float(r["low"]),
            close=float(r["close"]),
            volume=float(r.get("volume") or 0),
        )
        for r in _rows(path)
    ]
    return sorted(bars, key=lambda b: b.day)


def load_adjusted_closes(path: Path, column: str = "adj_close") -> list[tuple[date, float]]:
    """Return ascending (date, adjusted close). Adjusted = dividends reinvested, splits handled."""
    series = [(date.fromisoformat(r["date"]), float(r[column])) for r in _rows(path)]
    return sorted(series)

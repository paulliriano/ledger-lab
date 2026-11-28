"""Portfolio import from a user-exported CSV. Validates hard, infers nothing.

Expected columns (header names are case-insensitive):
    symbol, quantity, cost_basis_usd, account_label, as_of
``account_label`` is a nickname like "Fidelity Roth" - never an account number.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from ledger.audit import redact
from ledger.models import DataStatus

REQUIRED = ("symbol", "quantity", "cost_basis_usd", "account_label", "as_of")
_ACCOUNT_NUMBER = re.compile(r"\d{6,}")


@dataclass(frozen=True)
class PortfolioRow:
    symbol: str
    quantity: float
    cost_basis_usd: float
    account_label: str
    as_of: date
    status: DataStatus
    source_file: str
    imported_at: datetime


@dataclass
class ImportResult:
    rows: list[PortfolioRow]
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def import_csv(
    path: Path, *, status: DataStatus = DataStatus.MANUAL, today: date | None = None, stale_after_days: int = 3
) -> ImportResult:
    today = today or date.today()
    errors: list[str] = []
    warnings: list[str] = []
    rows: list[PortfolioRow] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        headers = {h.lower().strip(): h for h in (reader.fieldnames or [])}
        missing = [c for c in REQUIRED if c not in headers]
        if missing:
            return ImportResult([], [f"missing columns: {', '.join(missing)}"], [])
        seen: set[tuple[str, str]] = set()
        for i, raw in enumerate(reader, start=2):
            r = {k: (raw.get(headers[k]) or "").strip() for k in REQUIRED}
            sym = r["symbol"].upper()
            if not re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?|CASH", sym):
                errors.append(f"line {i}: bad symbol '{redact(r['symbol'])}'")
                continue
            if _ACCOUNT_NUMBER.search(r["account_label"]):
                errors.append(f"line {i}: account_label looks like an account number; use a nickname")
                continue
            try:
                qty = float(r["quantity"])
                cost = float(r["cost_basis_usd"].replace("$", "").replace(",", ""))
                as_of = date.fromisoformat(r["as_of"])
            except ValueError:
                errors.append(f"line {i}: quantity, cost_basis_usd or as_of not parseable")
                continue
            if qty < 0:
                errors.append(f"line {i}: negative quantity (short positions are not supported)")
                continue
            if cost < 0:
                errors.append(f"line {i}: negative cost basis")
                continue
            key = (sym, r["account_label"])
            if key in seen:
                errors.append(f"line {i}: duplicate {sym} in {r['account_label']}")
                continue
            seen.add(key)
            row_status = status
            if (today - as_of).days > stale_after_days:
                row_status = DataStatus.STALE
                warnings.append(f"line {i}: {sym} as_of {as_of} is older than {stale_after_days} days")
            rows.append(
                PortfolioRow(sym, qty, cost, r["account_label"], as_of, row_status, path.name, datetime.now(UTC))
            )
    if not rows and not errors:
        errors.append("file had no data rows")
    return ImportResult(rows, errors, warnings)

"""Alerts: append-only, timestamped, redacted. The scheduled runner turns new ones into notifications."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from ledger.audit import redact
from ledger.config import state_dir


class AlertKind(StrEnum):
    UNEXPECTED_ORDER = "unexpected_order"  # a fill or broker order with no matching intent
    REJECTED_ORDER = "rejected_order"
    BLOCKED_BY_MODE = "blocked_by_mode"
    STALE_DATA = "stale_data"
    LOSS_BREAKER = "loss_breaker"
    CONNECTOR_FAILURE = "connector_failure"
    RECONCILIATION = "reconciliation_mismatch"
    KILL_SWITCH = "kill_switch"
    POLICY = "policy"
    NEW_DISCLOSURE = "new_disclosure"
    LIVE_STOP = "live_stop"  # a real position closed at, near, or unchecked against its stop


class Severity(StrEnum):
    INFO = "info"
    WARN = "warn"
    CRITICAL = "critical"


@dataclass(frozen=True)
class Alert:
    kind: AlertKind
    severity: Severity
    message: str
    ts: str
    context: dict[str, Any]


class AlertLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or state_dir() / "alerts.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def raise_alert(self, kind: AlertKind, severity: Severity, message: str, **context: Any) -> Alert:
        a = Alert(kind, severity, str(redact(message)), datetime.now(UTC).isoformat(), redact(context))
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(a), default=str) + "\n")
        return a

    def all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def since(self, iso_ts: str) -> list[dict[str, Any]]:
        return [a for a in self.all() if a["ts"] > iso_ts]

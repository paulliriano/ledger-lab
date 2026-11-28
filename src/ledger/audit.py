"""Append-only JSONL audit log with secret redaction.

Every risk decision, simulated fill, kill-switch change and policy approval lands here.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SECRET_KEYS = re.compile(
    r"(api[_-]?key|token|secret|password|passwd|authorization|account[_-]?(number|id))", re.IGNORECASE
)
_SECRET_VALUES = [
    re.compile(r"\b(sk|pk|gho|ghp|xox[abp])[-_][A-Za-z0-9_\-]{8,}\b"),  # common token prefixes
    re.compile(r"\b\d{9,17}\b"),  # long digit runs (account numbers)
    re.compile(r"\b[A-Z0-9]{20,}\b"),  # long opaque ids
]
REDACTED = "[REDACTED]"


def redact(value: Any) -> Any:
    """Recursively scrub secrets from anything we are about to log or write."""
    if isinstance(value, dict):
        return {k: (REDACTED if _SECRET_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        out = value
        for pat in _SECRET_VALUES:
            out = pat.sub(REDACTED, out)
        return out
    return value


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields: Any) -> dict[str, Any]:
        record = {"ts": datetime.now(UTC).isoformat(), "event": event, **redact(fields)}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
        return record

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

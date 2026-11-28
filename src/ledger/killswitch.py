"""Kill switch: a file on disk. If it exists, no simulated order and no scheduled strategy run proceeds.

A file (not a flag in memory) so it survives restarts, works across processes, and a human can
flip it with nothing but a file manager. Arming is always allowed; disarming needs a reason.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from ledger.config import state_dir


def _path() -> Path:
    return state_dir() / "KILL_SWITCH"


def is_engaged() -> bool:
    return _path().exists()


def engage(reason: str, by: str = "user") -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"reason": reason, "by": by, "at": datetime.now(UTC).isoformat()}), encoding="utf-8")


def release(reason: str) -> None:
    if not reason.strip():
        raise ValueError("releasing the kill switch requires a written reason")
    _path().unlink(missing_ok=True)


def status() -> dict[str, str] | None:
    p = _path()
    if not p.exists():
        return None
    try:
        data: dict[str, str] = json.loads(p.read_text(encoding="utf-8"))
        return data
    except json.JSONDecodeError:
        return {"reason": "kill switch file present (unreadable)", "by": "?", "at": "?"}


class KillSwitchEngaged(RuntimeError):
    pass


def guard(activity: str) -> None:
    """Call at the top of anything that could produce orders or run a scheduled strategy."""
    if is_engaged():
        raise KillSwitchEngaged(f"kill switch engaged; refusing to {activity}: {status()}")

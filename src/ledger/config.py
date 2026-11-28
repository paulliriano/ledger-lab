"""Load configuration. The risk policy is read-only to the program and hash-locked."""

from __future__ import annotations

import hashlib
import json
import os
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"


def state_dir() -> Path:
    """Runtime state folder (git-ignored). Override with LEDGER_STATE_DIR for tests."""
    return Path(os.environ.get("LEDGER_STATE_DIR", ROOT / "state"))


class PolicyError(RuntimeError):
    """Raised when the risk policy is missing, malformed, unsafe, or changed without approval."""


@dataclass(frozen=True)
class RiskPolicy:
    speculative_exposure_cap_usd: float
    max_single_order_usd: float
    max_position_pct_of_paper_equity: float
    max_orders_per_day: int
    max_daily_loss_usd: float
    max_drawdown_pct: float
    max_quote_age_seconds: int
    min_price_usd: float
    core_symbols: frozenset[str]
    allow_short: bool
    allow_margin: bool
    allow_options: bool
    allow_perpetuals: bool
    allow_crypto: bool
    sha256: str

    def is_core(self, symbol: str) -> bool:
        return symbol.upper() in self.core_symbols


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _lock_path(policy_path: Path) -> Path:
    return state_dir() / f"{policy_path.stem}.approved.json"


LIVE_POLICY = "risk_policy.live.toml"


def _read_policy(path: Path, *, require_approval: bool, approve_cmd: str) -> tuple[dict[str, Any], str]:
    if not path.exists():
        raise PolicyError(f"risk policy not found: {path}")
    try:
        raw: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise PolicyError(f"risk policy is not valid TOML: {exc}") from exc
    digest = file_sha256(path)
    if require_approval:
        lock = _lock_path(path)
        if not lock.exists():
            raise PolicyError(f"risk policy has never been approved. Run: {approve_cmd}")
        try:
            approved = json.loads(lock.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PolicyError("approval record is corrupt; re-approve") from exc
        if approved.get("sha256") != digest:
            raise PolicyError(f"risk policy changed since last approval. Review it, then run: {approve_cmd}")
    return raw, digest


def _build(raw: dict[str, Any], digest: str) -> RiskPolicy:
    try:
        lim = raw["limits"]
        ins = raw["instruments"]
        policy = RiskPolicy(
            speculative_exposure_cap_usd=float(lim["speculative_exposure_cap_usd"]),
            max_single_order_usd=float(lim["max_single_order_usd"]),
            max_position_pct_of_paper_equity=float(lim["max_position_pct_of_paper_equity"]),
            max_orders_per_day=int(lim["max_orders_per_day"]),
            max_daily_loss_usd=float(lim["max_daily_loss_usd"]),
            max_drawdown_pct=float(lim["max_drawdown_pct"]),
            max_quote_age_seconds=int(lim["max_quote_age_seconds"]),
            min_price_usd=float(lim["min_price_usd"]),
            core_symbols=frozenset(s.upper() for s in ins.get("core_symbols", [])),
            allow_short=False,
            allow_margin=False,
            allow_options=False,
            allow_perpetuals=False,
            allow_crypto=False,
            sha256=digest,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PolicyError(f"risk policy missing or invalid field: {exc}") from exc
    for flag in ("allow_short", "allow_margin", "allow_options", "allow_perpetuals", "allow_crypto"):
        if ins.get(flag, False) is not False:
            raise PolicyError(f"{flag} must be false in this build")
    for name in (
        "speculative_exposure_cap_usd",
        "max_single_order_usd",
        "max_daily_loss_usd",
        "max_drawdown_pct",
        "max_quote_age_seconds",
        "max_orders_per_day",
    ):
        if getattr(policy, name) <= 0:
            raise PolicyError(f"{name} must be positive")
    return policy


def load_risk_policy(path: Path | None = None, *, require_approval: bool = True) -> RiskPolicy:
    """The PAPER policy. Fails closed (PolicyError) if missing, malformed, unapproved or edited since approval."""
    path = path or CONFIG_DIR / "risk_policy.toml"
    raw, digest = _read_policy(path, require_approval=require_approval, approve_cmd="ledger policy approve")
    mode = raw.get("mode", {})
    if mode.get("paper_only") is not True or mode.get("live_execution_enabled") is not False:
        raise PolicyError("paper policy must set paper_only=true, live_execution_enabled=false")
    return _build(raw, digest)


def load_live_policy(
    path: Path | None = None, *, require_approval: bool = True, paper: RiskPolicy | None = None
) -> RiskPolicy:
    """The separate LIVE policy. Stricter rules: no transfers, per-order human approval, limits no looser than
    the paper policy. Approving it does not enable live trading (see ledger.execution)."""
    path = path or CONFIG_DIR / LIVE_POLICY
    raw, digest = _read_policy(path, require_approval=require_approval, approve_cmd="ledger policy approve --live")
    mode = raw.get("mode", {})
    ins = raw.get("instruments", {})
    if mode.get("require_human_approval_per_order") is not True:
        raise PolicyError("live policy must require human approval per order in this build")
    if ins.get("allow_transfers", False) is not False:
        raise PolicyError("allow_transfers must be false")
    policy = _build(raw, digest)
    if paper is not None:
        for name in (
            "speculative_exposure_cap_usd",
            "max_single_order_usd",
            "max_orders_per_day",
            "max_daily_loss_usd",
        ):
            if getattr(policy, name) > getattr(paper, name):
                raise PolicyError(f"live {name} may not be looser than the paper policy")
    return policy


def approve_policy(path: Path | None = None, *, approver: str, note: str = "", live: bool = False) -> dict[str, Any]:
    """Record a human approval of the current policy file. Called only from the interactive CLI."""
    if live:
        path = path or CONFIG_DIR / LIVE_POLICY
        load_live_policy(path, require_approval=False)
    else:
        path = path or CONFIG_DIR / "risk_policy.toml"
        load_risk_policy(path, require_approval=False)  # validates safety rules first
    record = {
        "sha256": file_sha256(path),
        "approved_by": approver,
        "approved_at": datetime.now(UTC).isoformat(),
        "note": note,
        "kind": "live" if live else "paper",
    }
    lock = _lock_path(path)
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def load_toml(name: str) -> MappingProxyType[str, Any]:
    return MappingProxyType(tomllib.loads((CONFIG_DIR / name).read_text(encoding="utf-8")))

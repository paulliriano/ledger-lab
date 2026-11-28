"""RESEARCH / PAPER / LIVE mode, resolved from human-owned config. Every doubt resolves toward safety."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from ledger import killswitch
from ledger.config import CONFIG_DIR, PolicyError, load_live_policy, load_risk_policy

# The live transport (code that would call a broker's order tool) is deliberately absent from this build.
# Flipping every config switch still cannot place a real order while this is False. Changing it requires
# writing and reviewing new code, which is the point.
LIVE_TRANSPORT_IMPLEMENTED = False

# Exact text the human must put in the environment of the process that would trade. A model editing a
# config file cannot set an environment variable on Paul's machine by accident.
LIVE_ENV_VAR = "LEDGER_LIVE_EXECUTION"
LIVE_ENV_ACK = "I_ACCEPT_REAL_MONEY_RISK"


class Mode(StrEnum):
    RESEARCH = "RESEARCH"
    PAPER = "PAPER"
    LIVE = "LIVE"


@dataclass(frozen=True)
class ExecutionStatus:
    configured: Mode
    effective: Mode
    live_allowed: bool
    blockers: tuple[str, ...]
    broker: str
    live_account_label: str

    @property
    def banner(self) -> str:
        if self.effective is Mode.LIVE:
            return "MODE: LIVE"
        tail = " (LIVE requested but blocked)" if self.configured is Mode.LIVE else ""
        return f"MODE: {self.effective.value}{tail} - live execution disabled"


def _read(path: Path) -> dict[str, object]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8")).get("execution", {})
        return dict(data) if isinstance(data, dict) else {}
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return {}


def execution_status(path: Path | None = None, *, env: dict[str, str] | None = None) -> ExecutionStatus:
    env = dict(os.environ) if env is None else env
    raw = _read(path or CONFIG_DIR / "execution.toml")
    blockers: list[str] = []
    try:
        configured = Mode(str(raw.get("mode", "RESEARCH")).upper())
    except ValueError:
        configured = Mode.RESEARCH
        blockers.append("execution.toml mode is invalid; falling back to RESEARCH")
    if not raw:
        blockers.append("execution.toml missing or unreadable; falling back to RESEARCH")
        configured = Mode.RESEARCH

    flag = raw.get("live_execution_enabled") is True
    broker = str(raw.get("broker", "none"))
    label = str(raw.get("live_account_label", ""))

    if configured is not Mode.LIVE:
        blockers.append(f"mode is {configured.value}; LIVE not requested")
    else:
        if not flag:
            blockers.append("live_execution_enabled is false")
        if env.get(LIVE_ENV_VAR) != LIVE_ENV_ACK:
            blockers.append(f"{LIVE_ENV_VAR} acknowledgement not set in the environment")
        if broker != "robinhood_mcp":
            blockers.append("no live broker configured")
        if not label or sum(ch.isdigit() for ch in label) >= 6:
            blockers.append("live_account_label missing or looks like an account number")
        try:
            load_live_policy(paper=load_risk_policy())
        except PolicyError as exc:
            blockers.append(f"live policy not usable: {exc}")
        if killswitch.is_engaged():
            blockers.append("kill switch engaged")
        if not LIVE_TRANSPORT_IMPLEMENTED:
            blockers.append("live transport is not implemented in this build")

    live_allowed = configured is Mode.LIVE and not blockers
    effective = Mode.LIVE if live_allowed else (Mode.PAPER if configured in (Mode.PAPER, Mode.LIVE) else Mode.RESEARCH)
    return ExecutionStatus(configured, effective, live_allowed, tuple(blockers), broker, label)

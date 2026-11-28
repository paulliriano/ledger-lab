from __future__ import annotations

import shutil
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ledger.config import ROOT, approve_policy, load_risk_policy
from ledger.models import DataStatus, OrderRequest, Provenance, Quote, Side
from ledger.paper.broker import PaperBroker
from ledger.risk import RiskEngine

NOW = datetime(2026, 10, 28, 14, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Every test gets its own state folder, and API keys are scrubbed so nothing hits the network."""
    state = tmp_path / "state"
    monkeypatch.setenv("LEDGER_STATE_DIR", str(state))
    for var in ("ALPHAVANTAGE_API_KEY", "QUIVER_API_TOKEN", "SEC_USER_AGENT", "OBSIDIAN_VAULT_PATH"):
        monkeypatch.delenv(var, raising=False)
    yield state


@pytest.fixture
def policy_file(tmp_path: Path) -> Path:
    p = tmp_path / "risk_policy.toml"
    shutil.copy(ROOT / "config" / "risk_policy.toml", p)
    return p


@pytest.fixture
def policy(policy_file: Path):  # type: ignore[no-untyped-def]
    approve_policy(policy_file, approver="test", note="fixture")
    return load_risk_policy(policy_file)


@pytest.fixture
def broker(policy, tmp_path: Path) -> PaperBroker:  # type: ignore[no-untyped-def]
    return PaperBroker(tmp_path / "state" / "paper.json", RiskEngine(policy), starting_cash=1000.0)


def quote(sym: str, px: float, age_s: float = 30) -> Quote:
    t = NOW - timedelta(seconds=age_s)
    return Quote(sym, px, t, Provenance("test", t, None, DataStatus.VERIFIED))


def order(sym: str, usd: float, side: Side = Side.BUY, key: str | None = None) -> OrderRequest:
    return OrderRequest(sym, side, usd, "test", "sig", key or f"{sym}-{side.value}-{usd}")

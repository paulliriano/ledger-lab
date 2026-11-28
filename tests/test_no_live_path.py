"""Prove the paper engine cannot reach a live broker (Part 12 / Part 20)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from ledger.config import ROOT
from ledger.paper.live_guard import LiveBroker, LiveExecutionDisabled

PAPER_DIR = ROOT / "src" / "ledger" / "paper"
FORBIDDEN_IMPORTS = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "requests",
    "httpx",
    "aiohttp",
    "websocket",
    "websockets",
    "alpaca",
    "alpaca_trade_api",
    "ib_insync",
    "ib_async",
    "robin_stocks",
    "webull",
    "ccxt",
    "subprocess",
}
FORBIDDEN_NAMES = {"place_stock_instruction", "place_order", "submit_order", "place_equity_order"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


@pytest.mark.parametrize("path", sorted(PAPER_DIR.glob("*.py")), ids=lambda p: p.name)
def test_paper_package_imports_no_network_or_broker_sdk(path: Path) -> None:
    assert not (_imports(path) & FORBIDDEN_IMPORTS)


def test_paper_package_never_names_live_order_tools() -> None:
    for path in PAPER_DIR.glob("*.py"):
        text = path.read_text()
        assert not [n for n in FORBIDDEN_NAMES if n in text], path


def test_importing_paper_broker_loads_no_network_modules() -> None:
    code = (
        "import sys; import ledger.paper.broker, ledger.risk; "
        "bad=[m for m in ('socket','ssl','http.client','urllib.request','requests') if m in sys.modules]; "
        "print(','.join(bad)); sys.exit(1 if bad else 0)"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)  # noqa: S603
    assert r.returncode == 0, f"network modules loaded: {r.stdout}"


def test_live_broker_cannot_be_constructed() -> None:
    with pytest.raises(LiveExecutionDisabled):
        LiveBroker(api_key="anything")


def test_live_flag_in_env_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEDGER_LIVE_TRADING", "true")
    import ledger

    assert ledger.PAPER_ONLY is True
    with pytest.raises(LiveExecutionDisabled):
        LiveBroker()


def test_no_live_adapter_anywhere_in_source() -> None:
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text()
        for n in FORBIDDEN_NAMES:
            assert n not in text, f"{n} found in {path}"

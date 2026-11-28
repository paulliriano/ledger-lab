"""Execution modes, live gate, journal, router, concurrency, Robinhood isolation (migration Part 5, 6, 8)."""

from __future__ import annotations

import threading
from datetime import timedelta
from pathlib import Path

import pytest

from ledger.config import CONFIG_DIR, ROOT, PolicyError, approve_policy, load_live_policy, load_risk_policy
from ledger.execution.alerts import AlertKind, AlertLog
from ledger.execution.journal import DuplicateIntent, IllegalTransition, OrderJournal, OrderState, reconcile_day
from ledger.execution.live import LiveGateway, RecordingTransport
from ledger.execution.mode import LIVE_ENV_ACK, LIVE_ENV_VAR, ExecutionStatus, Mode, execution_status
from ledger.execution.router import ExecutionRouter
from ledger.models import OrderRequest, Side
from ledger.paper.broker import PaperBroker
from ledger.risk import RiskEngine
from tests.conftest import NOW, order, quote

LIVE_CFG = """[execution]
mode = "LIVE"
live_execution_enabled = true
broker = "robinhood_mcp"
live_account_label = "Agentic"
"""


def _cfg(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "execution.toml"
    p.write_text(text)
    return p


def _approve_both() -> None:
    approve_policy(approver="test")
    approve_policy(approver="test", live=True)


# ---------------- mode resolution ----------------
def test_shipped_config_is_paper_and_live_is_off() -> None:
    st = execution_status()
    assert st.configured is Mode.PAPER and st.effective is Mode.PAPER and not st.live_allowed


def test_missing_or_invalid_config_falls_back_to_research(tmp_path: Path) -> None:
    assert execution_status(tmp_path / "nope.toml").effective is Mode.RESEARCH
    assert execution_status(_cfg(tmp_path, '[execution]\nmode = "YOLO"\n')).effective is Mode.RESEARCH
    assert execution_status(_cfg(tmp_path, "not = [valid")).effective is Mode.RESEARCH


def test_every_live_switch_on_is_still_blocked_by_missing_transport(tmp_path: Path) -> None:
    _approve_both()
    st = execution_status(_cfg(tmp_path, LIVE_CFG), env={LIVE_ENV_VAR: LIVE_ENV_ACK})
    assert not st.live_allowed and st.effective is Mode.PAPER
    assert st.blockers == ("live transport is not implemented in this build",)


@pytest.mark.parametrize(
    "edit,blocker",
    [
        (("live_execution_enabled = true", "live_execution_enabled = false"), "live_execution_enabled is false"),
        (('broker = "robinhood_mcp"', 'broker = "none"'), "no live broker configured"),
        (('live_account_label = "Agentic"', 'live_account_label = "5551234567"'), "looks like an account number"),
    ],
)
def test_each_live_switch_is_independently_required(tmp_path: Path, edit: tuple[str, str], blocker: str) -> None:
    _approve_both()
    st = execution_status(_cfg(tmp_path, LIVE_CFG.replace(*edit)), env={LIVE_ENV_VAR: LIVE_ENV_ACK})
    assert any(blocker in b for b in st.blockers)


def test_env_ack_and_live_policy_are_required(tmp_path: Path) -> None:
    st = execution_status(_cfg(tmp_path, LIVE_CFG), env={})
    assert any(LIVE_ENV_VAR in b for b in st.blockers)
    assert any("live policy not usable" in b for b in st.blockers)


def test_live_policy_cannot_be_looser_than_paper(tmp_path: Path) -> None:
    p = tmp_path / "risk_policy.live.toml"
    p.write_text(
        (CONFIG_DIR / "risk_policy.live.toml")
        .read_text()
        .replace("max_single_order_usd = 50.00", "max_single_order_usd = 900.00")
    )
    approve_policy(approver="t")
    with pytest.raises(PolicyError, match="looser"):
        load_live_policy(p, require_approval=False, paper=load_risk_policy())


@pytest.mark.parametrize(
    "edit",
    [
        ("allow_transfers = false", "allow_transfers = true"),
        ("require_human_approval_per_order = true", "require_human_approval_per_order = false"),
        ("allow_options = false", "allow_options = true"),
    ],
)
def test_live_policy_safety_rules(tmp_path: Path, edit: tuple[str, str]) -> None:
    p = tmp_path / "risk_policy.live.toml"
    p.write_text((CONFIG_DIR / "risk_policy.live.toml").read_text().replace(*edit))
    with pytest.raises(PolicyError):
        approve_policy(p, approver="x", live=True)


def test_malformed_policy_fails_closed(tmp_path: Path) -> None:
    p = tmp_path / "risk_policy.toml"
    p.write_text("[limits\nbroken")
    with pytest.raises(PolicyError, match="not valid TOML"):
        load_risk_policy(p, require_approval=False)


# ---------------- live gate ----------------
def _closed() -> ExecutionStatus:
    return ExecutionStatus(Mode.LIVE, Mode.PAPER, False, ("test: closed",), "robinhood_mcp", "Agentic")


def test_live_gate_blocks_without_calling_transport(tmp_path: Path) -> None:
    t = RecordingTransport()
    j = OrderJournal(tmp_path / "j.sqlite")
    alerts = AlertLog(tmp_path / "a.jsonl")
    gw = LiveGateway(j, alerts, status_fn=_closed, transport=t)
    o = OrderRequest("SPY", Side.BUY, 10, "t", "s", "k1", account="Agentic")
    res = gw.submit(o, quote("SPY", 770))
    assert res["status"] == "BLOCKED" and t.calls == [] and res["transport_called"] is False
    assert j.get("k1").state is OrderState.BLOCKED_BY_MODE  # type: ignore[union-attr]
    assert alerts.all()[-1]["kind"] == AlertKind.BLOCKED_BY_MODE


def test_live_gate_with_real_status_blocks_too(tmp_path: Path) -> None:
    t = RecordingTransport()
    gw = LiveGateway(OrderJournal(tmp_path / "j.sqlite"), AlertLog(tmp_path / "a.jsonl"), transport=t)
    assert gw.submit(OrderRequest("SPY", Side.BUY, 1, "t", "s", "k"), None)["status"] == "BLOCKED"
    assert not t.calls


def test_cli_live_gate_self_test_passes() -> None:
    from ledger.cli import main

    assert main(["live-gate-test"]) == 0


# ---------------- router ----------------
class SpyGateway(LiveGateway):
    def __init__(self, *a: object, **k: object) -> None:
        super().__init__(*a, **k)  # type: ignore[arg-type]
        self.called = 0

    def submit(self, order, quote):  # type: ignore[no-untyped-def]
        self.called += 1
        return super().submit(order, quote)


def _router(tmp_path: Path, policy, status):  # type: ignore[no-untyped-def]
    j = OrderJournal(tmp_path / "j.sqlite")
    alerts = AlertLog(tmp_path / "a.jsonl")
    spy = SpyGateway(j, alerts, status_fn=status, transport=RecordingTransport())
    broker = PaperBroker(tmp_path / "paper.json", RiskEngine(policy))
    return ExecutionRouter(broker, spy, j, alerts, status_fn=status), spy, broker, j


def test_router_in_paper_mode_never_touches_live(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    paper = lambda: ExecutionStatus(Mode.PAPER, Mode.PAPER, False, ("paper",), "none", "")  # noqa: E731
    r, spy, broker, j = _router(tmp_path, policy, paper)
    res = r.route(order("VTI", 50, key="p1"), quote("VTI", 378), now=NOW)
    assert res["status"] == "FILLED" and res["venue"] == "paper" and spy.called == 0
    assert j.get("p1").state is OrderState.FILLED  # type: ignore[union-attr]
    assert j.history("p1") == [(None, "INTENDED"), ("INTENDED", "SUBMITTED"), ("SUBMITTED", "FILLED")]


def test_router_research_mode_places_nothing(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    research = lambda: ExecutionStatus(Mode.RESEARCH, Mode.RESEARCH, False, ("r",), "none", "")  # noqa: E731
    r, spy, broker, _ = _router(tmp_path, policy, research)
    assert r.route(order("VTI", 50), quote("VTI", 378), now=NOW)["status"] == "BLOCKED"
    assert broker.state["fills"] == [] and spy.called == 0


def test_blocked_live_never_silently_falls_back_to_paper(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    r, spy, broker, _ = _router(tmp_path, policy, _closed)
    res = r.route(order("VTI", 50), quote("VTI", 378), now=NOW)
    assert res["status"] == "BLOCKED" and broker.state["fills"] == [] and spy.called == 1


def test_router_duplicate_intent(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    paper = lambda: ExecutionStatus(Mode.PAPER, Mode.PAPER, False, ("paper",), "none", "")  # noqa: E731
    r, _, broker, _ = _router(tmp_path, policy, paper)
    r.route(order("VTI", 50, key="dup"), quote("VTI", 378), now=NOW)
    assert r.route(order("VTI", 50, key="dup"), quote("VTI", 378), now=NOW)["status"] == "REJECTED"
    assert len(broker.state["fills"]) == 1


# ---------------- journal + reconciliation ----------------
def test_journal_rules(tmp_path: Path) -> None:
    j = OrderJournal(tmp_path / "j.sqlite")
    o = order("VTI", 10, key="a")
    j.intend(o, "paper")
    with pytest.raises(DuplicateIntent):
        j.intend(o, "paper")
    with pytest.raises(IllegalTransition):
        j.transition("a", OrderState.FILLED)  # must be SUBMITTED first
    j.transition("a", OrderState.SUBMITTED)
    j.transition("a", OrderState.UNKNOWN, "timeout")
    j.transition("a", OrderState.FILLED, "confirmed by reconciliation")
    with pytest.raises(IllegalTransition):
        j.transition("a", OrderState.CANCELED)  # terminal


def test_daily_reconciliation_flags_unexpected_and_mismatched(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    paper = lambda: ExecutionStatus(Mode.PAPER, Mode.PAPER, False, ("p",), "none", "")  # noqa: E731
    r, _, broker, j = _router(tmp_path, policy, paper)
    r.route(order("VTI", 100, key="x1"), quote("VTI", 378), now=NOW)
    pos = {s: p["qty"] for s, p in broker.state["positions"].items()}
    clean = reconcile_day(
        j,
        venue="paper",
        fills=broker.state["fills"],
        positions=pos,
        cash=broker.state["cash"],
        starting_cash=broker.state["starting_cash"],
    )
    assert clean["ok"], clean
    rogue = dict(broker.state["fills"][0], idempotency_key="ghost", symbol="SMCI")
    bad = reconcile_day(
        j,
        venue="paper",
        fills=[*broker.state["fills"], rogue],
        positions=pos,
        cash=broker.state["cash"],
        starting_cash=broker.state["starting_cash"],
    )
    assert not bad["ok"] and any("UNEXPECTED" in f for f in bad["findings"])
    assert any("position SMCI" in f for f in bad["findings"]) and any("cash" in f for f in bad["findings"])


# ---------------- concurrency ----------------
def test_concurrent_submitters_cannot_break_the_cap(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "shared" / "paper.json"
    PaperBroker(path, RiskEngine(policy))._save()
    results: list[str] = []

    def worker(i: int) -> None:
        b = PaperBroker(path, RiskEngine(policy))  # separate instance = like a separate process
        results.append(b.submit(order("SMCI", 50, key=f"c{i}"), quote("SMCI", 35.0), now=NOW)["status"])

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    final = PaperBroker(path, RiskEngine(policy))
    assert results.count("FILLED") == 4  # 4 x $50 = $200 cap
    assert len(final.state["fills"]) == 4 and final.reconcile()["ok"]


def test_concurrent_same_key_fills_once(tmp_path: Path, policy) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "s2" / "paper.json"
    out: list[str] = []
    ts = [
        threading.Thread(
            target=lambda: out.append(
                PaperBroker(path, RiskEngine(policy)).submit(order("VTI", 20, key="same"), quote("VTI", 378), now=NOW)[
                    "status"
                ]
            )
        )
        for _ in range(6)
    ]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out.count("FILLED") == 1


# ---------------- isolation from Robinhood ----------------
def test_paper_broker_refuses_any_non_paper_account(broker: PaperBroker) -> None:
    o = OrderRequest("VTI", Side.BUY, 10, "t", "s", "k", account="robinhood-agentic")
    r = broker.submit(o, quote("VTI", 378), now=NOW)
    assert r["status"] == "REJECTED" and "account_mismatch" in r["reasons"][0]


def test_no_robinhood_endpoint_or_order_tool_in_source() -> None:
    banned = (
        "agent.robinhood.com",
        "place_equity_order",
        "place_option_order",
        "review_equity_order",
        "cancel_equity_order",
        "robin_stocks",
    )
    for p in (ROOT / "src").rglob("*.py"):
        text = p.read_text().lower()
        assert not [b for b in banned if b in text], p


def test_paper_package_never_mentions_robinhood() -> None:
    for p in (ROOT / "src" / "ledger" / "paper").glob("*.py"):
        assert "robinhood" not in p.read_text().lower(), p


def test_stale_quote_alert_path(broker: PaperBroker) -> None:
    r = broker.submit(order("VTI", 10), quote("VTI", 378, age_s=timedelta(hours=2).total_seconds()), now=NOW)
    assert any("quote_fresh" in x for x in r["reasons"])

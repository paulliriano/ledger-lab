"""The Ledger Brain kernel: the six tasks from Paul's operator brief, one test each (plus helpers)."""

from __future__ import annotations

from pathlib import Path

from ledger.kernel import STEPS, State, Week, assess, decide, run_tick, ticket


def wk(n: int, close: float, line: float | None = 100.0, complete: bool = True, open_: float = 100.0) -> Week:
    return Week(f"2026-01-{n:02d}", f"2026-01-{n + 4:02d}", open_, close, line, complete)


def lines_of(state: State, seq: int) -> list[str]:
    return [step for s, step, _, _ in state.log if s == seq]


def test_kernel_runs_eight_steps_with_no_holes(tmp_path: Path) -> None:
    st = State(kill_file=tmp_path / "KILL_SWITCH")
    for n in (1, 8, 15):
        run_tick(st, wk(n, 105.0), at=f"t{n}")
    assert [s for s, *_ in st.log] == [1] * 8 + [2] * 8 + [3] * 8
    for seq in (1, 2, 3):
        assert lines_of(st, seq) == list(STEPS)
    run_tick(st, None, at="quiet")  # the market printed nothing: still eight lines
    assert lines_of(st, 4) == list(STEPS)


def test_decide_is_the_rule_and_nothing_else() -> None:
    assert decide(105, 100, True, None) == ("LONG", "OK")
    assert decide(95, 100, True, "LONG") == ("CASH", "OK")
    assert decide(105, 100, False, "CASH") == ("CASH", "STALE")
    assert decide(105, None, True, "CASH") == ("CASH", "STALE")


def test_unfinished_week_is_dropped_and_never_orders_twice(tmp_path: Path) -> None:
    st = State(kill_file=tmp_path / "KILL_SWITCH")
    run_tick(st, wk(1, 105.0), at="fri")  # LONG, pending for next open
    wed = wk(8, 90.0, complete=False, open_=101.0)  # midweek print far under the line
    for _ in range(2):
        run_tick(st, wed, at="wed")
    assert st.decision == "LONG" and st.orders == {} and st.shares == 0
    assert all("90.00" not in text for _, step, _, text in st.log if step == "decide")
    run_tick(st, wk(8, 104.0, open_=101.0), at="fri2")  # finished: the pending LONG fills at this open
    assert list(st.orders) == ["paper-2026-01-12"] and st.orders["paper-2026-01-12"]["price"] == 101.0
    run_tick(st, wk(8, 104.0, open_=101.0), at="rerun")  # same week again: no second order
    assert len(st.orders) == 1


ORDER = {"symbol": "SCHB", "side": "buy", "type": "limit", "shares": 1, "price": 28.90, "buying_power": 100,
         "orders_today": 0, "quote_age_s": 5}


def test_fractional_and_dollar_orders_are_rejected_whole_schb_clears(tmp_path: Path) -> None:
    st = State(kill_file=tmp_path / "KILL_SWITCH", decision="LONG")
    assert assess(ORDER, st) == ("CLEARED", [])
    assert assess({**ORDER, "type": "market"}, st)[0] == "CLEARED"
    for bad in ({"symbol": "SPY"}, {"shares": 0.0669}, {"type": "market-dollar"}, {"shares": 2, "price": 28.9}):
        verdict, why = assess({**ORDER, **bad}, st)  # 2 shares = $57.80 is over the $50 cap
        assert verdict == "REJECTED", (bad, why)
    assert any("whole shares" in r for r in assess({**ORDER, "shares": 0.0669}, st)[1])


def test_kill_switch_blocks_orders_but_the_log_advances(tmp_path: Path) -> None:
    kill = tmp_path / "KILL_SWITCH"
    st = State(kill_file=kill)
    run_tick(st, wk(1, 105.0), at="fri")
    kill.write_text("test")
    run_tick(st, wk(8, 106.0, open_=101.0), at="fri2")
    assert st.orders == {} and lines_of(st, 2) == list(STEPS)
    assert ("BLOCK" in [status for s, step, status, _ in st.log if s == 2 and step == "risk"])
    assert assess(ORDER, st)[0] == "BLOCKED"


def test_reconcile_mismatch_blocks_until_fixed(tmp_path: Path) -> None:
    st = State(kill_file=tmp_path / "KILL_SWITCH", decision="LONG", journal_shares=0.0, account_shares=1.0)
    assert assess(ORDER, st)[0] == "BLOCKED"
    st.account_shares = 0.0
    assert assess(ORDER, st)[0] == "CLEARED"


def test_ticket_is_text_only_and_says_not_sent(tmp_path: Path) -> None:
    st = State(kill_file=tmp_path / "KILL_SWITCH", decision="LONG")
    text = ticket(ORDER, st)
    assert text.startswith("SCHB BUY 1 share(s) · limit at 28.90") and "NOT SENT" in text and "40-week" in text
    assert ticket({**ORDER, "shares": 0.5}, st).startswith("REJECTED")
    import ast

    tree = ast.parse((Path(__file__).parents[1] / "src" / "ledger" / "kernel.py").read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods <= {"__future__", "dataclasses", "pathlib", "typing"}  # no broker, no network


def test_real_live_check_clears_one_schb_share_and_guard_accepts_it(isolated_state: Path) -> None:
    """The real pre-trade check and the laptop guard agree with the kernel: 1 whole SCHB share is a valid live buy."""
    import importlib.util
    from datetime import UTC, datetime, timedelta

    from ledger.config import ROOT, approve_policy
    from ledger.execution import assisted

    approve_policy(approver="test", live=True)
    now = datetime.now(UTC)
    out = assisted.live_check(symbol="SCHB", side="buy", usd=28.90, idea="trend40w via SCHB", price=28.90,
                              quote_time=now - timedelta(seconds=5), cash=100.0, equity=100.0, now=now,
                              next_earnings="none")
    assert out["verdict"] == "CLEARED", out
    spec = importlib.util.spec_from_file_location("guard", ROOT / ".claude" / "hooks" / "robinhood_guard.py")
    assert spec and spec.loader
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    call = {"tool_name": "mcp__robinhood-trading__place_equity_order",
            "tool_input": {"symbol": "SCHB", "side": "buy", "type": "limit", "quantity": "1", "limit_price": "28.90"}}
    assert guard.decide(call, isolated_state)[0]
    call["tool_input"]["quantity"] = "2"  # $57.80: more than was cleared
    assert not guard.decide(call, isolated_state)[0]

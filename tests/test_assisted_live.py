"""Assisted live trading: check -> human places in Robinhood -> record -> reconcile. Nothing here sends orders."""

from __future__ import annotations

import ast
import json
from datetime import timedelta

from ledger import killswitch
from ledger.cli import main as cli
from ledger.config import ROOT, approve_policy
from ledger.execution import assisted
from ledger.execution.journal import OrderJournal, OrderState
from tests.conftest import NOW

FRESH = NOW - timedelta(seconds=20)


def _check(**kw):  # type: ignore[no-untyped-def]
    args = {
        "symbol": "SMCI",
        "side": "buy",
        "usd": 40.0,
        "idea": "earnings swing, exit -15%",
        "price": 35.0,
        "quote_time": FRESH,
        "cash": 200.0,
        "equity": 200.0,
        "now": NOW,
        "next_earnings": "none",
    }
    args.update(kw)
    return assisted.live_check(**args)


def test_blocked_until_paul_approves_the_live_policy() -> None:
    out = _check()
    assert out["verdict"] == "BLOCKED" and "live policy" in out["reasons"][0]


def test_clears_a_small_order_and_records_the_intent() -> None:
    approve_policy(approver="test", live=True)
    out = _check()
    assert out["verdict"] == "CLEARED", out
    e = OrderJournal(assisted.LivePaths.default().journal).get(out["key"])
    assert e is not None and e.state is OrderState.SUBMITTED and e.venue == "robinhood"


def test_live_limits_apply() -> None:
    approve_policy(approver="test", live=True)
    assert "max_single_order" in " ".join(_check(usd=60.0)["reasons"])
    assert "quote_fresh" in " ".join(_check(idea="b", quote_time=NOW - timedelta(minutes=10))["reasons"])
    assert "min_price" in " ".join(_check(idea="c", price=3.0)["reasons"])
    assert "no_short" in " ".join(_check(idea="d", side="sell")["reasons"])
    assert _check(idea="  ")["verdict"] == "BLOCKED"


def test_same_order_twice_is_a_duplicate_and_two_per_day_max() -> None:
    approve_policy(approver="test", live=True)
    assert _check()["verdict"] == "CLEARED"
    assert "duplicate" in _check()["reasons"][0]
    assert _check(idea="second idea", symbol="NVDA", price=200.0)["verdict"] == "CLEARED"
    third = _check(idea="third", symbol="AMD", price=150.0)
    assert third["verdict"] == "REJECTED" and "orders_per_day" in " ".join(third["reasons"])


def test_cap_counts_recorded_fills_at_cost() -> None:
    """$200 cap at cost across names; the 25% concentration limit means one name can hold at most $50 of $200."""
    approve_policy(approver="test", live=True)
    day = NOW
    positions: dict[str, float] = {}
    for i, sym in enumerate(("SMCI", "NVDA", "AMD", "PLTR")):
        out = _check(idea=f"idea {i}", symbol=sym, usd=50.0, now=day, quote_time=day - timedelta(seconds=5))
        assert out["verdict"] == "CLEARED", out
        assisted.live_record(key=out["key"], status="filled", qty=50.0 / 35.0, price=35.0)
        positions[sym] = 50.0 / 35.0
        assert assisted.live_reconcile(positions=positions)["ok"]
        day += timedelta(days=1)
    over = _check(idea="one more", symbol="TSLA", usd=10.0, now=day, quote_time=day - timedelta(seconds=5))
    assert over["verdict"] == "REJECTED" and "speculative" in " ".join(over["reasons"]).lower()
    concentrated = _check(idea="double down", usd=10.0, now=day, quote_time=day - timedelta(seconds=5), equity=200.0)
    assert concentrated["verdict"] == "REJECTED"


def test_unreconciled_fill_blocks_new_checks_until_robinhood_agrees() -> None:
    approve_policy(approver="test", live=True)
    out = _check()
    assisted.live_record(key=out["key"], status="filled", qty=1.0, price=35.0)
    nxt = _check(idea="next", symbol="NVDA", price=200.0)
    assert nxt["verdict"] == "REJECTED" and "reconciled" in " ".join(nxt["reasons"])
    bad = assisted.live_reconcile(positions={"SMCI": 2.0})
    assert not bad["ok"]
    good = assisted.live_reconcile(positions={"SMCI": 1.0})
    assert good["ok"]
    assert _check(idea="after reconcile", symbol="NVDA", price=200.0)["verdict"] == "CLEARED"


def test_recording_an_unchecked_order_is_refused() -> None:
    approve_policy(approver="test", live=True)
    try:
        assisted.live_record(key="live-made-up", status="filled", qty=1, price=1)
    except ValueError as exc:
        assert "never place an order that was not checked" in str(exc)
    else:
        raise AssertionError("unchecked order was recorded")


def test_kill_switch_blocks_live_checks() -> None:
    approve_policy(approver="test", live=True)
    killswitch.engage("test", by="test")
    assert _check()["verdict"] == "REJECTED"


def test_cli_live_check_exit_codes(capsys) -> None:  # type: ignore[no-untyped-def]
    approve_policy(approver="test", live=True)
    now = NOW.replace(microsecond=0)
    rc = cli(
        [
            "live-check",
            "VTI",
            "buy",
            "20",
            "--idea",
            "core add",
            "--price",
            "377.9",
            "--quote-time",
            (now.isoformat()),
            "--cash",
            "200",
            "--equity",
            "200",
        ]
    )
    out = json.loads(capsys.readouterr().out)
    # quote_time is NOW (fixed in the past), so the real clock makes it stale: rejected, exit 2
    assert rc == 2 and out["verdict"] == "REJECTED"
    assert cli(["live-status"]) == 0


def test_assisted_module_never_talks_to_a_broker() -> None:
    tree = ast.parse((ROOT / "src/ledger/execution/assisted.py").read_text())
    imported = {
        a.name.split(".")[0]
        for n in ast.walk(tree)
        if isinstance(n, ast.Import | ast.ImportFrom)
        for a in (n.names if isinstance(n, ast.Import) else [ast.alias(n.module or "")])
    }
    assert imported <= {"__future__", "hashlib", "json", "dataclasses", "datetime", "pathlib", "typing", "ledger"}


def test_unsettled_sale_proceeds_do_not_count_as_cash() -> None:
    approve_policy(approver="test", live=True)
    buy = _check(usd=40.0, now=NOW - timedelta(days=5), quote_time=NOW - timedelta(days=5, seconds=10))
    assisted.live_record(key=buy["key"], status="filled", qty=1.0, price=40.0)
    assert assisted.live_reconcile(positions={"SMCI": 1.0})["ok"]
    sell = _check(side="sell", usd=40.0, idea="take profit")
    assert sell["verdict"] == "CLEARED", sell
    assisted.live_record(key=sell["key"], status="filled", qty=1.0, price=40.0)
    assert assisted.live_reconcile(positions={})["ok"]
    # Robinhood shows $40 of buying power, but all of it is the unsettled sale
    rebuy = _check(symbol="NVDA", idea="rotate", usd=30.0, price=200.0, cash=40.0, equity=200.0)
    assert rebuy["verdict"] == "REJECTED" and "cash_available" in " ".join(rebuy["reasons"])


def _hold_smci(qty: float = 1.0) -> None:
    """Put a reconciled SMCI position in the live book (bought 5 days ago)."""
    buy = _check(usd=40.0, now=NOW - timedelta(days=5), quote_time=NOW - timedelta(days=5, seconds=10))
    assert buy["verdict"] == "CLEARED", buy
    assisted.live_record(key=buy["key"], status="filled", qty=qty, price=35.0)
    assert assisted.live_reconcile(positions={"SMCI": qty})["ok"]


def test_earnings_blackout_blocks_speculative_buys_near_earnings() -> None:
    approve_policy(approver="test", live=True)
    missing = _check(next_earnings=None)
    assert missing["verdict"] == "BLOCKED" and "--next-earnings" in missing["reasons"][0]
    soon = _check(idea="into earnings", next_earnings=(NOW.date() + timedelta(days=3)).isoformat())
    assert soon["verdict"] == "REJECTED" and "earnings in 3 days" in " ".join(soon["reasons"])
    later = _check(idea="after the window", next_earnings=(NOW.date() + timedelta(days=20)).isoformat())
    assert later["verdict"] == "CLEARED", later
    bad = _check(idea="typo date", symbol="NVDA", price=200.0, next_earnings="next week")
    assert bad["verdict"] == "REJECTED" and "not YYYY-MM-DD" in " ".join(bad["reasons"])


def test_core_funds_do_not_need_an_earnings_date() -> None:
    approve_policy(approver="test", live=True)
    assert _check(symbol="VTI", price=378.0, usd=20.0, next_earnings=None)["verdict"] == "CLEARED"


def test_protective_stop_check_working_state_and_reconcile() -> None:
    approve_policy(approver="test", live=True)
    _hold_smci(1.0)
    stop = _check(side="sell", idea="protective stop", usd=0.0, stop_price=31.0, shares=1.0, next_earnings=None)
    assert stop["verdict"] == "CLEARED", stop
    assert stop["order"]["type"] == "stop" and stop["order"]["usd"] == 31.0
    assisted.live_record(key=stop["key"], status="working")
    # a resting stop is not an "unrecorded" order: reconcile stays clean and new checks are allowed
    assert assisted.live_reconcile(positions={"SMCI": 1.0})["ok"]
    nxt = _check(idea="next buy", symbol="NVDA", price=200.0, usd=30.0)
    assert nxt["verdict"] == "CLEARED", nxt
    # later the stop triggers
    assisted.live_record(key=stop["key"], status="filled", qty=1.0, price=30.9)
    assert assisted.live_status()["holdings"].get("SMCI") is None


def test_stop_check_rejects_nonsense() -> None:
    approve_policy(approver="test", live=True)
    _hold_smci(1.0)
    above = _check(side="sell", idea="stop above price", stop_price=36.0, shares=1.0)
    assert above["verdict"] == "REJECTED" and "below the price" in " ".join(above["reasons"])
    too_many = _check(side="sell", idea="stop on more than held", stop_price=31.0, shares=2.0)
    assert too_many["verdict"] == "REJECTED" and "holds" in " ".join(too_many["reasons"])
    assert _check(side="buy", idea="buy stop", stop_price=31.0, shares=1.0)["verdict"] == "BLOCKED"
    assert _check(side="sell", idea="no shares", stop_price=31.0)["verdict"] == "BLOCKED"


def test_a_past_earnings_date_is_refused() -> None:
    approve_policy(approver="test", live=True)
    old = _check(idea="stale date", next_earnings=(NOW.date() - timedelta(days=30)).isoformat())
    assert old["verdict"] == "REJECTED" and "in the past" in " ".join(old["reasons"])


def test_trend200_spy_plan_fits_the_live_policy() -> None:
    """The candidate plan buys SPY in $50 pieces: $50 clears, $60 is over the single-order max."""
    approve_policy(approver="test", live=True)
    ok = _check(
        symbol="SPY",
        price=760.0,
        usd=50.0,
        cash=150.0,
        equity=150.0,
        next_earnings=None,
        idea="trend200: above the 200-day average; exit on a close below it",
    )
    assert ok["verdict"] == "CLEARED", ok
    big = _check(symbol="SPY", price=760.0, usd=60.0, cash=150.0, equity=150.0, next_earnings=None, idea="too big")
    assert big["verdict"] == "REJECTED" and any("max" in r for r in big["reasons"]), big

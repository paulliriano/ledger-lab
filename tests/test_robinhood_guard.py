"""The Claude Code hook that blocks Robinhood orders without a matching CLEARED live-check."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ledger.config import ROOT, approve_policy
from ledger.execution import assisted

HOOK = ROOT / ".claude" / "hooks" / "robinhood_guard.py"
_spec = importlib.util.spec_from_file_location("guard", HOOK)
assert _spec and _spec.loader
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def _payload(tool: str, **inp: object) -> dict[str, object]:
    return {"tool_name": f"mcp__robinhood-trading__{tool}", "tool_input": inp}


def _clear(symbol: str = "SMCI", usd: float = 40.0) -> str:
    approve_policy(approver="test", live=True)
    now = datetime.now(UTC)
    out = assisted.live_check(
        symbol=symbol,
        side="buy",
        usd=usd,
        idea="test idea",
        price=35.0,
        quote_time=now - timedelta(seconds=5),
        cash=200.0,
        equity=200.0,
        now=now,
        next_earnings="none",
    )
    assert out["verdict"] == "CLEARED", out
    return str(out["key"])


def test_read_only_and_review_tools_pass(isolated_state: Path) -> None:
    for tool in ("get_positions", "get_quote", "review_equity_order", "get_orders", "cancel_equity_order"):
        assert guard.decide(_payload(tool, symbol="SMCI"), isolated_state)[0], tool


def test_options_crypto_and_transfers_always_blocked(isolated_state: Path) -> None:
    for tool in ("place_option_order", "place_crypto_order", "transfer_funds", "withdraw_cash"):
        assert not guard.decide(_payload(tool, symbol="SMCI", amount=10), isolated_state)[0], tool


def test_order_without_check_is_blocked(isolated_state: Path) -> None:
    ok, why = guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=40), isolated_state)
    assert not ok and "live-check" in why


def test_order_matching_a_cleared_check_passes_and_bigger_is_blocked(isolated_state: Path) -> None:
    _clear()
    assert guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=40), isolated_state)[0]
    assert guard.decide(_payload("place_equity_order", symbol="smci", side="buy", dollar_amount=25), isolated_state)[0]
    assert not guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=41), isolated_state)[0]
    assert not guard.decide(_payload("place_equity_order", symbol="NVDA", side="buy", amount=10), isolated_state)[0]
    assert not guard.decide(_payload("place_equity_order", symbol="SMCI", side="sell", amount=10), isolated_state)[0]


def test_unknown_amount_fails_closed(isolated_state: Path) -> None:
    _clear()
    ok, why = guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", quantity=1), isolated_state)
    assert not ok and "could not read" in why
    assert guard.decide(
        _payload("place_equity_order", symbol="SMCI", side="buy", quantity=1, limit_price=35), isolated_state
    )[0]


def test_recorded_order_cannot_be_reused(isolated_state: Path) -> None:
    key = _clear()
    assisted.live_record(key=key, status="filled", qty=1.0, price=35.0)
    assert not guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=35), isolated_state)[0]


def test_kill_switch_blocks(isolated_state: Path) -> None:
    _clear()
    (isolated_state / "KILL_SWITCH").write_text("x")
    assert not guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=40), isolated_state)[0]


def test_hook_process_exit_codes(isolated_state: Path) -> None:
    env = {"LEDGER_STATE_DIR": str(isolated_state), "PATH": "/usr/bin:/bin"}
    run = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(_payload("place_equity_order", symbol="SMCI", side="buy", amount=40)),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert run.returncode == 2 and "blocked" in run.stderr
    run = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(_payload("get_positions")),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert run.returncode == 0


def test_settings_wire_the_hook_and_ask_rule() -> None:
    s = json.loads((ROOT / ".claude" / "settings.json").read_text())
    assert "mcp__robinhood-trading__*" in s["permissions"]["ask"]
    hook = s["hooks"]["PreToolUse"][0]
    assert hook["matcher"] == "mcp__robinhood-trading__.*" and "robinhood_guard.py" in hook["hooks"][0]["command"]


def test_place_tools_are_gated_even_with_read_only_words_in_the_name(isolated_state: Path) -> None:
    for tool in ("place_order_for_account", "submit_order_get_status"):
        assert not guard.decide(_payload(tool, symbol="SMCI", side="buy", amount=5), isolated_state)[0], tool


def test_price_collar_and_check_expiry(isolated_state: Path) -> None:
    import sqlite3

    _clear()
    ok = guard.decide(
        _payload("place_equity_order", symbol="SMCI", side="buy", quantity=1, limit_price=35.5), isolated_state
    )
    assert ok[0], ok
    far = guard.decide(
        _payload("place_equity_order", symbol="SMCI", side="buy", quantity=1, limit_price=37.0), isolated_state
    )
    assert not far[0] and "from the checked price" in far[1]
    old = (datetime.now(UTC) - timedelta(minutes=20)).isoformat()
    with sqlite3.connect(isolated_state / "live_orders.sqlite") as con:
        con.execute("UPDATE orders SET created_at=?", (old,))
    stale = guard.decide(_payload("place_equity_order", symbol="SMCI", side="buy", amount=40), isolated_state)
    assert not stale[0]  # "older than 15 minutes" (or "no check today" right after midnight UTC)


# The tool names Robinhood's MCP server actually exposed to Paul's laptop on 2026-10-29 (read-only listing).
REAL_ORDER_TOOLS = ("place_equity_order",)
REAL_REVIEW_OR_CANCEL = ("review_equity_order", "cancel_equity_order", "get_trade_approvals")
REAL_READ_ONLY = (
    "get_accounts",
    "get_portfolio",
    "get_equity_positions",
    "get_equity_orders",
    "get_equity_tax_lots",
    "get_pnl_trade_history",
    "get_realized_pnl",
    "get_equity_quotes",
    "get_equity_historicals",
    "get_equity_tradability",
    "get_equity_fundamentals",
    "get_analyst_ratings",
    "get_equity_technical_indicators",
    "get_earnings_calendar",
    "get_politician_trades",
    "get_indexes",
    "get_index_quotes",
    "get_index_historicals",
    "get_currency_pairs",
    "get_sec_filing",
    "get_sec_facts",
    "get_sec_filing_facts_catalog",
    "search",
    "get_watchlists",
    "get_alerts",
    "get_alert_log",
    "get_scans",
    "run_scan",
    "preview_scan",
)


def test_real_robinhood_tool_names_are_classified_correctly(isolated_state: Path) -> None:
    for tool in REAL_ORDER_TOOLS:
        ok, why = guard.decide(_payload(tool, symbol="SMCI", side="buy", amount=40), isolated_state)
        assert not ok and "live-check" in why, tool  # no check on record: blocked
    for tool in REAL_REVIEW_OR_CANCEL + REAL_READ_ONLY:
        assert guard.decide(_payload(tool, symbol="SMCI"), isolated_state)[0], tool
    # margin info is irrelevant to a cash account and blocked outright; declining an approval is done in the app
    assert not guard.decide(_payload("get_limited_margin_upgrade_info"), isolated_state)[0]
    assert not guard.decide(_payload("decline_trade_approval", symbol="SMCI"), isolated_state)[0]


def test_laptop_sessions_start_in_ask_first_mode() -> None:
    s = json.loads((ROOT / ".claude" / "settings.json").read_text())
    assert s["permissions"].get("defaultMode") == "default"


def test_guard_reads_robinhoods_real_order_fields(isolated_state: Path) -> None:
    """place_equity_order fields as listed on Paul's laptop: account_number, symbol, side, type, quantity,
    dollar_amount, limit_price, time_in_force, market_hours, ref_id."""
    base = {"account_number": "ACCT-PLACEHOLDER", "symbol": "SMCI", "side": "buy", "ref_id": "r1"}
    by_dollars = guard.parse_order("place_equity_order", {**base, "type": "market", "dollar_amount": "40"})
    assert by_dollars == ("SMCI", "buy", 40.0)
    by_shares = guard.parse_order(
        "place_equity_order", {**base, "type": "limit", "quantity": "1.1", "limit_price": "35.50"}
    )
    assert by_shares[:2] == ("SMCI", "buy") and abs((by_shares[2] or 0) - 39.05) < 1e-9
    # a market order by share count has no price to value it with: fail closed
    assert guard.parse_order("place_equity_order", {**base, "type": "market", "quantity": "2"})[2] is None
    _clear()  # cleared: buy SMCI $40
    ok, _ = guard.decide(_payload("place_equity_order", **base, type="market", dollar_amount="40"), isolated_state)
    assert ok
    ok, why = guard.decide(_payload("place_equity_order", **base, type="market", dollar_amount="60"), isolated_state)
    assert not ok and "larger" in why


def test_stop_orders_need_a_matching_stop_check(isolated_state: Path) -> None:
    approve_policy(approver="test", live=True)
    now = datetime.now(UTC)
    common = {"quote_time": now - timedelta(seconds=5), "cash": 200.0, "equity": 200.0, "now": now}
    buy = assisted.live_check(
        symbol="SMCI", side="buy", usd=40.0, idea="entry", price=35.0, next_earnings="none", **common
    )
    assisted.live_record(key=buy["key"], status="filled", qty=1.0, price=35.0)
    assert assisted.live_reconcile(positions={"SMCI": 1.0})["ok"]
    base = {"account_number": "ACCT-PLACEHOLDER", "symbol": "SMCI", "side": "sell", "quantity": "1"}
    stop_call = _payload("place_equity_order", **base, type="stop", stop_price="31.00")
    market_sell = _payload("place_equity_order", **base, type="limit", limit_price="35.00")
    assert not guard.decide(stop_call, isolated_state)[0]  # nothing cleared yet
    stop = assisted.live_check(
        symbol="SMCI", side="sell", usd=0.0, idea="stop", price=35.0, stop_price=31.0, shares=1.0, **common
    )
    assert stop["verdict"] == "CLEARED", stop
    ok, why = guard.decide(stop_call, isolated_state)
    assert ok, why
    # the stop check can't be spent on a regular sell, and a different stop price is refused
    assert not guard.decide(market_sell, isolated_state)[0]
    moved = _payload("place_equity_order", **base, type="stop", stop_price="25.00")
    assert not guard.decide(moved, isolated_state)[0]
    assert guard.limit_price({"limit_price": "35", "stop_price": "31"}) == 35.0
    assert guard.stop_price({"limit_price": "35", "stop_price": "31"}) == 31.0


def test_trend_buy_command_follows_the_whole_share_procedure() -> None:
    cmd = (ROOT / ".claude" / "commands" / "trend-buy.md").read_text()
    for must in ("WHOLE shares of SCHB", "ledger live-check SCHB buy", "--next-earnings none",
                 "Place nothing until Paul", "ledger live-record", "WATCH SCHB", "at or under $50"):
        assert must in cmd, must
    spy = guard.parse_order("place_equity_order", {"symbol": "SPY", "side": "buy", "type": "market",
                                                   "dollar_amount": "50"})
    assert spy == ("SPY", "buy", 50.0)

"""Scheduled pipeline: ingest, idempotency, next-close fills, kill switch, stale data, reconciliation, weekly."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from ledger import killswitch
from ledger.config import approve_policy
from ledger.data.mcp_ingest import build, parse_econ_calendar, parse_global_quote
from ledger.pipeline import run_eod, run_weekly

PRICES = {
    "SPY": 771.0,
    "QQQ": 722.0,
    "VTI": 378.5,
    "VXUS": 83.5,
    "SOXX": 517.0,
    "NVDA": 218.0,
    "SMCI": 35.1,
    "AMD": 570.0,
}


def _inbox(tmp: Path, name: str, session: date, *, skip: tuple[str, ...] = (), stale: tuple[str, ...] = ()) -> Path:
    """SYNTHETIC tool answers shaped exactly like the real Alpha Vantage / Bigdata MCP responses."""
    box = tmp / name
    box.mkdir(parents=True)
    for sym, px in PRICES.items():
        if f"quote_{sym}" in skip:
            continue
        ltd = session - timedelta(days=10) if sym in stale else session
        (box / f"quote_{sym}.json").write_text(
            json.dumps(
                {
                    "Global Quote": {
                        "01. symbol": sym,
                        "05. price": f"{px:.4f}",
                        "06. volume": "1000",
                        "07. latest trading day": ltd.isoformat(),
                        "08. previous close": f"{px * 0.995:.4f}",
                    }
                }
            )
        )
    rows = ["timestamp,open,high,low,close,volume"]
    for i in range(100):
        d = session - timedelta(days=i)
        rows.append(f"{d},{760 + i * 0.1},{762 + i * 0.1},{758 + i * 0.1},{760 + i * 0.1},1000")
    (box / "spy_daily.json").write_text(json.dumps({"result": "\r\n".join(rows) + "\r\n"}))
    (box / "market_status.json").write_text(
        json.dumps({"markets": [{"region": "United States", "current_status": "closed", "market_type": "Equity"}]})
    )
    for sym in ("SMCI", "NVDA", "AMD"):
        (box / f"insider_{sym}.json").write_text(
            json.dumps(
                {
                    "data": [
                        {
                            "transaction_date": (session - timedelta(days=2)).isoformat(),
                            "ticker": sym,
                            "executive": "DOE, JANE",
                            "executive_title": "CFO",
                            "security_type": "Common Stock",
                            "acquisition_or_disposal": "P",
                            "shares": "1000.0",
                            "share_price": f"{PRICES[sym]}",
                        }
                    ]
                }
            )
        )
        (box / f"congress_{sym}.json").write_text(json.dumps({"trades": []}))
    if "econ_calendar" not in skip:
        (box / "econ_calendar.json").write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "date": f"{session + timedelta(days=1)}T12:30:00Z",
                            "country": "US",
                            "name": "Nonfarm Payrolls",
                            "impact": "HIGH",
                            "category": "labor-market",
                            "previous": 29,
                            "consensus": None,
                        }
                    ]
                }
            )
        )
    return box


def _at(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 20, 35, tzinfo=UTC)  # 4:35 PM ET (EDT)


D1, D2 = date(2026, 10, 28), date(2026, 10, 29)


def test_parsers_reject_premium_and_rate_limit_answers() -> None:
    import pytest

    with pytest.raises(ValueError):
        parse_global_quote({"Information": "Thank you for using Alpha Vantage! rate limit"})
    assert parse_econ_calendar({"events": [{"date": "2026-10-29T12:30:00Z", "country": "DE", "name": "x"}]}) == []


def test_ingest_builds_snapshot_and_flags_gaps(tmp_path: Path) -> None:
    box = _inbox(tmp_path, "a", D1, skip=("quote_NVDA", "econ_calendar"), stale=("QQQ",))
    ing = build(box, core={"SPY", "QQQ", "VTI", "VXUS"}, speculative=["SMCI", "NVDA"], now=_at(D1))
    assert {"quote_NVDA", "econ_calendar"} <= set(ing.sources_failed)
    assert any("STALE" in f and "QQQ" in f for f in ing.findings)
    assert len(ing.snapshot["quotes"]["items"]) == 5 and ing.snapshot["events"][0]["action"] == "BUY"


def test_eod_full_cycle_next_close_fill_and_idempotency(tmp_path: Path) -> None:
    approve_policy(approver="test")
    out1 = tmp_path / "out1"
    r1 = run_eod(_inbox(tmp_path, "d1", D1), out1, now=_at(D1))
    assert r1["status"] == "OK" and r1["run_id"] == "eod-2026-10-28"
    assert r1["orders_executed"] == [] and r1["orders_queued"] == 1  # strategy order waits for the NEXT close
    assert (out1 / "daily_brief.md").exists() and (out1 / "eod_review.md").exists()
    brief = (out1 / "daily_brief.md").read_text()
    assert "MODE: PAPER" in brief
    # layer labels follow the risk policy: SOXX and QQQ count toward the $200 sleeve, VTI does not
    assert "| SOXX | 517.00 | +0.50% | $200 sleeve |" in brief and "vs 52w high" not in brief
    assert "| QQQ | 722.00 | +0.50% | $200 sleeve |" in brief
    assert "| VTI | 378.50 | +0.50% | core |" in brief

    again = run_eod(_inbox(tmp_path, "d1b", D1), tmp_path / "o", now=_at(D1) + timedelta(minutes=5))
    assert again["status"] == "DUPLICATE_SKIPPED"

    r2 = run_eod(_inbox(tmp_path, "d2", D2), tmp_path / "out2", now=_at(D2))
    assert [e["status"] for e in r2["orders_executed"]] == ["FILLED"]
    assert r2["orders_executed"][0]["source"] == "strategy:spy_abs_mom_12"
    assert r2["reconciliation"]["ok"]
    review = (tmp_path / "out2" / "eod_review.md").read_text()
    # plain-words scoreboard: how the account stands and every open position's P/L, flagged as not closed yet
    assert "since the start:" in review and "SPY OPEN: cost $" in review and "Not a win or a loss" in review
    r3 = run_eod(_inbox(tmp_path, "d3", D2 + timedelta(days=1)), tmp_path / "out3", now=_at(D2 + timedelta(days=1)))
    assert r3["orders_executed"] == []  # same month: no second intent (idempotent key per month)


def test_tickets_execute_through_risk_engine(tmp_path: Path, isolated_state: Path) -> None:
    approve_policy(approver="test")
    isolated_state.mkdir(parents=True, exist_ok=True)
    (isolated_state / "tickets_pending.json").write_text(
        json.dumps(
            [
                {
                    "id": "t1",
                    "symbol": "SMCI",
                    "side": "buy",
                    "usd": 150,
                    "reason": "my idea",
                    "created_at": "2026-10-28T14:00:00+00:00",
                },
                {
                    "id": "t2",
                    "symbol": "NVDA",
                    "side": "buy",
                    "usd": 100,
                    "reason": "too much",
                    "created_at": "2026-10-28T14:00:00+00:00",
                },
            ]
        )
    )
    r = run_eod(_inbox(tmp_path, "t", D1), tmp_path / "o", now=_at(D1))
    status = {e["symbol"]: e["status"] for e in r["orders_executed"]}
    assert status == {"SMCI": "FILLED", "NVDA": "REJECTED"}  # $250 total would break the $200 cap


def test_unapproved_policy_blocks_paper_but_research_still_runs(tmp_path: Path) -> None:
    r = run_eod(_inbox(tmp_path, "u", D1), tmp_path / "o", now=_at(D1))
    assert r["status"] == "OK" and r["paper"].startswith("BLOCKED") and r["orders_executed"] == []


def test_kill_switch_and_pause_skip_the_run(tmp_path: Path, isolated_state: Path) -> None:
    killswitch.engage("test")
    assert run_eod(_inbox(tmp_path, "k", D1), tmp_path / "o", now=_at(D1))["status"] == "SKIPPED"
    killswitch.release("done")
    (isolated_state / "control.json").write_text(json.dumps({"paused": True}))
    assert run_eod(_inbox(tmp_path, "k2", D1), tmp_path / "o2", now=_at(D1))["status"] == "SKIPPED"


def test_missing_source_is_partial_with_alert(tmp_path: Path) -> None:
    approve_policy(approver="test")
    out = tmp_path / "o"
    r = run_eod(_inbox(tmp_path, "m", D1, skip=("econ_calendar",)), out, now=_at(D1))
    assert r["status"] == "PARTIAL" and r["notify"]
    kinds = {a["kind"] for a in json.loads((out / "alerts_new.json").read_text())}
    assert "connector_failure" in kinds


def test_stale_quote_is_never_traded(tmp_path: Path, isolated_state: Path) -> None:
    approve_policy(approver="test")
    isolated_state.mkdir(parents=True, exist_ok=True)
    (isolated_state / "tickets_pending.json").write_text(
        json.dumps(
            [{"id": "s1", "symbol": "SMCI", "side": "buy", "usd": 50, "created_at": "2026-10-28T14:00:00+00:00"}]
        )
    )
    r = run_eod(_inbox(tmp_path, "s", D1, stale=("SMCI",)), tmp_path / "o", now=_at(D1))
    assert all(e["symbol"] != "SMCI" for e in r["orders_executed"])  # kept in the queue instead


def test_reconciliation_failure_engages_kill_switch(tmp_path: Path, isolated_state: Path) -> None:
    approve_policy(approver="test")
    run_eod(_inbox(tmp_path, "r1", D1), tmp_path / "o1", now=_at(D1))
    run_eod(_inbox(tmp_path, "r2", D2), tmp_path / "o2", now=_at(D2))
    acct = json.loads((isolated_state / "paper_account.json").read_text())
    acct["fills"].append(dict(acct["fills"][0], idempotency_key="ghost"))  # an order nobody intended
    acct["cash"] -= acct["fills"][0]["gross"]
    sym = acct["fills"][0]["symbol"]
    acct["positions"][sym]["qty"] += acct["fills"][0]["qty"]
    acct["positions"][sym]["cost_basis"] += acct["fills"][0]["gross"]
    (isolated_state / "paper_account.json").write_text(json.dumps(acct))
    r = run_eod(_inbox(tmp_path, "r3", D2 + timedelta(days=1)), tmp_path / "o3", now=_at(D2 + timedelta(days=1)))
    assert not r["reconciliation"]["ok"] and killswitch.is_engaged()
    assert any("UNEXPECTED" in f for f in r["reconciliation"]["findings"])


def test_weekly_review_and_packet(tmp_path: Path) -> None:
    approve_policy(approver="test")
    run_eod(_inbox(tmp_path, "w1", D1), tmp_path / "a", now=_at(D1))
    run_eod(_inbox(tmp_path, "w2", D2), tmp_path / "b", now=_at(D2))
    out = tmp_path / "wk"
    r = run_weekly(out, now=datetime(2026, 11, 1, 22, 10, tzinfo=UTC))
    weekly = (out / "weekly_review.md").read_text()
    assert r["status"] == "OK" and "SPY over the same sessions" in weekly
    assert "## Alerts this week" in weekly and ("(UTC):" in weekly or "- none" in weekly)
    assert "Reviewer instructions" in (out / "chatgpt_packet.md").read_text()
    assert run_weekly(out, now=datetime(2026, 11, 1, 23, 0, tzinfo=UTC))["status"] == "DUPLICATE_SKIPPED"


def test_no_paper_fill_before_the_session_has_closed(tmp_path: Path) -> None:
    approve_policy(approver="test")
    run_eod(_inbox(tmp_path, "c1", D1), tmp_path / "o1", now=_at(D1))  # queues the strategy order
    morning = datetime(2026, 10, 29, 13, 0, tzinfo=UTC)  # 9 AM ET, D2 quotes but the market is still open
    r = run_eod(_inbox(tmp_path, "c2", D2), tmp_path / "o2", now=morning)
    assert r["orders_executed"] == [] and r["orders_queued"] == 1
    assert any("not closed yet" in n for n in r.get("notes", []))


def test_brief_insider_line_uses_a_rounded_same_day_average(tmp_path: Path) -> None:
    approve_policy(approver="test")
    box = _inbox(tmp_path, "ins", D1)
    day = (D1 - timedelta(days=3)).isoformat()
    rows = [
        {
            "transaction_date": day,
            "ticker": "SMCI",
            "executive": "ROE, R",
            "executive_title": "CEO",
            "security_type": "Common Stock",
            "acquisition_or_disposal": "S",
            "shares": sh,
            "share_price": px,
        }
        for sh, px in (("100.0", "40.5"), ("300.0", "41.0"))
    ]
    (box / "insider_SMCI.json").write_text(json.dumps({"data": rows}))
    out = tmp_path / "o"
    run_eod(box, out, now=_at(D1))
    brief = (out / "daily_brief.md").read_text()
    assert f"most recent insider sales (~$40.88 average on {day})" in brief  # (100*40.5 + 300*41) / 400 = 40.875

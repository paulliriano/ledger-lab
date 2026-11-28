"""Nightly stop watch for real positions: reads confirmed positions, alerts on stop hits, never trades."""

from __future__ import annotations

import json
from pathlib import Path

from ledger import livewatch
from ledger.config import approve_policy
from ledger.pipeline import run_eod
from ledger.runtime import unpack
from tests.test_pipeline import D1, _at, _inbox


def _watch(state: Path, *positions: dict[str, object]) -> None:
    state.mkdir(parents=True, exist_ok=True)
    (state / "live_watch.json").write_text(json.dumps({"positions": list(positions)}))


def test_levels(tmp_path: Path) -> None:
    box = _inbox(tmp_path, "b", D1)  # SMCI 35.10, NVDA 218.00, AMD 570.00
    now = _at(D1)
    res = {
        r["symbol"]: r
        for r in livewatch.check(
            [
                {"symbol": "SMCI", "stop": 36.0},  # close below stop
                {"symbol": "NVDA", "stop": 214.0},  # 1.9% above
                {"symbol": "AMD", "stop": 500.0},  # far above
                {"symbol": "PLTR", "stop": 10.0},  # no quote tonight
            ],
            box,
            now,
        )
    }
    assert res["SMCI"]["level"] == "STOP_HIT" and "Sell at the next open" in livewatch.message(res["SMCI"])
    assert res["NVDA"]["level"] == "NEAR_STOP"
    assert res["AMD"]["level"] == "OK"
    assert res["PLTR"]["level"] == "NO_QUOTE" and "NOT checked" in livewatch.message(res["PLTR"])


def test_eod_run_raises_a_critical_alert_and_notifies(tmp_path: Path, isolated_state: Path) -> None:
    approve_policy(approver="test")
    _watch(isolated_state, {"symbol": "SMCI", "shares": 1.4, "stop": 36.0})
    out = tmp_path / "o"
    r = run_eod(_inbox(tmp_path, "w", D1), out, now=_at(D1))
    assert r["notify"] and r["live_watch"][0]["level"] == "STOP_HIT"
    alerts = json.loads((out / "alerts_new.json").read_text())
    assert any(a["kind"] == "live_stop" and a["severity"] == "critical" for a in alerts)
    assert "LIVE STOP HIT" in (out / "eod_review.md").read_text()


def test_no_positions_means_no_section(tmp_path: Path) -> None:
    approve_policy(approver="test")
    out = tmp_path / "o"
    r = run_eod(_inbox(tmp_path, "n", D1), out, now=_at(D1))
    assert r["live_watch"] == [] and "Live positions" not in (out / "eod_review.md").read_text()


def test_unpack_copies_only_symbol_shares_and_stop(tmp_path: Path) -> None:
    dl = tmp_path / "dl"
    (dl / "lab_control").mkdir(parents=True)
    (dl / "lab_control" / "live_watch.json").write_text(
        json.dumps(
            {
                "positions": [
                    {"symbol": "SMCI", "shares": 1.4, "stop": 31.0, "entry": 35.0, "account_number": "SHOULD-NOT-COPY"}
                ]
            }
        )
    )
    state = tmp_path / "state"
    rep = unpack(dl, tmp_path / "work", state)
    assert rep["live_watch"] == 1
    saved = (state / "live_watch.json").read_text()
    assert "SHOULD-NOT-COPY" not in saved and livewatch.load(state)[0]["stop"] == 31.0

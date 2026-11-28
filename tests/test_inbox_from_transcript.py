"""The transcript extractor saves raw tool answers byte for byte and never keeps an error answer."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from ledger.config import ROOT

_spec = importlib.util.spec_from_file_location("ift", ROOT / "scripts" / "inbox_from_transcript.py")
assert _spec and _spec.loader
ift = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ift)


def _line(kind: str, **kw: object) -> str:
    return json.dumps({"message": {"content": [{"type": kind, **kw}]}})


def test_extracts_latest_good_answers_and_copies_saved_files(tmp_path: Path) -> None:
    big = tmp_path / "saved.txt"
    big.write_text('{"symbol": "NVDA", "trades": []}')
    av = "mcp__Alpha_Vantage_MCP_Server__"
    rate = '{"error":{"type":"rate_limit"}}'
    good = '{"Global Quote":{"01. symbol":"SPY","05. price":"1"}}'
    lines = [
        _line("tool_use", id="1", name=av + "GLOBAL_QUOTE", input={"symbol": "SPY"}),
        _line("tool_result", tool_use_id="1", content=[{"type": "text", "text": rate}]),
        _line("tool_use", id="2", name=av + "GLOBAL_QUOTE", input={"symbol": "spy"}),
        _line("tool_result", tool_use_id="2", content=good),
        _line("tool_use", id="3", name=av + "GLOBAL_QUOTE", input={"symbol": "QQQ"}),
        _line("tool_result", tool_use_id="3", content=rate),
        _line("tool_use", id="4", name=av + "CONGRESS_TRADES", input={"symbol": "NVDA"}),
        _line(
            "tool_result",
            tool_use_id="4",
            content=f"Error: result (353,262 characters) exceeds the limit. Output has been saved to {big}.",
        ),
        _line(
            "tool_use",
            id="5",
            name="mcp__Bigdata_com__bigdata_events_calendar",
            input={"filters": {"calendar_type": "economic_calendar", "countries": ["US"]}},
        ),
        _line("tool_result", tool_use_id="5", content='{"events": []}'),
        _line(
            "tool_use",
            id="6",
            name="mcp__Bigdata_com__bigdata_events_calendar",
            input={"filters": {"calendar_type": "corporate_calendar"}},
        ),
        _line("tool_result", tool_use_id="6", content='{"events": ["not macro"]}'),
    ]
    tx = tmp_path / "t.jsonl"
    tx.write_text("\n".join(lines))
    found = ift.collect(tx)
    assert found["quote_SPY.json"] == good
    assert "quote_QQQ.json" not in found  # only an error answer exists
    assert found["congress_NVDA.json"] == big
    assert found["econ_calendar.json"] == '{"events": []}'


def test_daily_bars_map_to_their_own_files_and_spy_keeps_its_name() -> None:
    t = ift.target
    assert t("mcp__x__TIME_SERIES_DAILY", {"symbol": "spy"}) == "spy_daily.json"
    assert t("mcp__x__TIME_SERIES_DAILY", {"symbol": "QQQ"}) == "daily_QQQ.json"


def test_bare_csv_answers_are_wrapped_inline_and_saved(tmp_path: Path, monkeypatch: object) -> None:
    """Since Nov 14 answers can arrive as bare CSV, inline or saved to a .txt; both keep the {"result": ...} shape."""
    import sys

    csv = "timestamp,open,high,low,close\r\n2026-11-13,1,2,0.5,1.5\r\n"
    saved = tmp_path / "saved.txt"
    saved.write_text(csv, encoding="utf-8", newline="")
    av = "mcp__Alpha_Vantage_MCP_Server__TIME_SERIES_WEEKLY_ADJUSTED"
    lines = [
        _line("tool_use", id="1", name=av, input={"symbol": "PLTR", "datatype": "csv"}),
        _line("tool_result", tool_use_id="1", content=[{"type": "text", "text": csv}]),
        _line("tool_use", id="2", name=av, input={"symbol": "CAT", "datatype": "csv"}),
        _line("tool_result", tool_use_id="2", content=f"Error: result too big. Output has been saved to {saved}."),
    ]
    tx = tmp_path / "t.jsonl"
    tx.write_text("\n".join(lines))
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(sys, "argv", ["x", "--inbox", str(inbox), "--transcript", str(tx)])  # type: ignore[attr-defined]
    assert ift.main() == 0
    for sym in ("PLTR", "CAT"):
        assert json.loads((inbox / f"weekly_{sym}.json").read_text())["result"].splitlines()[1].startswith("2026-11-13")

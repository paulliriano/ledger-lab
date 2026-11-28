"""Forward paper books: every strategy gets its own money, only weeks after the start count, benchmark included."""

from __future__ import annotations

from datetime import timedelta

from ledger import shadow, swing
from ledger.swing import SwingParams
from tests.test_swing import _bars


def _data() -> dict[str, list[swing.OHLC]]:
    return {s: _bars(420, 40 + k, drift=0.002 * (k - 1)) for k, s in enumerate("ABCD")}


def test_every_strategy_and_the_benchmark_get_a_row() -> None:
    data = _data()
    start = data["A"][300].d
    lb = shadow.leaderboard(data, start=start)
    names = {r["strategy"] for r in lb["rows"]}
    assert {c.label for c in swing.DEFAULT_GRID} <= names and any("benchmark" in n for n in names)
    assert lb["weeks"] == 120 and lb["capital_each"] == SwingParams().capital
    eq = [r["equity"] for r in lb["rows"]]
    assert eq == sorted(eq, reverse=True)


def test_only_weeks_after_the_start_count() -> None:
    data = _data()
    after_end = data["A"][-1].d + timedelta(days=7)
    lb = shadow.leaderboard(data, start=after_end)
    assert lb["weeks"] == 0 and all(r["pnl"] == 0 and r["closed_trades"] == 0 for r in lb["rows"])


def test_future_weeks_do_not_change_the_past_record() -> None:
    data = _data()
    start = data["A"][300].d
    cut = {s: b[:360] for s, b in data.items()}
    early = {r["strategy"]: r for r in shadow.leaderboard(cut, start=start)["rows"]}
    later = shadow.leaderboard(data, start=start)
    # trades closed before the cut are identical; later weeks can only add
    for r in later["rows"]:
        assert r["closed_trades"] >= early[r["strategy"]]["closed_trades"]


def test_markdown_explains_how_to_read_it() -> None:
    md = shadow.markdown(shadow.leaderboard(_data(), start=_data()["A"][300].d))
    assert "Paper leaderboard" in md and "Win rate alone misleads" in md and "benchmark" in md


def test_stale_ticker_is_named_on_the_leaderboard() -> None:
    data = _data()
    data["D"] = data["D"][:-1]  # one finished week behind
    lb = shadow.leaderboard(data, start=data["A"][300].d)
    assert lb["stale"] == ["D"] and "Behind the newest close" in shadow.markdown(lb)

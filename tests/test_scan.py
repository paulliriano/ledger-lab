"""Ticker scan: one rule for the whole universe, per-ticker fit in both windows, live-sized setups, no setups if the
universe rule fails its holdout."""

from __future__ import annotations

from datetime import date, timedelta

from ledger import scan
from ledger.swing import OHLC, SwingParams
from tests.test_swing import _bars


def _universe(n: int = 8, bars: int = 420) -> dict[str, list[OHLC]]:
    return {f"T{i}": _bars(bars, seed=10 + i, drift=0.001 + 0.0005 * (i % 3)) for i in range(n)}


def test_scan_shape_and_one_rule_for_everyone() -> None:
    res = scan.scan(_universe())
    assert res["tickers_tested"] == 8 and res["rule"] in {c.label for c in scan.DEFAULT_GRID}
    assert set(res["per_ticker"]) == {f"T{i}" for i in range(8)}
    assert res["fits_expected_by_luck_alone"] == 2.0
    for r in res["per_ticker"].values():
        assert r["fit"] == (r["in_sample"]["beat"] and r["holdout"]["beat"])
    assert set(res["setups"]) <= set(res["fits"])
    if res["rule_verdict"] != "PAPER_CANDIDATE":
        assert res["setups"] == {} and "FAILED" in res["warning"]


def test_short_history_is_skipped_not_guessed() -> None:
    u = _universe(4)
    u["NEW"] = _bars(100, seed=99)
    res = scan.scan(u)
    assert res["tickers_skipped_short_history"] == ["NEW"] and "NEW" not in res["per_ticker"]


def test_new_setup_is_sized_with_live_limits() -> None:
    # a clean breakout on the last bar: flat for a year, then a jump above the 20-week high
    d, bars = date(2018, 1, 5), []
    for i in range(300):
        px = 50 + (i % 4) * 0.5
        bars.append(OHLC(d, px, px + 1, px - 1, px))
        d += timedelta(days=7)
    bars.append(OHLC(d, 52, 60, 52, 59))
    out = scan._setup("X", bars, scan._by_label("breakout(n_entry=20,n_exit=10)"), SwingParams())
    assert out["state"] == "NEW_SETUP"
    assert out["usd"] <= 50.0 + 1e-9 and out["risk_usd"] <= 5.0 + 1e-6 and out["stop"] < out["ref_price"]
    assert out["limit_hint"] == round(59 * 1.02, 2)


def test_markdown_renders_with_and_without_setups() -> None:
    res = scan.scan(_universe())
    md = scan.setups_markdown(res)
    assert "Ticker scan" in md and "not advice" in md
    res["setups"] = {}
    assert "None this week." in scan.setups_markdown(res)


def test_monte_carlo_is_honest_about_spread_and_sample_size() -> None:
    assert "too few" in scan.monte_carlo([1.0, -1.0], 5.0)["note"]
    always_win = scan.monte_carlo([1.0] * 10, 5.0, n_trades=20)
    assert always_win["chance_of_losing_money"] == 0 and always_win["median_usd"] == 100.0
    mixed = scan.monte_carlo([2.0, -1.0, -1.0, 0.5, -1.0, 3.0], 5.0, n_trades=20)
    assert 0 < mixed["chance_of_losing_money"] < 1
    assert mixed["bad_case_usd_5pct"] <= mixed["median_usd"] <= mixed["good_case_usd_95pct"]
    assert mixed["deep_drawdown_usd_5pct"] <= 0
    assert "Monte Carlo" in scan.setups_markdown(scan.scan(_universe()))


def test_setup_says_whether_a_resting_stop_is_possible() -> None:
    d, bars = date(2018, 1, 5), []
    for i in range(300):
        px = 50 + (i % 4) * 0.5
        bars.append(OHLC(d, px, px + 1, px - 1, px))
        d += timedelta(days=7)
    bars.append(OHLC(d, 52, 60, 52, 59))
    cand = scan._by_label("breakout(n_entry=20,n_exit=10)")
    out = scan._setup("X", bars, cand, SwingParams())
    assert out["shares"] < 1 and not out["resting_stop"] and "Fractional only" in out["note"]
    cheap = [OHLC(b.d, b.o / 10, b.h / 10, b.l / 10, b.c / 10) for b in bars]  # $5.90 stock: whole shares fit
    out2 = scan._setup("Y", cheap, cand, SwingParams())
    assert out2["resting_stop"] and "whole share" in out2["note"]


def test_markdown_always_shows_the_caveats() -> None:
    md = scan.setups_markdown(scan.scan(_universe()))
    assert "Survivorship" in md and "Read these before trusting" in md


def test_unfinished_week_is_dropped_and_flagged_stale() -> None:
    data = {s: _bars(400, 40 + k, drift=0.003) for k, s in enumerate("ABCD")}
    last = data["A"][-1]
    # D was pulled mid-week: its last bar is two days before everyone else's newest close
    data["D"] = data["D"][:-1] + [OHLC(last.d - timedelta(days=2), last.o, last.h, last.l, last.c)]
    trimmed, stale = scan.trim_partial_weeks(data)
    assert stale == ["D"] and len(trimmed["D"]) == len(data["D"]) - 1 and trimmed["A"] == data["A"]
    res = scan.scan(data, SwingParams())
    assert res["stale"] == ["D"] and "D" not in res["setups"] and res["as_of"] == last.d.isoformat()
    assert "STALE" in scan.setups_markdown(res)


def test_current_list_says_so() -> None:
    data = {s: _bars(400, 40 + k, drift=0.003) for k, s in enumerate("ABC")}
    res = scan.scan(data, SwingParams())
    assert res["stale"] == [] and "Every ticker is current" in scan.setups_markdown(res)

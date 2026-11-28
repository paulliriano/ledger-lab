"""Swing lab: look-ahead safety, volatility sizing, stop and gap fills, costs, validation plumbing."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from ledger import swing
from ledger.swing import OHLC, SwingParams


def _bars(n: int = 400, seed: int = 1, drift: float = 0.002, vol: float = 0.03, start: float = 100.0) -> list[OHLC]:
    rng = random.Random(seed)
    out, c, d = [], start, date(2015, 1, 2)
    for _ in range(n):
        o = c * (1 + rng.gauss(0, vol / 4))
        c = o * (1 + rng.gauss(drift, vol))
        h, lo = max(o, c) * (1 + abs(rng.gauss(0, vol / 3))), min(o, c) * (1 - abs(rng.gauss(0, vol / 3)))
        out.append(OHLC(d, o, h, lo, c))
        d += timedelta(days=7)
    return out


def test_parse_av_adjusted_csv_applies_the_adjustment_to_all_prices() -> None:
    text = (
        "timestamp,open,high,low,close,adjusted close,volume,dividend amount\r\n"
        "2026-10-23,100,110,90,100,50,1,0\r\n2026-10-16,80,90,70,80,40,1,0\r\n"
    )
    bars = swing.parse_av_adjusted_csv(text)
    assert [b.d for b in bars] == [date(2026, 10, 16), date(2026, 10, 23)]
    assert bars[1] == OHLC(date(2026, 10, 23), 50.0, 55.0, 45.0, 50.0)


def test_indicators_by_hand() -> None:
    assert swing.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    r = swing.rsi([1, 2, 3, 2, 3], 2)
    assert r[:2] == [None, None] and r[2] == 100.0 and math.isclose(r[3] or 0, 50.0)


def test_volatility_sizing_gives_calmer_stocks_bigger_positions() -> None:
    p = SwingParams(risk_per_trade_usd=5, stop_atr=2, max_position_usd=1000)
    calm = swing.position_size(100, 1.0, 1000, p)  # risk 5 / (2*1) = 2.5 shares
    wild = swing.position_size(100, 5.0, 1000, p)  # 0.5 shares
    assert math.isclose(calm, 2.5) and math.isclose(wild, 0.5)
    assert math.isclose(swing.position_size(100, 0.1, 1000, SwingParams(max_position_usd=50)), 0.5)  # $50 cap
    assert swing.position_size(100, None, 1000, p) == 0.0


def test_no_look_ahead_future_bars_do_not_change_past_trades() -> None:
    data = {"A": _bars(300, 3)}
    cut = data["A"][200].d
    base = swing.simulate(data, swing.rule_breakout, SwingParams(), end=cut)
    noisy = {"A": data["A"][:201] + [OHLC(b.d, b.o * 3, b.h * 3, b.l * 3, b.c * 3) for b in data["A"][201:]]}
    other = swing.simulate(noisy, swing.rule_breakout, SwingParams(), end=cut)
    assert [(t.entry_d, t.exit_d, round(t.pnl, 9)) for t in base.trades] == [
        (t.entry_d, t.exit_d, round(t.pnl, 9)) for t in other.trades
    ]
    assert base.equity == other.equity


def test_entries_fill_at_next_open_and_gaps_fill_at_the_open_not_the_stop() -> None:
    d0 = date(2020, 1, 3)
    flat = [OHLC(d0 + timedelta(days=7 * i), 100, 101, 99, 100) for i in range(20)]
    bars = flat + [
        OHLC(d0 + timedelta(days=140), 100, 101, 99, 100),
        OHLC(d0 + timedelta(days=147), 100, 101, 99, 100),
        OHLC(d0 + timedelta(days=154), 80, 81, 79, 80),  # gap down far through any 2-ATR stop
        OHLC(d0 + timedelta(days=161), 80, 81, 79, 80),
    ]
    p = SwingParams(cost_bps=0.0, trail=False, risk_per_trade_usd=5)
    r = swing.simulate({"A": bars}, swing.rule_buy_hold, p)
    t = r.trades[0]
    # no ATR yet for the first 14 bars, so no size; first fill is the open after ATR exists (decided a close earlier)
    assert t.entry_d == bars[14].d and t.entry_px == bars[14].o
    assert t.stop == 100 - 2 * 2.0 and math.isclose(t.qty, 0.5)  # ATR 2, $50 cap
    assert t.reason == "stop" and t.exit_px == 80  # gap: filled at the open, worse than the stop
    assert t.r_multiple < -1  # a gap loses more than the planned 1R


def test_costs_reduce_results() -> None:
    data = {"A": _bars(300, 5)}
    cheap = swing.simulate(data, swing.rule_breakout, SwingParams(cost_bps=0)).equity[-1]
    dear = swing.simulate(data, swing.rule_breakout, SwingParams(cost_bps=50)).equity[-1]
    assert dear < cheap


def test_portfolio_never_spends_more_than_it_has() -> None:
    data = {s: _bars(300, i) for i, s in enumerate("ABCDEFG")}
    r = swing.simulate(data, swing.rule_buy_hold, SwingParams(risk_per_trade_usd=1e9, max_position_usd=1e9))
    assert all(x <= 1.0 + 1e-9 for x in r.exposure)
    assert min(r.equity) > 0


def test_study_reports_holdout_benchmark_and_multiple_testing() -> None:
    data = {s: _bars(420, i, drift=0.001) for i, s in enumerate("ABC")}
    out = swing.study(data, SwingParams())
    assert out["candidates_tried"] == len(swing.DEFAULT_GRID)
    assert out["verdict"] in ("PAPER_CANDIDATE", "REJECTED")
    assert set(out["holdout"]) == {"picked", "buy_hold"}
    assert out["holdout"]["picked"]["start"] >= out["split"]


def test_profit_target_bracket() -> None:
    d0 = date(2020, 1, 3)
    bars = [OHLC(d0 + timedelta(days=7 * i), 100, 101, 99, 100) for i in range(20)]
    bars += [OHLC(d0 + timedelta(days=140), 100, 105, 99, 104), OHLC(d0 + timedelta(days=147), 104, 106, 103, 105)]
    p = SwingParams(cost_bps=0.0, trail=False, target_r=1.0)  # ATR 2 -> stop 96, target 104
    r = swing.simulate({"A": bars}, swing.rule_buy_hold, p)
    t = r.trades[0]
    assert t.reason == "target" and t.exit_px == 104 and math.isclose(t.r_multiple, 1.0)


def test_high52_enters_near_the_yearly_high_in_an_uptrend_and_exits_below_trend() -> None:
    d, bars = date(2018, 1, 5), []
    for i in range(80):  # steady uptrend: always near the high, above the average
        px = 50 + i * 0.5
        bars.append(OHLC(d, px, px + 0.5, px - 0.5, px))
        d += timedelta(days=7)
    rule = swing.rule_high52()
    assert rule(bars, False) == "enter"
    crash = bars + [OHLC(d, 60.0, 60.5, 50.0, 50.0)]  # closes well below the 30-week average
    assert rule(crash, True) == "exit" and rule(crash, False) == "hold"


def test_rotation_holds_the_strongest_and_never_peeks_ahead() -> None:
    strong, weak = _bars(300, 21, drift=0.006), _bars(300, 22, drift=-0.002)
    data = {"S": strong, "W": weak, "M": _bars(300, 23, drift=0.001)}
    rot = swing.rule_rotation(lookback=26, top=1, trend=30, keep=2)
    rules = rot.bind(data)
    entries_s = sum(rules["S"](strong[: i + 1], False) == "enter" for i in range(40, 300))
    entries_w = sum(rules["W"](weak[: i + 1], False) == "enter" for i in range(40, 300))
    assert entries_s > entries_w
    # changing W's FUTURE prices must not change S's past decisions
    cut = 200
    future = {**data, "W": weak[: cut + 1] + [OHLC(b.d, b.o * 9, b.h * 9, b.l * 9, b.c * 9) for b in weak[cut + 1 :]]}
    a, b = swing.rule_rotation(26, 1, 30, 2).bind(data), swing.rule_rotation(26, 1, 30, 2).bind(future)
    assert [a["S"](strong[: i + 1], False) for i in range(40, cut)] == [
        b["S"](strong[: i + 1], False) for i in range(40, cut)
    ]


def test_cross_sectional_candidates_run_in_simulate_and_study() -> None:
    data = {s: _bars(420, 30 + k, drift=0.001 * k) for k, s in enumerate("ABCDE")}
    cand = swing.Candidate("rotation", (("lookback", 26), ("top", 2), ("trend", 30), ("keep", 4)))
    assert cand.cross_sectional and swing.simulate(data, cand.factory(), SwingParams()).equity
    one = swing.simulate({"A": data["A"]}, cand.factory_for("A", data), SwingParams())
    assert one.equity
    assert swing.study(data, SwingParams())["candidates_tried"] == len(swing.DEFAULT_GRID)

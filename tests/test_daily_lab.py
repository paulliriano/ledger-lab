"""Daily lab: indicators are right, decisions never see the future, costs and fills are applied."""

from __future__ import annotations

from datetime import date, timedelta

from ledger import daily_lab as dl


def _days(closes: list[float]) -> list[dl.Day]:
    d0 = date(2020, 1, 1)
    return [dl.Day(d0 + timedelta(days=i), c, c * 1.01, c * 0.99, c) for i, c in enumerate(closes)]


def test_rsi2_matches_a_hand_computed_value() -> None:
    r = dl.rsi_wilder([10, 11, 10, 9], 2)
    # gains [1,0,0], losses [0,1,1]; seed avg (1+0)/2=0.5,(0+1)/2=0.5 -> 50; then ag=.25, al=.75 -> 25
    assert r[2] == 50.0 and abs((r[3] or 0) - 25.0) < 1e-9


def test_signals_do_not_change_when_the_future_changes() -> None:
    import random

    rng = random.Random(3)
    closes = [100.0]
    for _ in range(400):
        closes.append(closes[-1] * (1 + rng.gauss(0.0005, 0.012)))
    a = _days(closes)
    b = a[:300] + [dl.Day(x.d, x.o * 2, x.h * 2, x.l * 2, x.c * 2) for x in a[300:]]  # a very different future
    for name in ("rsi2", "ibs", "double7", "tom"):
        fa, fb = dl.RULES[name](a), dl.RULES[name](b)
        held = False
        for i in range(299):
            assert fa(i, held) == fb(i, held), (name, i)
            held = not held if fa(i, held) in ("enter", "exit") else held


def test_buy_and_hold_return_equals_price_change_minus_one_cost() -> None:
    bars = _days([100 + i for i in range(60)])
    m = dl.backtest(bars, dl.rule_buy_hold(bars), fill="close", cost_bp=10)
    years = (bars[-1].d - bars[0].d).days / 365.25
    expected = (159 / 100 * (1 - 0.001)) ** (1 / years) - 1
    assert abs((m["cagr"] or 0) - expected) < 1e-3 and m["exposure"] == round(1.0 - 1 / 60, 3)


def test_next_open_fill_is_used_when_asked() -> None:
    bars = [dl.Day(date(2020, 1, 1) + timedelta(days=i), 100.0, 101.0, 99.0, 100.0) for i in range(40)]
    bars[10] = dl.Day(bars[10].d, 100.0, 101.0, 99.0, 99.1)  # weak close: IBS 0.05 -> enter
    bars[11] = dl.Day(bars[11].d, 90.0, 102.0, 89.0, 101.5)  # fills at the 90 open, closes above yesterday's high
    m_open = dl.backtest(bars, dl.rule_ibs(bars), fill="open", cost_bp=0)
    m_close = dl.backtest(bars, dl.rule_ibs(bars), fill="close", cost_bp=0)
    assert m_open["trades"] >= 1 and m_close["trades"] >= 1 and m_open["avg_trade"] != m_close["avg_trade"]


def test_splice_keeps_history_before_the_new_bars_only() -> None:
    hist = _days([1.0, 2.0, 3.0, 4.0])
    recent = [dl.Day(hist[2].d, 30, 31, 29, 30), dl.Day(hist[3].d, 40, 41, 39, 40)]
    out = dl.splice(hist, recent)
    assert [b.c for b in out] == [1.0, 2.0, 30, 40]


def test_forward_book_from_one_close_queues_the_order_for_the_next_open() -> None:
    bars = _days([100.0] * 5)
    r = dl.run(bars, dl.rule_buy_hold(bars), "open", 5, bars[-1].d, None, min_days=1)
    assert r is not None and r.held_at_end is False and dl.rule_buy_hold(bars)(len(bars) - 1, False) == "enter"


def test_trend200_is_in_above_the_average_and_out_below() -> None:
    bars = _days([100.0] * 200 + [110.0, 90.0])
    f = dl.rule_trend200(bars)
    assert f(200, False) == "enter" and f(201, True) == "exit"


def test_month_end_on_the_newest_bar_uses_the_next_weekday() -> None:
    d = date(2026, 10, 30)  # a Friday; next weekday is Mon Nov 2
    bars = [
        dl.Day(d - timedelta(days=k), 1, 1, 1, 1) for k in range(10, -1, -1) if (d - timedelta(days=k)).weekday() < 5
    ]
    assert dl.rule_tom(bars)(len(bars) - 1, False) == "enter"


def test_trend40w_only_decides_at_the_week_end() -> None:
    d0 = date(2024, 1, 1)  # a Monday
    days = [d0 + timedelta(days=k) for k in range(7 * 45) if (d0 + timedelta(days=k)).weekday() < 5]
    bars = [dl.Day(d, 100, 101, 99, 100) for d in days[:-5]] + [dl.Day(d, 120, 121, 119, 120) for d in days[-5:]]
    f = dl.rule_trend40w(bars)
    assert f(len(bars) - 2, False) == "hold"  # Thursday: no decision
    assert f(len(bars) - 1, False) == "enter"  # Friday close above the 40-week average

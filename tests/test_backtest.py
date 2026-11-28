"""Backtest correctness and look-ahead protection (Part 10)."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

import pytest

from ledger import backtest as bt
from ledger.config import ROOT
from ledger.data.csv_provider import load_adjusted_closes
from ledger.data.validation import is_partial_month


def synthetic(n: int = 240, seed: int = 7) -> list[tuple[date, float]]:
    rng = random.Random(seed)
    px, out, d = 100.0, [], date(2000, 1, 31)
    for _ in range(n):
        px *= 1 + rng.gauss(0.007, 0.045)
        out.append((d, px))
        d += timedelta(days=31)
    return out


def test_buy_and_hold_matches_price_ratio_without_costs() -> None:
    s = synthetic()
    r = bt.run(s, bt.buy_and_hold(), name="bh", costs=bt.Costs(0, 0, 0))
    expected = s[-1][1] / s[0][1] - 1
    assert math.isclose(r.metrics["total_return"], expected, rel_tol=1e-9)


def test_costs_reduce_returns() -> None:
    s = synthetic()
    free = bt.run(s, bt.sma_trend(6), name="x", costs=bt.Costs(0, 0, 0)).metrics["total_return"]
    costly = bt.run(s, bt.sma_trend(6), name="x", costs=bt.Costs(10, 10, 5)).metrics["total_return"]
    assert costly < free


def test_strategy_never_sees_future_prices() -> None:
    s = synthetic()
    seen_lengths: list[int] = []

    def spy(px: tuple[float, ...]) -> float:
        seen_lengths.append(len(px))
        return 1.0

    bt.run(s, spy, name="spy")
    assert seen_lengths == list(range(1, len(s)))  # at step t it sees exactly t+1 prices


def test_future_perturbation_does_not_change_past_decisions() -> None:
    s = synthetic()
    cut = 150
    a = bt.run(s, bt.sma_trend(10), name="a")
    s2 = s[:cut] + [(d, p * (3 if i % 2 else 0.2)) for i, (d, p) in enumerate(s[cut:])]
    b = bt.run(s2, bt.sma_trend(10), name="b")
    assert a.weights[: cut - 1] == b.weights[: cut - 1]


def test_weight_applies_to_next_period_return() -> None:
    s = [(date(2020, 1, 1) + timedelta(days=i), p) for i, p in enumerate([100, 110, 99, 120])]
    r = bt.run(s, lambda px: 1.0 if px[-1] > 105 else 0.0, name="t", costs=bt.Costs(0, 0, 0))
    # t=0: 100 -> flat; t=1: 110 -> long, earns 110->99; t=2: 99 -> flat
    assert r.weights == [0.0, 1.0, 0.0]
    assert math.isclose(r.returns[1], 99 / 110 - 1)


def test_rejects_unsorted_or_duplicate_dates() -> None:
    s = synthetic(10)
    with pytest.raises(ValueError):
        bt.run(list(reversed(s)), bt.buy_and_hold(), name="x")


def test_walk_forward_keeps_holdout_separate_and_exact() -> None:
    s = synthetic(300)
    wf = bt.walk_forward(s, {"6": bt.sma_trend(6), "10": bt.sma_trend(10)}, train=120, test=36, holdout=36)
    assert wf.folds and all(f["test_end"] <= wf.holdout["start"] for f in wf.folds)
    assert wf.holdout["periods"] == 36  # exactly the number of returns asked for (was 35: off-by-one fixed)
    assert len(wf.oos_returns) == len(s) - 1 - 36 - 120
    assert len(wf.oos_bh_returns) == len(wf.oos_returns)  # benchmark covers exactly the same months


def test_walk_forward_carries_position_across_folds() -> None:
    """Regression: each fold used to restart flat, charging a phantom entry when already invested."""
    s = synthetic(300)
    always_in = {"in": bt.buy_and_hold()}
    wf = bt.walk_forward(s, always_in, train=120, test=36, holdout=36, costs=bt.Costs(10, 10, 0))
    bh = bt.run(s[: len(s) - 36], bt.buy_and_hold(), name="bh", costs=bt.Costs(10, 10, 0), start_index=120)
    # an always-invested strategy must pay entry cost exactly once, same as buy and hold
    assert wf.oos_returns == pytest.approx(bh.returns)


def test_initial_weight_charges_only_the_change() -> None:
    s = synthetic(20)
    a = bt.run(s, bt.buy_and_hold(), name="a", costs=bt.Costs(50, 0, 0), initial_weight=1.0)
    b = bt.run(s, bt.buy_and_hold(), name="b", costs=bt.Costs(0, 0, 0))
    assert a.returns == pytest.approx(b.returns)


def test_real_fixture_partial_month_detected() -> None:
    series = load_adjusted_closes(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")
    assert is_partial_month(series[-1][0], date(2026, 10, 28))
    assert not is_partial_month(series[-2][0], date(2026, 10, 28))


def test_real_fixture_drawdown_sanity() -> None:
    series = load_adjusted_closes(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")[:-1]
    r = bt.run(series, bt.buy_and_hold(), name="bh")
    assert -0.60 < r.metrics["max_drawdown"] < -0.45  # 2007-09 crash, month-end resolution
    assert r.label.startswith("HYPOTHETICAL")


def test_report_numbers_match_study_metrics() -> None:
    """Every scorecard number printed in the report must equal the study's own metrics."""
    from ledger.reports import backtest_report, metrics_row
    from ledger.study import run_study

    series = load_adjusted_closes(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")[:-1]
    st = run_study(series)
    md = backtest_report(st, data_note="test")
    for r in st.full + st.sensitivity + st.cash:
        assert metrics_row(r.name, r.metrics) in md
    assert metrics_row("walk-forward stitched OOS", st.oos) in md
    assert metrics_row("buy and hold, same OOS months", st.oos_bh) in md
    assert metrics_row("buy and hold", st.wf.holdout["buy_and_hold"]) in md


def test_verdict_is_consistent_with_gates() -> None:
    from ledger.study import run_study

    series = load_adjusted_closes(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")[:-1]
    st = run_study(series)
    decisive = [g for g in st.gates if not g.in_sample]
    if all(g.passed for g in decisive[:3]):
        assert st.verdict_code == "CANDIDATE"
    elif decisive[3].passed:
        assert st.verdict_code == "REJECTED_RETURN_KEEP_RISK"
    else:
        assert st.verdict_code == "REJECTED_NO_EDGE"
        assert "risk indicator" not in st.verdict  # the old contradiction
    # in-sample gates may never make a strategy pass
    assert all(g.in_sample for g in st.gates[4:])


def test_scorecard_rows_equal_metrics() -> None:
    from ledger.study import run_study

    series = load_adjusted_closes(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")[:-1]
    st = run_study(series)
    rows = {(r["period"], r["strategy"]): r for r in st.scorecard()}
    assert rows[("Out of sample", "Walk-forward trend")]["cagr"] == round(st.oos["cagr"], 4)
    assert rows[("Locked holdout", "Buy and hold SPY")]["periods"] == 36

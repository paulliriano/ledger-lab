"""Reproducible, look-ahead-safe backtesting for long/flat strategies.

How look-ahead is prevented BY DESIGN:
  * a strategy only ever receives ``prices[: t + 1]`` (a tuple slice), so it cannot read the future;
  * the weight decided at the close of period t earns the return from t to t+1, never t-1 to t;
  * partially finished bars (e.g. the current month) are dropped before anything runs;
  * a test perturbs future prices and checks that past decisions do not change.

Costs: every change in weight pays (half spread + slippage) on the traded fraction, plus a
per-trade commission expressed in bps. Results are HYPOTHETICAL and labelled as such.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

Series = Sequence[tuple[date, float]]
Strategy = Callable[[tuple[float, ...]], float]  # past prices (inclusive of today) -> target weight 0..1


# ---------------- strategies (simple on purpose: baselines first) ----------------
def buy_and_hold() -> Strategy:
    return lambda px: 1.0


def sma_trend(n: int) -> Strategy:
    """In the market when price is above its n-period simple moving average, else in cash."""

    def f(px: tuple[float, ...]) -> float:
        if len(px) < n:
            return 0.0
        return 1.0 if px[-1] > sum(px[-n:]) / n else 0.0

    return f


def abs_momentum(n: int) -> Strategy:
    """In the market when the n-period return is positive (time-series momentum), else cash."""

    def f(px: tuple[float, ...]) -> float:
        if len(px) <= n:
            return 0.0
        return 1.0 if px[-1] / px[-1 - n] - 1 > 0 else 0.0

    return f


# ---------------- engine ----------------
@dataclass(frozen=True)
class Costs:
    half_spread_bps: float = 1.0  # SPY is one of the most liquid instruments on earth
    slippage_bps: float = 2.0
    commission_bps: float = 0.0

    @property
    def per_unit_turnover(self) -> float:
        return (self.half_spread_bps + self.slippage_bps + self.commission_bps) / 10_000


@dataclass
class Result:
    name: str
    dates: list[date]
    returns: list[float]  # net period returns, aligned with dates[1:]
    weights: list[float]  # weight held during each period
    periods_per_year: int
    costs: Costs
    metrics: dict[str, float] = field(default_factory=dict)
    label: str = "HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS"


def run(
    prices: Series,
    strategy: Strategy,
    *,
    name: str,
    periods_per_year: int = 12,
    costs: Costs | None = None,
    cash_rate_annual: float = 0.0,
    start_index: int = 0,
    initial_weight: float = 0.0,
) -> Result:
    """Simulate from ``start_index``. ``initial_weight`` is the position already held coming in
    (used by walk-forward so a fold boundary does not invent an entry or skip an exit)."""
    costs = costs or Costs()
    if len(prices) < 3:
        raise ValueError("need at least 3 prices")
    if any(prices[i][0] >= prices[i + 1][0] for i in range(len(prices) - 1)):
        raise ValueError("prices must be strictly ascending by date")
    px = tuple(p for _, p in prices)
    cash_per = (1 + cash_rate_annual) ** (1 / periods_per_year) - 1
    rets: list[float] = []
    weights: list[float] = []
    prev_w = min(max(float(initial_weight), 0.0), 1.0)
    for t in range(start_index, len(px) - 1):
        w = min(max(float(strategy(px[: t + 1])), 0.0), 1.0)  # long/flat only: clamp
        trade_cost = abs(w - prev_w) * costs.per_unit_turnover
        asset_r = px[t + 1] / px[t] - 1
        rets.append(w * asset_r + (1 - w) * cash_per - trade_cost)
        weights.append(w)
        prev_w = w
    dates = [d for d, _ in prices[start_index:]]
    res = Result(name, dates, rets, weights, periods_per_year, costs)
    res.metrics = metrics(rets, weights, periods_per_year)
    return res


# ---------------- metrics ----------------
def equity_curve(rets: Sequence[float]) -> list[float]:
    eq, out = 1.0, [1.0]
    for r in rets:
        eq *= 1 + r
        out.append(eq)
    return out


def max_drawdown(rets: Sequence[float]) -> float:
    peak, mdd = 1.0, 0.0
    for v in equity_curve(rets):
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return mdd


def trades_and_wins(rets: Sequence[float], weights: Sequence[float]) -> tuple[int, float]:
    trades, wins, cur, in_trade = 0, 0, 1.0, False
    for r, w in zip(rets, weights, strict=True):
        if w > 0 and not in_trade:
            in_trade, cur, trades = True, 1.0, trades + 1
        if in_trade:
            cur *= 1 + r
        if w == 0 and in_trade:
            in_trade = False
            wins += cur > 1
    if in_trade:
        wins += cur > 1
    return trades, (wins / trades if trades else float("nan"))


def metrics(rets: Sequence[float], weights: Sequence[float], ppy: int) -> dict[str, float]:
    n = len(rets)
    total = equity_curve(rets)[-1] - 1
    years = n / ppy
    cagr = (1 + total) ** (1 / years) - 1 if years > 0 and total > -1 else float("nan")
    vol = statistics.stdev(rets) * math.sqrt(ppy) if n > 1 else float("nan")
    mean = statistics.fmean(rets)
    downside = [min(r, 0.0) for r in rets]
    dvol = math.sqrt(sum(x * x for x in downside) / n) * math.sqrt(ppy) if n else float("nan")
    mdd = max_drawdown(rets)
    trades, win = trades_and_wins(rets, weights)
    turnover = sum(abs(weights[i] - (weights[i - 1] if i else 0.0)) for i in range(n)) / years if years else 0.0
    return {
        "periods": float(n),
        "years": years,
        "total_return": total,
        "cagr": cagr,
        "vol": vol,
        "sharpe_rf0": (mean * ppy) / vol if vol and vol > 0 else float("nan"),
        "sortino_rf0": (mean * ppy) / dvol if dvol and dvol > 0 else float("nan"),
        "max_drawdown": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else float("nan"),
        "exposure": sum(1 for w in weights if w > 0) / n if n else 0.0,
        "turnover_per_year": turnover,
        "trades": float(trades),
        "win_rate": win,
    }


# ---------------- walk-forward with a locked holdout ----------------
@dataclass
class WalkForward:
    oos_returns: list[float]
    oos_weights: list[float]
    oos_bh_returns: list[float]  # buy-and-hold over exactly the same out-of-sample periods
    oos_bh_weights: list[float]
    folds: list[dict[str, Any]]
    holdout: dict[str, Any]
    oos_start: str = ""
    oos_end: str = ""


def walk_forward(
    prices: Series,
    grid: dict[str, Strategy],
    *,
    train: int = 120,
    test: int = 36,
    holdout: int = 36,
    ppy: int = 12,
    costs: Costs | None = None,
    warmup: int = 14,
    select_by: str = "sharpe_rf0",
) -> WalkForward:
    """Pick the best grid member on each training window, trade it on the next unseen window.

    * ``holdout`` is a count of RETURN periods at the end that are never used for selection;
      they are scored once with the parameter chosen on everything before them.
    * The position carries across fold boundaries (``initial_weight``), so switching folds never
      charges a phantom entry cost or skips a real exit cost (bug fixed 2026-10-28).
    * Training windows start after ``warmup`` periods so long look-backs are not penalised for
      having no history yet.
    """
    costs = costs or Costs()
    n = len(prices)
    pre_end = n - 1 - holdout  # last price index available before the holdout; holdout = returns after it
    if pre_end <= train:
        raise ValueError("not enough history for train + holdout")
    oos_r: list[float] = []
    oos_w: list[float] = []
    folds: list[dict[str, Any]] = []
    carried = 0.0
    start = train
    while start < pre_end:
        end = min(start + test, pre_end)  # last fold may be shorter so every pre-holdout period is tested
        window = prices[: start + 1]
        train_from = max(warmup, start - train)
        best = max(
            grid,
            key=lambda k: _score(
                run(window, grid[k], name=k, periods_per_year=ppy, costs=costs, start_index=train_from).metrics[
                    select_by
                ]
            ),
        )
        seg = run(
            prices[: end + 1],
            grid[best],
            name=best,
            periods_per_year=ppy,
            costs=costs,
            start_index=start,
            initial_weight=carried,
        )
        oos_r += seg.returns
        oos_w += seg.weights
        carried = seg.weights[-1] if seg.weights else carried
        folds.append(
            {
                "train_end": prices[start][0].isoformat(),
                "test_end": prices[end][0].isoformat(),
                "chosen": best,
                "oos_sharpe": round(seg.metrics["sharpe_rf0"], 3),
                "oos_cagr": round(seg.metrics["cagr"], 4),
                "periods": len(seg.returns),
            }
        )
        start = end
    bh_oos = run(
        prices[: pre_end + 1], buy_and_hold(), name="buy_and_hold", periods_per_year=ppy, costs=costs, start_index=train
    )
    final_pick = max(
        grid,
        key=lambda k: _score(
            run(prices[: pre_end + 1], grid[k], name=k, periods_per_year=ppy, costs=costs, start_index=warmup).metrics[
                select_by
            ]
        ),
    )
    hold = run(prices, grid[final_pick], name=final_pick, periods_per_year=ppy, costs=costs, start_index=pre_end)
    bh = run(prices, buy_and_hold(), name="buy_and_hold", periods_per_year=ppy, costs=costs, start_index=pre_end)
    return WalkForward(
        oos_r,
        oos_w,
        bh_oos.returns,
        bh_oos.weights,
        folds,
        {
            "start": prices[pre_end][0].isoformat(),
            "end": prices[-1][0].isoformat(),
            "chosen": final_pick,
            "periods": len(hold.returns),
            "strategy": hold.metrics,
            "buy_and_hold": bh.metrics,
        },
        oos_start=prices[train][0].isoformat(),
        oos_end=prices[pre_end][0].isoformat(),
    )


def _score(x: float) -> float:
    return x if not math.isnan(x) else float("-inf")

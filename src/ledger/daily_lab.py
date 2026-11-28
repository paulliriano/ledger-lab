"""Daily mean-reversion lab: famous high-win-rate ETF rules, tested honestly.

These rules are popular because they win often (60-80% of trades). Winning often is not the same as making money,
so every rule is judged by risk-adjusted return (Sharpe), drawdown and profit factor against simply holding, in
separate eras: before the rule was published and after it. A rule that only worked before its book came out was
probably a lucky fit.

Rules (all long-only, one ETF at a time, signal at a daily close using data up to that close only):
- ``rsi2``: Connors RSI(2) (Short Term Trading Strategies That Work, 2008). Buy when close > 200-day average and the
  2-day RSI < 10; sell when close > 5-day average.
- ``ibs``: internal bar strength. Buy when (close - low) / (high - low) < 0.2; sell when close > yesterday's high.
- ``double7``: Connors Double 7s. Buy when close > 200-day average and close is the lowest of 7 days; sell when close
  is the highest of 7 days.
- ``tom``: turn of the month. Own from the last trading day's close to the 3rd trading day's close of the new month.

Fills: ``close`` (the signal day's close, what the books assume) or ``open`` (the next day's open, what an assisted
trader who approves each order can realistically get). Costs per side in basis points. HYPOTHETICAL; not advice.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


@dataclass(frozen=True)
class Day:
    d: date
    o: float
    h: float
    l: float  # noqa: E741 - standard bar field name
    c: float


def load_csv(path: Path, adjusted: bool = True) -> list[Day]:
    """Yahoo-style CSV with Adj Close. adjusted=True scales every price by adj/close (dividends and splits in);
    adjusted=False keeps raw prices, to splice with Alpha Vantage's raw daily bars."""
    out = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c = float(r["Close"])
            k = float(r["Adj Close"]) / c if adjusted and c else 1.0
            out.append(
                Day(
                    date.fromisoformat(r["Date"]),
                    float(r["Open"]) * k,
                    float(r["High"]) * k,
                    float(r["Low"]) * k,
                    c * k,
                )
            )
    return sorted(out, key=lambda b: b.d)


def load_av_daily(path: Path) -> list[Day]:
    """An Alpha Vantage TIME_SERIES_DAILY csv answer saved by scripts/inbox_from_transcript.py (raw prices)."""
    import json

    text = json.loads(path.read_text(encoding="utf-8"))["result"]
    rows = [r.split(",") for r in text.strip().splitlines()[1:]]
    return sorted(
        (Day(date.fromisoformat(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows),
        key=lambda b: b.d,
    )


def splice(history: Sequence[Day], recent: Sequence[Day]) -> list[Day]:
    """History up to the day before ``recent`` starts, then ``recent``. Both must be raw (unadjusted) prices."""
    if not recent:
        return list(history)
    first = recent[0].d
    return [b for b in history if b.d < first] + list(recent)


def sma(xs: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(xs)
    s = 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi_wilder(xs: Sequence[float], n: int = 2) -> list[float | None]:
    out: list[float | None] = [None] * len(xs)
    if len(xs) <= n:
        return out
    gains = [max(xs[i] - xs[i - 1], 0.0) for i in range(1, len(xs))]
    losses = [max(xs[i - 1] - xs[i], 0.0) for i in range(1, len(xs))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(xs)):
        if i > n:
            ag = (ag * (n - 1) + gains[i - 1]) / n
            al = (al * (n - 1) + losses[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


Signal = Callable[[int, bool], str]  # (index of today's close, in a position?) -> "enter" | "exit" | "hold"


def rule_rsi2(bars: Sequence[Day], lo: float = 10, trend: int = 200, exit_ma: int = 5) -> Signal:
    c = [b.c for b in bars]
    r, t, e = rsi_wilder(c, 2), sma(c, trend), sma(c, exit_ma)

    def f(i: int, held: bool) -> str:
        if held:
            return "exit" if e[i] is not None and c[i] > e[i] else "hold"  # type: ignore[operator]
        ok = t[i] is not None and r[i] is not None and c[i] > t[i] and r[i] < lo  # type: ignore[operator]
        return "enter" if ok else "hold"

    return f


def rule_ibs(bars: Sequence[Day], lo: float = 0.2) -> Signal:
    def f(i: int, held: bool) -> str:
        b = bars[i]
        if held:
            return "exit" if i > 0 and b.c > bars[i - 1].h else "hold"
        rng = b.h - b.l
        return "enter" if rng > 0 and (b.c - b.l) / rng < lo else "hold"

    return f


def rule_double7(bars: Sequence[Day], n: int = 7, trend: int = 200) -> Signal:
    c = [b.c for b in bars]
    t = sma(c, trend)

    def f(i: int, held: bool) -> str:
        if i < n:
            return "hold"
        window = c[i - n + 1 : i + 1]
        if held:
            return "exit" if c[i] >= max(window) else "hold"
        return "enter" if t[i] is not None and c[i] > t[i] and c[i] <= min(window) else "hold"  # type: ignore[operator]

    return f


def rule_tom(bars: Sequence[Day], hold_days: int = 3) -> Signal:
    # trading-day number within the month; month ends are known ahead from the exchange calendar
    nth = [0] * len(bars)
    for i, b in enumerate(bars):
        nth[i] = 1 if i == 0 or b.d.month != bars[i - 1].d.month else nth[i - 1] + 1

    def f(i: int, held: bool) -> str:
        if i + 1 < len(bars):
            last_day = bars[i + 1].d.month != bars[i].d.month
        else:  # newest bar: the next weekday decides (exchange holidays aside)
            nxt = bars[i].d + timedelta(days=3 if bars[i].d.weekday() == 4 else 1)
            last_day = nxt.month != bars[i].d.month
        if held:
            return "exit" if nth[i] == hold_days and not last_day else "hold"
        return "enter" if last_day else "hold"

    return f


def rule_trend200(bars: Sequence[Day], n: int = 200) -> Signal:
    """Own it while the close is above its 200-day average (Siegel 1994, Faber 2007, here on daily closes)."""
    c = [b.c for b in bars]
    t = sma(c, n)

    def f(i: int, held: bool) -> str:
        if t[i] is None:
            return "hold"
        above = c[i] > t[i]  # type: ignore[operator]
        return "enter" if above and not held else "exit" if held and not above else "hold"

    return f


def rule_trend40w(bars: Sequence[Day], n: int = 40) -> Signal:
    """Weekly version of trend200: decide only at each week's last close, against the average of the last ``n``
    weekly closes (40 weeks ~ 200 trading days). Half the trades of the daily rule, so fewer small whipsaw losses."""
    week_end = [
        (i + 1 < len(bars) and bars[i + 1].d.isocalendar()[:2] != bars[i].d.isocalendar()[:2])
        or (i + 1 == len(bars) and bars[i].d.weekday() == 4)
        for i in range(len(bars))
    ]
    closes: list[float] = []
    avg: dict[int, float] = {}
    for i, b in enumerate(bars):
        if week_end[i]:
            closes.append(b.c)
            if len(closes) >= n:
                avg[i] = sum(closes[-n:]) / n

    def f(i: int, held: bool) -> str:
        if i not in avg:
            return "hold"
        if not held and bars[i].c > avg[i]:
            return "enter"
        return "exit" if held and bars[i].c < avg[i] else "hold"

    return f


def rule_buy_hold(bars: Sequence[Day]) -> Signal:
    return lambda i, held: "enter" if not held else "hold"


RULES: dict[str, Callable[[Sequence[Day]], Signal]] = {
    "rsi2": rule_rsi2,
    "ibs": rule_ibs,
    "double7": rule_double7,
    "tom": rule_tom,
    "trend200": rule_trend200,
    "trend40w": rule_trend40w,
    "buy_hold": rule_buy_hold,
}


@dataclass
class Run:
    dates: list[date]  # one per curve point; the first point is the start (equity 1.0)
    curve: list[float]
    trades: list[float]  # closed trades, as returns
    days_in: int
    held_at_end: bool = False


def run(
    bars: Sequence[Day],
    rule: Signal,
    fill: str = "open",
    cost_bp: float = 5.0,
    start: date | None = None,
    end: date | None = None,
    min_days: int = 30,
) -> Run | None:
    """Fully invested while in a trade, cash (0%) otherwise. Decisions only from closes in [start, end]."""
    cost = cost_bp / 10_000
    idx = [i for i, b in enumerate(bars) if (start is None or b.d >= start) and (end is None or b.d <= end)]
    if len(idx) < max(min_days, 1):
        return None
    eq, held, entry_eq = 1.0, False, 1.0
    out = Run([bars[idx[0]].d], [1.0], [], 0)
    pending: str | None = None  # an order decided at yesterday's close that fills at today's open
    for k, i in enumerate(idx):
        b = bars[i]
        prev_c = bars[idx[k - 1]].c if k else b.o
        if pending == "enter":
            held, entry_eq = True, eq
            eq *= (1 - cost) * b.c / b.o
        elif pending == "exit":
            eq *= (b.o / prev_c) * (1 - cost)
            out.trades.append(eq / entry_eq - 1)
            held = False
        elif held:
            eq *= b.c / prev_c
        pending = None
        out.days_in += held
        last = k == len(idx) - 1
        sig = rule(i, held)
        if fill == "close":
            if sig == "enter" and not held and not last:
                held, entry_eq = True, eq
                eq *= 1 - cost
            elif sig == "exit" and held:
                eq *= 1 - cost
                out.trades.append(eq / entry_eq - 1)
                held = False
        elif not last and ((sig == "enter" and not held) or (sig == "exit" and held)):
            pending = sig
        out.dates.append(b.d)
        out.curve.append(eq)
    # an open trade at the end stays marked to market in the curve but is not counted as a closed trade
    out.held_at_end = held
    return out


def metrics(r: Run | None) -> dict[str, float | int | str | None]:
    if r is None or len(r.curve) < 3:
        return {"days": 0 if r is None else len(r.curve) - 1}
    curve, trades = r.curve, r.trades
    days = len(curve) - 1
    rets = [curve[j] / curve[j - 1] - 1 for j in range(1, len(curve))]
    mu = sum(rets) / len(rets)
    sd = math.sqrt(sum((x - mu) ** 2 for x in rets) / max(len(rets) - 1, 1))
    years = (r.dates[-1] - r.dates[0]).days / 365.25
    peak, mdd = 1.0, 0.0
    for x in curve:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    wins = [t for t in trades if t > 0]
    gl = -sum(t for t in trades if t <= 0)
    return {
        "days": days,
        "start": r.dates[0].isoformat(),
        "end": r.dates[-1].isoformat(),
        "cagr": round(curve[-1] ** (1 / years) - 1, 4) if years > 0 else None,
        "sharpe": round(mu / sd * math.sqrt(252), 2) if sd > 0 else None,
        "max_drawdown": round(mdd, 4),
        "exposure": round(r.days_in / days, 3),
        "trades": len(trades),
        "win_rate": round(len(wins) / len(trades), 3) if trades else None,
        "avg_trade": round(sum(trades) / len(trades), 4) if trades else None,
        "profit_factor": round(sum(wins) / gl, 2) if gl > 0 else None,
    }


def backtest(
    bars: Sequence[Day],
    rule: Signal,
    fill: str = "open",
    cost_bp: float = 5.0,
    start: date | None = None,
    end: date | None = None,
) -> dict[str, float | int | str | None]:
    return metrics(run(bars, rule, fill, cost_bp, start, end))


def portfolio(runs: Sequence[Run]) -> Run:
    """Equal money in each slot at the start, no rebalancing: the book is the average of the slot curves.
    Slots must share a trading calendar (same exchange); a missing day keeps the slot's last value."""
    dates = sorted({d for r in runs for d in r.dates})
    curves = []
    for r in runs:
        by_day, last, c = dict(zip(r.dates, r.curve, strict=True)), 1.0, []
        for d in dates:
            last = by_day.get(d, last)
            c.append(last)
        curves.append(c)
    n = len(runs)
    return Run(
        dates,
        [sum(c[j] for c in curves) / n for j in range(len(dates))],
        [t for r in runs for t in r.trades],
        round(sum(r.days_in for r in runs) / n),
    )

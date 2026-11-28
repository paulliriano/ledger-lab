"""Swing-trading research lab: volatility-sized positions, stops, several rule families, honest validation.

Built for Paul's setup: a small cash account (about $200), fractional shares, weekly or daily bars, holding for
days to weeks. Everything here is HYPOTHETICAL research. Nothing places orders.

Mechanics (all look-ahead safe):
  * Signals use bars up to and including bar t (its close). Orders fill at bar t+1's OPEN, plus costs.
  * Stops and targets are checked against bar t+1's low and high. A gap through a stop fills at the open, not the
    stop price: the realistic, worse fill.
  * Position size comes from volatility: shares = risk_usd / (stop_atr x ATR), capped by max_position_usd and cash.
    A wild stock gets a smaller position than a calm one for the same dollar risk.
  * The last bar is never traded on (its next open does not exist yet).
"""

from __future__ import annotations

import csv
import io
import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any


@dataclass(frozen=True)
class OHLC:
    d: date
    o: float
    h: float
    l: float  # noqa: E741 - standard bar field name
    c: float


# ---------------- data ----------------
def parse_av_adjusted_csv(text: str) -> list[OHLC]:
    """Alpha Vantage TIME_SERIES_WEEKLY_ADJUSTED / MONTHLY_ADJUSTED CSV -> split- and dividend-adjusted bars.

    The adjustment factor adj_close/close is applied to open, high and low too, so stops and ATR live on the same
    scale as the adjusted close."""
    rows = list(csv.DictReader(io.StringIO(text.strip().replace("\r\n", "\n"))))
    if not rows or "adjusted close" not in rows[0]:
        raise ValueError("not an Alpha Vantage adjusted CSV (no 'adjusted close' column)")
    bars = []
    for r in rows:
        c, ac = float(r["close"]), float(r["adjusted close"])
        k = ac / c if c else 1.0
        bars.append(
            OHLC(
                date.fromisoformat(r["timestamp"]), float(r["open"]) * k, float(r["high"]) * k, float(r["low"]) * k, ac
            )
        )
    bars.sort(key=lambda b: b.d)
    for a, b in zip(bars, bars[1:], strict=False):
        if a.d == b.d:
            raise ValueError(f"duplicate bar {a.d}")
    return bars


# ---------------- indicators (each value at t uses data up to t only) ----------------
def sma(xs: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    s = 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def atr(bars: Sequence[OHLC], n: int) -> list[float | None]:
    trs = [bars[0].h - bars[0].l] + [
        max(b.h - b.l, abs(b.h - a.c), abs(b.l - a.c)) for a, b in zip(bars, bars[1:], strict=False)
    ]
    return sma(trs, n)


def rsi(xs: Sequence[float], n: int) -> list[float | None]:
    """Simple-average RSI (Cutler's), deterministic and easy to verify by hand."""
    out: list[float | None] = [None]
    for i in range(1, len(xs)):
        if i < n:
            out.append(None)
            continue
        ch = [xs[j] - xs[j - 1] for j in range(i - n + 1, i + 1)]
        up = sum(c for c in ch if c > 0)
        dn = -sum(c for c in ch if c < 0)
        out.append(100.0 if dn == 0 else 100 - 100 / (1 + up / dn))
    return out


# ---------------- rules ----------------
# A rule sees bars[: t + 1] and whether it is in a position; returns "enter", "exit" or "hold".
Rule = Callable[[Sequence[OHLC], bool], str]


def rule_buy_hold() -> Rule:
    return lambda bars, held: "hold" if held else "enter"


def rule_breakout(n_entry: int = 20, n_exit: int = 10) -> Rule:
    """Donchian channel breakout (classic trend following)."""

    def f(bars: Sequence[OHLC], held: bool) -> str:
        if len(bars) <= max(n_entry, n_exit):
            return "hold"
        c = bars[-1].c
        if not held and c > max(b.h for b in bars[-1 - n_entry : -1]):
            return "enter"
        if held and c < min(b.l for b in bars[-1 - n_exit : -1]):
            return "exit"
        return "hold"

    return f


def rule_pullback(trend: int = 30, rsi_n: int = 3, lo: float = 30.0, hi: float = 70.0) -> Rule:
    """Buy short-term weakness inside a long-term uptrend; sell the bounce."""

    def f(bars: Sequence[OHLC], held: bool) -> str:
        if len(bars) <= trend:
            return "hold"
        closes = [b.c for b in bars]
        avg = sum(closes[-trend:]) / trend
        r = rsi(closes[-(rsi_n + 2) :], rsi_n)[-1]
        if r is None:
            return "hold"
        if not held and closes[-1] > avg and r < lo:
            return "enter"
        if held and (r > hi or closes[-1] < avg):
            return "exit"
        return "hold"

    return f


def rule_momentum(n: int = 26, trend: int = 30) -> Rule:
    """Time-series momentum with a trend filter: own it while the n-bar return is positive and price > SMA."""

    def f(bars: Sequence[OHLC], held: bool) -> str:
        if len(bars) <= max(n, trend):
            return "hold"
        c = [b.c for b in bars]
        ok = c[-1] / c[-1 - n] > 1 and c[-1] > sum(c[-trend:]) / trend
        if ok and not held:
            return "enter"
        if not ok and held:
            return "exit"
        return "hold"

    return f


def rule_ma_cross(fast: int = 10, slow: int = 30) -> Rule:
    def f(bars: Sequence[OHLC], held: bool) -> str:
        if len(bars) <= slow:
            return "hold"
        c = [b.c for b in bars]
        up = sum(c[-fast:]) / fast > sum(c[-slow:]) / slow
        if up and not held:
            return "enter"
        if not up and held:
            return "exit"
        return "hold"

    return f


def rule_high52(window: int = 52, near: float = 0.05, trend: int = 30) -> Rule:
    """52-week-high momentum (George and Hwang, 2004): stocks trading near their 52-week high tend to keep
    outperforming, and unlike plain momentum the effect did not reverse later in their data. Enter within ``near``
    of the 52-week high while above the trend average; exit when the close drops below the trend average."""

    def f(bars: Sequence[OHLC], held: bool) -> str:
        if len(bars) <= max(window, trend):
            return "hold"
        c = bars[-1].c
        hi = max(b.h for b in bars[-window:])
        avg = sum(b.c for b in bars[-trend:]) / trend
        if not held and c >= (1 - near) * hi and c > avg:
            return "enter"
        if held and c < avg:
            return "exit"
        return "hold"

    return f


class Prebound:
    """Rules already bound to a universe (used to score one ticker with a cross-sectional rule)."""

    def __init__(self, rules: dict[str, Rule]) -> None:
        self._rules = rules

    def bind(self, data: dict[str, list[OHLC]]) -> dict[str, Rule]:
        return {s: self._rules[s] for s in data}

    def __call__(self) -> Rule:
        raise TypeError("a bound rule set has no per-symbol factory; simulate() calls bind()")


class rule_rotation:  # noqa: N801  (named like the other rule factories)
    """Relative-strength rotation with an absolute-momentum filter ("dual momentum", after Antonacci; relative
    strength after Jegadeesh and Titman, 1993). Each week rank every ticker by its ``lookback``-week return. Own a
    ticker while it ranks in the top ``top`` AND its own return is positive AND it closes above its ``trend``-week
    average; let it go when it falls out of the top ``keep``, turns negative, or breaks the average.

    Cross-sectional: it needs the whole list, so ``simulate`` calls ``bind(data)``. Ranks at date d use closes up
    to d only (no look-ahead)."""

    cross_sectional = True

    def __init__(self, lookback: int = 26, top: int = 4, trend: int = 30, keep: int = 8) -> None:
        self.lookback, self.top, self.trend, self.keep = lookback, top, trend, max(keep, top)

    def bind(self, data: dict[str, list[OHLC]]) -> dict[str, Rule]:
        pos = {s: {b.d: i for i, b in enumerate(bars)} for s, bars in data.items()}
        ranks: dict[date, dict[str, int]] = {}
        for d in sorted({b.d for bars in data.values() for b in bars}):
            rets = []
            for s, bars in data.items():
                i = pos[s].get(d)
                if i is not None and i >= self.lookback and bars[i - self.lookback].c > 0:
                    rets.append((bars[i].c / bars[i - self.lookback].c - 1, s))
            rets.sort(reverse=True)
            ranks[d] = {s: k for k, (_, s) in enumerate(rets)}

        def make(sym: str) -> Rule:
            def f(bars: Sequence[OHLC], held: bool) -> str:
                if len(bars) <= max(self.lookback, self.trend):
                    return "hold"
                r = ranks.get(bars[-1].d, {}).get(sym)
                if r is None:
                    return "hold"
                c = bars[-1].c
                avg = sum(b.c for b in bars[-self.trend :]) / self.trend
                mom = c / bars[-1 - self.lookback].c - 1
                if not held and r < self.top and mom > 0 and c > avg:
                    return "enter"
                if held and (r >= self.keep or mom <= 0 or c < avg):
                    return "exit"
                return "hold"

            return f

        return {s: make(s) for s in data}

    def __call__(self) -> Rule:
        raise TypeError("rotation is cross-sectional; simulate() binds it to the whole list")


RULES: dict[str, Callable[..., Any]] = {
    "buy_hold": rule_buy_hold,
    "breakout": rule_breakout,
    "pullback": rule_pullback,
    "momentum": rule_momentum,
    "ma_cross": rule_ma_cross,
    "high52": rule_high52,
    "rotation": rule_rotation,
}


# ---------------- sizing and simulation ----------------
@dataclass(frozen=True)
class SwingParams:
    capital: float = 200.0
    risk_per_trade_usd: float = 5.0  # 2.5% of $200 lost if the stop is hit (before gaps and costs)
    atr_n: int = 14
    stop_atr: float = 2.0  # initial stop = entry - 2 x ATR
    trail: bool = True  # stop ratchets up to (highest close - stop_atr x ATR)
    max_position_usd: float = 50.0  # live policy: 25% of $200
    max_hold_bars: int = 0  # 0 = no time stop
    cost_bps: float = 10.0  # spread + slippage per side; single stocks on a retail app, conservative
    use_stops: bool = True
    target_r: float = 0.0  # 0 = no profit target; 1.0 = take profit 1 x initial risk above entry (a 1:1 bracket)


def position_size(price: float, atr_value: float | None, cash: float, p: SwingParams) -> float:
    """Shares to buy. Volatility sizing: the same dollar risk whatever the stock's swing size."""
    if price <= 0 or cash <= 0:
        return 0.0
    if atr_value is None or atr_value <= 0:
        return 0.0
    by_risk = p.risk_per_trade_usd / (p.stop_atr * atr_value)
    by_cap = p.max_position_usd / price
    by_cash = cash / (price * (1 + p.cost_bps / 1e4))
    return max(0.0, min(by_risk, by_cap, by_cash))


@dataclass
class Trade:
    symbol: str
    entry_d: date
    entry_px: float
    qty: float
    stop: float
    risk_usd: float
    target: float = 0.0
    exit_d: date | None = None
    exit_px: float | None = None
    reason: str = ""

    @property
    def pnl(self) -> float:
        return 0.0 if self.exit_px is None else (self.exit_px - self.entry_px) * self.qty

    @property
    def r_multiple(self) -> float:
        return self.pnl / self.risk_usd if self.risk_usd > 0 else 0.0


@dataclass
class SwingResult:
    dates: list[date]
    equity: list[float]
    trades: list[Trade] = field(default_factory=list)
    exposure: list[float] = field(default_factory=list)  # invested value / equity, per bar
    open_positions: dict[str, Trade] = field(default_factory=dict)  # still held after the last bar (unrealized)

    def metrics(self, ppy: int = 52) -> dict[str, Any]:
        return swing_metrics(self, ppy)


def simulate(
    data: dict[str, list[OHLC]],
    rule_factory: Callable[[], Rule],
    p: SwingParams,
    start: date | None = None,
    end: date | None = None,
) -> SwingResult:
    """Portfolio simulation over several symbols sharing one cash account. Bars are aligned by date."""
    cal = sorted(
        {b.d for bars in data.values() for b in bars if (start is None or b.d >= start) and (end is None or b.d <= end)}
    )
    idx = {s: {b.d: i for i, b in enumerate(bars)} for s, bars in data.items()}
    atrs = {s: atr(bars, p.atr_n) for s, bars in data.items()}
    binder = getattr(rule_factory, "bind", None)
    rules = binder(data) if binder else {s: rule_factory() for s in data}
    cash = p.capital
    pos: dict[str, Trade] = {}
    pending: dict[str, str] = {}  # decisions made at a close, filled at the next open
    trades: list[Trade] = []
    res = SwingResult([], [], trades, [])
    peak_close: dict[str, float] = {}
    for d in cal:
        # 1) fills at today's open for yesterday's decisions, then stops/targets inside today's range
        for s in sorted(data):
            i = idx[s].get(d)
            if i is None:
                continue
            bar = data[s][i]
            act = pending.pop(s, None)
            if act == "exit" and s in pos:
                cash += _close(pos.pop(s), d, bar.o, "signal", p, trades)
            elif act == "enter" and s not in pos and i > 0:
                a = atrs[s][i - 1]
                px = bar.o * (1 + p.cost_bps / 1e4)
                q = position_size(bar.o, a, cash, p)
                if q > 0 and a:
                    stop = bar.o - p.stop_atr * a
                    target = bar.o + p.target_r * (bar.o - stop) if p.target_r > 0 else 0.0
                    pos[s] = Trade(s, d, px, q, stop, q * (px - stop), target)
                    cash -= q * px
                    peak_close[s] = bar.o
            t = pos.get(s)
            if t is not None and p.use_stops and bar.l <= t.stop:
                # gapped below the stop: the open is the realistic fill, not the stop price
                fill = min(bar.o, t.stop) if t.entry_d != d else t.stop
                cash += _close(pos.pop(s), d, fill, "stop", p, trades)
            elif t is not None and t.target > 0 and bar.h >= t.target:
                # if a bar touches both, the stop is assumed first (conservative); a gap up fills at the open
                fill = max(bar.o, t.target) if t.entry_d != d else t.target
                cash += _close(pos.pop(s), d, fill, "target", p, trades)
            if s in pos and p.max_hold_bars and _bars_held(data[s], idx[s], pos[s].entry_d, d) >= p.max_hold_bars:
                pending[s] = "exit"
        # 2) decisions at today's close
        for s in sorted(data):
            i = idx[s].get(d)
            if i is None or i + 1 >= len(data[s]):
                continue
            held = s in pos
            dec = rules[s](data[s][: i + 1], held)
            if dec in ("enter", "exit"):
                pending[s] = dec
            if held and p.trail and atrs[s][i]:
                peak_close[s] = max(peak_close.get(s, 0.0), data[s][i].c)
                pos[s].stop = max(pos[s].stop, peak_close[s] - p.stop_atr * (atrs[s][i] or 0.0))
        invested = sum(t.qty * data[s][idx[s][d]].c for s, t in pos.items() if d in idx[s])
        invested += sum(t.qty * _last_close(data[s], d) for s, t in pos.items() if d not in idx[s])
        eq = cash + invested
        res.dates.append(d)
        res.equity.append(eq)
        res.exposure.append(invested / eq if eq > 0 else 0.0)
    # positions still open are marked, not closed: their exit is unknown
    res.open_positions = dict(pos)
    return res


def _close(t: Trade, d: date, px: float, reason: str, p: SwingParams, trades: list[Trade]) -> float:
    t.exit_d, t.exit_px, t.reason = d, px * (1 - p.cost_bps / 1e4), reason
    trades.append(t)
    return t.qty * t.exit_px


def _bars_held(bars: Sequence[OHLC], ix: dict[date, int], a: date, b: date) -> int:
    return ix[b] - ix[a]


def _last_close(bars: Sequence[OHLC], d: date) -> float:
    prior = [b.c for b in bars if b.d <= d]
    return prior[-1] if prior else 0.0


# ---------------- metrics ----------------
def swing_metrics(r: SwingResult, ppy: int = 52) -> dict[str, Any]:
    eq = r.equity
    if len(eq) < 3:
        return {"bars": len(eq)}
    rets = [b / a - 1 for a, b in zip(eq, eq[1:], strict=False) if a > 0]
    years = len(rets) / ppy
    cagr = (eq[-1] / eq[0]) ** (1 / years) - 1 if years > 0 and eq[0] > 0 and eq[-1] > 0 else float("nan")
    vol = statistics.stdev(rets) * math.sqrt(ppy) if len(rets) > 1 else 0.0
    peak, mdd = eq[0], 0.0
    for x in eq:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    closed = [t for t in r.trades if t.exit_px is not None]
    wins = [t for t in closed if t.pnl > 0]
    gross_win = sum(t.pnl for t in wins)
    gross_loss = -sum(t.pnl for t in closed if t.pnl <= 0)
    return {
        "start": r.dates[0].isoformat(),
        "end": r.dates[-1].isoformat(),
        "bars": len(eq),
        "final_equity": round(eq[-1], 2),
        "cagr": round(cagr, 4),
        "vol": round(vol, 4),
        "sharpe": round(statistics.mean(rets) * ppy / vol, 2) if vol > 0 else 0.0,
        "max_drawdown": round(mdd, 4),
        "trades": len(closed),
        "win_rate": round(len(wins) / len(closed), 3) if closed else None,
        "avg_r": round(statistics.mean(t.r_multiple for t in closed), 2) if closed else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "exposure": round(statistics.mean(r.exposure), 3) if r.exposure else 0.0,
    }


# ---------------- validation ----------------
def benchmark_params(p: SwingParams, n_symbols: int) -> SwingParams:
    """Just holding the same symbols: equal dollars, fully invested, no stops, same costs."""
    return replace(
        p,
        risk_per_trade_usd=1e12,
        max_position_usd=p.capital / max(1, n_symbols) * 0.999,
        use_stops=False,
        trail=False,
        max_hold_bars=0,
    )


@dataclass(frozen=True)
class Candidate:
    rule: str
    kwargs: tuple[tuple[str, Any], ...] = ()

    @property
    def label(self) -> str:
        args = ",".join(f"{k}={v}" for k, v in self.kwargs)
        return f"{self.rule}({args})" if args else self.rule

    @property
    def cross_sectional(self) -> bool:
        return bool(getattr(RULES[self.rule], "cross_sectional", False))

    def factory(self) -> Callable[[], Rule]:
        """A per-symbol rule factory, or (cross-sectional rules) an object with ``bind(data)``."""
        maker = RULES[self.rule]
        if self.cross_sectional:
            bound: Callable[[], Rule] = maker(**dict(self.kwargs))
            return bound
        return lambda: maker(**dict(self.kwargs))

    def rule_for(self, sym: str, universe: dict[str, list[OHLC]]) -> Rule:
        """The rule as it applies to one ticker (cross-sectional rules are ranked against the whole universe)."""
        f = self.factory()
        binder = getattr(f, "bind", None)
        return binder(universe)[sym] if binder else f()

    def factory_for(self, sym: str, universe: dict[str, list[OHLC]]) -> Callable[[], Rule]:
        """A factory usable in a ONE-ticker simulation that still ranks the ticker against the whole universe."""
        if not self.cross_sectional:
            return self.factory()
        return Prebound({sym: self.rule_for(sym, universe)})


DEFAULT_GRID: tuple[Candidate, ...] = (
    Candidate("breakout", (("n_entry", 20), ("n_exit", 10))),
    Candidate("breakout", (("n_entry", 13), ("n_exit", 6))),
    Candidate("pullback", (("trend", 30), ("rsi_n", 3), ("lo", 30.0), ("hi", 70.0))),
    Candidate("pullback", (("trend", 20), ("rsi_n", 2), ("lo", 20.0), ("hi", 65.0))),
    Candidate("momentum", (("n", 26), ("trend", 30))),
    Candidate("momentum", (("n", 13), ("trend", 20))),
    Candidate("ma_cross", (("fast", 10), ("slow", 30))),
    Candidate("high52", (("window", 52), ("near", 0.05), ("trend", 30))),
    Candidate("rotation", (("lookback", 26), ("top", 4), ("trend", 30), ("keep", 8))),
    Candidate("rotation", (("lookback", 13), ("top", 4), ("trend", 20), ("keep", 8))),
)


def study(
    data: dict[str, list[OHLC]],
    p: SwingParams,
    grid: Sequence[Candidate] = DEFAULT_GRID,
    holdout_bars: int = 104,
    ppy: int = 52,
) -> dict[str, Any]:
    """Every candidate runs on the pre-holdout years (in sample); ONE pick, by Sharpe, is scored once on the locked
    holdout. Equal-weight, fully invested buy-and-hold of the same symbols is the benchmark in both windows.

    Multiple testing is reported, not hidden: the more candidates tried, the more a winner is luck."""
    cal = sorted({b.d for bars in data.values() for b in bars})
    if len(cal) <= holdout_bars + 60:
        raise ValueError(f"need more history: {len(cal)} bars")
    split = cal[-holdout_bars - 1]
    bh_p = benchmark_params(p, len(data))
    ins: dict[str, dict[str, Any]] = {c.label: simulate(data, c.factory(), p, end=split).metrics(ppy) for c in grid}
    ins["buy_hold (equal weight, fully invested)"] = simulate(data, rule_buy_hold, bh_p, end=split).metrics(ppy)
    tried = [c for c in grid]
    best = max(tried, key=lambda c: ins[c.label].get("sharpe") or -9)
    hold_sim = simulate(data, best.factory(), p, start=split)
    bh_hold = simulate(data, rule_buy_hold, bh_p, start=split)
    out_best, out_bh = hold_sim.metrics(ppy), bh_hold.metrics(ppy)
    passed = (
        (out_best.get("final_equity") or 0) > (out_bh.get("final_equity") or 0)
        and (out_best.get("sharpe") or 0) > (out_bh.get("sharpe") or 0)
        and (out_best.get("trades") or 0) >= 5
    )
    return {
        "symbols": sorted(data),
        "split": split.isoformat(),
        "candidates_tried": len(tried),
        "in_sample": ins,
        "picked": best.label,
        "holdout": {"picked": out_best, "buy_hold": out_bh},
        "verdict": "PAPER_CANDIDATE" if passed else "REJECTED",
        "note": "A pass means: worth forward paper testing. It is not proof of an edge with "
        f"{len(tried)} candidates tried and one holdout.",
        "trades_holdout": [
            {
                "symbol": t.symbol,
                "entry": t.entry_d.isoformat(),
                "exit": t.exit_d.isoformat() if t.exit_d else None,
                "pnl": round(t.pnl, 2),
                "r": round(t.r_multiple, 2),
                "reason": t.reason,
            }
            for t in hold_sim.trades
        ],
    }

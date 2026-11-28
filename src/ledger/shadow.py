"""Forward paper books: every strategy trades its own fake $200 from a fixed start date, side by side.

Why forward and not just backtest: a backtest can be fitted to the past without anyone meaning to. A forward book
only uses weeks that came AFTER the book opened, so it cannot have been tuned on them. After enough weeks, the
leaderboard is the honest answer to "which strategy actually works going forward".

Stateless by design: each Sunday the books are recomputed from the same start date on the newest weekly bars.
Decisions at a weekly close use only bars up to that close and fill at the next open (``swing.simulate``), so a
re-run never rewrites a past decision unless the data provider revised a past price (dividend adjustments do this
slightly; the report says so).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from ledger.swing import DEFAULT_GRID, OHLC, Candidate, SwingParams, benchmark_params, rule_buy_hold, simulate

FORWARD_START = date(2026, 10, 30)  # first weekly close after the books were opened (Thu Oct 29, 2026)


def leaderboard(
    data: dict[str, list[OHLC]],
    p: SwingParams | None = None,
    start: date = FORWARD_START,
    grid: tuple[Candidate, ...] = DEFAULT_GRID,
) -> dict[str, Any]:
    from ledger.scan import trim_partial_weeks  # local import: scan imports swing, not shadow

    p = p or SwingParams()
    data, stale = trim_partial_weeks(data)
    weeks = sorted({b.d for bars in data.values() for b in bars if b.d >= start})
    rows = []
    for c in grid:
        rows.append(_row(c.label, simulate(data, c.factory(), p, start=start), p))
    bh = simulate(data, rule_buy_hold, benchmark_params(p, len(data)), start=start)
    rows.append(_row("buy_hold (equal weight, benchmark)", bh, p))
    rows.sort(key=lambda r: r["equity"], reverse=True)
    return {
        "start": start.isoformat(),
        "weeks": len(weeks),
        "last_week": weeks[-1].isoformat() if weeks else None,
        "tickers": len(data),
        "stale": stale,
        "capital_each": p.capital,
        "rows": rows,
    }


def _row(name: str, sim: Any, p: SwingParams) -> dict[str, Any]:
    eq = sim.equity[-1] if sim.equity else p.capital
    closed = [t for t in sim.trades if t.exit_px is not None]
    wins = [t for t in closed if t.pnl > 0]
    gross_loss = -sum(t.pnl for t in closed if t.pnl <= 0)
    peak, mdd = p.capital, 0.0
    for x in sim.equity:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    return {
        "strategy": name,
        "equity": round(eq, 2),
        "pnl": round(eq - p.capital, 2),
        "closed_trades": len(closed),
        "open_positions": sorted(sim.open_positions),
        "win_rate": round(len(wins) / len(closed), 2) if closed else None,
        "avg_r": round(sum(t.r_multiple for t in closed) / len(closed), 2) if closed else None,
        "profit_factor": round(sum(t.pnl for t in wins) / gross_loss, 2) if gross_loss > 0 else None,
        "max_drawdown": round(mdd, 4),
    }


def markdown(lb: dict[str, Any]) -> str:
    lines = [
        f"# Paper leaderboard: every strategy with its own ${lb['capital_each']:,.0f}",
        "",
        f"Forward books opened {lb['start']}. Weeks traded so far: {lb['weeks']} (last weekly close "
        f"{lb['last_week'] or 'none yet'}), {lb['tickers']} tickers. PAPER only, fills at the next weekly open with "
        "costs.",
        "",
        *(
            [
                "Behind the newest close (unfinished week dropped, these sit out the latest week): "
                + ", ".join(lb["stale"]),
                "",
            ]
            if lb.get("stale")
            else []
        ),
        "| # | Strategy | Equity | P/L | Closed trades | Win rate | Avg R | Profit factor | Max DD | Holding |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for i, r in enumerate(lb["rows"], 1):
        wr = f"{r['win_rate']:.0%}" if r["win_rate"] is not None else "-"
        lines.append(
            f"| {i} | {r['strategy']} | ${r['equity']:,.2f} | {r['pnl']:+,.2f} | {r['closed_trades']} | {wr} | "
            f"{r['avg_r'] if r['avg_r'] is not None else '-'} | {r['profit_factor'] or '-'} | "
            f"{r['max_drawdown']:.1%} | {', '.join(r['open_positions']) or '-'} |"
        )
    lines += [
        "",
        "How to read it: a few weeks prove nothing. Win rate alone misleads (trend rules often win under half their "
        "trades and still make money on bigger winners), so judge by P/L, profit factor and drawdown together, "
        "and give it at least 10 closed trades before trusting a rank. Past prices can shift slightly when the data "
        "provider adjusts for dividends.",
    ]
    return "\n".join(lines) + "\n"

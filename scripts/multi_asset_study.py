"""Across asset classes: stocks, sectors, countries, bonds, gold, silver, oil, commodities, real estate, the dollar.

    PYTHONPATH=src python3 scripts/multi_asset_study.py --out reports/multi_asset_2026-11-05

Every decision is made at a week's last close with data up to that close and executed at the next open, 5 bp a side.
Settings were fixed before running (40-week average, 26-week momentum, top 5); nothing was tuned on these results.

Books compared (each against just holding the same assets in equal amounts):
- trend book: every asset gets an equal slot and is owned only while above its 40-week average.
- GTAA-5: Faber's five classic asset classes (SPY, EFA, IEF, DBC, VNQ) with the same trend rule.
- momentum rotation: each week own the 5 assets with the best 26-week return that are also above their 40-week
  average, 20% each; cash for any empty seat.
Plus every asset alone: trend 40-week vs holding it.
Windows: 2020-2022 (covid crash, 2022 bear, oil crash) and 2023-2026. Data: data/README_daily.md. HYPOTHETICAL.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

from ledger.daily_lab import Day, load_csv

D = Path("data/daily")
COST = 0.0005
GTAA5 = ("SPY", "EFA", "IEF", "DBC", "VNQ")
CLASS = {
    "stocks US": "SPY QQQ IWM DIA",
    "sectors": "XLB XLC XLE XLF XLI XLK XLP XLRE XLU XLV XLY",
    "world": "EFA EEM EWJ EWZ FXI EWG EWU EWC EWA INDA",
    "bonds": "AGG IEF TLT TIP LQD SHY",
    "metals": "GLD SLV GDX DBP CPER",
    "energy and ags": "USO UNG DBC DBA",
    "real estate": "VNQ",
    "dollar": "UUP",
}


def aligned(symbols: list[str]) -> tuple[list[date], dict[str, list[Day]]]:
    data = {s: {b.d: b for b in load_csv(D / f"{s}_2019_2026_brownbear.csv")} for s in symbols}
    days = sorted(set.intersection(*(set(v) for v in data.values())))
    return days, {s: [data[s][d] for d in days] for s in symbols}


def week_ends(days: list[date]) -> list[bool]:
    return [i + 1 == len(days) or days[i + 1].isocalendar()[:2] != days[i].isocalendar()[:2] for i in range(len(days))]


def simulate(days, bars, weigh, start, end):  # type: ignore[no-untyped-def]
    """weigh(i) -> target weights decided at close i (a week end). Executed at the next open."""
    syms = list(bars)
    we = week_ends(days)
    idx = [i for i, d in enumerate(days) if d >= start and (end is None or d <= end)]
    w = dict.fromkeys(syms, 0.0)
    pending = None
    eq, curve, rets, turnover, invested = 1.0, [1.0], [], 0.0, 0.0
    for k, i in enumerate(idx):
        r = 0.0
        if pending is not None and k > 0:
            p = idx[k - 1]
            for s in syms:  # old weights to the open, new weights from the open to the close
                r += w[s] * (bars[s][i].o / bars[s][p].c - 1) + pending[s] * (bars[s][i].c / bars[s][i].o - 1)
            tc = sum(abs(pending[s] - w[s]) for s in syms)
            r -= tc * COST
            turnover += tc
            w, pending = pending, None
        elif k > 0:
            p = idx[k - 1]
            r = sum(w[s] * (bars[s][i].c / bars[s][p].c - 1) for s in syms)
        eq *= 1 + r
        curve.append(eq)
        rets.append(r)
        invested += sum(w.values())
        if we[i] and k + 1 < len(idx):
            pending = weigh(i)
    yrs = (days[idx[-1]] - days[idx[0]]).days / 365.25
    mu = sum(rets) / len(rets)
    sd = math.sqrt(sum((x - mu) ** 2 for x in rets) / (len(rets) - 1))
    peak, mdd = 1.0, 0.0
    for x in curve:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    return {
        "cagr": round(eq ** (1 / yrs) - 1, 4),
        "sharpe": round(mu / sd * math.sqrt(252), 2) if sd else None,
        "max_drawdown": round(mdd, 4),
        "in_market": round(invested / len(idx), 2),
        "turnover_per_year": round(turnover / yrs, 1),
    }


def weekly_closes(days, bars):  # type: ignore[no-untyped-def]
    we = week_ends(days)
    out = {s: [] for s in bars}
    pos = []
    for i in range(len(days)):
        if we[i]:
            pos.append(i)
            for s in bars:
                out[s].append(bars[s][i].c)
    return pos, out


def books(days, bars):  # type: ignore[no-untyped-def]
    syms = list(bars)
    pos, wc = weekly_closes(days, bars)
    at = {i: n for n, i in enumerate(pos)}

    def above(s: str, n: int) -> bool:
        return n >= 39 and wc[s][n] > sum(wc[s][n - 39 : n + 1]) / 40

    def hold(i: int) -> dict[str, float]:
        return dict.fromkeys(syms, 1 / len(syms))

    def trend(i: int) -> dict[str, float]:
        n = at[i]
        return {s: (1 / len(syms) if above(s, n) else 0.0) for s in syms}

    def rotation(i: int, top: int = 5) -> dict[str, float]:
        n = at[i]
        if n < 39:
            return dict.fromkeys(syms, 0.0)
        mom = sorted(((wc[s][n] / wc[s][n - 26] - 1, s) for s in syms), reverse=True)
        pick = [s for m, s in mom[:top] if m > 0 and above(s, n)]
        return {s: (1 / top if s in pick else 0.0) for s in syms}

    return {"hold equal weight": hold, "trend book (40-week)": trend, "momentum rotation (top 5)": rotation}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    allsyms = sorted(f.name.split("_")[0] for f in D.glob("*_2019_2026_brownbear.csv"))
    windows = [("2020-2022", date(2020, 1, 1), date(2022, 12, 31)), ("2023-2026", date(2023, 1, 1), None)]
    rows = []
    for uname, syms in (("all assets", allsyms), ("GTAA-5", list(GTAA5))):
        days, bars = aligned(syms)
        for bname, fn in books(days, bars).items():
            if uname == "GTAA-5" and bname.startswith("momentum"):
                continue
            for wname, s0, s1 in windows:
                rows.append(
                    {
                        "universe": f"{uname} ({len(syms)})",
                        "book": bname,
                        "window": wname,
                        **simulate(days, bars, fn, s0, s1),
                    }
                )
    per = []
    for s in allsyms:
        days, bars = aligned([s])
        b = books(days, bars)
        for wname, s0, s1 in windows:
            h = simulate(days, bars, b["hold equal weight"], s0, s1)
            t = simulate(days, bars, b["trend book (40-week)"], s0, s1)
            per.append({"symbol": s, "window": wname, "hold": h, "trend": t})
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"books": rows, "per_asset": per}, indent=1), encoding="utf-8")

    def cls(s: str) -> str:
        return next((k for k, v in CLASS.items() if s in v.split()), "other")

    md = [
        "# Across asset classes: trend and momentum vs just holding",
        "",
        f"{len(allsyms)} ETFs: " + "; ".join(f"{k}: {v}" for k, v in CLASS.items()),
        "",
        "| Universe | Book | Window | Per year | Sharpe | Worst drop | Invested | Turnover/yr |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md.append(
            f"| {r['universe']} | {r['book']} | {r['window']} | {r['cagr']:+.1%} | {r['sharpe']} | "
            f"{r['max_drawdown']:.1%} | {r['in_market']:.0%} | {r['turnover_per_year']}x |"
        )
    md += [
        "",
        "## Every asset alone: trend 40-week vs holding",
        "",
        "| Asset | Class | Window | Hold /yr | Hold Sharpe | Hold worst | Trend /yr | Trend Sharpe | Trend worst |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    better = {w: 0 for w, _, _ in windows}
    for p in per:
        h, t = p["hold"], p["trend"]
        better[p["window"]] += (t["sharpe"] or -9) > (h["sharpe"] or -9)
        md.append(
            f"| {p['symbol']} | {cls(p['symbol'])} | {p['window']} | {h['cagr']:+.1%} | {h['sharpe']} | "
            f"{h['max_drawdown']:.1%} | {t['cagr']:+.1%} | {t['sharpe']} | {t['max_drawdown']:.1%} |"
        )
    md += [
        "",
        "Trend beat holding on Sharpe for "
        + ", ".join(f"{n} of {len(allsyms)} assets in {w}" for w, n in better.items())
        + ".",
        "",
        "HYPOTHETICAL backtest results on third-party data; not advice.",
    ]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[: 5 + len(rows)]))
    print(md[-3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Volatility targeting on top of the 40-week trend rule (the published "volatility-managed portfolios" idea).

    PYTHONPATH=src:scripts python3 scripts/vol_target_study.py --out reports/vol_target_2026-11-09

Idea (Moreira and Muir 2017; Harvey et al. 2018; standard at managed-futures funds): hold less when an asset is
calm-turned-wild. Each week-end close, each asset's weight = min(base, base * TARGET / realized_vol), where realized
vol is the annualized stdev of the last 63 daily returns. It can only SHRINK a position (no leverage: the live policy
forbids margin). Settings fixed before running: TARGET 15% a year, 63-day window, 40-week trend. Nothing tuned.
Same engine as multi_asset_study: decide at the week's last close, fill at the next open, 5 bp a side. HYPOTHETICAL.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

from multi_asset_study import GTAA5, aligned, simulate, weekly_closes

TARGET = 0.15
WINDOW = 63


def books(days, bars):  # type: ignore[no-untyped-def]
    syms = list(bars)
    base = 1 / len(syms)
    pos, wc = weekly_closes(days, bars)
    at = {i: n for n, i in enumerate(pos)}

    def above(s: str, n: int) -> bool:
        return n >= 39 and wc[s][n] > sum(wc[s][n - 39 : n + 1]) / 40

    def vol(s: str, i: int) -> float | None:
        if i < WINDOW:
            return None
        r = [math.log(bars[s][j].c / bars[s][j - 1].c) for j in range(i - WINDOW + 1, i + 1)]
        mu = sum(r) / len(r)
        return math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252)

    def scale(s: str, i: int) -> float:
        v = vol(s, i)
        return 0.0 if v is None else min(1.0, TARGET / v)

    return {
        "hold": lambda i: dict.fromkeys(syms, base),
        "vol target only": lambda i: {s: base * scale(s, i) for s in syms},
        "trend 40-week": lambda i: {s: (base if above(s, at[i]) else 0.0) for s in syms},
        "trend + vol target": lambda i: {s: (base * scale(s, i) if above(s, at[i]) else 0.0) for s in syms},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    allsyms = sorted(f.name.split("_")[0] for f in Path("data/daily").glob("*_2019_2026_brownbear.csv"))
    windows = [("2020-2022", date(2020, 1, 1), date(2022, 12, 31)), ("2023-2026", date(2023, 1, 1), None)]
    rows = []
    for uname, syms in (("SPY alone", ["SPY"]), ("GTAA-5", list(GTAA5)), (f"all {len(allsyms)} ETFs", allsyms)):
        days, bars = aligned(syms)
        for bname, fn in books(days, bars).items():
            for wname, s0, s1 in windows:
                rows.append({"universe": uname, "book": bname, "window": wname, **simulate(days, bars, fn, s0, s1)})
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    md = [
        "# Volatility targeting on top of the 40-week trend rule",
        "",
        f"Target {TARGET:.0%} a year per asset, {WINDOW}-day realized vol, shrink only (no leverage).",
        "Weekly decisions, next-open fills, 5 bp a side. Settings fixed before running.",
        "",
        "| Universe | Book | Window | Per year | Sharpe | Worst drop | Invested | Turnover/yr |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md.append(
            f"| {r['universe']} | {r['book']} | {r['window']} | {r['cagr']:+.1%} | {r['sharpe']} | "
            f"{r['max_drawdown']:.1%} | {r['in_market']:.0%} | {r['turnover_per_year']}x |"
        )
    md += ["", "HYPOTHETICAL backtest results on third-party data; not advice."]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

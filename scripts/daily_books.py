"""Forward PAPER books for the daily ETF rules: each rule trades its own fake $200 split across the ETFs.

    PYTHONPATH=src python scripts/daily_books.py --out reports/daily_books_2026-11-02

History: data/daily/<SYM>_2019_2026_brownbear.csv (raw prices) spliced with the newest Alpha Vantage daily bars in
data/inbox/daily (spy_daily.json, daily_<SYM>.json). Only closes from FORWARD_START on can open trades, and fills
are at the next open with costs, so the record cannot have been fitted to these days. Also prints each rule's
signal at the last close (what the paper book does at the next open). PAPER only; not advice.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from ledger.daily_lab import RULES, load_av_daily, load_csv, metrics, portfolio, run, splice

FORWARD_START = date(2026, 10, 30)  # first decision at this close, first fills at the Nov 2 open
SYMBOLS = ("SPY", "QQQ", "IWM")
BOOK_RULES = ("rsi2", "ibs", "double7", "trend200", "trend40w", "tom", "buy_hold")
CAPITAL = 200.0


def bars_for(sym: str) -> list:
    hist = load_csv(Path(f"data/daily/{sym}_2019_2026_brownbear.csv"), adjusted=False)
    av = Path("data/inbox/daily") / ("spy_daily.json" if sym == "SPY" else f"daily_{sym}.json")
    return splice(hist, load_av_daily(av)) if av.exists() else hist


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    data = {s: bars_for(s) for s in SYMBOLS}
    last = min(b[-1].d for b in data.values())
    rows, signals = [], {}
    for r in BOOK_RULES:
        runs = [run(data[s], RULES[r](data[s]), "open", 5, FORWARD_START, None, min_days=1) for s in SYMBOLS]
        ok = [x for x in runs if x is not None]
        m = metrics(portfolio(ok)) if ok else {"days": 0}
        eq = CAPITAL * (portfolio(ok).curve[-1] if ok else 1.0)
        rows.append({"rule": r, "equity": round(eq, 2), **m})
        sig = {}
        for s, x in zip(SYMBOLS, runs, strict=True):
            held = bool(x and x.held_at_end)
            sig[s] = {"holding": held, "at_last_close": RULES[r](data[s])(len(data[s]) - 1, held)}
        signals[r] = sig
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(
        json.dumps(
            {"start": FORWARD_START.isoformat(), "last_close": last.isoformat(), "rows": rows, "signals": signals},
            indent=1,
        ),
        encoding="utf-8",
    )
    md = [
        f"# Daily rules: forward PAPER books (${CAPITAL:.0f} each, split over {', '.join(SYMBOLS)})",
        "",
        f"First decisions at the {FORWARD_START} close (fills from the Nov 2 open). "
        f"Newest daily close in the data: {last}. Fills at the next open, 5 bp a side.",
        "",
        "| Rule | Equity | Closed trades | Win rate | Max DD |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in rows:
        wr = f"{r['win_rate']:.0%}" if r.get("win_rate") is not None else "-"
        dd = f"{r['max_drawdown']:.1%}" if "max_drawdown" in r else "-"
        md.append(f"| {r['rule']} | ${r['equity']:,.2f} | {r.get('trades', 0)} | {wr} | {dd} |")
    md += ["", f"## What each book does at the next open (signal at the {last} close)", ""]
    for r, sig in signals.items():
        parts = [
            f"{s}: {'HOLD' if v['holding'] else 'flat'}"
            + (f" -> {v['at_last_close'].upper()}" if v["at_last_close"] != "hold" else "")
            for s, v in sig.items()
        ]
        md.append(f"- {r}: " + "; ".join(parts))
    md += ["", "PAPER only. A few weeks prove nothing; judge after 20+ closed trades per rule."]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

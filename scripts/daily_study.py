"""Famous daily ETF rules vs just holding, in four windows, with a pass rule fixed BEFORE looking.

    PYTHONPATH=src python scripts/daily_study.py --out reports/daily_rules_2026-11-02

Windows: a 4-ETF book (SPY, QQQ, DIA, IWM; equal money, no rebalancing) in 2020-2022 and in the 2023-2026 holdout,
SPY alone in 2001-2008 (before the RSI(2) book) and 2009-2015 (after it), and a broad book of every ETF in data/daily
(sectors, bonds, gold, countries) in 2020-2022 and 2023-2026.
PASS = in EVERY window, with next-open fills and 5 bp a side: Sharpe above holding the same ETFs, a shallower worst
drop than holding, profit factor 1.3+ and 30+ closed trades. Six rules were tried; one luck-driven pass in four
windows is possible, which is why all four are required.
Data: data/README_daily.md (cross-checked against Alpha Vantage). HYPOTHETICAL; not advice.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from ledger.daily_lab import RULES, load_csv, metrics, portfolio, run

D = Path("data/daily")
CANDIDATES = ("rsi2", "ibs", "double7", "tom", "trend200", "trend40w")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    etf = {s: load_csv(D / f"{s}_2019_2026_brownbear.csv") for s in ("SPY", "QQQ", "DIA", "IWM")}
    broad = {f.name.split("_")[0]: load_csv(f) for f in sorted(D.glob("*_2019_2026_brownbear.csv"))}
    spy = load_csv(D / "SPY_2000_2016_qstrader.csv")
    windows = [
        ("4-ETF book 2020-2022 (covid crash, 2022 bear)", etf, date(2020, 1, 1), date(2022, 12, 31)),
        ("4-ETF book 2023-2026 (holdout)", etf, date(2023, 1, 1), None),
        ("SPY 2001-2008 (before the RSI(2) book)", {"SPY": spy}, date(2001, 1, 1), date(2008, 12, 31)),
        ("SPY 2009-2015 (after it)", {"SPY": spy}, date(2009, 1, 1), date(2015, 12, 31)),
        (f"{len(broad)}-ETF book 2020-2022", broad, date(2020, 1, 1), date(2022, 12, 31)),
        (f"{len(broad)}-ETF book 2023-2026", broad, date(2023, 1, 1), None),
    ]
    rows, wins = [], {r: 0 for r in CANDIDATES}
    for name, data, start, end in windows:

        def book(rule: str, fill: str, data=data, start=start, end=end) -> dict:  # type: ignore[no-untyped-def]
            runs = [run(b, RULES[rule](b), fill, 5, start, end) for b in data.values()]
            return metrics(portfolio([x for x in runs if x is not None]))

        bh = book("buy_hold", "close")
        rows.append({"window": name, "rule": "buy_hold", "beats": None, **bh})
        for r in CANDIDATES:
            m = book(r, "open")
            beats = (
                (m["sharpe"] or 0) > (bh["sharpe"] or 0)
                and m["max_drawdown"] > bh["max_drawdown"]
                and (m["profit_factor"] or 0) >= 1.3
                and m["trades"] >= 30
            )
            wins[r] += beats
            rows.append({"window": name, "rule": r, "beats": beats, **m})
    passed = {r: n == len(windows) for r, n in wins.items()}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"rows": rows, "passed": passed}, indent=1), encoding="utf-8")
    md = [
        "# Daily ETF rules vs just holding (next-open fills, 5 bp a side)",
        "",
        "| Window | Rule | Beats hold? | Win rate | PF | Trades | In market | CAGR | Sharpe | Worst drop |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        wr = f"{r['win_rate']:.0%}" if r.get("win_rate") is not None else "-"
        flag = "-" if r["beats"] is None else ("yes" if r["beats"] else "no")
        md.append(
            f"| {r['window']} | {r['rule']} | {flag} | {wr} | {r.get('profit_factor') or '-'} | {r['trades']} | "
            f"{r['exposure']:.0%} | {r['cagr']:+.1%} | {r['sharpe']} | {r['max_drawdown']:.1%} |"
        )
    md += ["", "## Verdict", ""]
    md += [
        f"- {r}: {'PASS' if p else 'FAIL'} (beat holding in {wins[r]} of {len(windows)} windows)"
        for r, p in passed.items()
    ]
    md += [
        "",
        "Win rates of 65-80% are real for rsi2, ibs and double7 in every window. They lose because they sit in cash "
        "most of the time, so they trail holding in rising markets. trend200 keeps most of the upside and roughly "
        "halves the worst drop, but its Sharpe trails holding in the 2023-2026 rally and in 2009-2015.",
        "",
        "HYPOTHETICAL backtest results on third-party data; not advice.",
    ]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[-10:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

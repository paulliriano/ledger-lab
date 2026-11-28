"""Run the swing-strategy study on saved Alpha Vantage weekly-adjusted answers.

    python scripts/swing_study.py --inbox data/inbox/weekly --symbols AMD,SOXX,NVDA,SMH --out reports/swing_study.json

Each inbox file is weekly_<SYMBOL>.json holding the raw MCP answer (CSV text, bare or wrapped as {"result": ...}).
Prints a short table and writes the full JSON. HYPOTHETICAL backtest; not advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ledger.swing import OHLC, SwingParams, parse_av_adjusted_csv, study


def load(inbox: Path, symbol: str) -> list[OHLC]:
    raw = (inbox / f"weekly_{symbol}.json").read_text(encoding="utf-8").strip()
    try:
        data = json.loads(raw)
        text = data["result"] if isinstance(data, dict) else str(data)
    except json.JSONDecodeError:
        text = raw
    return parse_av_adjusted_csv(text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", required=True)
    ap.add_argument("--symbols", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--capital", type=float, default=200.0)
    ap.add_argument("--holdout-weeks", type=int, default=104)
    ap.add_argument("--since", default="2010-01-01", help="ignore bars before this date")
    a = ap.parse_args()
    syms = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
    data = {s: [b for b in load(Path(a.inbox), s) if b.d.isoformat() >= a.since] for s in syms}
    res = study(data, SwingParams(capital=a.capital), holdout_bars=a.holdout_weeks)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(f"symbols {res['symbols']}  holdout from {res['split']}  candidates {res['candidates_tried']}")
    for name, m in res["in_sample"].items():
        print(
            f"  IN  {name:55s} cagr {m.get('cagr')!s:>8} sharpe {m.get('sharpe')!s:>5} mdd {m.get('max_drawdown')!s:>8}"
            f" trades {m.get('trades')}"
        )
    for name, m in res["holdout"].items():
        print(
            f"  OUT {name:55s} cagr {m.get('cagr')!s:>8} sharpe {m.get('sharpe')!s:>5} mdd {m.get('max_drawdown')!s:>8}"
            f" trades {m.get('trades')} final ${m.get('final_equity')}"
        )
    print(f"picked {res['picked']} -> {res['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

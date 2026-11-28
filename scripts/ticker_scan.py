"""Scan every weekly_<SYMBOL>.json in an inbox folder with the validated-rule ticker scan.

    PYTHONPATH=src python scripts/ticker_scan.py --inbox data/inbox/weekly --out reports/ticker_scan

Writes <out>.json (everything) and <out>.md (the readable setups list). HYPOTHETICAL backtests; not advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from swing_study import load  # noqa: E402

from ledger.scan import scan, setups_markdown  # noqa: E402
from ledger.swing import SwingParams  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", required=True)
    ap.add_argument("--out", required=True, help="path without extension")
    ap.add_argument("--since", default="2010-01-01")
    ap.add_argument("--holdout-weeks", type=int, default=104)
    a = ap.parse_args()
    inbox = Path(a.inbox)
    data = {}
    for f in sorted(inbox.glob("weekly_*.json")):
        sym = f.stem.removeprefix("weekly_").upper()
        try:
            data[sym] = [b for b in load(inbox, sym) if b.d.isoformat() >= a.since]
        except (ValueError, KeyError) as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
    res = scan(data, SwingParams(), holdout_bars=a.holdout_weeks)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    md = setups_markdown(res)
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

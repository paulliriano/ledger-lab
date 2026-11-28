"""Weekly paper leaderboard: every strategy trades its own fake $200 from the forward start date.

    PYTHONPATH=src python scripts/shadow_books.py --inbox data/inbox/weekly --out reports/shadow_leaderboard

Writes <out>.json and <out>.md and prints the table. PAPER only.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from swing_study import load  # noqa: E402

from ledger.shadow import FORWARD_START, leaderboard, markdown  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", required=True)
    ap.add_argument("--out", required=True, help="path without extension")
    ap.add_argument("--start", default=FORWARD_START.isoformat())
    ap.add_argument("--since", default="2010-01-01", help="history kept for indicator warm-up")
    a = ap.parse_args()
    inbox = Path(a.inbox)
    data = {}
    for f in sorted(inbox.glob("weekly_*.json")):
        sym = f.stem.removeprefix("weekly_").upper()
        try:
            data[sym] = [b for b in load(inbox, sym) if b.d.isoformat() >= a.since]
        except (ValueError, KeyError) as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
    lb = leaderboard(data, start=date.fromisoformat(a.start))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(lb, indent=1), encoding="utf-8")
    md = markdown(lb)
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

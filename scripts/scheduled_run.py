"""Entry point for scheduled cloud runs. Run from the unpacked repo root with PYTHONPATH=src.

    python3 scripts/scheduled_run.py unpack  --download dl --state state
    python3 scripts/scheduled_run.py eod     --inbox inbox --out out --state state
    python3 scripts/scheduled_run.py weekly  --out out --state state
    python3 scripts/scheduled_run.py pack    --out out --upload up --state state
    python3 scripts/scheduled_run.py watchlist --out out --upload up

Every subcommand prints one JSON line so the calling agent can act on it without interpreting prose.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["unpack", "eod", "weekly", "pack", "watchlist"])
    ap.add_argument("--download", default="dl")
    ap.add_argument("--inbox", default="inbox")
    ap.add_argument("--out", default="out")
    ap.add_argument("--upload", default="up")
    ap.add_argument("--state", default="state")
    ap.add_argument("--dry-run", action="store_true", help="pack: label the snapshot so real runs never start from it")
    a = ap.parse_args()
    state = Path(a.state).resolve()
    os.environ["LEDGER_STATE_DIR"] = str(state)  # before importing ledger modules that read it

    from ledger import pipeline, runtime

    if a.cmd == "unpack":
        print(json.dumps(runtime.unpack(Path(a.download), Path.cwd(), state)))
    elif a.cmd == "eod":
        run = pipeline.run_eod(Path(a.inbox), Path(a.out))
        print(
            json.dumps(
                {
                    k: run.get(k)
                    for k in ("run_id", "status", "reason", "sources_failed", "alerts_new", "notify", "orders_queued")
                }
                | {
                    "orders_executed": [
                        {k: o.get(k) for k in ("symbol", "side", "usd", "status")}
                        for o in run.get("orders_executed", [])
                    ]
                }
            )
        )
    elif a.cmd == "weekly":
        print(json.dumps(pipeline.run_weekly(Path(a.out))))
    elif a.cmd == "pack":
        print(
            json.dumps(
                {
                    "writes": runtime.pack(state, Path(a.out), Path(a.upload), dry_run=a.dry_run),
                    "manifest": str(Path(a.upload) / "manifest.json"),
                }
            )
        )
    elif a.cmd == "watchlist":
        snap = json.loads((Path(a.out) / "snapshot.json").read_text())
        rows = [
            {
                "symbol": i["symbol"],
                "price": i["price"],
                "pre_close": i["prev_close"],
                "latest_trading_day": i["latest_trading_day"],
                "bucket": i["bucket"],
            }
            for i in snap["quotes"]["items"]
        ]
        Path(a.upload).mkdir(parents=True, exist_ok=True)
        f = Path(a.upload) / "watchlist_quotes.json"
        f.write_text(json.dumps(rows))
        print(json.dumps({"file": str(f), "rows": len(rows)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

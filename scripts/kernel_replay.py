"""Replay the Ledger Brain kernel on SPY's real weekly bars and print the log tail and the paper book.

    PYTHONPATH=src python3 scripts/kernel_replay.py [--since 2020-01-01] [--wed-print 761.25]

Data: data/inbox/weekly/weekly_SPY.json (Alpha Vantage weekly adjusted, raw closes for the line, like the live plan).
--wed-print adds this week's unfinished bar, to show it is dropped. PAPER only; nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

from ledger.kernel import State, Week, run_tick


def weeks(path: Path) -> list[tuple[str, float, float]]:
    rows = json.loads(path.read_text(encoding="utf-8"))["result"].strip().splitlines()[1:]
    out = [(r.split(",")[0], float(r.split(",")[1]), float(r.split(",")[4])) for r in rows]
    return sorted(out)  # (friday, open, close), oldest first


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2020-01-01")
    ap.add_argument("--wed-print", type=float, default=None)
    a = ap.parse_args()
    bars = weeks(Path("data/inbox/weekly/weekly_SPY.json"))
    st = State(kill_file=Path(tempfile.mkdtemp()) / "KILL_SWITCH")
    closes: list[float] = []
    first_open = None
    for friday, o, c in bars:
        closes.append(c)
        line = sum(closes[-40:]) / 40 if len(closes) >= 40 else None
        if friday < a.since:
            st.decision = st.pending = None if line is None else ("LONG" if c > line else "CASH")
            st.last_friday = friday
            continue
        first_open = first_open or o
        monday = (date.fromisoformat(friday) - timedelta(days=4)).isoformat()
        run_tick(st, Week(monday, friday, o, c, line, True), at=friday)
    last_fri, _, last_close = bars[-1]
    if a.wed_print:
        nxt = (date.fromisoformat(last_fri) + timedelta(days=7)).isoformat()
        run_tick(st, Week("this week", nxt, a.wed_print, a.wed_print, None, False), at="midweek")
    for row in st.log[-24:]:
        print(*row, sep=" | ")
    equity = st.cash + st.shares * last_close
    buys = sum(1 for o in st.orders.values() if o["side"] == "buy")
    hold = 200 * last_close / (first_open or last_close)
    print(f"\nsince {a.since}: kernel paper $200 -> ${equity:.2f} ({buys} buys, {len(st.orders)} orders); "
          f"holding -> ${hold:.2f} (price only, no dividends). Decision now: {st.decision}. Ticks: {st.seq}.")
    holes = [s for s in range(1, st.seq + 1) if [x for x in st.log if x[0] == s].__len__() != 8]
    print("sequence check:", "no holes, 8 lines per tick" if not holes else f"BROKEN at {holes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

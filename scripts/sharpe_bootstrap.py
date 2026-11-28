"""Is Trend 40-week's Sharpe edge over holding SPY real? Block bootstrap of the Sharpe difference.

    PYTHONPATH=src python3 scripts/sharpe_bootstrap.py

Daily returns, dividend-adjusted, trend fills at the next open, 5 bp a side; 2,000 resamples of 20-day blocks,
seed 7 (fixed before running). Prints the difference and a 95% interval per window. HYPOTHETICAL.
"""

from __future__ import annotations

import math
import random
from datetime import date
from pathlib import Path

from ledger.daily_lab import RULES, load_csv, run

WINDOWS = [
    ("SPY 2001-2015", "data/daily/SPY_2000_2016_qstrader.csv", date(2001, 1, 1), date(2015, 12, 31)),
    ("SPY 2019-2026", "data/daily/SPY_2019_2026_brownbear.csv", date(2019, 1, 1), None),
]


def rets(curve: list[float]) -> list[float]:
    return [curve[i] / curve[i - 1] - 1 for i in range(1, len(curve))]


def sharpe(r: list[float]) -> float:
    mu = sum(r) / len(r)
    sd = math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1))
    return mu / sd * math.sqrt(252)


def main() -> int:
    rng = random.Random(7)
    for name, path, s0, s1 in WINDOWS:
        bars = load_csv(Path(path), adjusted=True)
        t = run(bars, RULES["trend40w"](bars), "open", 5, s0, s1, min_days=1)
        h = run(bars, RULES["buy_hold"](bars), "close", 5, s0, s1, min_days=1)
        assert t and h
        rt, rh = rets(t.curve), rets(h.curve)
        n = min(len(rt), len(rh))
        rt, rh = rt[-n:], rh[-n:]
        diffs = []
        for _ in range(2000):
            idx: list[int] = []
            while len(idx) < n:
                k = rng.randrange(0, n - 20)
                idx.extend(range(k, k + 20))
            idx = idx[:n]
            diffs.append(sharpe([rt[i] for i in idx]) - sharpe([rh[i] for i in idx]))
        diffs.sort()
        print(
            f"{name}: days {n}, trades {len(t.trades)}, Sharpe trend {sharpe(rt):.2f} hold {sharpe(rh):.2f}, "
            f"95% CI of the difference [{diffs[50]:+.2f}, {diffs[1949]:+.2f}], "
            f"share <= 0: {sum(d <= 0 for d in diffs) / 2000:.0%}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

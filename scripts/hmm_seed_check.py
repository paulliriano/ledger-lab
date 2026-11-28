"""Robustness check for the 3-state HMM: 4 random seeds x 2 refit speeds.

    PYTHONPATH=src python3 scripts/hmm_seed_check.py
"""

import sys
from datetime import date

sys.path.insert(0, "scripts")
from hmm_regime_study import D, load, to_rule, walk_forward

from ledger.daily_lab import metrics, run

for era, path, start, end in [
    ("2004-15", D / "SPY_2000_2016_qstrader.csv", date(2004, 1, 1), date(2015, 12, 31)),
    ("2022-26", D / "SPY_2019_2026_brownbear.csv", date(2022, 1, 1), None),
]:
    bars, vol = load(path)
    for seed in (1, 2, 3, 4):
        for refit in (21, 63):
            m = metrics(
                run(bars, to_rule(walk_forward(bars, vol, 3, start, refit=refit, seed=seed)), "open", 5, start, end)
            )
            print(
                era,
                "seed",
                seed,
                "refit",
                refit,
                f"{m['cagr']:+.1%} sh {m['sharpe']} dd {m['max_drawdown']:.1%} n {m['trades']}",
                flush=True,
            )

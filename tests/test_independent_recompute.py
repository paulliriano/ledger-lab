"""Re-derive the headline backtest rows from the raw CSV with a separate, deliberately naive implementation
(no ledger imports in the math) and require the published study to agree. Guards against report drift."""

from __future__ import annotations

import csv
import math

from ledger.config import ROOT
from ledger.data.csv_provider import load_adjusted_closes
from ledger.study import run_study


def _naive() -> dict[str, tuple[float, float, float]]:
    lines = [ln for ln in (ROOT / "data/fixtures/SPY_monthly_adjusted.csv").open() if not ln.startswith("#")]
    rows = sorted(csv.DictReader(lines), key=lambda r: r["date"])[:-1]  # drop the partial month
    p = [float(r["adj_close"]) for r in rows]
    n = 307
    off = len(p) - n

    def stats(r: list[float]) -> tuple[float, float, float]:
        eq = peak = 1.0
        dd = 0.0
        for x in r:
            eq *= 1 + x
            peak = max(peak, eq)
            dd = min(dd, eq / peak - 1)
        m = sum(r) / len(r)
        v = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(12)
        return eq ** (12 / len(r)) - 1, m * 12 / v, dd

    def rule(on: object) -> list[float]:
        out, prev = [], 0.0
        for i in range(off, len(p)):
            w = 1.0 if on(i - 1) else 0.0  # type: ignore[operator]
            out.append(w * (p[i] / p[i - 1] - 1) - abs(w - prev) * 0.0003)
            prev = w
        return out

    return {
        "buy and hold": stats([p[i] / p[i - 1] - 1 for i in range(off, len(p))]),
        "SMA 10m trend": stats(rule(lambda t: p[t] > sum(p[t - 9 : t + 1]) / 10)),
        "holdout buy and hold": stats([p[i] / p[i - 1] - 1 for i in range(len(p) - 36, len(p))]),
    }


def test_study_full_period_matches_naive_recompute() -> None:
    st = run_study(load_adjusted_closes(ROOT / "data/fixtures/SPY_monthly_adjusted.csv")[:-1])
    card = st.scorecard()
    rows = {r["strategy"]: r for r in card if r["period"] == "Full history"}
    rows["holdout buy and hold"] = next(
        r for r in card if r["period"] == "Locked holdout" and r["strategy"] == "Buy and hold SPY"
    )
    rows["buy and hold"] = rows["Buy and hold SPY"]
    for name, (cagr, sharpe, mdd) in _naive().items():
        r = rows[name]
        assert r["periods"] == (36 if name.startswith("holdout") else 307)
        assert abs(r["cagr"] - cagr) < 0.0015, name  # buy-and-hold's single entry cost is the only difference
        assert abs(r["sharpe"] - sharpe) < 0.01, name
        assert abs(r["max_drawdown"] - mdd) < 0.002, name

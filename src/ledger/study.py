"""The SPY trend-filter study: one function computes every number; reports, dashboard files and
tests all read from its output, so a report can never disagree with its own metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ledger import backtest as bt

WARMUP = 14  # longest look-back in the grid; every run starts here so all rows cover the same months
SENS_LENGTHS = (4, 6, 8, 10, 12, 14)
GRID_LENGTHS = (6, 8, 10, 12)


@dataclass
class Gate:
    name: str
    passed: bool
    in_sample: bool = False  # informational only; never counts toward a PASS


@dataclass
class Study:
    first_return_month: str
    last_month: str
    full: list[bt.Result]
    sensitivity: list[bt.Result]
    cash: list[bt.Result]
    wf: bt.WalkForward
    oos: dict[str, float]
    oos_bh: dict[str, float]
    gates: list[Gate] = field(default_factory=list)
    verdict: str = ""
    verdict_code: str = ""  # CANDIDATE | REJECTED_NO_EDGE | REJECTED_RETURN_KEEP_RISK

    def scorecard(self) -> list[dict[str, Any]]:
        """Rows for the dashboard / review packet. Every value comes straight from metrics()."""

        def row(period: str, strategy: str, window: str, m: dict[str, float]) -> dict[str, Any]:
            return {
                "period": period,
                "strategy": strategy,
                "window": window,
                "cagr": round(m["cagr"], 4),
                "vol": round(m["vol"], 4),
                "sharpe": round(m["sharpe_rf0"], 2),
                "max_drawdown": round(m["max_drawdown"], 4),
                "time_in_market": round(m["exposure"], 3),
                "trades": int(m["trades"]),
                "periods": int(m["periods"]),
            }

        h = self.wf.holdout
        full_w = f"{self.first_return_month} to {self.last_month}"
        oos_w = f"{_next_month(self.wf.oos_start)} to {_month(self.wf.oos_end)}"
        hold_w = f"{_next_month(h['start'])} to {_month(h['end'])}"
        return [
            row("Full history", "Buy and hold SPY", full_w, self.full[0].metrics),
            row("Full history", "SMA 10m trend", full_w, self.full[1].metrics),
            row("Out of sample", "Buy and hold SPY", oos_w, self.oos_bh),
            row("Out of sample", "Walk-forward trend", oos_w, self.oos),
            row("Locked holdout", "Buy and hold SPY", hold_w, h["buy_and_hold"]),
            row("Locked holdout", f"{h['chosen']} trend", hold_w, h["strategy"]),
        ]


def _month(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%b %Y")


def _next_month(iso: str) -> str:
    d = date.fromisoformat(iso)
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return date(y, m, 1).strftime("%b %Y")


def run_study(series: list[tuple[date, float]], costs: bt.Costs | None = None) -> Study:
    costs = costs or bt.Costs()
    full = [
        bt.run(series, s, name=n, costs=costs, start_index=WARMUP)
        for n, s in (
            ("buy and hold", bt.buy_and_hold()),
            ("SMA 10m trend", bt.sma_trend(10)),
            ("12m abs momentum", bt.abs_momentum(12)),
        )
    ]
    sens = [bt.run(series, bt.sma_trend(n), name=f"SMA {n}m", costs=costs, start_index=WARMUP) for n in SENS_LENGTHS]
    cash = [
        bt.run(
            series, bt.sma_trend(10), name=f"SMA 10m, cash {r:.0%}", costs=costs, start_index=WARMUP, cash_rate_annual=r
        )
        for r in (0.0, 0.02, 0.03)
    ]
    wf = bt.walk_forward(
        series,
        {f"SMA {n}m": bt.sma_trend(n) for n in GRID_LENGTHS},
        train=120,
        test=36,
        holdout=36,
        costs=costs,
        warmup=WARMUP,
    )
    oos = bt.metrics(wf.oos_returns, wf.oos_weights, 12)
    oos_bh = bt.metrics(wf.oos_bh_returns, wf.oos_bh_weights, 12)
    h = wf.holdout
    bh_full = full[0].metrics
    robust = sum(1 for r in sens if r.metrics["sharpe_rf0"] > bh_full["sharpe_rf0"])
    gates = [
        Gate("Beats buy-and-hold Sharpe out of sample", oos["sharpe_rf0"] > oos_bh["sharpe_rf0"]),
        Gate("Beats buy-and-hold yearly return out of sample", oos["cagr"] > oos_bh["cagr"]),
        Gate(
            "Beats buy-and-hold Sharpe in the locked holdout",
            h["strategy"]["sharpe_rf0"] > h["buy_and_hold"]["sharpe_rf0"],
        ),
        Gate(
            "Cuts the worst drop by at least a third OUT OF SAMPLE",
            oos["max_drawdown"] > oos_bh["max_drawdown"] * 2 / 3,
        ),
        Gate(
            f"In-sample only: {robust}/{len(sens)} SMA lengths beat buy-and-hold full-history Sharpe",
            robust >= len(sens) * 2 / 3,
            in_sample=True,
        ),
        Gate(
            "In-sample only: SMA 10m cut the full-history worst drop by at least a third",
            full[1].metrics["max_drawdown"] > bh_full["max_drawdown"] * 2 / 3,
            in_sample=True,
        ),
    ]
    st = Study(
        _next_month(series[WARMUP][0].isoformat()),
        _month(series[-1][0].isoformat()),
        full,
        sens,
        cash,
        wf,
        oos,
        oos_bh,
        gates,
    )
    beats = all(g.passed for g in gates[:3])
    if beats:
        st.verdict_code = "CANDIDATE"
        st.verdict = (
            "Candidate for forward paper testing: it cleared the out-of-sample and holdout gates. "
            "Not permission to trade real money."
        )
    elif gates[3].passed:
        st.verdict_code = "REJECTED_RETURN_KEEP_RISK"
        st.verdict = (
            "Rejected as a way to beat the market (it trailed buy and hold out of sample and in the "
            "holdout), but it did cut the worst drop out of sample, so it stays on file as a risk "
            "indicator for research."
        )
    else:
        st.verdict_code = "REJECTED_NO_EDGE"
        st.verdict = (
            "Rejected. It trailed buy and hold out of sample and in the holdout, and its out-of-sample "
            "worst drop was not meaningfully smaller. The big drawdown cut in the full history comes "
            "from 2008, inside the in-sample years, so it is not evidence. Not used as a signal."
        )
    st.gates = gates
    return st

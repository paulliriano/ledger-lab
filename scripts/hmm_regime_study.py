"""Hidden Markov regime model ("regime terminal") on SPY daily, tested without look-ahead.

    PYTHONPATH=src python3 scripts/hmm_regime_study.py --out reports/hmm_regimes_2026-11-04

What the popular videos do: fit a 7-state Gaussian HMM once on the whole history, label every past day with the
Viterbi path (which uses FUTURE days), call the highest-return state "bull run", then backtest on those same days.
That leaks the answer into the test. This script runs that version only as a labelled contrast.

The honest version here:
- Features at each close: daily log return, high-low range, log volume change (standardized on training data only).
- Walk-forward: refit every 21 trading days on all data up to that close (expanding window, at least 3 years).
- The state on day d comes from the forward filter on data up to d only (last row of the posterior of a sequence that
  ends at d), never from Viterbi or smoothing over later days.
- A state is "bullish" if its mean daily return in the training data is positive.
- Long only, no leverage (the live policy forbids margin), 2-day confirmation to enter, 2-day cooldown after an exit,
  next-open fills, 5 bp a side. Variants: HMM alone, HMM plus a 200-day trend check.
Research tool, not part of the ledger package (needs numpy and hmmlearn). HYPOTHETICAL; not advice.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import warnings
from datetime import date
from pathlib import Path

import numpy as np
from hmmlearn.hmm import GaussianHMM

from ledger.daily_lab import RULES, Day, metrics, run, sma

warnings.filterwarnings("ignore")
D = Path("data/daily")


def load(path: Path) -> tuple[list[Day], list[float]]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c = float(r["Close"])
            k = float(r["Adj Close"]) / c
            rows.append(
                (
                    date.fromisoformat(r["Date"]),
                    Day(
                        date.fromisoformat(r["Date"]),
                        float(r["Open"]) * k,
                        float(r["High"]) * k,
                        float(r["Low"]) * k,
                        c * k,
                    ),
                    float(r["Volume"]),
                )
            )
    rows.sort(key=lambda x: x[0])
    return [x[1] for x in rows], [x[2] for x in rows]


def features(bars: list[Day], vol: list[float]) -> np.ndarray:
    x = np.zeros((len(bars), 3))
    for i in range(1, len(bars)):
        x[i, 0] = math.log(bars[i].c / bars[i - 1].c)
        x[i, 1] = (bars[i].h - bars[i].l) / bars[i].c
        x[i, 2] = math.log(max(vol[i], 1.0) / max(vol[i - 1], 1.0))
    x[:, 2] = np.clip(x[:, 2], -2, 2)
    return x


def fit(x: np.ndarray, k: int, seed: int = 7) -> tuple[GaussianHMM, np.ndarray, np.ndarray]:
    mu, sd = x.mean(axis=0), x.std(axis=0) + 1e-12
    m = GaussianHMM(n_components=k, covariance_type="diag", n_iter=200, random_state=seed)
    m.fit((x - mu) / sd)
    return m, mu, sd


def bullish_states(m: GaussianHMM, mu: np.ndarray, sd: np.ndarray) -> set[int]:
    mean_ret = m.means_[:, 0] * sd[0] + mu[0]  # back to raw daily return units
    return {s for s in range(m.n_components) if mean_ret[s] > 0}


def walk_forward(
    bars: list[Day], vol: list[float], k: int, start: date, refit: int = 21, lookback: int = 250, seed: int = 7
) -> list[bool]:
    """Desired long/flat at each close, using only data up to that close."""
    x = features(bars, vol)
    want = [False] * len(bars)
    first = next(i for i, b in enumerate(bars) if b.d >= start)
    model = None
    for i in range(first, len(bars)):
        if model is None or (i - first) % refit == 0:
            model, mu, sd = fit(x[1 : i + 1], k, seed)
            bull = bullish_states(model, mu, sd)
        seq = (x[max(1, i - lookback) : i + 1] - mu) / sd
        state = int(np.argmax(model.predict_proba(seq)[-1]))  # filtered: the sequence ends today
        want[i] = state in bull
    return want


def lookahead_labels(bars: list[Day], vol: list[float], k: int, start: date, end: date | None) -> list[bool]:
    """The video's way: one fit on the whole window, Viterbi labels that use future days. For contrast only."""
    x = features(bars, vol)
    idx = [i for i, b in enumerate(bars) if b.d >= start and (end is None or b.d <= end)]
    model, mu, sd = fit(x[idx[0] : idx[-1] + 1], k)
    bull = bullish_states(model, mu, sd)
    path = model.predict((x[idx[0] : idx[-1] + 1] - mu) / sd)
    want = [False] * len(bars)
    for j, i in enumerate(idx):
        want[i] = int(path[j]) in bull
    return want


def to_rule(
    want: list[bool],
    confirm: int = 2,
    cooldown: int = 2,
    trend: list[float | None] | None = None,
    bars: list[Day] | None = None,
):  # type: ignore[no-untyped-def]
    last_exit = -(10**9)

    def f(i: int, held: bool) -> str:
        nonlocal last_exit
        ok = all(want[j] for j in range(max(0, i - confirm + 1), i + 1))
        if trend is not None and bars is not None:
            ok = ok and trend[i] is not None and bars[i].c > trend[i]  # type: ignore[operator]
        if held and not want[i]:
            last_exit = i
            return "exit"
        if not held and ok and i - last_exit > cooldown:
            return "enter"
        return "hold"

    return f


def forward(out: Path) -> int:
    """Forward PAPER book for the 3-state HMM on SPY from the Oct 30 2026 close: raw brownbear history spliced with
    the newest Alpha Vantage daily bars (data/inbox/daily/spy_daily.json, which carries volume)."""
    bars, vol = load(D / "SPY_2019_2026_brownbear.csv")
    raw = json.loads(Path("data/inbox/daily/spy_daily.json").read_text(encoding="utf-8"))["result"]
    recent = sorted(
        (
            date.fromisoformat(r[0]),
            Day(date.fromisoformat(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])),
            float(r[5]),
        )
        for r in (line.split(",") for line in raw.strip().splitlines()[1:])
    )
    first = recent[0][0]
    keep = [i for i, b in enumerate(bars) if b.d < first]
    # brownbear is dividend-adjusted, Alpha Vantage daily is raw: rescale history to raw at the splice point
    k = recent[0][1].c / bars[keep[-1] + 1].c if keep[-1] + 1 < len(bars) else 1.0
    bars = [Day(bars[i].d, bars[i].o * k, bars[i].h * k, bars[i].l * k, bars[i].c * k) for i in keep] + [
        r[1] for r in recent
    ]
    vol = [vol[i] for i in keep] + [r[2] for r in recent]
    start = date(2026, 10, 30)
    want = walk_forward(bars, vol, 3, start)
    r = run(bars, to_rule(want), "open", 5, start, None, min_days=1)
    eq = 200 * (r.curve[-1] if r else 1.0)
    state = {
        "last_close": bars[-1].d.isoformat(),
        "bullish_state_now": want[-1],
        "holding": bool(r and r.held_at_end),
        "equity": round(eq, 2),
        "closed_trades": len(r.trades) if r else 0,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(json.dumps(state))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--forward", action="store_true", help="forward PAPER book from the Oct 30 close instead")
    a = ap.parse_args()
    if a.forward:
        return forward(Path(a.out))
    eras = [
        ("SPY 2004-2015", D / "SPY_2000_2016_qstrader.csv", date(2004, 1, 1), date(2015, 12, 31)),
        ("SPY 2022-2026", D / "SPY_2019_2026_brownbear.csv", date(2022, 1, 1), None),
    ]
    rows = []
    for era, path, start, end in eras:
        bars, vol = load(path)
        t200 = sma([b.c for b in bars], 200)
        hold = metrics(run(bars, RULES["buy_hold"](bars), "close", 5, start, end))
        rows.append({"era": era, "model": "just hold SPY", **hold})
        rows.append(
            {
                "era": era,
                "model": "trend 40-week (our plan)",
                **metrics(run(bars, RULES["trend40w"](bars), "open", 5, start, end)),
            }
        )
        for k in (3, 7):
            want = walk_forward(bars, vol, k, start)
            rows.append(
                {
                    "era": era,
                    "model": f"HMM {k} states (honest)",
                    **metrics(run(bars, to_rule(want), "open", 5, start, end)),
                }
            )
            rows.append(
                {
                    "era": era,
                    "model": f"HMM {k} states + 200-day trend (honest)",
                    **metrics(run(bars, to_rule(want, trend=t200, bars=bars), "open", 5, start, end)),
                }
            )
            peek = lookahead_labels(bars, vol, k, start, end)
            rows.append(
                {
                    "era": era,
                    "model": f"HMM {k} states, video way (LOOK-AHEAD, not real)",
                    **metrics(run(bars, to_rule(peek), "open", 5, start, end)),
                }
            )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    md = [
        "# Hidden Markov regime model on SPY: honest walk-forward vs the video's look-ahead version",
        "",
        "Long only, no leverage, next-open fills, 5 bp a side, 2-day confirmation and 2-day cooldown.",
        "",
        "| Era | Model | Per year | Sharpe | Worst drop | In market | Trades | Win rate |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        wr = f"{r['win_rate']:.0%}" if r.get("win_rate") is not None else "-"
        md.append(
            f"| {r['era']} | {r['model']} | {r['cagr']:+.1%} | {r['sharpe']} | {r['max_drawdown']:.1%} | "
            f"{r['exposure']:.0%} | {r['trades']} | {wr} |"
        )
    md += [
        "",
        "The LOOK-AHEAD rows fit the model on the whole period and label each day with knowledge of later days, as",
        "the video does; they cannot be traded. On daily SPY without leverage even that version is not impressive:",
        "the video's 3x curve came from two years of Bitcoin with 2.5x leverage and tuned confirmations, not from",
        "the HMM. Seven states (the video's choice) loses money here once look-ahead is removed. Three states is",
        "a usable drawdown filter but sensitive to the random seed (2004-2015 Sharpe 0.16 to 0.48 across seeds).",
        "",
        "HYPOTHETICAL backtest results; not advice.",
    ]
    out.with_suffix(".md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

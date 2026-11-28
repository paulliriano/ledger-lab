"""Ticker scan: which tickers does a VALIDATED weekly swing rule work on, and which have a setup right now?

Built to avoid the classic scan trap. Test 7 rules on 50 tickers and keep the best-looking pairs, and you get 350
tries. Some of them will look great by pure luck. So:

1. The rule is picked ONCE for the whole universe, on the in-sample years only (``swing.study``), and must then beat
   equal-weight buy-and-hold on the locked holdout. If it fails there, the scan says so and lists no setups.
2. Per ticker, the SAME rule (no per-ticker tuning) is scored in sample and on the holdout. A ticker is a "fit" only
   if the rule beat holding that ticker on risk-adjusted terms in BOTH windows, with enough trades.
3. The report states how many fits luck alone would produce, so a handful of fits is read with that in mind.
4. Setups are fresh signals at the last weekly close on fit tickers, sized with the live limits ($50 max, $5 risk).
   A setup is a candidate for Paul to approve through ``ledger live-check``, never an order.

HYPOTHETICAL backtests on adjusted weekly bars with a cost model; not advice.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from ledger.swing import (
    DEFAULT_GRID,
    OHLC,
    Candidate,
    SwingParams,
    atr,
    benchmark_params,
    position_size,
    rule_buy_hold,
    simulate,
    study,
)

MIN_TRADES_PER_WINDOW = 3
CAVEATS = (
    "Survivorship and selection bias: the list was picked knowing which companies exist and matter TODAY "
    "(NVDA, PLTR, HOOD...). Companies that faded or were delisted are missing, so history looks better than it was.",
    "Weekly bars: the backtest assumes a resting stop fills at the stop price inside the week (or at the open on a "
    "gap). A fractional position is only watched at the daily close and sold the next morning, which can be worse.",
    "Costs: 10 bp per side is assumed. Small fractional orders and fast markets can cost more.",
    "No earnings filter in the backtest: live buys are blocked within 7 days of earnings, so live trades differ.",
    "Two years of holdout is a short window: one market regime (mostly rising) can flatter trend rules.",
)


def trim_partial_weeks(data: dict[str, list[OHLC]]) -> tuple[dict[str, list[OHLC]], list[str]]:
    """Drop an unfinished last week and name the tickers that are behind the newest weekly close.

    A file pulled mid-week ends on that weekday (Wed Oct 28) while files pulled after Friday's close end on Fri Oct
    30. Cross-sectional rules rank tickers by date, so an unfinished bar would be ranked against a handful of other
    unfinished bars instead of the whole list. The unfinished bar is dropped; the ticker keeps its full history up to
    the previous finished week, but it is stale: no setup can be built on it until it is re-pulled."""
    nonempty = [b for b in data.values() if b]
    if not nonempty:
        return data, []
    as_of = max(b[-1].d for b in nonempty)
    out: dict[str, list[OHLC]] = {}
    stale: list[str] = []
    for s, bars in data.items():
        if bars and bars[-1].d < as_of:
            stale.append(s)
            if (as_of - bars[-1].d).days < 7:
                bars = bars[:-1]
        out[s] = bars
    return out, sorted(stale)


def _by_label(label: str) -> Candidate:
    for c in DEFAULT_GRID:
        if c.label == label:
            return c
    raise KeyError(label)


def _score(
    sym: str,
    bars: list[OHLC],
    cand: Candidate,
    p: SwingParams,
    split: date,
    universe: dict[str, list[OHLC]] | None = None,
) -> dict[str, Any]:
    """The universe-level rule vs simply holding this one ticker, before and after the split."""
    one = {sym: bars}
    single = replace(p, capital=p.max_position_usd)  # one ticker gets one position's worth of money
    bh = benchmark_params(single, 1)
    out: dict[str, Any] = {}
    for win, start, end in (("in_sample", None, split), ("holdout", split, None)):
        r = simulate(one, cand.factory_for(sym, universe or one), single, start=start, end=end).metrics()
        b = simulate(one, rule_buy_hold, bh, start=start, end=end).metrics()
        out[win] = {
            "rule": {k: r.get(k) for k in ("cagr", "sharpe", "max_drawdown", "trades", "win_rate", "avg_r")},
            "buy_hold": {k: b.get(k) for k in ("cagr", "sharpe", "max_drawdown")},
            "beat": (r.get("sharpe") or 0) > (b.get("sharpe") or 0) and (r.get("trades") or 0) >= MIN_TRADES_PER_WINDOW,
        }
    out["fit"] = out["in_sample"]["beat"] and out["holdout"]["beat"]
    return out


def _setup(
    sym: str, bars: list[OHLC], cand: Candidate, p: SwingParams, universe: dict[str, list[OHLC]] | None = None
) -> dict[str, Any]:
    """Signal state at the LAST weekly close (the simulator never decides on the last bar: no next open yet)."""
    universe = universe or {sym: bars}
    sim = simulate({sym: bars}, cand.factory_for(sym, universe), p)
    held = sym in sim.open_positions
    decision = cand.rule_for(sym, universe)(bars, held)
    last = bars[-1]
    a = atr(bars, p.atr_n)[-1]
    if held:
        t = sim.open_positions[sym]
        return {
            "state": "IN_TRADE" if decision != "exit" else "EXIT_SIGNAL",
            "since": t.entry_d.isoformat(),
            "entry_px": round(t.entry_px, 2),
            "stop": round(t.stop, 2),
            "last_close": last.c,
            "note": "the rule is already long; a late entry gets a worse price than the backtest assumed"
            if decision != "exit"
            else "the rule says exit at the next open",
        }
    if decision != "enter" or not a:
        return {"state": "NO_SIGNAL", "last_close": last.c}
    qty = position_size(last.c, a, p.capital, p)
    stop = last.c - p.stop_atr * a
    whole = int(qty)  # Robinhood stop orders need whole shares
    return {
        "state": "NEW_SETUP",
        "signal_week": last.d.isoformat(),
        "ref_price": last.c,
        "atr": round(a, 2),
        "stop": round(stop, 2),
        "stop_pct": round(100 * (stop / last.c - 1), 1),
        "shares": round(qty, 4),
        "usd": round(qty * last.c, 2),
        "risk_usd": round(qty * (last.c - stop), 2),
        "limit_hint": round(last.c * 1.02, 2),
        "resting_stop": whole >= 1,
        "note": "buy only near the reference price (limit about 2% above it); skip if it gaps far past that. "
        + (
            f"Buy {whole} whole share(s) so Robinhood can hold the stop order."
            if whole >= 1
            else "Fractional only: Robinhood can't hold a stop on it, so the nightly stop watch checks it at the "
            "close and you sell the next morning if it's hit (looser than the backtest assumes)."
        ),
    }


def scan(
    data: dict[str, list[OHLC]], p: SwingParams | None = None, holdout_bars: int = 104, min_bars: int = 260
) -> dict[str, Any]:
    p = p or SwingParams()
    as_of = max((b[-1].d for b in data.values() if b), default=None)
    data, stale = trim_partial_weeks(data)
    usable = {s: b for s, b in data.items() if len(b) >= min_bars}
    skipped = sorted(set(data) - set(usable))
    if len(usable) < 3:
        raise ValueError(f"need at least 3 tickers with {min_bars}+ weekly bars, have {len(usable)}")
    universe = study(usable, p, holdout_bars=holdout_bars)
    cand = _by_label(universe["picked"])
    split = date.fromisoformat(universe["split"])
    per = {s: _score(s, b, cand, p, split, usable) for s, b in sorted(usable.items())}
    fits = [s for s, r in per.items() if r["fit"]]
    rule_passed = universe["verdict"] == "PAPER_CANDIDATE"
    # a stale ticker's last bar is an older week: a "setup" there would be a week late, so none is built
    setups = {s: _setup(s, usable[s], cand, p, usable) for s in fits if s not in stale} if rule_passed else {}
    # if a ticker beats buy-and-hold in each window with probability ~0.5 by chance, ~25% pass both by luck
    expected_by_luck = round(0.25 * len(per), 1)
    mc = monte_carlo([t["r"] for t in universe["trades_holdout"]], p.risk_per_trade_usd)
    return {
        "as_of": (as_of or max(b[-1].d for b in usable.values())).isoformat(),
        "stale": stale,
        "stale_fits": [s for s in fits if s in stale],
        "tickers_tested": len(usable),
        "tickers_skipped_short_history": skipped,
        "rule": cand.label,
        "rule_verdict": universe["verdict"],
        "universe_holdout": universe["holdout"],
        "split": universe["split"],
        "fits": fits,
        "fits_expected_by_luck_alone": expected_by_luck,
        "per_ticker": per,
        "setups": setups,
        "monte_carlo": mc,
        "limits": {"max_position_usd": p.max_position_usd, "risk_per_trade_usd": p.risk_per_trade_usd},
        "caveats": CAVEATS,
        "warning": (
            "The universe rule FAILED its holdout: no setups are listed. Keep it on paper."
            if not rule_passed
            else (
                f"{len(fits)} fits vs about {expected_by_luck} expected from luck alone. "
                "Treat setups as paper-first candidates; every live order still goes through ledger live-check."
            )
        ),
    }


def _mc_line(mc: dict[str, Any]) -> str:
    if "sims" not in mc:
        return f"- Monte Carlo: {mc.get('note', 'not run')}"
    return (
        f"- Monte Carlo ({mc['sims']:,} reshuffles of {mc['based_on_trades']} holdout trades, next "
        f"{mc['next_trades']} trades at $5 risk each): chance of losing money {mc['chance_of_losing_money']:.0%}, "
        f"median ${mc['median_usd']}, bad case ${mc['bad_case_usd_5pct']}, good case ${mc['good_case_usd_95pct']}, "
        f"deep drawdown ${mc['deep_drawdown_usd_5pct']}. Assumes the future looks like the past two years."
    )


def setups_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"# Ticker scan, weekly bars as of {res['as_of']}",
        "",
        f"- Tickers tested: {res['tickers_tested']} (skipped, too little history: "
        f"{', '.join(res['tickers_skipped_short_history']) or 'none'})",
        f"- Rule picked for the whole list (in sample only): `{res['rule']}` "
        f"-> holdout verdict **{res['rule_verdict']}**",
        f"- Tickers where that rule beat just holding, before AND after {res['split']}: "
        f"{', '.join(res['fits']) or 'none'} ({len(res['fits'])}; about {res['fits_expected_by_luck_alone']} "
        "would pass by luck alone)",
        f"- {res['warning']}",
        _mc_line(res.get("monte_carlo") or {}),
        (
            f"- STALE, last bar before {res['as_of']} (unfinished week dropped, no setup until re-pulled): "
            f"{', '.join(res['stale'])}"
            + (f". Stale fits to re-pull first: {', '.join(res['stale_fits'])}" if res.get("stale_fits") else "")
            if res.get("stale")
            else f"- Every ticker is current to {res['as_of']}."
        ),
        "",
        "## Setups at the last weekly close",
        "",
    ]
    new = {s: v for s, v in res["setups"].items() if v["state"] == "NEW_SETUP"}
    if not new:
        lines.append("None this week.")
    for s, v in sorted(new.items(), key=lambda kv: kv[1]["risk_usd"]):
        lines.append(
            f"- **{s}**: ref ${v['ref_price']:,.2f}, buy up to ${v['limit_hint']:,.2f}, size ${v['usd']:,.2f} "
            f"({v.get('shares', '?')} sh), stop ${v['stop']:,.2f} ({v['stop_pct']}%), risk ${v['risk_usd']:,.2f}, "
            + ("resting stop OK" if v.get("resting_stop") else "fractional: stop watched nightly only")
        )
    held = {s: v for s, v in res["setups"].items() if v["state"] in ("IN_TRADE", "EXIT_SIGNAL")}
    if held:
        lines += ["", "## Already in a trade per the rule (late entry, worse odds)", ""]
        for s, v in sorted(held.items()):
            lines.append(
                f"- {s}: {v['state']} since {v['since']}, rule stop ${v['stop']:,.2f}, last ${v['last_close']}"
            )
    lines += ["", "## Read these before trusting any number above", ""]
    lines += [f"- {c}" for c in res.get("caveats", CAVEATS)]
    lines += ["", "HYPOTHETICAL backtest results; not advice. Live orders only through `ledger live-check`."]
    return "\n".join(lines) + "\n"


def monte_carlo(
    r_multiples: list[float], risk_usd: float, n_trades: int = 20, sims: int = 10_000, seed: int = 7
) -> dict[str, Any]:
    """Reshuffle the holdout trades 10,000 times: what could the next ``n_trades`` trades look like?

    Each simulated run draws trades with replacement from the real holdout results (in R, where 1R = the planned
    risk per trade). It shows the spread of outcomes, not a forecast; it assumes the future looks like the holdout.
    """
    import random

    if len(r_multiples) < 5:
        return {"note": f"only {len(r_multiples)} holdout trades; too few to simulate honestly"}
    rng = random.Random(seed)
    totals, worst_dd = [], []
    for _ in range(sims):
        eq = peak = dd = 0.0
        for _ in range(n_trades):
            eq += rng.choice(r_multiples) * risk_usd
            peak = max(peak, eq)
            dd = min(dd, eq - peak)
        totals.append(eq)
        worst_dd.append(dd)
    totals.sort()
    worst_dd.sort()

    def pct(xs: list[float], q: float) -> float:
        return round(xs[int(q * (len(xs) - 1))], 2)

    return {
        "sims": sims,
        "next_trades": n_trades,
        "based_on_trades": len(r_multiples),
        "chance_of_losing_money": round(sum(1 for t in totals if t < 0) / sims, 3),
        "median_usd": pct(totals, 0.5),
        "bad_case_usd_5pct": pct(totals, 0.05),
        "good_case_usd_95pct": pct(totals, 0.95),
        "deep_drawdown_usd_5pct": pct(worst_dd, 0.05),
    }

"""Markdown reports: daily brief, backtest report, ChatGPT review packet.

Every number is either computed here from sourced data or carries its source. Interpretation
lines are marked as such. If nothing happened, the report says so.
"""

from __future__ import annotations

import json
import math
import subprocess  # noqa: S404 - only used for read-only `git` metadata in the review packet
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ledger.events import assess
from ledger.models import DataStatus, EventKind, MarketEvent, Provenance
from ledger.study import WARMUP, Study

ET = ZoneInfo("America/New_York")


def pct(x: float, digits: int = 1) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:+.{digits}f}%"


def pct0(x: float, digits: int = 1) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{digits}f}%"


def num(x: float, digits: int = 2) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:,.{digits}f}"


# ---------------- snapshot -> events ----------------
def snapshot_events(snap: dict[str, Any]) -> list[MarketEvent]:
    out = []
    for e in snap.get("events", []):
        prov = Provenance(
            e["source"], datetime.fromisoformat(e["retrieved_at"]), e.get("source_url"), DataStatus.VERIFIED
        )
        kind = EventKind(e["kind"])
        shares, price = e.get("shares"), e.get("price")
        amt = shares * price if shares and price else None
        if shares:
            detail = f" {int(shares):,} sh" + (f" @ ~${price}" if price else "")
        else:
            detail = f" {e['amount_range']}" if e.get("amount_range") else ""
        out.append(
            MarketEvent(
                kind,
                e["symbol"],
                date.fromisoformat(e["event_date"]),
                date.fromisoformat(e["filing_date"]) if e.get("filing_date") else None,
                f"{e['actor']} {e['action']}{detail}",
                prov,
                amt,
                amt,
                raw={"verification": e.get("verification")},
            )
        )
    return out


def normalize_macro(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Macro rows as {when_et, event, impact, prior}. Schema 1 snapshots had no impact rating."""
    out = []
    for m in snap.get("macro_calendar", {}).get("items", []):
        if "when_utc" in m:
            t = datetime.fromisoformat(m["when_utc"].replace("Z", "+00:00")).astimezone(ET)
            out.append(
                {
                    "when": t,
                    # midnight ET is how the calendar marks all-day events (an election, a holiday)
                    "when_et": f"{t:%a %b %d} (all day)" if (t.hour, t.minute) == (0, 0) else f"{t:%a %b %d %I:%M %p}",
                    "event": m["event"],
                    "impact": m.get("impact"),
                    "prior": m.get("prior"),
                }
            )
        else:  # schema 1 (historical Oct 28 snapshot)
            out.append(
                {
                    "when": None,
                    "when_et": f"{m['date']} {m['time_et']}",
                    "event": m["event"],
                    "impact": None,
                    "prior": m.get("prior"),
                }
            )
    return out


def _events_section(snap: dict[str, Any], q: dict[str, Any], today: date) -> str:
    """Disclosures, condensed: insiders grouped per person, congress rows listed, caveats once."""
    raw = snap.get("events", [])
    if not raw:
        return "No meaningful new events today."
    out: list[str] = []
    caveats: set[str] = set()
    evs = snapshot_events(snap)
    # identical provider rows collapse into one line with a count (could be separate trades or a feed duplicate)
    counts: dict[tuple[Any, ...], int] = {}
    keep: dict[tuple[Any, ...], tuple[MarketEvent, dict[str, Any]]] = {}
    for ev, r in zip(evs, raw, strict=True):
        k = (ev.kind, ev.symbol, ev.event_date, ev.summary)
        counts[k] = counts.get(k, 0) + 1
        keep.setdefault(k, (ev, r))
    insiders: dict[tuple[str, str, str], list[tuple[MarketEvent, dict[str, Any], int]]] = {}
    for k, (ev, r) in keep.items():
        asmt = assess(ev, today=today, already_seen=False)
        caveats.update(n for n in asmt.notes if not n.startswith("disclosed "))
        if ev.kind is EventKind.INSIDER:
            insiders.setdefault((ev.symbol, r["actor"], r["action"]), []).append((ev, r, counts[k]))
            continue
        lag = (
            "filing date not provided"
            if asmt.disclosure_lag_days is None
            else f"filed {asmt.disclosure_lag_days} days later"
        )
        dup = f" (x{counts[k]} identical rows)" if counts[k] > 1 else ""
        out.append(
            f"- **{ev.symbol}** {ev.kind.value.replace('_', ' ')} {ev.event_date}: {ev.summary}{dup}. "
            f"{lag}, {asmt.freshness}. Source: {ev.provenance.source}."
        )
    for (sym, actor, action), rows in sorted(insiders.items(), key=lambda kv: (kv[0][0], -_shares(kv[1]))):
        shares = _shares(rows)
        priced = [(float(r.get("shares") or 0) * n, float(r["price"])) for _, r, n in rows if r.get("price")]
        priced_sh = sum(sh for sh, _ in priced)
        vw = sum(sh * px for sh, px in priced) / priced_sh if priced_sh else None
        dates = sorted(ev.event_date for ev, _, _ in rows)
        span = f"{dates[0]}" if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
        avg = f" at ~${vw:,.2f} avg" if vw else ""
        out.append(
            f"- **{sym}** insider {actor} {action} {shares:,.0f} sh{avg} in {len(rows)} reported trades, {span}."
        )
    for sym, quote in q.items():
        sells = [
            e
            for e in raw
            if e["symbol"] == sym and e["kind"] == "insider_transaction" and e["action"] == "SELL" and e.get("price")
        ]
        buys = [e for e in raw if e["symbol"] == sym and e["kind"] == "insider_transaction" and e["action"] == "BUY"]
        if sells:
            last_day = max(e["event_date"] for e in sells)
            day = [e for e in sells if e["event_date"] == last_day]
            day_sh = sum(float(e.get("shares") or 0) for e in day)
            px = (
                sum(float(e.get("shares") or 0) * float(e["price"]) for e in day) / day_sh
                if day_sh
                else float(day[0]["price"])
            )
            out.append(
                f"- *Read:* {sym} at ${quote['price']:.2f} is {pct(quote['price'] / px - 1)} vs the most recent "
                f"insider sales (~${px:,.2f} average on {last_day}). Insider open-market buys in the pulled window: "
                f"{len(buys)}."
            )
    if caveats:
        out.append("\nCaveats: " + "; ".join(sorted(caveats)) + ".")
    return "\n".join(out)


def _shares(rows: list[tuple[MarketEvent, dict[str, Any], int]]) -> float:
    return float(sum((r.get("shares") or 0) * n for _, r, n in rows))


def _macro_section(snap: dict[str, Any]) -> str:
    """HIGH-impact releases for the next 14 days and MEDIUM for the next 3; lower impact is counted, not listed."""
    macro = normalize_macro(snap)
    if not macro:
        return "No calendar loaded."
    try:
        now = datetime.fromisoformat(snap["retrieved_at"]).astimezone(ET)
    except (KeyError, ValueError):
        now = None
    out: list[str] = []
    shown = 0
    for m in macro:
        when = m["when"]
        if when is None:  # schema 1: no timestamps or ratings, list as is
            out.append(f"- {m['when_et']} ET: {m['event']}")
            shown += 1
            continue
        if now is not None and when < now:
            continue
        days = (when - now).total_seconds() / 86400 if now is not None else 0
        if (m["impact"] == "HIGH" and days <= 14) or (m["impact"] == "MEDIUM" and days <= 3):
            prior = f" (prior {m['prior']})" if m["prior"] not in (None, "") else ""
            out.append(f"- {m['when_et']} ET: {m['event']} [{m['impact']}]{prior}")
            shown += 1
    rest = len([m for m in macro if m["when"] is None or now is None or m["when"] >= now]) - shown
    if rest > 0:
        out.append(f"- plus {rest} lower-impact or later releases on the calendar (not listed)")
    rated = [m for m in macro if m["impact"] == "HIGH" and m["when"] is not None and (now is None or m["when"] >= now)]
    if rated:
        first = min(rated, key=lambda m: m["when"])
        out.append(f"- *Read:* next HIGH-impact release on this calendar: {first['event']} ({first['when_et']} ET).")
    elif all(m["impact"] is None for m in macro):
        out.append("- *Read:* this calendar source gives no impact ratings, so no ranking is claimed.")
    return "\n".join(out)


def daily_brief(
    snap: dict[str, Any],
    *,
    today: date,
    spy_daily_closes: list[float],
    spy_monthly_raw: list[float],
    paper: dict[str, Any] | None,
    backtest_line: str,
    integrations: list[tuple[str, str]],
    warnings: list[str] | None = None,
    actions: list[str] | None = None,
    mode_line: str = "",
) -> str:
    """Market brief. ``spy_monthly_raw`` must be UNADJUSTED month-end closes so it is comparable with the
    unadjusted live price (comparing a raw price with dividend-adjusted closes overstates the gap)."""
    q = {i["symbol"]: i for i in snap["quotes"]["items"]}
    lines: list[str] = []
    a = lines.append
    a("---\ntype: daily-brief\ndate: " + today.isoformat() + "\ntags: [daily, market]\n---")
    a(f"# Daily market brief, {today:%A %b %d %Y}")
    a("")
    if mode_line:
        a(f"> **{mode_line}**")
        a("")
    a(
        f"> Quotes as of **{snap['quotes']['as_of']}** from {snap['quotes']['source']}. "
        f"Market status: {snap.get('market_status', {}).get('value', 'not checked')}. Observations are labelled; "
        "interpretation lines start with *Read:*. Nothing here is an instruction to trade."
    )
    a("\n## 1. Market overview (observed)\n")
    show_hi = any(i.get("high_52w") for i in q.values())  # the free quote has no 52-week high: drop an empty column
    a(
        "| Symbol | Price | Day | vs 52w high | Layer |\n|---|---:|---:|---:|---|"
        if show_hi
        else "| Symbol | Price | Day | Layer |\n|---|---:|---:|---|"
    )
    order = ["SPY", "QQQ", "VTI", "VXUS", "SOXX"]
    for s in order + sorted(k for k in q if k not in order):
        if s in q:
            i = q[s]
            hi = i.get("high_52w")
            hi_cell = f"{pct(i['price'] / hi - 1) if hi else 'n/a'} | " if show_hi else ""
            a(f"| {s} | {i['price']:,.2f} | {pct(i['price'] / i['prev_close'] - 1, 2)} | {hi_cell}{i['bucket']} |")
    sma50 = sum(spy_daily_closes[-50:]) / 50
    sma10m = sum(spy_monthly_raw[-10:]) / 10
    spy = q["SPY"]["price"]
    a("")
    a(f"- SPY vs 50-day average ({num(sma50)}): **{pct(spy / sma50 - 1)}** (computed from Alpha Vantage daily bars)")
    a(
        f"- SPY vs 10-month average of month-end closes ({num(sma10m)}, unadjusted): **{pct(spy / sma10m - 1)}** "
        "-> trend filter reads **" + ("above" if spy > sma10m else "below") + "** (research only, see verdict)"
    )
    above = (spy > sma50) + (spy > sma10m)
    hi = q["SPY"].get("high_52w")
    where = (
        ""
        if not hi
        else (
            " is within 3% of its 52-week high and"
            if spy / hi - 1 > -0.03
            else " is more than 3% below its 52-week high and"
        )
    )
    a(f"- *Read:* SPY{where} sits above {above} of 2 trend averages. Trend filters lag; they describe, not predict.")

    a("\n## 2. New disclosures and events (observed, with filing lag)\n")
    a(_events_section(snap, q, today))

    a("\n## 3. Upcoming macro events (observed)\n")
    a(_macro_section(snap))

    a("\n## 4. Paper trading (PAPER - simulated, not real money)\n")
    if paper:
        a(
            f"- Equity **${paper['equity']:,.2f}** (start ${paper['starting_cash']:,.2f}), cash ${paper['cash']:,.2f}, "
            f"fills {paper['fills']}, rejections {paper['rejections']}"
        )
        a(f"- Speculative exposure at cost: **${paper['speculative_at_cost']:,.2f} of $200 cap**")
        a(f"- Reconciliation: {'OK' if paper['reconciliation']['ok'] else 'FAILED ' + str(paper['reconciliation'])}")
        for p in paper["positions"]:
            a(
                f"  - {p['symbol']} ({p['bucket']}): {p['qty']} sh, cost ${p['cost_basis']}, "
                f"value ${p['market_value']}, P/L ${p['unrealized']}"
            )
    else:
        a("No paper account yet.")

    a("\n## 5. Strategy signals\n")
    a(backtest_line)

    a("\n## 6. Risk warnings\n")
    for w in warnings or ["None today."]:
        a(f"- {w}")

    a("\n## 7. Data quality and integrations\n")
    for name, status in integrations:
        a(f"- {name}: {status}")

    a("\n## 8. Suggested research actions\n")
    for idx, act in enumerate(actions or ["No action needed today."], start=1):
        a(f"{idx}. {act}")
    a(
        f"\n<sub>Generated {datetime.now(UTC).isoformat(timespec='seconds')} by ledger-lab. HYPOTHETICAL and PAPER "
        "figures are simulations.</sub>"
    )
    return "\n".join(lines) + "\n"


# ---------------- backtest report ----------------
def metrics_row(name: str, m: dict[str, float]) -> str:
    return (
        f"| {name} | {pct(m['cagr'])} | {pct0(m['vol'])} | {num(m['sharpe_rf0'])} | {pct(m['max_drawdown'])} | "
        f"{pct0(m['exposure'], 0)} | {num(m['trades'], 0)} | {num(m['turnover_per_year'])} | {num(m['periods'], 0)} |"
    )


HEADER = (
    "| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr | Months |\n"
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|"
)


def backtest_report(st: Study, *, data_note: str) -> str:
    c = st.full[0].costs
    h = st.wf.holdout
    out = [
        "---\ntype: backtest\ntags: [backtest, spy, trend]\n---",
        "# Backtest: SPY trend filter vs buy and hold",
        "",
        "> **HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS.** Past performance does not predict future results.",
        "> Every number below is produced by `ledger.study.run_study`; the tests re-check this file against it.",
        "",
        "## Question",
        "Does a simple long-or-cash trend rule on SPY beat just holding SPY after costs, and is the answer robust?",
        "",
        "## Data",
        f"- {data_note}",
        "- Monthly adjusted closes (dividends reinvested). The partial current month is dropped (look-ahead guard).",
        "- One instrument (SPY), so survivorship bias is not a factor here; it would be for stock-picking tests.",
        "",
        "## Method",
        "- Decision at each month-end close using only data up to that close; position earns the NEXT month.",
        f"- Costs per unit of turnover: half-spread {c.half_spread_bps} bp + slippage {c.slippage_bps} bp "
        f"+ commission {c.commission_bps} bp.",
        f"- Every run starts after a {WARMUP}-month warm-up so all rows cover the same months.",
        "- Cash earns 0% in the main runs (conservative; see cash sensitivity).",
        "- Walk-forward: choose the SMA length on a 10-year training window by Sharpe, trade it up to 3 years unseen, "
        "roll. The position carries across fold boundaries, so no phantom entry or skipped exit costs.",
        f"- Locked holdout: the final {h['periods']} monthly returns, scored once.",
        "",
        f"## Full-period results ({st.first_return_month} to {st.last_month}) - IN SAMPLE",
        HEADER,
        *[metrics_row(r.name, r.metrics) for r in st.full],
        "",
        "## Parameter sensitivity (SMA length in months) - IN SAMPLE",
        HEADER,
        *[metrics_row(r.name, r.metrics) for r in st.sensitivity],
        "",
        "## Cash yield sensitivity (SMA 10) - IN SAMPLE",
        HEADER,
        *[metrics_row(r.name, r.metrics) for r in st.cash],
        "",
        "## Walk-forward folds (out of sample only)",
        "| Train end | Test end | Chosen | OOS Sharpe | OOS CAGR | Months |",
        "|---|---|---|---:|---:|---:|",
        *[
            f"| {f['train_end']} | {f['test_end']} | {f['chosen']} | {f['oos_sharpe']} | {pct(float(f['oos_cagr']))} | "
            f"{f['periods']} |"
            for f in st.wf.folds
        ],
        "",
        HEADER,
        metrics_row("walk-forward stitched OOS", st.oos),
        metrics_row("buy and hold, same OOS months", st.oos_bh),
        "",
        f"## Locked holdout ({h['start']} close to {h['end']})",
        HEADER,
        metrics_row(f"{h['chosen']} (chosen pre-holdout)", h["strategy"]),
        metrics_row("buy and hold", h["buy_and_hold"]),
        "",
        "## Gates (computed)",
        *[
            f"- [{'x' if g.passed else ' '}] {g.name}"
            + (" *(informational, cannot pass the rule)*" if g.in_sample else "")
            for g in st.gates
        ],
        "",
        f"## Verdict: {st.verdict_code}",
        st.verdict,
        "",
        "## Known limitations",
        "- Monthly bars only: intra-month crashes (e.g. March 2020) are seen late; daily data would change exits.",
        "- 0% cash in main runs; taxes on switching ignored (none in a Roth IRA; they hurt in a taxable account).",
        "- One market, one 27-year sample containing two crashes; a different sample could rank the rules differently.",
        "",
    ]
    return "\n".join(out) + "\n"


# ---------------- ChatGPT review packet ----------------
def _git(args: list[str], cwd: Path) -> str:
    try:
        return subprocess.run(  # noqa: S603 - fixed argv, read-only git metadata
            ["git", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=10,  # noqa: S603,S607
            check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "(git unavailable)"


def review_packet(root: Path, *, test_summary: str, extra_sections: dict[str, str]) -> str:
    files = _git(["ls-files"], root) or "(not a git repo)"
    log = _git(["log", "--oneline", "-n", "15"], root)
    prompt = (root / "docs" / "CHATGPT_REVIEW_PROMPT.md").read_text(encoding="utf-8")
    risk_src = (root / "src" / "ledger" / "risk.py").read_text(encoding="utf-8")
    bt_src = (root / "src" / "ledger" / "backtest.py").read_text(encoding="utf-8")
    policy = (root / "config" / "risk_policy.toml").read_text(encoding="utf-8")
    parts = [
        "# ledger-lab independent review packet",
        f"Generated {datetime.now(UTC).isoformat(timespec='seconds')}. Contains no credentials or account data.",
        "## Reviewer instructions\n" + prompt,
        "## Files in repository\n```\n" + files + "\n```",
        "## Recent commits\n```\n" + (log or "(none)") + "\n```",
        "## Test results\n```\n" + test_summary + "\n```",
        "## Risk policy (config/risk_policy.toml)\n```toml\n" + policy + "\n```",
        "## Risk engine source (src/ledger/risk.py)\n```python\n" + risk_src + "\n```",
        "## Backtest engine source (src/ledger/backtest.py)\n```python\n" + bt_src + "\n```",
    ]
    parts += [f"## {k}\n{v}" for k, v in extra_sections.items()]
    return "\n\n".join(parts) + "\n"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def load_json(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data

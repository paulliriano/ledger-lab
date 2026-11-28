"""Run the local daily pipeline on a folder of raw MCP answers and file the outputs in reports/ and the vault.

Usage:
    python scripts/run_daily.py --inbox data/inbox/2026-10-27 [--demo-paper]

This is the same code the scheduled cloud run uses (ledger.pipeline.run_eod), pointed at a local state folder
(state/local, git-ignored). `--demo-paper` additionally replays a scripted PAPER session in a throwaway account that
exercises the $200 cap, duplicate protection and the kill switch, so you can watch every guardrail fire once.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ledger.config import ROOT

STATE = ROOT / "state" / "local"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default=str(ROOT / "data" / "inbox" / "2026-10-27"))
    ap.add_argument("--demo-paper", action="store_true")
    a = ap.parse_args()
    os.environ.setdefault("LEDGER_STATE_DIR", str(STATE))

    from ledger import killswitch, pipeline
    from ledger.cli import main as cli_main
    from ledger.journal import write_note
    from ledger.reports import write

    killswitch.guard("run the daily pipeline")
    out = ROOT / "reports"
    with tempfile.TemporaryDirectory() as tmp:
        run = pipeline.run_eod(Path(a.inbox), Path(tmp))
        session = run["run_id"].removeprefix("eod-")
        if run["status"] == "OK":
            for name in ("daily_brief", "eod_review"):
                text = (Path(tmp) / f"{name}.md").read_text(encoding="utf-8")
                write(out / f"{name}_{session}.md", text)
                write_note("daily", f"{session} {name.replace('_', ' ')}", text)
            snap = json.loads((Path(tmp) / "snapshot.json").read_text(encoding="utf-8"))
            shutil.copy(Path(tmp) / "snapshot.json", ROOT / "data" / "snapshots" / f"{session}_market_snapshot.json")
        else:
            snap = None

    with contextlib.redirect_stdout(io.StringIO()):
        cli_main(["backtest", "--today", session, "--out", str(out / f"backtest_spy_trend_{session}.md")])
    write_note("backtest", f"{session} SPY trend study", (out / f"backtest_spy_trend_{session}.md").read_text())

    paper_log: list[dict[str, Any]] = []
    if a.demo_paper and snap is not None:
        from ledger.config import PolicyError, load_risk_policy

        try:
            load_risk_policy()
        except PolicyError as exc:  # the demo never works around an unapproved policy
            paper_log = [{"step": "demo skipped", "why": str(exc)}]
        else:
            paper_log = demo_paper(snap, out, session)
    if snap is not None:
        note = smci_note(snap, date.fromisoformat(session))
        write(out / f"research_SMCI_{session}.md", note)
        write_note("company", f"SMCI {session}", note)
    print(json.dumps({"run": {k: run.get(k) for k in ("run_id", "status", "sources_failed")}, "demo": paper_log}))
    return 0


def demo_paper(snap: dict[str, Any], out: Path, session: str) -> list[dict[str, Any]]:
    """Scripted PAPER session in a throwaway account: every guardrail fires once."""
    from ledger import killswitch
    from ledger.config import load_risk_policy
    from ledger.journal import write_note
    from ledger.models import DataStatus, OrderRequest, Provenance, Quote, Side
    from ledger.paper.broker import PaperBroker
    from ledger.reports import write
    from ledger.risk import RiskEngine

    quotes = snap["quotes"]
    now = datetime.now(UTC)
    prov = Provenance(quotes["source"], now, None, DataStatus.VERIFIED)
    q = {i["symbol"]: Quote(i["symbol"], float(i["price"]), now, prov) for i in quotes["items"]}
    marks = {s: x.price for s, x in q.items()}
    with tempfile.TemporaryDirectory() as tmp:
        broker = PaperBroker(Path(tmp) / "demo_account.json", RiskEngine(load_risk_policy()), starting_cash=1000.0)
        steps = [
            (
                "Core ETF buy (not counted toward the $200 cap)",
                OrderRequest("VTI", Side.BUY, 150, "plan", "plan-vti", "d1"),
            ),
            ("Speculative buy #1", OrderRequest("SMCI", Side.BUY, 120, "swing idea, paper only", "idea-smci", "d2")),
            (
                "Speculative buy that would break the cap",
                OrderRequest("NVDA", Side.BUY, 100, "idea", "idea-nvda", "d3"),
            ),
            ("Same idea resized to fit the cap", OrderRequest("NVDA", Side.BUY, 80, "idea", "idea-nvda", "d4")),
            ("Accidental double-click of buy #1", OrderRequest("SMCI", Side.BUY, 120, "dup", "idea-smci", "d2")),
            (
                "AI model tries to push past the limit",
                OrderRequest("SMCI", Side.BUY, 500, "model says it is fine", "model", "d5", requested_by="model"),
            ),
            (
                "Order aimed at a real account label",
                OrderRequest("VTI", Side.BUY, 10, "x", "x", "d8", account="robinhood"),
            ),
        ]
        log: list[dict[str, Any]] = []
        t = now + timedelta(minutes=1)
        for label, o in steps:
            r = broker.submit(o, q[o.symbol], now=t, marks=marks)
            log.append(
                {
                    "step": label,
                    "symbol": o.symbol,
                    "usd": o.notional_usd,
                    "status": r["status"],
                    "why": r.get("reasons", []),
                }
            )
        killswitch.engage("demo: prove the switch stops orders", by="run_daily")
        try:
            r = broker.submit(
                OrderRequest("VXUS", Side.BUY, 50, "intl core", "plan-vxus", "d6"), q["VXUS"], now=t, marks=marks
            )
            log.append(
                {
                    "step": "Kill switch ON, then a core buy",
                    "symbol": "VXUS",
                    "usd": 50,
                    "status": r["status"],
                    "why": r.get("reasons", []),
                }
            )
        finally:
            killswitch.release("demo complete")
        summary = broker.summary(marks)
    rows = "\n".join(
        f"| {x['step']} | {x['symbol']} | ${x['usd']} | **{x['status']}** | "
        f"{'; '.join(x['why'][:2]) if x['why'] else ''} |"
        for x in log
    )
    journal = (
        f"---\ntype: paper-journal\ndate: {session}\ntags: [paper, demo]\n---\n# PAPER guardrail demo {session}\n\n"
        "> Simulated, throwaway account. No real money. Prices from the end-of-day snapshot.\n\n"
        "| Step | Symbol | Size | Result | Why rejected |\n|---|---|---:|---|---|\n"
        + rows
        + "\n\n```json\n"
        + json.dumps(summary, indent=2)
        + "\n```\n"
    )
    write(out / f"paper_session_{session}.md", journal)
    write_note("paper", f"{session} paper guardrail demo", journal)
    return log


def smci_note(snap: dict[str, Any], today: date) -> str:
    from ledger.reports import normalize_macro
    from ledger.research import ResearchNote

    items = {i["symbol"]: i for i in snap["quotes"]["items"]}
    px = items["SMCI"]
    ev = [e for e in snap["events"] if e["symbol"] == "SMCI" and e["kind"] == "insider_transaction"]
    sells = [e for e in ev if e["action"] == "SELL"]
    buys = [e for e in ev if e["action"] == "BUY"]
    last = max(sells, key=lambda e: e["event_date"]) if sells else None
    high = [m for m in normalize_macro(snap) if m["impact"] == "HIGH" and m["when"] is not None]
    next_high = f"{high[0]['event']} ({high[0]['when_et']} ET)" if high else "no HIGH-impact release in the calendar"
    return ResearchNote(
        symbol="SMCI",
        as_of=today,
        observed_event=(
            f"Insiders reported {len(sells)} sale lines and {len(buys)} buys in the last 60 days. Most recent sale "
            f"{last['event_date']} at about ${last['price']}. "
            f"Stock closed ${px['price']:.2f} on {px['latest_trading_day']}."
            if last
            else f"No insider sales in the window. Stock closed ${px['price']:.2f}."
        ),
        sources=(
            f"Alpha Vantage INSIDER_TRANSACTIONS and GLOBAL_QUOTE via MCP, retrieved {snap['retrieved_at']}",
            "SEC Form 4 filings (primary source to confirm): https://www.sec.gov/cgi-bin/browse-edgar?action="
            "getcompany&CIK=0001375365&type=4",
        ),
        known=(
            f"Close ${px['price']:.2f}, previous close ${px['prev_close']:.2f} (Alpha Vantage end of day)",
            f"Insider open-market buys in the 60-day window: {len(buys)}",
            "Many insider rows at large companies are RSU vesting and tax withholding, which are not signals",
        ),
        uncertain=(
            "Whether the sales were under a pre-set 10b5-1 plan (check the Form 4 footnotes)",
            "Form 4 filing dates (the provider does not return them)",
            "Valuation multiples and 52-week range (not in this data source; the old Webull snapshot had them)",
        ),
        bull_case=("The market may be over-discounting governance risk relative to AI server demand",),
        bear_case=(
            "Founders selling into strength, and the stock now trades well below the latest sale price",
            "History of accounting and filing problems can make a low multiple a value trap",
            "Thin margins in server assembly; customers can switch suppliers",
        ),
        catalysts=("Next quarterly earnings and guidance", f"Next HIGH-impact macro release: {next_high}"),
        counterarguments=("Insider selling is often diversification, not a forecast",),
        key_risks=(
            "Single stock, far more volatile than SPY: a $200 stake can lose a lot fast",
            "Gap risk on earnings night; a stop order does not protect against gaps",
        ),
        portfolio_exposure="UNVERIFIED. No authorized holdings import exists. In PAPER: see the runtime page.",
        invalidation=(
            "Bullish view invalidated by a guidance cut or new filing or auditor issues",
            "Bearish view invalidated by insider open-market BUYS or a clean beat-and-raise",
        ),
        historically_tested="No. 'Insider selling' as a signal has NOT been backtested here. Untested.",
        available_at_decision_time="Trade dates are not filing dates; confirm on EDGAR before using in any backtest.",
        stance="watch",
    ).to_markdown()


if __name__ == "__main__":
    raise SystemExit(main())

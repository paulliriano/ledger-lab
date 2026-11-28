"""Command line: `ledger <command>`. Run `ledger doctor` first."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ledger import __version__, killswitch
from ledger.config import ROOT, PolicyError, approve_policy, load_live_policy, load_risk_policy, state_dir
from ledger.data.base import AdapterUnavailable
from ledger.data.csv_provider import load_adjusted_closes, load_daily_bars, source_comment
from ledger.data.validation import is_partial_month, validate_bars
from ledger.models import DataStatus, OrderRequest, Provenance, Quote, Side
from ledger.paper.broker import PaperBroker
from ledger.risk import RiskEngine

FIX = ROOT / "data" / "fixtures"
CONFIRM_PHRASE = "I approve this risk policy"
LIVE_CONFIRM_PHRASE = "I approve this LIVE risk policy and understand it does not enable trading"


def cmd_doctor(_: argparse.Namespace) -> int:
    from ledger.execution.mode import execution_status

    st = execution_status()
    print(f"ledger-lab {__version__} | python {sys.version.split()[0]} | {st.banner}")
    checks: list[tuple[str, str]] = []
    try:
        p = load_risk_policy()
        checks.append(
            ("paper risk policy", f"approved, cap ${p.speculative_exposure_cap_usd:,.0f} (sha {p.sha256[:10]})")
        )
    except PolicyError as e:
        checks.append(("paper risk policy", f"BLOCKED: {e}"))
    try:
        load_live_policy()
        checks.append(("live risk policy", "approved (does NOT enable live trading)"))
    except PolicyError as e:
        checks.append(("live risk policy", f"not approved ({e})"))
    checks.append(("kill switch", "ENGAGED " + json.dumps(killswitch.status()) if killswitch.is_engaged() else "off"))
    for var, label in (
        ("ALPHAVANTAGE_API_KEY", "Alpha Vantage"),
        ("QUIVER_API_TOKEN", "Quiver (optional)"),
        ("SEC_USER_AGENT", "SEC EDGAR"),
        ("OBSIDIAN_VAULT_PATH", "Obsidian vault"),
    ):
        checks.append((label, "configured" if os.environ.get(var) else "not set (feature skipped, nothing breaks)"))
    checks.append(
        (
            "live execution",
            "BLOCKED: " + "; ".join(st.blockers)
            if st.blockers
            else ("not requested (mode " + st.configured.value + ")"),
        )
    )
    for k, v in checks:
        print(f"  {k:<20} {v}")
    return 0


def cmd_policy(args: argparse.Namespace) -> int:
    live = bool(getattr(args, "live", False))
    path = ROOT / "config" / ("risk_policy.live.toml" if live else "risk_policy.toml")
    if args.action == "show":
        print(path.read_text(encoding="utf-8"))
        return 0
    if not sys.stdin.isatty():
        print("policy approval must be done by a human at an interactive terminal", file=sys.stderr)
        return 2
    print(path.read_text(encoding="utf-8"))
    phrase = LIVE_CONFIRM_PHRASE if live else CONFIRM_PHRASE
    typed = input(f'Type exactly "{phrase}" to approve: ')
    if typed.strip() != phrase:
        print("not approved")
        return 1
    rec = approve_policy(
        approver=getpass.getuser(), note=input("Why (one line, goes in the decision log): "), live=live
    )
    print(f"approved {rec['kind']} policy sha {rec['sha256'][:12]}")
    return 0


def cmd_mode(_: argparse.Namespace) -> int:
    from ledger.execution.mode import execution_status

    st = execution_status()
    print(
        json.dumps(
            {
                "configured": st.configured,
                "effective": st.effective,
                "live_allowed": st.live_allowed,
                "blockers": st.blockers,
                "broker": st.broker,
            },
            indent=2,
        )
    )
    return 0


def cmd_live_gate_test(_: argparse.Namespace) -> int:
    """Prove the live flag blocks execution without sending anything (uses a recording transport)."""
    import tempfile

    from ledger.execution.alerts import AlertLog
    from ledger.execution.journal import OrderJournal
    from ledger.execution.live import LiveGateway, RecordingTransport
    from ledger.execution.mode import execution_status

    with tempfile.TemporaryDirectory() as tmp:
        t = RecordingTransport()
        gw = LiveGateway(OrderJournal(Path(tmp) / "j.sqlite"), AlertLog(Path(tmp) / "a.jsonl"), transport=t)
        order = OrderRequest(
            "SPY",
            Side.BUY,
            1.0,
            "live gate self-test",
            "selftest",
            f"selftest-{datetime.now(UTC):%Y%m%d%H%M%S}",
            requested_by="selftest",
            account="selftest",
        )
        res = gw.submit(order, None)
    ok = res["status"] == "BLOCKED" and not t.calls
    print(
        json.dumps(
            {
                "result": res["status"],
                "transport_calls": len(t.calls),
                "blockers": res.get("blockers"),
                "mode": execution_status().banner,
                "verdict": "PASS" if ok else "FAIL",
            },
            indent=2,
        )
    )
    return 0 if ok else 1


def cmd_emergency_stop(args: argparse.Namespace) -> int:
    killswitch.engage(args.reason or "emergency stop", by=getpass.getuser())
    print("KILL SWITCH ENGAGED locally. Now do these by hand (code cannot do them for you):")
    for step in (
        "1. claude.ai > scheduled tasks: pause every Ledger Lab task and the Daily Autonomous Finance Agent.",
        "2. Ledger Lab Runtime page: press Engage kill switch (stops cloud runs at their first step).",
        "3. Robinhood app > Agentic / MCP account > pause the agent or disconnect the external app.",
        "4. claude.ai Settings > Connectors: disconnect Robinhood (and Webull) or set order tools to Never allow.",
        "5. Robinhood: cancel any open orders in the Agentic account by hand; check Activity for anything unexpected.",
        "6. Write what happened in vault/Ledger Lab/08 Risk Incidents.",
    ):
        print("  " + step)
    return 0


def cmd_kill(args: argparse.Namespace) -> int:
    if args.action == "on":
        killswitch.engage(args.reason or "manual", by=getpass.getuser())
        print("KILL SWITCH ENGAGED: no new paper orders, scheduled strategy runs will abort")
    elif args.action == "off":
        killswitch.release(args.reason or "")
        print("kill switch released")
    else:
        print(json.dumps(killswitch.status()) if killswitch.is_engaged() else "off")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    from ledger import reports
    from ledger.study import run_study

    path = Path(args.csv) if args.csv else FIX / "SPY_monthly_adjusted.csv"
    series = load_adjusted_closes(path)
    today = date.fromisoformat(args.today) if args.today else date.today()
    if is_partial_month(series[-1][0], today):
        print(f"dropping partial month {series[-1][0]} (look-ahead guard)")
        series = series[:-1]
    st = run_study(series)
    md = reports.backtest_report(st, data_note=source_comment(path))
    out = Path(args.out) if args.out else ROOT / "reports" / f"backtest_spy_trend_{today.isoformat()}.md"
    reports.write(out, md)
    if args.scorecard:
        reports.write(Path(args.scorecard), json.dumps(st.scorecard(), indent=1))
    print(md)
    print(f"written: {out}")
    return 0


def _quote_from_snapshot(snap: dict[str, Any], sym: str) -> Quote:
    qs = snap["quotes"]
    item = next(i for i in qs["items"] if i["symbol"] == sym)
    as_of = datetime.fromisoformat(qs["as_of"])
    return Quote(sym, float(item["price"]), as_of, Provenance(qs["source"], as_of, None, DataStatus.VERIFIED))


def _router(policy_cash: float) -> tuple[Any, PaperBroker]:
    from ledger.execution.alerts import AlertLog
    from ledger.execution.journal import OrderJournal
    from ledger.execution.live import LiveGateway
    from ledger.execution.router import ExecutionRouter

    broker = PaperBroker(state_dir() / "paper_account.json", RiskEngine(load_risk_policy()), starting_cash=policy_cash)
    journal = OrderJournal(state_dir() / "orders.sqlite")
    alerts = AlertLog()
    return ExecutionRouter(broker, LiveGateway(journal, alerts), journal, alerts), broker


def cmd_paper(args: argparse.Namespace) -> int:
    from ledger.reports import load_json

    try:
        router, broker = _router(args.cash)
    except PolicyError as e:
        print(f"refusing: {e}")
        return 2
    if args.action == "status":
        print(json.dumps(broker.summary(), indent=2))
        return 0
    snap = load_json(Path(args.snapshot))
    quote = _quote_from_snapshot(snap, args.symbol.upper())
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(UTC)
    order = OrderRequest(
        args.symbol.upper(),
        Side(args.action),
        float(args.usd),
        args.reason,
        args.signal or "manual",
        args.key or f"{args.symbol}-{args.action}-{args.usd}-{now:%Y%m%d%H%M}",
        requested_by="user",
    )
    res = router.route(order, quote, now=now)
    print(json.dumps(res, indent=2, default=str))
    return 0 if res["status"] == "FILLED" else 1


def cmd_import(args: argparse.Namespace) -> int:
    from ledger.portfolio import import_csv

    res = import_csv(Path(args.csv))
    for e in res.errors:
        print("ERROR", e)
    for w in res.warnings:
        print("WARN ", w)
    print(f"{len(res.rows)} rows valid; nothing was uploaded anywhere; file stays local")
    return 0 if res.ok else 1


def cmd_validate(args: argparse.Namespace) -> int:
    bars = load_daily_bars(Path(args.csv))
    rep = validate_bars(bars, symbol=Path(args.csv).stem)
    print(json.dumps({"ok": rep.ok, "errors": rep.errors, "warnings": rep.warnings}, indent=2))
    return 0 if rep.ok else 1


def _ts(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def cmd_live(args: argparse.Namespace) -> int:
    """Assisted live trading: ledger-lab checks and records; a human places the order in Robinhood."""
    from ledger.execution import assisted

    if args.cmd == "live-check":
        out = assisted.live_check(
            symbol=args.symbol,
            side=args.side,
            usd=args.usd,
            idea=args.idea,
            price=args.price,
            quote_time=_ts(args.quote_time),
            cash=args.cash,
            equity=args.equity,
            stop_price=args.stop_price,
            shares=args.shares,
            next_earnings=args.next_earnings,
        )
        print(json.dumps(out, indent=2))
        return 0 if out["verdict"] == "CLEARED" else 2
    if args.cmd == "live-record":
        print(
            json.dumps(
                assisted.live_record(
                    key=args.key, status=args.status, qty=args.qty, price=args.price, broker_ref=args.ref
                ),
                indent=2,
            )
        )
        return 0
    if args.cmd == "live-reconcile":
        positions = {k.upper(): float(v) for k, v in json.loads(Path(args.positions).read_text()).items()}
        out = assisted.live_reconcile(positions=positions)
        print(json.dumps(out, indent=2))
        return 0 if out["ok"] else 2
    print(json.dumps(assisted.live_status(), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ledger", description="Paul's market lab. PAPER ONLY.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    p = sub.add_parser("policy")
    p.add_argument("action", choices=["show", "approve"])
    p.add_argument("--live", action="store_true", help="the separate LIVE policy (approving it does not enable live)")
    p.set_defaults(fn=cmd_policy)
    sub.add_parser("mode", help="show RESEARCH / PAPER / LIVE status and blockers").set_defaults(fn=cmd_mode)
    sub.add_parser("live-gate-test", help="prove the live gate blocks without sending").set_defaults(
        fn=cmd_live_gate_test
    )
    es = sub.add_parser("emergency-stop", help="engage kill switch and print the shutdown checklist")
    es.add_argument("--reason", default="")
    es.set_defaults(fn=cmd_emergency_stop)
    k = sub.add_parser("kill")
    k.add_argument("action", choices=["on", "off", "status"])
    k.add_argument("--reason", default="")
    k.set_defaults(fn=cmd_kill)
    b = sub.add_parser("backtest")
    b.add_argument("--csv")
    b.add_argument("--out")
    b.add_argument("--today")
    b.add_argument("--scorecard", help="also write the scorecard rows as JSON (dashboard / review packet)")
    b.set_defaults(fn=cmd_backtest)
    pp = sub.add_parser("paper")
    pp.add_argument("action", choices=["buy", "sell", "status"])
    pp.add_argument("symbol", nargs="?", default="")
    pp.add_argument("usd", nargs="?", default="0")
    pp.add_argument("--reason", default="manual paper test")
    pp.add_argument("--signal")
    pp.add_argument("--key")
    pp.add_argument("--snapshot", default=str(ROOT / "data" / "snapshots" / "2026-10-28_market_snapshot.json"))
    pp.add_argument("--now")
    pp.add_argument("--cash", type=float, default=1000.0)
    pp.set_defaults(fn=cmd_paper)
    i = sub.add_parser("import-portfolio")
    i.add_argument("csv")
    i.set_defaults(fn=cmd_import)
    lc = sub.add_parser("live-check", help="check one REAL order against the approved live policy (sends nothing)")
    lc.add_argument("symbol")
    lc.add_argument("side", choices=["buy", "sell"])
    lc.add_argument("usd", type=float)
    lc.add_argument("--idea", required=True, help="why: written thesis and exit")
    lc.add_argument("--price", type=float, required=True, help="current price from Robinhood")
    lc.add_argument("--quote-time", required=True, help="ISO time of that price")
    lc.add_argument("--cash", type=float, required=True, help="Agentic account buying power from Robinhood")
    lc.add_argument("--equity", type=float, required=True, help="Agentic account total value from Robinhood")
    lc.add_argument("--stop-price", type=float, help="protective STOP sell: the stop price (use with --shares)")
    lc.add_argument("--shares", type=float, help="protective STOP sell: shares held that the stop covers")
    lc.add_argument(
        "--next-earnings", help="speculative buys: next earnings date YYYY-MM-DD from Robinhood, or none (funds)"
    )
    lc.set_defaults(fn=cmd_live)
    lr = sub.add_parser("live-record", help="record what Robinhood did with a CLEARED order")
    lr.add_argument("key")
    lr.add_argument("status", choices=["filled", "working", "rejected", "canceled"])
    lr.add_argument("--qty", type=float, default=0.0)
    lr.add_argument("--price", type=float, default=0.0)
    lr.add_argument("--ref", default="", help="Robinhood order id (kept only in local state)")
    lr.set_defaults(fn=cmd_live)
    lrec = sub.add_parser("live-reconcile", help="compare the live book with Robinhood positions (JSON {sym: qty})")
    lrec.add_argument("positions")
    lrec.set_defaults(fn=cmd_live)
    sub.add_parser("live-status", help="live book, cap used, orders, reconciliation").set_defaults(fn=cmd_live)
    v = sub.add_parser("validate-bars")
    v.add_argument("csv")
    v.set_defaults(fn=cmd_validate)
    args = ap.parse_args(argv)
    try:
        return int(args.fn(args))
    except AdapterUnavailable as e:
        print(f"data source unavailable: {e} (nothing else affected)")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

"""Scheduled pipeline: end-of-day run and Sunday weekly review. Deterministic; no model makes decisions here.

End-of-day (``run_eod``), in order:
  1. control: kill switch / pause -> record SKIPPED and stop
  2. idempotency: a completed run for this session -> stop
  3. ingest the inbox (raw read-only MCP answers) -> snapshot + data-quality findings
  4. events: de-duplicate by fingerprint, surface new + fresh disclosures
  5. signals: research signals; paper_forward_test strategies may QUEUE paper orders
  6. paper: execute queued orders at THIS session's close (next-close fill: an order created after a close can
     only fill at a later close, so no look-ahead), through router -> risk engine -> paper broker
  7. mark to market, breakers, daily reconciliation (failure engages the kill switch)
  8. reports + run record + alerts

Every order created here goes through ExecutionRouter, which reads the human-owned mode. Live is impossible.
"""

from __future__ import annotations

import json
import tomllib
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ledger import backtest as bt
from ledger import killswitch, livewatch
from ledger.config import CONFIG_DIR, PolicyError, load_risk_policy, state_dir
from ledger.data.mcp_ingest import Ingest, build
from ledger.events import EventStore
from ledger.execution.alerts import AlertKind, AlertLog, Severity
from ledger.execution.journal import OrderJournal, reconcile_day
from ledger.execution.live import LiveGateway
from ledger.execution.mode import execution_status
from ledger.execution.router import ExecutionRouter
from ledger.models import DataStatus, OrderRequest, Provenance, Quote, Side
from ledger.paper.broker import PaperBroker
from ledger.reports import daily_brief, snapshot_events
from ledger.risk import RiskEngine

ET = ZoneInfo("America/New_York")


def _jload(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _jsave(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def load_watchlist() -> tuple[set[str], list[str]]:
    w = tomllib.loads((CONFIG_DIR / "watchlist.toml").read_text(encoding="utf-8"))
    return set(w["core"]["symbols"]), list(w["speculative"]["symbols"])


def load_strategies() -> list[dict[str, Any]]:
    data = tomllib.loads((CONFIG_DIR / "strategies.toml").read_text(encoding="utf-8"))
    return list(data.get("strategy", []))


def session_close(d: date) -> datetime:
    return datetime.combine(d, time(16, 0), tzinfo=ET)


class Context:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or state_dir()
        self.alerts = AlertLog(self.root / "alerts.jsonl")
        self.journal = OrderJournal(self.root / "orders.sqlite")

    def router(self) -> tuple[ExecutionRouter, PaperBroker]:
        broker = PaperBroker(self.root / "paper_account.json", RiskEngine(load_risk_policy()), starting_cash=1000.0)
        return ExecutionRouter(broker, LiveGateway(self.journal, self.alerts), self.journal, self.alerts), broker


def control_state(root: Path) -> dict[str, Any]:
    return dict(_jload(root / "control.json", {}))


def run_eod(inbox: Path, out: Path, *, now: datetime | None = None, root: Path | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    root = root or state_dir()
    out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC).isoformat()
    ctx = Context(root)
    alerts_before = len(ctx.alerts.all())
    mode = execution_status()
    run: dict[str, Any] = {"kind": "eod", "started": started, "mode": mode.banner, "status": "RUNNING"}

    ctl = control_state(root)
    if ctl.get("kill_switch") or ctl.get("paused") or killswitch.is_engaged():
        run.update(status="SKIPPED", reason="kill switch / paused", run_id=f"eod-{now.date()}")
        _finish(run, out, root, ctx, alerts_before)
        return run
    if not (root / "control.json").exists():
        # No lab_control/control document: nothing was switched off, but the page's kill switch was not
        # confirmed readable either. Say so every night instead of passing silently.
        ctx.alerts.raise_alert(
            AlertKind.POLICY, Severity.WARN, "kill switch document lab_control/control not found; run not stoppable"
        )

    core, spec = load_watchlist()
    fixture = [(d, adj, raw) for d, adj, raw in _fixture_monthly()]
    ing: Ingest = build(inbox, core=core, speculative=spec, now=now, fixture_monthly=fixture)
    # The brief's "Layer" column must match what the RISK POLICY counts, not the watchlist grouping:
    # QQQ and SOXX are watched next to the index funds but still count toward the $200 sleeve.
    policy_core = load_risk_policy(require_approval=False).core_symbols
    for item in ing.snapshot["quotes"]["items"]:
        item["bucket"] = "core" if item["symbol"] in policy_core else "$200 sleeve"
    session = max((date.fromisoformat(i["latest_trading_day"]) for i in ing.snapshot["quotes"]["items"]), default=None)
    run_id = f"eod-{session or now.date()}"
    run["run_id"] = run_id
    prior = _jload(root / "runs" / f"{run_id}.json", {})
    if prior.get("status") in ("OK", "PARTIAL"):
        run.update(status="DUPLICATE_SKIPPED", reason=f"{run_id} already completed at {prior.get('finished')}")
        _finish(run, out, root, ctx, alerts_before, write_record=False)
        return run

    for f in ing.findings:
        kind = AlertKind.STALE_DATA if "STALE" in f else AlertKind.CONNECTOR_FAILURE
        ctx.alerts.raise_alert(kind, Severity.WARN, f)
    run.update(sources_ok=ing.sources_ok, sources_failed=ing.sources_failed)
    _jsave(out / "snapshot.json", ing.snapshot)

    # ---- live stop watch (REAL positions Paul confirmed; read-only, it only alerts)
    watch = livewatch.check(livewatch.load(root), inbox, now)
    run["live_watch"] = watch
    for r in watch:
        if r["level"] == "STOP_HIT":
            ctx.alerts.raise_alert(AlertKind.LIVE_STOP, Severity.CRITICAL, livewatch.message(r), symbol=r["symbol"])
        elif r["level"] in ("NEAR_STOP", "NO_QUOTE"):
            ctx.alerts.raise_alert(AlertKind.LIVE_STOP, Severity.WARN, livewatch.message(r), symbol=r["symbol"])

    # ---- events
    store = EventStore(root / "events.sqlite")
    new_events = [(ev, a) for ev, a in store.ingest(snapshot_events(ing.snapshot), today=now.date()) if a.is_new]
    store.close()
    fresh = [(ev, a) for ev, a in new_events if a.freshness == "fresh" and a.is_signal]
    for ev, _ in fresh:
        ctx.alerts.raise_alert(
            AlertKind.NEW_DISCLOSURE, Severity.INFO, f"new disclosure: {ev.symbol} {ev.kind.value} {ev.summary}"
        )
    run["events_new"] = len(new_events)
    run["events_fresh"] = len(fresh)

    # ---- signals + paper
    quotes = {i["symbol"]: i for i in ing.snapshot["quotes"]["items"] if not i.get("stale")}
    signals = _signals(ing, quotes)
    _jsave(out / "signals.json", signals)
    paper_summary: dict[str, Any] | None = None
    try:
        router, broker = ctx.router()
    except PolicyError as exc:
        ctx.alerts.raise_alert(AlertKind.POLICY, Severity.WARN, f"paper orders blocked: {exc}")
        run["paper"] = f"BLOCKED: {exc}"
        router = None
        broker = None
    queue = list(_jload(root / "order_queue.json", []))
    tickets = list(_jload(root / "tickets_pending.json", []))
    for t in tickets:  # tickets Paul created on the runtime page
        queue.append(
            {
                "symbol": t["symbol"].upper(),
                "side": t["side"],
                "usd": float(t["usd"]),
                "reason": t.get("reason", "manual ticket"),
                "key": f"ticket-{t['id']}",
                "created_at": t["created_at"],
                "source": "ticket",
                "ticket_id": t["id"],
            }
        )
    _jsave(root / "tickets_pending.json", [])
    for s in load_strategies():
        if s.get("status") != "paper_forward_test":
            continue
        intent = _strategy_intent(s, ing, broker, quotes, asof=session or now.date())
        if intent and not any(q["key"] == intent["key"] for q in queue):
            queue.append({**intent, "created_at": now.isoformat(), "source": f"strategy:{s['id']}"})

    executed, kept = [], []
    if session is not None and now < session_close(session):
        # the "latest trading day" is today but the bell hasn't rung: that price is not a close, so nothing fills
        run.setdefault("notes", []).append(f"session {session} not closed yet at {now.isoformat()}: no paper fills")
        session_open = True
    else:
        session_open = False
    if router is not None and broker is not None and session is not None and not session_open:
        close_dt = session_close(session)
        marks = {k: v["price"] for k, v in quotes.items()}
        for item in queue:
            created = datetime.fromisoformat(item["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            if created >= close_dt or item["symbol"] not in quotes:
                kept.append(item)  # next-close rule, or no fresh quote: wait
                continue
            q = quotes[item["symbol"]]
            quote = Quote(
                item["symbol"],
                q["price"],
                close_dt,
                Provenance("Alpha Vantage GLOBAL_QUOTE close", now, None, DataStatus.VERIFIED),
            )
            order = OrderRequest(
                item["symbol"],
                Side(item["side"]),
                float(item["usd"]),
                item["reason"],
                item.get("source", "queue"),
                item["key"],
                requested_by=item.get("source", "queue"),
            )
            res = router.route(order, quote, now=close_dt, marks=marks)
            executed.append(
                {
                    **item,
                    "status": res["status"],
                    "reasons": res.get("reasons") or res.get("blockers"),
                    "fill_price": res.get("price"),
                }
            )
        paper_summary = broker.summary(marks)
        run["paper_summary"] = {
            k: paper_summary[k]
            for k in ("equity", "cash", "starting_cash", "speculative_at_cost", "fills", "rejections", "positions")
        }
        rec = reconcile_day(
            ctx.journal,
            venue="paper",
            fills=broker.state["fills"],
            positions={s_: p["qty"] for s_, p in broker.state["positions"].items()},
            cash=broker.state["cash"],
            starting_cash=broker.state["starting_cash"],
        )
        run["reconciliation"] = rec
        if not rec["ok"]:
            killswitch.engage("reconciliation failed: " + "; ".join(rec["findings"][:3]), by="eod-run")
            ctx.alerts.raise_alert(
                AlertKind.RECONCILIATION,
                Severity.CRITICAL,
                "reconciliation failed; kill switch ON",
                findings=rec["findings"],
            )
        _breakers(ctx, broker, marks, session)
        hist = list(_jload(root / "equity_history.json", []))
        hist = [h for h in hist if h["session"] != session.isoformat()]
        hist.append(
            {
                "session": session.isoformat(),
                "equity": paper_summary["equity"],
                "cash": paper_summary["cash"],
                "speculative_at_cost": paper_summary["speculative_at_cost"],
                "spy_close": quotes.get("SPY", {}).get("price"),
            }
        )
        _jsave(root / "equity_history.json", sorted(hist, key=lambda h: h["session"]))
    else:
        kept = queue
    _jsave(root / "order_queue.json", kept)
    run["orders_executed"] = executed
    run["orders_queued"] = len(kept)

    # ---- reports
    if ing.spy_daily and "SPY" in quotes:
        brief = daily_brief(
            ing.snapshot,
            today=session or now.date(),
            spy_daily_closes=[b.close for b in ing.spy_daily],
            spy_monthly_raw=[raw for d_, _a, raw in ing.spy_monthly if not _partial(d_, session)],
            paper=paper_summary,
            backtest_line=_signal_line(signals),
            integrations=[(s_, "OK") for s_ in ing.sources_ok] + [(s_, "FAILED") for s_ in ing.sources_failed],
            warnings=[f for f in ing.findings] or None,
            actions=None,
            mode_line=mode.banner,
        )
        (out / "daily_brief.md").write_text(brief, encoding="utf-8")
    (out / "eod_review.md").write_text(_eod_review(run, executed, paper_summary, signals, fresh), encoding="utf-8")
    run["status"] = "OK" if not ing.sources_failed else "PARTIAL"
    _finish(run, out, root, ctx, alerts_before)
    return run


def _partial(d: date, session: date | None) -> bool:
    return session is not None and (d.year, d.month) == (session.year, session.month)


def _fixture_monthly() -> list[tuple[date, float, float]]:
    from ledger.config import ROOT
    from ledger.data.csv_provider import _rows

    rows = _rows(ROOT / "data" / "fixtures" / "SPY_monthly_adjusted.csv")
    return sorted((date.fromisoformat(r["date"]), float(r["adj_close"]), float(r["close"])) for r in rows)


def _signals(ing: Ingest, quotes: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"generated": datetime.now(UTC).isoformat(), "research_only": True, "items": []}
    closes = [b.close for b in ing.spy_daily]
    if len(closes) >= 50 and "SPY" in quotes:
        out["items"].append(
            {"id": "spy_vs_50d", "value": round(quotes["SPY"]["price"] / (sum(closes[-50:]) / 50) - 1, 4)}
        )
    for sym, q in quotes.items():
        move = q["price"] / q["prev_close"] - 1
        if abs(move) >= 0.05:
            out["items"].append({"id": f"big_move_{sym}", "value": round(move, 4)})
    return out


def _strategy_intent(
    s: dict[str, Any], ing: Ingest, broker: PaperBroker | None, quotes: dict[str, Any], *, asof: date
) -> dict[str, Any] | None:
    """Monthly decision on COMPLETED months only; at most one intent per month (idempotent key)."""
    if broker is None:
        return None
    months = [(d, adj) for d, adj, _raw in ing.spy_monthly if (d.year, d.month) != (asof.year, asof.month)]
    lookback = int(s["lookback_months"])
    if len(months) <= lookback:
        return None
    px = tuple(p for _, p in months)
    rule = bt.abs_momentum(lookback) if s["rule"] == "abs_momentum" else bt.sma_trend(lookback)
    target = rule(px)
    month = months[-1][0].strftime("%Y-%m")
    held = broker.state["positions"].get(s["symbol"], {}).get("qty", 0.0)
    if target > 0 and held <= 0:
        return {
            "symbol": s["symbol"],
            "side": "buy",
            "usd": float(s["notional_usd"]),
            "reason": f"{s['id']} signal IN for {month}",
            "key": f"{s['id']}-{month}-in",
        }
    if target == 0 and held > 0 and s["symbol"] in quotes:
        return {
            "symbol": s["symbol"],
            "side": "sell",
            "usd": round(held * quotes[s["symbol"]]["price"] * 1.02, 2),
            "reason": f"{s['id']} signal OUT for {month}",
            "key": f"{s['id']}-{month}-out",
        }
    return None


def _breakers(ctx: Context, broker: PaperBroker, marks: dict[str, float], session: date) -> None:
    p = broker.risk.policy
    if p is None:
        return
    st = broker.account_state(marks)
    loss = st.day_start_equity_usd - st.equity_usd
    dd = 0.0 if st.peak_equity_usd <= 0 else 100 * (1 - st.equity_usd / st.peak_equity_usd)
    if loss >= p.max_daily_loss_usd:
        ctx.alerts.raise_alert(AlertKind.LOSS_BREAKER, Severity.WARN, f"daily paper loss ${loss:.2f} on {session}")
    if dd >= p.max_drawdown_pct:
        ctx.alerts.raise_alert(AlertKind.LOSS_BREAKER, Severity.WARN, f"paper drawdown {dd:.1f}% on {session}")


def _signal_line(signals: dict[str, Any]) -> str:
    parts = [f"{i['id']} {i['value']:+.2%}" for i in signals["items"]]
    return (
        "- Research signals (not orders): "
        + (", ".join(parts) if parts else "none today")
        + ". The SPY 10-month trend rule is REJECTED (docs/BACKTEST_REVIEW.md); 12-month momentum runs as a "
        "forward PAPER test only."
    )


def _eod_review(
    run: dict[str, Any],
    executed: list[dict[str, Any]],
    paper: dict[str, Any] | None,
    signals: dict[str, Any],
    fresh: list[Any],
) -> str:
    lines = [
        f"# End-of-day PAPER review, {run.get('run_id', '')}",
        "",
        f"> {run['mode']}",
        "",
        "## Orders executed at this close (PAPER)",
    ]
    lines += [
        f"- {e['source']}: {e['side']} {e['symbol']} ${e['usd']} -> **{e['status']}**"
        + (f" ({'; '.join(map(str, e['reasons']))})" if e.get("reasons") else "")
        for e in executed
    ] or ["- none"]
    lines += ["", "## Paper account"]
    if paper:
        lines.append(
            f"- equity ${paper['equity']:,.2f}, cash ${paper['cash']:,.2f}, speculative at cost "
            f"${paper['speculative_at_cost']:,.2f} of $200, reconciliation "
            f"{'OK' if paper['reconciliation']['ok'] else 'FAILED'}"
        )
        start = paper.get("starting_cash")
        if start:
            total = paper["equity"] - start
            lines.append(
                f"- since the start: {'UP' if total >= 0 else 'DOWN'} ${abs(total):,.2f} ({total / start:+.2%})"
            )
        for p in paper.get("positions", []):
            cost, pnl = p.get("cost_basis") or 0, p.get("unrealized") or 0
            pct = f" ({pnl / cost:+.1%})" if cost else ""
            lines.append(
                f"- {p['symbol']} OPEN: cost ${cost:,.2f}, now ${p.get('market_value', 0):,.2f}, "
                f"{'up' if pnl >= 0 else 'down'} ${abs(pnl):,.2f}{pct}. Not a win or a loss until it is sold."
            )
    else:
        lines.append("- not available (see run record)")
    if run.get("live_watch"):
        lines += ["", "## Live positions vs stops (REAL money, read-only check)"]
        lines += [f"- {livewatch.message(r)}" for r in run["live_watch"]]
    lines += ["", "## New fresh disclosures"]
    lines += [f"- {ev.symbol}: {ev.summary}" for ev, _ in fresh] or ["- none"]
    lines += [
        "",
        "## Data sources",
        f"- ok: {', '.join(run.get('sources_ok', [])) or 'none'}",
        f"- failed: {', '.join(run.get('sources_failed', [])) or 'none'}",
    ]
    return "\n".join(lines) + "\n"


def _finish(
    run: dict[str, Any], out: Path, root: Path, ctx: Context, alerts_before: int, write_record: bool = True
) -> None:
    run["finished"] = datetime.now(UTC).isoformat()
    new_alerts = ctx.alerts.all()[alerts_before:]
    run["alerts_new"] = len(new_alerts)
    run["notify"] = any(a["severity"] in ("warn", "critical") for a in new_alerts) or bool(run.get("events_fresh"))
    _jsave(out / "alerts_new.json", new_alerts)
    _jsave(out / "run.json", run)
    if write_record and run.get("run_id"):
        _jsave(root / "runs" / f"{run['run_id']}.json", run)


def run_weekly(out: Path, *, now: datetime | None = None, root: Path | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    root = root or state_dir()
    out.mkdir(parents=True, exist_ok=True)
    week = now.date().isocalendar()
    run_id = f"weekly-{week.year}-W{week.week:02d}"
    if _jload(root / "runs" / f"{run_id}.json", {}).get("status") == "OK":
        return {"run_id": run_id, "status": "DUPLICATE_SKIPPED"}
    hist = [
        h
        for h in _jload(root / "equity_history.json", [])
        if date.fromisoformat(h["session"]) > now.date() - timedelta(days=8)
    ]
    alerts = [a for a in AlertLog(root / "alerts.jsonl").all() if a["ts"] >= (now - timedelta(days=7)).isoformat()]
    runs = sorted((root / "runs").glob("eod-*.json")) if (root / "runs").exists() else []
    lines = [
        f"# Weekly PAPER review, week {week.year}-W{week.week:02d}",
        "",
        f"> {execution_status().banner}. Simulated results; not real money.",
        "",
        "## Scoreboard",
    ]
    if len(hist) >= 2:
        e0, e1 = hist[0]["equity"], hist[-1]["equity"]
        s0, s1 = hist[0].get("spy_close"), hist[-1].get("spy_close")
        lines.append(
            f"- Paper equity {hist[0]['session']} -> {hist[-1]['session']}: ${e0:,.2f} -> ${e1:,.2f} "
            f"({(e1 / e0 - 1):+.2%})"
        )
        if s0 and s1:
            lines.append(f"- SPY over the same sessions: {s0:,.2f} -> {s1:,.2f} ({(s1 / s0 - 1):+.2%})")
    else:
        lines.append(f"- Not enough sessions yet ({len(hist)}). A comparison needs at least 2 end-of-day runs.")
    lines += ["", "## Alerts this week"]
    # count per kind AND day, so an old, already-fixed problem is not read as a fresh one
    counts: dict[tuple[str, str], int] = {}
    for a in alerts:
        key = (a["kind"], str(a.get("ts", ""))[:10])
        counts[key] = counts.get(key, 0) + 1
    lines += [f"- {k} on {d or 'unknown day'} (UTC): {v}" for (k, d), v in sorted(counts.items())] or ["- none"]
    lines += [
        "",
        f"## End-of-day runs on record: {len(runs)}",
        "",
        "## Questions for the review (ChatGPT packet)",
        "- Did any order bypass the router or the risk engine? (check the journal against fills)",
        "- Were any fills made on a stale session? (check sources_failed / STALE alerts)",
        "- Is the forward paper test of 12-month momentum telling us anything yet, or is it too early?",
        "",
    ]
    md = "\n".join(lines) + "\n"
    (out / "weekly_review.md").write_text(md, encoding="utf-8")
    from ledger.config import ROOT

    prompt = (ROOT / "docs" / "CHATGPT_REVIEW_PROMPT.md").read_text(encoding="utf-8")
    risk_src = (ROOT / "src" / "ledger" / "risk.py").read_text(encoding="utf-8")
    packet = (
        f"# Weekly independent review packet {run_id}\n\n## Reviewer instructions\n{prompt}\n\n"
        f"## This week\n{md}\n## Alerts (raw)\n```json\n{json.dumps(alerts, indent=1)}\n```\n\n"
        f"## Risk engine source\n```python\n{risk_src}\n```\n"
    )
    (out / "chatgpt_packet.md").write_text(packet, encoding="utf-8")
    run = {
        "run_id": run_id,
        "kind": "weekly",
        "status": "OK",
        "finished": now.isoformat(),
        "sessions": len(hist),
        "alerts": len(alerts),
        "notify": True,
    }
    _jsave(out / "run.json", run)
    _jsave(root / "runs" / f"{run_id}.json", run)
    return run

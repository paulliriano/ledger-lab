"""Data validation, events, imports, adapters without credentials, redaction, reports (Parts 6-8, 17, 18, 20)."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from ledger.audit import AuditLog, redact
from ledger.config import ROOT
from ledger.data.alphavantage import AlphaVantage, parse_congress_trades, parse_insider_transactions
from ledger.data.base import AdapterUnavailable
from ledger.data.csv_provider import load_daily_bars
from ledger.data.optional_sources import Quiver, SecEdgar
from ledger.data.validation import validate_bars
from ledger.events import EventStore, assess
from ledger.journal import write_note
from ledger.models import Bar, DataStatus, EventKind, MarketEvent, Provenance
from ledger.portfolio import import_csv
from ledger.reports import daily_brief, load_json

PROV = Provenance("test", datetime(2026, 10, 28, tzinfo=UTC), None, DataStatus.VERIFIED)


# ---------- missing credentials never crash ----------
def test_adapters_without_credentials_raise_clean_unavailable() -> None:
    with pytest.raises(AdapterUnavailable):
        AlphaVantage().quote("SPY")
    with pytest.raises(AdapterUnavailable):
        list(Quiver().events("SMCI"))
    with pytest.raises(AdapterUnavailable):
        SecEdgar().recent_filings("1375365")


def test_cli_doctor_runs_with_no_keys(tmp_path: Path) -> None:
    env = {"PATH": "/usr/bin:/bin", "LEDGER_STATE_DIR": str(tmp_path)}
    r = subprocess.run(
        [sys.executable, "-m", "ledger.cli", "doctor"], capture_output=True, text=True, env=env, cwd=ROOT, check=False
    )  # noqa: S603
    assert r.returncode == 0, r.stderr
    assert "not set" in r.stdout and "MODE: PAPER" in r.stdout and "live execution disabled" in r.stdout


# ---------- bar validation ----------
def test_real_daily_fixture_validates() -> None:
    rep = validate_bars(load_daily_bars(ROOT / "data" / "fixtures" / "SPY_daily_compact.csv"), symbol="SPY")
    assert rep.ok, rep.errors


def test_bad_bars_are_flagged() -> None:
    d = date(2026, 1, 2)
    bars = [
        Bar(d, 10, 11, 9, 10),
        Bar(d, 10, 11, 9, 10),
        Bar(date(2026, 1, 3), 10, 9, 11, 10),
        Bar(date(2026, 1, 4), -1, 1, 1, 1),
    ]
    rep = validate_bars(bars)
    assert not rep.ok and len(rep.errors) >= 3


# ---------- event parsing, lag, dedupe ----------
CONGRESS = {
    "trades": [
        {
            "symbol": "SMCI",
            "politician_canonical": "Ro Khanna",
            "party": "D",
            "state": "CA",
            "transaction_type": "BUY",
            "transaction_date": "2026-07-20",
            "filed_date": "2026-08-07",
            "amount_min": "1001.00",
            "amount_max": "15000.00",
            "owner_code": "SPOUSE",
        }
    ]
}
INSIDER = {
    "data": [
        {
            "transaction_date": "2026-10-07",
            "ticker": "SMCI",
            "executive": "LIANG, CHARLES",
            "executive_title": "CEO",
            "security_type": "Common Stock",
            "acquisition_or_disposal": "S",
            "shares": "100000.0",
            "share_price": "45.02",
        },
        {
            "transaction_date": "2026-08-27",
            "ticker": "SMCI",
            "executive": "WEIGAND",
            "executive_title": "CFO",
            "security_type": "Restricted Stock Units",
            "acquisition_or_disposal": "A",
            "shares": "24093.0",
            "share_price": "0.0",
        },
    ]
}


def test_congress_parse_keeps_event_vs_filing_date() -> None:
    ev = next(parse_congress_trades(CONGRESS, since=None, provenance=PROV))
    assert ev.event_date == date(2026, 7, 20) and ev.filing_date == date(2026, 8, 7)
    assert ev.disclosure_lag_days == 18 and ev.known_date == date(2026, 8, 7)
    a = assess(ev, today=date(2026, 10, 28), already_seen=False)
    assert a.freshness == "stale" and any("45 days" in n for n in a.notes)


def test_insider_grants_are_not_signals() -> None:
    evs = list(parse_insider_transactions(INSIDER, provenance=PROV))
    sell, grant = evs
    assert assess(sell, today=date(2026, 10, 9), already_seen=False).is_signal
    assert not assess(grant, today=date(2026, 10, 9), already_seen=False).is_signal


def test_event_dedup_across_reruns(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "ev.sqlite")
    evs = list(parse_congress_trades(CONGRESS, since=None, provenance=PROV))
    first = store.ingest(evs, today=date(2026, 10, 28))
    second = store.ingest(list(parse_congress_trades(CONGRESS, since=None, provenance=PROV)), today=date(2026, 10, 29))
    assert first[0][1].is_new and not second[0][1].is_new and store.count() == 1


def test_fingerprint_ignores_whitespace_and_case() -> None:
    a = MarketEvent(EventKind.NEWS, "smci", date(2026, 1, 1), None, "Big  News", PROV)
    b = MarketEvent(EventKind.NEWS, "SMCI", date(2026, 1, 1), None, "big news", PROV)
    assert a.fingerprint() == b.fingerprint()


# ---------- portfolio import ----------
def _csv(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "h.csv"
    p.write_text("symbol,quantity,cost_basis_usd,account_label,as_of\n" + body)
    return p


def test_portfolio_import_valid_and_stale(tmp_path: Path) -> None:
    res = import_csv(
        _csv(tmp_path, "VTI,1.5,560,Fidelity Roth,2026-10-28\nSMCI,2,90,Webull,2026-10-01\n"), today=date(2026, 10, 28)
    )
    assert res.ok and res.rows[0].status is DataStatus.MANUAL and res.rows[1].status is DataStatus.STALE


@pytest.mark.parametrize(
    "row,msg",
    [
        ("VTI,-1,10,Roth,2026-10-28", "negative quantity"),
        ("VTI,1,10,Acct 123456789,2026-10-28", "account number"),
        ("V T I,1,10,Roth,2026-10-28", "bad symbol"),
        ("VTI,abc,10,Roth,2026-10-28", "not parseable"),
    ],
)
def test_portfolio_import_rejects_bad_rows(tmp_path: Path, row: str, msg: str) -> None:
    res = import_csv(_csv(tmp_path, row + "\n"), today=date(2026, 10, 28))
    assert not res.ok and msg in res.errors[0]


def test_portfolio_duplicate_rows(tmp_path: Path) -> None:
    res = import_csv(_csv(tmp_path, "VTI,1,1,Roth,2026-10-28\nVTI,1,1,Roth,2026-10-28\n"), today=date(2026, 10, 28))
    assert any("duplicate" in e for e in res.errors)


# ---------- secrets ----------
def test_redaction_scrubs_keys_tokens_and_account_numbers() -> None:
    out = redact(
        {"api_key": "abc", "note": "acct 123456789012 token ghp_abcdefghijklmnop", "nested": [{"password": 1}]}
    )
    s = json.dumps(out)
    assert "abc" not in s and "123456789012" not in s and "ghp_" not in s and '"password": 1' not in s


def test_audit_log_never_stores_secrets(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.jsonl")
    log.write("x", authorization="Bearer sk-live-1234567890abcdef", detail="acct 9876543210")
    raw = (tmp_path / "a.jsonl").read_text()
    assert "sk-live" not in raw and "9876543210" not in raw


def test_gitignore_blocks_secrets_and_private_data() -> None:
    gi = (ROOT / ".gitignore").read_text()
    for pat in (".env", "data/private/", "state/", "*.sqlite", "logs/"):
        assert pat in gi


def test_no_secrets_committed_in_repo_files() -> None:
    import re

    pat = re.compile(r"(ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|apikey=[A-Za-z0-9]{12,})")
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.suffix in {".py", ".md", ".toml", ".json", ".csv", ".yml"}:
            assert not pat.search(p.read_text(errors="ignore")), p


# ---------- reports and journal ----------
def test_daily_brief_renders_from_real_snapshot() -> None:
    snap = load_json(ROOT / "data" / "snapshots" / "2026-10-28_market_snapshot.json")
    closes = [b.close for b in load_daily_bars(ROOT / "data" / "fixtures" / "SPY_daily_compact.csv")]
    md = daily_brief(
        snap,
        today=date(2026, 10, 28),
        spy_daily_closes=closes,
        spy_monthly_raw=[700.0] * 10,
        paper=None,
        backtest_line="x",
        integrations=[("a", "b")],
        mode_line="MODE: PAPER",
    )
    assert "SMCI" in md and "filing" in md.lower() and "No paper account" in md and "Read:" in md
    assert "MODE: PAPER" in md
    # schema-1 calendar had no impact ratings: the brief must not invent a ranking (old hard-coded claim removed)
    assert "biggest scheduled volatility event" not in md and "no impact ratings" in md


def test_journal_refuses_non_vault_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        write_note("daily", "x", "# hi")


def test_journal_writes_into_real_vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".obsidian").mkdir()
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(tmp_path))
    fake = "sk" + "-" + "abcdefghijklmnopqrstuv"  # built at runtime so the repo secret scan stays clean
    p = write_note("risk", "incident 1", f"token {fake}")
    assert p.exists() and "sk-abc" not in p.read_text() and "Ledger Lab" in str(p)


def test_brief_condenses_real_world_noise() -> None:
    """Shapes seen on 2026-10-28 real data: identical congress rows, many insider lines, a 112-row calendar."""
    from ledger.reports import _events_section, _macro_section

    base = {"source": "Alpha Vantage (MCP)", "retrieved_at": "2026-10-28T20:40:00+00:00", "verification": "x"}
    cong = {
        **base,
        "kind": "congress_trade",
        "symbol": "NVDA",
        "actor": "Rep A (D-XX), self account",
        "action": "BUY",
        "shares": None,
        "price": None,
        "amount_range": "$1,001-$15,000",
        "event_date": "2026-10-01",
        "filing_date": "2026-10-22",
    }
    ins = [
        {
            **base,
            "kind": "insider_transaction",
            "symbol": "NVDA",
            "actor": "DOE, J (Director)",
            "action": "SELL",
            "shares": s,
            "price": p,
            "amount_range": None,
            "event_date": d,
            "filing_date": None,
        }
        for s, p, d in ((100, 10.0, "2026-09-01"), (300, 20.0, "2026-09-02"))
    ]
    snap = {"events": [cong, cong, cong, *ins], "retrieved_at": "2026-10-28T20:40:00+00:00"}
    q = {"NVDA": {"price": 18.0}}
    text = _events_section(snap, q, date(2026, 10, 28))
    assert text.count("Rep A") == 1 and "x3 identical rows" in text
    assert "SELL 400 sh at ~$17.50 avg in 2 reported trades, 2026-09-01 to 2026-09-02" in text
    assert text.count("Caveats:") == 1 and text.count("10b5-1") == 1
    cal = [
        {"when_utc": f"2026-10-{d}T12:30:00Z", "event": n, "impact": i, "prior": None}
        for d, n, i in (
            ("28", "Already out", "HIGH"),
            ("29", "Big one", "HIGH"),
            ("29", "Small one", "LOW"),
            ("30", "Mid soon", "MEDIUM"),
            ("27", "Old", "HIGH"),
        )
    ]
    snap["macro_calendar"] = {"items": cal}
    m = _macro_section(snap)
    assert "Big one" in m and "Mid soon" in m
    assert "Small one" not in m and "Already out" not in m and "Old" not in m
    assert "plus 1 lower-impact" in m and "next HIGH-impact release on this calendar: Big one" in m

"""Cloud runtime store: how a fresh scheduled session gets the code and state, and hands results back.

The store is the private "Ledger Lab Runtime" artifact database. Collections:

    lab_code/<id>        {path, text, sha256}            written by Paul's own build session (admin only)
    lab_state/<run_id>   {run_id, files: {name: {encoding, content}}}   one NEW doc per run, never overwritten
    lab_runs/<run_id>    run record (status, sources, orders, alerts, paper summary)
    lab_reports/<run_id> {kind, files: {name: markdown}}
    lab_control/control  {kill_switch, paused, reason, by, at}               written only from the page
    lab_control/policy_approval {sha256, approved_by, approved_at}          written only from the page
    lab_tickets/<id>     {symbol, side, usd, reason, created_at, created_by} written from the page

Runs only ever CREATE documents (new run ids), so they never need version tokens and can never overwrite
history. ``unpack`` takes the newest lab_state doc; ``pack`` writes a manifest of creates for one batch call.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ledger.config import ROOT

CODE_GLOBS = (
    "pyproject.toml",
    "src/ledger/**/*.py",
    "scripts/scheduled_run.py",
    "scripts/inbox_from_transcript.py",
    "config/*.toml",
    "data/fixtures/*.csv",
    "docs/CHATGPT_REVIEW_PROMPT.md",
)
# Not used by the scheduled cloud runs; left out so the code export stays inside one 50-write ArtifactData batch.
CODE_EXCLUDE = ("src/ledger/kernel.py",)
STATE_FILES = (
    "paper_account.json",
    "order_queue.json",
    "equity_history.json",
    "alerts.jsonl",
    "orders.sqlite",
    "events.sqlite",
    "processed_tickets.json",
    "paper_audit.jsonl",  # was missing: the paper broker's audit trail was dropped after every run
    "KILL_SWITCH",
)
_TRIMMED = ("alerts.jsonl", "paper_audit.jsonl")  # keep the snapshot small: newest 500 lines
MAX_DOC_BYTES = 240_000  # the store caps one document at 256 KiB; stop early and loudly instead of half-writing
RUN_RECORDS_KEPT = 60  # runs/<id>.json markers make runs idempotent across fresh cloud sessions
_ID = re.compile(r"[^A-Za-z0-9_\-.]")
_RUN_RECORD = re.compile(r"runs/(eod|weekly)-[0-9A-Za-z-]+\.json")


def doc_id_for(path: str) -> str:
    return _ID.sub("~", path.replace("/", "__"))[:200]


def export_code(out: Path, root: Path = ROOT) -> list[dict[str, Any]]:
    """Write one JSON doc per source file + a manifest of ArtifactData writes (op set, admin-only collection)."""
    out.mkdir(parents=True, exist_ok=True)
    writes = []
    files = sorted(
        {
            p
            for g in CODE_GLOBS
            for p in root.glob(g)
            if p.is_file() and "__pycache__" not in p.parts and p.relative_to(root).as_posix() not in CODE_EXCLUDE
        }
    )
    for p in files:
        rel = p.relative_to(root).as_posix()
        text = p.read_text(encoding="utf-8")
        doc = {"path": rel, "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest()}
        f = out / f"{doc_id_for(rel)}.json"
        f.write_text(json.dumps(doc), encoding="utf-8")
        writes.append({"op": "set", "collection": "lab_code", "doc_id": doc_id_for(rel), "file_path": str(f)})
    (out / "manifest.json").write_text(json.dumps(writes, indent=1), encoding="utf-8")
    return writes


def _doc_body(raw: Any) -> dict[str, Any]:
    """ArtifactData out_dir files hold the bare document (verified 2026-10-28)."""
    return dict(raw) if isinstance(raw, dict) else {}


def _docs(folder: Path) -> list[tuple[str, dict[str, Any]]]:
    if not folder.exists():
        return []
    return [(p.stem, _doc_body(json.loads(p.read_text(encoding="utf-8")))) for p in sorted(folder.glob("*.json"))]


def unpack(download: Path, workdir: Path, state: Path) -> dict[str, Any]:
    """Rebuild the repo (code) and state folder from documents downloaded with ArtifactData out_dir."""
    report: dict[str, Any] = {"code_files": 0, "state_from": None, "control": {}, "approved": False, "tickets": 0}
    for _, d in _docs(download / "lab_code"):
        if not d.get("path") or ".." in d["path"] or d["path"].startswith("/"):
            continue
        if hashlib.sha256(d["text"].encode()).hexdigest() != d.get("sha256"):
            raise ValueError(f"code doc {d['path']} failed its checksum")
        target = workdir / d["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(d["text"], encoding="utf-8")
        report["code_files"] += 1
    state.mkdir(parents=True, exist_ok=True)
    snaps = _docs(download / "lab_state")
    if snaps:
        # Newest real run wins. Ordering by run id would be wrong ("weekly-..." sorts after every "eod-..."),
        # and a dry-run snapshot must never become the starting state of a real run.
        real = [s for s in snaps if not s[1].get("dry_run")]
        if real:
            run_id, latest = max(real, key=lambda x: (str(x[1].get("finished") or ""), x[0]))
            snaps = [(run_id, latest)]
        else:
            snaps = []
    if snaps:
        run_id, latest = snaps[0]
        for name, f in latest.get("files", {}).items():
            if name not in STATE_FILES and not _RUN_RECORD.fullmatch(name):
                continue
            (state / name).parent.mkdir(parents=True, exist_ok=True)
            if f["encoding"] == "gzip+base64":
                data = gzip.decompress(base64.b64decode(f["content"]))
            elif f["encoding"] == "base64":
                data = base64.b64decode(f["content"])
            else:
                data = f["content"].encode("utf-8")
            (state / name).write_bytes(data)
        report["state_from"] = run_id
    for name, d in _docs(download / "lab_control"):
        if name == "control":
            report["control"] = {k: d.get(k) for k in ("kill_switch", "paused", "reason", "at")}
            (state / "control.json").write_text(json.dumps(report["control"]), encoding="utf-8")
        elif name == "live_watch":
            # real positions + stops for the nightly read-only stop check; symbols, share counts and stops only
            positions = [
                {k: p.get(k) for k in ("symbol", "shares", "stop", "entry", "since")}
                for p in d.get("positions", [])
                if isinstance(p, dict)
            ]
            (state / "live_watch.json").write_text(json.dumps({"positions": positions}), encoding="utf-8")
            report["live_watch"] = len(positions)
        elif name == "policy_approval":
            policy = workdir / "config" / "risk_policy.toml"
            if policy.exists() and hashlib.sha256(policy.read_bytes()).hexdigest() == d.get("sha256"):
                (state / "risk_policy.approved.json").write_text(
                    json.dumps(
                        {
                            "sha256": d["sha256"],
                            "approved_by": d.get("approved_by", "runtime page"),
                            "approved_at": d.get("approved_at"),
                            "note": "approved on the Ledger Lab Runtime page",
                            "kind": "paper",
                        }
                    ),
                    encoding="utf-8",
                )
                report["approved"] = True
    processed = (
        set(json.loads((state / "processed_tickets.json").read_text()))
        if (state / "processed_tickets.json").exists()
        else set()
    )
    pending = []
    for tid, d in _docs(download / "lab_tickets"):
        if tid in processed:
            continue
        try:
            usd = float(d["usd"])
        except (KeyError, TypeError, ValueError):
            continue
        if d.get("side") not in ("buy", "sell") or not str(d.get("symbol", "")).strip():
            continue
        pending.append(
            {
                "id": tid,
                "symbol": str(d["symbol"]).upper().strip(),
                "side": d["side"],
                "usd": usd,
                "reason": str(d.get("reason", ""))[:200],
                "created_at": d.get("created_at"),
            }
        )
        processed.add(tid)
    (state / "tickets_pending.json").write_text(json.dumps(pending), encoding="utf-8")
    (state / "processed_tickets.json").write_text(json.dumps(sorted(processed)), encoding="utf-8")
    report["tickets"] = len(pending)
    return report


def pack(state: Path, run_out: Path, upload: Path, *, dry_run: bool = False) -> list[dict[str, Any]]:
    """Create-only writes for one ArtifactData batch: new state snapshot, run record, reports."""
    run = json.loads((run_out / "run.json").read_text(encoding="utf-8"))
    run_id = run.get("run_id") or "unknown"
    if run.get("status") in ("DUPLICATE_SKIPPED",):
        return []
    upload.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, str]] = {}
    for name in STATE_FILES:
        p = state / name
        if not p.exists():
            continue
        if name in _TRIMMED:
            lines = p.read_text(encoding="utf-8").splitlines()[-500:]
            files[name] = {"encoding": "utf8", "content": "\n".join(lines) + ("\n" if lines else "")}
        elif name.endswith(".sqlite"):
            # gzip first: SQLite pages are mostly empty, so this is ~10x smaller and delays the 240 KB doc limit
            files[name] = {
                "encoding": "gzip+base64",
                "content": base64.b64encode(gzip.compress(p.read_bytes(), 9)).decode(),
            }
        else:
            files[name] = {"encoding": "utf8", "content": p.read_text(encoding="utf-8")}
    records = sorted((state / "runs").glob("*.json"), key=lambda p: p.stat().st_mtime)[-RUN_RECORDS_KEPT:]
    for p in records:
        files[f"runs/{p.name}"] = {"encoding": "utf8", "content": p.read_text(encoding="utf-8")}
    stamp = run.get("finished", "").replace(":", "").replace("-", "")[:15]
    snap_id = f"{'dryrun-' if dry_run else ''}{run_id}-{stamp}"
    run = {**run, "dry_run": dry_run}
    docs = {
        ("lab_state", snap_id): {
            "run_id": snap_id,
            "finished": run.get("finished"),
            "dry_run": dry_run,
            "files": files,
        },
        ("lab_runs", snap_id): run,
        ("lab_reports", snap_id): {
            "run_id": run_id,
            "kind": run.get("kind"),
            "dry_run": dry_run,
            "finished": run.get("finished"),
            "files": {p.name: p.read_text(encoding="utf-8") for p in sorted(run_out.glob("*.md"))},
        },
    }
    writes = []
    for (col, did), body in docs.items():
        f = upload / f"{col}__{did}.json"
        text = json.dumps(body, default=str)
        if len(text.encode()) > MAX_DOC_BYTES:
            raise ValueError(
                f"{col}/{did} is {len(text.encode()):,} bytes, over the {MAX_DOC_BYTES:,} byte store limit: "
                "prune old events or orders before the next run (nothing was written)"
            )
        f.write_text(text, encoding="utf-8")
        writes.append({"op": "set", "collection": col, "doc_id": did, "file_path": str(f.resolve())})
    (upload / "manifest.json").write_text(json.dumps(writes, indent=1), encoding="utf-8")
    return writes

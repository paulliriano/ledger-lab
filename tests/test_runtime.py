"""Runtime store round trip: export code, unpack into a fresh folder, run, pack create-only writes."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from ledger.config import ROOT
from ledger.runtime import export_code, pack, unpack


def test_export_unpack_round_trip(tmp_path: Path) -> None:
    code = tmp_path / "code"
    writes = export_code(code)
    assert len(writes) <= 50  # one ArtifactData batch
    assert any(w["doc_id"] == "config__risk_policy.toml" for w in writes)
    dl = tmp_path / "dl"
    (dl / "lab_code").mkdir(parents=True)
    for w in writes:
        shutil.copy(w["file_path"], dl / "lab_code" / f"{w['doc_id']}.json")
    work, state = tmp_path / "work", tmp_path / "state"
    (dl / "lab_control").mkdir()
    policy_sha = hashlib.sha256((ROOT / "config" / "risk_policy.toml").read_bytes()).hexdigest()
    (dl / "lab_control" / "policy_approval.json").write_text(json.dumps({"sha256": policy_sha, "approved_by": "u_x"}))
    (dl / "lab_control" / "control.json").write_text(json.dumps({"kill_switch": False, "paused": False}))
    (dl / "lab_tickets").mkdir()
    (dl / "lab_tickets" / "t1.json").write_text(
        json.dumps(
            {"symbol": "smci", "side": "buy", "usd": 50, "reason": "x", "created_at": "2026-10-28T14:00:00+00:00"}
        )
    )
    (dl / "lab_tickets" / "bad.json").write_text(json.dumps({"symbol": "SMCI", "side": "short", "usd": 50}))
    rep = unpack(dl, work, state)
    assert rep["code_files"] == len(writes) and rep["approved"] and rep["tickets"] == 1
    assert (work / "src" / "ledger" / "risk.py").read_text() == (ROOT / "src" / "ledger" / "risk.py").read_text()
    assert json.loads((state / "tickets_pending.json").read_text())[0]["symbol"] == "SMCI"
    # a second unpack must not re-queue the same ticket
    assert unpack(dl, work, state)["tickets"] == 0


def test_tampered_code_doc_is_refused(tmp_path: Path) -> None:
    writes = export_code(tmp_path / "code")
    dl = tmp_path / "dl" / "lab_code"
    dl.mkdir(parents=True)
    doc = json.loads(Path(writes[0]["file_path"]).read_text())
    doc["text"] += "\nimport os  # injected"
    (dl / "x.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="checksum"):
        unpack(tmp_path / "dl", tmp_path / "w", tmp_path / "s")


def test_policy_approval_for_a_different_policy_is_ignored(tmp_path: Path) -> None:
    writes = export_code(tmp_path / "code")
    dl = tmp_path / "dl"
    (dl / "lab_code").mkdir(parents=True)
    for w in writes:
        shutil.copy(w["file_path"], dl / "lab_code" / f"{w['doc_id']}.json")
    (dl / "lab_control").mkdir()
    (dl / "lab_control" / "policy_approval.json").write_text(json.dumps({"sha256": "0" * 64}))
    assert not unpack(dl, tmp_path / "w", tmp_path / "s")["approved"]


def test_pack_is_create_only_and_skips_duplicates(tmp_path: Path) -> None:
    state, out, up = tmp_path / "state", tmp_path / "out", tmp_path / "up"
    state.mkdir()
    out.mkdir()
    (state / "paper_account.json").write_text("{}")
    (state / "orders.sqlite").write_bytes(b"SQLite format 3\x00demo")
    (out / "run.json").write_text(
        json.dumps({"run_id": "eod-2026-10-28", "status": "OK", "kind": "eod", "finished": "2026-10-28T20:40:00+00:00"})
    )
    (out / "eod_review.md").write_text("# review")
    writes = pack(state, out, up)
    assert {w["collection"] for w in writes} == {"lab_state", "lab_runs", "lab_reports"}
    assert all(w["op"] == "set" and w["doc_id"].startswith("eod-2026-10-28-") for w in writes)
    snap = json.loads(Path(writes[0]["file_path"]).read_text())
    assert snap["files"]["orders.sqlite"]["encoding"] == "gzip+base64"  # SQLite pages compress ~10x
    (out / "run.json").write_text(json.dumps({"run_id": "eod-2026-10-28", "status": "DUPLICATE_SKIPPED"}))
    assert pack(state, out, up) == []


def test_unpack_takes_newest_real_snapshot_not_highest_id_and_skips_dry_runs(tmp_path: Path) -> None:
    dl = tmp_path / "dl" / "lab_state"
    dl.mkdir(parents=True)

    def snap(doc_id: str, finished: str, marker: str, dry: bool = False) -> None:
        body = {
            "run_id": doc_id,
            "finished": finished,
            "dry_run": dry,
            "files": {"paper_account.json": {"encoding": "utf8", "content": marker}},
        }
        (dl / f"{doc_id}.json").write_text(json.dumps(body))

    snap("weekly-2026-W44-x", "2026-11-01T22:00:00+00:00", "weekly")
    snap("eod-2026-11-02-x", "2026-11-02T20:40:00+00:00", "monday")
    snap("eod-2026-11-03-x", "2026-11-03T20:40:00+00:00", "tuesday-dry", dry=True)
    state = tmp_path / "state"
    rep = unpack(tmp_path / "dl", tmp_path / "w", state)
    assert rep["state_from"] == "eod-2026-11-02-x"
    assert (state / "paper_account.json").read_text() == "monday"


def test_dry_run_pack_is_labelled(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "run.json").write_text(
        json.dumps({"run_id": "eod-2026-10-27", "status": "OK", "finished": "2026-10-28T15:30:00Z"})
    )
    writes = pack(tmp_path / "state", out, tmp_path / "up", dry_run=True)
    assert all(w["doc_id"].startswith("dryrun-eod-2026-10-27") for w in writes)
    assert all(json.loads(Path(w["file_path"]).read_text())["dry_run"] for w in writes)


def test_pack_refuses_a_snapshot_over_the_store_limit(tmp_path: Path) -> None:
    state, out = tmp_path / "state", tmp_path / "out"
    state.mkdir()
    out.mkdir()
    (state / "events.sqlite").write_bytes(os.urandom(200_000))  # random bytes do not compress; base64 grows them
    (out / "run.json").write_text(json.dumps({"run_id": "eod-2026-10-28", "status": "OK", "finished": "t"}))
    with pytest.raises(ValueError, match="store limit"):
        pack(state, out, tmp_path / "up")
    assert not (tmp_path / "up" / "manifest.json").exists()


def test_run_records_survive_a_fresh_session_so_reruns_are_skipped(tmp_path: Path) -> None:
    """Regression (found in the 2026-10-28 dry run): runs/<id>.json was not in the snapshot, so a new cloud
    session would have re-run the same session and the weekly review would have counted zero runs."""
    state, out, up = tmp_path / "state", tmp_path / "out", tmp_path / "up"
    (state / "runs").mkdir(parents=True)
    out.mkdir()
    (state / "runs" / "eod-2026-10-27.json").write_text('{"status": "OK"}')
    (out / "run.json").write_text(
        json.dumps({"run_id": "eod-2026-10-27", "status": "OK", "finished": "2026-10-28T23:20:00Z"})
    )
    writes = pack(state, out, up)
    snap_file = next(w["file_path"] for w in writes if w["collection"] == "lab_state")
    dl = tmp_path / "dl" / "lab_state"
    dl.mkdir(parents=True)
    shutil.copy(snap_file, dl / "x.json")
    fresh = tmp_path / "fresh_state"
    unpack(tmp_path / "dl", tmp_path / "w", fresh)
    assert json.loads((fresh / "runs" / "eod-2026-10-27.json").read_text())["status"] == "OK"


def test_unpack_ignores_unexpected_file_names_in_a_snapshot(tmp_path: Path) -> None:
    dl = tmp_path / "dl" / "lab_state"
    dl.mkdir(parents=True)
    bad = {
        "run_id": "x",
        "finished": "t",
        "files": {
            "../escape.json": {"encoding": "utf8", "content": "x"},
            "runs/../../escape.json": {"encoding": "utf8", "content": "x"},
            "config/risk_policy.toml": {"encoding": "utf8", "content": "x"},
        },
    }
    (dl / "x.json").write_text(json.dumps(bad))
    unpack(tmp_path / "dl", tmp_path / "w", tmp_path / "s")
    assert not (tmp_path / "escape.json").exists() and not (tmp_path / "s" / "config").exists()


def test_gzip_snapshot_round_trips_through_unpack(tmp_path: Path) -> None:
    """The nightly state is stored gzip+base64; a fresh session must get the exact bytes back."""
    state, out, up = tmp_path / "state", tmp_path / "out", tmp_path / "up"
    state.mkdir()
    out.mkdir()
    blob = b"SQLite format 3\x00" + bytes(4096) * 8
    (state / "orders.sqlite").write_bytes(blob)
    (out / "run.json").write_text(
        json.dumps({"run_id": "eod-2026-10-28", "status": "OK", "kind": "eod", "finished": "2026-10-28T20:40:00+00:00"})
    )
    writes = pack(state, out, up)
    snap_w = next(w for w in writes if w["collection"] == "lab_state")
    dl = tmp_path / "dl" / "lab_state"
    dl.mkdir(parents=True)
    (dl / f"{snap_w['doc_id']}.json").write_text(Path(snap_w["file_path"]).read_text())
    fresh = tmp_path / "fresh"
    unpack(tmp_path / "dl", tmp_path / "work", fresh)
    assert (fresh / "orders.sqlite").read_bytes() == blob

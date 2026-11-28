"""Write this session's raw MCP tool answers into the inbox, byte for byte, so nobody retypes market data.

A scheduled run calls the read-only data tools first, then runs this. It reads the session transcript that
Claude Code keeps (newest *.jsonl under ~/.claude/projects), pairs each tool call with its answer and saves the
newest successful answer per inbox file. Error answers (rate limits) are skipped, so a retried call wins.
Answers too large for the conversation were saved by the harness to a file; that file is copied instead.

    python3 scripts/inbox_from_transcript.py --inbox inbox [--transcript path.jsonl]

Prints one JSON line: {"written": {file: bytes}, "missing": [...]}.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

EXPECTED_SPEC = ("SMCI", "NVDA", "AMD")
EXPECTED_CORE = ("SPY", "QQQ", "VTI", "VXUS", "SOXX")
_SAVED = re.compile(r"Output has been saved to (\S+?\.(?:txt|json))")


def target(tool: str, inp: dict[str, Any]) -> str | None:
    short = tool.rsplit("__", 1)[-1]
    sym = str(inp.get("symbol", "")).upper()
    if short == "MARKET_STATUS":
        return "market_status.json"
    if short == "GLOBAL_QUOTE" and sym:
        return f"quote_{sym}.json"
    if short == "TIME_SERIES_DAILY" and sym:
        return "spy_daily.json" if sym == "SPY" else f"daily_{sym}.json"
    if short == "TIME_SERIES_MONTHLY_ADJUSTED" and sym == "SPY":
        return "spy_monthly.json"
    if short == "TIME_SERIES_WEEKLY_ADJUSTED" and sym:
        return f"weekly_{sym}.json"
    if short == "INSIDER_TRANSACTIONS" and sym:
        return f"insider_{sym}.json"
    if short == "CONGRESS_TRADES" and sym:
        return f"congress_{sym}.json"
    if short == "bigdata_events_calendar":
        f = inp.get("filters") or {}
        if isinstance(f, str):
            try:
                f = json.loads(f)
            except json.JSONDecodeError:
                return None
        return "econ_calendar.json" if f.get("calendar_type") == "economic_calendar" else None
    return None


def _text(content: Any) -> str:
    if isinstance(content, list):
        return "".join(c.get("text", "") for c in content if isinstance(c, dict))
    return content if isinstance(content, str) else ""


def is_error(body: str) -> bool:
    head = body.lstrip()[:200]
    return (
        not head
        or head.startswith('{"error"')
        or head.startswith("Error:")
        and not _SAVED.search(body)
        or '"Information"' in head
        or '"Note"' in head
    )


def collect(transcript: Path) -> dict[str, str | Path]:
    uses: dict[str, tuple[str, dict[str, Any]]] = {}
    found: dict[str, str | Path] = {}
    for line in transcript.read_text(encoding="utf-8").splitlines():
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = (msg.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for c in content:
            if c.get("type") == "tool_use":
                uses[c["id"]] = (c.get("name", ""), c.get("input") or {})
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in uses and not c.get("is_error"):
                name, inp = uses[c["tool_use_id"]]
                fn = target(name, inp)
                body = _text(c.get("content"))
                if fn is None or is_error(body):
                    continue
                saved = _SAVED.search(body) if body.lstrip().startswith("Error:") else None
                found[fn] = Path(saved.group(1)) if saved else body
    return found


def newest_transcript() -> Path | None:
    files = sorted(Path.home().joinpath(".claude", "projects").glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default="inbox")
    ap.add_argument("--transcript")
    a = ap.parse_args()
    tx = Path(a.transcript) if a.transcript else newest_transcript()
    if tx is None or not tx.exists():
        print(json.dumps({"error": "no transcript found; write the inbox files by hand"}))
        return 1
    inbox = Path(a.inbox)
    inbox.mkdir(parents=True, exist_ok=True)
    written = {}
    for fn, body in sorted(collect(tx).items()):
        dest = inbox / fn
        if isinstance(body, Path):
            if not body.exists():
                continue
            raw = body.read_text(encoding="utf-8")
        else:
            raw = body
        try:
            json.loads(raw)
            dest.write_text(raw, encoding="utf-8")
        except json.JSONDecodeError:
            # Since Nov 14 an answer can arrive as its plain text (the bare CSV) instead of the JSON envelope, both
            # inline and when the harness saves an oversized one; wrap it so every inbox file keeps {"result": ...}.
            dest.write_text(json.dumps({"result": raw}), encoding="utf-8")
        written[fn] = dest.stat().st_size
    expected = (
        ["market_status.json", "spy_daily.json", "econ_calendar.json"]
        + [f"quote_{s}.json" for s in EXPECTED_CORE + EXPECTED_SPEC]
        + [f"{k}_{s}.json" for s in EXPECTED_SPEC for k in ("insider", "congress")]
    )
    truncated = []
    for fn in written:  # a provider preview is NOT the data; the pipeline fails it, this just says so up front
        head = (inbox / fn).read_text(encoding="utf-8", errors="replace")[:400]
        if '"preview":true' in head.replace(" ", "") or '"max_tokens_exceeded":true' in head.replace(" ", ""):
            truncated.append(fn)
    print(
        json.dumps(
            {
                "transcript": tx.name,
                "written": written,
                "missing": [f for f in expected if f not in written],
                "truncated": truncated,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

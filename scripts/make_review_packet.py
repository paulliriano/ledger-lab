"""Build the ChatGPT independent-review packet into reports/ and the vault."""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path

from ledger.config import ROOT
from ledger.journal import write_note
from ledger.reports import review_packet, write


def main() -> int:
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,  # noqa: S603
        capture_output=True,
        text=True,
        check=False,
    )
    summary = "\n".join(tests.stdout.strip().splitlines()[-5:])
    latest: dict[str, Path] = {}
    for p in sorted((ROOT / "reports").glob("*.md")):  # newest report of each kind only
        if not p.stem.startswith("review_packet"):
            latest[p.stem.rsplit("_", 1)[0]] = p
    extras = {p.stem: p.read_text(encoding="utf-8") for p in latest.values()}
    for title, doc in (
        ("Master audit", "MASTER_AUDIT.md"),
        ("Security findings", "SECURITY_FINDINGS.md"),
        ("Go / no-go", "GO_NO_GO.md"),
        ("Backtest review", "BACKTEST_REVIEW.md"),
        ("Robinhood migration", "ROBINHOOD_MIGRATION.md"),
        ("Data sources", "DATA_SOURCES.md"),
    ):
        path = ROOT / "docs" / doc
        if path.exists():
            extras[title] = path.read_text(encoding="utf-8")
    md = review_packet(ROOT, test_summary=summary, extra_sections=extras)
    stem = f"review_packet_{date.today()}"
    n = 1
    while (ROOT / "reports" / f"{stem}.md").exists():  # never overwrite an earlier packet
        n += 1
        stem = f"review_packet_{date.today()}_v{n}"
    out = write(ROOT / "reports" / f"{stem}.md", md)
    write_note("review", stem.replace("_", " "), md)
    print(f"written {out} ({len(md):,} chars). Paste it into ChatGPT, or upload the file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

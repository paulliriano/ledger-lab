"""Obsidian-compatible research journal (plain Markdown, works without Obsidian too)."""

from __future__ import annotations

import os
from pathlib import Path

from ledger.audit import redact
from ledger.config import ROOT

FOLDERS = {
    "daily": "01 Daily Briefings",
    "events": "02 Events and Disclosures",
    "company": "03 Companies",
    "strategy": "04 Strategies",
    "backtest": "05 Backtests",
    "paper": "06 Paper Trading Journal",
    "weekly": "07 Weekly Reviews",
    "risk": "08 Risk Incidents",
    "review": "09 ChatGPT Review Packets",
    "decision": "10 Decision Log",
    "config": "11 Project Config",
    "templates": "_templates",
}
PROJECT_FOLDER = "Ledger Lab"


def vault_root() -> Path:
    """The user's real vault if OBSIDIAN_VAULT_PATH points to one, else the portable vault in this repo."""
    env = os.environ.get("OBSIDIAN_VAULT_PATH", "").strip()
    if env:
        p = Path(env).expanduser()
        if not (p / ".obsidian").is_dir():
            raise FileNotFoundError(f"{p} is not an Obsidian vault (no .obsidian folder); refusing to write")
        return p / PROJECT_FOLDER
    return ROOT / "vault" / PROJECT_FOLDER


def ensure_structure(root: Path | None = None) -> Path:
    root = root or vault_root()
    for name in FOLDERS.values():
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def write_note(kind: str, filename: str, markdown: str, root: Path | None = None) -> Path:
    if kind not in FOLDERS:
        raise ValueError(f"unknown note kind {kind}")
    root = ensure_structure(root)
    safe = "".join(ch for ch in filename if ch.isalnum() or ch in " -_.").strip() or "note"
    path = root / FOLDERS[kind] / (safe if safe.endswith(".md") else safe + ".md")
    path.write_text(str(redact(markdown)), encoding="utf-8")
    return path

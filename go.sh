#!/usr/bin/env bash
# Start a Ledger Lab session on the laptop: activate the venv and open Claude Code here.
# Usage (type it by hand):  cd ~/ledger-lab && bash go.sh
cd "$(dirname "$0")" || exit 1
# shellcheck disable=SC1091
source .venv/bin/activate || { echo "No .venv here. Run the install steps in README.md first."; exit 1; }
ledger doctor | head -3
exec claude

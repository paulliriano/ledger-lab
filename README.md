# ledger-lab

Paul's personal market intelligence + backtesting + **PAPER-ONLY** trading lab.

It watches the market and insider / congressional disclosures, tests ideas honestly on real history, simulates trades
with hard risk limits (including the **$200 speculative cap**), and writes everything into an Obsidian journal.
It cannot place a real order. That is by design and enforced by tests.

## 5-minute setup (on your laptop)
```bash
unzip ledger-lab.zip && cd ledger-lab
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
pytest                                                   # all tests should pass
cp .env.example .env                                     # optional: add a free Alpha Vantage key
ledger policy approve                                    # YOU approve the risk limits (type the phrase)
ledger doctor                                            # shows what is connected and what is skipped
```

## Everyday commands
| Command | What it does |
|---|---|
| `python scripts/run_daily.py --inbox data/inbox/2026-10-27 --demo-paper` | Runs the same pipeline as the cloud EOD task on saved MCP answers: brief, EOD review, backtest, SMCI note, guardrail demo |
| `ledger doctor` / `ledger mode` | Mode banner (RESEARCH / PAPER / LIVE), policy status, every reason live is blocked |
| `ledger live-gate-test` | Proves the disabled live flag blocks execution (prints PASS) |
| `ledger emergency-stop` | Kill switch on + the manual checklist (disable tasks, disconnect brokers) |
| `ledger backtest` | Re-runs the SPY trend vs buy-and-hold study (look-ahead safe, with costs and a locked holdout) |
| `ledger paper buy SMCI 50 --reason "my thesis"` | Simulated buy through the risk engine (uses the latest snapshot quote) |
| `ledger paper status` | PAPER cash, positions, reconciliation |
| `ledger kill on --reason "stop"` / `ledger kill off --reason "why"` | Kill switch for all simulated orders and scheduled runs |
| `ledger import-portfolio my_fidelity.csv` | Validates your holdings export locally. Nothing is uploaded |
| `python scripts/make_review_packet.py` | Builds the ChatGPT review packet |

## What is where
| Folder | Contents |
|---|---|
| `src/ledger/` | The code (standard library only) |
| `config/` | Human-owned risk policy and watchlist |
| `data/fixtures/`, `data/snapshots/` | Real data pulled 2026-10-28 with source + timestamp on every file |
| `reports/` | Generated briefs, backtests, research notes, paper sessions |
| `vault/Ledger Lab/` | Obsidian journal (open the `vault` folder in Obsidian) |
| `src/ledger/execution/` | Mode, router, order journal, alerts, and the disabled live gateway |
| `automation/` | Exact prompts of the two scheduled tasks |
| `runtime/` | Source of the "Ledger Lab Runtime" page (controls, policy approval, runs, reports) |
| `docs/` | Start with `MASTER_AUDIT.md`, `GO_NO_GO.md`, `INSTITUTIONAL_REVIEW.md` and `MONDAY_LIVE_RUNBOOK.md`; then ROBINHOOD_MIGRATION, AUTOMATION_RUNBOOK, SECURITY_FINDINGS, CONNECTOR_INVENTORY, BACKTEST_REVIEW |

## Put it on GitHub (private)
```bash
gh repo create ledger-lab --private --source . --push
```
`.gitignore` already blocks `.env`, `state/`, logs, databases and anything under `data/private/`.

## Ground rules
- PAPER only. Live execution is not implemented (see `docs/LIVE_EXECUTION_FUTURE.md`).
- Webull is retired (2026-10-28). Robinhood is the intended future venue but is not connected, and ledger-lab
  **cannot** gate an MCP connector's order tools. Read `docs/ROBINHOOD_MIGRATION.md` before connecting it anywhere.
- Backtested numbers are hypothetical. Paper numbers are simulated. Neither is a promise.
- Every claim in a report has a source, or is labelled *Read:* (interpretation) or estimate.

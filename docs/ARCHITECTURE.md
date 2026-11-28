# Architecture

```
                 +-------------------------- config/ (human-owned) ---------------------------+
                 | risk_policy.toml (hash-locked)   watchlist.toml                            |
                 +------------------------------------+---------------------------------------+
                                                      | read-only
 data sources                                         v
 +--------------------+     +-------------------+    +--------------------+    +-------------------+
 | Alpha Vantage      |---->| data/ adapters    |--->| validation         |--->| events.py         |
 | SEC EDGAR          |     | (swappable,       |    | (bars, staleness,  |    | dedupe by         |
 | Quiver (optional)  |     |  degrade cleanly) |    |  partial bars)     |    | fingerprint,      |
 | CSV / MCP snapshots|     +-------------------+    +--------------------+    | filing-lag notes  |
 +--------------------+                                                         +---------+---------+
                                                                                          |
                     +----------------------+        +---------------------------+        v
                     | backtest.py          |        | research.py               |<---- evidence
                     | look-ahead safe,     |        | fixed evidence template   |
                     | costs, walk-forward, |        | (bull, bear, invalidation)|
                     | locked holdout       |        +---------------------------+
                     +----------+-----------+
                                | verdict only
                                v
   order request ----->  risk.py  (deterministic, fails closed, no setters) ----> paper/broker.py
   (strategy, Paul,        ^  kill switch file                                     simulated fills,
    or an AI model)        |  $200 speculative cap at cost                         reconciliation,
                           |  freshness, duplicates, breakers                      atomic state, audit
                                                                                         |
                                                    paper/live_guard.py: LiveBroker raises on construction
                                                                                         v
                                          reports.py  ->  reports/*.md  +  vault/ (Obsidian)  +  review packet
```

## Module map

| Concern | Module | Notes |
|---|---|---|
| Data ingestion | `ledger/data/alphavantage.py`, `optional_sources.py`, `csv_provider.py` | Every adapter raises `AdapterUnavailable` instead of crashing |
| Validation + storage | `ledger/data/validation.py`, `ledger/events.py` (SQLite) | Duplicate, ordering, OHLC, staleness, partial-month checks |
| Market + alt-data analysis | `ledger/events.py`, `ledger/reports.py` | Event date vs filing date kept separate; `known_date` is what backtests may use |
| Strategy research | `ledger/research.py`, `ledger/backtest.py` | Notes cannot render with a missing field |
| Backtesting | `ledger/backtest.py` | Baselines first; walk-forward; locked holdout; sensitivity; costs |
| Portfolio tracking | `ledger/portfolio.py` | CSV only; rejects account numbers; marks stale rows |
| Risk controls | `ledger/risk.py`, `ledger/config.py`, `ledger/killswitch.py` | Policy is hash-locked; human approval at a real terminal |
| Paper execution | `ledger/paper/broker.py` | No network imports (enforced by tests) |
| Reporting | `ledger/reports.py`, `scripts/run_daily.py` | Observation vs *Read:* interpretation vs action |
| Journal | `ledger/journal.py` | Writes to your Obsidian vault only if it really is a vault |
| Audit logging | `ledger/audit.py` | Append-only JSONL, secrets redacted |
| Scheduling | `docs/SCHEDULING.md` | Uses your existing Claude scheduled task; local cron optional |

## Why standard library only
Zero runtime dependencies means no supply-chain risk, nothing to pin, and it runs on any laptop with Python 3.11+.
Dev tools (pytest, ruff, mypy) are optional extras.

# Candidate repositories: review (Part 4)

All six were shallow-cloned into an isolated scratch folder and read. **None were executed or installed.**
Review date 2026-10-28.

| Repo | License | Last commit | What it is | Network / execution surface | Verdict |
|---|---|---|---|---|---|
| Jakeschincariol/trader-skill | MIT | 2026-10-14 | 11 Claude skills: 13F copycat, Congress (House PTR) reader, budget sizing, risk, broker tickets | Reads House Clerk + EDGAR + news over HTTP. `trader-broker` documents connecting Alpaca / IBKR MCP; its own `ticket.py` does not call a broker | **Borrow ideas, do not install.** Overlaps our risk + event engine. Its Pelosi PTR parser is a good reference if you ever want raw House data |
| Jakeschincariol/day-trader-skill | MIT | 2026-10-20 | Day-trading variant of the same pack (entry / exit / scanner / timemachine) | Same as above | **Skip.** Day trading conflicts with a $200 cap and a full-time student schedule |
| alexful2/agentic-trading-journal | MIT | 2026-06-17 | Claude Code skills on an Obsidian vault: daily news, deep dives, weekly / quarterly reviews | Pulls Stooq / yfinance / FMP; has a dashboard deploy script | **Borrow the vault structure and review cadence** (done: our vault folders and weekly review mirror it). Do not install the scripts |
| vincal848/regime-trader | MIT | 2026-10-20 | Hourly SPY Gaussian-HMM regime trader, IBKR paper only, strong tests | IB Gateway, optional Anthropic API | **Best engineering reference.** Its own README reports walk-forward Sharpe **-0.96 vs buy-and-hold 1.08**: the fancy HMM model failed its gates. Matches our finding that simple rules did not beat holding SPY either |
| EUGMsub/RobinhoodAgenticTrader | MIT | 2026-08-13 | Guardrailed LLM agent on Robinhood's agentic MCP | **Places real orders** (author placed a live $3 VOO order) | **Skip.** Real-money execution is out of scope |
| Ut8v/NOMO | MIT | 2026-08-17 | Self-hosted chat UI for Robinhood agentic accounts | **Places real orders after confirmation**; Node app with many deps | **Skip.** Out of scope, large dependency tree |

**Smallest useful set to install: zero.** ledger-lab already covers sizing, risk, events, journal and backtests with
standard-library Python only. Installing overlapping skill packs would add prompt-injection surface (skills that read
web pages and also know how to trade) for no new capability.

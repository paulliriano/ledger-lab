# Phase 1 audit: environment, integrations, permissions

Audit date: 2026-10-28, 10:04 to 10:20 ET. Every status below comes from a safe, read-only test run in this session.
No secrets, account numbers or private holdings are recorded here.

## 1. Workspace and repository

| Item | Finding | Evidence |
|---|---|---|
| Existing project repo | **None found.** The cloud workspace had no git repo, and the GitHub listing for this account returned zero repositories. | `git status` -> not a repo; repo listing -> `[]` |
| GitHub CLI auth | **Blocked.** The session GH token is invalid, so nothing can be pushed from here. | `gh auth status` -> "token in GH_TOKEN is invalid" |
| Python / Git / gh / Node | Python 3.13, Git 2.43, gh 2.89, Node 22 available | version commands |
| Outbound network from shell | Only package registries and GitHub. Alpha Vantage, SEC, Yahoo, Stooq hosts are refused by the sandbox proxy. Market data in this build therefore came through MCP connectors, then saved as dated fixtures. | proxy `connect_rejected` |
| Obsidian | Not reachable (no device link to your computer this session). A portable vault was created inside the project. | no device tools present |
| Result | New local repo `ledger-lab` created with git, committed locally, **not pushed**. | `git log` |

## 2. Integration inventory

| Integration | Status | Permissions | Safe test and result | Requirements | Cost | Risk | Recommendation |
|---|---|---|---|---|---|---|---|
| **Alpha Vantage** (MCP) | Verified working | Read-only data | `MARKET_STATUS` ok; SPY daily + monthly adjusted bars returned; SMCI congress trades and insider transactions returned | Connected | Free tier ~25 calls/day | Rate limits; insider feed lacks Form 4 filing dates | **Use** as primary price + alt-data source. Replaces Quiver for now |
| **Webull** (MCP) | Verified working | **TRADING** authorized on 1 cash account | `get_account_authorization` -> category Trading; `get_stock_snapshot` returned live quotes | Connected | Free | **HIGH: an AI client can place real orders. The daily scheduled agent runs with auto-approval.** | **Switch to Non-Trading now** (finding S1). Keep for read-only quotes |
| **Financial Datasets** (MCP) | Blocked | Read-only data | `get_stock_prices SPY` -> "balance is $0.00" | Prepaid credits | Usage-based | Daily agent lists it and will fail on it | **Skip** (Alpha Vantage + Webull cover it). Remove from the daily task |
| **Era Context** (MCP) | Installed, data hidden | Read + some write tools (billing, connections) | `holdings summary` -> 0 visible, 4 accounts hidden by plan | Paid plan to see Fidelity / SoFi | Paid tiers | Has `billing__upgrade` and connect / disconnect tools | **Test later**; use manual Fidelity CSV import instead (free) |
| **TEXT TO QUANT** (MCP) | Verified working | Backtests on their servers | `get_usage` -> free tier, crypto only, 5 lifetime backtests | Paid plan for stocks | Paid | Credits; crypto-only on free | **Skip** for stocks; our local engine is free and unlimited |
| **Bigdata.com** (MCP) | Installed, untested | Read-only research | not called (no need yet) | Connected | Unknown | Low | **Test later** for news with citations |
| **LunarCrush** (MCP) | Installed, untested | Social data | not called | Connected | Unknown | Hype data is noisy | **Skip** for signals |
| **Clear Street** | Shown as connected; tools **not loaded** in this session | Unknown | not callable here | Check connector settings | Unknown | Has write (trading) tools per its own docs | **Skip** unless you need it |
| **Gmail / Calendar / Drive / Sheets** | Used by your existing daily agent | Send email, create events, edit sheet | not re-tested (agent's last run succeeded 2026-10-28 09:47 ET) | Connected | Free | Low; agent is told not to touch others' mail | **Use** (already running) |
| **Quiver Quantitative** | Missing | n/a | Official MCP page blocked by sandbox allowlist; only a **community** MCP found (not affiliated with Quiver) | API token; most datasets paid | Paid | Third-party code with your token | **Skip for now**. Adapter interface built and tested without a token |
| **Liquid Co-Invest** | Missing | Would be read + **order placement** (spot, perps, prediction markets) | Docs page blocked by allowlist; public MCP listing says no paper mode and no server-side risk controls | Personal MCP token | Unknown | **High**: perps + leverage tools; "your agent owns risk" | **Skip**. Not compatible with paper-only policy |
| **ChatGPT** | Not connected (and not shared with Claude) | n/a | n/a | You paste the review packet | Your plan | None | **Use manually** with `docs/CHATGPT_REVIEW_PROMPT.md` |

## 3. Scheduled tasks found

| Task | Schedule | Approval mode | Last run | Notes |
|---|---|---|---|---|
| Daily Autonomous Finance Agent | 9:45 AM ET daily | **auto** (runs without asking) | succeeded 2026-10-28 09:47 ET | Prompt forbids trading, but the only thing stopping a real Webull order is that prompt. Also references Financial Datasets (now $0). |

## 4. Security findings (Phase 2), ranked

| # | Severity | Finding | Smallest safe fix | Who |
|---|---|---|---|---|
| **S1** | **High** | Webull connector has **Trading** authorization while an auto-approved scheduled agent has it loaded. A prompt injection in an email or news page the agent reads is the classic way this goes wrong. | In Webull's Claude / AI authorization settings, change the account to **Non-Trading**. Optionally also set Webull `place_*` / `revoke_*` tools to "Never allow" in claude.ai connector settings. | **You** (I did not change permissions, per the brief) |
| S2 | Medium | Era Context and Clear Street expose money-adjacent write tools (billing upgrade, connect / disconnect, orders). | In connector settings, set those write tools to "Needs approval" or off. | You |
| S3 | Medium | Daily agent depends on Financial Datasets which now errors ($0 balance). | Remove it from the task's connectors, or add credits. | You (or ask me to edit the task) |
| S4 | Low | GitHub token in this sandbox is invalid, so code cannot be pushed. | Create a private repo and push from your laptop (README section "Put it on GitHub"). | You |
| S5 | Low | Insider feed has no Form 4 filing dates, which risks look-ahead in any insider backtest. | Code treats trade date as known date and flags it; confirm via SEC EDGAR before backtesting insider signals. | Done in code |

## 5. Shortest safe path to a working system

1. Fix S1 (two minutes, biggest risk reduction).
2. Unzip `ledger-lab`, run `python -m pip install -e ".[dev]"`, `pytest`, `ledger policy approve`.
3. Add a free Alpha Vantage key to `.env` so the adapters can pull data from your own laptop.
4. Use the daily brief + paper journal for 4 weeks before any real-money decision.

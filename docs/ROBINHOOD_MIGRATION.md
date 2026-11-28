# Robinhood migration (Webull retired), 2026-10-28

Status: **Webull is no longer the active broker anywhere in ledger-lab.** Robinhood is the *intended* future live venue
only. It is not connected, not called, and not reachable from the paper path. No real order, account, deposit or
permission change was made by this migration.

## 1. Backup taken first
| What | Where |
|---|---|
| Git tag before any change | `pre-robinhood-migration-2026-10-28` (on commit 76b9be0) |
| Full tarball of the repo + state | `ledger-lab-pre-robinhood-20261028-1046.tgz`. It was made in the build workspace; the state it holds is not in the zip. |

## 2. What changed
| Area | Before | After |
|---|---|---|
| Active broker config | none (paper only), Webull named as data source and "trading-authorized" risk | `config/execution.toml`: `mode = "PAPER"`, `broker = "none"`, `live_execution_enabled = false` |
| Market data | Webull snapshot quotes + Webull macro calendar | Alpha Vantage `GLOBAL_QUOTE` / `TIME_SERIES_DAILY` (end of day) + Bigdata.com economic calendar (with impact ratings) |
| Disclosures | Alpha Vantage | Alpha Vantage (unchanged). SEC EDGAR is still the primary source to confirm Form 4s |
| Scheduled research agent ("Daily Autonomous Finance Agent") | Called Webull tools, auto-approved | Prompt rewritten: Webull retired, Robinhood / Clear Street / Composio forbidden, prices from Alpha Vantage. **Disabled** (see section 5) |
| Execution routing | Paper broker only | `ledger.execution.router`: RESEARCH -> blocked, PAPER -> paper broker, LIVE -> `LiveGateway`, which is hard-blocked (`LIVE_TRANSPORT_IMPLEMENTED = False`) |
| Future live venue | (none) | `broker = "robinhood_mcp"` is the only value the live gate accepts, and only together with eight other conditions. See `docs/LIVE_EXECUTION_FUTURE.md` |

## 3. Remaining Webull references (kept on purpose)
| Where | Why it stays |
|---|---|
| `data/snapshots/2026-10-28_market_snapshot.json` | Historical record of what the first build saw. Not used by any current code path |
| `reports/*_2026-10-28.md`, `vault/.../2026-10-28 *` | Historical reports. The brief and the backtest now carry a SUPERSEDED banner; the content below each banner is unchanged |
| `vault/Ledger Lab/08 Risk Incidents/2026-10-28 S1 Webull trading authorization.md` | Open risk incident until you confirm Webull is Non-Trading |
| `docs/00_AUDIT.md` | Phase 1 audit, historical |
| `tests/test_no_live_path.py` | `webull` is on the **forbidden import** list (keeps it out) |
| `tests/test_data_events_reports.py` | A fake CSV row uses the word "Webull" as an account label in the holdings-import test |
| `src/ledger/cli.py` `emergency-stop` checklist | Tells you to disconnect Webull too in an emergency |
| `automation/*_task_prompt.md` and the two new scheduled tasks | "Never call any tool from Webull" |
| `state/` (git-ignored, not shipped) | The build sandbox's paper audit log from the first session |

## 4. Webull: what YOU need to do (I cannot verify or change it)
I did not and cannot confirm Webull's Claude permissions from here. Until you see it yourself, treat Webull as still
**trading-authorized**.

1. **Webull app or web > Settings > API / AI agent / Claude authorization** (the wording varies): change the account's
   authorization from *Trading* to **Non-Trading**, or revoke Claude's access completely.
2. **claude.ai > Settings > Connectors > Webull**: either disconnect it, or open its tool list and set every
   `place_*` and `revoke_instruction` tool to **Never allow** (or "Needs approval").
3. Tell me when it's done. I'll re-run `get_account_authorization` read-only to confirm the change, then close incident S1.

Why this matters even though the agent is told not to trade: every claude.ai connector is attached to **every**
scheduled task automatically. The scheduler has no setting to remove one. An unattended run with Webull's order tools
loaded is protected by nothing but its prompt, and a prompt is not a control.

## 5. Robinhood MCP: status and how to connect it safely
| Check | Result |
|---|---|
| Duplicate config in this workspace (`claude mcp list`, `~/.claude.json`, `.mcp.json`) | **PASS**: none configured |
| Endpoint reachability from this cloud workspace | **BLOCKED**: `agent.robinhood.com` is not on this session's network allowlist (proxy 403) |
| Non-mutating capability check (list tools, read account metadata) | **BLOCKED**: not connected; your sign-in is required and must happen on your machine |
| Added as a claude.ai connector | **NOT DONE, on purpose** (it would attach order tools to every scheduled task) |

Official setup (Robinhood support page "Onboarding an external agent", fetched 2026-10-28):
- Endpoint: `https://agent.robinhood.com/mcp/trading`
- Claude Code: `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading`,
  then type `/mcp`, select `robinhood-trading` and authenticate. You are prompted to open an "MCP account" (the
  Agentic account) during authentication.
- Needs a primary individual investing account in good standing. The Agentic account counts toward the
  10 self-directed account limit, and the agent can **only trade in that account**.
- Tool categories: equities, options, crypto, account/portfolio, watchlist, market data.

From a third-party summary (Walnut, not affiliated with Robinhood; checked against Robinhood pages on 2026-10-16), **not verified first-hand**:
- Trade approvals are **OFF by default for external (MCP) agents**. Turn them on under Safety Controls on the MCP account tab. Robinhood says those controls are still rolling out.
- External agents can **read all** your Robinhood accounts, including account numbers, positions and balances. Your main account is view-only to them.
- No per-trade dollar cap is documented. The Agentic account balance is the real ceiling.

**Recommended way for you to connect it (when you decide to, not now):**
1. Use **Claude Code on your own laptop**, in a project folder. Do not add it as a claude.ai connector. Run the
   `claude mcp add` command above, then `/mcp` and sign in yourself in the browser.
2. Open the Agentic account with **$0** and leave it at $0 while testing.
3. Turn trade approvals **ON** in Robinhood Safety Controls before you ask the agent anything.
4. In Claude Code, keep the default permission mode (ask before each tool), and deny the order tools:
   `/permissions` -> deny `mcp__robinhood-trading__place_*` and `mcp__robinhood-trading__cancel_*`.
5. Ask only read-only questions (list accounts, positions, quotes). Then tell me which tool names appeared, so the
   capability list in this doc can be filled in from a real session.

## 6. The limitation I must state plainly
**ledger-lab cannot sit in front of Robinhood's order tools.** An MCP connector attached to Claude exposes
`place_*` tools directly to the model. Any Claude session with the connector loaded can call them without going
through ledger-lab's risk engine, router, journal or kill switch. The risk engine only governs orders that
ledger-lab itself creates. For any Claude session that has the connector, the controls that actually bind are:

1. Robinhood's own: trading is confined to the Agentic account, trade approvals (if ON), its funding, and disconnecting.
2. Claude's own: per-tool permission settings ("Never allow" / "Needs approval") and not attaching the connector.

So this repo does **not** claim to enforce the $200 cap, the order limits or the kill switch on Robinhood. To make
the risk engine binding, a future live phase would need a **gateway that holds the only credential** and exposes no
order tools to the model. That means an official Robinhood API with keys, or Robinhood-side limits, plus a
LiveTransport that is called only by `LiveGateway`. No such path exists today. `LIVE_TRANSPORT_IMPLEMENTED` stays
`False`, and tests fail if any code imports a Robinhood client or names its order tools.

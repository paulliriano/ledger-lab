# Ledger Lab system audit and autonomous-trading plan (Mon Nov 9 2026)

Scope: Paul's "Autonomous trading execution" and "Full GitHub, Claude Code & Robinhood MCP audit" requests.
Following his own section 9: audit first, change nothing live, propose a policy, and activate only after his
explicit approval. No real order was placed, modified or canceled for this audit. No secrets are in this file.

## 1. Bottom line

- The research and paper side is solid and runs on its own: nightly EOD paper run, Sunday review, weekend data
  pulls, weekly scan, 7 daily and 11 weekly paper books, HMM forward book. 200+ tests, ruff and mypy clean.
- Live trading is assisted on purpose: Claude does the work, Paul gives one yes and one tap. Today's first attempt
  failed on an order-type mismatch (fractional LIMIT), now fixed (dollar-based MARKET, `/trend-buy`).
- Autonomous live trading is NOT possible today, and not only because of rules: the Robinhood connection lives in
  Claude Code on Paul's Chromebook, which is not an always-on machine, and the cloud scheduled tasks have no
  Robinhood connection. Six separate gates stand between here and unattended orders (section 4).
- Honest finding: no strategy has yet passed the lab's own bar (beat holding in every window). The live candidate,
  Trend 40-week on SPY, is drawdown insurance that trades a few times a year. Automating it saves about two minutes a
  trade. Automation adds speed, not edge.
- One security issue needs Paul now: the two unattended scheduled tasks still carry about 27 connectors, including
  Webull and Clear Street (brokerages), Gmail, Drive and Composio, with auto-approve. Remove them (section 6).

## 2. GitHub repositories

### multica-ai/andrej-karpathy-skills
- What: one set of coding guidelines (think before coding, simplicity first, surgical changes, goal-driven
  execution) packaged as a Claude Code skill, a CLAUDE.md and a Cursor rule. MIT. Very popular. No executable code
  seen.
- Status here: already installed as `.claude/skills/karpathy-guidelines/` (pinned, with SOURCE.md) and referenced from
  CLAUDE.md "Coding style". Nothing else to add.
- Caution: its README installs from `forrestchang/andrej-karpathy-skills`, a different owner than the page. Keep the
  pinned copy; do not run the curl or plugin install from an unverified owner.
- Benefit: better code changes. No effect on trading results.

### open-free-llm-api/awesome-freellm-apis
- What: a Markdown directory of free LLM API providers (Groq, Gemini, Mistral, Cohere, NVIDIA NIM, OpenRouter,
  Cerebras and others) with rate limits and config snippets. MIT, active (updated Nov 8 2026). No code to install.
- Problems found: its quick-reference table lists a third-party base URL (api.aionlabs.ai) for Google Gemini and
  Cohere, which would send those keys to another company; inconsistent counts; snippets hard-code keys; some entries
  route through little-known gateways.
- Benefit to Ledger Lab: small. The lab's decisions are deterministic Python, not LLM calls, and Claude Code itself
  runs on Paul's Claude plan. A free model could at most summarize news, and its output would be data, never a
  trading signal.
- Recommendation: do not wire any of these into the trading path. If ever used for summaries, only first-party
  endpoints (e.g. Google's own Gemini URL), keys in environment variables, never in files or chat.

## 3. Claude Code environment (this repo)

| Item | State | Note |
|---|---|---|
| CLAUDE.md | Current | Hard rules, assisted procedure (updated Nov 9: dollar-based market for fractional), coding style, vault memory |
| Skills | karpathy-guidelines | Pinned copy, MIT |
| Commands | `/trend-buy`, `/audit-robinhood` | New Nov 9 |
| Settings | defaultMode default; ask on `mcp__robinhood-trading__*`; deny option/crypto/transfer tools | Tested |
| Hook | `robinhood_guard.py` PreToolUse | Blocks any order without a CLEARED `ledger live-check` for the same symbol, side and dollars in the last 15 min; 3% price collar on limits; stop checks separate; kill switch; fails closed. Tested, incl. dollar-based market |
| Paper risk policy | approved, $200 cap | Human-owned, hash-checked |
| Live risk policy | DRAFT, not approved | $200 cap, $50/order, 2 orders/day, $20 daily loss, 15% drawdown, 120 s quote age, per-order approval ON |
| execution.toml | PAPER | Live execution disabled |
| Launcher | `go.sh` | venv + doctor + claude |
| Laptop warning "57 MCP servers need authentication" | Harmless | Only Robinhood matters; leave the rest unauthenticated |
| Laptop auto mode | Was ON today | Turn OFF (Shift+Tab) for trading sessions |

Gaps found and fixed today: fractional LIMIT could not be completed in the app; the plan file was missing on the
laptop; the long paste prompt (now `/trend-buy`). Gap still open: the duplicate-check key does not include order
type, so a canceled limit blocks a market retry the same day. This is left as is on purpose: it is the guard that
prevents double orders, and a one-day wait costs nothing on a weekly rule.

## 4. Robinhood MCP and every gate in front of unattended orders

Known from Nov 9 on the laptop (to be confirmed by `/audit-robinhood`): server `robinhood-trading`; read tools for
account, quotes, positions, orders and earnings calendar; `review_equity_order`, `place_equity_order`,
`cancel_equity_order`; `place_equity_order` fields include symbol, side, type, quantity, dollar_amount, limit_price,
time_in_force, market_hours, ref_id. With trade approvals ON, a placed order waits for Paul in the app.

Gates, from broker to code:
1. Robinhood "trade approvals" ON for the Agentic account (broker side; only Paul can change it in the app).
2. Where the connection lives: Robinhood MCP is only in Claude Code on the Chromebook. Cloud scheduled tasks cannot
   reach it. Unattended trading would need an always-on runner that has the Robinhood connection.
3. CLAUDE.md hard rules: no orders from scheduled or unattended runs; Paul's yes in chat for every order.
4. Claude Code permissions: ask rule on every Robinhood tool; defaultMode default.
5. Guard hook: a fresh CLEARED live-check per order (this one can stay under autonomy; it is the risk engine).
6. Live risk policy: `require_human_approval_per_order = true`, not approved; execution.toml PAPER.

Webull: a claude.ai connector, attached to the two scheduled tasks. Not used by the lab. This audit did not inspect
its permissions and makes no claim that any Webull access was revoked.

## 5. Proposed policy for a FUTURE autonomous stage (DRAFT, NOT APPROVED, NOT ACTIVE)

For Paul to read, change and approve himself, only after the stage gates in section 7 are met.

| Limit | Proposed |
|---|---|
| Account | Robinhood Agentic account only, funded at or below $200 |
| Instruments | SPY, QQQ, IWM, VTI only. No single stocks, options, crypto, margin, shorts, transfers |
| Strategy | Trend 40-week only (weekly close vs 40-week average), the one with live history |
| Order | Dollar-based market, regular hours 10:00-11:30 AM ET only, ref_id = live-check key |
| Max per order | $50 |
| Max total exposure | $200 at cost |
| New entries per day | 1 (orders per day 2, entry + exit) |
| Daily loss limit | $10 realized + unrealized, then no new entries that day |
| Drawdown kill | -10% from the account peak: kill switch ON automatically, Paul must reset |
| Fail closed | Any missing quote, stale quote (>120 s), reconcile mismatch, unknown order status, or broker error: no order, alert Paul |
| Fill confirmation | Read order status after every submit; never resubmit until status is known |
| Notifications | Push to Paul's phone on every order, fill, reject and kill |
| Changes | Any change to this table needs Paul's edit and `ledger policy approve --live` (typed phrase) |

## 6. Security actions for Paul (now)

1. claude.ai, Scheduled tasks, "Ledger Lab EOD paper run": keep only Alpha Vantage and Bigdata.com connectors.
2. "Ledger Lab Sunday weekly review": remove all connectors (it needs none).
3. Never paste account numbers in screenshots (seen in several today).
4. Laptop Claude Code: auto mode OFF for trading sessions.

## 7. Staged plan with gates

| Stage | What | Gate to move on |
|---|---|---|
| 0 Assisted (now) | `/trend-buy`, Paul's yes and tap | 10 live orders filled, recorded and reconciled with zero mismatches |
| 1 Shadow autonomy | The system writes the exact order it WOULD place each Monday, Paul compares with what he did | 4 weeks with every shadow order matching the plan |
| 2 Policy | Paul edits section 5 into risk_policy.live.toml and approves it | Paul's typed approval |
| 3 Runner | Decide where an always-on runner with the Robinhood connection lives (not the Chromebook) and test it in PAPER | 2 weeks of paper fills through that runner with no errors |
| 4 Live autonomy | Paul turns Robinhood approvals off himself; CLAUDE.md rules updated by Paul | Starts at $50, reviewed weekly |

## 8. Paul's requests merged, with status

| # | Requirement (from the two Nov 9 specs and the audit request) | Status |
|---|---|---|
| 1 | Audit infrastructure, broker tools, approvals, risk rules | This report; `/audit-robinhood` finishes the broker part on the laptop |
| 2 | Research engine: many sources, cross-checks, backtests, out-of-sample, walk-forward, paper | Built: daily_lab, ticker_scan (holdout + luck test + Monte Carlo), HMM walk-forward, 42-ETF study, 18 paper books |
| 3 | Pre-trade validation (ticker, quote freshness, entry rule, history, R:R, size, buying power, exposure, liquidity, exits, restrictions) | Built into `ledger live-check` + guard hook; fails closed |
| 4 | Execute qualifying orders without per-order approval | Blocked by gates 1-6 (section 4). Needs an always-on runner and Paul's own actions; cannot be switched on by an AI |
| 5 | Hard limits outside the model, daily loss stop, no averaging down, no margin/shorts/options | Built: hash-locked policy files, risk engine, guard hook, kill switch |
| 6 | Duplicate-order IDs, max order value, reconcile, preview, fill confirmation, slippage, kill switch, logs | Built: live-check key, guard, live-reconcile, review step, live-record, kill switch, journal. Slippage report: next |
| 7 | Monitoring: stops, take profit, volatility, earnings, drawdown | Built: nightly livewatch alerts, earnings block, weekly scan, drawdown limit |
| 8 | Reporting after every trade and daily | Built: live-status, EOD review, Sunday review, pull log |
| 9 | Staged activation: audit, paper test, validate, policy, approval, then live | Section 7 |
| 10 | GitHub repos evaluated | Section 2 |
| 11 | No secrets in reports | Kept |

Why the approval step cannot be skipped: Paul's own spec (sections 5 and 9) requires the limits to be approved
before autonomous trading starts, and the lab is built so no AI can approve or loosen its own limits. The approval is
one typed command, once, not one per trade.

HYPOTHETICAL strategy results throughout; not advice.

## 9. Audit rerun, Mon Nov 16 2026

Checks, all rerun today in the cloud copy of the repo:

| Check | Result |
|---|---|
| pytest | 211 passed (up from 210: new test for answers that arrive as bare CSV) |
| ruff (line length 120) | clean |
| mypy strict, 40 source files | no issues |
| `ledger doctor` | PAPER mode, paper policy approved (cap $200), live policy NOT approved, kill switch off, live execution BLOCKED |
| Webull in code that runs | none. Two text mentions only (a security tip in cli.py, a note about old snapshot fields in run_daily.py) |
| Scheduled data path | Alpha Vantage inbox, saved by scripts/inbox_from_transcript.py. Cloud copy (lab_code) matches the repo |

Changes since the Nov 9 audit:
- Ledger Brain kernel (src/ledger/kernel.py): 8 steps every tick, fails closed, 8 tests.
- Live order path switched to SPY as the signal and 1 whole SCHB share as the order (fractional and dollar orders
  failed in the Agentic account on Nov 9 and 10). Verified in tests: live-check clears 1 share, the guard refuses 2.
- Nov 14: the data tool started returning bare CSV instead of a JSON envelope. The inbox script now wraps any non-JSON
  answer; test added. All weekend pulls ran; 29 of 48 weekly files end Nov 13, the rest are pulled Sat Nov 21.
- Stage 1 shadow autonomy started (reports/shadow_autonomy_2026-11-15.md). It shows a problem in the section 5 draft:
  "dollar-based market" is the order type that already failed in this account. Fixing the draft is Paul's call.

Still open (Paul's actions, nothing an AI may do):
1. First live order: 1 SCHB share via `/trend-buy` (stage 0 needs 10 filled, recorded and reconciled orders).
2. Section 6 items 1 and 2: remove the extra connectors from the two scheduled tasks.
3. Run `/audit-robinhood` on the laptop to finish the broker part of this audit.
4. Decide whether section 5's order type becomes "whole shares of SCHB, limit at the ask".

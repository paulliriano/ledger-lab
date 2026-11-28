# Assisted live trading on Robinhood (from Monday Nov 2)

Live here means: Claude proposes, ledger-lab checks, Paul approves twice (in chat, then in the Robinhood app).
Nothing trades by itself, and the nightly cloud runs stay PAPER only (they can alert, never trade).

## One-time setup (done Oct 28 on the Chromebook)
1. Claude Code installed (`curl -fsSL https://claude.ai/install.sh | bash`, inside ChromeOS Linux).
2. ledger-lab unzipped, `.venv` created, `pip install -e ".[dev]"`, `pytest` green.
3. Paper and live policies approved by Paul with the typed phrases.
4. `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading`, then `/mcp` sign-in.
5. Robinhood app: Agentic account, trade approvals ON. Fund it with $200 or less (Sunday night).
6. `.claude/settings.json` starts Claude Code in ask-first mode, asks before every Robinhood tool, denies option,
   crypto and transfer tools, and runs the order guard hook.

## Updating the code on the laptop
Download the new zip from the cloud chat into Linux files, then in the Terminal:
`cd ~ && unzip -o "ledger-lab.zip" && cd ledger-lab && source .venv/bin/activate && pytest -q`
`-o` overwrites code but leaves `state/` (your live book and approvals) untouched. If a policy file changed, its
approval is void until you re-approve it yourself.

## Each trading day
1. Read the plan the cloud chat sends at 8:40am (setups, buy-up-to prices, size, stop, whole shares or not).
2. Chromebook Terminal: `cd ledger-lab && source .venv/bin/activate && claude`, then paste the plan.
3. Claude follows CLAUDE.md: earnings date, `ledger live-check`, Robinhood review, your yes, place, your tap in the
   app, record, reconcile, then the protective stop, then a `WATCH ...` line.
4. Paste the `WATCH ...` line back into the cloud chat. That turns on the nightly stop watch for that position.

## What the order guard blocks (`.claude/hooks/robinhood_guard.py`)
- an order with no matching CLEARED check, or a check older than 15 minutes
- more dollars than were checked, or a limit price more than 3% from the checked price
- a stop order whose stop price differs from the checked stop by more than 1%, or a stop check spent on a regular
  order (and the other way round)
- anything with options, crypto, margin, shorting or money movement in the tool name
- everything while the ledger-lab kill switch is ON

Extra live rules in `ledger live-check` (on top of the approved policy, stricter only): no new speculative buy
within 7 days of earnings, and a protective stop must sit 0.25% to 35% below the price for shares actually held.

## Stop everything
Robinhood app: pause or disconnect the agent. Laptop: `ledger emergency-stop`. Runtime page: Kill switch.

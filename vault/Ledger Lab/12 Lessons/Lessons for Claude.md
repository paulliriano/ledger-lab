---
type: lessons
tags: [lessons, claude]
---
# Lessons for Claude (read at the start of every session; add one line when something new is learned)

## Testing
- A high win rate is not an edge. Judge by Sharpe, worst drop and profit factor against just holding.
- Never fit a model on the whole history and test on the same days (the HMM video's look-ahead). Walk forward.
- Fix the pass rule before looking at results. Trying many variants finds luck; count the tries.
- Weekly data pulled mid-week ends on an unfinished bar: drop it and mark the ticker stale.
- Third-party data must be cross-checked against Alpha Vantage before use; splits explain 2x gaps.

## Operations
- Alpha Vantage free key: 25 calls per ROLLING 24 hours, 1 per second, one call at a time. Save answers after every
  5 calls; inline answers are lost if the session context is compacted.
- The cloud runtime code (lab_code) can drift from the repo; compare checksums before pushing and merge, never overwrite.
- Paul works on a Chromebook: copy-paste into Terminal adds junk (^[[200~), downloads may land in Linux files
  directly, and the Downloads share path is not always /mnt/chromeos/MyFiles/Downloads. Ask him to type commands.

## Paul
- Wants casual answers with little punctuation, step by step with exact commands and links.
- Can't afford big losers: favor small, protected positions and say plainly when nothing passes.
- Live trading is assisted only. Every real order: live-check, his yes in chat, his tap in the app.
- 2026-11-14: Alpha Vantage answers can arrive as bare CSV (inline or saved .txt), not the JSON envelope. scripts/inbox_from_transcript.py wraps them; check an inbox file starts with {"result": before trusting it.
- 2026-11-16: An unrecorded cleared live-check (the failed Nov 10 SPY order) makes live-reconcile fail and blocks new checks. Record failed or abandoned orders as canceled the same day.

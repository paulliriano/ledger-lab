# How ledger-lab compares with institutional risk practice (updated 2026-10-29)

Benchmarks used:
- **SEC Rule 15c3-5 (Market Access Rule).** Broker pre-trade controls: credit and capital thresholds, erroneous-order checks such as size limits and price collars, and the broker's direct and exclusive control over them.
- **Federal Reserve SR 11-7.** Model risk management: sound development, independent validation and "effective challenge", and ongoing outcome monitoring.
- **Standard buy-side practice:** limits, kill switches, reconciliation, audit trail, segregation of duties, VaR and stress tests, best execution.

A $200 account does not need a bank's machinery. The question for each area is whether the *idea* behind it is covered.

## Risk strategy in one table
| Rule | Paper policy | Live policy (Robinhood, assisted) |
|---|---|---|
| Speculative sleeve, measured at cost (gains never create new room) | $200 | $200 |
| Max single order | $200 | $50 |
| Max one name, share of account | 25% | 25% (so $50 of a $200 account) |
| Orders per day | 6 | 2 |
| Daily loss stop (blocks buys, sells still allowed) | $40 | $20 |
| Drawdown stop from peak | 20% | 15% |
| Quote must be fresher than | 15 min | 2 min, and the check expires after 15 min |
| Price floor | $1 | $5 |
| Limit-price collar vs checked price | n/a | 3% |
| Shorting, margin, options, crypto, perps, transfers | banned | banned |
| Human approval per order | n/a | yes, twice: in chat and in the Robinhood app |
| Max money in the Agentic account | n/a | $200 |
| Who can change the rules | Paul only (hash-locked file plus typed approval) | Paul only (separate phrase) |

Core index funds (VTI, VXUS, VOO, SPY and similar) do not count toward the $200 sleeve.

## Gap review
| Area | What big firms do | ledger-lab | Gap and status |
|---|---|---|---|
| Pre-trade controls (15c3-5) | Hard checks in the order path that the trader cannot bypass | Size, cap, concentration, stale quote, price floor, duplicates, daily count, loss and drawdown stops | **Fixed today:** 3% price collar and a 15-minute expiry on checks. **Remaining:** the checks sit in front of Robinhood only inside Claude Code on Paul's laptop (hook plus ask rule). They are not "exclusive control": the Robinhood app itself, or another AI client, bypasses them. Robinhood trade approvals ON plus a $200 balance are the binding limits |
| Kill switch | Firm-wide, tested | Runtime page plus `ledger emergency-stop`; the guard blocks orders while it's on; tested | OK. For Robinhood the real kill is disconnecting the agent in Robinhood or Claude |
| Position and loss limits | Per-desk limits, stop-outs | Yes (table above) | The live loss and drawdown stops use the account value Claude reads from Robinhood at check time, not an independent feed. Acceptable at this size |
| Market risk (VaR, stress tests) | Daily VaR, scenario losses | Long-only, no leverage, so max loss = money in the sleeve. Swing trades are sized by volatility ($5 planned risk per trade via ATR stops), and the scan runs a 10,000-path Monte Carlo of the holdout trades | **Fixed Oct 28-29.** Remaining: no correlation limit; four semiconductor names can fall together |
| Model risk (SR 11-7) | Independent validation before use; ongoing outcome monitoring | Walk-forward, locked holdout, cost model, independent recompute test, ChatGPT review packet, weekly paper-vs-SPY review | **Biggest gap: no strategy has passed validation.** The trend rule was rejected (no edge), momentum is unvalidated, and insider/congress signals are untested. The reviewer (ChatGPT) is also an AI, not a human |
| Track record | Months to years before capital | 3 paper sessions before Monday | **Gap.** 3 days proves the plumbing, not the strategy |
| Segregation of duties ("four eyes") | Trader, risk and operations are different people | The same AI proposes and checks; Paul approves every live order | Mitigated by the human approval, not removed |
| Reconciliation | Daily against the broker and custodian | Paper: automatic, kill switch on mismatch. Live: `ledger live-reconcile` against Robinhood share counts; mismatch blocks new checks | OK. Depends on someone actually running it after each fill (in CLAUDE.md) |
| Audit trail | Immutable order and event logs | Order journal with every state transition; run records; state snapshots that are create-only | OK. The journal is local sqlite, not tamper-proof storage |
| Change management | Code review, approvals, versioning | Tests (176), lint, strict types, CI, checksummed code store, hash-locked policy | **Gap:** no second human reviewer; the public repo is created but the push is still blocked |
| Data quality | Multiple vendors, validation | Source and timestamp on every number; stale and missing data flagged, never filled | **Gap:** a single free vendor capped at 25 calls a day, end-of-day only. Robinhood quotes are used for live checks |
| Execution quality | Best execution, slippage measurement | Paper: 3 bp cost model. Live: price collar | Use limit orders. Fill vs checked price is recorded, so slippage can be measured |
| Settlement | Settlement and funding controls | **Fixed today:** unsettled sale proceeds (T+1) don't count as cash, which avoids good-faith violations in a cash account | Selling shares bought with unsettled money is not checked; avoid same-day round trips |
| Tax | Tax-lot accounting | None | **Gap:** the Agentic account is taxable. Short-term gains are taxed as income, and wash-sale rules apply. Keep core investing in the Roth |
| Event risk | Blackouts around binary events | `live-check` rejects a speculative buy within 7 days of the company's earnings (date read from Robinhood, required). The brief flags HIGH-impact macro releases | **Fixed Oct 29 for earnings.** Macro days are flagged, not blocked |
| Stop execution | Resting stops, real-time monitoring | Robinhood stop orders need whole shares. Whole-share positions get a resting stop (checked by `live-check`, matched by the guard). Fractional positions get a nightly close-vs-stop watch that pushes a STOP HIT alert | **Added Oct 29.** A watched stop sells the next morning, which can be worse than the backtest's assumption |
| Access security | Least privilege, MFA | Trading connectors disconnected; no secrets in the repo; OAuth sign-ins are Paul's | Gmail, QuickBooks, Apollo and Era write tools are still attached to scheduled tasks. They can't trade, but prune them if unused |
| Monitoring | Alerts on failures and missed jobs | Push notifications per run; alerts log; weekly review counts runs | Gap: no alert fires if a nightly run silently never starts. Check the Runtime page each morning |

## Market makers and quant firms (Jane Street, Citadel Securities, Two Sigma and similar)
What their profits come from is mostly not copyable here:
- Market makers earn the bid-ask spread on enormous volume, hedge almost instantly, and hold positions for seconds
  to days. That takes exchange connectivity, low-latency systems and capital.
- Quant funds combine many small, weakly-correlated signals across thousands of instruments, with large research
  teams and expensive data.

What is copyable, and is in ledger-lab:
- **Hard pre-trade limits** on every order, checked before anything reaches the broker (live-check plus guard).
- **A kill switch** that anyone can pull, and a guard that refuses orders while it is on.
- **Position and loss limits** that the trader (or an AI) cannot raise: hash-locked policy, human approval.
- **Post-trade reconciliation** against the broker after every fill; a mismatch stops trading.
- **Small first, scale later**: the live sleeve is $200, $50 per trade, about $5 planned risk.
- **Independent validation** of a strategy before money (locked holdout, cost model, Monte Carlo, bias caveats).

Strategy kill rule (procedure, applied in the weekly review): stop opening new live trades with a rule if, after
its first 10 live or paper trades, the total is worse than -4R (about -$20), or if it hits the live policy's daily
loss ($20) or drawdown (15%) limits. Restart only after a new holdout test passes.

## Bottom line
For a $200 account the *controls* are at or above what the account needs. In several places, such as the hash-locked policy, the duplicate keys and reconciliation, they mirror institutional ideas directly.

The real gap with hedge funds is not the controls. It is **edge and evidence**: firms put money behind strategies that survived independent validation and a long track record, and none of ours has yet. Nothing here can promise zero mistakes or zero losses. The design goal is that a mistake costs little and is caught fast.

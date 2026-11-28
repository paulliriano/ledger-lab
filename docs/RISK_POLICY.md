# Risk policy and exact failure behavior (Part 11)

Source of truth: `config/risk_policy.toml`. The program reads it, hashes it, and refuses to trade if the hash does not
match your last approval. Only `ledger policy approve` at a real terminal (typing the phrase yourself) re-approves it.

| Check | Limit | On failure |
|---|---|---|
| Kill switch | file `state/KILL_SWITCH` absent | Reject every order; scheduled runs abort at start |
| Policy loaded + approved | hash matches approval | Reject everything (fail closed) |
| Paper only | hard-coded | `LiveBroker()` raises `LiveExecutionDisabled` |
| Ticker format | plain US stock / ETF | Reject (blocks crypto pairs, options symbols, junk) |
| Short selling | not allowed | Reject sells larger than holdings |
| Single order | $200 max | Reject |
| **Speculative exposure** | **$200 total at cost**, anything not in `core_symbols` | Reject the order that would cross it. Gains never create new room |
| Concentration | 25% of paper equity per speculative name | Reject |
| Cash | no margin | Reject if cash < order |
| Quote freshness | 15 minutes, not future-dated | Reject |
| Price floor | $1 | Reject |
| Duplicates | idempotency key never reused (survives restarts) | Reject |
| Orders per day | 6 | Reject |
| Daily loss breaker | $40 | Reject new **buys**; sells to reduce risk still allowed |
| Drawdown breaker | 20% from peak | Reject new buys |
| Reconciliation | fills ledger must rebuild cash and positions exactly | Reject everything until fixed |

The $200 cap is a ceiling, not a target, and says nothing about your total savings. Changing it requires editing the
file, writing the reason in `vault/Ledger Lab/10 Decision Log`, and re-approving.

Requests from an AI model (`requested_by="model"`) go through the exact same checks. There is no override parameter.

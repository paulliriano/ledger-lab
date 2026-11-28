# Data sources (Parts 5, 6, 7)

Minimum set that does the job, cheapest first.

| Provider | Use | Accuracy limits | Update frequency | History | Rate limits | Licensing | Cost | Auth |
|---|---|---|---|---|---|---|---|---|
| **Alpha Vantage** | Prices (daily, monthly adjusted), congress trades, insider transactions, macro series | Insider feed has no Form 4 filing date; congress rows are OCR-extracted (flag `extraction_confidence`) | End of day; quotes delayed on free tier | 20+ years prices | ~25/day, ~1/sec free | Personal use per their ToS | Free / paid tiers | API key in `.env` |
| **SEC EDGAR** | Primary source for Form 4, 8-K, 10-Q/K, 13D/G | Authoritative | Minutes after filing | Full | 10 req/sec, must send contact email in User-Agent | Public domain | Free | User-Agent only |
| **Bigdata.com (MCP)** | US economic calendar with HIGH/MEDIUM/LOW impact, consensus and prior | Provider-curated | Continuous | n/a | n/a | Per connector terms | Included | Connector |
| ~~Webull (MCP)~~ | **Retired 2026-10-28.** Its calendar returned only a first page, which led to a wrong "biggest event" claim | | | | | | | Disconnect or Non-Trading |
| **Manual CSV** | Your holdings (Fidelity export) | As good as the export | When you export | n/a | n/a | Yours | Free | none |
| Quiver Quantitative | Congress, insider, gov contracts, lobbying, 13F changes | Good; still subject to 45-day congressional lag | Daily | Years | Tier-based | Paid for most datasets | Paid | Token |
| Liquid Co-Invest | Not a data source we need; it is an execution venue (spot, perps, prediction markets) | n/a | n/a | n/a | n/a | n/a | Unknown | MCP token |

## Quiver decision
Alpha Vantage already returns congressional trades with **both trade date and filed date** and insider transactions,
so Quiver adds lobbying / gov-contract data that no current strategy uses. Decision: do not subscribe. The
`Quiver` adapter is built and tested to fail cleanly without a token, so you can turn it on later with one env var.
The official MCP page could not be loaded from this sandbox; the only MCP found is a community project
(jsconiers/quiver-quant-mcp), not affiliated with Quiver. Do not give it a token without reading its code.

## Liquid decision
The public listing for `coinvest-mcp` describes order tools for spot, perpetuals with leverage, prediction markets and
batch orders, with risk "owned by your local agent" and no paper mode mentioned. That conflicts with every rule in the
risk policy (no perps, no leverage, paper only). Decision: **not connected, not needed**. Nothing in ledger-lab depends
on it. If you ever revisit it, start with `COINVEST_READONLY=1`.

## Rules every record follows
- Store `event_date` and `filing_date` separately. Backtests may only use `known_date` (= filing date when known).
- A congressional disclosure or 13F is **not** a current holding.
- Every observation carries `source`, `retrieved_at`, `source_url` and a status (verified / manual / stale ...).
- Missing data is reported as missing, never filled with a guess.

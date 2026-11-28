---
type: decision
date: 2026-10-28
tags: [decision, policy]
---
# Decisions, 2026-10-28 (initial build)

| # | Decision | Why | Revisit when |
|---|---|---|---|
| D1 | Paper trading only; live execution not implemented | Brief requires it; no strategy has earned real money yet | All 10 gates in docs/LIVE_EXECUTION_FUTURE.md are met |
| D2 | Keep the **$200 speculative cap**, measured at cost | Existing policy; gains must not create new risk room | Only by a separate written decision here |
| D3 | VTI, VXUS, VOO, SPY, IVV, ITOT, BND, SCHB, SCHF are "core", not speculative | Broad diversified funds | If a core fund changes strategy |
| D4 | SPY 10-month trend rule **rejected** as a return enhancer | Trailed buy-and-hold out of sample (CAGR 7.9% vs 12.4%) and in the locked holdout (14.5% vs 24.4%) | Never re-tune it on the holdout. New idea = new test |
| D5 | Do not subscribe to Quiver | Alpha Vantage already covers congress + insider for free | A strategy needs lobbying / contracts data |
| D6 | Do not connect Liquid Co-Invest | Exposes perps / leverage order tools, no paper mode documented | Never for this project's current scope |
| D7 | Do not install any of the six candidate repos | Overlap + prompt-injection surface; two place real orders | A specific missing capability appears |
| D8 | Recommend switching Webull Claude access to Non-Trading | Auto-approved daily agent + trading authorization is the top risk | Done = mark complete here |

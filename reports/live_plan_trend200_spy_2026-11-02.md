# Candidate live plan: Trend 200 on SPY (Paul decides; nothing is placed without his yes)

Status: CANDIDATE. It failed the strict "beat holding in every window" test (Sharpe is below holding in the
2009-2015 and 2023-2026 rallies) but it cut the worst drop in every era. It is holding SPY with an exit rule.

## Rule
- Own SPY while its daily close is above its 200-day average. Sell at the next open after a close below it.
- No profit target. Expect few trades (about 1 to 4 a year) and many small losing exits in choppy markets.

## Evidence (next-open fills, 5 bp a side; scripts/daily_study.py and the 2026-11-02 stress test)
| Era | Hold SPY: per year / worst drop | Trend 200: per year / worst drop | Trades |
|---|---|---|---:|
| 2001-2008 | -2.6% / -50.8% | +1.8% / -18.2% | 37 |
| 2009-2015 | +14.2% / -27.1% | +7.2% / -24.4% | 18 |
| 2020-2022 | +7.3% / -33.7% | +5.9% / -19.5% | 11 |
| 2023-2026 | +22.7% / -18.8% | +16.0% / -10.9% | 7 |
27 variants (150/200/250-day averages, 0-2% bands) all show the same pattern, so it is not one lucky setting.
Worst single trade in any era: about -10% (the 2020 crash gapped through the average).

## Today (data through the Fri Oct 30 close)
- SPY 755.72, 200-day average 728.85: 3.7% above, so the rule says OWN.
- Exit line for the nightly watch: 728.85 (refreshed every Sunday as the average moves).

## How it fits the live policy (unchanged, human-owned)
- SPY is a core symbol in the live policy. Max $50 per order, 2 orders a day.
- $150 total = $50 + $50 on day 1 and $50 on day 2, each through `ledger live-check SPY buy 50 ... --next-earnings none`,
  a LIMIT order near the live price, review, Paul's yes, his tap in the app.
- Fractional shares, so no resting stop order: after the first fill, paste `WATCH SPY shares N stop 728.85 entry E`
  into the cloud chat and the nightly run alerts on a close below the line.
- In dollars on $150: a -11% drop is about -$16; a -24% drop (the worst era) about -$37.

HYPOTHETICAL backtest results; not advice.

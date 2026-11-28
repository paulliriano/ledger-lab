# Candidate live plan: Trend 40-week on SPY (supersedes the trend200 draft of the same day; Paul decides)

Status: CANDIDATE, drawdown insurance and not a return booster. It fails the strict "beat holding in every window"
test (mostly on the 30-trade minimum; its Sharpe trails holding in the 2009-2015 and 2023-2026 rallies).
Chart page: "SPY Trend Desk" artifact.

## Rule (weekly timeframe)
- Decide only at the Friday close: own SPY while the weekly close is above the average of the last 40 weekly closes.
- Exit (stop loss): a Friday close below that average. Sell at Monday's open (after 10:00 AM ET).
- Take profit: none. The rule earns on a few long holds; a fixed target would cut them short.

## Since 2020 on SPY (next-open fills, 5 bp a side, prices without dividends on both sides)
| | Trend 40-week | Hold SPY |
|---|---:|---:|
| $200 became | $381.53 | $465.01 |
| Per year | +9.9% | +13.2% |
| Worst drop | -19.6% | -34.1% |
| Sharpe | 0.84 | 0.72 |
| Closed trades / won | 10 / 4 | - |
Losers were small (-0.7% to -7.0%); winners +36.6%, +29.2%, +11.9%, +5.4%. Open trade since 2026-04-13 at $677.41.
Longer history (SPY 2001-2015) and the 4-ETF / 26-ETF books: reports/daily_rules_2026-11-02.md.

## Levels at the Fri Oct 30 close
- SPY 755.72; 40-week average 729.48 (3.5% below the price). Rule: OWN. Stop line 729.48, refreshed every Sunday.

## Execution inside the live policy (unchanged)
- SPY is a core symbol. Max $50 per order, 2 orders a day: $50 + $50 on day one, $50 on day two.
- Each order: `ledger live-check SPY buy 50 --idea "trend40w: weekly close above the 40-week average; exit on a weekly
  close below it" --price P --quote-time ISO --cash C --equity E --next-earnings none`, LIMIT at or under the live
  price, review, Paul's yes, his tap in the app. Best times: 10:00-11:30 AM or 2:00-3:30 PM ET.
- Fractional shares: no resting stop order. After the first fill paste `WATCH SPY shares N stop 729.48 entry E` into the
  cloud chat; the nightly run warns on any daily close below the line, and the exit itself happens on a weekly close.
- TradingView: SPY 1W, MA length 40, alert "Crossing Down" once per bar close.

HYPOTHETICAL backtest results; not advice.

## Update Mon Nov 9 2026
- Fri Nov 6 close 735.29; 40-week average 730.57 (stop line). Rule: OWN. Next Friday's break-even close: about 731.59.
- First live attempt: a fractional LIMIT (0.066879 sh at 747.61) was CLEARED and passed Robinhood's review, but Paul
  could not complete it in the app (limits there need whole shares). Declined and recorded canceled.
- From now on: fractional buys are a $50 DOLLAR-BASED MARKET order in regular hours (see CLAUDE.md step 3). Next try:
  Tue Nov 10, 10:00-11:30 AM ET, with a fresh live-check.
- Idea text for live-check: "trend40w: weekly close above the 40-week average; exit on a weekly close below it".

## Update Wed Nov 11 2026
- Tue Nov 10: the $50 dollar-based market order for SPY did not go through either. The Agentic account cannot buy a
  fraction of SPY, and one SPY share (about $760) is far over the $50 cap.
- Fix: SPY stays the SIGNAL; the ORDER is 1 whole share of SCHB (Schwab US Broad Market ETF, a core fund in the live
  policy, $28.90 at the Nov 10 close). Limit at the ask, regular hours. Whole shares also allow a resting GTC stop.
- SCHB stop line = SCHB fill x (SPY 40-week line / SPY price at entry). Exit rule unchanged: a finished Friday close of
  SPY under its 40-week line, sell at the next Monday after 10 AM.
- Still OWN: Fri Nov 6 close 735.29 vs line 730.57. This Friday's break-even close is about 731.59.
- Laptop: `bash go.sh`, then `/trend-buy` (updated for SCHB). Verified in tests: live-check clears 1 SCHB share at $28.90
  and the guard accepts it; 2 shares ($57.80) are over the cap and refused.

## Update Sun Nov 15 2026
- Fri Nov 13 close 754.37; 40-week average 732.16 (+3.0%). Rule: OWN. Next Friday's break-even close: about 733.45.
- Live buy still open: 1 whole SCHB share via `/trend-buy` on a weekday 10:00-11:30 AM ET, through live-check, Paul's
  yes and his tap. The SCHB stop line uses the SPY line above.

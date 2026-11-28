# Weekly data pull log

IMPORTANT: Alpha Vantage's free 25 calls are a ROLLING 24-hour window, not a calendar day (found Sat Oct 31:
Fri morning 8 + Fri EOD 16 + 1 = 25, refused at 10:09 AM ET). A call frees up exactly 24h after it was made.

- Thu 2026-10-29: AMD, SOXX, SMH. NVDA refused twice ("not entitled").
- Fri 2026-10-30 ~10:26 AM ET: NVDA, SMCI, QQQ, SPY, AVGO, TSM, MU, AAPL (8).
- Sat 2026-10-31 10:09 AM ET: MSFT (1), then rate limited.
- Sat 2026-10-31 10:31 AM ET: AMZN, GOOGL, META, XBI, ORCL, TSLA, NFLX, PLTR (8). These end on Fri Oct 30.
- Sat 2026-10-31 8:22 PM ET: QCOM, ANET, CRM, IWM, XLK, XLF, XLE, XLV, XLI, XLY, XLP, XLU, XLB, XLC, XLRE, GLD (16).
  All end Fri Oct 30. 13 saved. ANET, XLC and XLRE answered inline and were lost when the session context was
  compacted before the save step ran, so they need one more call each. The 12 large answers were mapped to tickers
  by call order and checked against inception dates (CRM 2004-07, IWM 2000-06, GLD 2004-11, the rest 1999-11).
  LESSON: run scripts/inbox_from_transcript.py after every 5 calls, not only at the end of a batch.
- DONE (33): AAPL, AMD, AMZN, AVGO, CRM, GLD, GOOGL, IWM, META, MSFT, MU, NFLX, NVDA, ORCL, PLTR, QCOM, QQQ, SMCI,
  SMH, SOXX, SPY, TSLA, TSM, XBI, XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY
- RE-PULL (lost before save): ANET, XLC, XLRE
- Sun 2026-11-01 10:41 AM ET: TLT, DIA, JPM, COST, LLY, UNH, XOM, CAT (8). All end Fri Oct 30. Saved after 5 and 8.
- DONE (41). Not yet pulled: ANET, XLC, XLRE, GE, V, UBER, HOOD.
- Scan fix Nov 1: a file pulled mid-week ends on an unfinished week; the scan and leaderboard now drop that bar
  and list the ticker as STALE (no setup) instead of ranking a Wednesday bar against Friday bars.
- From now on every file goes one week stale each Friday. 32 calls a weekend refresh 32 files, so each pull takes
  the files that end EARLIEST first, with SPY, QQQ, SOXX, SMH, NVDA, AMD, SMCI always in the first batch.
- STALE (end before Oct 30, re-pull for Friday's close if they become setups): AAPL, AMD, AVGO, MU, NVDA, QQQ, SMCI, SMH, SOXX, SPY, TSM
- PLAN: Sat 10:31 AM ET (8 freed): AMZN, GOOGL, META, XBI, ORCL, TSLA, NFLX, PLTR
        Sat 8:22 PM ET (16 freed): QCOM, ANET, CRM, IWM, XLK, XLF, XLE, XLV, XLI, XLY, XLP, XLU, XLB, XLC, XLRE, GLD
        Sun 10:40 AM ET (9 free): refresh setup tickers to Friday's close first, then TLT, DIA, JPM, COST, LLY,
        UNH, XOM, CAT, GE, V, UBER, HOOD; ANET, XLC, XLRE go to next weekend unless calls are left over.
        Quota now: 25 of 25 used in the rolling window; the first call frees at 10:09 AM ET Sunday.
- Every file pulled before Sat ends mid-week (Oct 28-29); the scan flags it.
- Sat 2026-11-07 10:32 AM ET (pull 4a): SPY, QQQ, SOXX, SMH, NVDA, AMD, SMCI, AVGO (8). All end Fri Nov 6, no
  errors. Saved after 5 and after 8. SOXX split 3-for-1 this week (raw open 476.58, close 136.53; adjusted
  close the week before 157.17), so use the adjusted column for SOXX. SPY Friday close 735.29 vs 40-week average
  730.57 on raw closes (728.01 adjusted): above the line by about 0.6%, so Monday's Trend 40-week buy stays on.
- Sat 2026-11-07 8:22 PM ET (pull 4b): ANET, XLC, XLRE, GE, V, UBER, HOOD (never pulled before), then the
  earliest-ending files AAPL, MU, TSM (Oct 29) and MSFT, AMZN, GOOGL, META, IWM, DIA (Oct 30) (16). All end Fri
  Nov 6, no errors. Saved after calls 2, 5, 7, 12 and 16 (ANET, XLC, XLRE, UBER, HOOD answered inline).
- DONE (48 files): 24 now end Nov 6. Still on Oct 30 (next pulls): CAT, COST, CRM, GLD, JPM, LLY, NFLX, ORCL,
  PLTR, QCOM, TLT, TSLA, UNH, XBI, XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, XOM.
- Sun 2026-11-08 10:40 AM ET (Sunday scan): daily SPY, QQQ, IWM (compact) and weekly GLD, TLT, XLK, XLF, XLE (8).
  All end Fri Nov 6. 29 of 48 weekly files current. Still on Oct 30: CAT, COST, CRM, JPM, LLY, NFLX, ORCL, PLTR,
  QCOM, TSLA, UNH, XBI, XLB, XLI, XLP, XLU, XLV, XLY, XOM.
- Sat 2026-11-14 10:31 AM ET (pull 5a): weekly SPY, QQQ, SOXX, SMH, NVDA, AMD, SMCI, CAT (8). All end Fri Nov 13
  (SPY close 754.37, above the 40-week break-even 731.59: still LONG). Fix: the harness now saves an oversized answer
  as bare CSV text instead of the JSON envelope; scripts/inbox_from_transcript.py wraps it as {"result": ...} so every
  inbox file keeps one shape. Stray daily files removed. Still on Oct 30: COST, CRM, JPM, LLY, NFLX, ORCL, PLTR,
  QCOM, TSLA, UNH, XBI, XLB, XLI, XLP, XLU, XLV, XLY, XOM. Still on Nov 6: the other 22.
- Sat 2026-11-14 8:22 PM ET (pull 5b): weekly COST, CRM, JPM, LLY, NFLX, ORCL, PLTR, QCOM, TSLA, UNH, XBI, XLB, XLI,
  XLP, XLU, XLV (16). All end Fri Nov 13. Fix: inline answers (PLTR, the one small enough) now also arrive as bare
  CSV, so the inbox script wraps any non-JSON answer, inline or saved, as {"result": ...}; test added. Now 24 of 48
  weekly files end Nov 13, 22 end Nov 6, and XLY and XOM still end Oct 30.
- Sun 2026-11-15 10:40 AM ET (Sunday scan): daily SPY, QQQ, IWM (compact) and weekly XLY, XOM, IWM, AAPL, AMZN (8).
  All end Fri Nov 13. 29 of 48 weekly files current; still on Nov 6: ANET, AVGO, DIA, GE, GLD, GOOGL, HOOD, META, MSFT,
  MU, TLT, TSM, UBER, V, XLC, XLE, XLF, XLK, XLRE.

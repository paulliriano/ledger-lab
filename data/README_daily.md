# data/daily (not in git)

Daily bars used by scripts/daily_study.py. Re-create with sparse git clones of public repos:

- SPY, QQQ, IWM, DIA and 22 more ETFs (AGG EEM EFA EWJ EWZ FXI GDX GLD IEF TLT VNQ XLB XLC XLE XLF XLI XLK XLP
  XLRE XLU XLV XLY), plus SLV USO UNG DBC DBA DBP CPER LQD TIP SHY UUP EWG EWU EWC EWA INDA (Nov 5)
  2019-01-02 to 2026-08-28: https://github.com/fja05680/brownbear (symbol-cache/<SYM>.csv,
  commit of 2026-10-15), saved as data/daily/<SYM>_2019_2026_brownbear.csv
- SPY 2000-01-03 to 2016-01-04: https://github.com/quantstart/qstrader (data/SPY.csv), saved as
  data/daily/SPY_2000_2016_qstrader.csv

Checked against Alpha Vantage weekly closes on 2026-11-01 and 11-02 (XLB XLE XLK XLU XLY differ by exactly 2x before
their December 2025 2-for-1 splits, as expected; Close is split-adjusted there): 0 mismatches over 0.2% (400 weeks each for the 2019-2026
files, 835 weeks for the 2000-2016 file). Kept out of git because the data is third-party.

Sanity check Nov 5: no gaps; the only daily moves over 25% are USO in March and April 2020 (oil crash) and SLV on
2026-01-30 (silver's -30% day, confirmed in news reports).

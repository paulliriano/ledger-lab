"""ledger-lab: personal market intelligence, backtesting and PAPER-ONLY trading.

Design rule zero: nothing in this package can place a real order. There is no live
broker adapter, and ``ledger.paper.live_guard`` makes any attempt fail loudly.
"""

__version__ = "0.1.0"
PAPER_ONLY = True  # not configurable at runtime

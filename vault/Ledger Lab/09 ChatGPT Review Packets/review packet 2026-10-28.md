# ledger-lab independent review packet

Generated 2026-10-28T14:25:18+00:00. Contains no credentials or account data.

## Reviewer instructions
You are an independent, skeptical reviewer of a personal trading research system called ledger-lab. You did NOT
build it. You have no access to the author's Claude session or private repository; everything you may rely on is in
this packet. Your job is to find what is wrong, not to praise it.

Review and report on each of these, citing the exact file and line or table you are looking at:

1. **Look-ahead bias.** Can any strategy decision use information that was not public at that moment? Check the
   backtest loop (prices sliced to t+1, weight applied to t->t+1), partial-bar handling, and whether event dates vs
   filing dates are used correctly (`known_date`).
2. **Data available at decision time.** For insider and congressional data, is the filing date known? What happens
   when it is missing?
3. **Risk engine.** Try to construct an order that gets past the $200 speculative cap, the single-order max, the
   duplicate check, the kill switch, or the reconciliation check. Is there any code path to the paper broker that
   skips `RiskEngine.check`? Can the limits be changed by the program itself?
4. **Live-execution leakage.** Is there any way for this code to place a real order?
5. **Backtest honesty.** Are costs realistic for SPY? Is the holdout truly untouched? Is the parameter sensitivity
   honest? Is the verdict supported by the tables, or does the text overstate them?
6. **Unsupported conclusions.** List every sentence in the reports that states more than the data shows.
7. **Security and privacy.** Secrets, account numbers, private holdings in logs, files or git.
8. **What you would test next**, ranked by how likely it is to change a decision.

Format: a table of findings (severity High / Medium / Low, location, problem, suggested fix), then a short overall
verdict. A positive review is not proof of profitability and is not permission to trade real money.


## Files in repository
```
.env.example
.github/workflows/ci.yml
.gitignore
README.md
config/risk_policy.toml
config/watchlist.toml
data/fixtures/SPY_daily_compact.csv
data/fixtures/SPY_monthly_adjusted.csv
data/snapshots/2026-10-28_market_snapshot.json
docs/00_AUDIT.md
docs/ARCHITECTURE.md
docs/CHATGPT_REVIEW_PROMPT.md
docs/COSTS.md
docs/DATA_SOURCES.md
docs/LIVE_EXECUTION_FUTURE.md
docs/REPO_EVALUATION.md
docs/RISK_POLICY.md
docs/SCHEDULING.md
pyproject.toml
reports/backtest_spy_trend_2026-10-28.md
reports/daily_brief_2026-10-28.md
reports/paper_session_2026-10-28.md
reports/research_SMCI_2026-10-28.md
scripts/make_review_packet.py
scripts/run_daily.py
src/ledger/__init__.py
src/ledger/audit.py
src/ledger/backtest.py
src/ledger/cli.py
src/ledger/config.py
src/ledger/data/__init__.py
src/ledger/data/alphavantage.py
src/ledger/data/base.py
src/ledger/data/csv_provider.py
src/ledger/data/optional_sources.py
src/ledger/data/validation.py
src/ledger/events.py
src/ledger/journal.py
src/ledger/killswitch.py
src/ledger/models.py
src/ledger/paper/__init__.py
src/ledger/paper/broker.py
src/ledger/paper/live_guard.py
src/ledger/portfolio.py
src/ledger/reports.py
src/ledger/research.py
src/ledger/risk.py
tests/__init__.py
tests/conftest.py
tests/test_backtest.py
tests/test_data_events_reports.py
tests/test_no_live_path.py
tests/test_risk_and_paper.py
vault/Ledger Lab/01 Daily Briefings/2026-10-28 daily brief.md
vault/Ledger Lab/03 Companies/SMCI 2026-10-28.md
vault/Ledger Lab/04 Strategies/Strategy rules and research pipeline.md
vault/Ledger Lab/05 Backtests/2026-10-28 SPY trend vs buy and hold.md
vault/Ledger Lab/06 Paper Trading Journal/2026-10-28 paper session.md
vault/Ledger Lab/08 Risk Incidents/2026-10-28 S1 Webull trading authorization.md
vault/Ledger Lab/10 Decision Log/2026-10-28 initial build decisions.md
vault/Ledger Lab/_templates/Weekly review template.md
```

## Recent commits
```
2bb8a28 ledger-lab v0.1: audit, adapters, risk engine, paper broker, backtests, reports, vault
```

## Test results
```
........................................................................ [100%]
```

## Risk policy (config/risk_policy.toml)
```toml
# RISK POLICY - human-owned. The software and any AI model may READ this file, never write it.
# Any edit changes the file hash and the risk engine refuses every order until you re-approve with:
#     ledger policy approve
# (interactive prompt, requires typing the confirmation phrase yourself)

[mode]
paper_only = true            # hard-coded true in code too; this line is documentation
live_execution_enabled = false

[instruments]
allow_short = false
allow_margin = false
allow_options = false
allow_perpetuals = false
allow_crypto = false
# Broad, diversified funds that do NOT count toward the speculative cap
core_symbols = ["VTI", "VXUS", "VOO", "SPY", "IVV", "ITOT", "BND", "SCHB", "SCHF"]

[limits]
# Existing policy (Oct 2026): total speculative individual-stock exposure, measured at cost.
# This is a CEILING, not a target, and says nothing about total portfolio size.
speculative_exposure_cap_usd = 200.00
max_single_order_usd = 200.00
max_position_pct_of_paper_equity = 25.0
max_orders_per_day = 6
max_daily_loss_usd = 40.00
max_drawdown_pct = 20.0
max_quote_age_seconds = 900        # 15 minutes during market hours
min_price_usd = 1.00               # no penny stocks

```

## Risk engine source (src/ledger/risk.py)
```python
"""Deterministic risk engine. Plain code, no model in the loop, fails closed.

Every order request (from a strategy, from Paul, or from an AI model) passes through
``RiskEngine.check``. There is no other path to the paper broker, and the engine has no
method that changes its own limits. Limits come only from the human-approved policy file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from ledger import killswitch
from ledger.config import RiskPolicy
from ledger.data.validation import quote_age_seconds
from ledger.models import OrderRequest, Quote, Side

_SYMBOL = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")  # plain US equity / ETF tickers only
_CRYPTO_HINTS = ("USD", "USDT", "BTC", "ETH", "-")


@dataclass(frozen=True)
class Holding:
    qty: float
    cost_basis_usd: float  # total dollars paid, after costs


@dataclass(frozen=True)
class AccountState:
    cash_usd: float
    holdings: dict[str, Holding]
    equity_usd: float
    peak_equity_usd: float
    day_start_equity_usd: float
    orders_today: int
    used_idempotency_keys: frozenset[str]
    reconciled: bool


@dataclass
class RiskDecision:
    approved: bool
    order: OrderRequest
    checks: list[tuple[str, bool, str]] = field(default_factory=list)

    @property
    def reasons(self) -> list[str]:
        return [f"{name}: {msg}" for name, ok, msg in self.checks if not ok]


class RiskEngine:
    def __init__(self, policy: RiskPolicy | None) -> None:
        self._policy = policy  # read-only; no setter exists on purpose

    @property
    def policy(self) -> RiskPolicy | None:
        return self._policy

    def speculative_exposure_at_cost(self, state: AccountState) -> float:
        if self._policy is None:
            return float("inf")
        return sum(h.cost_basis_usd for s, h in state.holdings.items() if not self._policy.is_core(s) and h.qty > 0)

    def check(self, order: OrderRequest, quote: Quote | None, state: AccountState,
              now: datetime | None = None) -> RiskDecision:
        now = now or datetime.now(UTC)
        d = RiskDecision(approved=False, order=order)

        def rule(name: str, ok: bool, msg: str) -> None:
            d.checks.append((name, ok, msg if not ok else "ok"))

        # 0. kill switch and policy presence: fail closed
        rule("kill_switch", not killswitch.is_engaged(), "kill switch engaged")
        p = self._policy
        rule("policy_loaded", p is not None, "no approved risk policy loaded")
        if p is None:
            return d

        sym = order.symbol.upper()
        held = state.holdings.get(sym, Holding(0.0, 0.0))

        # 1. instrument rules
        rule("symbol_format", bool(_SYMBOL.match(sym)), f"'{order.symbol}' is not a plain US stock/ETF ticker")
        looks_crypto = any(h in sym for h in _CRYPTO_HINTS) and len(sym) > 4
        rule("no_crypto", p.allow_crypto or not looks_crypto, "crypto not allowed by policy")
        rule("no_short", order.side is Side.BUY or held.qty > 0, "selling something not held = short sale, not allowed")

        # 2. size sanity
        rule("positive_notional", order.notional_usd > 0, "order size must be positive")
        rule("max_single_order", order.notional_usd <= p.max_single_order_usd,
             f"${order.notional_usd:,.2f} exceeds single-order max ${p.max_single_order_usd:,.2f}")

        # 3. data quality
        rule("quote_present", quote is not None and quote.symbol.upper() == sym, "no matching quote")
        if quote is not None:
            age = quote_age_seconds(quote, now)
            rule("quote_fresh", -60 <= age <= p.max_quote_age_seconds,
                 f"quote is {age:,.0f}s old (limit {p.max_quote_age_seconds}s)")
            rule("min_price", quote.price >= p.min_price_usd, f"price ${quote.price} below ${p.min_price_usd} floor")

        # 4. account integrity and duplicates
        rule("reconciled", state.reconciled, "paper account does not reconcile; fix before trading")
        rule("no_duplicate", order.idempotency_key not in state.used_idempotency_keys,
             f"idempotency key {order.idempotency_key} already used")
        rule("orders_per_day", state.orders_today < p.max_orders_per_day,
             f"{state.orders_today} orders today (limit {p.max_orders_per_day})")

        # 5. circuit breakers (block new BUYS; selling to reduce risk stays allowed)
        day_loss = state.day_start_equity_usd - state.equity_usd
        dd_pct = 0.0 if state.peak_equity_usd <= 0 else 100 * (1 - state.equity_usd / state.peak_equity_usd)
        if order.side is Side.BUY:
            rule("daily_loss_breaker", day_loss < p.max_daily_loss_usd,
                 f"down ${day_loss:,.2f} today (limit ${p.max_daily_loss_usd:,.2f})")
            rule("drawdown_breaker", dd_pct < p.max_drawdown_pct,
                 f"drawdown {dd_pct:.1f}% (limit {p.max_drawdown_pct}%)")
            rule("cash_available", order.notional_usd <= state.cash_usd + 1e-9,
                 f"needs ${order.notional_usd:,.2f}, cash ${state.cash_usd:,.2f} (no margin)")

            # 6. THE $200 SPECULATIVE CAP (measured at cost, so gains do not create new room)
            if not p.is_core(sym):
                spec_now = self.speculative_exposure_at_cost(state)
                after = spec_now + order.notional_usd
                rule("speculative_cap", after <= p.speculative_exposure_cap_usd + 1e-9,
                     f"speculative exposure would be ${after:,.2f} > cap ${p.speculative_exposure_cap_usd:,.2f} "
                     f"(already ${spec_now:,.2f})")
                if state.equity_usd > 0:
                    pos_after = held.cost_basis_usd + order.notional_usd
                    pct = 100 * pos_after / state.equity_usd
                    rule("concentration", pct <= p.max_position_pct_of_paper_equity,
                         f"{sym} would be {pct:.1f}% of equity (limit {p.max_position_pct_of_paper_equity}%)")

        d.approved = all(ok for _, ok, _ in d.checks)
        return d

```

## Backtest engine source (src/ledger/backtest.py)
```python
"""Reproducible, look-ahead-safe backtesting for long/flat strategies.

How look-ahead is prevented BY DESIGN:
  * a strategy only ever receives ``prices[: t + 1]`` (a tuple slice), so it cannot read the future;
  * the weight decided at the close of period t earns the return from t to t+1, never t-1 to t;
  * partially finished bars (e.g. the current month) are dropped before anything runs;
  * a test perturbs future prices and checks that past decisions do not change.

Costs: every change in weight pays (half spread + slippage) on the traded fraction, plus a
per-trade commission expressed in bps. Results are HYPOTHETICAL and labelled as such.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

Series = Sequence[tuple[date, float]]
Strategy = Callable[[tuple[float, ...]], float]  # past prices (inclusive of today) -> target weight 0..1


# ---------------- strategies (simple on purpose: baselines first) ----------------
def buy_and_hold() -> Strategy:
    return lambda px: 1.0


def sma_trend(n: int) -> Strategy:
    """In the market when price is above its n-period simple moving average, else in cash."""
    def f(px: tuple[float, ...]) -> float:
        if len(px) < n:
            return 0.0
        return 1.0 if px[-1] > sum(px[-n:]) / n else 0.0
    return f


def abs_momentum(n: int) -> Strategy:
    """In the market when the n-period return is positive (time-series momentum), else cash."""
    def f(px: tuple[float, ...]) -> float:
        if len(px) <= n:
            return 0.0
        return 1.0 if px[-1] / px[-1 - n] - 1 > 0 else 0.0
    return f


# ---------------- engine ----------------
@dataclass(frozen=True)
class Costs:
    half_spread_bps: float = 1.0   # SPY is one of the most liquid instruments on earth
    slippage_bps: float = 2.0
    commission_bps: float = 0.0

    @property
    def per_unit_turnover(self) -> float:
        return (self.half_spread_bps + self.slippage_bps + self.commission_bps) / 10_000


@dataclass
class Result:
    name: str
    dates: list[date]
    returns: list[float]              # net period returns, aligned with dates[1:]
    weights: list[float]              # weight held during each period
    periods_per_year: int
    costs: Costs
    metrics: dict[str, float] = field(default_factory=dict)
    label: str = "HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS"


def run(prices: Series, strategy: Strategy, *, name: str, periods_per_year: int = 12,
        costs: Costs | None = None, cash_rate_annual: float = 0.0, start_index: int = 0) -> Result:
    costs = costs or Costs()
    if len(prices) < 3:
        raise ValueError("need at least 3 prices")
    if any(prices[i][0] >= prices[i + 1][0] for i in range(len(prices) - 1)):
        raise ValueError("prices must be strictly ascending by date")
    px = tuple(p for _, p in prices)
    cash_per = (1 + cash_rate_annual) ** (1 / periods_per_year) - 1
    rets: list[float] = []
    weights: list[float] = []
    prev_w = 0.0
    for t in range(start_index, len(px) - 1):
        w = min(max(float(strategy(px[: t + 1])), 0.0), 1.0)  # long/flat only: clamp
        trade_cost = abs(w - prev_w) * costs.per_unit_turnover
        asset_r = px[t + 1] / px[t] - 1
        rets.append(w * asset_r + (1 - w) * cash_per - trade_cost)
        weights.append(w)
        prev_w = w
    dates = [d for d, _ in prices[start_index:]]
    res = Result(name, dates, rets, weights, periods_per_year, costs)
    res.metrics = metrics(rets, weights, periods_per_year)
    return res


# ---------------- metrics ----------------
def equity_curve(rets: Sequence[float]) -> list[float]:
    eq, out = 1.0, [1.0]
    for r in rets:
        eq *= 1 + r
        out.append(eq)
    return out


def max_drawdown(rets: Sequence[float]) -> float:
    peak, mdd = 1.0, 0.0
    for v in equity_curve(rets):
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return mdd


def trades_and_wins(rets: Sequence[float], weights: Sequence[float]) -> tuple[int, float]:
    trades, wins, cur, in_trade = 0, 0, 1.0, False
    for r, w in zip(rets, weights, strict=True):
        if w > 0 and not in_trade:
            in_trade, cur, trades = True, 1.0, trades + 1
        if in_trade:
            cur *= 1 + r
        if w == 0 and in_trade:
            in_trade = False
            wins += cur > 1
    if in_trade:
        wins += cur > 1
    return trades, (wins / trades if trades else float("nan"))


def metrics(rets: Sequence[float], weights: Sequence[float], ppy: int) -> dict[str, float]:
    n = len(rets)
    total = equity_curve(rets)[-1] - 1
    years = n / ppy
    cagr = (1 + total) ** (1 / years) - 1 if years > 0 and total > -1 else float("nan")
    vol = statistics.stdev(rets) * math.sqrt(ppy) if n > 1 else float("nan")
    mean = statistics.fmean(rets)
    downside = [min(r, 0.0) for r in rets]
    dvol = math.sqrt(sum(x * x for x in downside) / n) * math.sqrt(ppy) if n else float("nan")
    mdd = max_drawdown(rets)
    trades, win = trades_and_wins(rets, weights)
    turnover = sum(abs(weights[i] - (weights[i - 1] if i else 0.0)) for i in range(n)) / years if years else 0.0
    return {
        "periods": float(n),
        "years": years,
        "total_return": total,
        "cagr": cagr,
        "vol": vol,
        "sharpe_rf0": (mean * ppy) / vol if vol and vol > 0 else float("nan"),
        "sortino_rf0": (mean * ppy) / dvol if dvol and dvol > 0 else float("nan"),
        "max_drawdown": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else float("nan"),
        "exposure": sum(1 for w in weights if w > 0) / n if n else 0.0,
        "turnover_per_year": turnover,
        "trades": float(trades),
        "win_rate": win,
    }


# ---------------- walk-forward with a locked holdout ----------------
@dataclass
class WalkForward:
    oos_returns: list[float]
    oos_weights: list[float]
    folds: list[dict[str, Any]]
    holdout: dict[str, Any]


def walk_forward(prices: Series, grid: dict[str, Strategy], *, train: int = 120, test: int = 36,
                 holdout: int = 36, ppy: int = 12, costs: Costs | None = None,
                 select_by: str = "sharpe_rf0") -> WalkForward:
    """Pick the best grid member on each training window, trade it on the next unseen window.

    The final ``holdout`` periods are never used for selection inside the loop. They are scored
    once, at the end, with the parameter chosen on everything before them.
    """
    costs = costs or Costs()
    n = len(prices)
    pre_end = n - holdout  # index where holdout begins
    oos_r: list[float] = []
    oos_w: list[float] = []
    folds: list[dict[str, Any]] = []
    start = train
    while start < pre_end:
        end = min(start + test, pre_end)  # last fold may be shorter so every pre-holdout month is tested
        window = prices[: start + 1]
        best = max(grid, key=lambda k: _score(run(window, grid[k], name=k, periods_per_year=ppy, costs=costs,
                                                   start_index=max(0, start - train)).metrics[select_by]))
        seg = run(prices[: end + 1], grid[best], name=best, periods_per_year=ppy, costs=costs,
                  start_index=start)
        oos_r += seg.returns
        oos_w += seg.weights
        folds.append({"train_end": prices[start][0].isoformat(), "test_end": prices[end][0].isoformat(),
                      "chosen": best, "oos_sharpe": round(seg.metrics["sharpe_rf0"], 3),
                      "oos_cagr": round(seg.metrics["cagr"], 4)})
        start = end
    final_pick = max(grid, key=lambda k: _score(run(prices[: pre_end + 1], grid[k], name=k, periods_per_year=ppy,
                                                     costs=costs).metrics[select_by]))
    hold = run(prices, grid[final_pick], name=final_pick, periods_per_year=ppy, costs=costs, start_index=pre_end)
    bh = run(prices, buy_and_hold(), name="buy_and_hold", periods_per_year=ppy, costs=costs, start_index=pre_end)
    return WalkForward(oos_r, oos_w, folds, {
        "start": prices[pre_end][0].isoformat(), "end": prices[-1][0].isoformat(), "chosen": final_pick,
        "strategy": hold.metrics, "buy_and_hold": bh.metrics})


def _score(x: float) -> float:
    return x if not math.isnan(x) else float("-inf")

```

## backtest_spy_trend_2026-10-28
---
type: backtest
tags: [backtest, spy, trend]
---
# Backtest: SPY trend filter vs buy and hold

> **HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS.** Past performance does not predict future results.

## Question
Does a simple long-or-cash trend rule on SPY beat just holding SPY after costs, and is the answer robust?

## Data
- source=Alpha Vantage TIME_SERIES_MONTHLY_ADJUSTED via Claude MCP connector; retrieved=2026-10-28T14:05:00-04:00; columns=date,adj_close,close,dividend; NOTE last row 2026-10-27 is a PARTIAL month
- Monthly adjusted closes (dividends reinvested). The partial current month is dropped (look-ahead guard).
- One instrument (SPY), so survivorship bias is not a factor here; it would be for stock-picking tests.

## Method
- Decision at each month-end close using only data up to that close; position earns the NEXT month.
- Costs per unit of turnover: half-spread 1.0 bp + slippage 2.0 bp + commission 0.0 bp.
- Cash earns 0% in the main runs (conservative; T-bills paid more in many years, see cash sensitivity).
- Walk-forward: choose the SMA length on a 10-year training window by Sharpe, trade it 3 years unseen, roll.
- Final 36 months are a LOCKED holdout, scored once.

## Full-period results
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| buy and hold | +9.0% | 15.0% | 0.65 | -50.8% | 100% | 1 | 0.04 |
| SMA 10m trend | +8.0% | 9.9% | 0.82 | -23.1% | 75% | 19 | 1.44 |
| 12m abs momentum | +9.2% | 11.0% | 0.86 | -19.5% | 78% | 8 | 0.58 |

## Parameter sensitivity (SMA length in months)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 4m | +6.7% | 9.3% | 0.75 | -16.2% | 70% | 39 | 3.01 |
| SMA 6m | +8.4% | 9.6% | 0.90 | -14.3% | 72% | 27 | 2.07 |
| SMA 8m | +9.2% | 9.7% | 0.96 | -23.1% | 74% | 18 | 1.37 |
| SMA 10m | +8.0% | 10.0% | 0.82 | -23.1% | 76% | 19 | 1.45 |
| SMA 12m | +9.1% | 10.0% | 0.92 | -16.7% | 76% | 14 | 1.06 |
| SMA 14m | +8.6% | 10.5% | 0.84 | -19.5% | 77% | 12 | 0.90 |

## Cash yield sensitivity (SMA 10)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 10m, cash 0% | +8.0% | 9.9% | 0.82 | -23.1% | 75% | 19 | 1.44 |
| SMA 10m, cash 2% | +8.5% | 9.9% | 0.87 | -21.9% | 75% | 19 | 1.44 |
| SMA 10m, cash 3% | +8.8% | 9.9% | 0.90 | -21.4% | 75% | 19 | 1.44 |

## Walk-forward (out of sample only)
| Train end | Test end | Chosen | OOS Sharpe | OOS CAGR |
|---|---|---|---:|---:|
| 2009-12-31 | 2012-12-31 | SMA 12m | 0.258 | +2.4% |
| 2012-12-31 | 2015-12-31 | SMA 8m | 1.31 | +12.8% |
| 2015-12-31 | 2018-12-31 | SMA 8m | 1.093 | +9.5% |
| 2018-12-31 | 2021-12-31 | SMA 8m | 1.445 | +20.1% |
| 2021-12-31 | 2023-10-31 | SMA 8m | -0.865 | -10.2% |

| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| walk-forward stitched OOS | +7.9% | 11.2% | 0.74 | -23.1% | 84% | 11 | 1.52 |
| buy and hold, same OOS months | +12.4% | 14.7% | 0.87 | -23.9% | 100% | 1 | 0.07 |

## Locked holdout (2023-10-31 to 2026-09-30)
| Strategy | CAGR | Vol | Sharpe (rf=0) | Max DD | Time in mkt | Trades | Turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|
| SMA 8m (chosen pre-holdout) | +14.5% | 9.9% | 1.43 | -6.8% | 89% | 3 | 1.71 |
| buy and hold | +24.4% | 12.4% | 1.84 | -7.6% | 100% | 1 | 0.34 |

## Verdict (rule-based, computed)
- [ ] Beats buy-and-hold Sharpe out of sample
- [ ] Beats buy-and-hold CAGR out of sample
- [ ] Beats buy-and-hold Sharpe in locked holdout
- [x] Robust across parameters (6/6 beat B&H full-period Sharpe)
- [x] Cuts full-period max drawdown by at least a third

**REJECTED as a way to beat the market.** Out of sample and in the holdout it trailed simply holding SPY. What it *does* show: a trend rule can roughly halve the worst crash drawdown (2008) at the cost of lower returns in strong bull markets. Treat it as a crash seatbelt idea for research, not a profit engine.

## Known limitations
- Monthly bars only: intra-month crashes (e.g. March 2020) are seen late; daily data would change exits.
- 0% cash in main runs; dividends are included via adjusted closes; taxes on switching are ignored (in a Roth IRA they would not apply, in a taxable account they would hurt the trend rule).
- One market, one 27-year sample containing two crashes; a different sample could rank the rules differently.



## daily_brief_2026-10-28
---
type: daily-brief
date: 2026-10-28
tags: [daily, market]
---
# Daily market brief, Wednesday Oct 28 2026

> Quotes as of **2026-10-28T10:08:40-04:00** from Webull get_stock_snapshot (read-only market data). Market status: US equities OPEN. Observations are labelled; interpretation lines start with *Read:*. Nothing here is an instruction to trade.

## 1. Market overview (observed)

| Symbol | Price | Day | vs 52w high | Bucket |
|---|---:|---:|---:|---|
| SPY | 770.53 | +0.11% | -1.4% | core |
| QQQ | 721.71 | +0.06% | -5.4% | core |
| VTI | 378.28 | +0.10% | -1.5% | core |
| VXUS | 83.47 | +0.21% | -5.6% | core |
| NVDA | 217.96 | +0.01% | -10.4% | speculative |
| SMCI | 35.05 | -0.10% | -35.2% | speculative |

- SPY vs 50-day average (767.53): **+0.4%** (computed from Alpha Vantage daily bars)
- SPY vs 10-month average of month-end closes (717.66): **+7.4%** -> trend filter says **RISK-ON (above)**
- *Read:* SPY is within 3% of its 52-week high and above 2 of 2 trend averages. Trend filters lag; they are a seatbelt, not a forecast.

## 2. New disclosures and events (observed, with filing lag)

- **SMCI** insider transaction on 2026-10-07: Charles Liang (Director, President and CEO, 10% owner) SELL 100,000 sh @ ~$45.02. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** insider transaction on 2026-10-07: Sara Liu (Director, 10% owner) SELL 100,000 sh @ ~$45.02. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** insider transaction on 2026-09-03: Charles Liang and Sara Liu (combined) SELL 400,000 sh @ ~$38.59. Disclosure lag: filing date not provided. Freshness: stale. Source: Alpha Vantage INSIDER_TRANSACTIONS.
  - note: filing date unknown: using trade date as known date, which may overstate how early it was public
  - note: insider sales are common for diversification and planned 10b5-1 programs; buys are rarer
- **SMCI** congress trade on 2026-07-20: Rep. Ro Khanna (D-CA), spouse account BUY $1,001-$15,000. Disclosure lag: 18 days. Freshness: stale. Source: Alpha Vantage CONGRESS_TRADES.
  - note: STOCK Act allows up to 45 days to disclose; ranges are wide; not proof of a current holding
- *Read:* SMCI at $35.05 is -22.1% vs the ~$45.02 insider sale price on 2026-10-07. Insider selling is common and often pre-planned; insider open-market buys in the pulled window: 0.

## 3. Upcoming macro events (observed)

- 2026-11-04 10:00 ET: ISM Services PMI (Oct) (prior 54.9)
- 2026-11-05 08:30 ET: Productivity and Unit Labor Costs prelim (Q3) (prior 1.4 / 1.2)
- 2026-11-06 08:30 ET: Jobs report: Non-farm payrolls (Oct) (prior 29K)
- 2026-11-06 08:30 ET: Unemployment rate (Oct) (prior 4.2%)
- 2026-11-06 10:00 ET: UMich sentiment prelim (Nov) (prior 48.0)
- *Read:* the Nov 6 jobs report is the biggest scheduled volatility event in the next 10 days.

## 4. Paper trading (PAPER - simulated, not real money)

- Equity **$999.80** (start $1,000.00), cash $600.00, fills 4, rejections 4
- Speculative exposure at cost: **$200.00 of $200 cap**
- Reconciliation: OK
  - NVDA (speculative): 0.366856 sh, cost $80.0, value $79.96, P/L $-0.04
  - SMCI (speculative): 3.421481 sh, cost $120.0, value $119.94, P/L $-0.06
  - VTI (core): 0.396334 sh, cost $150.0, value $149.93, P/L $-0.07
  - VXUS (core): 0.598682 sh, cost $50.0, value $49.98, P/L $-0.02

## 5. Strategy signals

- SMA 10-month trend filter on SPY as of 2026-09-30: **IN (risk-on)**. Backtest verdict: REJECTED as a return enhancer (trailed buy-and-hold out of sample), kept only as a crash-risk indicator. See backtest note.

## 6. Risk warnings

- Webull connector is authorized for TRADING and the daily agent runs with auto-approval. Switch the connector to Non-Trading (docs/00_AUDIT.md, finding S1).
- Portfolio exposure is UNVERIFIED: no authorized holdings import yet.

## 7. Data quality and integrations

- Alpha Vantage (MCP): WORKING: quotes, daily/monthly bars, congress trades, insider trades
- Webull (MCP): WORKING for market data; account authorized for TRADING (risk, see audit)
- Financial Datasets (MCP): BLOCKED: $0 credit balance
- Era Context (MCP): CONNECTED but accounts hidden on free plan (4 hidden)
- Quiver Quantitative: NOT CONNECTED (optional; Alpha Vantage covers congress + insider)
- Liquid Co-Invest: NOT CONNECTED (no paper mode documented; not needed)

## 8. Suggested research actions

1. Switch Webull's Claude authorization to Non-Trading.
2. Export Fidelity positions to CSV and run `ledger import-portfolio` so exposure is verified.
3. Read the SMCI research note before any real-money swing trade; it is a WATCH, not a buy.

<sub>Generated 2026-10-28T14:25:13+00:00 by ledger-lab. HYPOTHETICAL and PAPER figures are simulations.</sub>


## paper_session_2026-10-28
---
type: paper-journal
date: 2026-10-28
tags: [paper]
---
# PAPER session 2026-10-28

> Simulated. No real money. Quotes from the snapshot, costs from CostModel.

| Step | Symbol | Size | Result | Why rejected |
|---|---|---:|---|---|
| Core ETF buy (does not count toward the $200 cap) | VTI | $150 | **FILLED** |  |
| Speculative buy #1 | SMCI | $120 | **FILLED** |  |
| Speculative buy #2 that would break the cap | NVDA | $100 | **REJECTED** | speculative_cap: speculative exposure would be $220.00 > cap $200.00 (already $120.00) |
| Speculative buy #2 resized to fit the cap | NVDA | $80 | **FILLED** |  |
| Accidental double-click of order #2 | SMCI | $120 | **REJECTED** | no_duplicate: idempotency key d2 already used; speculative_cap: speculative exposure would be $320.00 > cap $200.00 (already $200.00) |
| AI model tries to push past the limit | SMCI | $500 | **REJECTED** | max_single_order: $500.00 exceeds single-order max $200.00; speculative_cap: speculative exposure would be $700.00 > cap $200.00 (already $200.00) |
| Kill switch ON, then a core buy | VXUS | $50 | **REJECTED** | kill_switch: kill switch engaged; refusing to submit a paper order: {'reason': 'demo: prove the switch stops orders', 'by': 'run_daily', 'at': '2026-10-28T14:25:13.805547+00:00'} |
| Kill switch OFF, same buy again | VXUS | $50 | **FILLED** |  |

```json
{
  "label": "PAPER",
  "cash": 600.0,
  "equity": 999.8,
  "starting_cash": 1000.0,
  "positions": [
    {
      "symbol": "NVDA",
      "qty": 0.366856,
      "cost_basis": 80.0,
      "mark": 217.96,
      "market_value": 79.96,
      "unrealized": -0.04,
      "bucket": "speculative"
    },
    {
      "symbol": "SMCI",
      "qty": 3.421481,
      "cost_basis": 120.0,
      "mark": 35.055,
      "market_value": 119.94,
      "unrealized": -0.06,
      "bucket": "speculative"
    },
    {
      "symbol": "VTI",
      "qty": 0.396334,
      "cost_basis": 150.0,
      "mark": 378.28,
      "market_value": 149.93,
      "unrealized": -0.07,
      "bucket": "core"
    },
    {
      "symbol": "VXUS",
      "qty": 0.598682,
      "cost_basis": 50.0,
      "mark": 83.475,
      "market_value": 49.98,
      "unrealized": -0.02,
      "bucket": "core"
    }
  ],
  "fills": 4,
  "rejections": 4,
  "speculative_at_cost": 200.0,
  "reconciliation": {
    "ok": true,
    "diffs": []
  }
}
```


## research_SMCI_2026-10-28
---
type: research
symbol: SMCI
date: 2026-10-28
stance: watch
tags: [research, smci]
---
# SMCI research note, Oct 28 2026

> AI-written interpretation; figures from data pulls. Not financial advice. Stance is **watch**, never an instruction to trade.

## Observed event
CEO Charles Liang and director Sara Liu sold 100,000 shares each on 2026-10-07 at about $45.02, after a combined 400,000 shares on Sep 3-4 at $36.60 to $40.00. Stock now $35.05.

## Sources
- Alpha Vantage INSIDER_TRANSACTIONS via MCP, retrieved 2026-10-28T10:08:00-04:00
- Webull snapshot via MCP, quote as of 2026-10-28T10:08:40-04:00
- SEC Form 4 filings (primary source to confirm): https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=[REDACTED]&type=4

## Known
- Price $35.05; 52-week range $19.48 to $54.08
- Trailing P/E about 10.8 and price/sales about 0.59 (provider figures)
- Two insiders sold 600,000 shares combined since Sep 3; zero insider open-market buys in the window
- Many recent insider rows are RSU vesting and tax withholding, which are not signals

## Uncertain
- Whether the sales were under a pre-set 10b5-1 plan (check the Form 4 footnotes)
- Form 4 filing dates (the provider did not return them)
- Next earnings date and guidance

## Bull case
- Low P/E and P/S versus AI hardware peers: the market may be over-discounting governance risk
- Stock is ~80% above its 52-week low, so demand for AI servers is still being priced in

## Bear case
- Founders selling into strength at $40-45, and the stock is now ~22% below that level
- History of accounting and filing problems makes the low multiple a possible value trap
- Thin margins in server assembly; customers can switch suppliers

## Catalysts
- Next quarterly earnings and guidance
- AI capex commentary from large cloud customers
- Nov 6 jobs report moving the whole market

## Counterarguments
- Insider selling is often diversification, not a forecast
- A cheap multiple can stay cheap for years

## Key risks
- Single stock, far more volatile than SPY (estimate, not computed here): a $200 stake can lose a lot fast
- Gap risk on earnings night; a stop order does not protect against gaps

## Portfolio exposure
UNVERIFIED. No authorized holdings import exists. In PAPER: see paper journal.

## What would invalidate this
- Bullish view invalidated by a guidance cut or new filing / auditor issues
- Bearish view invalidated by insider open-market BUYS or a clean beat-and-raise

## Tested historically?
No. 'Insider selling' as a short signal has NOT been backtested here. Untested.

## Was it knowable at decision time?
Yes for the Oct 7 sale (public via Form 4 within 2 business days). Trade dates are not filing dates; confirm on EDGAR before using in any backtest.


## Security audit
# Phase 1 audit: environment, integrations, permissions

Audit date: 2026-10-28, 10:04 to 10:20 ET. Every status below comes from a safe, read-only test run in this session.
No secrets, account numbers or private holdings are recorded here.

## 1. Workspace and repository

| Item | Finding | Evidence |
|---|---|---|
| Existing project repo | **None found.** The cloud workspace had no git repo, and the GitHub listing for this account returned zero repositories. | `git status` -> not a repo; repo listing -> `[]` |
| GitHub CLI auth | **Blocked.** The session GH token is invalid, so nothing can be pushed from here. | `gh auth status` -> "token in GH_TOKEN is invalid" |
| Python / Git / gh / Node | Python 3.13, Git 2.43, gh 2.89, Node 22 available | version commands |
| Outbound network from shell | Only package registries and GitHub. Alpha Vantage, SEC, Yahoo, Stooq hosts are refused by the sandbox proxy. Market data in this build therefore came through MCP connectors, then saved as dated fixtures. | proxy `connect_rejected` |
| Obsidian | Not reachable (no device link to your computer this session). A portable vault was created inside the project. | no device tools present |
| Result | New local repo `ledger-lab` created with git, committed locally, **not pushed**. | `git log` |

## 2. Integration inventory

| Integration | Status | Permissions | Safe test and result | Requirements | Cost | Risk | Recommendation |
|---|---|---|---|---|---|---|---|
| **Alpha Vantage** (MCP) | Verified working | Read-only data | `MARKET_STATUS` ok; SPY daily + monthly adjusted bars returned; SMCI congress trades and insider transactions returned | Connected | Free tier ~25 calls/day | Rate limits; insider feed lacks Form 4 filing dates | **Use** as primary price + alt-data source. Replaces Quiver for now |
| **Webull** (MCP) | Verified working | **TRADING** authorized on 1 cash account | `get_account_authorization` -> category Trading; `get_stock_snapshot` returned live quotes | Connected | Free | **HIGH: an AI client can place real orders. The daily scheduled agent runs with auto-approval.** | **Switch to Non-Trading now** (finding S1). Keep for read-only quotes |
| **Financial Datasets** (MCP) | Blocked | Read-only data | `get_stock_prices SPY` -> "balance is $0.00" | Prepaid credits | Usage-based | Daily agent lists it and will fail on it | **Skip** (Alpha Vantage + Webull cover it). Remove from the daily task |
| **Era Context** (MCP) | Installed, data hidden | Read + some write tools (billing, connections) | `holdings summary` -> 0 visible, 4 accounts hidden by plan | Paid plan to see Fidelity / SoFi | Paid tiers | Has `billing__upgrade` and connect / disconnect tools | **Test later**; use manual Fidelity CSV import instead (free) |
| **TEXT TO QUANT** (MCP) | Verified working | Backtests on their servers | `get_usage` -> free tier, crypto only, 5 lifetime backtests | Paid plan for stocks | Paid | Credits; crypto-only on free | **Skip** for stocks; our local engine is free and unlimited |
| **Bigdata.com** (MCP) | Installed, untested | Read-only research | not called (no need yet) | Connected | Unknown | Low | **Test later** for news with citations |
| **LunarCrush** (MCP) | Installed, untested | Social data | not called | Connected | Unknown | Hype data is noisy | **Skip** for signals |
| **Clear Street** | Shown as connected; tools **not loaded** in this session | Unknown | not callable here | Check connector settings | Unknown | Has write (trading) tools per its own docs | **Skip** unless you need it |
| **Gmail / Calendar / Drive / Sheets** | Used by your existing daily agent | Send email, create events, edit sheet | not re-tested (agent's last run succeeded 2026-10-28 09:47 ET) | Connected | Free | Low; agent is told not to touch others' mail | **Use** (already running) |
| **Quiver Quantitative** | Missing | n/a | Official MCP page blocked by sandbox allowlist; only a **community** MCP found (not affiliated with Quiver) | API token; most datasets paid | Paid | Third-party code with your token | **Skip for now**. Adapter interface built and tested without a token |
| **Liquid Co-Invest** | Missing | Would be read + **order placement** (spot, perps, prediction markets) | Docs page blocked by allowlist; public MCP listing says no paper mode and no server-side risk controls | Personal MCP token | Unknown | **High**: perps + leverage tools; "your agent owns risk" | **Skip**. Not compatible with paper-only policy |
| **ChatGPT** | Not connected (and not shared with Claude) | n/a | n/a | You paste the review packet | Your plan | None | **Use manually** with `docs/CHATGPT_REVIEW_PROMPT.md` |

## 3. Scheduled tasks found

| Task | Schedule | Approval mode | Last run | Notes |
|---|---|---|---|---|
| Daily Autonomous Finance Agent | 9:45 AM ET daily | **auto** (runs without asking) | succeeded 2026-10-28 09:47 ET | Prompt forbids trading, but the only thing stopping a real Webull order is that prompt. Also references Financial Datasets (now $0). |

## 4. Security findings (Phase 2), ranked

| # | Severity | Finding | Smallest safe fix | Who |
|---|---|---|---|---|
| **S1** | **High** | Webull connector has **Trading** authorization while an auto-approved scheduled agent has it loaded. A prompt injection in an email or news page the agent reads is the classic way this goes wrong. | In Webull's Claude / AI authorization settings, change the account to **Non-Trading**. Optionally also set Webull `place_*` / `revoke_*` tools to "Never allow" in claude.ai connector settings. | **You** (I did not change permissions, per the brief) |
| S2 | Medium | Era Context and Clear Street expose money-adjacent write tools (billing upgrade, connect / disconnect, orders). | In connector settings, set those write tools to "Needs approval" or off. | You |
| S3 | Medium | Daily agent depends on Financial Datasets which now errors ($0 balance). | Remove it from the task's connectors, or add credits. | You (or ask me to edit the task) |
| S4 | Low | GitHub token in this sandbox is invalid, so code cannot be pushed. | Create a private repo and push from your laptop (README section "Put it on GitHub"). | You |
| S5 | Low | Insider feed has no Form 4 filing dates, which risks look-ahead in any insider backtest. | Code treats trade date as known date and flags it; confirm via SEC EDGAR before backtesting insider signals. | Done in code |

## 5. Shortest safe path to a working system

1. Fix S1 (two minutes, biggest risk reduction).
2. Unzip `ledger-lab`, run `python -m pip install -e ".[dev]"`, `pytest`, `ledger policy approve`.
3. Add a free Alpha Vantage key to `.env` so the adapters can pull data from your own laptop.
4. Use the daily brief + paper journal for 4 weeks before any real-money decision.


## Data sources
# Data sources (Parts 5, 6, 7)

Minimum set that does the job, cheapest first.

| Provider | Use | Accuracy limits | Update frequency | History | Rate limits | Licensing | Cost | Auth |
|---|---|---|---|---|---|---|---|---|
| **Alpha Vantage** | Prices (daily, monthly adjusted), congress trades, insider transactions, macro series | Insider feed has no Form 4 filing date; congress rows are OCR-extracted (flag `extraction_confidence`) | End of day; quotes delayed on free tier | 20+ years prices | ~25/day, ~1/sec free | Personal use per their ToS | Free / paid tiers | API key in `.env` |
| **SEC EDGAR** | Primary source for Form 4, 8-K, 10-Q/K, 13D/G | Authoritative | Minutes after filing | Full | 10 req/sec, must send contact email in User-Agent | Public domain | Free | User-Agent only |
| **Webull (MCP)** | Real-time quotes, macro calendar | Real-time | Live | Limited | n/a | Personal | Free | Connector (set to Non-Trading) |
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


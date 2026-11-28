# ledger-lab independent review packet

Generated 2026-10-28T17:07:14+00:00. Contains no credentials or account data.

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
docs/MASTER_PLAN.md
docs/REPO_EVALUATION.md
docs/RISK_POLICY.md
docs/SCHEDULING.md
pyproject.toml
reports/backtest_spy_trend_2026-10-28.md
reports/daily_brief_2026-10-28.md
reports/paper_session_2026-10-28.md
reports/research_SMCI_2026-10-28.md
reports/review_packet_2026-10-28.md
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
vault/Ledger Lab/09 ChatGPT Review Packets/review packet 2026-10-28.md
vault/Ledger Lab/10 Decision Log/2026-10-28 initial build decisions.md
vault/Ledger Lab/_templates/Weekly review template.md
```

## Recent commits
```
76b9be0 add master plan doc
9f6f794 add ChatGPT review packet
2bb8a28 ledger-lab v0.1: audit, adapters, risk engine, paper broker, backtests, reports, vault
```

## Test results
```
........................................................................ [ 57%]
......................................................                   [100%]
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

    def check(
        self, order: OrderRequest, quote: Quote | None, state: AccountState, now: datetime | None = None
    ) -> RiskDecision:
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
        rule(
            "max_single_order",
            order.notional_usd <= p.max_single_order_usd,
            f"${order.notional_usd:,.2f} exceeds single-order max ${p.max_single_order_usd:,.2f}",
        )

        # 3. data quality
        rule("quote_present", quote is not None and quote.symbol.upper() == sym, "no matching quote")
        if quote is not None:
            age = quote_age_seconds(quote, now)
            rule(
                "quote_fresh",
                -60 <= age <= p.max_quote_age_seconds,
                f"quote is {age:,.0f}s old (limit {p.max_quote_age_seconds}s)",
            )
            rule("min_price", quote.price >= p.min_price_usd, f"price ${quote.price} below ${p.min_price_usd} floor")

        # 4. account integrity and duplicates
        rule("reconciled", state.reconciled, "paper account does not reconcile; fix before trading")
        rule(
            "no_duplicate",
            order.idempotency_key not in state.used_idempotency_keys,
            f"idempotency key {order.idempotency_key} already used",
        )
        rule(
            "orders_per_day",
            state.orders_today < p.max_orders_per_day,
            f"{state.orders_today} orders today (limit {p.max_orders_per_day})",
        )

        # 5. circuit breakers (block new BUYS; selling to reduce risk stays allowed)
        day_loss = state.day_start_equity_usd - state.equity_usd
        dd_pct = 0.0 if state.peak_equity_usd <= 0 else 100 * (1 - state.equity_usd / state.peak_equity_usd)
        if order.side is Side.BUY:
            rule(
                "daily_loss_breaker",
                day_loss < p.max_daily_loss_usd,
                f"down ${day_loss:,.2f} today (limit ${p.max_daily_loss_usd:,.2f})",
            )
            rule(
                "drawdown_breaker", dd_pct < p.max_drawdown_pct, f"drawdown {dd_pct:.1f}% (limit {p.max_drawdown_pct}%)"
            )
            rule(
                "cash_available",
                order.notional_usd <= state.cash_usd + 1e-9,
                f"needs ${order.notional_usd:,.2f}, cash ${state.cash_usd:,.2f} (no margin)",
            )

            # 6. THE $200 SPECULATIVE CAP (measured at cost, so gains do not create new room)
            if not p.is_core(sym):
                spec_now = self.speculative_exposure_at_cost(state)
                after = spec_now + order.notional_usd
                rule(
                    "speculative_cap",
                    after <= p.speculative_exposure_cap_usd + 1e-9,
                    f"speculative exposure would be ${after:,.2f} > cap ${p.speculative_exposure_cap_usd:,.2f} "
                    f"(already ${spec_now:,.2f})",
                )
                if state.equity_usd > 0:
                    pos_after = held.cost_basis_usd + order.notional_usd
                    pct = 100 * pos_after / state.equity_usd
                    rule(
                        "concentration",
                        pct <= p.max_position_pct_of_paper_equity,
                        f"{sym} would be {pct:.1f}% of equity (limit {p.max_position_pct_of_paper_equity}%)",
                    )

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
    half_spread_bps: float = 1.0  # SPY is one of the most liquid instruments on earth
    slippage_bps: float = 2.0
    commission_bps: float = 0.0

    @property
    def per_unit_turnover(self) -> float:
        return (self.half_spread_bps + self.slippage_bps + self.commission_bps) / 10_000


@dataclass
class Result:
    name: str
    dates: list[date]
    returns: list[float]  # net period returns, aligned with dates[1:]
    weights: list[float]  # weight held during each period
    periods_per_year: int
    costs: Costs
    metrics: dict[str, float] = field(default_factory=dict)
    label: str = "HYPOTHETICAL BACKTEST - NOT ACTUAL RETURNS"


def run(
    prices: Series,
    strategy: Strategy,
    *,
    name: str,
    periods_per_year: int = 12,
    costs: Costs | None = None,
    cash_rate_annual: float = 0.0,
    start_index: int = 0,
    initial_weight: float = 0.0,
) -> Result:
    """Simulate from ``start_index``. ``initial_weight`` is the position already held coming in
    (used by walk-forward so a fold boundary does not invent an entry or skip an exit)."""
    costs = costs or Costs()
    if len(prices) < 3:
        raise ValueError("need at least 3 prices")
    if any(prices[i][0] >= prices[i + 1][0] for i in range(len(prices) - 1)):
        raise ValueError("prices must be strictly ascending by date")
    px = tuple(p for _, p in prices)
    cash_per = (1 + cash_rate_annual) ** (1 / periods_per_year) - 1
    rets: list[float] = []
    weights: list[float] = []
    prev_w = min(max(float(initial_weight), 0.0), 1.0)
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
    oos_bh_returns: list[float]  # buy-and-hold over exactly the same out-of-sample periods
    oos_bh_weights: list[float]
    folds: list[dict[str, Any]]
    holdout: dict[str, Any]
    oos_start: str = ""
    oos_end: str = ""


def walk_forward(
    prices: Series,
    grid: dict[str, Strategy],
    *,
    train: int = 120,
    test: int = 36,
    holdout: int = 36,
    ppy: int = 12,
    costs: Costs | None = None,
    warmup: int = 14,
    select_by: str = "sharpe_rf0",
) -> WalkForward:
    """Pick the best grid member on each training window, trade it on the next unseen window.

    * ``holdout`` is a count of RETURN periods at the end that are never used for selection;
      they are scored once with the parameter chosen on everything before them.
    * The position carries across fold boundaries (``initial_weight``), so switching folds never
      charges a phantom entry cost or skips a real exit cost (bug fixed 2026-10-28).
    * Training windows start after ``warmup`` periods so long look-backs are not penalised for
      having no history yet.
    """
    costs = costs or Costs()
    n = len(prices)
    pre_end = n - 1 - holdout  # last price index available before the holdout; holdout = returns after it
    if pre_end <= train:
        raise ValueError("not enough history for train + holdout")
    oos_r: list[float] = []
    oos_w: list[float] = []
    folds: list[dict[str, Any]] = []
    carried = 0.0
    start = train
    while start < pre_end:
        end = min(start + test, pre_end)  # last fold may be shorter so every pre-holdout period is tested
        window = prices[: start + 1]
        train_from = max(warmup, start - train)
        best = max(
            grid,
            key=lambda k: _score(
                run(window, grid[k], name=k, periods_per_year=ppy, costs=costs, start_index=train_from).metrics[
                    select_by
                ]
            ),
        )
        seg = run(
            prices[: end + 1],
            grid[best],
            name=best,
            periods_per_year=ppy,
            costs=costs,
            start_index=start,
            initial_weight=carried,
        )
        oos_r += seg.returns
        oos_w += seg.weights
        carried = seg.weights[-1] if seg.weights else carried
        folds.append(
            {
                "train_end": prices[start][0].isoformat(),
                "test_end": prices[end][0].isoformat(),
                "chosen": best,
                "oos_sharpe": round(seg.metrics["sharpe_rf0"], 3),
                "oos_cagr": round(seg.metrics["cagr"], 4),
                "periods": len(seg.returns),
            }
        )
        start = end
    bh_oos = run(
        prices[: pre_end + 1], buy_and_hold(), name="buy_and_hold", periods_per_year=ppy, costs=costs, start_index=train
    )
    final_pick = max(
        grid,
        key=lambda k: _score(
            run(prices[: pre_end + 1], grid[k], name=k, periods_per_year=ppy, costs=costs, start_index=warmup).metrics[
                select_by
            ]
        ),
    )
    hold = run(prices, grid[final_pick], name=final_pick, periods_per_year=ppy, costs=costs, start_index=pre_end)
    bh = run(prices, buy_and_hold(), name="buy_and_hold", periods_per_year=ppy, costs=costs, start_index=pre_end)
    return WalkForward(
        oos_r,
        oos_w,
        bh_oos.returns,
        bh_oos.weights,
        folds,
        {
            "start": prices[pre_end][0].isoformat(),
            "end": prices[-1][0].isoformat(),
            "chosen": final_pick,
            "periods": len(hold.returns),
            "strategy": hold.metrics,
            "buy_and_hold": bh.metrics,
        },
        oos_start=prices[train][0].isoformat(),
        oos_end=prices[pre_end][0].isoformat(),
    )


def _score(x: float) -> float:
    return x if not math.isnan(x) else float("-inf")

```

## backtest_spy_trend_2026-10-28
---
type: backtest
tags: [backtest, spy, trend]
---

> **SUPERSEDED 2026-10-28 (Robinhood migration audit).** Kept unchanged below as a historical record. Its verdict text said the rule could be kept as a crash seatbelt, but that rested on the 2008 drawdown, which is in-sample. The walk-forward here also reset the position at each fold boundary, adding phantom costs. Corrected study: `reports/backtest_spy_trend_2026-10-27.md` (verdict REJECTED_NO_EDGE). See `docs/BACKTEST_REVIEW.md`.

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

> **SUPERSEDED 2026-10-28.** Kept unchanged below as a historical record. Two problems were found later. Its prices came from the retired Webull connector. It also called the Nov 6 jobs report the biggest upcoming event, but Webull's calendar had returned only its first page. FOMC (Oct 28) and PCE/GDP (Oct 29) came first. Current brief: `reports/daily_brief_2026-10-27.md`.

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


## eod_review_2026-10-27
# End-of-day PAPER review, eod-2026-10-27

> MODE: PAPER - live execution disabled

## Orders executed at this close (PAPER)
- none

## Paper account
- not available (see run record)

## New fresh disclosures
- NVDA: Cleo Fields (D-LA), self account BUY $1,001-$15,000

## Data sources
- ok: market_status, quote_NVDA, quote_QQQ, quote_SMCI, quote_SPY, quote_VTI, quote_VXUS, spy_daily, insider_SMCI, congress_SMCI, insider_NVDA, congress_NVDA, econ_calendar
- failed: none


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
- SEC Form 4 filings (primary source to confirm): https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001375365&type=4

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


## Master audit
# Master audit: Robinhood migration and automation (2026-10-28)

Status words: **PASS** (done and verified), **FAIL** (checked, broken), **BLOCKED** (cannot be done from here; the
reason is given), **NOT TESTED**, **REQUIRES YOUR APPROVAL** (your account action or decision).

## Results
| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Backup before changes | PASS | git tag `pre-robinhood-migration-2026-10-28`, plus a tarball in the build workspace |
| 2 | Webull removed from active config, research agent prompt and execution routing | PASS | `config/execution.toml` `broker = "none"`; morning agent prompt rewritten; router has no Webull path |
| 3 | Webull external Claude permissions revoked | **REQUIRES YOUR APPROVAL** | I can't see or change them. Steps: `ROBINHOOD_MIGRATION.md` section 4 |
| 4 | Robinhood MCP configured | BLOCKED | Duplicate check PASS (none). Endpoint unreachable from this workspace (proxy 403). Sign-in must be yours. Local steps documented |
| 5 | Robinhood non-mutating capability check | BLOCKED | Depends on 4. Tool categories taken from Robinhood's official onboarding page (fetched today) |
| 6 | Risk engine preserved and strengthened | PASS | Live policy (`risk_policy.live.toml`) must be no looser than paper and requires per-order approval; broker locks and reloads state per order; non-paper accounts rejected |
| 7 | Paper cannot route to Robinhood | PASS | `test_paper_broker_refuses_any_non_paper_account`, `test_no_robinhood_endpoint_or_order_tool_in_source`, `test_paper_package_never_mentions_robinhood`, `test_blocked_live_never_silently_falls_back_to_paper` |
| 8 | Future live architecture, inactive | PASS | Covered pieces: mode banner, live flag (off), env acknowledgement, separate live policy with human approval, `LiveGateway` (journals then blocks), idempotent order journal and state machine, fill reconciliation, `emergency-stop`, alerts. Options, crypto, leverage, shorting and transfers are off by default. `ledger live-gate-test` PASS |
| 9 | Independent gateway over the official MCP | BLOCKED by design of MCP | Stated plainly in `ROBINHOOD_MIGRATION.md` section 6. Nothing claims the code limits Robinhood |
| 10 | Automation: pipeline (brief, events, filing-date-aware disclosures, signals, paper, risk, reconciliation, EOD review, weekly review, ChatGPT packet, alerts, logs) | PASS (attended dry run) | `AUTOMATION_RUNBOOK.md` section 3: real data, real store, idempotency across sessions |
| 11 | Automation: scheduled tasks | **REQUIRES YOUR APPROVAL** | Created and confirmed **disabled** by the scheduler. Enable after the connector cleanup. A real firing is NOT TESTED |
| 12 | Tests | PASS | 126 passed, 0 failed (pytest) |
| 13 | Lint / types | PASS | ruff (incl. bandit S rules) clean on src, tests and scripts; mypy strict clean (33 files + 4 scripts) |
| 14 | Clean install | PASS | Fresh venv from tracked files, `pip install -e ".[dev]"`, 126 pass; `ledger doctor` reports the policy unapproved (correct) |
| 15 | Dependency audit | PASS | `pip-audit`: no known vulnerabilities |
| 16 | Secret scan | PASS | `SECURITY_FINDINGS.md` |
| 17 | Backtest verdict contradiction | PASS (fixed) | `BACKTEST_REVIEW.md` B1 |
| 18 | Walk-forward cost resets | PASS (fixed) | B2, `test_walk_forward_carries_position_across_folds` |
| 19 | Metrics recomputed from source | PASS | `tests/test_independent_recompute.py` (no ledger math) |
| 20 | Missing credentials | PASS | `ledger doctor`: every optional key "not set (feature skipped)" |
| 21 | Missing data | PASS | `test_missing_source_is_partial_with_alert`, `test_ingest_builds_snapshot_and_flags_gaps` |
| 22 | Stale quotes | PASS | `test_stale_quote_is_never_traded`, `test_stale_quote_rejected`, `test_stale_quote_alert_path` |
| 23 | Rejected orders | PASS | Risk rejections (cap, size, penny, short, margin) plus `BROKER_REJECTED` journal path and alert |
| 24 | Duplicate orders | PASS | `test_duplicate_order_prevented`, `test_router_duplicate_intent`, `test_concurrent_same_key_fills_once` |
| 25 | Concurrency | PASS | `test_concurrent_submitters_cannot_break_the_cap` (file lock and reload) |
| 26 | Kill switch | PASS | `test_kill_switch_stops_new_orders`, `test_kill_switch_and_pause_skip_the_run`, reconciliation failure engages it |
| 27 | Account mismatch | PASS | `test_paper_broker_refuses_any_non_paper_account`, `test_refuses_to_load_non_paper_state`, reconciliation mismatch tests |
| 28 | Disabled live flag | PASS | `test_shipped_config_is_paper_and_live_is_off`, `test_each_live_switch_is_independently_required` |
| 29 | GitHub | BLOCKED | No GitHub repo exists for this account, and the workspace token is invalid. Committed locally, **not pushed**. `.gitignore` verified |

## Bugs found and fixed during this audit
1. **Run records lost between cloud sessions.** Idempotency would have failed day to day. Fixed and tested.
2. **Newest-snapshot choice used the run id.** "weekly-…" would have shadowed every later EOD run. Fixed: chosen by finish time.
3. **Brief unreadable on real data.** It printed 34 insider lines and 112 calendar rows. Fixed: grouped, filtered and tested.
4. **Wrong event claim.** The earlier brief named the Nov 6 jobs report as the biggest event, from a truncated Webull calendar page. Fixed: the brief names the next HIGH-impact release from a rated calendar. The old brief carries a SUPERSEDED banner.
5. **Backtest issues B1 to B5** (`BACKTEST_REVIEW.md`).
6. **Store document size cap.** The store limits a document to 256 KiB, and the snapshot will grow. Fixed: pack refuses before writing anything.

## Commands run (main ones)
```
git tag pre-robinhood-migration-2026-10-28 ; tar czf ../backups/ledger-lab-pre-robinhood-20261028-1046.tgz .
python -m pytest -q ; python -m ruff check src tests scripts ; python -m mypy ; mypy --strict scripts/*.py
python -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/pytest && .venv/bin/pip-audit
claude mcp list ; curl https://agent.robinhood.com/mcp/trading   (-> proxy 403, nothing sent)
ledger doctor ; ledger live-gate-test
python scripts/inbox_from_transcript.py --inbox …   (real MCP answers, byte for byte)
python scripts/scheduled_run.py unpack|eod|pack|weekly …   (fresh tree rebuilt from the store)
python scripts/run_daily.py --demo-paper
```
Plus the connector calls listed in `CONNECTOR_INVENTORY.md` and the scheduler calls in `AUTOMATION_RUNBOOK.md`.

## Files changed (since tag `pre-robinhood-migration-2026-10-28`)
- **New:** `config/execution.toml`, `config/risk_policy.live.toml`, `config/strategies.toml`, `src/ledger/execution/*`
  (mode, router, live gateway, journal, alerts), `src/ledger/study.py`, `src/ledger/pipeline.py`, `src/ledger/runtime.py`,
  `src/ledger/filelock.py`, `src/ledger/data/mcp_ingest.py`, `scripts/scheduled_run.py`, `scripts/inbox_from_transcript.py`,
  `automation/*.md`, `runtime/ledger_lab_runtime.html`, `data/inbox/2026-10-27/*`, 5 new test files, 8 docs in this folder
- **Changed:** `config.py`, `backtest.py`, `reports.py`, `cli.py`, `models.py`, `paper/broker.py`, `events.py`, `risk.py`,
  `research.py`, `portfolio.py`, `audit.py`, data adapters, `scripts/run_daily.py`, `scripts/make_review_packet.py`,
  existing tests, README, MASTER_PLAN, DATA_SOURCES, COSTS, SCHEDULING, LIVE_EXECUTION_FUTURE
- **Historical, kept:** 2026-10-28 reports, snapshot and vault notes (two now carry SUPERSEDED banners)


## Security findings
# Security findings (re-audit 2026-10-28, Robinhood migration)

Ranked. "Open" means it still needs your action; I cannot change connector or broker permissions.

| # | Sev | Finding | Status | Fix / evidence |
|---|---|---|---|---|
| S1 | **High** | Webull connector **Trading**-authorized. Every scheduled task gets it automatically, and all of them run in auto-approval mode. | **OPEN: needs you** | Webull: set Non-Trading. claude.ai: disconnect it, or set `place_*` to Never allow. Mitigated now: all three scheduled tasks are **disabled**, and the morning agent's prompt no longer calls Webull. I have **not** verified Webull's settings and do not claim they changed |
| S7 | **High** | The scheduler can't detach connectors per task (create/update tools have no connector field; tasks list Webull, Clear Street, Composio). A prompt is the only thing keeping an unattended run off their order tools. | **OPEN: needs you** | Tasks stay disabled until S1 and S2 are fixed. Never add Robinhood as a claude.ai connector |
| S8 | **High** | The Robinhood MCP exposes order tools straight to the model, so ledger-lab's risk engine cannot gate them. Trade approvals reportedly default OFF for external agents (third-party source). External agents can read every Robinhood account, including account numbers. | **Documented, by design not connected** | `docs/ROBINHOOD_MIGRATION.md` section 6. Live transport not implemented. Tests forbid Robinhood endpoints, order-tool names and SDK imports in source |
| S2 | Medium | Clear Street (orders), Composio (remote tool runner), Era Context (billing, connect), QuickBooks (invoices, payroll) and Apollo (email sends) write tools are attached to tasks | OPEN: needs you | Set write tools to Never allow or Needs approval, or disconnect unused connectors |
| S9 | Medium | Runtime state lives in a private artifact DB that anyone you share the page with could read | Mitigated | Page rules: view can read, only admin (you) writes code and controls. Tested: an interact-level write to `lab_control` was refused. Don't share the page. No account data is stored (paper only) |
| S10 | Medium | Code shipped to cloud runs through the DB could be tampered with | Mitigated | Each code doc carries a sha256, and unpack refuses any mismatch (`test_tampered_code_doc_is_refused`). Only admin can write `lab_code`. Policy approval is honored only if its hash matches the shipped policy (`test_policy_approval_for_a_different_policy_is_ignored`). Snapshot file names are allow-listed (`test_unpack_ignores_unexpected_file_names_in_a_snapshot`) |
| S11 | Low | Prompt injection via disclosure or news text | Mitigated | Task prompts say tool output is data. The EOD run reads no email or web pages. Parsers are strict and reject premium or rate-limit answers |
| S3 | Low | Financial Datasets $0 balance | Unchanged | Not used by ledger-lab |
| S4 | Low | GitHub push not possible from this workspace | Unchanged | Push from your laptop (README) |
| S5 | Low | Insider feed has no Form 4 filing date | Mitigated in code | Flagged in every brief; not backtested |

## Checks run
| Check | Result |
|---|---|
| Secret scan of every file to be committed: tokens, keys, emails, task and session ids, account-like numbers | **PASS**. Only hits are the public SEC CIK for SMCI and fake numbers inside redaction tests |
| `.gitignore` covers `.env`, `state/`, `*.sqlite`, `data/private/`, `data/imports/`, logs | **PASS** |
| ruff `S` (bandit) rules on src, tests, scripts | **PASS** |
| `pip-audit` in a clean venv | **PASS**: no known vulnerabilities (the package has no runtime dependencies) |
| Paper package imports no network or broker SDK; no live order tool names in source | **PASS** (`test_no_live_path.py`, `test_execution.py`) |
| Live flag disabled and gate fails closed | **PASS** (`ledger live-gate-test` prints PASS; live-gate tests in `tests/test_execution.py`) |
| Policy files cannot be loosened or approved by code | **PASS** (`test_risk_engine_has_no_limit_setters`, `test_live_policy_cannot_be_looser_than_paper`, `test_unsafe_policy_cannot_be_approved`) |

The sandbox copy of `state/` contains an approval labelled `build-session-sandbox`, made only so the local demo could
run. It is git-ignored and not in the zip. A fresh install reports "risk policy has never been approved" (verified
in the clean-install test). Only you can approve.


## Go / no-go
# Go / no-go (2026-10-28)

| Stage | Decision | Why |
|---|---|---|
| **RESEARCH** | **GO** | Real data pipeline verified end to end on Oct 27 data. Briefs, disclosures, calendar and backtests reproduce from source. 126 tests pass |
| **PAPER** (attended, on your laptop) | **GO after one step** | You must run `ledger policy approve` yourself. Until then every paper order is blocked, as designed |
| **PAPER** (scheduled, unattended) | **NO-GO for now** | The code is ready and dry-run verified. But the scheduler attaches trading-capable connectors (Webull, Clear Street, Composio) to every task. Go when S1 and S2 in `SECURITY_FINDINGS.md` are fixed and you approve the policy on the Runtime page |
| **LIVE** (any real money via an agent) | **NO-GO** | Live transport not implemented, by design. Robinhood's MCP can't be gated by ledger-lab's risk engine. No strategy has an edge: SPY trend REJECTED_NO_EDGE, momentum unvalidated, insider/congress untested. Fewer than the 60 forward paper days the live gate list requires |

## What would move LIVE toward "go" (not soon)
1. 60+ trading days of scheduled paper results for one named strategy, reviewed against SPY.
2. A strategy that passes the decisive out-of-sample gates in `ledger.study`, not the in-sample ones.
3. A control path the model cannot bypass. Either Robinhood-side limits that bind every order (approvals ON, a
   small funded balance), or an API-key gateway where only `LiveGateway` holds the credential.
4. Your written decision in the vault Decision Log, then `ledger policy approve --live` typed by you.
5. Everything in `docs/LIVE_EXECUTION_FUTURE.md`.

## Acceptance criteria from the migration brief
| Criterion | Status |
|---|---|
| Webull no longer the active broker | **PASS**: `broker = "none"`; no code path or task prompt calls Webull |
| Robinhood connection verified or blocker documented | **BLOCKED (documented)**: endpoint not reachable from this workspace; sign-in is yours. Steps in `ROBINHOOD_MIGRATION.md` |
| Paper broker isolated from Robinhood | **PASS**: non-paper account label rejected; banned-string and import tests |
| Tests rerun | **PASS**: 126/126, ruff clean, mypy strict clean, clean-venv install passes |
| Backtest reports agree with metrics | **PASS**: report from `run_study`; independent recompute matches |
| Automation verified or marked blocked | **PARTIAL**: full pipeline dry-run verified with real data and the real store. Tasks created and **disabled** (REQUIRES YOUR APPROVAL after connector cleanup). A real scheduled firing is NOT TESTED |
| Live flag disabled | **PASS**: `live_execution_enabled = false`; `ledger live-gate-test` PASS |
| Report states readiness | this file |


## Backtest review
# Backtest review (SPY trend filter), re-audited 2026-10-28

Current report: `reports/backtest_spy_trend_2026-10-27.md`. Every number in it comes from `ledger.study.run_study`.
The old report `reports/backtest_spy_trend_2026-10-28.md` is kept unchanged under a SUPERSEDED banner.

## Verdict
**REJECTED_NO_EDGE.** The SMA trend rule trailed buy-and-hold out of sample and in the locked holdout. Its
out-of-sample worst drop was not meaningfully smaller either. It is not used as a signal. 12-month absolute momentum is
**not validated**: it runs only as a forward PAPER test ($150 SPY ticket per signal change, `config/strategies.toml`).

## Problems found in the first build and how they were fixed
| # | Problem | Effect | Fix | Proof |
|---|---|---|---|---|
| B1 | **Contradictory verdict.** It said "REJECTED", then recommended keeping the rule as a "crash seatbelt" because it "halved the 2008 drawdown". Two of its five gate boxes were ticked on full-history (in-sample) evidence. | Read as a partial pass on evidence that cannot pass the rule | Gates are computed in one place (`study.Gate`). In-sample gates are labelled *informational, cannot pass the rule*. The verdict code is derived from the decisive gates only | `test_verdict_is_consistent_with_gates`, `test_report_numbers_match_study_metrics` |
| B2 | **Walk-forward cost reset.** Each fold started flat, so every boundary charged a phantom entry trade, or skipped a real exit | Distorted out-of-sample turnover and returns (OOS CAGR 7.9% then, 8.2% now) | `backtest.run(start_index, initial_weight)`; the position carries across folds | `test_walk_forward_carries_position_across_folds` |
| B3 | **Holdout length off by one.** Labelled 36 months, scored 35 returns (from 2023-10-31) | Holdout B&H 24.4% vs 22.7% on the correct 36 | `pre_end = n - 1 - holdout`; holdout has exactly 36 returns from the 2023-09-29 close | `test_walk_forward_keeps_holdout_separate_and_exact` |
| B4 | **Unequal windows.** Each strategy started scoring when its own lookback was full, so rows covered different months | Buy-and-hold 9.0% vs 9.3% on the common window | 14-month warm-up for every row; a Months column in every table | `Months` = 307 in every full-history row |
| B5 | Brief and report each computed the signal on their own | Possible drift between brief, report and dashboard | `study.py` is the single source; the brief and dashboard read it | `test_report_numbers_match_study_metrics`, `test_scorecard_rows_equal_metrics` |

## Independent recomputation
`tests/test_independent_recompute.py` recomputes the main rows straight from the raw CSV. It does not use the ledger
backtest code. The full-history buy-and-hold and SMA 10 rows (CAGR, Sharpe, max drawdown, 307 months) and the 36-month
holdout buy-and-hold row match `run_study` within rounding. The test passes.

| Row | Naive recompute | Report |
|---|---|---|
| Buy and hold, Mar 2001 to Sep 2026 | CAGR +9.3%, Sharpe 0.67, max DD -50.8% | same |
| SMA 10m | CAGR +8.0%, Sharpe 0.82, max DD -23.1% | same |
| 12m abs momentum | CAGR +9.3%, Sharpe 0.87, max DD -19.5% | same |

## Corrected headline numbers (hypothetical, not actual returns)
| Window | Strategy | CAGR | Sharpe | Max DD |
|---|---|---:|---:|---:|
| Out of sample, Jan 2010 to Sep 2023 (165 mo) | walk-forward trend | +8.2% | 0.76 | -23.1% |
| same | buy and hold | +12.4% | 0.87 | -23.9% |
| Locked holdout, Oct 2023 to Sep 2026 (36 mo) | SMA 8m (chosen before the holdout) | +13.3% | 1.31 | -6.8% |
| same | buy and hold | +22.7% | 1.72 | -7.6% |

## Still true and still limiting
- Monthly bars only; one instrument; one 25-year sample with two crashes.
- Cash earns 0% in the main runs (sensitivity table shows 2% and 3%).
- Insider and congress signals are **not backtested**. Alpha Vantage's insider feed has no Form 4 filing date, and the
  code refuses to treat a trade date as public knowledge without flagging it.


## Robinhood migration
# Robinhood migration (Webull retired), 2026-10-28

Status: **Webull is no longer the active broker anywhere in ledger-lab.** Robinhood is the *intended* future live venue
only. It is not connected, not called, and not reachable from the paper path. No real order, account, deposit or
permission change was made by this migration.

## 1. Backup taken first
| What | Where |
|---|---|
| Git tag before any change | `pre-robinhood-migration-2026-10-28` (on commit 76b9be0) |
| Full tarball of the repo + state | `ledger-lab-pre-robinhood-20261028-1046.tgz`. It was made in the build workspace; the state it holds is not in the zip. |

## 2. What changed
| Area | Before | After |
|---|---|---|
| Active broker config | none (paper only), Webull named as data source and "trading-authorized" risk | `config/execution.toml`: `mode = "PAPER"`, `broker = "none"`, `live_execution_enabled = false` |
| Market data | Webull snapshot quotes + Webull macro calendar | Alpha Vantage `GLOBAL_QUOTE` / `TIME_SERIES_DAILY` (end of day) + Bigdata.com economic calendar (with impact ratings) |
| Disclosures | Alpha Vantage | Alpha Vantage (unchanged). SEC EDGAR is still the primary source to confirm Form 4s |
| Scheduled research agent ("Daily Autonomous Finance Agent") | Called Webull tools, auto-approved | Prompt rewritten: Webull retired, Robinhood / Clear Street / Composio forbidden, prices from Alpha Vantage. **Disabled** (see section 5) |
| Execution routing | Paper broker only | `ledger.execution.router`: RESEARCH -> blocked, PAPER -> paper broker, LIVE -> `LiveGateway`, which is hard-blocked (`LIVE_TRANSPORT_IMPLEMENTED = False`) |
| Future live venue | (none) | `broker = "robinhood_mcp"` is the only value the live gate accepts, and only together with eight other conditions. See `docs/LIVE_EXECUTION_FUTURE.md` |

## 3. Remaining Webull references (kept on purpose)
| Where | Why it stays |
|---|---|
| `data/snapshots/2026-10-28_market_snapshot.json` | Historical record of what the first build saw. Not used by any current code path |
| `reports/*_2026-10-28.md`, `vault/.../2026-10-28 *` | Historical reports. The brief and the backtest now carry a SUPERSEDED banner; the content below each banner is unchanged |
| `vault/Ledger Lab/08 Risk Incidents/2026-10-28 S1 Webull trading authorization.md` | Open risk incident until you confirm Webull is Non-Trading |
| `docs/00_AUDIT.md` | Phase 1 audit, historical |
| `tests/test_no_live_path.py` | `webull` is on the **forbidden import** list (keeps it out) |
| `tests/test_data_events_reports.py` | A fake CSV row uses the word "Webull" as an account label in the holdings-import test |
| `src/ledger/cli.py` `emergency-stop` checklist | Tells you to disconnect Webull too in an emergency |
| `automation/*_task_prompt.md` and the two new scheduled tasks | "Never call any tool from Webull" |
| `state/` (git-ignored, not shipped) | The build sandbox's paper audit log from the first session |

## 4. Webull: what YOU need to do (I cannot verify or change it)
I did not and cannot confirm Webull's Claude permissions from here. Until you see it yourself, treat Webull as still
**trading-authorized**.

1. **Webull app or web > Settings > API / AI agent / Claude authorization** (the wording varies): change the account's
   authorization from *Trading* to **Non-Trading**, or revoke Claude's access completely.
2. **claude.ai > Settings > Connectors > Webull**: either disconnect it, or open its tool list and set every
   `place_*` and `revoke_instruction` tool to **Never allow** (or "Needs approval").
3. Tell me when it's done. I'll re-run `get_account_authorization` read-only to confirm the change, then close incident S1.

Why this matters even though the agent is told not to trade: every claude.ai connector is attached to **every**
scheduled task automatically. The scheduler has no setting to remove one. An unattended run with Webull's order tools
loaded is protected by nothing but its prompt, and a prompt is not a control.

## 5. Robinhood MCP: status and how to connect it safely
| Check | Result |
|---|---|
| Duplicate config in this workspace (`claude mcp list`, `~/.claude.json`, `.mcp.json`) | **PASS**: none configured |
| Endpoint reachability from this cloud workspace | **BLOCKED**: `agent.robinhood.com` is not on this session's network allowlist (proxy 403) |
| Non-mutating capability check (list tools, read account metadata) | **BLOCKED**: not connected; your sign-in is required and must happen on your machine |
| Added as a claude.ai connector | **NOT DONE, on purpose** (it would attach order tools to every scheduled task) |

Official setup (Robinhood support page "Onboarding an external agent", fetched 2026-10-28):
- Endpoint: `https://agent.robinhood.com/mcp/trading`
- Claude Code: `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading`,
  then type `/mcp`, select `robinhood-trading` and authenticate. You are prompted to open an "MCP account" (the
  Agentic account) during authentication.
- Needs a primary individual investing account in good standing. The Agentic account counts toward the
  10 self-directed account limit, and the agent can **only trade in that account**.
- Tool categories: equities, options, crypto, account/portfolio, watchlist, market data.

From a third-party summary (Walnut, not affiliated with Robinhood; checked against Robinhood pages on 2026-10-16), **not verified first-hand**:
- Trade approvals are **OFF by default for external (MCP) agents**. Turn them on under Safety Controls on the MCP account tab. Robinhood says those controls are still rolling out.
- External agents can **read all** your Robinhood accounts, including account numbers, positions and balances. Your main account is view-only to them.
- No per-trade dollar cap is documented. The Agentic account balance is the real ceiling.

**Recommended way for you to connect it (when you decide to, not now):**
1. Use **Claude Code on your own laptop**, in a project folder. Do not add it as a claude.ai connector. Run the
   `claude mcp add` command above, then `/mcp` and sign in yourself in the browser.
2. Open the Agentic account with **$0** and leave it at $0 while testing.
3. Turn trade approvals **ON** in Robinhood Safety Controls before you ask the agent anything.
4. In Claude Code, keep the default permission mode (ask before each tool), and deny the order tools:
   `/permissions` -> deny `mcp__robinhood-trading__place_*` and `mcp__robinhood-trading__cancel_*`.
5. Ask only read-only questions (list accounts, positions, quotes). Then tell me which tool names appeared, so the
   capability list in this doc can be filled in from a real session.

## 6. The limitation I must state plainly
**ledger-lab cannot sit in front of Robinhood's order tools.** An MCP connector attached to Claude exposes
`place_*` tools directly to the model. Any Claude session with the connector loaded can call them without going
through ledger-lab's risk engine, router, journal or kill switch. The risk engine only governs orders that
ledger-lab itself creates. For any Claude session that has the connector, the controls that actually bind are:

1. Robinhood's own: trading is confined to the Agentic account, trade approvals (if ON), its funding, and disconnecting.
2. Claude's own: per-tool permission settings ("Never allow" / "Needs approval") and not attaching the connector.

So this repo does **not** claim to enforce the $200 cap, the order limits or the kill switch on Robinhood. To make
the risk engine binding, a future live phase would need a **gateway that holds the only credential** and exposes no
order tools to the model. That means an official Robinhood API with keys, or Robinhood-side limits, plus a
LiveTransport that is called only by `LiveGateway`. No such path exists today. `LIVE_TRANSPORT_IMPLEMENTED` stays
`False`, and tests fail if any code imports a Robinhood client or names its order tools.


## Data sources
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


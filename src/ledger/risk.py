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

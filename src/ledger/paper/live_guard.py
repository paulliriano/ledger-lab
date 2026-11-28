"""The future live-execution interface: defined, disabled, and disconnected.

It exists so the shape of a future live adapter is documented, and so tests can prove that
nothing can construct one in this build. See docs/LIVE_EXECUTION_FUTURE.md for the gate list.
"""

from __future__ import annotations

from typing import Protocol

from ledger.models import OrderRequest


class LiveExecutionDisabled(RuntimeError):
    pass


class ExecutionVenue(Protocol):
    """What any future venue must implement. Paper broker implements it; no live one exists."""

    is_paper: bool

    def submit(self, order: OrderRequest) -> dict[str, object]: ...


class LiveBroker:
    """Placeholder. Constructing it is always an error in this build."""

    is_paper = False

    def __init__(self, *_: object, **__: object) -> None:
        raise LiveExecutionDisabled(
            "Live execution is not implemented. Enabling it needs a separate written approval, a named broker and "
            "account, broker-side limits, and a new security + risk review (docs/LIVE_EXECUTION_FUTURE.md)."
        )

    def submit(self, order: OrderRequest) -> dict[str, object]:  # pragma: no cover - unreachable
        raise LiveExecutionDisabled("unreachable")

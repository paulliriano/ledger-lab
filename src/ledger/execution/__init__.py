"""Execution routing: RESEARCH / PAPER / LIVE.

* ``mode``      reads the human-owned execution.toml and works out the EFFECTIVE mode (fails toward safety).
* ``journal``   order-state tracking with idempotency, legal state transitions and daily reconciliation.
* ``live``      the live gateway: a deterministic gate in front of a transport that does not exist in this build.
* ``router``    the single entry point that sends an order to paper or (never, today) live.
* ``alerts``    timestamped alerts for unexpected orders, rejections, stale data, losses, connector failures.

The paper broker lives in ``ledger.paper`` and knows nothing about this package's live side.
"""

"""Provider interfaces plus a small, safe HTTP helper (retries, backoff, rate limit)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from datetime import date
from typing import Any, Protocol

from ledger.audit import redact
from ledger.models import Bar, MarketEvent, Quote


class AdapterUnavailable(RuntimeError):
    """Raised when an adapter has no credentials or its host is unreachable. Callers degrade, never crash."""


class PriceProvider(Protocol):
    name: str

    def daily_bars(self, symbol: str, start: date | None = None, end: date | None = None) -> list[Bar]: ...

    def quote(self, symbol: str) -> Quote: ...


class EventProvider(Protocol):
    name: str

    def events(self, symbol: str, since: date | None = None) -> Iterable[MarketEvent]: ...


class RateLimiter:
    def __init__(self, min_interval_s: float) -> None:
        self.min_interval_s = min_interval_s
        self._last = 0.0

    def wait(self) -> None:
        delta = time.monotonic() - self._last
        if delta < self.min_interval_s:
            time.sleep(self.min_interval_s - delta)
        self._last = time.monotonic()


def http_get_json(
    url: str,
    params: dict[str, str],
    *,
    headers: dict[str, str] | None = None,
    limiter: RateLimiter | None = None,
    retries: int = 3,
    timeout_s: float = 20.0,
) -> Any:
    """GET + JSON decode with exponential backoff. Secrets in params never reach logs or errors."""
    if not url.startswith("https://"):
        raise ValueError("only https endpoints are allowed")
    full = f"{url}?{urllib.parse.urlencode(params)}"
    last_err: Exception | None = None
    for attempt in range(retries):
        if limiter:
            limiter.wait()
        req = urllib.request.Request(full, headers=headers or {"User-Agent": "ledger-lab/0.1"})  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310 - https enforced above
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (401, 403):
                raise AdapterUnavailable(f"{url}: not authorized ({exc.code})") from None
            if exc.code not in (429, 500, 502, 503, 504):
                raise AdapterUnavailable(f"{url}: HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
        time.sleep(min(2**attempt, 8))
    raise AdapterUnavailable(f"{url}: failed after {retries} tries: {redact(str(last_err))}")

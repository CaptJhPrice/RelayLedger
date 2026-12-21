"""Version-one bounded delivery retry policy."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Literal

from relayledger.worker.dispatch import Observation

MAX_ATTEMPTS = 5
RETRY_HORIZON_SECONDS = 300
TRANSIENT_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
TRANSIENT_ERRORS = frozenset(
    {
        "timeout",
        "connect_error",
        "transport_error",
        "invalid_receipt",
        "dispatch_already_recorded",
        "stale_lease",
        "lease_expired",
        "tenant_disabled",
    }
)


@dataclass(frozen=True)
class Decision:
    state: Literal["delivered", "retry_wait", "dead"]
    reason: str
    classification: str
    outcome: str
    delay_seconds: float = 0


def parse_retry_after(raw: str | None, now: datetime) -> float | None:
    if raw is None:
        return None
    value = raw.strip()
    if value.isascii() and value.isdecimal():
        digits = value.lstrip("0") or "0"
        if len(digits) > 9:
            return float("inf")
        return float(int(digits))
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            return None
        return max(0, (date - now).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def decide(
    observation: Observation,
    attempts: int,
    *,
    now: datetime | None = None,
    uniform: Callable[[float, float], float] = random.uniform,
) -> Decision:
    if attempts < 1:
        raise ValueError("Attempt count must be positive")
    if observation.receipt is not None and observation.error_code is None:
        return Decision("delivered", "receipt_valid", "success", "acknowledged")
    reason = observation.error_code or "unknown"
    if reason == "http_status" and observation.status_code is not None:
        reason = f"http_{observation.status_code}"
    transient = reason in TRANSIENT_ERRORS or observation.status_code in TRANSIENT_STATUSES
    if not transient:
        return Decision("dead", reason, "permanent", "uncertain")
    if attempts >= MAX_ATTEMPTS:
        return Decision("dead", "attempt_budget", "transient", "uncertain")
    retry_after = parse_retry_after(observation.retry_after, now or datetime.now(UTC))
    if retry_after is not None and retry_after > RETRY_HORIZON_SECONDS:
        return Decision("dead", "retry_horizon", "transient", "uncertain")
    cap = min(30, 0.5 * 2 ** (attempts - 1))
    delay = max(uniform(0, cap), retry_after or 0)
    return Decision("retry_wait", reason, "transient", "uncertain", delay)

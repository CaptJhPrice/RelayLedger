"""Bounded inbound rate limiting."""

import time
from collections import deque
from collections.abc import Callable

from relayledger.signing import WireError


class AnonymousLimits:
    """Bounded local per-process ingress budget before parsing body or looking up keys."""

    def __init__(
        self,
        capacity: int = 256,
        period: float = 1.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity <= 0 or period <= 0:
            raise ValueError("Rate limit must be positive")
        self.clock = clock
        self.capacity = capacity
        self.period = period
        self.arrivals: deque[float] = deque()

    def admit(self) -> None:
        now = self.clock()
        while self.arrivals and now - self.arrivals[0] >= self.period:
            self.arrivals.popleft()
        if len(self.arrivals) >= self.capacity:
            raise WireError("request_limit", 429, "Request rate exceeded")
        self.arrivals.append(now)

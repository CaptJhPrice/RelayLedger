"""Bounded inbound rate limiting."""

import time
from collections import deque

from relayledger.signing import WireError


class AnonymousLimits:
    """Bounded local per-process ingress budget before parsing body or looking up keys."""

    def __init__(self, capacity: int = 256, period: float = 1.0) -> None:
        self.capacity = capacity
        self.period = period
        self.arrivals: deque[float] = deque()

    def admit(self) -> None:
        now = time.monotonic()
        while self.arrivals and now - self.arrivals[0] >= self.period:
            self.arrivals.popleft()
        if len(self.arrivals) >= self.capacity:
            raise WireError("request_limit", 429, "Request rate exceeded")
        self.arrivals.append(now)

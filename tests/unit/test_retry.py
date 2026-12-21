import random
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import pytest

from relayledger.limits import AnonymousLimits
from relayledger.retry import MAX_ATTEMPTS, RETRY_HORIZON_SECONDS, decide, parse_retry_after
from relayledger.signing import WireError
from relayledger.worker.dispatch import Observation

NOW = datetime(2026, 12, 21, 8, 0, tzinfo=UTC)


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_transient_statuses(status: int) -> None:
    result = decide(
        Observation(status, None, "http_status", 50), 1, now=NOW, uniform=lambda low, high: high
    )
    assert result.state == "retry_wait" and result.delay_seconds == 0.5
    assert result.reason == f"http_{status}"


@pytest.mark.parametrize("status", [301, 400, 401, 403, 404, 409, 415, 422, 501])
def test_permanent_statuses(status: int) -> None:
    assert decide(Observation(status, None, "http_status", 50), 1, now=NOW).state == "dead"


@pytest.mark.parametrize(
    "error", ["timeout", "connect_error", "transport_error", "invalid_receipt"]
)
def test_transport_uncertainty_and_budget(error: str) -> None:
    observation = Observation(None, None, error, 100)
    assert decide(observation, MAX_ATTEMPTS - 1, now=NOW).state == "retry_wait"
    assert decide(observation, MAX_ATTEMPTS, now=NOW).reason == "attempt_budget"


def test_seeded_full_jitter():
    rng = random.Random(41)
    for count in range(1, MAX_ATTEMPTS):
        result = decide(
            Observation(None, None, "timeout", 100), count, now=NOW, uniform=rng.uniform
        )
        assert 0 <= result.delay_seconds <= min(30, 0.5 * 2 ** (count - 1))


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("10", 10),
        ("0", 0),
        ("0000000000002", 2),
        ("-1", None),
        ("1.5", None),
        ("nonsense", None),
        ("99999999999", float("inf")),
    ],
)
def test_retry_after_seconds(raw, expected) -> None:
    assert parse_retry_after(raw, NOW) == expected


def test_retry_after_http_date_and_past():
    future = format_datetime(NOW + timedelta(seconds=20), usegmt=True)
    past = format_datetime(NOW - timedelta(seconds=10), usegmt=True)
    assert parse_retry_after(future, NOW) == 20
    assert parse_retry_after(past, NOW) == 0
    assert decide(Observation(429, None, "http_status", 10, future), 1, now=NOW).delay_seconds == 20


def test_retry_horizon_and_lower_bound():
    result = decide(
        Observation(429, None, "http_status", 20, str(RETRY_HORIZON_SECONDS)), 1, now=NOW
    )
    assert result.delay_seconds == RETRY_HORIZON_SECONDS and result.state == "retry_wait"
    result = decide(
        Observation(429, None, "http_status", 20, str(RETRY_HORIZON_SECONDS + 1)), 1, now=NOW
    )
    assert result.state == "dead" and result.reason == "retry_horizon"


def test_anonymous_limit_fixed_window_boundary():
    clock = [0.0]
    limits = AnonymousLimits(2, 1.0, clock=lambda: clock[0])
    limits.admit()
    limits.admit()
    with pytest.raises(WireError) as error:
        limits.admit()
    assert error.value.status == 429
    clock[0] = 0.999
    with pytest.raises(WireError):
        limits.admit()
    clock[0] = 1.0
    limits.admit()

from uuid import uuid4

from evaluation.coordination import available, cancel_path, evaluation_lock, request_cancel


def test_owned_evaluation_lock_and_scoped_cancel():
    with evaluation_lock():
        assert not available()
    assert available()
    pair = uuid4()
    other = uuid4()
    path = cancel_path(pair)
    try:
        request_cancel(pair)
        assert path.is_file() and not cancel_path(other).exists()
    finally:
        path.unlink(missing_ok=True)

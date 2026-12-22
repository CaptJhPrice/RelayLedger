"""Single local evaluation coordinator lock and scoped cancellation marker."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from relayledger.profiles import ROOT

BASE = ROOT / "runs" / "evaluation"


class EvaluationBusy(RuntimeError):
    pass


@contextmanager
def evaluation_lock() -> Iterator[None]:
    BASE.mkdir(parents=True, exist_ok=True)
    path = BASE / "evaluation.lock"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise EvaluationBusy("An evaluation is already active") from error
        try:
            yield
        finally:
            stream.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def available() -> bool:
    try:
        with evaluation_lock():
            return True
    except EvaluationBusy:
        return False


def cancel_path(pair_id: UUID) -> Path:
    return BASE / "cancel" / str(pair_id)


def request_cancel(pair_id: UUID) -> None:
    path = cancel_path(pair_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)

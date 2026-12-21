"""Stop a process and its verified descendants using the owned Popen handle."""

from __future__ import annotations

import subprocess

import psutil


def owned_descendants(process: subprocess.Popen[bytes]) -> list[psutil.Process]:
    if process.poll() is not None:
        return []
    try:
        return psutil.Process(process.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        return []


def stop_owned_process(process: subprocess.Popen[bytes], timeout: float = 5) -> None:
    descendants = owned_descendants(process)
    # On Windows the venv launcher may parent the actual Python interpreter.
    # psutil Process objects verify identity, including creation time, before
    # signaling. Only descendants obtained from the live owned handle are used.
    for child in reversed(descendants):
        try:
            if child.is_running():
                child.terminate()
        except psutil.NoSuchProcess:
            pass
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout)
    _, alive = psutil.wait_procs(descendants, timeout=timeout)
    for child in alive:
        try:
            if child.is_running():
                child.kill()
        except psutil.NoSuchProcess:
            pass
    _, remaining = psutil.wait_procs(alive, timeout=timeout)
    if any(child.is_running() for child in remaining):
        raise RuntimeError("Owned child process did not stop")

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_unknown_check_fails_closed() -> None:
    result = subprocess.run(
        [sys.executable, "tools/rl.py", "check", "RL-99-99"],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "Unknown or unavailable" in result.stderr


def test_python_target() -> None:
    assert sys.version_info[:2] == (3, 13)

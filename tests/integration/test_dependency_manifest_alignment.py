from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_dependency_alignment_checker_passes() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/check_dependency_alignment.py", "--check"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr

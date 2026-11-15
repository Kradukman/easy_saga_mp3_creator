"""The generated code index (docs/architecture/code_index.md) must match the code: regenerate it after a change."""

import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
GENERATOR_PATH = REPOSITORY_ROOT / ".claude" / "skills" / "expert-software-architect" / "build_code_index.py"


def test_code_index_is_up_to_date():
    check_run = subprocess.run(
        [sys.executable, "-I", str(GENERATOR_PATH), "--check"], capture_output=True, text=True, cwd=REPOSITORY_ROOT
    )

    assert check_run.returncode == 0, check_run.stdout + check_run.stderr

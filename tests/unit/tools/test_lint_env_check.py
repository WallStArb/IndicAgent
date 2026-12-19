"""tools/lint_env_check.sh runs the shrink-only ratchet tests CI's Unit Tests job runs (twice a push
passed lint_env_check and failed CI on tests/unit/test_code_health_ratchets.py)."""

from __future__ import annotations

import re
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[3] / "tools" / "lint_env_check.sh").read_text()
BODY = re.search(r"^ratchets\(\) \{\n(.*?)^\}", SCRIPT, re.S | re.M).group(1)


def test_the_ratchets_step_is_registered_and_runs_the_ratchet_test_file():
    assert "\nstep ratchets ratchets\n" in SCRIPT
    assert (
        '"$py" -m pytest -n 0 -p no:cacheprovider tests/unit/test_code_health_ratchets.py' in BODY
    )


def test_the_ratchets_step_fails_loud_and_cannot_be_swallowed():
    assert ".venv/bin/python" in BODY
    assert "-ge 4194304" in BODY and BODY.count("return 1") == 2
    assert "|| true" not in BODY and "|| :" not in BODY
    assert BODY.rstrip().splitlines()[-1].lstrip().startswith('"$py" -m pytest')

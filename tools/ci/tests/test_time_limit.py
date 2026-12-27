"""The Test and Browser jobs stop a test that hangs, and say where it hung.

prek prints the output of its hooks when all of them are done. So a test that hung
showed nothing: GitHub stopped the job at its limit, with an empty log.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[3]
WORKFLOW: str = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
#: What the jobs give to the pytest of every hook.
OPTIONS: list[str] = re.findall(r"^ +PYTEST_ADDOPTS: (.+)$", WORKFLOW, re.M)
STUCK: str = """
import subprocess
def test_that_is_fine(): pass
def test_that_hangs(): subprocess.run(["sleep", "60"])
"""


def test_every_job_with_tests_has_the_limit() -> None:
    assert len(OPTIONS) == WORKFLOW.count("PYTEST_PLUGINS:") == 2
    assert len(set(OPTIONS)) == 1 and "faulthandler_timeout=600" in OPTIONS[0]
    assert "-e PYTEST_ADDOPTS" in (ROOT / ".devcontainer" / "run.sh").read_text()


def test_a_test_that_hangs_is_stopped_and_named(tmp_path: Path) -> None:
    (tmp_path / "test_it.py").write_text(STUCK)
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")}
    env["PYTEST_ADDOPTS"] = " ".join(OPTIONS[:1]).replace("=600", "=1")
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)]
    done = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, check=False, timeout=30)
    assert done.returncode != 0
    assert "in test_that_hangs" in done.stderr

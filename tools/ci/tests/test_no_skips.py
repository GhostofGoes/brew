"""tools/ci/no_skips.py: with the plugin loaded, a skipped test fails.

The tests run pytest in a process of its own on small test files, with the plugin
loaded the way the Test job loads it (``PYTEST_PLUGINS``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
PLUGIN: str = "tools.ci.no_skips"


def run(tmp_path: Path, text: str, plugin: bool = True) -> subprocess.CompletedProcess[str]:
    (tmp_path / "test_it.py").write_text(f"import pytest\n{text}\n")
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")}
    env["PYTHONPATH"] = str(ROOT)
    if plugin:
        env["PYTEST_PLUGINS"] = PLUGIN
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)]
    return subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, check=False)


SKIPS: dict[str, str] = {
    "in the test": "def test_a():\n    pytest.skip('no such tool')",
    "by a mark": "@pytest.mark.skipif(True, reason='no such tool')\ndef test_a(): pass",
    "in a fixture": "@pytest.fixture\ndef tool(): pytest.skip('no such tool')\ndef test_a(tool): pass",
    "of a module": "pytest.importorskip('no_such_module', reason='no such tool')\ndef test_a(): pass",
}


@pytest.mark.parametrize("text", SKIPS.values(), ids=SKIPS.keys())
def test_a_skip_fails_and_says_why(tmp_path: Path, text: str) -> None:
    done = run(tmp_path, text)
    assert done.returncode != 0, done.stdout
    assert "no such tool" in done.stdout
    assert "A skipped test is a failure in CI" in done.stdout


@pytest.mark.parametrize("text", SKIPS.values(), ids=SKIPS.keys())
def test_a_skip_passes_without_the_plugin(tmp_path: Path, text: str) -> None:
    done = run(tmp_path, f"{text}\ndef test_b(): pass", plugin=False)
    assert "1 skipped" in done.stdout


def test_an_expected_skip_a_pass_and_an_expected_failure_stay(tmp_path: Path) -> None:
    done = run(
        tmp_path,
        "def test_a(): pytest.skip('the lite variant has no wireguard app')\n"
        "def test_b(): pass\n"
        "@pytest.mark.xfail\ndef test_c(): assert False",
    )
    assert done.returncode == 0, done.stdout
    assert "1 passed, 1 skipped, 1 xfailed" in done.stdout


def test_the_test_job_loads_the_plugin() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert f"PYTEST_PLUGINS: {PLUGIN}\n" in workflow
    assert "-e PYTEST_PLUGINS" in (ROOT / ".devcontainer" / "run.sh").read_text()

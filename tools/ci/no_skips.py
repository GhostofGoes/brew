"""A pytest plugin for CI: a skipped test fails.

prek hides the output of a hook that passes, so a test that skips because a tool is
missing looks the same as a test that ran. The Test and Browser jobs of
``.github/workflows/ci.yml`` load this plugin into every test hook, and each skip then
counts as a failure::

    PYTEST_PLUGINS=tools.ci.no_skips CI=true .devcontainer/run.sh prek run --all-files --group test

:data:`EXPECTED` lists the skips that are right on every machine. On a developer's
machine the plugin is not loaded, and the tests skip as before.
"""

from __future__ import annotations

import re
from collections.abc import Generator

import pytest

#: The reasons of the skips that no tool or package can turn into a run.
EXPECTED: tuple[str, ...] = (
    # Parameters that a test does not apply to.
    r"this project has no Batch view",
    r"the \w+ variant has no wireguard app",
)


def unexpected(reason: str) -> bool:
    """Whether a skip with this reason hides a test that CI must run."""
    return not any(re.search(pattern, reason) for pattern in EXPECTED)


def _refuse(report: pytest.TestReport | pytest.CollectReport) -> None:
    """Turn the report of an unexpected skip into a failure."""
    if report.outcome != "skipped" or hasattr(report, "wasxfail"):
        return
    longrepr = report.longrepr
    reason = str(longrepr[2]) if isinstance(longrepr, tuple) else str(longrepr)
    if unexpected(reason):
        report.outcome = "failed"
        report.longrepr = f"{reason}\nA skipped test is a failure in CI (tools/ci/no_skips.py)."


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport() -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    _refuse(report)
    return report


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_make_collect_report() -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
    report = yield
    _refuse(report)
    return report

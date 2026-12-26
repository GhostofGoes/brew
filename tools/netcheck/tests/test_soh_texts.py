"""The custom SoH tests of every scenario file can fail, and a healthy host passes its service checks.

phenix passes a custom test when the output of its script contains
``testStdout`` anywhere (phenix, api/soh/util.go, ``customTest``). It does not
read the exit code. So a script that says ``UNREACHED`` for a failure passes a
test that waits for ``REACHED``.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
from conftest import TOPOLOGY

from netcheck import model as m

SCENARIOS: list[Path] = sorted((TOPOLOGY / "phenix-configs").glob("scenario-*.yml"))
#: What a script prints with a fixed text: the argument of ``echo`` or ``printf``.
PRINTED: re.Pattern[str] = re.compile(r"""\b(?:echo|printf)\s+("(?:[^"\\]|\\.)*"|'[^']*'|[^\s;|&]+)""")


def checks(path: Path, kind: str) -> list[tuple[str, Any]]:
    """(host, entry) for each entry of one kind in the soh app of a scenario file."""
    doc: dict[str, Any] = m.read_yaml(path)
    if doc["kind"] != "Scenario":
        return []
    return [
        (host, entry)
        for app in doc["spec"]["apps"]
        if app["name"] == "soh"
        for host, entries in (app.get("metadata", {}).get(kind) or {}).items()
        for entry in entries
    ]


def custom_tests(path: Path) -> list[tuple[str, dict[str, str]]]:
    return checks(path, "hostCustomTests")


def false_passes(test: dict[str, str]) -> list[str]:
    """The texts of a script that are not the expected one and that phenix takes for it."""
    want: str = test.get("testStdout", "")
    texts: list[str] = ["".join(shlex.split(text)) for text in PRINTED.findall(test["testScript"])]
    return [text for text in texts if want and want in text and text != want]


def test_the_files_have_custom_tests() -> None:
    names: list[str] = [path.name for path in SCENARIOS if custom_tests(path)]
    assert {f"scenario-{name}.yml" for name in ("lite", "full", "wan")} <= set(names)
    assert {f"scenario-site-{code}.yml" for code in ("fr", "ep", "cs", "fc")} <= set(names)


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda path: path.stem)
def test_no_other_text_of_a_script_contains_the_expected_one(path: Path) -> None:
    wrong = {f"{host}/{test['name']}": found for host, test in custom_tests(path) if (found := false_passes(test))}
    assert not wrong, "phenix takes these texts for the expected one"


@pytest.mark.parametrize(
    ("script", "want", "found"),
    [
        ("if x; then\n  echo REACHED\nelse\n  echo UNREACHED\nfi\n", "REACHED", ["UNREACHED"]),
        ("if x; then\n  echo UP\nelse\n  echo \"NOT UP: $why\"\nfi\n", "UP", ["NOT UP: $why"]),
        ("x || printf 'not 200\\n'\n", "200", ["not 200\\n"]),
        ("if x; then\n  echo REACHED\nelse\n  echo NO-ANSWER\nfi\n", "REACHED", []),
    ],
)
def test_a_text_that_hides_a_failure_is_found(script: str, want: str, found: list[str]) -> None:
    assert false_passes({"testScript": script, "testStdout": want}) == found


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda path: path.stem)
def test_no_check_waits_for_the_service_that_starts_at_the_first_connection(path: Path) -> None:
    """Ubuntu 24.04 starts sshd by its socket, so ssh.service is inactive on a host that nobody connected to."""
    services = checks(path, "hostServices")
    names = {"ssh", "sshd", "ssh.service", "sshd.service"}
    assert [(host, service) for host, service in services if service in names] == []

"""cm-openplc-watch on stand-ins for curl and sleep: when it starts a PLC program again
(DESIGN.md 12.1). The runtime itself is in tests/integration/plc_zips.py."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from soc_paths import INJECTS

WATCH: Path = INJECTS / "openplc" / "cm-openplc-watch.sh"
PASSWORD: str = "range-only-secret"  # noqa: S105 - a stand-in
#: Each look at the status takes the next line of $STATES; a login gives the next token, and
#: a token is good until the state "expired". Sleep ends the script after the last state.
CURL: str = r"""#!/bin/bash
echo "curl $*" >> "$CALLS"
sent=$(cat)
case "${!#}" in
  */login) echo "login ${sent}" >> "$CALLS"; echo '{"access_token": "secret-token"}' ;;
  */status)
    [ "${sent}" = 'Authorization: Bearer secret-token' ] || exit 22
    state=$(sed -n "$(wc -l < "$LOOKS")p" "$STATES")
    if [ "${state}" = expired ]; then echo '{"msg": "Token has expired"}'
    elif [ "${state}" != silent ]; then echo "{\"status\": \"STATUS:${state%% *}\\n\", \"switchPosition\": \"run\"}"; fi ;;
  */compilation-status)
    case "$(sed -n "$(wc -l < "$LOOKS")p" "$STATES")" in *compiling) echo '{"status": "COMPILING"}' ;; *) echo '{"status": "SUCCESS"}' ;; esac ;;
  */start-plc) echo "start $(wc -l < "$LOOKS")" >> "$CALLS"; echo '{"status": "START:OK\n"}' ;;
esac
"""
SLEEP: str = r"""#!/bin/bash
echo "$1" >> "$LOOKS"
[ "$(wc -l < "$LOOKS")" -le "$(wc -l < "$STATES")" ]
"""


def watch(tmp_path: Path, states: list[str], longest: int = 60, steady: int = 60) -> tuple[list[int], str, str]:
    """The looks (1, 2, ...) at which it started the program, the log, and its calls. The
    longest pause and the steady run are 60 looks of 10 s, or shorter for a shorter test."""
    text = WATCH.read_text()
    for name, value in (("LONGEST", longest), ("STEADY", steady)):
        assert f"\n{name}=60 " in text
        text = text.replace(f"\n{name}=60 ", f"\n{name}={value} ")
    (tmp_path / "watch").write_text(text)
    for name, body in (("curl", CURL), ("sleep", SLEEP)):
        (tmp_path / name).write_text(body)
        (tmp_path / name).chmod(0o755)
    files = {name: tmp_path / name.lower() for name in ("STATES", "LOOKS", "CALLS")}
    files["STATES"].write_text("".join(f"{state}\n" for state in states))
    files["LOOKS"].touch()
    files["CALLS"].touch()
    done = subprocess.run(
        ["bash", str(tmp_path / "watch")],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "OPENPLC_PASSWORD": PASSWORD}
        | {name: str(path) for name, path in files.items()},
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    assert done.returncode == 0 and done.stderr == "", done.stderr
    assert set(files["LOOKS"].read_text().split()) == {"10"}  # seconds
    calls = files["CALLS"].read_text()
    return [int(line.split()[1]) for line in calls.splitlines() if line.startswith("start ")], done.stdout, calls


def test_a_program_that_the_watchdog_stopped_starts_again(tmp_path: Path) -> None:
    """Nothing did that: the provisioning unit had ended, and all outputs stayed at 0."""
    starts, log, calls = watch(tmp_path, ["EMPTY", "RUNNING", "ERROR", "ERROR", "RUNNING", "RUNNING"])
    assert starts == [4]
    assert log == "cm-openplc-watch: the runtime stopped the program (STATUS:ERROR); start-plc says START:OK\n"
    assert calls.count("/api/login") == 1  # one session: a login costs the PLC a password hash
    command_lines = [line for line in calls.splitlines() if line.startswith("curl ")]
    assert not any(PASSWORD in line or "secret-token" in line for line in command_lines)


@pytest.mark.parametrize("state", ["STOPPED", "EMPTY", "INIT", "RUNNING", "ERROR compiling", "silent"])
def test_it_leaves_every_other_state_alone(tmp_path: Path, state: str) -> None:
    """STOPPED is the stop of an engineer or an attacker, and has to stay visible."""
    assert watch(tmp_path, ["RUNNING", *[state] * 6])[0] == []


def test_one_reading_of_error_is_not_enough(tmp_path: Path) -> None:
    """The runtime says STATUS:ERROR as well while its core has not opened its socket yet."""
    assert watch(tmp_path, ["ERROR", "RUNNING", "ERROR", "STOPPED", "ERROR", "silent", "ERROR", "EMPTY"])[0] == []


def test_a_program_that_faults_again_waits_longer_each_time(tmp_path: Path) -> None:
    assert watch(tmp_path, ["ERROR"] * 16, longest=4)[0] == [2, 3, 5, 9, 13]


@pytest.mark.parametrize(("running", "starts"), [(4, [2, 3, 5, 12]), (5, [2, 3, 5, 13, 14, 16])])
def test_a_steady_run_forgets_the_faults(tmp_path: Path, running: int, starts: list[int]) -> None:
    """After three starts the next pause is 8 looks, unless the program ran for STEADY looks."""
    states = ["ERROR"] * 6 + ["RUNNING"] * running + ["ERROR"] * 7
    assert watch(tmp_path, states, steady=5)[0] == starts


def test_an_expired_token_costs_one_look(tmp_path: Path) -> None:
    starts, _, calls = watch(tmp_path, ["ERROR", "expired", "ERROR", "ERROR"])
    assert starts == [4] and calls.count("/api/login") == 2

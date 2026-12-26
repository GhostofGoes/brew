"""The health checks that only a site of the fleet has (topology/plant/soh/site.yaml), on
stand-ins for the guest's files and commands."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

from soc_paths import INJECTS

CHECKS: Path = INJECTS.parent / "plant" / "soh" / "site.yaml"
ROSTER: Path = INJECTS / "fleet/ep/guacamole/staff.env"


def check(host: str, name: str) -> tuple[str, str]:
    """The script of a check, and what phenix looks for in its output."""
    tests = yaml.safe_load(CHECKS.read_text(encoding="utf-8"))["metadata"]["hostCustomTests"][host]
    found = next(test for test in tests if test["name"] == name)
    return found["testScript"], found["testStdout"]


def run(script: str, path: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PATH=f"{path}:{os.environ['PATH']}") if path else None
    return subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, timeout=30, check=False, env=env
    )


@pytest.mark.parametrize(
    ("accounts", "healthy"),
    [
        ({"corp-controls": "cm-engineers", "ep-maint": "ep-maint cm-engineers"}, True),
        ({"corp-controls": "cm-engineers"}, False),
        ({"corp-controls": "cm-engineers", "ep-maint": "ep-maint"}, False),
    ],
    ids=["both", "one is missing", "one is no engineer"],
)
def test_the_staff_check_reads_the_roster_of_the_site(
    tmp_path: Path, accounts: dict[str, str], healthy: bool
) -> None:
    cases = "".join(f"  {user}) echo {groups} ;;\n" for user, groups in accounts.items())
    fake = tmp_path / "id"
    fake.write_text(f'#!/bin/bash\n[ "$1 $2" = "-nG --" ] || exit 2\ncase "$3" in\n{cases}  *) exit 1 ;;\nesac\n')
    fake.chmod(0o755)
    script, wanted = check("ews", "staff-accounts")
    assert "/etc/cherrymountain/staff.env" in script
    done = run(script.replace("/etc/cherrymountain/staff.env", str(ROSTER)), tmp_path)
    # phenix looks for the text anywhere in the output, and it does not read the exit code.
    assert (wanted in done.stdout) == healthy, done
    if not healthy:
        assert "no account ep-maint" in done.stdout


def test_no_name_of_a_person_passes_the_staff_check(tmp_path: Path) -> None:
    """The output names the person who has no account."""
    script, wanted = check("ews", "staff-accounts")
    roster = tmp_path / "staff.env"
    roster.write_text("STAFF_COUNT=1\nSTAFF1_USER=m.hallpresent\n", encoding="utf-8")
    done = run(script.replace("/etc/cherrymountain/staff.env", str(roster)))
    assert "no account m.hallpresent" in done.stdout and wanted not in done.stdout


@pytest.mark.parametrize("text", [None, "", "STAFF_COUNT=0\n"], ids=["no file", "empty", "nobody"])
def test_the_staff_check_fails_without_a_roster(tmp_path: Path, text: str | None) -> None:
    script, wanted = check("ews", "staff-accounts")
    roster = tmp_path / "staff.env"
    if text is not None:
        roster.write_text(text, encoding="utf-8")
    done = run(script.replace("/etc/cherrymountain/staff.env", str(roster)))
    assert done.returncode != 0 and wanted not in done.stdout


def test_the_idle_check_wants_the_words_of_the_sensor(tmp_path: Path) -> None:
    script, wanted = check("sensor", "sensor-idle")
    idle = tmp_path / "idle"
    here = script.replace("/var/lib/cm-malcolm/idle", str(idle)).replace("+ 600", "+ 0")
    assert str(idle) in here and "+ 600" in script
    assert wanted not in run(here).stdout  # the first boot failed, or it found a Malcolm
    provision = (INJECTS / "sensor" / "cm-sensor-provision").read_text(encoding="utf-8")
    line = next(row for row in provision.splitlines() if row.strip().endswith('> "${STATE}/idle"'))
    assert run(f"STATE={tmp_path}; {line}").returncode == 0
    assert wanted in run(here).stdout

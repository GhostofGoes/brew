"""The status checks of the simulation, run against stand-ins for the commands
they use (``curl``, ``pgrep``, ``cm-federation``)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_apps.cherrymountain import soh

from .conftest import RunApp
from .test_configure import host_md
from .test_full import full  # noqa: F401 - the fixture

SYSTEMD: Path = Path(soh.__file__).parent / "templates" / "systemd"


def run(script: str, tmp_path: Path, **commands: str) -> str:
    """The check's output, with each of ``commands`` (a shell script) on PATH."""
    for name, body in commands.items():
        path = tmp_path / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "STATE": str(tmp_path)}
    proc = subprocess.run(
        ["bash"], input=script, env=env, capture_output=True, text=True, timeout=60, check=False
    )
    return proc.stdout.strip()


#: ``sleep`` that leaves a mark, so a stand-in can change its answer after it.
SLEEP: str = 'touch "$STATE/slept"'


@pytest.mark.parametrize(
    ("before", "after", "steady"),
    [(4711, 4711, True), (4711, 4802, False), (4711, 0, False), (0, 0, False)],
)
def test_a_federate_that_is_started_again_and_again_fails(
    tmp_path: Path, before: int, after: int, steady: bool
) -> None:
    """Its process is there at most looks; that it is another one shows the loop."""
    pgrep = (
        f'if [ -e "$STATE/slept" ]; then pid={after}; else pid={before}; fi\n'
        '[ "$pid" != 0 ] || exit 1\necho "$pid"'
    )
    script = soh.FEDERATES_STEADY.format(names="cellar building", process=soh.FEDERATE_PROCESS)
    out = run(script, tmp_path, pgrep=pgrep, sleep=SLEEP)
    assert ("federates-steady" in out) is steady, out
    if not steady:
        assert f"cellar {before}" in out
        assert f"building {after}" in out


@pytest.mark.parametrize("status", ["starting", "stalled", "degraded", ""])
def test_the_simulation_check_waits_for_ok(tmp_path: Path, status: str) -> None:
    """The API answers 200 to a health request in every state of the simulation."""
    script = soh.SIMULATION_RUNNING.format(port=8099)
    curl = (
        '[[ "$*" == *http://127.0.0.1:8099/api/v1/health* ]] || exit 3\n'
        f'if [ -e "$STATE/slept" ]; then s=ok; else s="{status}"; fi\n'
        'if [ -n "$s" ]; then echo "{\\"status\\": \\"$s\\", \\"silent\\": {}}"; else exit 7; fi'
    )
    assert run(script, tmp_path, curl=curl, sleep=SLEEP) == "simulation-ok"
    (tmp_path / "slept").unlink()
    # The simulation never gets there: the check gives up and says what it saw.
    script = script.replace('"${SECONDS}" -lt 240', '"${SECONDS}" -lt 0')
    out = run(script, tmp_path, curl=curl, sleep=SLEEP)
    assert out.startswith("simulation-bad")
    assert status in out


#: What ``cm-federation status`` prints of a federation that formed again once.
WHOLE: dict[str, Any] = {
    "federation": 2,
    "phase": "running",
    "expected": 19,
    "running": ["cellar"],
    "waiting": [],
    "missing": [],
    "problems": [],
    "automatic": True,
    "restarts": [{"utc": "2026-09-25T06:00:00Z", "ended": 1, "reason": "x", "by_hand": False}],
}


@pytest.mark.parametrize(
    "broken",
    [
        {"phase": "forming"},
        {"waiting": ["power"]},
        {"missing": ["rio-cellar"]},
        {"problems": ["power: ended by SIGKILL"]},
    ],
)
def test_the_federation_check_wants_every_member(tmp_path: Path, broken: dict[str, Any]) -> None:
    """It waits for one that forms, passes when all are in, and says how often it formed
    again, which nobody would see otherwise: the plant is whole after it."""
    script = soh.FEDERATION_WHOLE.replace("/usr/local/bin/cm-federation", "cm-federation")
    (tmp_path / "whole").write_text(json.dumps(WHOLE, indent=2))
    (tmp_path / "broken").write_text(json.dumps({**WHOLE, **broken}, indent=2))
    status = 'if [ -e "$STATE/slept" ]; then cat "$STATE/whole"; else cat "$STATE/broken"; fi'
    out = run(script, tmp_path, **{"cm-federation": status, "sleep": SLEEP})
    assert out == "federation-whole, formed again 1 times"
    script = script.replace('"${SECONDS}" -lt 240', '"${SECONDS}" -lt 0')
    for answer in ('cat "$STATE/broken"', 'echo "cm-federation: connection refused" >&2; exit 1'):
        out = run(script, tmp_path, **{"cm-federation": answer})
        assert out.startswith("federation-broken"), out


def test_full_checks_each_federate_and_the_whole_simulation(
    run_app: RunApp, full: dict[str, Any],  # noqa: F811
) -> None:
    app = run_app("configure", exp=full)
    plant = app.sources.plant() if app.sources else None
    assert plant is not None
    unit = (SYSTEMD / "cm-federate@.service").read_text(encoding="utf-8")
    command = next(li for li in unit.splitlines() if li.startswith("ExecStart="))
    for host in {spec.host for spec in plant.federates.values()}:
        profile = host_md(app, host).sohProfile
        names = [n for n, spec in plant.federates.items() if spec.host == host]
        patterns = [
            p for p in profile.processes if p not in ("helics_broker", soh.FEDERATION_PROCESS)
        ]
        assert len(patterns) == len(names)
        # The member process has the federate's command line in its own, and is there
        # while the federate is not.
        member, _, federate = command.removeprefix("ExecStart=").partition(" -- ")
        for name, pattern in zip(names, patterns, strict=True):
            # Each pattern finds its own federate and no other one of the host.
            found = [n for n in names if re.search(pattern, federate.replace("%i", n))]
            assert found == [name]
            assert not re.search(pattern, f"{member} -- {federate}".replace("%i", name))
        tests = {t.name: t for t in profile.customTests}
        assert f"for f in {' '.join(names)};" in tests["helics-federates-steady"].testScript
        assert ("simulation-running" in tests) is (host == "sim-ctl")
        assert ("helics-federation-whole" in tests) is (host == "sim-ctl")
    check = {t.name: t for t in host_md(app, "sim-ctl").sohProfile.customTests}["simulation-running"]
    assert app.config is not None
    port = app.config.sim_ctl.event_port
    assert f"http://127.0.0.1:{port}/api/v1/health" in check.testScript


def test_no_unit_starts_a_federate_again_that_lost_its_place() -> None:
    """HELICS refuses it, and the broker then drops the one that had joined first. The
    member process starts it again only when it ended with the status of one that had not
    joined yet, and tells it to save its state and end with SIGUSR1. The state is in the
    directory that systemd makes."""
    repo = Path(__file__).parents[4]
    member = (repo / "topology/phenix-injects/sim/cm_federation.py").read_text(encoding="utf-8")
    source = (repo / "sim" / "cherrymountain_sim" / "federate.py").read_text(encoding="utf-8")
    lost = re.search(r"^EXIT_NO_REJOIN: int = (\d+)$", source, re.MULTILINE)
    retry = re.search(r"^EXIT_RETRY: int = (\d+)$", member, re.MULTILINE)
    assert lost is not None
    assert retry is not None
    assert (lost[1], retry[1]) == ("3", "1")
    assert "signal.signal(signal.SIGUSR1" in source
    for unit, name in (
        (SYSTEMD / "cm-federate@.service", "%i"),
        (repo / "topology" / "phenix-injects" / "sim" / "cm-cellar.service", "cellar"),
    ):
        lines = unit.read_text(encoding="utf-8").splitlines()
        command = next(li for li in lines if li.startswith("ExecStart="))
        assert command.startswith("ExecStart=/usr/bin/python3 -I /usr/local/bin/cm-federation member"), unit
        assert f" --end-signal USR1 {name} -- /opt/cherrymountain/venv/bin/python " in command, unit
        assert f"StateDirectory=cm-federate-{name}" in lines, unit
        assert f" --state-dir /var/lib/cm-federate-{name} " in command, unit


def test_ci_checks_the_static_cellar_unit(run_app: RunApp) -> None:
    """The ci topology still injects cm-cellar.service, and has no event API."""
    app = run_app("configure")
    unit = Path(__file__).parents[4] / "topology" / "phenix-injects" / "sim" / "cm-cellar.service"
    command = next(
        li for li in unit.read_text(encoding="utf-8").splitlines() if li.startswith("ExecStart=")
    )
    profile = host_md(app, "sim-process").sohProfile
    (pattern,) = profile.processes
    assert re.search(pattern, command.partition(" -- ")[2])
    assert [t.name for t in profile.customTests] == ["helics-federates-steady"]
    # The coordinator is there in ci too: the static unit waits for it.
    assert soh.FEDERATION_PROCESS in host_md(app, "sim-ctl").sohProfile.processes

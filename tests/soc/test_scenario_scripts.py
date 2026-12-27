"""Every cm-* script a scenario step runs on a VM is on that VM (DESIGN.md 15.4, 15.6).

The SoH custom tests and the SCORCH `cc` steps of the full scenario call scripts by
their installed path. A script reaches a VM in one of two ways: the topology injects
it, or the ``cherrymountain`` app renders it at pre-start. A path that is neither
fails the step with "command not found", which only a VM run would show.
"""

from __future__ import annotations

import csv
import itertools
import json
import re
import socket
import struct
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from soc_paths import CONFIGS, INJECTS, ROOT, topology_nodes  # noqa: F401 - fixture

import cm_vendor_session  # after soc_paths, which puts the injected scripts on the path

#: A cm-* executable or library file under /usr/local, as a step names it.
SCRIPT: re.Pattern[str] = re.compile(r"/usr/local/(?:s?bin|lib/cm-[\w-]+)/cm[-_][\w.-]+")
#: The apps whose metadata runs commands on VMs.
APPS: frozenset[str] = frozenset({"soh", "scorch", "mirror"})
RENDER: Path = ROOT / "apps" / "cherrymountain_apps" / "cherrymountain" / "render.py"


def _steps(obj: Any, host: str | None = None) -> Iterator[tuple[str, str]]:
    """(hostname, script path) for every cm-* path under a ``hostname`` key or
    under a map keyed by hostname."""
    if isinstance(obj, dict):
        host = obj.get("hostname", host) if isinstance(obj.get("hostname", host), str) else host
        for key, value in obj.items():
            yield from _steps(value, host)
    elif isinstance(obj, list):
        for value in obj:
            yield from _steps(value, host)
    elif isinstance(obj, str) and host is not None:
        for match in SCRIPT.finditer(obj):
            yield host, match.group(0)


def _host_keyed(metadata: dict[str, Any], nodes: dict[str, dict]) -> Iterator[tuple[str, str]]:
    """The soh maps keyed by hostname (hostCustomTests and the like)."""
    for value in metadata.values():
        if isinstance(value, dict):
            for host, entry in value.items():
                if host in nodes:
                    yield from _steps(entry, host)


def test_every_script_a_step_runs_is_on_its_vm(topology_nodes: dict[str, dict]) -> None:  # noqa: F811
    scenario = yaml.safe_load((CONFIGS / "scenario-full.yml").read_text(encoding="utf-8"))
    rendered: str = RENDER.read_text(encoding="utf-8")
    found: set[tuple[str, str]] = set()
    for app in scenario["spec"]["apps"]:
        if app["name"] not in APPS:
            continue
        found.update(_steps(app))
        found.update(_host_keyed(app.get("metadata") or {}, topology_nodes))
    assert found, "the full scenario runs no cm-* script; the pattern is wrong"
    missing: list[str] = []
    for host, path in sorted(found):
        if host not in topology_nodes:
            continue
        injected: set[str] = {i["dst"] for i in topology_nodes[host].get("injections") or []}
        if path not in injected and f'"{path}"' not in rendered:
            missing.append(f"{host}: {path}")
    assert not missing, "scripts a step runs but nothing puts on the VM: " + ", ".join(missing)


def test_no_script_has_a_variable_that_phenix_fills() -> None:
    """phenix replaces each ``${NAME}`` and ``${NAME:default}`` of a config file before it reads the file, those in a shell script
    too, and an unset name becomes the default or nothing. A script takes ``$NAME``, which phenix leaves alone."""
    files = [*CONFIGS.glob("*.y*ml"), *CONFIGS.parent.glob("phenix*.y*ml")]
    assert files
    names = {(path.name, name) for path in files for name in re.findall(r"(?<!\$)\$\{(\w+)(?::[^}]*)?\}", path.read_text(encoding="utf-8"))}
    assert {(file, name) for file, name in names if name != "BRANCH_NAME"} == set()


def test_every_injected_soc_script_exists(topology_nodes: dict[str, dict]) -> None:  # noqa: F811
    """The reverse: every topology injection has its source file."""
    prefix: str = "/phenix/injects/${BRANCH_NAME}/"
    missing: list[str] = [
        f"{host}: {inject['src']}"
        for host, node in sorted(topology_nodes.items())
        for inject in node.get("injections") or []
        if not (INJECTS / str(inject["src"]).removeprefix(prefix)).is_file()
    ]
    assert not missing, "injections without a source file: " + ", ".join(missing)


def test_the_scenario_captures_what_plantgen_lists() -> None:
    """The five ``pcap`` components of scenario-full.yml are written by hand from
    plantgen's ``scorch/pcap.yaml`` (sync.py does not embed them), so this keeps
    the two the same: every run plantgen lists has a ``pcap-<run>`` component with
    exactly its VMs and interfaces, and the scenario has no other capture."""
    generated: dict[str, Any] = yaml.safe_load(
        (ROOT / "topology" / "plant" / "generated" / "full" / "scorch" / "pcap.yaml").read_text(encoding="utf-8")
    )["runs"]
    scenario = yaml.safe_load((CONFIGS / "scenario-full.yml").read_text(encoding="utf-8"))
    (scorch,) = [a for a in scenario["spec"]["apps"] if a["name"] == "scorch"]
    captures: dict[str, Any] = {
        c["name"].removeprefix("pcap-"): {"type": c["type"], "metadata": {"vms": c["metadata"]["vms"]}}
        for c in scorch["metadata"]["components"]
        if c["type"] == "pcap"
    }
    assert captures == generated


def _cc_commands() -> Iterator[tuple[str, str, dict[str, Any]]]:
    """(component, hostname, command) of every ``cc`` command, of all stages and scenarios. The runs of
    the WAN are generated, and tools/wangen/tests/test_phenix.py runs their validators."""
    for path in sorted(set(CONFIGS.glob("scenario-*.yml")) - {CONFIGS / "scenario-wan.yml"}):
        for app in yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["apps"]:
            for component in (app.get("metadata") or {}).get("components") or [] if app["name"] == "scorch" else []:
                if component["type"] == "cc":
                    for vm in component["metadata"]["vms"]:
                        for stage in ("configure", "start", "stop", "cleanup"):
                            for command in vm.get(stage) or []:
                                yield component["name"], vm["hostname"], command


def _session(**results: bool) -> str:
    """The output of cm_vendor_session.py with these steps."""
    return "".join(
        cm_vendor_session.Step(time="2026-12-01T12:00:00Z", step=name.replace("_", "-"), ok=ok).model_dump_json() + "\n"
        for name, ok in results.items()
    )


#: For each ``cc`` step with a validator: output that must pass, and outputs that must not. The lines are
#: those the step's script or command prints.
VALIDATED: dict[tuple[str, str], tuple[str, list[str]]] = {
    ("verify-soc", "malcolm"): (
        "HEALTHY: profile full, 512 packets on phenix in 3 s, 90 Zeek records and 12 Arkime sessions in the last 15 minutes\n",
        ["UNHEALTHY: container malcolm-arkime-1 is not running\n"],
    ),
    ("verify-soc", "wazuh"): (
        "HEALTHY: manager, indexer, Filebeat, and dashboard are up, and Filebeat reaches the indexer; 11 agents active\n",
        ["UNHEALTHY: 3 active agents, 11 required\n"],
    ),
    ("vendor-tunnel", "vendor-ws"): (
        "8RGpqXJ0JJxYqWvLcLwM0Zc1mZ3vN9cJbqWl7cS6rXk=\t1764590400\n",
        ["8RGpqXJ0JJxYqWvLcLwM0Zc1mZ3vN9cJbqWl7cS6rXk=\t0\n"],
    ),
    ("vendor-session", "vendor-ws"): (
        _session(tls_unverified=True, tunnel=True, sign_in=True, connection=True, session=True, sign_out=True),
        [
            _session(tls_unverified=True, tunnel=True, sign_in=True, connection=True, session=False, sign_out=True),
            _session(tls_unverified=True, tunnel=True, sign_in=True, connection=True, session=True, sign_out=False),
            _session(tls_unverified=True, tunnel=True, sign_in=True, connection=True, session=True),
        ],
    ),
    ("plc-status", "ews"): (
        '{"status":"STATUS:RUNNING\\n","switchPosition":"run"}\n',
        ['{"status":"STATUS:STOPPED\\n","switchPosition":"run"}\n', '{"status":"STATUS:EMPTY\\n"}\n'],
    ),
    ("expect-wazuh", "wazuh"): (
        "PASS: 100311 fired 1 time(s) in the last 30 minutes (rule 100311: a session)\n",
        ["PASS: 100311 fired 1 time(s) in the last 30 minutes (rule 100311: a session)\nFAIL: 100402 did not fire in the last 30 minutes\n"],
    ),
    ("expect-malcolm", "malcolm"): (
        'PASS: "CM session from dmz-jump to the EWS" found 2 time(s) in the last 30 minutes\n',
        [
            'FAIL: "CM session from dmz-jump to the EWS" not found in the last 30 minutes\n',
            'SKIP: "CM session from dmz-jump to the EWS" (the slim profile does not run Suricata)\n',
        ],
    ),
    ("check-on-genset", "plc-power"): (
        "genset-running ats-emergency\n",
        ["genset-stopped ats-normal\n", "genset-running ats-normal\n", "genset-stopped ats-emergency\n"],
    ),
    ("check-purge", "bas-fuxa"): ("ACTIVE\n", ["INACTIVE\n"]),
    ("co2-supply-open", "plc-utilities"): (
        "clear valve-open\n",
        ["latched valve-closed\n", "clear valve-closed\n", "latched valve-open\n"],
    ),
    ("check-trouble", "bas-fuxa"): ("ACTIVE\n", ["INACTIVE\n"]),
    ("check-shutoff", "plc-utilities"): (
        "latched valve-closed\n",
        ["clear valve-open\n", "clear valve-closed\n", "latched valve-open\n"],
    ),
    ("line-running", "plc-packaging"): (
        "waiting for the line: filler HELD, cause: a jam\nfiller EXECUTE\n",
        ["The packaging line did not run for 5 minutes (filler STOPPED, cause: a command)\n", "filler EXECUTE\nfiller HELD\n"],
    ),
}


def _validate(validator: str, hostname: str, output: str, script: Path) -> bool:
    """Runs a validator as the ``cc`` component of phenix-apps does: a file that bash runs on
    the phenix host with the VM's name as its argument and the command's output on stdin."""
    script.write_text(validator, encoding="utf-8")
    return subprocess.run(["bash", str(script), hostname], input=output, text=True, timeout=30, check=False).returncode == 0


def test_every_cc_validator_passes_good_output_and_fails_bad_output(tmp_path: Path) -> None:
    """A wrong validator shows only on a range: it stops a run whose steps all worked, or lets
    a failed step pass."""
    checked: set[tuple[str, str]] = set()
    for component, hostname, command in _cc_commands():
        if "validator" not in command:
            continue
        step: tuple[str, str] = (component, hostname)
        assert step in VALIDATED, f"{component} on {hostname} has a validator: add its sample output to VALIDATED"
        good, bad = VALIDATED[step]
        assert _validate(command["validator"], hostname, good, tmp_path / "v.sh"), f"{step} fails on: {good}"
        # "" is what a command gives that does not start.
        for output in ("", *bad):
            assert not _validate(command["validator"], hostname, output, tmp_path / "v.sh"), f"{step} passes on: {output!r}"
        checked.add(step)
    assert checked == set(VALIDATED), "samples of steps that no scenario has"


def _check_the_line(answers: list[tuple[int, int]], tmp_path: Path, *shorter: tuple[str, str]) -> tuple[str, subprocess.CompletedProcess[str]]:
    """The output of the ``line-running`` step, and its validator's verdict on it. The step runs as
    it stands in the scenario, with no pause between two looks and the limits that ``shorter``
    replaces, against a stand-in for rio-packaging: it answers only the request for the points that
    the register map gives the filler's state and stop reason, with one answer after the other, the
    last one for ever."""
    (step,) = [c for name, _, c in _cc_commands() if name == "line-running"]
    with (ROOT / "topology/plant/generated/full/registers.csv").open(encoding="utf-8") as registers:
        rows = {r["tag"]: r for r in csv.DictReader(registers)}
    row, reason = rows["PKG.FILLER.PACKML.STATE"], rows["PKG.FILLER.PACKML.STOP_REASON"]
    nodes: dict[str, dict] = {n["general"]["hostname"]: n for n in yaml.safe_load((CONFIGS / "topology-core.yml").read_text())["spec"]["nodes"]}
    remote: str = nodes[row["rio"]]["network"]["interfaces"][0]["address"]
    points: int = int(reason["master_offset"]) - int(row["master_offset"]) + 1
    request: bytes = struct.pack(">HHHBBHH", 1, 0, 6, 1, int(row["master_fc"]), int(row["master_offset"]), points)

    def answer(server: socket.socket) -> None:
        for connection_number in itertools.count():
            connection, _ = server.accept()
            with connection:
                if connection.recv(64) == request:
                    state, cause = answers[min(connection_number, len(answers) - 1)]
                    data: bytes = struct.pack(f">{points}H", state, *[0] * (points - 2), cause)
                    connection.sendall(struct.pack(">HHHBBB", 1, 0, 3 + len(data), 1, request[7], len(data)) + data)

    with socket.create_server(("127.0.0.1", 0)) as server:
        threading.Thread(target=answer, args=(server,), daemon=True).start()
        command: str = step["args"]
        for old, new in (
            (f'("{remote}", 502)', f'("127.0.0.1", {server.getsockname()[1]})'),
            ("time.sleep(10)", "time.sleep(0.01)"),
            *shorter,
        ):
            assert command.count(old) == 1, old
            command = command.replace(old, new)
        result = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    (tmp_path / "v.sh").write_text(step["validator"], encoding="utf-8")
    verdict = subprocess.run(
        ["bash", str(tmp_path / "v.sh"), "plc-packaging"], input=result.stdout, capture_output=True, text=True, timeout=30, check=False
    )
    return result.stdout, verdict


@pytest.mark.parametrize(
    "answers",
    [[(6, 0)], [(11, 10)] * 5 + [(12, 10), (6, 0)], [(5, 40)] * 3 + [(6, 0)], [(2, 50)] * 3 + [(15, 0), (4, 0), (3, 0), (6, 0)]],
    ids=["runs", "jammed", "blocked by a jam behind it", "started again by its operator"],
)
def test_the_line_check_waits_until_the_filler_runs(answers: list[tuple[int, int]], tmp_path: Path) -> None:
    """The filler stands at one moment of the shift in 23, for the line's own jams alone, and the
    run failed then."""
    output, verdict = _check_the_line(answers, tmp_path)
    assert output.splitlines()[-1] == "filler EXECUTE"
    assert verdict.returncode == 0, verdict.stderr


#: The limits of the step in seconds, not minutes: the whole wait, and that for a stopped line.
IN_SECONDS: tuple[tuple[str, str], ...] = ((">= 1200", ">= 3"), (">= 600", ">= 0.5"))


def test_a_line_that_stops_after_a_long_jam_gets_the_time_to_start_again(tmp_path: Path) -> None:
    """The time that a stopped line gets counts from its stop: a stop late in the wait failed the
    run at once, although the operator starts the line again."""
    jam: list[tuple[int, int]] = [(11, 10)] * 100  # 10 ms and more each: past the limit of a stop
    began: float = time.monotonic()
    output, verdict = _check_the_line([*jam, (2, 50), (2, 50), (15, 0), (4, 0), (3, 0), (6, 0)], tmp_path, *IN_SECONDS)
    assert time.monotonic() - began > 0.5
    assert output.splitlines()[-1] == "filler EXECUTE", output
    assert verdict.returncode == 0, verdict.stderr


@pytest.mark.parametrize(
    ("answers", "says"),
    [
        ([(11, 10)], "filler HELD, cause: a jam"),
        ([(11, 20)], "filler HELD, cause: no beer"),
        ([(2, 50)], "filler STOPPED, cause: a command"),
        ([(9, 0)], "filler ABORTED, cause: none"),
    ],
)
def test_the_line_check_fails_with_the_cause_when_the_line_stays_down(answers: list[tuple[int, int]], says: str, tmp_path: Path) -> None:
    began: float = time.monotonic()
    output, verdict = _check_the_line(answers, tmp_path, *IN_SECONDS)
    assert output.splitlines()[0] == f"waiting for the line: {says}"
    assert len(output.splitlines()) == 2, "one line for each state"
    assert verdict.returncode == 1
    assert verdict.stderr.startswith("The packaging line did not run for 0 minutes (") and says in verdict.stderr
    if answers[0][0] == 11:
        assert time.monotonic() - began >= 3, "a jam gets the long wait"


@pytest.mark.parametrize("latched", [False, True])
@pytest.mark.parametrize("is_open", [False, True])
def test_the_supply_checks_read_the_latch_and_the_valve(latched: bool, is_open: bool) -> None:
    """The steps of the detection-battery run as they stand in the scenario, against a stand-in for
    plc-utilities that answers only for the two points at the addresses of the register map."""
    commands: set[str] = {c["args"] for name, _, c in _cc_commands() if name in ("co2-supply-open", "check-shutoff")}
    (command,) = commands  # one command, whichever step runs it
    with (ROOT / "topology/plant/generated/full/registers.csv").open(encoding="utf-8") as registers:
        rows: dict[str, dict[str, str]] = {r["tag"]: r for r in csv.DictReader(registers)}
    replies: dict[bytes, int] = {
        struct.pack(">HHHBBHH", 1, 0, 6, 1, int(rows[tag]["slave_read_fc"]), int(rows[tag]["slave_pdu_address"]), 1): int(state)
        for tag, state in (("UTL.CO2.XS02.SHUTOFF", latched), ("UTL.CO2.ZSO01.PV", is_open))
    }

    def answer(server: socket.socket) -> None:
        connection, _ = server.accept()
        with connection:
            while (request := connection.recv(64)) in replies:
                connection.sendall(struct.pack(">HHHBBBB", 1, 0, 4, 1, request[7], 1, replies[request]))

    with socket.create_server(("127.0.0.1", 0)) as server:
        thread = threading.Thread(target=answer, args=(server,), daemon=True)
        thread.start()
        target: str = '("127.0.0.1",502)'  # the PLC reads itself: no flow in the network
        assert target in command
        command = command.replace(target, f'("127.0.0.1",{server.getsockname()[1]})')
        result = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=30, check=False)
    expected: str = f"{'latched' if latched else 'clear'} {'valve-open' if is_open else 'valve-closed'}"
    assert result.stdout.strip() == expected, result.stderr


def test_the_bacnet_checks_read_the_points_they_name() -> None:
    """A step on bas-fuxa asks bas-vent for an object by its number. The numbers are those of the register map."""
    objects: dict[int, str] = {
        o["object_type_number"] << 22 | o["instance"]: o["tag"]
        for o in json.loads((ROOT / "topology/plant/generated/full/registers.json").read_text(encoding="utf-8"))["bacnet_objects"]
        if o["host"] == "bas-vent"
    }
    #: BVLC, NPDU, a confirmed ReadProperty, the object identifier (tag 0), and present-value (tag 1).
    read: re.Pattern[str] = re.compile(r"810a0011010400050a0c0c([0-9a-f]{8})1955")
    found: dict[str, list[str]] = {}
    for name, _, command in _cc_commands():
        for number in read.findall(str(command.get("args"))):
            found.setdefault(name, []).append(objects[int(number, 16)])
    assert found == {
        "check-purge": ["FAC.VENT.FAN01.PV", "FAC.VENT.AY01.TIER1"],
        "check-trouble": ["FAC.VENT.XS02.TROUBLE"],
    }


def test_the_plc_tool_runs_as_a_technician() -> None:
    """cc runs a command as root, and an event of cm_plc_tool.py names the account that ran it
    (DESIGN.md 13), so a step has to switch to the vendor's account first."""
    commands: list[str] = [c["args"] for _, _, c in _cc_commands() if "cm_plc_tool.py" in str(c.get("args"))]
    assert commands
    for command in commands:
        assert re.search(r'runuser -u "\$VENDOR_EWS_USER" -- python3 -I \S+/cm_plc_tool\.py ', command), command


def test_a_failed_upload_fails_the_status_step(tmp_path: Path) -> None:
    """The upload runs in the background, so only its log says how it ended. After an upload that the
    runtime rejects, the old program still runs, and the status alone looks right."""
    commands: dict[str, str] = {name: c["args"] for name, _, c in _cc_commands() if name in ("plc-reupload", "plc-status")}
    log: str = commands["plc-reupload"].rpartition(" > ")[2].split()[0]
    script: str = commands["plc-status"].replace(log, str(tmp_path / "log"))
    script = script.replace("/etc/cherrymountain/ridgeline.env", str(INJECTS / "guacamole/ridgeline.env"))
    for last_event, passes in (("plc_failed", False), ("plc_start", True)):
        event: str = "event={} plc=plc-cellar host=10.20.10.12 user=ridgeline-akim\n"
        (tmp_path / "log").write_text(event.format("plc_upload") + event.format(last_event))
        result = subprocess.run(["bash", "-c", f"runuser() {{ :; }}\n{script}"], timeout=30, check=False)
        assert (result.returncode == 0) == passes, last_event

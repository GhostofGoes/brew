"""The VyOS job of the wan-bgp spike, as far as it goes without a VM, and the spike's committed lists.

The job (spikes/wan-bgp/vyos_ci.py) is the only proof that VyOS takes what this
generator writes. It runs by hand and takes about an hour, so a change here must not
break it unseen. Each test takes the job from the workflow: its three kinds, what it
checks out, its images, and its patch for phenix.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Final, NamedTuple

import pytest
import yaml

from wangen import bgp, model, vyos

ROOT: Final[Path] = Path(__file__).resolve().parents[3]
SPIKE: Final[Path] = ROOT / "spikes" / "wan-bgp"
JOB: Final[dict[str, Any]] = yaml.safe_load((ROOT / ".github" / "workflows" / "spikes.yml").read_text())["jobs"][
    "wan-bgp-vyos"
]
KINDS: Final[list[tuple[str, str]]] = [
    (entry["tunnel"], entry["open"]) for entry in JOB["strategy"]["matrix"]["include"]
]
#: As in the driver's own evidence: a key is not part of the comparison.
SECRET: Final[re.Pattern[str]] = re.compile(r"(private-key|public-key|secret) '([^']+)'")

#: Runs the driver until it would give the files to phenix, and then writes what the
#: generator has for the same routers.
OFFLINE: Final[str] = """
import json, pathlib, sys
sys.path.insert(0, "spikes/wan-bgp")
import vyos_ci as driver

class Created(Exception):
    pass

class Lab(driver.Lab):
    def versions(self): pass
    def collect(self): pass
    def stop_experiment(self): pass
    def create_experiment(self, topology, scenario): raise Created

work = pathlib.Path(sys.argv[1])
driver.Lab, driver.WORK = Lab, work
try:
    driver.run()
except Created:
    routers = driver.generator_model.ROUTERS
    lists = {router.name: driver.generator.commands(router, kind=driver.KIND) for router in routers}
    (work / "commands.json").write_text(json.dumps(lists))
"""


def given(key: str) -> str:
    """An input that the job gives to one of its steps."""
    return next(step["with"][key] for step in JOB["steps"] if key in step.get("with", {}))


def masked(lines: list[str]) -> list[str]:
    return [SECRET.sub(r"\1 'KEY'", line) for line in lines]


class Run(NamedTuple):
    """What one of the three jobs gives to phenix, and what it saves."""

    kind: str
    #: Whether the head office opens the IPsec tunnels too.
    hub_opens: bool
    nodes: dict[str, dict[str, Any]]
    #: Router -> its metadata for the vrouter app.
    metadata: dict[str, dict[str, Any]]
    #: Router -> the generator's commands for the reduced lab.
    commands: dict[str, list[str]]
    evidence: Path


@pytest.fixture(scope="module", params=KINDS, ids=["-".join(kind) for kind in KINDS])
def run(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Run:
    """One job, in a tree with only the directories that the job checks out."""
    tunnel, opened_by = request.param
    tree, work = tmp_path_factory.mktemp("checkout"), tmp_path_factory.mktemp("work")
    for directory in given("sparse-checkout").split():
        shutil.copytree(ROOT / directory, tree / directory, ignore=shutil.ignore_patterns("__pycache__", "evidence"))
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    env |= {"CM_TUNNEL": tunnel, "CM_IPSEC_OPEN": opened_by, "CM_EVIDENCE_DIR": str(work / "evidence")}
    done = subprocess.run(
        [sys.executable, "-c", OFFLINE, str(work)], cwd=tree, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    topology, scenario = (yaml.safe_load((work / f"{name}.yml").read_text()) for name in ("topology", "scenario"))
    (app,) = scenario["spec"]["apps"]
    return Run(
        kind=tunnel,
        hub_opens=opened_by == "both",
        nodes={node["general"]["hostname"]: node for node in topology["spec"]["nodes"]},
        metadata={host["hostname"]: host["metadata"] for host in app["hosts"]},
        commands=json.loads((work / "commands.json").read_text()),
        evidence=work / "evidence",
    )


def test_the_job_boots_four_routers_and_two_hosts(run: Run) -> None:
    routers = [name for name, node in run.nodes.items() if node["type"] == "Router"]
    assert routers == ["shadecast", "tumbleweed", "fr-fw-edge", "fc-fw-edge"]
    assert [name for name in run.nodes if name not in routers] == ["fr-historian", "fc-historian"]
    # The images are those that the job takes from the image jobs, and each network has two ends.
    images = {drive["image"] for node in run.nodes.values() for drive in node["hardware"]["drives"]}
    assert images == {f"{name}.qc2" for name in given("images").split("|")}
    networks: dict[str, list[str]] = {}
    for name, node in run.nodes.items():
        for interface in node["network"]["interfaces"]:
            networks.setdefault(interface["vlan"], []).append(name)
    assert {len(ends) for ends in networks.values()} == {2}, networks


def test_the_job_gives_each_router_every_command_of_the_generator(run: Run) -> None:
    assert list(run.metadata) == [name for name, node in run.nodes.items() if node["type"] == "Router"]
    for name, metadata in run.metadata.items():
        block, rest = bgp.split(masked(run.commands[name]))
        assert metadata["bgp"] == block, name
        given_list = masked(metadata["config"])
        assert given_list[: len(rest)] == rest, name
        # The site's edge also gets the name service of the range's scenario, which is the end of its list there.
        assert given_list[len(rest) :] == (name_service() if name == "fc-fw-edge" else []), name


def name_service() -> list[str]:
    """What follows the WAN's lines in the scenario of the site."""
    scenario = yaml.safe_load((ROOT / "topology/phenix-configs/scenario-site-fc.yml").read_text())
    (app,) = [app for app in scenario["spec"]["apps"] if app["name"] == "vrouter"]
    (config,) = [host["metadata"]["config"] for host in app["hosts"] if host["hostname"] == "fc-fw-edge"]
    start = next(number for number, line in enumerate(config) if line.startswith("set service dns forwarding "))
    assert len(config) - start > 20
    return config[start:]


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (b"\x81\x80\0\1\0\1\0\0\0\0", "10.21.10.41"),  # one answer
        (b"\x81\x82\0\1\0\0\0\0\0\0", "code2-answers0"),  # SERVFAIL
        (b"\x81\x80\0\1\0\0\0\0\0\0", "code0-answers0"),  # the name exists, with no IPv4 address
    ],
)
def test_the_question_of_the_job_reads_what_a_name_server_says(
    reply: bytes, said: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(SPIKE))
    import vyos_ci

    asked: list[bytes] = []

    def serve(server: socket.socket) -> None:
        question, client = server.recvfrom(4096)
        asked.append(question)
        record = b"\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4" + socket.inet_aton("10.21.10.41") if reply[5] else b""
        server.sendto(question[:2] + reply + question[12:] + record, client)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(("127.0.0.1", 0))
        server.settimeout(20)
        thread = threading.Thread(target=serve, args=(server,), daemon=True)
        thread.start()
        done = subprocess.run(
            [sys.executable, "-", "127.0.0.1", "fc-historian.cherrymountain.test", str(server.getsockname()[1])],
            input=vyos_ci.ASK,
            capture_output=True,
            text=True,
            check=True,
        )
        thread.join(20)
    assert re.fullmatch(rf"said {re.escape(said)} \d+\n", done.stdout), done.stdout
    assert asked[0][12:] == b"\x0cfc-historian\x0echerrymountain\x04test\0\0\1\0\1"


def test_the_job_has_each_form_of_command_that_a_router_of_the_range_has(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lab of the job has fewer links and tunnels. A new part of the generator that needs
    more than that would reach a VyOS router first in the range."""
    model.load()
    monkeypatch.setattr(model, "HUB_OPENS", run.hub_opens)
    tunnels = {tunnel.name for tunnel in model.TUNNELS}

    def form(line: str) -> str:
        words = re.sub(r"'[^']*'", "TEXT", line).split()
        return " ".join("X" if word in tunnels or re.search(r"[0-9A-Z]", word) else word for word in words)

    for name, lines in run.commands.items():
        wanted = {form(line) for line in vyos.commands(model.BY_NAME[name], kind=run.kind)}
        assert wanted - {form(line) for line in lines} == set(), name


def test_the_job_saves_no_key(run: Run) -> None:
    lines = [line for metadata in run.metadata.values() for line in metadata["config"]]
    keys = {key for line in lines for _word, key in SECRET.findall(line)}
    assert len(keys) == (2 if run.kind == model.VTI else 8)  # two tunnels: a secret each, or two key pairs each
    saved = {path.name: path.read_text() for path in run.evidence.rglob("*") if path.is_file()}
    assert "scenario.yml" in saved
    assert [name for name, text in saved.items() if any(key in text for key in keys)] == []


def test_the_patch_writes_the_headings_that_the_driver_reads() -> None:
    """The driver finds the commands of the block and of the list by the headings of phenix's template."""
    _, _, template = (ROOT / given("phenix-patch")).read_text().partition("+++ b/src/go/tmpl/templates/vyatta.tmpl\n")
    block, config = re.findall(r"^\+(# -+ .* -+)$", template, re.M)
    source = (SPIKE / "vyos_ci.py").read_text()
    for heading, title in ((block, " BGP -"), (config, " Extra config -")):
        assert title in heading
        assert f'partition("{title}")' in source


def test_the_committed_lists_are_what_the_sketch_writes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.syspath_prepend(str(SPIKE))
    import vyos_sketch

    monkeypatch.setattr(vyos_sketch, "OUT", tmp_path)
    monkeypatch.setattr(vyos_sketch.lab, "PIN", vyos_sketch.lab.PIN)
    vyos_sketch.main()
    written, committed = (
        {path.name: path.read_text() for path in directory.glob("*.set")}
        for directory in (tmp_path, SPIKE / "vyos-sketch")
    )
    assert committed == written, "run spikes/wan-bgp/vyos_sketch.py"

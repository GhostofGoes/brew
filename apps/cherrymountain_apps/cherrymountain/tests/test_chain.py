"""The scenario's user apps, run one after the other as phenix runs them.

Every other stage test runs the cherrymountain app alone. Here each variant's
experiment is built from the committed workflow, topology, and scenario (the
scenario's own app blocks, not the fixture copies), and the real phenix user
apps that the scenario lists run on it in scenario order: configure once, then
pre-start twice, since phenix keeps a start's injections in the stored
experiment and the next start runs on them. The Go ``mirror`` app and phenix's
own apps (startup, ntp, vrouter, soh, scorch) are not run.
"""

from __future__ import annotations

import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest
import yaml
from phenix_apps.apps import AppBase
from phenix_apps.apps.helics.app import Helics
from phenix_apps.apps.otsim.app import OTSim
from phenix_apps.apps.protonuke.app import Protonuke
from phenix_apps.apps.wireguard.app import Wireguard

from cherrymountain_apps.cherrymountain.app import CherryMountain
from cherrymountain_apps.cherrymountain.tests.conftest import ROOT, on_stdin

#: The sites of the fleet (plant/sites.yaml), which are full with parts left out.
SITES: Final[tuple[str, ...]] = ("fr", "ep", "cs", "fc")
#: variant or site -> (workflow file, the branch ``phenix workflow apply`` is given).
VARIANTS: Final[dict[str, tuple[str, str]]] = {
    "ci": ("phenix-ci.yml", "cherrymountain-ci"),
    "lite": ("phenix-lite.yml", "cherrymountain-lite"),
    "full": ("phenix.yml", "cherrymountain-brewery"),
    "ferrofire": ("phenix-ferrofire.yml", "cherrymountain-ferrofire"),
    **{c: (f"phenix-site-{c}.yml", f"cherrymountain-site-{c}") for c in SITES},
}
#: The variants and sites whose field devices are ot-sim devices: the tests on the ``chain``
#: fixture are about what the ot-sim app and this app do together. The ferrofire
#: variant has no ot-sim app and its own test at the end of this file.
OTSIM_VARIANTS: Final[tuple[str, ...]] = tuple(v for v in VARIANTS if v != "ferrofire")
#: The scenario apps that are phenix-apps (Python) user apps.
USER_APPS: Final[dict[str, type[AppBase]]] = {
    "ot-sim": OTSim,
    "cherrymountain": CherryMountain,
    "helics": Helics,
    "protonuke": Protonuke,
    "wireguard": Wireguard,
}
OTSIM_CONFIG: Final[str] = "/etc/ot-sim/config.xml"
#: The federates that a simulation host runs, and the program that starts each one.
FEDERATES: Final[str] = "/etc/cherrymountain/federates"
MEMBER: Final[str] = "/usr/local/bin/cm-federation"
#: What the broker of a site is started with.
BROKER_SETTINGS: Final[str] = "/etc/default/cm-helics-broker"
#: The program ZIPs that the engineer loads again, on the workstation.
EWS_PROGRAMS: Final[str] = "/opt/cherrymountain/ews/programs/"


def load(path: Path, branch: str) -> Any:
    """A config as the workflow stores it: ``${BRANCH_NAME}`` expanded, and the
    injects directory, which the apply copies to /phenix/injects/<branch>,
    read from the repository."""
    text: str = path.read_text(encoding="utf-8").replace("${BRANCH_NAME}", branch)
    return yaml.safe_load(
        text.replace(f"/phenix/injects/{branch}", str(ROOT / "phenix-injects"))
    )


def configs(kind: str, branch: str) -> dict[str, Any]:
    """Every committed config of a kind, by its metadata name."""
    found: dict[str, Any] = {}
    for path in sorted((ROOT / "phenix-configs").glob(f"{kind}*.yml")):
        doc: Any = load(path, branch)
        found[doc["metadata"]["name"]] = doc
    return found


def topology_nodes(name: str, topologies: dict[str, Any]) -> list[Any]:
    """The topology's nodes after its includeTopologies, in phenix's order."""
    spec: Any = topologies[name]["spec"]
    nodes: list[Any] = []
    for included in spec.get("includeTopologies") or []:
        nodes += topology_nodes(included, topologies)
    return nodes + list(spec.get("nodes") or [])


def scenario_apps(name: str, scenarios: dict[str, Any]) -> list[Any]:
    """The scenario's apps, with each ``fromScenario`` app taken from the
    scenario it names, as phenix does."""
    apps: list[Any] = []
    for app in scenarios[name]["spec"]["apps"]:
        source: str | None = app.get("fromScenario")
        if source:
            app = next(
                a for a in scenario_apps(source, scenarios) if a["name"] == app["name"]
            )
        apps.append(app)
    return apps


def experiment(variant: str, base_dir: Path) -> dict[str, Any]:
    wf_file, branch = VARIANTS[variant]
    workflow: Any = load(ROOT / wf_file, branch)["spec"]
    apps: list[Any] = scenario_apps(workflow["scenario"], configs("scenario", branch))
    for app in apps:
        if app["name"] == "cherrymountain":
            app["metadata"]["sourceDir"] = str(ROOT)
    return {
        "apiVersion": "phenix.sandia.gov/v1",
        "kind": "Experiment",
        "metadata": {
            "name": branch,
            "annotations": {
                "topology": workflow["topology"],
                "scenario": workflow["scenario"],
            },
        },
        "spec": {
            "experimentName": branch,
            "baseDir": str(base_dir),
            "defaultBridge": workflow["defaultBridge"],
            "topology": {
                "nodes": topology_nodes(
                    workflow["topology"], configs("topology", branch)
                )
            },
            "scenario": {"apps": apps},
            "vlans": {"aliases": workflow["vlans"], "min": 100, "max": 199},
            "schedules": {},
            "deployMode": "no-headnode",
            "useGREMesh": False,
        },
        "status": {"startTime": "", "schedules": {}, "apps": {}, "vlans": {}},
    }


class Chain:
    """The experiment of one variant or site after configure and two starts, with what
    ``change`` did to it before."""

    def __init__(
        self,
        variant: str,
        base_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        change: Callable[[dict[str, Any]], None] = lambda _: None,
    ) -> None:
        self.variant: str = variant
        #: What a site puts before each hostname.
        self.prefix: str = f"{variant}-" if variant in SITES else ""
        self.generated: Path = ROOT / "plant" / "generated" / ("fleet" if self.prefix else "") / variant
        self.base_dir: Path = base_dir
        # phenix's startup app, which runs before every user app, makes this.
        (base_dir / "startup").mkdir(parents=True)
        self.exp: dict[str, Any] = experiment(variant, base_dir)
        change(self.exp)
        self.order: list[str] = [
            a["name"] for a in self.exp["spec"]["scenario"]["apps"] if a["name"] in USER_APPS
        ]
        self.starts: list[dict[str, Any]] = []
        self._run("configure", monkeypatch)
        for _ in range(2):
            self.start(monkeypatch)

    def start(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """One more start. phenix refuses it when a VM that boots waits for the C2 client
        of one that does not (ValidateC2Delays), so an experiment like that proves nothing."""
        nodes: dict[str, Any] = {
            n["general"]["hostname"]: n for n in self.exp["spec"]["topology"]["nodes"]
        }
        off: set[str] = {name for name, n in nodes.items() if n["general"].get("do_not_boot")}
        for name in nodes.keys() - off:
            waits: set[str] = {c["hostname"] for c in (nodes[name].get("delay") or {}).get("c2") or []}
            assert not waits & off, f"{self.variant}: {name} waits for {waits & off}"
        self._run("pre-start", monkeypatch)
        self.starts.append(json.loads(json.dumps(self.exp)))

    def _run(self, stage: str, monkeypatch: pytest.MonkeyPatch) -> None:
        for name in self.order:
            monkeypatch.setattr(sys, "stdin", io.StringIO(on_stdin(self.exp)))
            app: AppBase = USER_APPS[name](name, stage)
            try:
                app.execute_stage()
            except SystemExit as ex:  # AppBase logs the error, then exits 1
                raise AssertionError(
                    f"{self.variant}: the {name} app failed its {stage} stage"
                ) from ex
            # What phenix reads back from the app's standard output.
            self.exp = json.loads(app.experiment.to_json())

    def nodes(self, start: int = -1) -> dict[str, Any]:
        return {
            n["general"]["hostname"]: n
            for n in self.starts[start]["spec"]["topology"]["nodes"]
        }

    def app(self, name: str, start: int = -1) -> Any:
        return next(
            a for a in self.starts[start]["spec"]["scenario"]["apps"] if a["name"] == name
        )

    def injections(self, start: int = -1) -> dict[str, list[tuple[str, str, str]]]:
        return {
            host: sorted(
                (i["src"], i["dst"], i.get("permissions") or "")
                for i in node.get("injections") or []
            )
            for host, node in self.nodes(start).items()
        }

    def federate_hosts(self) -> dict[str, int]:
        """hostname -> its ``helics/federate`` fed-count."""
        return {
            host: sum(c.get("fed-count", 1) for c in node["annotations"]["helics/federate"])
            for host, node in self.nodes().items()
            if (node.get("annotations") or {}).get("helics/federate")
        }


@pytest.fixture(scope="module", params=sorted(OTSIM_VARIANTS))
def chain(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Any:
    with pytest.MonkeyPatch.context() as monkeypatch:
        yield Chain(
            request.param, tmp_path_factory.mktemp(request.param) / "exp", monkeypatch
        )


def test_the_scenario_orders_the_apps_as_they_depend_on_each_other(chain: Chain) -> None:
    """ot-sim renders config.xml and annotates its I/O federates, this app
    builds on both and rekeys WireGuard, helics counts every annotation, and
    wireguard renders the new keys. A site has no helics app: this app starts its
    broker."""
    order: list[str] = chain.order
    assert order.index("ot-sim") < order.index("cherrymountain")
    if chain.prefix:
        assert "helics" not in order
    else:
        assert order.index("cherrymountain") < order.index("helics")
    if "wireguard" in order:
        assert order.index("cherrymountain") < order.index("wireguard")


def test_every_start_leaves_injections_minimega_can_use(chain: Chain) -> None:
    """Each source exists, no node gets two files for one destination, and no
    source is injected with two modes (phenix sets the mode on the source
    itself and refuses the start otherwise: CheckInjectionModes)."""
    for start in (0, 1):
        modes: dict[str, set[str]] = {}
        for host, injects in chain.injections(start).items():
            dsts: Counter[str] = Counter(dst for _, dst, _ in injects)
            twice: list[str] = [dst for dst, count in dsts.items() if count > 1]
            assert not twice, (chain.variant, start, host, twice)
            for src, dst, mode in injects:
                assert Path(src).is_file(), (chain.variant, start, host, dst)
                if mode:
                    modes.setdefault(src, set()).add(mode)
        clash: dict[str, set[str]] = {s: m for s, m in modes.items() if len(m) > 1}
        assert not clash, (chain.variant, start, clash)


def test_a_second_start_changes_nothing(chain: Chain) -> None:
    assert chain.injections(1) == chain.injections(0)
    assert chain.nodes(1).keys() == chain.nodes(0).keys()
    for host, node in chain.nodes(1).items():
        assert node.get("annotations") == chain.nodes(0)[host].get("annotations"), host


def broker_waits_for(chain: Chain) -> list[int]:
    """The federates that the first root broker waits for: the helics app's, or at a site
    of the fleet this app's."""
    if chain.prefix:
        hub: str = f"{chain.prefix}sim-ctl"
        (settings,) = [src for src, dst, _ in chain.injections()[hub] if dst == BROKER_SETTINGS]
        found = re.findall(r"^CM_BROKER_FEDERATES=(\d+)$", Path(settings).read_text(), re.MULTILINE)
    else:
        found = re.findall(r"-f(\d+)\b", (chain.base_dir / "helics" / "sim-ctl-broker.sh").read_text())
    return [int(n) for n in found]


def health_test(chain: Chain, name: str) -> str:
    """The script of one of the health tests that this app gives sim-ctl."""
    (hub,) = [h for h in chain.app("cherrymountain")["hosts"] if h["hostname"] == f"{chain.prefix}sim-ctl"]
    (script,) = [t["testScript"] for t in hub["metadata"]["sohProfile"]["customTests"] if t["name"] == name]
    return str(script)


def test_the_broker_waits_for_every_federate_the_apps_annotated(chain: Chain) -> None:
    """The helics app starts the root broker on sim-ctl for the sum of the
    ``helics/federate`` annotations: this app's on the sim nodes and on the
    BACnet controllers, and the ot-sim app's on every device it gives an I/O
    module. Those are the devices whose config.xml, as it lands on the node,
    has an I/O module. The SoH check on sim-ctl asks for the same hosts. At a site
    this app starts the broker, for as many federates as plantgen counts."""
    feds: dict[str, int] = chain.federate_hosts()
    assert broker_waits_for(chain) == [sum(feds.values())]

    otsim: Any = chain.app("ot-sim")
    io_modules: set[str] = set()
    for host in otsim["hosts"]:
        (config,) = [src for src, dst, _ in chain.injections()[host["hostname"]] if dst == OTSIM_CONFIG]
        if ET.parse(config).getroot().find("io") is not None:
            io_modules.add(host["hostname"])
    sims: set[str] = {h for h in feds if h.startswith(f"{chain.prefix}sim-")}
    assert io_modules
    assert sims
    assert set(feds) == sims | io_modules

    assert f"want={len(feds)}\n" in health_test(chain, "helics-federates-connected")


def leave_out(exp: dict[str, Any], host: str) -> dict[str, Any]:
    """Set the VM not to boot, and take it off the lists of those that wait for it."""
    nodes: list[dict[str, Any]] = exp["spec"]["topology"]["nodes"]
    for node in nodes:
        delay: dict[str, Any] = node.get("delay") or {}
        if delay.get("c2"):
            delay["c2"] = [c for c in delay["c2"] if c["hostname"] != host]
    (node,) = [n for n in nodes if n["general"]["hostname"] == host]
    node["general"]["do_not_boot"] = True
    return node


@pytest.mark.parametrize("variant", ["full", "cs"])
def test_the_health_check_follows_a_vm_that_is_switched_off_or_on_between_two_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variant: str
) -> None:
    """The phenix page can do that to a stopped experiment, and phenix does not run
    configure again. The broker followed, and the wanted number of hosts did not: the check
    stayed red, or it stayed green with a host lost."""
    chain = Chain(variant, tmp_path / "exp", monkeypatch)
    whole: int = len(chain.federate_hosts())
    assert f"want={whole}\n" in health_test(chain, "helics-federates-connected")
    building: str = f"{chain.prefix}sim-building"
    node: dict[str, Any] = leave_out(chain.exp, building)
    chain.start(monkeypatch)
    assert f"want={whole - 1}\n" in health_test(chain, "helics-federates-connected")
    # The app gave back a new experiment.
    (node,) = [n for n in chain.exp["spec"]["topology"]["nodes"] if n["general"]["hostname"] == building]
    node["general"]["do_not_boot"] = False
    chain.start(monkeypatch)
    assert f"want={whole}\n" in health_test(chain, "helics-federates-connected")


@pytest.mark.parametrize("variant", ["full", *SITES])
def test_nothing_waits_for_a_federate_that_is_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variant: str
) -> None:
    """A device that does not boot, and a simulation host with a shorter list of
    federates. The helics app counts neither, and the broker of a site is no different:
    it waited for them for good, and the plant never started. The two health checks of
    the federation do not miss them either."""
    prefix: str = f"{variant}-" if variant in SITES else ""

    def change(exp: dict[str, Any]) -> None:
        leave_out(exp, f"{prefix}bas-vent")
        (app,) = [a for a in exp["spec"]["scenario"]["apps"] if a["name"] == "cherrymountain"]
        (host,) = [h for h in app["hosts"] if h["hostname"] == f"{prefix}sim-process"]
        host["metadata"]["federates"] = ["cellar", "utilities"]

    chain = Chain(variant, tmp_path / "exp", monkeypatch, change)
    helics: Any = json.loads((chain.generated / "helics.json").read_text())
    out: set[str] = {n for n, f in helics["federates"].items() if f["host"] == f"{prefix}sim-process"}
    out = {f"{prefix}bas-vent", *(out - {"cellar", "utilities"})}
    assert len(out) >= 2
    assert broker_waits_for(chain) == [helics["federate_count"] - len(out)]
    hub: dict[str, str] = {dst: src for src, dst, _ in chain.injections()[f"{prefix}sim-ctl"]}
    assert f"CM_FEDERATION_ABSENT={','.join(sorted(out))}\n" in Path(hub["/etc/default/cm-federation"]).read_text()
    # sim-process still runs two, so only the device is one host less.
    whole: int = len(chain.federate_hosts())
    assert f"want={whole - 1}\n" in health_test(chain, "helics-federates-connected")


@pytest.mark.parametrize("variant", ["full", "fc"])
def test_a_device_without_its_disk_image_is_not_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variant: str
) -> None:
    """At a start, phenix sets a node whose disk image is missing not to boot, and notes
    why. The broker does not wait for it, but nobody left it out: the health checks of the
    federation must say that it is missing."""
    device: str = f"{variant}-bas-vent" if variant in SITES else "bas-vent"

    def change(exp: dict[str, Any]) -> None:
        node = leave_out(exp, device)
        node["annotations"] = {"phenix/do-not-boot-reason": "missing disk image"}

    chain = Chain(variant, tmp_path / "exp", monkeypatch, change)
    helics: Any = json.loads((chain.generated / "helics.json").read_text())
    assert broker_waits_for(chain) == [helics["federate_count"] - 1]
    hub: dict[str, str] = {dst: src for src, dst, _ in chain.injections()[f"{chain.prefix}sim-ctl"]}
    assert "CM_FEDERATION_ABSENT=\n" in Path(hub["/etc/default/cm-federation"]).read_text()
    assert f"want={len(chain.federate_hosts())}\n" in health_test(chain, "helics-federates-connected")


def health_checks(chain: Chain, listed: str, profiled: str) -> dict[str, list[Any]]:
    """What the soh app runs on each host: its own metadata and every app's sohProfile."""
    checks: dict[str, list[Any]] = {
        host: list(entries)
        for host, entries in (chain.app("soh")["metadata"].get(listed) or {}).items()
    }
    for app in chain.starts[-1]["spec"]["scenario"]["apps"]:
        for host in app.get("hosts") or []:
            profile: Any = (host.get("metadata") or {}).get("sohProfile") or {}
            checks.setdefault(host["hostname"], []).extend(profile.get(profiled) or [])
    return checks


def test_no_host_has_two_health_tests_of_one_name(chain: Chain) -> None:
    """phenix writes a custom test's script to ``<host>-<name>``, so of two with one name
    the second runs for both. In ci, a healthy range then failed one of them half the time."""
    for host, tests in health_checks(chain, "hostCustomTests", "customTests").items():
        names: Counter[str] = Counter(t["name"] for t in tests)
        assert not [n for n, count in names.items() if count > 1], (chain.variant, host)


def test_the_health_check_looks_for_processes_that_an_ot_sim_device_runs(chain: Chain) -> None:
    """The check of the BACnet controllers named a module that ot-sim does not have, so they
    failed in every healthy range. ot-sim's CPU module starts the commands of config.xml."""
    checks: dict[str, list[Any]] = health_checks(chain, "hostProcesses", "processes")
    for host in chain.app("ot-sim")["hosts"]:
        name: str = host["hostname"]
        (config,) = [src for src, dst, _ in chain.injections()[name] if dst == OTSIM_CONFIG]
        commands: list[str] = ["ot-sim-cpu-module"]
        for module in ET.parse(config).getroot().iter("module"):
            # A member of the federation starts the I/O module, which it finds on its
            # PATH. The member stays while the module is down, so no pattern may match it.
            member, runs, command = (module.text or "").rpartition(" -- ")
            commands.append(f"/opt/otsim-venv/bin/{command}" if runs else command)
            assert not runs or not [p for p in checks[name] if re.search(p, f"{member} -- {command}")]
        assert checks[name], (chain.variant, name)
        for pattern in checks[name]:
            assert any(re.search(pattern, c) for c in commands), (chain.variant, name, pattern)


def test_every_ot_sim_device_keeps_one_config(chain: Chain) -> None:
    """A device with the telnet module (relay-main) and a BACnet controller
    get this app's copy of the ot-sim app's config.xml with the modules that
    app cannot render; the others run the modules of the ot-sim app's own."""
    cm: dict[str, Any] = {
        h["hostname"]: h["metadata"] for h in chain.app("cherrymountain")["hosts"]
    }
    for host in chain.app("ot-sim")["hosts"]:
        name: str = host["hostname"]
        sources: list[str] = [
            src for src, dst, _ in chain.injections()[name] if dst == OTSIM_CONFIG
        ]
        assert len(sources) == 1, (chain.variant, name)
        root: ET.Element = ET.parse(sources[0]).getroot()
        rendered: ET.Element = ET.parse(
            chain.base_dir / "ot-sim" / f"{name}.xml"
        ).getroot()
        modules: list[str | None] = [m.get("name") for m in root.iter("module")]
        expected: list[str | None] = [m.get("name") for m in rendered.iter("module")]
        if (cm.get(name) or {}).get("telnet"):
            assert modules == [*expected, "telnet"], (chain.variant, name)
            assert len(root.findall("telnet")) == 1
        elif "bacnet" in host["metadata"]:
            assert modules == [*expected, "i/o", "bacnet"], (chain.variant, name)
            assert len(root.findall("io")) == 1
            assert len(root.findall("bacnet")) == 1
        else:
            assert modules == expected, (chain.variant, name)


def test_every_federate_is_a_member_of_the_federation(chain: Chain) -> None:
    """One federate that nobody starts again leaves the whole plant without values
    (DESIGN.md 15.9). plantgen's helics.json names all of them."""
    helics: dict[str, Any] = json.loads((chain.generated / "helics.json").read_text())
    hub: str = helics["broker"]["address"]
    members: list[str] = []
    for host, injections in chain.injections().items():
        files: dict[str, tuple[str, str]] = {dst: (src, mode) for src, dst, mode in injections}
        found: list[str] = []
        if FEDERATES in files:
            found += Path(files[FEDERATES][0]).read_text().split()
        if OTSIM_CONFIG in files:
            root: ET.Element = ET.parse(files[OTSIM_CONFIG][0]).getroot()
            for module in root.iterfind("cpu/module[@name='i/o']"):
                name = root.findtext("io/federate-name") or ""
                assert module.text == (
                    f"/usr/bin/python3 -I {MEMBER} member --coordinator {hub} {name}"
                    " -- ot-sim-io-module {{config_file}}"
                ), (chain.variant, host)
                assert root.findtext("io/broker-endpoint") == hub, (chain.variant, host)
                found.append(name)
        coordinator: bool = host == helics["broker"]["host"]
        assert (MEMBER in files) is (bool(found) or coordinator), (chain.variant, host)
        if MEMBER in files:
            assert files[MEMBER][1] == "0755", (chain.variant, host)
        assert ("/etc/systemd/system/cm-federation.service" in files) is coordinator
        members += found
    named: list[str] = list(helics["federates"])
    named += [f["federate_name"] for f in helics["io_federates"].values()]
    assert sorted(members) == sorted(named)
    assert len(members) == helics["federate_count"]


def test_the_workstation_has_the_program_that_the_plc_runs(chain: Chain) -> None:
    """cm_plc_tool.py uploads the ZIP as it is, with its plugin configs in conf/. Those of
    another plant poll the remote I/O of that plant: the PLC then reports that it runs, and
    has no I/O. The second start finds this app's own ZIP on the node, not the topology's."""
    if f"{chain.prefix}ews" not in chain.nodes():
        assert chain.variant in {"ci", "fc"}
        return
    # In lite, the workstation has full's ZIP: the same code, with another hash.
    hashed: set[str] = {"debug_map.json", "defines.h"} if chain.variant == "lite" else set()
    runs: str = "/opt/cherrymountain/openplc/"
    for start in (0, 1):
        injects: dict[str, list[tuple[str, str, str]]] = chain.injections(start)
        plc: dict[str, str] = {dst: src for src, dst, _ in injects[f"{chain.prefix}plc-cellar"]}
        ((source, dst, mode),) = [i for i in injects[f"{chain.prefix}ews"] if i[1].startswith(EWS_PROGRAMS)]
        # The vendor's and the staff's accounts read it.
        assert (dst, mode) == (f"{EWS_PROGRAMS}plc-cellar.zip", "0644")
        with zipfile.ZipFile(source) as ours, zipfile.ZipFile(plc[f"{runs}plc-cellar.zip"]) as theirs:
            conf: dict[str, Any] = {n: json.loads(ours.read(n)) for n in ours.namelist() if n.startswith("conf/")}
            assert conf == {
                dst.removeprefix(runs): json.loads(Path(src).read_text())
                for dst, src in plc.items()
                if dst.startswith(f"{runs}conf/")
            }, (chain.variant, start)
            program: list[str] = [n for n in theirs.namelist() if not n.startswith("conf/")]
            assert [n for n in ours.namelist() if n not in conf] == program
            assert not [n for n in program if n not in hashed and ours.read(n) != theirs.read(n)]


def registers(root: ET.Element) -> set[tuple[str | None, str | None, str | None]]:
    """The Modbus registers of a config.xml, or of one client in it: space, number, tag."""
    return {(r.get("type"), r.findtext("address"), r.findtext("tag")) for r in root.iter("register")}


def test_every_modbus_register_has_the_number_that_the_plcs_poll(chain: Chain) -> None:
    """The ot-sim app counts the points of a device in the order in which phenix hands
    it the keys, which is alphabetical. A PLC polled the pressure of a fermenter then
    and read its gravity."""
    generated: Path = chain.generated
    points: dict[str, str] = {
        t["name"]: f"{t['device']}.{t['point']}"
        for t in json.loads((generated / "tags.json").read_text())["tags"]
        if t.get("device")
    }
    polled: dict[str, set[tuple[str | None, str | None, str | None]]] = {}
    for r in json.loads((generated / "registers.json").read_text())["registers"]:
        if r["rio"]:
            polled.setdefault(r["rio"], set()).add((r["rio_space"], str(r["master_offset"]), points[r["tag"]]))
    otherwise: int = 0
    for name, wanted in polled.items():
        (config,) = [src for src, dst, _ in chain.injections()[name] if dst == OTSIM_CONFIG]
        assert registers(ET.parse(config).getroot()) == wanted, (chain.variant, name)
        otherwise += registers(ET.parse(chain.base_dir / "ot-sim" / f"{name}.xml").getroot()) != wanted
    assert otherwise, "the ot-sim app counts as plantgen does, so number_registers can go"


#: The outputs of the utility on the DER gateway (DESIGN.md 7.5): type, DNP3 index, tag.
UTILITY_OUTPUTS: Final[set[tuple[str | None, str | None, str | None]]] = {
    ("binary", "4", "pv-inverter.enable"),
    ("binary", "5", "bess-pcs.enable"),
    ("analog", "1", "pv-inverter.utility_limit_pct"),
    ("analog", "3", "bess-pcs.utility_p_sp_kw"),
}


def test_a_dnp3_command_reaches_the_points_of_the_utility_only(chain: Chain) -> None:
    """The ot-sim app gives the DER gateway every register of the power devices, so a
    DNP3 command could trip the main breaker. Neither the outstation nor the Modbus
    clients behind it know such a point now, and the DERMS has none to operate. What
    stays has the index of plantgen's map, and the register that the device has it in."""
    generated: Path = chain.generated

    def points(station: ET.Element, direction: str) -> set[tuple[str | None, str | None, str | None]]:
        return {(p.get("type"), p.findtext("address"), p.findtext("tag")) for p in station.iter(direction)}

    for device, element in (("rtu-der", "outstation"), ("utility-derms", "master")):
        name: str = chain.prefix + device
        if name not in chain.nodes():
            # ci has no power area, and neither have two of the sites. No site has the utility.
            assert chain.variant in {"ci", "cs", "fc"} or (chain.prefix and device == "utility-derms")
            continue
        (config,) = [src for src, dst, _ in chain.injections()[name] if dst == OTSIM_CONFIG]
        root, own = ET.parse(config).getroot(), ET.parse(chain.base_dir / "ot-sim" / f"{name}.xml").getroot()
        (station,), (own_station,) = list(root.iter(element)), list(own.iter(element))
        assert points(station, "output") == UTILITY_OUTPUTS, (chain.variant, name)
        kinds = {"ai": "analog", "bi": "binary"}
        listed = json.loads((generated / f"dnp3/{chain.prefix}rtu-der.json").read_text())["points"]
        assert points(station, "input") == {
            (kinds[p["kind"]], str(p["index"]), p["tag"]) for p in listed if p["kind"] in kinds
        }, (chain.variant, name)
        own_outputs = {tag for _, _, tag in points(own_station, "output")}
        assert "relay-main.trip" in own_outputs, "the ot-sim app leaves it out itself"
        if device == "rtu-der":
            for client in root.findall("modbus[@mode='client']"):
                upstream = (client.get("name") or "").removeprefix("modbus-client-")
                (polled,) = [src for src, dst, _ in chain.injections()[upstream] if dst == OTSIM_CONFIG]
                assert registers(client) <= registers(ET.parse(polled).getroot()), upstream
            writable = {tag for kind, _, tag in registers(root) if kind in ("coil", "holding")}
            assert writable == {tag for _, _, tag in UTILITY_OUTPUTS}
            readable = {tag for _, _, tag in points(station, "input")}
            assert {tag for *_, tag in registers(root)} == writable | readable


def test_a_start_after_a_changed_setting_leaves_no_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """phenix keeps a start's injections in the stored experiment. Settings that
    were edited there must take effect at the next start, or the MGMT policy
    and the Wazuh enrollment password stay on hosts that should not have them."""
    chain = Chain("full", tmp_path / "exp", monkeypatch)
    own = str(chain.base_dir / "cherrymountain")
    before = chain.injections()
    md: Any = next(
        a for a in chain.exp["spec"]["scenario"]["apps"] if a["name"] == "cherrymountain"
    )["metadata"]
    agent: str = md["wazuh"]["agents"].pop()
    md["mgmt"] = {**(md.get("mgmt") or {}), "enabled": False}
    chain._run("pre-start", monkeypatch)
    chain.starts.append(chain.exp)
    after = chain.injections()
    assert "/etc/default/cm-wazuh-agent" in {dst for _, dst, _ in before[agent]}
    assert "/etc/default/cm-wazuh-agent" not in {dst for _, dst, _ in after[agent]}
    manifest: dict[str, list[str]] = json.loads(Path(own, "injections.json").read_text())
    ours: dict[str, set[str]] = {
        host: {dst for src, dst, _ in injects if src.startswith(own)}
        for host, injects in after.items()
    }
    assert {h: d for h, d in ours.items() if d} == {h: set(d) for h, d in manifest.items()}
    assert not any("/etc/cherrymountain/nftables-mgmt.nft" in d for d in ours.values())


def wireguard_keys(chain: Chain) -> dict[str, str]:
    """hostname -> the private key in the config the wireguard app rendered."""
    keys: dict[str, str] = {}
    for host in chain.app("wireguard")["hosts"]:
        conf: str = (
            chain.base_dir / "startup" / f"{host['hostname']}-wireguard.conf"
        ).read_text()
        keys[host["hostname"]] = re.findall(r"PrivateKey = (\S+)", conf)[0]
    return keys


def test_deleting_wireguard_json_rotates_the_keys_at_the_next_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stop and start runs pre-start only (DESIGN.md 15.9)."""
    chain = Chain("full", tmp_path / "exp", monkeypatch)
    store: Path = chain.base_dir / "cherrymountain" / "wireguard.json"
    first = wireguard_keys(chain)
    chain._run("pre-start", monkeypatch)
    assert wireguard_keys(chain) == first
    store.unlink()
    chain._run("pre-start", monkeypatch)
    second = wireguard_keys(chain)
    assert json.loads(store.read_text()) == second
    assert first.keys() == second.keys()
    assert not set(first.values()) & set(second.values())


def test_wireguard_renders_the_keys_this_app_generated(chain: Chain) -> None:
    """configure replaces the scenario's committed keys; the wireguard app,
    which runs later, renders them, and each peer still names the other end."""
    if "wireguard" not in chain.order:
        pytest.skip(f"the {chain.variant} variant has no wireguard app")
    sys.path.insert(0, str(ROOT / "tools" / "plantgen"))
    try:
        from plantgen.wgkeys import public_key
    finally:
        sys.path.remove(str(ROOT / "tools" / "plantgen"))

    committed: Any = yaml.safe_load(
        (ROOT / "phenix-configs" / f"scenario-{chain.variant}.yml").read_text()
    )
    old: set[str] = {
        h["metadata"]["interface"]["private_key"]
        for a in committed["spec"]["apps"]
        if a["name"] == "wireguard"
        for h in a["hosts"]
    }
    private: dict[str, str] = {}
    peers: dict[str, list[str]] = {}
    for host in chain.app("wireguard")["hosts"]:
        conf: str = (
            chain.base_dir / "startup" / f"{host['hostname']}-wireguard.conf"
        ).read_text()
        private[host["hostname"]] = re.findall(r"PrivateKey = (\S+)", conf)[0]
        peers[host["hostname"]] = re.findall(r"PublicKey = (\S+)", conf)
    assert len(private) == 2
    assert not old & set(private.values())
    public: dict[str, str] = {h: public_key(k) for h, k in private.items()}
    for host, named in peers.items():
        others: list[str] = [public[h] for h in public if h != host]
        assert named == others, host
    stored: Any = json.loads((chain.base_dir / "cherrymountain" / "wireguard.json").read_text())
    assert stored == private


def test_the_ferrofire_variant_starts_the_broker_for_its_device(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ferrofire scenario has no ot-sim app (docs/range/ferrofire.md): this app
    annotates rio-cellar, the helics app counts it with sim-process, and the
    node keeps the two files the topology injects, start after start."""
    chain: Chain = Chain("ferrofire", tmp_path / "exp", monkeypatch)
    assert chain.order == ["cherrymountain", "helics"]
    assert chain.federate_hosts() == {"sim-process": 1, "rio-cellar": 1}
    script: str = (chain.base_dir / "helics" / "sim-ctl-broker.sh").read_text()
    assert re.findall(r"-f(\d+)\b", script) == ["2"], script
    assert chain.injections(1) == chain.injections(0)
    rio: dict[str, str] = {dst: src for src, dst, _ in chain.injections()["rio-cellar"]}
    assert OTSIM_CONFIG not in rio
    generated: Path = ROOT / "plant" / "generated" / "ferrofire" / "ferrofire" / "rio-cellar"
    for name in ("config.xml", "helics.json"):
        assert Path(rio[f"/etc/ferrofire/{name}"]).read_bytes() == (generated / name).read_bytes()

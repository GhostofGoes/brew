"""Every SCORCH run of the full scenario takes back what it changed.

The runs are those of ``scenario-full.yml``. The real components of phenix-apps
and of this package run their stages, as phenix orders them, against a stand-in
for minimega and for the plant that keeps what is impaired, captured, and open.
"""

from __future__ import annotations

import io
import itertools
import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from phenix_apps.apps.scorch import ComponentBase
from phenix_apps.apps.scorch.pcap import pcap
from phenix_apps.apps.scorch.qos.qos import QoS

from cherrymountain_apps.plantevent.plantevent import PlantEvent

REPO: Path = Path(__file__).parents[4]
SCENARIO: Path = REPO / "topology" / "phenix-configs" / "scenario-full.yml"
EXPERIMENT: Path = (
    REPO
    / "apps/cherrymountain_apps/cherrymountain/tests/fixtures/experiment-full.json"
)
#: The components that change something outside the VMs. The others wait, check, or copy files.
COMPONENTS: dict[str, Callable[[], ComponentBase]] = {
    "qos": QoS,
    "pcap": pcap.PCAP,
    "plantevent": PlantEvent,
}
SCORCH: dict[str, Any] = next(
    app
    for app in yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))["spec"]["apps"]
    if app["name"] == "scorch"
)
TYPES: dict[str, str] = {c["name"]: c["type"] for c in SCORCH["metadata"]["components"]}
RUNS: list[dict[str, Any]] = SCORCH["metadata"]["runs"]


class Range:
    """What a run can leave behind, with minimega's commands that change it."""

    def __init__(self) -> None:
        #: (VM, interface) -> the qos of the interface, as ``vm info`` shows it
        self.qos: dict[tuple[str, int], dict[str, str]] = {}
        #: capture ID -> (interface, file)
        self.captures: dict[str, tuple[str, str]] = {}
        self.breaker_open: bool = False
        self.brews: list[str] = []
        self.battery_dead: bool = False
        self.events: list[str] = []
        self.ids: Iterator[int] = itertools.count()

    def vm_info(self) -> list[dict[str, Any]]:
        shown: dict[str, list[str]] = {}
        for (vm, interface), qos in self.qos.items():
            text: str = " ".join(f"{key} {value}" for key, value in qos.items())
            shown.setdefault(vm, []).append(f"{interface}: {text}")
        return [
            {
                "Host": "head",
                "Header": ["name", "qos"],
                "Tabular": [[vm, f"[{', '.join(qos)}]"] for vm, qos in shown.items()],
            }
        ]

    def qos_add_loss(self, vm: str, interface: int, loss: str) -> None:
        self.qos.setdefault((vm, interface), {})["loss"] = loss

    def qos_add_delay(self, vm: str, interface: int, delay: str) -> None:
        self.qos.setdefault((vm, interface), {})["delay"] = delay

    def clear_qos(self, vm: str, interface: int) -> None:
        self.qos.pop((vm, interface), None)

    def echo(self, text: str) -> list[dict[str, str]]:
        return [{"Host": "head", "Response": text}]

    def capture(self) -> list[dict[str, Any]]:
        return [
            {
                "Host": "head",
                "Header": ["interface", "id", "path"],
                "Tabular": [[vm, id_, path] for id_, (vm, path) in self.captures.items()],
            }
        ]

    def capture_pcap_filter(self, bpf: str) -> None: ...

    def capture_pcap_snaplen(self, snaplen: int) -> None: ...

    def capture_pcap_vm(self, vm: str, interface: int, path: str) -> None:
        self.captures[str(next(self.ids))] = (f"{vm}:{interface}", path)
        Path(path).touch()

    def capture_pcap_delete_id(self, id_: str) -> None:
        del self.captures[id_]

    def post(self, event: dict[str, Any]) -> dict[str, Any]:
        self.events.append(event["event"])
        if event["event"] == "utility-breaker":
            self.breaker_open = event["action"] == "open"
        if event["event"] == "start-batch":
            self.brews += [event.get("batch_id", "")] * event["brews"]
        if event["event"] == "withdraw-batch":
            self.brews = [brew for brew in self.brews if brew != event["batch_id"]]
        if event["event"] == "gas-detection":
            self.battery_dead = event["action"] == "battery-fail"
        return {"accepted": True}

    @property
    def left(self) -> list[Any]:
        events: list[str] = ["utility breaker"] * self.breaker_open + ["dead battery"] * self.battery_dead
        return [*self.qos, *self.captures.values(), *events, *self.brews]


@pytest.fixture
def plant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Range:
    state = Range()
    # Of somebody else, on interfaces that packaging-shift uses too
    state.captures["ui"] = ("plc-packaging:1", "/phenix/images/ui.pcap")
    state.qos["rio-packaging", 0] = {"rate": "10mbit"}
    monkeypatch.setenv("PHENIX_FILES_DIR", str(tmp_path))
    monkeypatch.setattr(ComponentBase, "mm", property(lambda self: state), raising=False)
    monkeypatch.setattr(pcap.PCAP, "_check_commands_available", lambda self: None)
    monkeypatch.setattr(
        pcap.utils, "pcap_capinfos", lambda path: {"File type": "Wireshark/... - pcapng"}
    )
    module = "cherrymountain_apps.plantevent.plantevent"
    monkeypatch.setattr(PlantEvent, "_endpoint", lambda self: "http://127.0.0.1:1")
    monkeypatch.setattr(f"{module}.time.sleep", lambda seconds: None)
    monkeypatch.setattr(f"{module}.simctl.EventApi.health", lambda self: {"status": "ok"})
    monkeypatch.setattr(
        f"{module}.simctl.EventApi.post_event", lambda self, event: state.post(event)
    )
    return state


def run_stage(
    monkeypatch: pytest.MonkeyPatch, run: int, stage: str, names: list[str]
) -> None:
    """Runs the components ``names`` as phenix does: one process each, the stage and the
    component's name as arguments, the experiment on stdin."""
    experiment: dict[str, Any] = json.loads(EXPERIMENT.read_text(encoding="utf-8"))
    experiment["spec"]["scenario"]["apps"] = [SCORCH]
    # qos keeps the record of what it set there
    experiment["spec"]["baseDir"] = os.environ["PHENIX_FILES_DIR"]
    for name in names:
        if TYPES[name] not in COMPONENTS:
            continue
        monkeypatch.setattr("sys.argv", ["component", stage, name, str(run), "0", "0"])
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(experiment)))
        COMPONENTS[TYPES[name]]()


runs = pytest.mark.parametrize("run", range(len(RUNS)), ids=[r["name"] for r in RUNS])


@runs
def test_the_cleanup_stage_alone_undoes_a_run(
    run: int, plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``phenix experiment scorch --cleanup``, for a run that phenix did not end itself. It
    refuses a run without cleanup components."""
    before: list[Any] = plant.left
    for steps in range(len(RUNS[run]["start"]) + 1):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"][:steps])
        if plant.left != before:
            run_stage(monkeypatch, run, "cleanup", RUNS[run].get("cleanup") or [])
        assert plant.left == before, f"ended after {RUNS[run]['start'][:steps]}"


@runs
def test_a_run_that_fails_or_is_canceled_is_undone_by_its_stop_stage(
    run: int, plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure and a cancel end the start stage, and phenix goes on with stop and cleanup."""
    before: list[Any] = plant.left
    for steps in range(len(RUNS[run]["start"]) + 1):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"][:steps])
        run_stage(monkeypatch, run, "stop", RUNS[run]["stop"])
        assert plant.left == before, f"ended after {RUNS[run]['start'][:steps]}"
        # The captures and the qos are gone already: that is not an error.
        run_stage(monkeypatch, run, "cleanup", RUNS[run].get("cleanup") or [])
        assert plant.left == before


def test_the_tests_see_what_the_runs_change(
    plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    for run in range(len(RUNS)):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"])
    assert plant.qos["plc-packaging", 1] == {"loss": "1.0", "delay": "50ms"}
    assert len(plant.captures) > 4
    assert plant.events.count("utility-breaker") == 4  # two runs open it and close it
    assert plant.battery_dead  # the run's stop stage has the new battery
    assert plant.brews == ["baseline-brew-day"] * 2

"""Every SCORCH run of the full scenario takes back what it changed.

The runs are those of ``scenario-full.yml``. The real components of phenix-apps
and of this package run their stages, as phenix orders them, against a stand-in
for minimega and for the plant that keeps what is impaired, captured, and open.
"""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from phenix_apps.apps.scorch import ComponentBase
from phenix_apps.apps.scorch.pcap import pcap
from phenix_apps.apps.scorch.qos.qos import QoS

from cherrymountain_apps.plantevent.plantevent import PlantEvent
from cherrymountain_apps.undo.undo import Undo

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
    "undo": Undo,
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
        self.impaired: set[tuple[str, int]] = set()
        self.captured: set[tuple[str, int]] = set()
        self.breaker_open: bool = False
        self.brews: list[str] = []
        self.battery_dead: bool = False
        self.events: list[str] = []

    def qos_add_loss(self, vm: str, interface: int, loss: float) -> None:
        self.impaired.add((vm, interface))

    def qos_add_delay(self, vm: str, interface: int, delay: str) -> None:
        self.impaired.add((vm, interface))

    def clear_qos(self, vm: str, interface: int) -> None:
        self.impaired.discard((vm, interface))

    def capture_pcap_filter(self, bpf: str) -> None: ...

    def capture_pcap_snaplen(self, snaplen: int) -> None: ...

    def capture_pcap_vm(self, vm: str, interface: int, path: str) -> None:
        self.captured.add((vm, interface))
        Path(path).touch()

    def capture_pcap_delete_vm(self, vm: str, interface: int) -> None:
        if (vm, interface) not in self.captured:
            raise RuntimeError(f"no capture on interface {interface} of VM {vm}")
        self.captured.remove((vm, interface))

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
        return [*self.impaired, *self.captured, *events, *self.brews]


@pytest.fixture
def plant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Range:
    state = Range()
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
    for name in names:
        if TYPES[name] not in COMPONENTS:
            continue
        monkeypatch.setattr("sys.argv", ["component", stage, name, str(run), "0", "0"])
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(experiment)))
        COMPONENTS[TYPES[name]]()


runs = pytest.mark.parametrize("run", range(len(RUNS)), ids=[r["name"] for r in RUNS])


@runs
def test_a_canceled_run_is_undone_by_its_cleanup_stage(
    run: int, plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    """phenix runs no stop component of a canceled run; ``--cleanup`` runs cleanup alone, and
    refuses a run without cleanup components."""
    for steps in range(len(RUNS[run]["start"]) + 1):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"][:steps])
        if plant.left:
            run_stage(monkeypatch, run, "cleanup", RUNS[run].get("cleanup") or [])
        assert plant.left == [], f"canceled after {RUNS[run]['start'][:steps]}"


@runs
def test_a_failed_run_is_undone_by_its_stop_stage(
    run: int, plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A component that fails ends the start stage, and phenix goes on with stop and cleanup."""
    first: int = next(
        (i for i, name in enumerate(RUNS[run]["start"]) if TYPES[name] == "pcap"), -1
    )
    for steps in range(first + 1, len(RUNS[run]["start"]) + 1):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"][:steps])
        run_stage(monkeypatch, run, "stop", RUNS[run]["stop"])
        assert plant.left == [], f"failed after {RUNS[run]['start'][:steps]}"
        # The captures and the qos are gone already: that is not an error.
        run_stage(monkeypatch, run, "cleanup", RUNS[run].get("cleanup") or [])
        assert plant.left == []


def test_the_tests_see_what_the_runs_change(
    plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    for run in range(len(RUNS)):
        run_stage(monkeypatch, run, "start", RUNS[run]["start"])
    assert plant.impaired == {("plc-packaging", 1)}
    assert len(plant.captured) > 4
    assert plant.events.count("utility-breaker") == 4  # two runs open it and close it
    assert plant.battery_dead  # the run's stop stage has the new battery
    assert plant.brews == ["baseline-brew-day"] * 2


def undo(monkeypatch: pytest.MonkeyPatch, plant: Range, **broken: str) -> None:
    """The cleanup of packaging-shift with minimega commands that fail."""

    def fail(text: str) -> Any:
        def call(*args: Any) -> None:
            raise RuntimeError(text)

        return call

    run: int = [r["name"] for r in RUNS].index("packaging-shift")
    run_stage(monkeypatch, run, "start", RUNS[run]["start"])
    for command, text in broken.items():
        monkeypatch.setattr(plant, command, fail(text))
    run_stage(monkeypatch, run, "cleanup", ["undo"])


def test_a_command_that_fails_fails_the_stage_after_the_others_ran(
    plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="qos on plc-packaging interface 1: socket closed"):
        undo(monkeypatch, plant, clear_qos="socket closed")
    assert plant.captured == set()


def test_a_capture_that_cannot_be_stopped_fails_the_stage(
    plant: Range, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="pcap on rio-packaging interface 0: socket closed"):
        undo(monkeypatch, plant, capture_pcap_delete_vm="socket closed")
    assert plant.impaired == set()


def test_a_dry_run_undoes_nothing(plant: Range, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHENIX_DRYRUN", "true")
    plant.impaired.add(("plc-packaging", 1))
    run_stage(monkeypatch, 4, "cleanup", ["undo"])
    assert plant.left == [("plc-packaging", 1)]

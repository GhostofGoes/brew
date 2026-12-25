"""SCORCH's utility-outage run (DESIGN.md 15.6) on the whole plant, with the compiled
plc-utilities, plc-power, and plc-packaging in control: what is left of it afterwards."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import st_engine
import yaml

from cherrymountain_sim.federate import ClockConfig, HelicsConfig
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.plcloop import PlcLink

ROOT: Path = Path(__file__).resolve().parents[2]
FULL: Path = ROOT / "topology" / "plant" / "generated" / "full"
EXECUTE: int = 6  # PackML
DOWN: tuple[int, ...] = (2, 9)  # Stopped, Aborted


def scorch_steps(run: str, stage: str = "start") -> list[tuple[str, dict]]:
    """A stage of a run of scenario-full.yml: each step's type and settings."""
    scenario = yaml.safe_load((ROOT / "topology" / "phenix-configs" / "scenario-full.yml").read_text())
    (scorch,) = (app["metadata"] for app in scenario["spec"]["apps"] if app["name"] == "scorch")
    parts = {part["name"]: part for part in scorch["components"]}
    (stages,) = (r for r in scorch["runs"] if r["name"] == run)
    return [(parts[name]["type"], parts[name].get("metadata", {})) for name in stages[stage]]


class Plant:
    """The seven federates and three PLCs, a second at a time."""

    def __init__(self, tmp_path: Path) -> None:
        config = HelicsConfig.load(FULL / "helics.json")
        clock = ClockConfig(start="2026-07-15T09:00:00-06:00", speedup=1.0)  # in the packaging shift
        self.fed = LocalFederation(config.model_copy(update={"clock": clock}))
        self.plcs = {
            name: st_engine.CompiledPlc.build(name, "full", tmp_path / name)
            for name in ("plc-utilities", "plc-power", "plc-packaging")
        }
        self.links = [PlcLink(name, plc, FULL / "tags.json") for name, plc in self.plcs.items()]
        self.second = 0
        self.latched_s = 0
        self.down_s = 0

    def run(self, seconds: int) -> None:
        for _ in range(seconds):
            self.fed.step(1.0)
            self.second += 1
            for link, plc in zip(self.links, self.plcs.values(), strict=True):
                for tenth in range(9):  # ten scans a second; the devices are polled once (plcloop.py)
                    plc.scan(self.second * 10**9 + tenth * 10**8)
                link.scan(self.fed.values, self.fed.feds, self.second + 0.9)
            self.latched_s += self.plcs["plc-utilities"].get("UTL_CO2_XS02_SHUTOFF")
            self.down_s += self.fed.values["packaging/filler.state"] in DOWN

    def running(self) -> tuple[int, bool]:
        """The line's PackML state, and whether the header has the CO2 that filling needs."""
        return self.plcs["plc-packaging"].get("PKG_LINE_PACKML_STATE"), self.fed.values["utilities/co2.supply_psig"] > 50.0


@pytest.mark.skipif(bool(st_engine.toolchain_gap()), reason=f"compiled ST unavailable: {st_engine.toolchain_gap()}")
def test_the_utility_outage_run_leaves_nothing_to_reset(tmp_path: Path) -> None:
    """The 10 s without EP-1 latched the CO2 supply shut, so the line stood held for the
    rest of the day, and the packaging-shift run after this one filled nothing."""
    plant = Plant(tmp_path)
    plant.run(300)
    assert plant.running() == (EXECUTE, True)
    seen: list[str] = []
    bottles = 0.0
    for kind, settings in scorch_steps("utility-outage"):
        if kind == "plantevent":
            for event in settings["events"]:
                assert event["event"] == "utility-breaker"
                seen.append(event["action"])
                message = {"event": {"type": event["event"], "params": {"action": event["action"]}}}
                plant.fed.feds["power"].handle_message(json.dumps(message))
        elif kind == "pause":
            assert settings["duration"].endswith("m")
            plant.run(60 * int(settings["duration"].removesuffix("m")))
            if seen == ["open"]:  # the outage stopped the line, and the genset carries EP-1
                assert plant.running() != (EXECUTE, True)
                assert plant.plcs["plc-power"].get("PWR_GEN_ZS01_PV") == 1
                bottles = plant.fed.values["packaging/line.bottles"]
                plant.down_s = 0
    assert seen == ["open", "close"]
    assert plant.running() == (EXECUTE, True)
    assert plant.latched_s == 0
    assert [plant.plcs["plc-power"].get(f"PWR_MAIN_ZS0{n}_PV") for n in range(1, 5)] == [1] * 4
    assert plant.fed.values["packaging/line.bottles"] > bottles + 50
    # The packaging-shift run, started when the utility is back, waits longer than the filler stands.
    (check,) = (c for kind, c in scorch_steps("packaging-shift", "configure") if kind == "cc")
    limit = re.search(r"now - stopped >= (\d+)", check["vms"][0]["configure"][0]["args"])
    assert limit is not None and 0 < plant.down_s < int(limit[1])

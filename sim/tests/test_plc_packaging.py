"""The packaging federate with a PLC in the loop.

plc-packaging holds the operator's line command on every machine for two
seconds and opens the filler's product valve while the filler executes
(``plc/plc-packaging/plc-packaging.st``). The command comes from the HMI or
from the operator panel at the filler, where the federate's line operator
starts and stops the shift. These tests run the federate against a Python port
of that logic, and the shift again against the program itself, compiled
(``st_engine.py``, where its toolchain is installed).
"""

from __future__ import annotations

import datetime as dt
import json
from itertools import pairwise
from pathlib import Path

import pytest
import st_engine
import yaml

from cherrymountain_sim.crew import CrewSettings
from cherrymountain_sim.federate import (
    HelicsConfig,
    ScenarioEvent,
    SimClock,
    Value,
    build,
)
from cherrymountain_sim.packaging import (
    AMBIENT_PSIA,
    BBL_PER_KEG,
    BOTTLES_PER_BBL,
    BOWL_RESERVE_S,
    CONVEYORS,
    FILLER_AIR_PSIG,
    MIN_CO2_PSIG,
    PANEL_PAUSE_S,
    PANEL_PRESS_S,
    SPECS,
    STOP_JAM,
    STOP_OPERATOR,
    STOP_STARVED,
    STOP_SUPPLY,
    STOP_UTILITY,
    PackagingFederate,
    PackagingSettings,
)
from cherrymountain_sim.packml import Command, State
from cherrymountain_sim.plcloop import PlcLink
from cherrymountain_sim.simctl import JAM_MACHINES, EventRequest

FULL: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
PLANT: Path = FULL.parents[2] / "plant.yaml"
MACHINES: tuple[str, ...] = ("rinser", "filler", "coder", "labeler", "packer", "kegger")
LINE_SPEED_BPM: float = 30.0
COMPRESSOR_LOAD_PSIG: float = 100.0  # utilities.py starts the compressor here
CMD_TIME_S: int = 2  # CMD_TIME in plc-packaging.st
#: The program's scans in one step of the federation (100 ms, 1 s).
SCANS_PER_SECOND: int = 10


class Plc:
    """plc-packaging.st, one call of :meth:`scan` per 1 s federate step."""

    line_cmd: int
    cmd: int
    cmd_given: int
    cmd_next: int
    cmd_s: int
    panel_last: int
    keg_heat: bool

    def __init__(self) -> None:
        self.line_cmd = 0
        self.cmd = self.cmd_given = self.cmd_next = self.cmd_s = 0
        self.panel_last = 0
        self.keg_heat = False

    def _command(self) -> int:
        """The command on the machines in this scan, from the line's register."""
        new, self.line_cmd = self.line_cmd, 0
        urgent = new == Command.ABORT or (new == Command.STOP and self.cmd != Command.ABORT)
        if new:
            self.cmd_next = new
        if self.cmd_next == self.cmd:
            self.cmd_next = 0
        self.cmd_s += 1
        if self.cmd and (self.cmd_s >= CMD_TIME_S or (urgent and new != self.cmd)):
            self.cmd = self.cmd_s = 0
        if not self.cmd and self.cmd_next and (
            self.cmd_next != self.cmd_given or self.cmd_s >= CMD_TIME_S
        ):
            self.cmd = self.cmd_given = self.cmd_next
            self.cmd_next = self.cmd_s = 0
        return self.cmd

    def scan(self, values: dict[str, Value]) -> dict[str, Value]:
        """One scan: read the field values, return every output."""

        def state(machine: str) -> int:
            return int(float(values[f"packaging/{machine}.state"]))

        panel = int(float(values["packaging/linepanel.cmd"]))
        if panel != self.panel_last:
            self.panel_last = panel
            if 1 <= panel <= 9 and self.line_cmd == 0:
                self.line_cmd = panel
        cmd = self._command()
        out: dict[str, Value] = {}
        for machine in MACHINES:
            out[f"{machine}.cmd"] = float(cmd)
            out[f"{machine}.mode_cmd"] = 1.0
        for machine in MACHINES[:5]:
            out[f"{machine}.speed_sp_bpm"] = LINE_SPEED_BPM
        feeds = {"conv1": "rinser", "conv2": "coder", "conv3": "packer", "conv4": "packer"}
        for conveyor, machine in feeds.items():
            jam = bool(values[f"packaging/{conveyor}.jam_eye"])
            out[f"{conveyor}.run"] = state(machine) == State.EXECUTE and not jam
        out["filler.product_valve"] = state("filler") == State.EXECUTE
        wash_f = float(values["packaging/kegger.wash_temp_f"])
        if wash_f < 165.0:
            self.keg_heat = True
        elif wash_f >= 175.0:
            self.keg_heat = False
        idle = (State.UNDEFINED, State.STOPPED, State.ABORTED)
        out["kegger.heater"] = self.keg_heat and state("kegger") not in idle
        return out


class Rig:
    """The packaging federate and the PLC."""

    fed: PackagingFederate
    plc: Plc

    def __init__(self, start: str | None = None, **settings: float | str) -> None:
        cfg = HelicsConfig.load(FULL)
        if start is None:
            fed = build(cfg, "packaging")
        else:
            fed = PackagingFederate(
                cfg.federates["packaging"], SimClock(start=dt.datetime.fromisoformat(start))
            )
        assert isinstance(fed, PackagingFederate)
        if settings:
            fed.settings = PackagingSettings.model_validate(
                fed.settings.model_dump() | settings
            )
        self.fed = fed
        self.plc = Plc()
        self.pressed: list[int] = []  # the panel's codes, one entry per press

    def scan(self, seconds: int = 1) -> None:
        """PLC scans and federate steps, as rio-packaging relays them."""
        for _ in range(seconds):
            writes = self.plc.scan(self.fed.values())
            message = json.dumps([{"tag": tag, "value": value} for tag, value in writes.items()])
            assert len(self.fed.handle_message(message)) == len(writes)
            before = self.fed.panel_cmd
            self.fed.step(1.0)
            if self.fed.panel_cmd and self.fed.panel_cmd != before:
                self.pressed.append(self.fed.panel_cmd)

    def start_line(self) -> None:
        """The operator's Reset, then Start, from the HMI."""
        self.scan(5)
        self.plc.line_cmd = int(Command.RESET)
        self.scan(6)
        self.plc.line_cmd = int(Command.START)
        self.scan(6)

    def state(self, machine: str) -> State:
        """A machine's PackML state."""
        return self.fed.machines[machine].pml.state

    def no_random_jams(self) -> None:
        """Only the test jams a machine."""
        for machine in self.fed.machines.values():
            machine.next_jam = float("inf")


def test_the_filler_runs_when_the_plc_opens_its_product_valve() -> None:
    """plc-packaging opens the product valve only once it reads the filler in
    Execute. The filler used to hold on a low bowl in its first second of
    Execute, and the PLC then kept the valve shut because the filler was not
    executing: no bottle was ever filled with a PLC in control."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    assert not rig.fed.autopilot
    assert rig.state("filler") == State.EXECUTE
    assert rig.fed.product_open
    rig.scan(1800)
    assert rig.fed.bottles_total > 500
    assert rig.fed.machines["filler"].processed > 600


def test_a_low_supply_holds_the_filler_and_it_recovers() -> None:
    """Behind an open valve a low supply holds the filler at once; it unholds
    when BBT-202's pressure is back, although the PLC closed the valve
    meanwhile."""
    rig = Rig()
    rig.start_line()
    rig.scan(60)
    rig.fed.apply_input("cellar/beer.supply_psia", 12.0)
    rig.scan(10)
    assert rig.state("filler") == State.HELD
    assert not rig.fed.product_open
    rig.scan(120)
    assert rig.state("filler") == State.HELD
    rig.fed.apply_input("cellar/beer.supply_psia", 25.0)
    rig.scan(20)
    assert rig.state("filler") == State.EXECUTE
    assert rig.fed.product_open


def test_the_bowl_never_reads_less_than_the_air_around_it() -> None:
    """The bowl's transmitter is an absolute one. It read 0 psia, a full vacuum,
    behind a shut product valve and with no tank on line."""
    rig = Rig()
    rig.no_random_jams()
    assert not rig.fed.product_open
    assert rig.fed.values()["packaging/filler.bowl_psia"] == AMBIENT_PSIA
    rig.start_line()
    rig.scan(60)
    assert rig.fed.product_open
    assert rig.fed.values()["packaging/filler.bowl_psia"] == pytest.approx(24.0)
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)  # no tank on line
    assert rig.fed.values()["packaging/filler.bowl_psia"] == AMBIENT_PSIA
    rig.scan(10)
    assert rig.state("filler") == State.HELD and not rig.fed.product_open
    assert rig.fed.values()["packaging/filler.bowl_psia"] == AMBIENT_PSIA


def test_the_keg_filler_fills_nothing_without_beer() -> None:
    """The keg filler never read its supply: with BBT-202 empty it went on
    counting kegs, and a shift packaged far more beer than left the tanks. A
    supply lost in the middle of a keg stops that keg too."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    kegger = rig.fed.machines["kegger"]
    while kegger.processed < 2:
        rig.scan(1)
    rig.scan(90)  # half a keg
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)
    rig.scan(3600)
    assert kegger.processed == 2
    assert rig.state("kegger") == State.HELD and kegger.stop_reason == STOP_SUPPLY
    assert rig.fed.output_value("beer.draw_gpm") == 0.0
    rig.fed.apply_input("cellar/beer.supply_psia", 25.0)
    rig.scan(80)
    assert rig.state("kegger") == State.EXECUTE and kegger.processed == 2
    rig.scan(20)
    assert kegger.processed == 3  # the half that was missing


def _low_bowl_s(rig: Rig, seconds: int) -> int:
    """How many of the next seconds the low-bowl switch is made."""
    made = 0
    for _ in range(seconds):
        rig.scan(1)
        made += bool(rig.fed.values()["packaging/filler.low_bowl"])
    return made


def test_the_low_bowl_switch_shows_a_lost_supply_and_nothing_else() -> None:
    """The switch read the bowl behind an open product valve. The filler held at
    once, plc-packaging shut the valve, and the switch was back: its one-minute
    alarm could not come. A jam or a stop downstream shuts the valve too, and
    that is not a lost supply."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(300)
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)
    assert _low_bowl_s(rig, 180) == 180
    rig.fed.apply_input("cellar/beer.supply_psia", 25.0)
    rig.scan(20)
    assert rig.state("filler") == State.EXECUTE
    _jam(rig, "filler", 300)
    assert _low_bowl_s(rig, 400) == 0
    _jam(rig, "packer", 1500)
    assert _low_bowl_s(rig, 1600) == 0
    assert (State.EXECUTE, State.SUSPENDING) in rig.fed.machines["filler"].pml.history


def test_a_product_valve_that_stays_shut_makes_the_low_bowl_switch() -> None:
    """The filler runs dry, holds, unholds on the good supply behind the valve,
    and runs dry again. The switch stays made through all of it."""
    rig = Rig(autopilot="off")
    rig.no_random_jams()
    rig.start_line()
    rig.scan(60)
    made: list[bool] = []
    for _ in range(180):
        rig.fed.write("filler.product_valve", False)
        rig.fed.step(1.0)
        made.append(bool(rig.fed.values()["packaging/filler.low_bowl"]))
    assert made.index(True) <= BOWL_RESERVE_S and all(made[int(BOWL_RESERVE_S) :])


def test_the_line_stops_without_compressed_air_and_starts_again() -> None:
    """The header pressure was an input that nothing read."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(120)
    rig.fed.apply_input("utilities/air.psig", 55.0)
    rig.scan(10)
    assert all(rig.state(m) == State.HELD for m in MACHINES)
    assert {m.stop_reason for m in rig.fed.machines.values()} == {STOP_UTILITY}
    made = rig.fed.machines["filler"].processed
    rig.scan(300)
    assert rig.fed.machines["filler"].processed == made
    rig.fed.apply_input("utilities/air.psig", 95.0)
    rig.scan(20)
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)


@pytest.mark.parametrize(
    ("header", "holds", "runs", "held"),
    [
        ("air.psig", 88.0, 92.0, {"filler"}),
        ("air.psig", 58.0, 92.0, set(MACHINES)),
        ("co2.supply_psig", 23.0, 27.0, {"filler", "kegger"}),
    ],
)
def test_a_machine_holds_below_the_pressure_its_manual_asks_for(
    header: str, holds: float, runs: float, held: set[str]
) -> None:
    """The filler's cylinders need more air than the other machines' do: it ran on at
    60 psig, where its maker asks for 90. It ran on at 20 psig of CO2 too, and its manual
    asks for 25 to counter-pressure a bottle."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(120)
    rig.fed.apply_input(f"utilities/{header}", holds)
    rig.scan(5)
    assert {m for m in MACHINES if rig.state(m) == State.HELD} == held
    assert {rig.fed.machines[m].stop_reason for m in held} == {STOP_UTILITY}
    rig.fed.apply_input(f"utilities/{header}", runs)
    rig.scan(30)
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)


def test_a_header_is_in_alarm_when_it_holds_a_machine() -> None:
    """The air header's low alarm was at 80 psig, 10 psi under what holds the filler."""
    plant = yaml.safe_load(PLANT.read_text(encoding="utf-8"))
    limits = {
        tag["io"]: alarm["limit"]
        for area in plant["areas"]
        for unit in area["units"]
        for tag in unit["tags"]
        for alarm in tag.get("alarms", [])
        if alarm["kind"] == "low"
    }
    assert FILLER_AIR_PSIG <= limits["aircomp.header_psig"] < COMPRESSOR_LOAD_PSIG
    assert MIN_CO2_PSIG <= limits["co2.supply_psig"]


def test_a_jam_clears_after_its_time_with_a_plc_in_control() -> None:
    """A ``jam`` event jams a machine for ``duration`` seconds. With a PLC in
    control nothing unheld the machine afterwards, and its neighbors stayed
    suspended: the line stopped for good at the first jam."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(600)
    before = rig.fed.bottles_total
    assert before > 100
    event = ScenarioEvent(type="jam", params={"machine": "labeler", "duration": 120})
    assert rig.fed.dispatch_event(event)
    rig.scan(60)
    labeler = rig.fed.machines["labeler"]
    assert rig.state("labeler") == State.HELD and labeler.stop_reason == STOP_JAM
    assert rig.state("packer") == State.SUSPENDED  # starved behind the jam
    held_at = rig.fed.bottles_total
    rig.scan(50)
    assert rig.fed.bottles_total == held_at
    rig.scan(600)
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)
    assert rig.fed.bottles_total > held_at + 200


def test_a_commanded_hold_stays_held() -> None:
    """Only a jam or a low bowl is recovered from: a Hold the operator
    commanded stays until the operator's Unhold."""
    rig = Rig()
    rig.start_line()
    rig.scan(120)
    rig.plc.line_cmd = int(Command.HOLD)
    rig.scan(10)
    assert all(rig.state(m) == State.HELD for m in MACHINES)
    rig.scan(300)
    assert all(rig.state(m) == State.HELD for m in MACHINES)
    rig.plc.line_cmd = int(Command.UNHOLD)
    rig.scan(10)
    assert rig.state("filler") == State.EXECUTE


# ---------------------------------------------------------------- jams, holds, and speeds


def _jam(rig: Rig, machine: str, seconds: float) -> None:
    assert rig.fed.dispatch_event(
        ScenarioEvent(type="jam", params={"machine": machine, "duration": seconds})
    )


def test_a_jam_names_a_machine_of_the_line() -> None:
    """The event API and the federate took a jam of any name, and nothing
    jammed for one the line does not have."""
    fed = Rig().fed
    for name in JAM_MACHINES:
        EventRequest.model_validate({"event": "jam", "machine": name})
        assert fed.dispatch_event(ScenarioEvent(type="jam", params={"machine": name}))
    assert all(m.jammed_until > 0 for m in fed.machines.values())
    assert not fed.dispatch_event(ScenarioEvent(type="jam", params={"machine": "conveyor3"}))


def test_a_jam_of_a_suspended_machine_does_not_stop_the_line_for_good() -> None:
    """A jam that reached a Suspended machine replaced the reason it was
    suspended for, so nothing unsuspended it when bottles came again."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(600)
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)
    rig.scan(300)
    labeler = rig.fed.machines["labeler"]
    assert rig.state("labeler") == State.SUSPENDED
    _jam(rig, "labeler", 120)
    rig.scan(10)
    assert rig.state("labeler") == State.SUSPENDED and labeler.stop_reason == STOP_STARVED
    rig.scan(300)
    rig.fed.apply_input("cellar/beer.supply_psia", 25.0)
    before = rig.fed.bottles_total
    rig.scan(1200)
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)
    assert rig.fed.bottles_total > before + 500


def test_a_jam_that_outlasts_an_acting_state_holds_the_machine() -> None:
    """A machine that was Starting or Unholding when the jam came ran through
    it with its jam alarm on."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(120)
    labeler = rig.fed.machines["labeler"]
    _jam(rig, "labeler", 30)
    while rig.state("labeler") != State.UNHOLDING:
        rig.scan(1)
    _jam(rig, "labeler", 300)
    made = labeler.processed
    rig.scan(200)
    assert rig.state("labeler") == State.HELD and labeler.stop_reason == STOP_JAM
    assert labeler.processed == made
    rig.scan(120)
    assert rig.state("labeler") == State.EXECUTE and labeler.processed > made


def test_a_jam_does_not_release_a_commanded_hold() -> None:
    """A Hold the operator commanded stays, whatever holds the machine by itself
    during it or was holding it before."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(120)
    _jam(rig, "packer", 60)
    rig.scan(10)
    assert rig.state("packer") == State.HELD
    rig.plc.line_cmd = int(Command.HOLD)
    rig.scan(10)
    _jam(rig, "labeler", 10)
    rig.scan(300)
    assert all(rig.state(m) == State.HELD for m in MACHINES)
    assert {m.stop_reason for m in rig.fed.machines.values()} == {STOP_OPERATOR}
    rig.plc.line_cmd = int(Command.UNHOLD)
    rig.scan(30)
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)


def test_a_commanded_suspend_stays_on_a_machine_that_suspended_itself() -> None:
    """The coder is out of bottles when the operator suspends the line. It used to
    run again with the next bottle, while the rest of the line stood."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(300)
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)
    rig.scan(60)
    coder = rig.fed.machines["coder"]
    assert rig.state("coder") == State.SUSPENDED and coder.stop_reason == STOP_STARVED
    rig.plc.line_cmd = int(Command.SUSPEND)
    rig.scan(5)
    rig.fed.apply_input("cellar/beer.supply_psia", 25.0)
    rig.scan(120)
    assert rig.fed.buffers[2].level > 0
    assert rig.state("coder") == State.SUSPENDED and coder.stop_reason == STOP_OPERATOR
    rig.plc.line_cmd = int(Command.UNSUSPEND)
    rig.scan(10)
    assert rig.state("coder") == State.EXECUTE


def test_a_machine_jams_when_its_running_time_is_up() -> None:
    """Every machine, the keg filler too: it holds for the repair and runs again."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(120)
    for machine in rig.fed.machines.values():
        machine.next_jam = 30.0
    rig.scan(28)
    assert all((State.EXECUTE, State.HOLDING) not in m.pml.history for m in rig.fed.machines.values())
    rig.scan(120)
    assert all((State.EXECUTE, State.HOLDING) in m.pml.history for m in rig.fed.machines.values())
    assert all(m.next_jam > 0.0 for m in rig.fed.machines.values())
    rig.scan(3600)
    assert all((State.HELD, State.UNHOLDING) in m.pml.history for m in rig.fed.machines.values())


def test_a_speed_that_dips_for_a_moment_costs_a_moment() -> None:
    """The filler used to time a whole bottle at the speed it had when it
    started it: five seconds at 0.1 bottles/min stopped it for ten minutes,
    while it reported its new speed and drew beer."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(300)
    filler = rig.fed.machines["filler"]
    rig.scan(1)
    before = filler.processed
    for _ in range(5):
        rig.fed.write("filler.speed_sp_bpm", 0.1)
        rig.fed.step(1.0)
    assert filler.processed <= before + 1
    rig.scan(60)
    assert filler.processed >= before + 29


def test_the_conveyor_eyes_show_where_the_bottles_wait() -> None:
    """The eyes of three conveyors read the buffer of another one, so a jam of
    the packer lit the empty conveyor behind it, and no jam eye ever made."""
    eyes: dict[str, tuple[list[str], list[str]]] = {}
    for machine in ("rinser", "filler", "coder", "labeler", "packer"):
        rig = Rig()
        rig.no_random_jams()
        rig.start_line()
        rig.scan(300)
        _jam(rig, machine, 1200)
        rig.scan(240)  # one buffer behind the jam is full, the next is not yet
        values = rig.fed.values()
        eyes[machine] = (
            [c for c in CONVEYORS if values[f"packaging/{c}.accum_eye"]],
            [c for c in CONVEYORS if values[f"packaging/{c}.jam_eye"]],
        )
    assert eyes == {
        "rinser": ([], ["conv1"]),
        "filler": ([], []),  # bottles wait in the block of rinser and filler
        "coder": (["conv2"], ["conv2"]),
        "labeler": (["conv2"], ["conv2"]),
        "packer": (["conv3"], ["conv3"]),
    }


def test_the_wash_heater_holds_its_band_in_the_shift_and_is_off_after_it() -> None:
    """The wash water read 160 degF whenever the heater was on. The PLC switches
    it off at 175, so it drew 12 kW day and night."""
    rig = Rig(BEFORE_SHIFT, kegs_per_shift=0)  # kegs for as long as the shift lasts
    rig.no_random_jams()
    rig.scan(3600)  # the shift, and time to heat the tank up
    kw: list[float] = []
    temps: list[float] = []
    for _ in range(2 * 3600):
        rig.scan(1)
        kw.append(float(rig.fed.output_value("load.kegwasher.kw")) - 1.5)
        temps.append(float(rig.fed.values()["packaging/kegger.wash_temp_f"]))
    assert rig.state("kegger") == State.EXECUTE
    assert 160.0 < min(temps) and max(temps) < 176.0
    assert set(kw) == {0.0, 12.0}  # it cycles
    assert 5.0 < sum(kw) / len(kw) < 8.0  # a little over half the time
    rig.plc.line_cmd = STOP
    rig.scan(10)
    assert rig.fed.heater is False
    rig.scan(90)
    assert rig.fed.output_value("load.kegwasher.kw") == 0.0


def test_a_dead_packaging_bus_draws_nothing() -> None:
    """The heater kept its 12 kW, and the line its base load, through an outage."""
    rig = Rig()
    rig.no_random_jams()
    rig.start_line()
    rig.scan(300)
    hot = rig.fed.wash_f
    assert rig.fed.heater and hot > 80.0
    rig.fed.apply_input("power/bus.pkg.energized", 0.0)
    rig.scan(1)
    rig.fed.write("kegger.heater", True)
    rig.scan(1)
    loads = {k: v for k, v in rig.fed.values().items() if k.startswith("packaging/load.")}
    assert loads == {"packaging/load.line.kw": 0.0, "packaging/load.kegwasher.kw": 0.0}
    assert rig.fed.wash_f < hot


# ---------------------------------------------------------------- the shift at the panel

#: A Tuesday. The shift is 06:00 to 14:30, Monday to Friday.
BEFORE_SHIFT: str = "2026-07-14T05:58:00"
IN_SHIFT: str = "2026-07-14T09:00:00"
BEFORE_END: str = "2026-07-14T14:28:00"
SATURDAY: str = "2026-07-18T05:58:00"
RESET, START, STOP, CLEAR = (int(c) for c in (Command.RESET, Command.START, Command.STOP, Command.CLEAR))


def test_the_line_operator_starts_the_shift_at_the_panel() -> None:
    """With plc-packaging in control the built-in operator stands down, and the
    PLC only relays a command: nothing started the line. Now the line operator
    presses Reset and Start at the panel when the shift starts."""
    rig = Rig(BEFORE_SHIFT)
    rig.no_random_jams()
    rig.scan(100)
    assert not rig.fed.autopilot and rig.fed.panel_operator
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    assert rig.pressed == []  # 05:59:40, not yet
    rig.scan(60)
    assert rig.pressed == [RESET, START]
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)
    assert rig.fed.panel_cmd == 0  # the button is up again
    rig.scan(1800)
    assert rig.pressed == [RESET, START]  # a running line needs no operator
    assert rig.fed.bottles_total > 500 and rig.fed.shift_bottles == rig.fed.bottles_total
    truth = rig.fed.truth()["packaging"]
    assert (truth["operator"], truth["panel_presses"]) == ("panel", 2)


def test_a_button_is_held_long_enough_for_the_plc_and_then_let_go() -> None:
    rig = Rig(BEFORE_SHIFT)
    held: list[int] = []
    for _ in range(150):
        rig.scan(1)
        held.append(rig.fed.panel_cmd)
    runs = [list(run) for run in "".join(str(c) for c in held).replace("0", " ").split()]
    assert [len(run) for run in runs] == [PANEL_PRESS_S, PANEL_PRESS_S]
    first_up = held.index(RESET) + int(PANEL_PRESS_S)
    assert held[first_up : first_up + int(PANEL_PAUSE_S)] == [0] * int(PANEL_PAUSE_S)
    assert float(rig.fed.values()["packaging/linepanel.cmd"]) == 0.0


def test_the_line_operator_stops_the_line_when_the_shift_ends() -> None:
    rig = Rig(BEFORE_END)
    rig.scan(60)
    assert rig.pressed == [RESET, START]  # the PLC took over during the shift
    assert rig.state("filler") == State.EXECUTE
    rig.scan(120)
    assert rig.pressed == [RESET, START, STOP]
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    rig.scan(3600)
    assert rig.pressed == [RESET, START, STOP]  # and the line stays stopped


def test_the_shifts_order_is_one_bright_tank() -> None:
    """A shift of 8.5 hours filled bottles and kegs at 15 bbl an hour, so it emptied a
    30 bbl tank in two hours and ended when its time was up, waiting for beer. What it
    packages now is what a fermenter leaves in a bright tank after its yeast is dumped."""
    s = PackagingSettings()
    fed = build(HelicsConfig.load(FULL), "packaging")
    assert isinstance(fed, PackagingFederate)
    assert (fed.settings.bottles_per_shift, fed.settings.kegs_per_shift) == (s.bottles_per_shift, s.kegs_per_shift)
    bottled, kegged = s.bottles_per_shift / BOTTLES_PER_BBL, s.kegs_per_shift * BBL_PER_KEG
    racked = 30.0 * (1 - CrewSettings().rack_leave_pct / 100.0)
    assert bottled + kegged == pytest.approx(racked, abs=0.5)
    # and the bottles take well under the shift, with an hour of jams
    assert s.bottles_per_shift / SPECS["filler"].rate_bpm + 60 < 8.5 * 60


@pytest.mark.parametrize("plc", [True, False], ids=["panel", "built-in"])
def test_a_shift_ends_when_its_order_is_filled(plc: bool) -> None:
    """The rinser gets no more glass than the shift's order and the keg washer no more
    kegs. When the last bottle is packed the crew stops the line, hours before the shift
    is over, and does not start it again that day. The next day has an order of its own."""
    rig = Rig(BEFORE_SHIFT, bottles_per_shift=600, kegs_per_shift=4)
    rig.no_random_jams()
    step = rig.scan if plc else lambda n: [rig.fed.step(1.0) for _ in range(n)]
    step(2 * 60 + 14 * 60)
    assert rig.fed.shift_kegs == 4 and rig.state("kegger") == State.SUSPENDED
    assert rig.fed.machines["kegger"].stop_reason == STOP_STARVED
    assert rig.state("filler") == State.EXECUTE
    step(20 * 60)
    machines = rig.fed.machines
    assert machines["rinser"].processed == 600 and rig.fed.shift_kegs == 4
    lost = sum(machines[m].defective for m in ("filler", "labeler"))
    assert rig.fed.shift_bottles == 600 - lost > 580  # the line ran empty first
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    step(3600)
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    assert rig.pressed == ([RESET, START, STOP] if plc else [])
    elapsed = dt.timedelta(seconds=rig.fed.t)
    start = dt.datetime.fromisoformat(BEFORE_SHIFT) + dt.timedelta(days=1)
    rig.fed.clock = rig.fed.clock.model_copy(update={"start": start - elapsed})
    step(2 * 60 + 34 * 60)
    assert machines["rinser"].processed == 1200 and machines["kegger"].processed == 8
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    assert rig.pressed == ([RESET, START, STOP] * 2 if plc else [])


def test_the_line_runs_again_for_whoever_starts_it_after_the_order() -> None:
    """Overtime from the HMI gets glass and kegs: the order is the crew's own limit."""
    rig = Rig(BEFORE_SHIFT, bottles_per_shift=60, kegs_per_shift=1)
    rig.no_random_jams()
    rig.scan(15 * 60)
    assert rig.pressed == [RESET, START, STOP] and rig.state("filler") == State.STOPPED
    rig.start_line()
    rig.scan(10 * 60)
    assert rig.state("filler") == rig.state("kegger") == State.EXECUTE
    assert rig.fed.shift_glass > 200 and rig.fed.shift_kegs > 2
    assert rig.pressed == [RESET, START, STOP]


@pytest.mark.parametrize("plc", [True, False], ids=["panel", "built-in"])
def test_the_shift_starts_when_there_is_beer_on_line(plc: bool) -> None:
    """Nobody starts the line on an empty bright tank. It starts once a tank is on line,
    waits for the next one if that runs out, and is stopped at the end of the shift."""
    rig = Rig("2026-07-14T14:10:00")
    step = rig.scan if plc else lambda n: [rig.fed.step(1.0) for _ in range(n)]
    rig.fed.apply_input("cellar/beer.tank_empty", 1.0)
    step(300)
    assert rig.pressed == [] and all(rig.state(m) == State.STOPPED for m in MACHINES)
    rig.fed.apply_input("cellar/beer.tank_empty", 0.0)
    step(60)
    assert rig.pressed == ([RESET, START] if plc else []) and rig.state("filler") == State.EXECUTE
    rig.fed.apply_input("cellar/beer.tank_empty", 1.0)
    step(300)
    assert rig.pressed == ([RESET, START] if plc else []) and rig.state("filler") != State.STOPPED
    step(600)
    assert rig.pressed == ([RESET, START, STOP] if plc else [])
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)


def test_a_line_that_the_built_in_operator_takes_over_keeps_its_order() -> None:
    """The PLC stops on a morning without beer, when the crew has nothing to stop at the
    end. The built-in operator that starts the line later fills the order and no more."""
    rig = Rig(BEFORE_SHIFT, bottles_per_shift=60, kegs_per_shift=1)
    rig.no_random_jams()
    rig.fed.apply_input("cellar/beer.tank_empty", 1.0)
    rig.scan(5 * 60)
    for _ in range(int(rig.fed.HANDOFF_TIMEOUT_S) + 10):
        rig.fed.step(1.0)
    assert rig.fed.autopilot and rig.pressed == []
    rig.fed.apply_input("cellar/beer.tank_empty", 0.0)
    for _ in range(20 * 60):
        rig.fed.step(1.0)
    assert rig.fed.shift_glass == 60 and rig.fed.shift_kegs == 1
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)


def test_nobody_starts_the_line_on_a_day_without_a_shift() -> None:
    rig = Rig(SATURDAY)
    rig.scan(600)
    assert rig.pressed == []
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)


def test_a_line_started_from_the_hmi_outside_the_shift_is_left_running() -> None:
    """The operator ends the shift they started: overtime started from the HMI
    is not theirs to stop."""
    rig = Rig("2026-07-14T16:00:00")
    rig.no_random_jams()
    rig.start_line()
    rig.scan(900)
    assert rig.pressed == []
    assert rig.state("filler") == State.EXECUTE


def test_a_line_stopped_during_the_shift_is_started_again_after_a_while() -> None:
    """A Stop from the HMI (or from an attacker's write) stops the line. The
    line operator notices after ``operator_react_s`` and starts it again."""
    rig = Rig(IN_SHIFT)
    rig.scan(60)
    assert rig.state("filler") == State.EXECUTE
    rig.plc.line_cmd = STOP
    rig.scan(20)
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)
    rig.scan(90)
    assert rig.pressed == [RESET, START]  # 110 s after the stop: not noticed yet
    rig.scan(40)
    assert rig.pressed == [RESET, START, RESET, START]
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)


def test_with_no_reaction_time_the_operator_only_starts_and_ends_the_shift() -> None:
    rig = Rig(IN_SHIFT, operator_react_s=0)
    rig.scan(60)
    rig.plc.line_cmd = STOP
    rig.scan(1800)
    assert rig.pressed == [RESET, START]
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)


def test_after_a_power_cut_the_operator_clears_resets_and_starts_the_line() -> None:
    rig = Rig(IN_SHIFT)
    rig.scan(60)
    rig.no_random_jams()  # none while the line starts again
    rig.fed.apply_input("power/bus.pkg.energized", 0.0)
    rig.scan(600)
    assert all(rig.state(m) == State.ABORTED for m in MACHINES)
    assert rig.pressed == [RESET, START]  # nothing to press without power
    rig.fed.apply_input("power/bus.pkg.energized", 1.0)
    rig.scan(100)
    assert rig.pressed == [RESET, START]  # the reaction time runs from the power's return
    rig.scan(60)
    assert rig.pressed == [RESET, START, CLEAR, RESET, START]
    assert all(rig.state(m) == State.EXECUTE for m in MACHINES)


def test_a_hold_commanded_during_the_shift_is_not_the_operators_to_undo() -> None:
    rig = Rig(IN_SHIFT)
    rig.scan(60)
    rig.plc.line_cmd = int(Command.HOLD)
    rig.scan(900)
    assert all(rig.state(m) == State.HELD for m in MACHINES)
    assert rig.pressed == [RESET, START]


def test_the_built_in_operator_does_not_use_the_panel() -> None:
    """Without a PLC the built-in operator commands the machines itself, and
    with ``autopilot: off`` nobody in the simulation runs the line."""
    fed = build(HelicsConfig.load(FULL), "packaging")
    assert isinstance(fed, PackagingFederate)
    fed.clock = SimClock(start=dt.datetime.fromisoformat(BEFORE_SHIFT))
    for _ in range(300):
        fed.step(1.0)
    assert fed.autopilot and fed.machines["filler"].pml.state == State.EXECUTE
    assert (fed.panel_presses, fed.truth()["packaging"]["operator"]) == (0, "autopilot")
    rig = Rig(BEFORE_SHIFT, autopilot="off")
    rig.scan(600)
    assert rig.pressed == [] and rig.fed.truth()["packaging"]["operator"] == "none"
    assert all(rig.state(m) == State.STOPPED for m in MACHINES)


def test_the_built_in_operator_gets_the_line_back_from_a_stopped_plc() -> None:
    """OpenPLC writes 0 to every output when it stops. The operators took the
    line back after the hand-off time, but left the machines at speed 0: the
    line stood in Execute and filled nothing for the rest of the run."""
    rig = Rig(IN_SHIFT)
    rig.no_random_jams()
    rig.scan(300)
    zeros = [{"tag": tag, "value": 0} for tag in rig.plc.scan(rig.fed.values())]
    rig.fed.handle_message(json.dumps(zeros))
    made = rig.fed.bottles_total
    for _ in range(int(rig.fed.HANDOFF_TIMEOUT_S)):
        rig.fed.step(1.0)
    assert rig.fed.bottles_total <= made + 1
    for _ in range(1200):
        rig.fed.step(1.0)
    assert rig.fed.autopilot and rig.fed.bottles_total > made + 500
    assert {n: m.speed_sp for n, m in rig.fed.machines.items()} == {n: s.rate_bpm for n, s in SPECS.items()}


# ---------------------------------------------------------------- the program itself


@pytest.fixture(scope="module")
def st_packaging(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    """plc-packaging's ST compiled by strucpp and g++ (skips without the toolchain)."""
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    return st_engine.CompiledPlc.build(
        "plc-packaging", "full", tmp_path_factory.mktemp("plc-packaging")
    )


class CompiledRig:
    """The packaging federate and the compiled program, joined by plantgen's tag
    table (``plcloop.py``): ten scans of the program per federate second, of
    which only the last one's outputs reach the federate. ot-sim's I/O module
    does the same: it keeps the last value of a tag and sends it once a step."""

    def __init__(self, plc: st_engine.CompiledPlc, start: str) -> None:
        cfg = HelicsConfig.load(FULL)
        self.fed = PackagingFederate(
            cfg.federates["packaging"], SimClock(start=dt.datetime.fromisoformat(start))
        )
        self.plc = plc.fresh()
        self.link = PlcLink("plc-packaging", self.plc, FULL.parent / "tags.json")
        self.t = 0
        #: The command the machines were given at each step of the federation.
        self.given: list[int] = []

    def scan(self, seconds: int = 1, hmi: dict[int, int] | None = None) -> None:
        """Run some seconds. ``hmi`` holds the line commands the HMI writes in
        the first of them, by the scan each one lands before."""
        for _ in range(seconds):
            values = self.fed.values()
            for k in range(SCANS_PER_SECOND):
                if hmi and k in hmi:
                    self.plc.set("PKG_LINE_PACKML_CMD", hmi[k])
                last = k == SCANS_PER_SECOND - 1
                self.link.scan(
                    values, {"packaging": self.fed} if last else {}, self.t + k / SCANS_PER_SECOND
                )
            hmi = None
            self.given.append(self.fed.machines["filler"].last_cmd)
            self.fed.step(1.0)
            self.t += 1

    def commands(self) -> list[int]:
        """The commands that reached the machines: every change to one."""
        return [c for before, c in pairwise([0, *self.given]) if c and c != before]

    def states(self) -> set[State]:
        return {m.pml.state for m in self.fed.machines.values()}


def test_the_compiled_program_takes_the_panels_command(st_packaging: st_engine.CompiledPlc) -> None:
    rig = CompiledRig(st_packaging, BEFORE_SHIFT)
    assert any(p.var == "PKG_PANEL_HS01_PV" and p.direction == "in" for p in rig.link.points)
    rig.scan(100)
    assert rig.states() == {State.STOPPED} and rig.fed.panel_presses == 0
    rig.scan(80)
    assert rig.states() == {State.EXECUTE}
    assert rig.fed.panel_presses == 2
    assert rig.plc.get("PKG_FILLER_XV01_CMD") == 1 and rig.plc.get("PKG_LINE_XS01_RUN") == 1
    rig.scan(900)
    assert rig.fed.bottles_total > 200


@pytest.mark.parametrize("phase", range(SCANS_PER_SECOND))
def test_a_line_command_reaches_the_machines_whenever_it_is_given(
    st_packaging: st_engine.CompiledPlc, phase: int
) -> None:
    """The federation takes one value of each output a second. A command used
    to stay on them for 0.6 s, so four in ten, a Stop too, fell between two
    steps and nothing said so. Two commands in one second lost the first."""
    rig = CompiledRig(st_packaging, SATURDAY)
    rig.scan(3)
    rig.scan(8, hmi={phase: RESET})
    assert rig.commands() == [RESET] and rig.states() == {State.IDLE}
    rig.scan(3, hmi={phase: STOP})
    rig.scan(8, hmi={phase: STOP})  # as soon as the first is off: it comes again
    assert rig.commands() == [RESET, STOP, STOP] and rig.states() == {State.STOPPED}
    first = min(phase, SCANS_PER_SECOND - 2)
    rig.scan(8, hmi={first: RESET, first + 1: START})
    assert rig.commands()[3:] == [RESET, START]
    assert all((State.IDLE, State.STARTING) in m.pml.history for m in rig.fed.machines.values())


def test_a_stop_does_not_wait_for_the_command_before_it(st_packaging: st_engine.CompiledPlc) -> None:
    """A Stop or an Abort cuts the command before it short and cancels what
    waits. A Stop does not cut an Abort short."""
    abort, hold = int(Command.ABORT), int(Command.HOLD)
    rig = CompiledRig(st_packaging, SATURDAY)
    rig.scan(3)
    rig.scan(6, hmi={0: RESET, 4: START, 9: STOP})
    assert rig.commands() == [STOP]  # in the same second, so the Reset never reaches the machines
    rig.scan(6, hmi={0: RESET, 2: hold, 8: abort})
    assert rig.commands() == [STOP, abort]
    rig.given.clear()
    rig.scan(8, hmi={0: abort, 1: STOP})
    assert rig.commands()[0] == abort
    assert rig.states() == {State.ABORTED}


@pytest.mark.parametrize("urgent", [STOP, int(Command.ABORT)], ids=["stop", "abort"])
def test_a_stop_goes_out_in_its_own_scan(st_packaging: st_engine.CompiledPlc, urgent: int) -> None:
    """An Abort is for a hand in the machine: it cannot wait out the two seconds of the
    command before it. The test above sees whole seconds, and this one sees the scan."""
    plc = st_packaging.fresh()
    given: list[int] = []
    for scan in range(15):
        if scan in (5, 10):  # the second half a second after the first
            plc.set("PKG_LINE_PACKML_CMD", RESET if scan == 5 else urgent)
        plc.scan(scan * 100_000_000)
        given.append(plc.get("PKG_FILLER_PACKML_CMD"))
    assert given == [0] * 5 + [RESET] * 5 + [urgent] * 5


def test_the_last_command_given_is_the_last_to_reach_the_machines(st_packaging: st_engine.CompiledPlc) -> None:
    """Hold, Unhold, and Hold again within the time the first is out: the second
    Hold was dropped as a repeat, and the Unhold that waited ran the line."""
    hold, unhold = int(Command.HOLD), int(Command.UNHOLD)
    rig = CompiledRig(st_packaging, SATURDAY)
    filler = rig.fed.machines["filler"].pml
    rig.scan(3)
    rig.scan(12, hmi={0: RESET, 1: START})
    assert filler.state == State.EXECUTE
    rig.scan(1, hmi={0: hold, 5: unhold})
    rig.scan(20, hmi={2: hold})
    assert rig.commands()[-1] == hold and filler.state == State.HELD


def test_the_product_valve_and_the_conveyors_are_on_only_in_execute(st_packaging: st_engine.CompiledPlc) -> None:
    """A product valve that is open while the filler is Held or Aborted pours beer on the
    floor, and a conveyor that runs on into a jam breaks the bottles that it brings."""
    plc = st_packaging.fresh()
    conveyors = {n: f"PKG_CONV_HS0{n}_CMD" for n in range(1, 5)}
    valve = "PKG_FILLER_XV01_CMD"
    # the outputs that stop with each machine
    driven = {"RINSER": [conveyors[1]], "FILLER": [valve], "CODER": [conveyors[2]], "LABELER": [],
              "PACKER": [conveyors[3], conveyors[4]], "KEG": []}
    scans = 0

    def off(state: State, **inputs: int) -> list[str]:
        """The outputs that are off with every machine in ``state``, but for ``inputs``."""
        nonlocal scans
        for name, value in ({f"PKG_{machine}_PACKML_STATE": int(state) for machine in driven} | inputs).items():
            plc.set(name, value)
        plc.scan(scans * 100_000_000)
        scans += 1
        return [name for name in (valve, *conveyors.values()) if not plc.get(name)]

    for state in State:
        assert off(state) == ([] if state == State.EXECUTE else [valve, *conveyors.values()]), state.name
    for machine, stopped in driven.items():
        assert off(State.EXECUTE, **{f"PKG_{machine}_PACKML_STATE": int(State.HELD)}) == stopped, machine
    for n, conveyor in conveyors.items():
        assert off(State.EXECUTE, **{f"PKG_CONV_YA0{n}_PV": 1}) == [conveyor]
        assert off(State.EXECUTE, **{f"PKG_CONV_YA0{n}_PV": 0}) == []


def test_the_low_bowl_alarm_is_for_a_lost_supply_and_not_for_a_jam(st_packaging: st_engine.CompiledPlc) -> None:
    """The operator got a low-bowl alarm for a jam of the filler, and none for
    an empty BBT-202, because the switch went out with the filler's Hold."""
    rig = CompiledRig(st_packaging, IN_SHIFT)
    for m in rig.fed.machines.values():
        m.next_jam = float("inf")
    rig.scan(3)
    rig.scan(6, hmi={0: RESET, 1: START})
    rig.scan(120)
    assert rig.fed.machines["filler"].pml.state == State.EXECUTE

    def alarms() -> tuple[int, int]:
        return rig.plc.get("PKG_FILLER_YA01_ALM_STATE"), rig.plc.get("PKG_FILLER_LSL01_ALM_STATE")

    rig.fed.dispatch_event(ScenarioEvent(type="jam", params={"machine": "filler", "duration": 300}))
    rig.scan(200)
    assert alarms() == (1, 0)
    rig.scan(200)
    assert alarms() == (0, 0)
    rig.fed.apply_input("cellar/beer.supply_psia", 0.0)
    rig.scan(100)
    assert alarms() == (0, 1)
    rig.fed.apply_input("cellar/beer.supply_psia", 24.0)
    rig.scan(30)
    assert alarms() == (0, 0)


def test_an_empty_bright_tank_is_a_wait_and_not_an_alarm(st_packaging: st_engine.CompiledPlc) -> None:
    """The bowl-low and the line-held alarms stood through every hour in which the
    cellar had no beer ready, a normal part of the week. A tank that has beer that
    does not arrive is the fault they are for, and a lost level switch reads as one."""
    rig = CompiledRig(st_packaging, IN_SHIFT)
    for m in rig.fed.machines.values():
        m.next_jam = float("inf")
    rig.scan(3)
    rig.scan(6, hmi={0: RESET, 1: START})
    rig.scan(120)

    def shows() -> tuple[int, int, int]:
        """The waiting status, and the low bowl's and the held line's alarms."""
        return (
            rig.plc.get("PKG_BEER_XS01_WAITING"),
            rig.plc.get("PKG_FILLER_LSL01_ALM_STATE"),
            rig.plc.get("PKG_LINE_PACKML_ALM_STATE"),
        )

    def supply(psia: float, empty: float) -> None:
        rig.fed.apply_input("cellar/beer.supply_psia", psia)
        rig.fed.apply_input("cellar/beer.tank_empty", empty)

    supply(24.0, 1.0)  # the last of the tank still runs
    rig.scan(120)
    assert shows() == (0, 0, 0) and rig.fed.machines["filler"].pml.state == State.EXECUTE
    supply(0.0, 1.0)
    for _ in range(15 * 60):
        rig.scan(1)
        assert shows()[1:] == (0, 0)
    assert shows()[0] == 1 and rig.fed.machines["filler"].pml.state == State.HELD
    supply(0.0, 0.0)  # the tank has beer now, and it does not come
    rig.scan(90)
    assert shows() == (0, 1, 0)
    rig.scan(10 * 60)
    assert shows() == (0, 1, 1)
    supply(24.0, 0.0)
    rig.scan(60)
    assert shows() == (0, 0, 0) and rig.fed.machines["filler"].pml.state == State.EXECUTE


def test_a_held_button_is_one_command_and_the_hmi_goes_first(st_packaging: st_engine.CompiledPlc) -> None:
    plc = st_packaging.fresh()
    given: list[int] = []

    def scan(panel: int, hmi: int = 0) -> None:
        plc.set("PKG_PANEL_HS01_PV", panel)
        if hmi:
            plc.set("PKG_LINE_PACKML_CMD", hmi)
        plc.scan(len(given) * 100_000_000)
        given.append(plc.get("PKG_FILLER_PACKML_CMD"))

    for _ in range(3):
        scan(0)
    for _ in range(40):  # the button stays down four seconds
        scan(START)
    for _ in range(10):
        scan(0)
    # one command, on the machines for CMD_TIME, then gone
    pulse = CMD_TIME_S * SCANS_PER_SECOND
    assert given == [0] * 3 + [START] * pulse + [0] * (50 - pulse)
    assert plc.get("PKG_LINE_PACKML_CMD") == 0
    given.clear()
    scan(STOP, hmi=int(Command.HOLD))  # both in one scan
    assert given == [int(Command.HOLD)]
    for _ in range(pulse + 10):
        scan(STOP)
    assert STOP not in given  # the press was spent
    scan(0)
    scan(13)  # not a PackML command
    scan(0)
    assert given[-2:] == [0, 0]


def test_the_program_heats_the_wash_water_only_while_the_washer_is_in_use(
    st_packaging: st_engine.CompiledPlc,
) -> None:
    plc = st_packaging.fresh()
    heats: dict[int, int] = {}
    for i, state in enumerate((State.UNDEFINED, State.STOPPED, State.ABORTED, State.EXECUTE, State.HELD)):
        plc.set("PKG_KEG_TT01_PV", 1000)
        plc.set("PKG_KEG_PACKML_STATE", int(state))
        plc.scan(i * 100_000_000)
        heats[state] = plc.get("PKG_KEG_HS01_CMD")
    assert heats == {State.UNDEFINED: 0, State.STOPPED: 0, State.ABORTED: 0, State.EXECUTE: 1, State.HELD: 1}
    plc.set("PKG_KEG_TT01_PV", 1750)
    plc.scan(600_000_000)
    assert plc.get("PKG_KEG_HS01_CMD") == 0


class Counts:
    """The compiled program with the machines' counters set by hand."""

    SCAN_NS: int = 100_000_000
    STOPPED, EXECUTE = 2, 6
    REJECTERS: tuple[str, ...] = ("RINSER", "FILLER", "CODER", "LABELER", "PACKER")

    def __init__(self, plc: st_engine.CompiledPlc) -> None:
        self.plc = plc.fresh()
        self.ns = 0
        self.filled = 0
        self.line(self.STOPPED)
        self.scan(60)  # past the wait for the first I/O poll

    def scan(self, scans: int = 1) -> None:
        for _ in range(scans):
            self.plc.scan(self.ns)
            self.ns += self.SCAN_NS

    def hours(self, h: float) -> None:
        """Let the clock run: a few scans, hours apart."""
        for _ in range(8):
            self.ns += int(h * 3600e9 / 8)
            self.plc.scan(self.ns)

    def line(self, state: int) -> None:
        self.plc.set("PKG_FILLER_PACKML_STATE", state)

    def machines(self, filled: int, rejects: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)) -> None:
        """The machines count up to these totals, a thousand bottles at a time."""
        while self.filled < filled:
            self.filled = min(self.filled + 1000, filled)
            self.plc.set("PKG_FILLER_PACKML_PROCESSED", self.filled % 65536)
            self.scan(2)
        self.reject(rejects)

    def reject(self, rejects: tuple[int, int, int, int, int]) -> None:
        for name, n in zip(self.REJECTERS, rejects, strict=True):
            self.plc.set(f"PKG_{name}_PACKML_DEFECTIVE", n % 65536)
        self.scan(2)

    def registers(self, state: int, filled: int, rejects: tuple[int, int, int, int, int]) -> None:
        """Whatever the remote I/O answers now."""
        self.line(state)
        self.plc.set("PKG_FILLER_PACKML_PROCESSED", filled)
        self.reject(rejects)

    @property
    def shift(self) -> tuple[int, int, int]:
        """The line's bottles and rejects of the shift, and its OEE (% x 10)."""
        return (self.plc.get("PKG_LINE_PACKML_PROCESSED"), self.plc.get("PKG_LINE_PACKML_DEFECTIVE"),
                self.plc.get("PKG_LINE_KQ01_OEE"))


def test_the_lines_counts_are_the_shifts_and_survive_a_counter_wrap(st_packaging: st_engine.CompiledPlc) -> None:
    """The line showed the filler's lifetime counter as "bottles this shift". The
    machines' counters are 16 bits and never restart: after four shifts the
    filler's wrapped to a few hundred while the rejects stood at several hundred,
    and the shift OEE read 100 % and then far too low."""
    c = Counts(st_packaging)
    c.plc.set("PKG_FILLER_PACKML_SPEED", 300)  # at the setpoint: performance 1
    c.machines(60000, (100, 200, 0, 300, 0))   # what the machines have counted in their lives
    assert c.shift[:2] == (60000, 600)         # no long stop yet: one shift so far
    c.hours(15.5)                              # the night
    c.line(c.EXECUTE)
    c.scan(2)
    assert c.shift == (0, 0, 1000)             # a new shift: nothing filled, nothing lost
    c.machines(60000 + 5000, (110, 220, 0, 320, 0))
    assert c.shift == (5000, 50, 990)
    c.machines(60000 + 7000, (112, 230, 0, 328, 0))  # the filler's counter has wrapped
    assert c.plc.get("PKG_FILLER_PACKML_PROCESSED") == 1464
    assert c.shift == (7000, 70, 990)
    # a stop of two minutes in the shift is not a new shift
    c.line(c.STOPPED)
    c.scan(1200)
    c.line(c.EXECUTE)
    c.scan(2)
    assert c.shift[:2] == (7000, 70)
    # the next morning is
    c.line(c.STOPPED)
    c.hours(15.5)
    assert c.shift[:2] == (7000, 70)           # the counts stay up until the line starts
    c.line(c.EXECUTE)
    c.scan(2)
    assert c.shift[:2] == (0, 0)


def test_the_first_read_of_the_machines_is_not_production(st_packaging: st_engine.CompiledPlc) -> None:
    """After a start of the PLC the counters step from 0 to what the machines hold."""
    plc = st_packaging.fresh()
    ns = 0
    for i in range(80):
        if i == 10:  # the first poll of rio-packaging
            plc.set("PKG_FILLER_PACKML_STATE", Counts.EXECUTE)
            plc.set("PKG_FILLER_PACKML_PROCESSED", 41000)
            plc.set("PKG_LABELER_PACKML_DEFECTIVE", 900)
        plc.scan(ns)
        ns += 100_000_000
    assert (plc.get("PKG_LINE_PACKML_PROCESSED"), plc.get("PKG_LINE_PACKML_DEFECTIVE")) == (0, 0)
    plc.set("PKG_FILLER_PACKML_PROCESSED", 41030)
    plc.scan(ns)
    assert plc.get("PKG_LINE_PACKML_PROCESSED") == 30


def test_a_restart_of_the_remote_io_or_the_machines_is_not_production(st_packaging: st_engine.CompiledPlc) -> None:
    """Every fall of a counter was taken for a wrap. A restarted remote I/O
    answers 0 until it has values, so the shift's counts jumped to 65535 and
    stayed there."""
    c = Counts(st_packaging)
    c.plc.set("PKG_FILLER_PACKML_SPEED", 300)
    c.line(c.EXECUTE)
    c.machines(5000, (0, 10, 0, 40, 0))
    assert c.shift == (5000, 50, 990)
    c.registers(0, 0, (0, 0, 0, 0, 0))  # the I/O module restarted: nothing read yet
    c.scan(100)
    assert c.shift[:2] == (5000, 50) and c.plc.get("PKG_LINE_XS01_RUN") == 0
    # its values come back one after the other, with 20 bottles made meanwhile
    c.registers(c.EXECUTE, 0, (0, 0, 0, 0, 0))
    c.registers(c.EXECUTE, 5020, (0, 10, 0, 0, 0))
    c.reject((0, 10, 0, 41, 0))
    c.scan(100)
    assert c.shift[:2] == (5020, 51) and c.plc.get("PKG_LINE_XS01_RUN") == 1
    # the machines themselves start again: their counters are at 0 for good
    c.registers(c.EXECUTE, 0, (0, 0, 0, 0, 0))
    c.scan(100)
    assert c.shift[:2] == (5020, 51)
    c.registers(c.EXECUTE, 10, (0, 0, 0, 1, 0))
    assert c.shift[:2] == (5030, 52)


def test_more_rejects_than_bottles_is_no_quality(st_packaging: st_engine.CompiledPlc) -> None:
    """The labeler can reject last shift's bottles before this shift's filler
    has made as many. The OEE read 100 % then."""
    c = Counts(st_packaging)
    c.plc.set("PKG_FILLER_PACKML_SPEED", 300)
    c.line(c.EXECUTE)
    c.machines(5, (0, 0, 0, 9, 0))
    assert c.shift == (5, 9, 0)

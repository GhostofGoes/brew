"""Packaging federate: bottling line and keg washer/filler (DESIGN.md §6.3, §9.3).

A SimPy model stepped at 1 s inside the federate. Each machine (rinser,
filler/crowner, date coder, labeler, case packer, keg washer/filler) has a
:class:`~cherrymountain_sim.packml.PackMLMachine`, a nominal rate,
exponential jam intervals (MTBF, in running time) and repair times (MTTR),
and accumulation buffers between machines. A machine with no bottle upstream
is starved and one with a full buffer downstream is blocked; either one
suspends it, and it unsuspends when the cause clears. A jam holds it (an
internal stop) until it is cleared. The filler and the keg filler take
BBT-202's pressure, the filler through its product valve, and hold without it
(DESIGN.md §6.6 #7). They also hold without CO2 for the counterpressure, and
every machine holds without compressed air.

The PLC (plc-packaging) commands each machine through its ``cmd`` register
(PackTags CntrlCmd, applied when the value changes), its mode, and its speed.
Until the PLC writes, a built-in operator runs the packaging shift
(``shift_start`` to ``shift_end`` on weekdays), clears jams, and recovers from
power loss with legal PackML commands only (Abort, Clear, Reset, Start).

A shift packages one bright tank of beer (``bottles_per_shift`` and
``kegs_per_shift``). The line starts once there is beer on line. When the glass for
the shift is through the rinser, or its kegs are filled, that machine has no more
material and suspends, starved; when the last bottle is packed too, the crew stops
the line. Whoever starts it after that gets as much material as there is beer for.

**Fill level and net contents** (DESIGN.md §18A). Each bottle's fill is drawn
from a normal distribution around the filler's target. The fill-level
inspector rejects a bottle whose fill is more than the NIST Handbook 133
maximum allowable variation (0.5 fl oz for a 12 fl oz package) below the
labeled contents; those rejects are the filler's ``ProdDefectiveCount``. The
federate keeps the lot statistics a net-contents check uses (count, mean,
standard deviation, rejects) and the quarterly barrel-equivalent variance
that 27 CFR 25.142(d) holds to 0.5 %, and it states packaged beer in TTB
barrels the way 27 CFR 25.158 does (a 24 x 12 fl oz case is 0.07258 barrel).
"""

from __future__ import annotations

import logging
import random
from collections.abc import Generator
from typing import Any, ClassVar, Literal

import simpy
from pydantic import BaseModel, Field

from cherrymountain_sim.federate import (
    Federate,
    FederateConfig,
    Publication,
    ScenarioEvent,
    SimClock,
    Value,
)
from cherrymountain_sim.packml import (
    Command,
    IllegalTransition,
    Mode,
    PackMLMachine,
    State,
)

LOG: logging.Logger = logging.getLogger("cherrymountain_sim.packaging")

#: Stop reasons (PackTags StopReason.ID).
STOP_NONE: int = 0
STOP_JAM: int = 10
STOP_SUPPLY: int = 20
#: No CO2 for the counterpressure, or no compressed air.
STOP_UTILITY: int = 25
STOP_STARVED: int = 30
STOP_BLOCKED: int = 40
STOP_OPERATOR: int = 50
#: The causes a machine holds itself on, and unholds from once they are gone.
SELF_CLEARING: frozenset[int] = frozenset({STOP_JAM, STOP_SUPPLY, STOP_UTILITY})
#: Bottles per standard US beer barrel (3,968 oz / 12 oz).
BOTTLES_PER_BBL: float = 3968.0 / 12.0
#: Labeled net contents of a bottle, fl oz.
LABELED_FLOZ: float = 12.0
#: NIST Handbook 133 (2026), Appendix A, Table 2-6: the maximum allowable
#: variation for a package labeled more than 11.75 to 17.00 fl oz is 0.5 fl oz.
MAV_FLOZ: float = 0.5
#: 27 CFR 25.158(a): barrel equivalent of a case of 24 twelve-ounce bottles.
BBL_PER_CASE_24X12: float = 0.07258
#: 27 CFR 25.142(d): over a three-month period the barrel equivalent of the
#: bottles filled may not vary from the labeled equivalent by more than 0.5 %.
TTB_NET_CONTENTS_TOLERANCE_PCT: float = 0.5
#: Half-barrel kegs (27 CFR 25.156(a): a keg over 2 % above its rated capacity
#: is taxed on the actual quantity; the model fills to rating).
BBL_PER_KEG: float = 0.5
#: The air pressure at the site (5,200 ft), psia: what an open bowl's absolute
#: transmitter reads.
AMBIENT_PSIA: float = 12.1
#: Filler bowl pressure below which the filler holds, psia.
LOW_BOWL_PSIA: float = 18.0
#: Seconds the filler runs on what its bowl holds while the product valve is
#: shut, before it holds on a low bowl. plc-packaging opens the valve only once
#: it reads the filler in Execute, a scan and a poll later; with no allowance
#: the filler held before the valve ever opened, and the PLC then kept the
#: valve shut because the filler was not executing.
BOWL_RESERVE_S: float = 10.0
#: CO2 header pressure below which the filler and the keg filler cannot hold the
#: counterpressure they fill against, psig: what the manual of a 24 to 36 bottle/min
#: filler asks for at the machine (Meheen M4/M6, DESIGN.md §21.4). The header runs at
#: 60, its alarm is at 40, and the bright tank's head is about 14.
MIN_CO2_PSIG: float = 25.0
#: Air header pressure below which a machine's cylinders do not work, psig: a keg
#: washer's valves need 60 (Premier Stainless), and a filler needs 90 (Wild Goose
#: Meheen). The header runs at 100 to 120, and its low alarm is at 90 too.
MIN_AIR_PSIG: float = 60.0
FILLER_AIR_PSIG: float = 90.0
#: The machines that take beer from the bright tank on line.
FILLERS: frozenset[str] = frozenset({"filler", "kegger"})
#: What the keg filler draws while it fills, gal/min (15.5 gal in 3 min).
KEG_GPM: float = 15.5 / 3.0
#: The keg washer's hot water: a 20 gal (75 L) tank, as washers of this size have
#: (DESIGN.md §9.3), with a 12 kW heater. A keg takes about a gallon of it, which cold
#: water replaces (an assumption: the makers give the water of the whole cycle). At a
#: keg every three minutes the heater runs a little over half the time.
WASH_HEATER_KW: float = 12.0
WASH_TANK_L: float = 75.0
WASH_KEG_L: float = 4.0
WASH_KJ_PER_F: float = WASH_TANK_L * 4.186 / 1.8
#: Heat the tank loses to the room, kW per °F over it (0.5 kW at 170 °F).
WASH_LOSS_KW_PER_F: float = 0.005
WASH_ROOM_F: float = 70.0
WASH_COLD_F: float = 60.0
#: Water boils at 202 °F at the site's pressure: the tank gets no hotter.
WASH_BOIL_F: float = 202.0
#: The thermostat of the wash water, as plc-packaging has it, °F.
WASH_ON_F: float = 165.0
WASH_OFF_F: float = 175.0
BOTTLE_LINE: tuple[str, ...] = ("rinser", "filler", "coder", "labeler", "packer")
#: What the photo-eyes of a conveyor watch: the buffers on it (buffers[i] feeds
#: BOTTLE_LINE[i]) and the machines it feeds. Conveyor 1 brings glass to the
#: rinser, 2 runs from the filler past the date coder to the labeler, 3 from the
#: labeler to the packer, and 4 takes the cases away. The model has no queue of
#: glass and none of cases, so the accumulation eyes of 1 and 4 stay clear; the
#: rinser and the filler are one block, with no eye between them.
CONVEYORS: dict[str, tuple[tuple[int, ...], tuple[str, ...]]] = {
    "conv1": ((0,), ("rinser",)),
    "conv2": ((2, 3), ("coder", "labeler")),
    "conv3": ((4,), ("packer",)),
    "conv4": ((5,), ()),
}


class MachineSpec(BaseModel):
    """Nominal rate and reliability of one machine."""

    rate_bpm: float
    mtbf_min: float
    mttr_min: float
    reject: float = 0.0
    kw: float = 2.0


class FillSpec(BaseModel):
    """The filler's fill-volume distribution (fl oz). The target sits above the
    label so the lot averages at least the labeled quantity (Handbook 133),
    but not so far above that the quarterly barrel equivalent drifts past the
    0.5 % TTB tolerance (27 CFR 25.142(d)); 12.04 fl oz is 0.33 % over."""

    target_floz: float = 12.04
    sigma_floz: float = 0.20


class FillRecord(BaseModel):
    """Net-contents statistics of the bottles filled (a running lot)."""

    count: int = 0
    sum_floz: float = 0.0
    sumsq_floz: float = 0.0
    under_mav: int = 0
    quarter: str = ""
    quarter_bottles: int = 0
    quarter_sum_floz: float = 0.0

    @property
    def mean_floz(self) -> float:
        """Mean fill of the accepted bottles."""
        return self.sum_floz / self.count if self.count else 0.0

    @property
    def std_floz(self) -> float:
        """Sample standard deviation of the accepted fills."""
        if self.count < 2:
            return 0.0
        var = (self.sumsq_floz - self.sum_floz**2 / self.count) / (self.count - 1)
        return max(var, 0.0) ** 0.5

    @property
    def quarter_variance_pct(self) -> float:
        """Actual against labeled barrel equivalent this quarter (25.142(d))."""
        labeled = self.quarter_bottles * LABELED_FLOZ
        return 100.0 * (self.quarter_sum_floz - labeled) / labeled if labeled else 0.0


SPECS: dict[str, MachineSpec] = {
    "rinser": MachineSpec(rate_bpm=34, mtbf_min=240, mttr_min=3, kw=2.0),
    # The filler's fill-level rejects come from the fill model; `reject` here
    # covers its other defects (crowns, breakage).
    "filler": MachineSpec(rate_bpm=30, mtbf_min=180, mttr_min=4, reject=0.002, kw=7.0),
    "coder": MachineSpec(rate_bpm=36, mtbf_min=480, mttr_min=2, kw=1.0),
    "labeler": MachineSpec(rate_bpm=33, mtbf_min=90, mttr_min=5, reject=0.003, kw=3.0),
    "packer": MachineSpec(rate_bpm=34, mtbf_min=150, mttr_min=4, kw=6.0),
    "kegger": MachineSpec(
        rate_bpm=1 / 3, mtbf_min=600, mttr_min=10, reject=0.01, kw=1.5
    ),
}
#: Accumulation between machines (bottles).
BUFFER_CAPACITY: int = 120
#: Seconds a machine waits starved or blocked before it suspends.
SUSPEND_AFTER_S: float = 5.0
#: Seconds the line operator holds a button of the panel down: a few steps of
#: the federation, which passes the panel on to plc-packaging once a second.
PANEL_PRESS_S: float = 3.0
#: Seconds between two presses: the machines' states take a few seconds to show
#: what the last one did (PLC scan, Modbus write, PackML transition, poll).
PANEL_PAUSE_S: float = 5.0
#: States a line command gets a machine out of, and the command that does.
_LINE_STEPS: tuple[tuple[frozenset[State], Command], ...] = (
    (frozenset({State.ABORTED}), Command.CLEAR),
    (frozenset({State.STOPPED, State.COMPLETE}), Command.RESET),
    (frozenset({State.IDLE}), Command.START),
)
_AT_REST: frozenset[State] = frozenset(
    {State.STOPPED, State.STOPPING, State.ABORTED, State.ABORTING}
)
#: The commands that keep a machine waiting until the operator releases it, and
#: the states they are for.
_COMMANDED_REST: dict[Command, tuple[State, State]] = {
    Command.HOLD: (State.HOLDING, State.HELD),
    Command.SUSPEND: (State.SUSPENDING, State.SUSPENDED),
}


class PackagingSettings(BaseModel):
    """Packaging sim settings (helics.json ``sim``)."""

    autopilot: Literal["auto", "on", "off"] = "auto"
    seed: int = 0
    shift_start: str = "06:00"
    shift_end: str = "14:30"
    shift_weekdays: list[int] = [0, 1, 2, 3, 4]
    #: The shift's order, in empty bottles and in kegs: the 28 bbl that a racked
    #: fermenter leaves in a bright tank, half bottled (14.5 bbl) and half kegged
    #: (13.5 bbl). With a 0 in one of them the line packages that until the shift ends.
    bottles_per_shift: int = Field(default=4800, ge=0)
    kegs_per_shift: int = Field(default=27, ge=0)
    #: Seconds the line operator takes to notice a line that stopped during
    #: the shift and start it again at the panel. 0: the operator only starts
    #: the line at the start of the shift and stops it at the end.
    operator_react_s: float = Field(default=120.0, ge=0.0)
    fill: FillSpec = FillSpec()


class Machine:
    """One machine: PackML state, counters, jam state, SimPy process."""

    name: str
    spec: MachineSpec
    pml: PackMLMachine
    processed: int
    defective: int
    stop_reason: int
    jammed_until: float
    #: Seconds of work left until the machine jams. The time it stands does not
    #: count: a night at rest used to jam every machine at the start of a shift.
    next_jam: float
    speed_sp: float
    #: The part of the next bottle (or keg) that is done.
    progress: float
    #: It worked through the last second: in Execute, with nothing in its way.
    running: bool
    wait_s: float
    #: Seconds the filler has run with its product valve shut.
    dry_s: float
    last_cmd: int
    last_mode: int

    def __init__(self, name: str, spec: MachineSpec, rng: random.Random) -> None:
        self.name = name
        self.spec = spec
        self.pml = PackMLMachine(name=name)
        self.processed = 0
        self.defective = 0
        self.stop_reason = STOP_OPERATOR
        self.jammed_until = -1.0
        self.next_jam = rng.expovariate(1.0 / (spec.mtbf_min * 60))
        self.speed_sp = spec.rate_bpm
        self.progress = 0.0
        self.running = False
        self.wait_s = 0.0
        self.dry_s = 0.0
        self.last_cmd = 0
        self.last_mode = int(Mode.PRODUCTION)

    @property
    def executing(self) -> bool:
        """In Execute."""
        return self.pml.state == State.EXECUTE

    def apply(self, cmd: Command) -> bool:
        """Apply a command if it is legal now; returns whether it was."""
        try:
            self.pml.command(cmd)
        except IllegalTransition:
            return False
        if cmd in (Command.STOP, Command.ABORT):
            self.stop_reason = STOP_OPERATOR
        return True

    def one_done(self) -> bool:
        """Do a second's work at the speed set now; True when that finishes a
        bottle (or a keg). The speed counts second by second: a whole cycle timed
        at its start kept the filler at a speed it was given for a moment."""
        self.progress += self.speed_sp / 60.0
        if self.progress < 1.0 - 1e-9:
            return False
        self.progress -= 1.0
        return True


class PackagingFederate(Federate):
    """The packaging federate."""

    name: ClassVar[str] = "packaging"
    settings: PackagingSettings
    rng: random.Random
    env: simpy.Environment
    machines: dict[str, Machine]
    buffers: list[simpy.Container]
    cases: int
    kegs: int
    bottles_total: int
    shift_bottles: int
    product_open: bool
    heater: bool
    wash_f: float
    shift_days: set[str]
    fill: FillRecord
    #: The code of the panel button the line operator holds down (0: none).
    panel_cmd: int
    panel_release_t: float
    panel_next_t: float
    panel_presses: int
    #: Bottles into the rinser and kegs into the washer since the shift began.
    shift_glass: int
    shift_kegs: int
    #: The shift's order is filled.
    shift_done: bool
    #: The operator has a shift to end: set when one starts, cleared once the
    #: line is at rest after it.
    shift_open: bool
    #: The line has run this shift, so a stop now is one to notice, not the
    #: start of the shift.
    shift_up: bool
    #: When the line was first seen needing a command (None: it needs none).
    line_down_since: float | None

    def __init__(self, cfg: FederateConfig, clock: SimClock | None = None) -> None:
        super().__init__(cfg, clock)
        self.settings = PackagingSettings.model_validate(cfg.sim)
        self.rng = random.Random(self.settings.seed)
        self.fill = FillRecord()
        self.env = simpy.Environment()
        self.machines = {
            n: Machine(n, SPECS[n], self.rng) for n in (*BOTTLE_LINE, "kegger")
        }
        # buffers[i] feeds BOTTLE_LINE[i]; the depalletizer supplies glass freely.
        self.buffers = [
            simpy.Container(self.env, capacity=BUFFER_CAPACITY, init=0)
            for _ in range(len(BOTTLE_LINE) + 1)
        ]
        self.cases = 0
        self.kegs = 0
        self.bottles_total = 0
        self.shift_bottles = 0
        self.product_open = False
        self.heater = False
        self.wash_f = WASH_ROOM_F
        self.shift_days = set()
        self.panel_cmd = 0
        self.panel_release_t = 0.0
        self.panel_next_t = 0.0
        self.panel_presses = 0
        self.shift_glass = 0
        self.shift_kegs = 0
        self.shift_done = False
        self.shift_open = False
        self.shift_up = False
        self.line_down_since = None
        self._start_line()

    def _start_line(self) -> None:
        """Start the machines' SimPy processes. Each does a second's work at a time and
        keeps what it needs in its machine, so they can start at any second."""
        for i, name in enumerate(BOTTLE_LINE):
            self.env.process(self._run(self.machines[name], i))
        self.env.process(self._kegger())

    def __getstate__(self) -> dict[str, Any]:
        """The clock and the fill of the buffers in place of SimPy's objects, which
        hold the running processes (saved.py)."""
        levels = [b.level for b in self.buffers]
        return {**self.__dict__, "env": self.env.now, "buffers": levels}

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self.env = simpy.Environment(initial_time=state["env"])
        self.buffers = [
            simpy.Container(self.env, capacity=BUFFER_CAPACITY, init=level)
            for level in state["buffers"]
        ]
        self._start_line()

    # -- authority and commands --------------------------------------------------------

    @property
    def autopilot(self) -> bool:
        """True while the built-in operator runs the shift."""
        mode = self.settings.autopilot
        return mode == "on" or (mode == "auto" and not self.plc_driving)

    def on_write(self, device: str, point: str, value: Any) -> None:
        """PackML commands act on change; speed and valves are levels."""
        m = self.machines.get("kegger" if device == "kegger" else device)
        if point == "product_valve":
            self.product_open = bool(value)
        elif point == "heater":
            self.heater = bool(value)
        elif m is None:
            return  # conveyor run commands: the conveyors follow the machines
        elif point == "cmd":
            if int(value) != m.last_cmd and int(value) in Command._value2member_map_:
                m.last_cmd = int(value)
                if int(value):
                    self._command(m, Command(int(value)))
        elif point == "mode_cmd":
            if int(value) != m.last_mode and int(value) in Mode._value2member_map_:
                try:
                    m.pml.set_mode(Mode(int(value)))
                    m.last_mode = int(value)
                except IllegalTransition:
                    pass
        elif point == "speed_sp_bpm":
            m.speed_sp = min(max(float(value), 0.0), m.spec.rate_bpm * 1.1)

    @staticmethod
    def _command(m: Machine, cmd: Command) -> None:
        """Give a machine a command from outside. A commanded Hold or Suspend is
        the operator's, also on a machine that already held or suspended itself,
        so that :meth:`_recover` does not undo it."""
        m.apply(cmd)
        if m.pml.state in _COMMANDED_REST.get(cmd, ()):
            m.stop_reason = STOP_OPERATOR

    def on_event(self, event: ScenarioEvent) -> None:
        """``jam``: jam a machine for ``duration`` seconds. A machine the line
        does not have raises, and the event is logged as dropped."""
        super().on_event(event)
        if event.type == "jam":
            name = str(event.params.get("machine", "labeler"))
            name = {"capper": "filler", "depalletizer": "rinser"}.get(name, name)
            self._jam(self.machines[name], float(event.params.get("duration", 300.0)))

    def _jam(self, m: Machine, seconds: float) -> None:
        """Jam a machine. One that runs holds on it now; one that does not keeps
        its state and its stop reason, and holds when it runs again before the
        jam is cleared (:meth:`_works`)."""
        m.jammed_until = self.env.now + seconds
        if m.executing:
            m.stop_reason = STOP_JAM
            m.apply(Command.HOLD)

    # -- SimPy processes ---------------------------------------------------------------

    def _fault(self, m: Machine) -> int:
        """What keeps a machine from running now, of the causes that clear without
        a command (its stop reason, STOP_NONE for nothing)."""
        if self.env.now < m.jammed_until:
            return STOP_JAM
        air_psig = FILLER_AIR_PSIG if m.name == "filler" else MIN_AIR_PSIG
        if self.input("utilities/air.psig", 100.0) < air_psig:
            return STOP_UTILITY
        if m.name in FILLERS:
            if self.supply_psia < LOW_BOWL_PSIA:
                return STOP_SUPPLY
            if self.input("utilities/co2.supply_psig", 60.0) < MIN_CO2_PSIG:
                return STOP_UTILITY
        return STOP_NONE

    def _works(self, m: Machine, starved: bool = False, blocked: bool = False) -> bool:
        """Whether a machine works through this second. It holds itself on a jam or
        a lost supply, and suspends itself after a while starved or blocked."""
        m.running = False
        if not m.executing or m.speed_sp <= 0:
            m.dry_s = 0.0
            return False
        if m.next_jam <= 0:
            m.next_jam = self.rng.expovariate(1.0 / (m.spec.mtbf_min * 60))
            self._jam(m, self.rng.expovariate(1.0 / (m.spec.mttr_min * 60)))
            return False
        cause = self._fault(m)
        if m.name == "filler" and cause == STOP_NONE:
            # A low supply holds the filler at once; a shut product valve leaves
            # what the bowl holds.
            m.dry_s = 0.0 if self.product_open else m.dry_s + 1.0
            if m.dry_s >= BOWL_RESERVE_S:
                cause = STOP_SUPPLY
        if cause != STOP_NONE:
            m.stop_reason = cause
            m.apply(Command.HOLD)
            return False
        if m.dry_s > 0:
            return False
        if starved or blocked:
            m.wait_s += 1.0
            if m.wait_s >= SUSPEND_AFTER_S:
                m.stop_reason = STOP_STARVED if starved else STOP_BLOCKED
                m.apply(Command.SUSPEND)
            return False
        m.wait_s = 0.0
        m.stop_reason = STOP_NONE
        m.next_jam -= 1.0
        m.running = True
        return True

    def _run(self, m: Machine, i: int) -> Generator[simpy.Event, Any, None]:
        upstream = self.buffers[i]
        downstream = self.buffers[i + 1]
        while True:
            starved = self._starved(m)
            blocked = (
                i < len(BOTTLE_LINE) - 1 and downstream.level >= downstream.capacity
            )
            if self._works(m, starved, blocked) and m.one_done():
                if i > 0:
                    yield upstream.get(1)
                else:
                    self.shift_glass += 1
                m.processed += 1
                if self.rng.random() < m.spec.reject or (
                    m.name == "filler" and not self._fill_accepted()
                ):
                    m.defective += 1  # rejected bottles leave the line
                elif m.name == "packer":
                    self.bottles_total += 1
                    self.shift_bottles += 1
                    if self.bottles_total % 24 == 0:
                        self.cases += 1
                else:
                    yield downstream.put(1)
            yield self.env.timeout(1.0)

    def _fill_accepted(self) -> bool:
        """Fill one bottle; the fill-level inspector rejects an unreasonable
        minus error (more than the MAV under the labeled contents)."""
        f = self.fill
        spec = self.settings.fill
        fill = self.rng.gauss(spec.target_floz, spec.sigma_floz)
        quarter = f"{self.now.year}Q{(self.now.month - 1) // 3 + 1}"
        if quarter != f.quarter:
            f.quarter, f.quarter_bottles, f.quarter_sum_floz = quarter, 0, 0.0
        if fill < LABELED_FLOZ - MAV_FLOZ:
            f.under_mav += 1
            return False
        f.count += 1
        f.sum_floz += fill
        f.sumsq_floz += fill * fill
        f.quarter_bottles += 1
        f.quarter_sum_floz += fill
        return True

    def _kegger(self) -> Generator[simpy.Event, Any, None]:
        m = self.machines["kegger"]
        while True:
            if self._works(m, self._starved(m)) and m.one_done():
                self.shift_kegs += 1
                self.wash_f += (WASH_COLD_F - self.wash_f) * WASH_KEG_L / WASH_TANK_L
                m.processed += 1
                if self.rng.random() < m.spec.reject:
                    m.defective += 1
                else:
                    self.kegs += 1
            yield self.env.timeout(1.0)

    def _starved(self, m: Machine) -> bool:
        """Whether a machine has nothing to work on: no bottle in the buffer before
        it. The rinser and the keg washer get theirs from the crew, which loads no
        more than the shift's order until it has stopped the line."""
        s = self.settings
        if m.name == "kegger":
            return self.shift_open and 0 < s.kegs_per_shift <= self.shift_kegs
        i = BOTTLE_LINE.index(m.name)
        if i > 0:
            return self.buffers[i].level < 1
        return self.shift_open and 0 < s.bottles_per_shift <= self.shift_glass

    # -- the operator ------------------------------------------------------------------

    def _working(self) -> bool:
        """True while the crew keeps the line up: in the shift, from when there is beer
        on line until the shift's order is filled and the last bottle is packed."""
        in_shift = self._shift()
        if in_shift and not self.shift_done:
            loaded = all(self._starved(self.machines[n]) for n in ("rinser", "kegger"))
            if loaded and all(b.level < 1 for b in self.buffers[1:-1]):
                self.shift_done = True
                LOG.info("packaging: the shift's order is filled, %d bottles and %d kegs", self.shift_bottles, self.shift_kegs)
        beer = self.input("cellar/beer.tank_empty", 0.0) < 0.5
        return in_shift and not self.shift_done and (self.shift_up or beer)

    def _shift(self) -> bool:
        """True during the shift. The first time in a day's shift, the shift's
        counts start again."""
        s = self.settings
        now = self.now
        start = tuple(int(x) for x in s.shift_start.split(":"))
        end = tuple(int(x) for x in s.shift_end.split(":"))
        in_shift = (
            now.weekday() in s.shift_weekdays and start <= (now.hour, now.minute) < end
        )
        day = now.date().isoformat()
        if in_shift and day not in self.shift_days:
            self.shift_days.add(day)
            self.shift_bottles = self.shift_glass = self.shift_kegs = 0
            self.shift_done = False
            self.shift_open = True
            self.shift_up = False
            self.line_down_since = None
        return in_shift

    @property
    def panel_operator(self) -> bool:
        """True while the line operator works the shift at the panel: the PLC
        drives the line, so the built-in operator does not command the machines
        (:attr:`autopilot`), and somebody has to start the line."""
        return self.settings.autopilot == "auto" and self.plc_driving

    def _line_wants(self) -> Command | None:
        """The line command that moves the line toward running, if it needs one.
        A Held or Suspended machine needs none: a jam and a low bowl clear
        themselves (:meth:`_recover`), and a commanded Hold is somebody's choice."""
        states = {m.pml.state for m in self.machines.values()}
        return next((cmd for at, cmd in _LINE_STEPS if states & at), None)

    def _press(self, cmd: Command) -> None:
        self.panel_cmd = int(cmd)
        self.panel_release_t = self.t + PANEL_PRESS_S
        self.panel_next_t = self.panel_release_t + PANEL_PAUSE_S
        self.panel_presses += 1
        LOG.info("packaging: the line operator presses %s at the panel", cmd.name.title())

    def _panel(self, powered: bool) -> None:
        """The line operator at the panel, while the PLC drives the line: start
        the line when the shift starts, stop it when its order is filled or the
        shift ends, and start it again when it has stood stopped for
        ``operator_react_s`` before that (after a power cut, or a Stop nobody at
        the line asked for)."""
        if self.panel_cmd and self.t >= self.panel_release_t:
            self.panel_cmd = 0
        working = self._working()
        if self.panel_cmd or self.t < self.panel_next_t:
            return
        if not working:
            if not self.shift_open:
                return
            if all(m.pml.state in _AT_REST for m in self.machines.values()):
                self.shift_open = False
            else:
                self._press(Command.STOP)
            return
        self.shift_open = True
        want = self._line_wants() if powered else None
        if want is None:
            self.line_down_since = None
            self.shift_up = self.shift_up or (
                powered and any(m.executing for m in self.machines.values())
            )
            return
        if self.line_down_since is None:
            self.line_down_since = self.t
        react = self.settings.operator_react_s
        if not self.shift_up or (0 < react <= self.t - self.line_down_since):
            self._press(want)

    def _operator(self) -> None:
        working = self._working()
        powered = self.powered
        self.shift_open = working
        self.shift_up = self.shift_up or any(m.executing for m in self.machines.values())
        self.product_open = working and powered
        if not (working and powered) or self.wash_f >= WASH_OFF_F:
            self.heater = False
        elif self.wash_f < WASH_ON_F:
            self.heater = True
        for m in self.machines.values():
            # The operator takes over what the PLC left, and an OpenPLC that
            # stops leaves 0 in every output: the machines' speeds too.
            m.speed_sp = m.spec.rate_bpm
            st = m.pml.state
            if not working or not powered:
                if st not in (
                    State.STOPPED,
                    State.STOPPING,
                    State.ABORTED,
                    State.ABORTING,
                ):
                    m.apply(Command.STOP)
                continue
            if st == State.ABORTED:
                m.apply(Command.CLEAR)
            elif st in (State.STOPPED, State.COMPLETE):
                m.apply(Command.RESET)
            elif st == State.IDLE:
                m.apply(Command.START)

    def _recover(self) -> None:
        """What each machine and the people at the line do themselves, whoever
        commands the line (the autopilot or plc-packaging, which only relays
        the operator's line command): a starved or blocked machine unsuspends
        once it has a bottle to take or room to put one (its own sensors,
        PackML's Suspended), the line operator clears a jam and unholds the
        machine once the jam's time is up, and a machine that held for want of
        beer, CO2, or air unholds once that is back. A Hold or Suspend that was
        commanded (stop reason STOP_OPERATOR) stays."""
        last = len(BOTTLE_LINE) - 1
        for m in self.machines.values():
            st = m.pml.state
            if st == State.SUSPENDED and m.stop_reason in (STOP_STARVED, STOP_BLOCKED):
                i = BOTTLE_LINE.index(m.name) if m.name in BOTTLE_LINE else last
                blocked = i < last and self.buffers[i + 1].level >= self.buffers[i + 1].capacity
                if not (self._starved(m) or blocked):
                    m.apply(Command.UNSUSPEND)
            elif st == State.HELD and m.stop_reason in SELF_CLEARING:
                cause = self._fault(m)
                if cause == STOP_NONE:
                    m.apply(Command.UNHOLD)
                else:
                    m.stop_reason = cause

    # -- dynamics ----------------------------------------------------------------------

    @property
    def supply_psia(self) -> float:
        """Pressure at the filler's product valve: the beer line from the bright
        tank on line, which is at 0 when no tank is (the cellar closed the
        outlet of an empty tank, or the tank ran dry)."""
        return max(self.input("cellar/beer.supply_psia", 25.0) - 1.0, 0.0)

    @property
    def bowl_psia(self) -> float:
        """Filler bowl pressure: the supply through the open product valve, and
        the air around it with the valve shut or no beer behind it."""
        return max(self.supply_psia, AMBIENT_PSIA) if self.product_open else AMBIENT_PSIA

    @property
    def low_bowl(self) -> bool:
        """The filler's product supply switch: no beer behind the product valve,
        or a filler that ran dry behind a shut one. Not the bowl's pressure:
        plc-packaging shuts the valve whenever the filler leaves Execute, so that
        reads the air in every jam, and one second after the beer is lost."""
        filler = self.machines["filler"]
        return self.supply_psia < LOW_BOWL_PSIA or filler.stop_reason == STOP_SUPPLY

    @property
    def powered(self) -> bool:
        """The packaging bus (PP-PKG) is energized."""
        return self.input("power/bus.pkg.energized", 1.0) >= 0.5

    @property
    def heater_kw(self) -> float:
        """What the wash heater draws: nothing on a dead bus, whatever its command."""
        return WASH_HEATER_KW if self.heater and self.powered else 0.0

    def _wash(self, dt: float) -> None:
        """The wash water's temperature: the heater against the loss to the room."""
        kw = self.heater_kw - WASH_LOSS_KW_PER_F * (self.wash_f - WASH_ROOM_F)
        self.wash_f = min(self.wash_f + kw * dt / WASH_KJ_PER_F, WASH_BOIL_F)

    def advance(self, wall_dt_s: float) -> None:
        """Run the line ``wall_dt_s`` seconds."""
        powered = self.powered
        if not powered:
            for m in self.machines.values():
                if m.pml.state not in (State.ABORTED, State.ABORTING):
                    m.apply(Command.ABORT)
        if self.autopilot:
            self._operator()
            self.panel_cmd = 0
        elif self.panel_operator:
            self._panel(powered)
        if powered:
            self._recover()
        for m in self.machines.values():
            m.pml.step(wall_dt_s)
        self._wash(wall_dt_s)
        self.env.run(until=self.env.now + wall_dt_s)

    # -- publications ------------------------------------------------------------------

    def point_value(self, pub: Publication) -> Value:
        """A rio-packaging point."""
        device, point = pub.device or "", pub.point or ""
        if device in CONVEYORS:
            buffers, feeds = CONVEYORS[device]
            match point:
                case "accum_eye":
                    return any(self.buffers[i].level > 0.8 * BUFFER_CAPACITY for i in buffers)
                case "jam_eye":
                    return any(self.env.now < self.machines[n].jammed_until for n in feeds)
                case "run":
                    return any(m.executing for m in self.machines.values())
        if device == "linepanel":
            return float(self.panel_cmd)
        if device == "beersupply":  # the cellar's switch, wired to the line's I/O
            return self.input("cellar/beer.tank_empty", 0.0) >= 0.5
        m = self.machines[device]
        match point:
            case "state":
                return float(int(m.pml.state))
            case "mode":
                return float(int(m.pml.mode))
            case "speed_bpm":
                return m.speed_sp if m.executing and m.stop_reason == STOP_NONE else 0.0
            case "processed":
                return float(m.processed % 65536)
            case "defective":
                return float(m.defective % 65536)
            case "stop_reason":
                return float(m.stop_reason)
            case "jammed":
                return self.env.now < m.jammed_until
            case "bowl_psia":
                return self.bowl_psia
            case "low_bowl":
                return self.low_bowl
            case "product_valve":
                return self.product_open
            case "wash_temp_f":
                return self.wash_f
            case "heater":
                return self.heater
            case "cmd":
                return float(m.last_cmd)
            case "mode_cmd":
                return float(m.last_mode)
            case "speed_sp_bpm":
                return m.speed_sp
        raise KeyError(f"no model value for {pub.key}")

    def output_value(self, name: str) -> Value:
        """Outputs to utilities, the cellar, power, and sim-ctl. A filler draws
        beer and CO2 only in the seconds it fills."""
        filler, kegger = self.machines["filler"], self.machines["kegger"]
        bpm = filler.speed_sp if filler.running else 0.0
        running = sum(1 for n in BOTTLE_LINE if self.machines[n].executing)
        match name:
            case "co2.draw_slpm":
                return 0.25 * bpm + (2.0 if kegger.running else 0.0)
            case "air.demand_scfm":
                return 8.0 + 3.0 * running
            case "beer.draw_gpm":
                return bpm * 12.0 / 128.0 + (KEG_GPM if kegger.running else 0.0)
            case "line.state":
                return float(int(filler.pml.state))
            case "line.bottles":
                return float(self.shift_bottles)
            case "bottles.total":
                return float(self.bottles_total)
            case "kegs.total":
                return float(self.kegs)
            # Compliance figures for the KPI API (DESIGN.md §18A).
            case "ttb.bbl":
                ttb = self.ttb()
                return float(ttb["bbl_bottled"]) + float(ttb["bbl_kegged"])
            case "fill.mean_floz":
                return self.fill.mean_floz
            case "fill.under_mav":
                return float(self.fill.under_mav)
            case "load.line.kw":
                if not self.powered:
                    return 0.0
                kw = sum(
                    self.machines[n].spec.kw
                    for n in BOTTLE_LINE
                    if self.machines[n].executing
                )
                return kw + (4.0 if running else 0.5)
            case "load.kegwasher.kw":
                return self.heater_kw + (1.5 if kegger.executing else 0.0)
        raise KeyError(f"no output {name}")

    def oee(self) -> dict[str, float]:
        """Shift availability, performance, quality (filler as the bottleneck)."""
        f = self.machines["filler"]
        execute = sum(
            v for k, v in f.pml.state_time_s.items() if k.endswith(".EXECUTE")
        )
        planned = execute + sum(
            v
            for k, v in f.pml.state_time_s.items()
            if k.endswith((".HELD", ".HOLDING", ".SUSPENDED", ".SUSPENDING"))
        )
        ideal = execute / 60.0 * f.spec.rate_bpm
        availability = execute / planned if planned else 0.0
        performance = f.processed / ideal if ideal else 0.0
        quality = 1.0 - f.defective / f.processed if f.processed else 0.0
        return {
            "availability": availability,
            "performance": min(performance, 1.0),
            "quality": quality,
            "oee": availability * min(performance, 1.0) * quality,
        }

    def ttb(self) -> dict[str, float | str]:
        """Packaged beer in TTB barrels (27 CFR 25.158 cases, 25.156 kegs) and
        the net-contents variance of 27 CFR 25.142(d)."""
        f = self.fill
        return {
            "bbl_bottled": round(self.cases * BBL_PER_CASE_24X12, 5),
            "bbl_kegged": round(self.kegs * BBL_PER_KEG, 5),
            "quarter": f.quarter,
            "net_contents_variance_pct": round(f.quarter_variance_pct, 3),
            "net_contents_tolerance_pct": TTB_NET_CONTENTS_TOLERANCE_PCT,
        }

    def truth(self) -> dict[str, Any]:
        """Published values plus counts, OEE, every machine's state, the fill
        statistics, and the TTB barrel figures."""
        doc = super().truth()
        f = self.fill
        doc["packaging"] = {
            "bottles": self.bottles_total,
            "cases": self.cases,
            "kegs": self.kegs,
            "bbl": self.bottles_total / BOTTLES_PER_BBL + self.kegs * BBL_PER_KEG,
            "oee": self.oee(),
            "states": {n: m.pml.state.name for n, m in self.machines.items()},
            # who commands the line: the built-in operator, the line operator
            # at the panel (through the PLC), or nobody in the simulation
            "operator": "autopilot" if self.autopilot else "panel" if self.panel_operator else "none",
            "panel_presses": self.panel_presses,
        }
        doc["fill"] = {
            "labeled_floz": LABELED_FLOZ,
            "mav_floz": MAV_FLOZ,
            "count": f.count,
            "mean_floz": round(f.mean_floz, 3),
            "std_floz": round(f.std_floz, 3),
            "under_mav_rejects": f.under_mav,
        }
        doc["ttb"] = self.ttb()
        return doc

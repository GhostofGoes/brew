"""Brewhouse federate: mill, liquor tanks, mash/lauter tun, kettle, knockout.

Physics from :mod:`cherrymountain_sim.brewing` (DESIGN.md §9.3) in wall time,
at 1 s steps. Every field point of ``rio-brewhouse`` is either a measurement
the model computes or a command (valves, pumps, speed references) the model
obeys.

**Who drives the commands.** In the full range plc-brewhouse runs the ISA-88
phases and writes the commands through rio-brewhouse, sequenced by the FUXA
batch engine. Until the PLC writes, a built-in operator (:class:`Autopilot`)
runs the double-brew day of the recipe, so the plant moves on its own (sim
settings ``autopilot``: ``auto`` hands control to the PLC on its first write,
``on`` keeps it, ``off`` never runs it).

**Who starts a brew day.** A brew day is requested at ``auto_start`` on the
``brew_weekdays`` and by the ``start-batch`` scenario event. While the
autopilot drives, the request queues brews in it. While the PLC drives, it
raises the brewhouse panel's request counter (``panel.requests``, a RIO input),
which the batch engine reads through the PLC and answers with the count it has
accepted (``panel.accepted``, written back through the PLC). A request nobody
accepts (the engine's host is down) stays at the panel: it is counted, logged
after :data:`PANEL_ACK_WARN_S`, and kept in the ground truth, and the engine
takes it when it returns. Nothing is dropped, and the autopilot does not adopt
it. The other way, a PLC that has driven for :data:`HAND_OVER_S` gets the brews that
the autopilot had not mashed in: they go to the panel. The ``withdraw-batch`` event
takes back the brews of a request that have not started: out of the autopilot's queue,
or with a second counter at the panel (``panel.withdrawn``), which the engine takes off
its queue.

Simplifications: grist and liquor mix instantly; the whirlpool cools the wort
to its stand temperature with a 5-minute time constant (the operator's
recirculation through the HX); the CLT refills from the RO permeate tank at the
groundwater temperature.
"""

from __future__ import annotations

import logging
import math
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from cherrymountain_sim.brewing import (
    MashParams,
    MashState,
    add_grist,
    c_to_f,
    counterflow,
    f_to_c,
    hosom_relative_utilization,
    isomerization_rate_ratio,
    mash_step,
    strike_temperature,
    tinseth_bigness,
    water_boiling_point_c,
    wort_boiling_point_c,
)
from cherrymountain_sim.federate import (
    Federate,
    FederateConfig,
    Publication,
    ScenarioEvent,
    SimClock,
    Value,
)
from cherrymountain_sim.fermentation import sg_from_plato
from cherrymountain_sim.recipe import BUILT_IN, Recipe, default, parse

LPM_PER_GPM: float = 3.785411784
WATER_CP: float = 4180.0  # J/(kg K)
GRAIN_CP: float = 0.4 * WATER_CP
#: What the strike liquor loses to the pipe and the tun between the HLT and the
#: grist (K). The strike temperature allows for it (``Autopilot.strike_c`` here,
#: ``STRIKE_LOSS_K`` in topology/fuxa/build_project.py for the batch engine).
STRIKE_LOSS_K: float = 1.0
WORT_CP: float = 4000.0
GLYCOL_CP: float = 3800.0
GLYCOL_FULL_PSIG: float = 45.0  # glycol header with the pumps at full speed
H_FG: float = 2.27e6  # J/kg, latent heat at about 95 °C
KPA_PER_PSI: float = 6.894757
#: Extract the grist releases into the mash liquor, kg per kg: malt yields about
#: 0.80 in the laboratory, and the mash wins 84 % of that. The lauter leaves
#: another 13 % in the tun, so 73 % reaches the kettle (the recipe counts on 75 %),
#: which makes its 16.1 °P at the end of the boil.
EXTRACT_POTENTIAL: float = 0.673
#: Liquor the spent grain holds back, L/kg.
ABSORPTION_L_KG: float = 0.8
#: Differential pressure of the loose grain bed, psi per L/min of runoff, and the
#: head that the wort has over it, psi: a packed bed passes no more than that drives.
BED_PSI_PER_LPM: float = 0.025
BED_HEAD_PSI: float = 2.0
#: Steam the 200 kW electric boiler can deliver, W.
BOILER_W: float = 196e3
#: Kettle level at or below which a knockout is over, %: what is left is trub,
#: which goes to the drain. plc-brewhouse (KETTLE_EMPTY) and the autopilot stop
#: the pump at 5 %.
KETTLE_HEEL_PCT: float = 6.0
#: What the open CLT fill valve passes, gal/min, as long as utilities has permeate.
CLT_FILL_GPM: float = 30.0
#: The floor drains take 15 gal/min of what a vessel dumps, L/min. A grain-out
#: rinses the tun for 3 minutes of that and a trub dump the kettle for 5.
DRAIN_LPM: float = 15.0 * LPM_PER_GPM
TUN_RINSE_L: float = 3.0 * DRAIN_LPM
KETTLE_RINSE_L: float = 5.0 * DRAIN_LPM
#: Wort that a knockout must have sent to the cellar to count as a brew, L.
KNOCKOUT_MIN_L: float = 500.0
#: Wort that must have run off a mash before the brewer grains out, L.
GRAIN_OUT_MIN_RUNOFF_L: float = 1000.0
#: What the grist case takes, in grain bills.
GRIST_CASE_BILLS: float = 1.02
#: How long the mill must run beside an idle, full vessel before the brewer dumps
#: it for the new brew, s (a short start of the mill is not one).
ABORT_CLEAR_S: float = 120.0
LOG: logging.Logger = logging.getLogger("cherrymountain_sim.brewhouse")
#: The panel's request, accepted, and withdrawn counters are 16-bit registers that wrap.
PANEL_COUNTER_MODULUS: int = 65536
#: Federate seconds a panel request may wait for the batch engine before the
#: federate logs that nobody has accepted it.
PANEL_ACK_WARN_S: float = 300.0
#: Federate seconds of PLC control after which the autopilot's waiting brews are the
#: batch engine's. A stray write holds the autopilot off for 300 s and costs it none.
HAND_OVER_S: float = 900.0
#: Grist in the case at which a brew has started at the mill, and below which the case
#: is empty for the next one, in grain bills (a mash-in can leave a few kilograms).
MILL_STARTED_BILLS: float = 0.05
MILL_EMPTY_BILLS: float = 0.02
#: ISA-88 phase numbers (plant.yaml BH.BATCH.XC01.PHASE).
PHASES: dict[str, int] = {
    "IDLE": 0,
    "MILL": 1,
    "HLT_HEAT": 2,
    "MASH_IN": 3,
    "MASH_STEP": 4,
    "VORLAUF": 5,
    "LAUTER": 6,
    "BOIL": 7,
    "WHIRLPOOL": 8,
    "KNOCKOUT": 9,
    "CIP_READY": 10,
}


class BrewhouseSettings(BaseModel):
    """Brewhouse sim settings (helics.json ``sim``)."""

    autopilot: Literal["auto", "on", "off"] = "auto"
    auto_start: str | None = "05:00"
    brew_weekdays: list[int] = Field(default_factory=lambda: [0, 2])
    brews_per_day: int = 2
    recipe: str = BUILT_IN
    #: The recipe itself: the ``beerjson`` object of topology/recipes/<recipe>.json,
    #: which plantgen puts here.
    beerjson: dict[str, Any] | None = None

    def load_recipe(self) -> Recipe:
        """The recipe to brew; the built-in copy stands in only for its own name."""
        if self.beerjson is not None:
            return parse(self.beerjson)
        if self.recipe != BUILT_IN:
            raise ValueError(
                f"brewhouse: helics.json has no recipe document for {self.recipe!r}"
            )
        LOG.warning("brewhouse: no recipe in helics.json; using the built-in %s", BUILT_IN)
        return default()


class Tank(BaseModel):
    """A well-mixed liquid volume."""

    liters: float = 0.0
    temp_c: float = 20.0
    capacity_l: float
    plato: float = 0.0  # dissolved extract (wort tanks)

    @property
    def level_pct(self) -> float:
        """Level as a percentage of capacity."""
        return min(100.0 * self.liters / self.capacity_l, 100.0)

    def add(self, liters: float, temp_c: float, plato: float = 0.0) -> float:
        """Mix in ``liters`` at ``temp_c`` and ``plato``; returns the overflow."""
        if liters <= 0:
            return 0.0
        total = self.liters + liters
        self.temp_c = (self.temp_c * self.liters + temp_c * liters) / total
        self.plato = (self.plato * self.liters + plato * liters) / total
        self.liters = min(total, self.capacity_l)
        return total - self.liters

    def take(self, liters: float) -> float:
        """Remove up to ``liters``; returns what was removed."""
        out = min(max(liters, 0.0), self.liters)
        self.liters -= out
        return out


class Process(BaseModel):
    """Brewhouse process state."""

    silo_kg: float = 18000.0
    silo_capacity_kg: float = 20000.0
    grist_kg: float = 0.0
    mill_hz: float = 0.0
    clt: Tank = Field(
        default_factory=lambda: Tank(capacity_l=3520.0, liters=2800.0, temp_c=14.0)
    )
    hlt: Tank = Field(
        default_factory=lambda: Tank(capacity_l=3520.0, liters=2900.0, temp_c=60.0)
    )
    mlt: Tank = Field(default_factory=lambda: Tank(capacity_l=3000.0, temp_c=25.0))
    kettle: Tank = Field(default_factory=lambda: Tank(capacity_l=2580.0, temp_c=25.0))
    grain_kg: float = 0.0
    extract_kg: float = 0.0  # extract the grain bed can yield
    dissolved_kg: float = 0.0  # extract dissolved in the mash liquor
    #: Liquor and wort run over a full vessel's rim since the start, L.
    overflow_l: float = 0.0
    mash: MashState = Field(default_factory=MashState)
    compaction: float = 1.0
    rake_in: float = 30.0
    runoff_lpm: float = 0.0
    #: Wort run off the mash now in the tun, L (reset when it is grained out).
    runoff_l: float = 0.0
    sparge_lpm: float = 0.0
    boil_min: float = 0.0
    boiling: bool = False
    wort_out_c: float = 20.0
    stage1_out_c: float = 20.0
    wort_lpm: float = 0.0
    o2_slpm: float = 0.0
    do_ppm: float = 0.0
    glycol_w: float = 0.0
    steam_w: float = 0.0
    hood_w: float = 0.0
    #: Dumped but still in the vessels, L; the drain flow now; and the total, L.
    dump_l: float = 0.0
    drain_lpm: float = 0.0
    drained_l: float = 0.0
    #: RO permeate the CLT takes now, gal/min.
    ro_gpm: float = 0.0
    knocking_out: bool = False
    knockout_l: float = 0.0  # wort sent to the cellar in this knockout
    brews_completed: int = 0
    #: Brews that stopped half way (an Abort) and went to the drain.
    brews_dumped: int = 0
    #: α-acids in the kettle, mg/L each, with their effective boil minutes.
    hops: list[tuple[float, float]] = Field(default_factory=list)

    def rescale_hops(self, liters_before: float) -> None:
        """Keep the mass of the α-acids when the wort volume changes: boiling
        off water concentrates them, wort that runs in dilutes them."""
        ratio = liters_before / max(self.kettle.liters, 1.0)
        self.hops = [(mg * ratio, t) for mg, t in self.hops]


#: Command defaults: every writable rio-brewhouse point.
DEFAULT_COMMANDS: dict[str, Value] = {
    "mill.run": False,
    "mill.auger_run": False,
    "mill.speed_sp_hz": 0.0,
    "clt.fill_valve": False,
    "hlt.fill_valve": False,
    "hlt.steam_valve_pct": 0.0,
    "mlt.strike_valve": False,
    "mlt.rake_run": False,
    "mlt.steam_valve_pct": 0.0,
    "mlt.runoff_valve_pct": 0.0,
    "mlt.sparge_valve_pct": 0.0,
    "mlt.rake_speed_pct": 0.0,
    "kettle.whirlpool_valve": False,
    "kettle.hop_doser": False,
    "kettle.steam_valve_pct": 0.0,
    "knockout.pump_run": False,
    "knockout.to_fv_valve": False,
    "knockout.pump_speed_pct": 0.0,
    "knockout.glycol_valve_pct": 0.0,
    "knockout.o2_sp_slpm": 0.0,
    #: The batch engine's accepted-request count, forwarded by the PLC.
    "panel.accepted": 0.0,
}

#: The most a numeric command does, where it is not a percentage: the drive's 60 Hz
#: and the flow controller's 20 L/min (the ranges of plant.yaml).
COMMAND_MAX: dict[str, float] = {"mill.speed_sp_hz": 60.0, "knockout.o2_sp_slpm": 20.0}


class Brew(BaseModel):
    """One brew of a double batch, as the autopilot tracks it."""

    phase: str = "MILL"
    timer_s: float = 0.0
    mash_step: int = 0
    on_temp: bool = False


class BrewRequest(BaseModel):
    """Brews of one request that have not started."""

    #: The ``batch_id`` of the ``start-batch`` event ("" for the plant's own schedule).
    batch_id: str
    brews: int
    #: True for a request that the batch engine has or will get, else the autopilot has it.
    at_panel: bool


class Autopilot:
    """Built-in operator and batch engine for a double-brew day."""

    recipe: Recipe
    queue: int
    mlt_brew: Brew | None
    kettle_brew: Brew | None
    whirlpool_dosed: bool
    hops_added: set[str]
    knockout_i: float
    #: Grist in the case for the brew at the mill, kg.
    milled_kg: float

    def __init__(self, recipe: Recipe) -> None:
        self.recipe = recipe
        self.queue = 0
        self.mlt_brew = None
        self.kettle_brew = None
        self.whirlpool_dosed = False
        self.hops_added = set()
        self.knockout_i = 0.0
        self.milled_kg = 0.0

    @property
    def strike_c(self) -> float:
        """Strike liquor temperature for the first mash step (metric form),
        plus what the liquor loses to the pipe and the tun on its way."""
        r = self.recipe
        mash_c = r.mash[0].temp_c if r.mash else f_to_c(152.0)
        return strike_temperature(mash_c, 18.3, r.mash_ratio_l_kg, metric=True) + STRIKE_LOSS_K

    @property
    def phase(self) -> int:
        """The most advanced active phase (for ``batch.phase``)."""
        for brew in (self.kettle_brew, self.mlt_brew):
            if brew is not None:
                return PHASES[brew.phase]
        return PHASES["IDLE"]

    def start(self, brews: int) -> None:
        """Queue ``brews`` brews."""
        self.queue += brews

    @property
    def milling(self) -> bool:
        """True while a brew is at the mill or waits for its liquor, not in the tun yet."""
        return self.mlt_brew is not None and self.mlt_brew.phase in ("MILL", "HLT_HEAT")

    def hand_over(self, p: Process) -> int:
        """Give up the brews that are not in the tun yet; returns how many. One that
        was milled is milled again from the start, so its grist goes."""
        brews, self.queue = self.queue, 0
        if self.milling:
            self.mlt_brew = None
            p.grist_kg = max(p.grist_kg - self.milled_kg, 0.0)
            brews += 1
        return brews

    def step(self, fed: BrewhouseFederate, dt: float) -> None:
        """Set the commands for this step."""
        c = fed.auto
        p = fed.proc
        r = self.recipe
        strike_l = r.grain_kg * r.mash_ratio_l_kg
        # Liquor tanks: keep the CLT and HLT topped up; heat the HLT. The HLT
        # also takes the warm stage-1 water at knockout, so leave it room.
        c["clt.fill_valve"] = p.clt.level_pct < 70.0 or (
            p.clt.level_pct < 95.0 and bool(c["clt.fill_valve"])
        )
        # No cold liquor while the strike or the sparge liquor is drawn: it would chill
        # the mash or the grain bed. The steps before each of them fill the tank for it.
        mash = self.mlt_brew.phase if self.mlt_brew is not None else ""
        # With a brew in the kettle, its knockout fills the tank for the next sparge.
        next_is_a_mash = mash in ("MILL", "HLT_HEAT") or self.kettle_brew is None
        low, high = (60.0, 75.0) if mash and next_is_a_mash else (25.0, 40.0)
        c["hlt.fill_valve"] = mash not in ("MASH_IN", "LAUTER") and (
            p.hlt.level_pct < low
            or (p.hlt.level_pct < high and bool(c["hlt.fill_valve"]))
        )
        hlt_sp = f_to_c(168.0)
        if self.mlt_brew is None and self.queue > 0:
            self.mlt_brew = Brew()
            self.queue -= 1
        brew = self.mlt_brew
        if brew is not None and brew.phase in ("MILL", "HLT_HEAT", "MASH_IN"):
            hlt_sp = self.strike_c
        c["hlt.steam_valve_pct"] = _p_control(hlt_sp - p.hlt.temp_c, 25.0)
        if brew is not None:
            self._mlt(fed, brew, dt, strike_l)
        if self.kettle_brew is not None:
            self._kettle(fed, self.kettle_brew, dt)
        else:
            c["kettle.steam_valve_pct"] = 0.0
        if self.kettle_brew is None or self.kettle_brew.phase != "KNOCKOUT":
            c["knockout.pump_run"] = c["knockout.to_fv_valve"] = False
            c["knockout.o2_sp_slpm"] = c["knockout.glycol_valve_pct"] = 0.0
        self.milled_kg = p.grist_kg

    def take_over(self, fed: BrewhouseFederate) -> None:
        """Go on with the brews that a PLC left when it stopped, from what the
        vessels hold. A mash rests again in the step that it is warm enough for; what
        cannot go on (liquor without grain, a mash whose wort has gone to the boil) is
        dumped. A brew of its own that was not in the tun yet starts again."""
        p = fed.proc
        r = self.recipe
        if self.milling:
            self.queue += 1  # a single write can take the brewhouse from the autopilot
        self.mlt_brew = self.kettle_brew = None
        fed.auto.update(DEFAULT_COMMANDS)
        if p.grain_kg > 0 and p.runoff_l <= 0:
            self.mlt_brew = Brew(phase="MASH_IN")
            if p.mlt.liters >= 0.95 * r.grain_kg * r.mash_ratio_l_kg:
                warm = sum(p.mlt.temp_c > step.temp_c - 1.0 for step in r.mash)
                self.mlt_brew = Brew(phase="MASH_STEP", mash_step=max(warm - 1, 0))
        elif p.grain_kg > 0 and p.kettle.liters < r.pre_boil_l and p.boil_min <= 0:
            self.mlt_brew = Brew(phase="LAUTER")
            self.kettle_brew = Brew(phase="LAUTER")
        elif p.mlt.liters > 0:
            fed.grain_out()
        if self.kettle_brew is None and p.kettle.level_pct > KETTLE_HEEL_PCT:
            phase = "BOIL"
            if p.knocking_out or self.whirlpool_dosed:
                phase = "KNOCKOUT"
            elif p.boil_min >= r.boil_minutes:
                phase = "WHIRLPOOL"
            self.kettle_brew = Brew(phase=phase)
        LOG.warning(
            "brewhouse: the PLC is silent; the autopilot goes on with the tun in %s"
            " and the kettle in %s",
            self.mlt_brew.phase if self.mlt_brew else "no brew",
            self.kettle_brew.phase if self.kettle_brew else "no brew",
        )

    def _mlt(
        self, fed: BrewhouseFederate, brew: Brew, dt: float, strike_l: float
    ) -> None:
        c = fed.auto
        p = fed.proc
        r = self.recipe
        brew.timer_s += dt
        match brew.phase:
            case "MILL":
                c["mill.run"] = c["mill.auger_run"] = True
                c["mill.speed_sp_hz"] = 50.0
                if p.grist_kg >= r.grain_kg:
                    c["mill.run"] = c["mill.auger_run"] = False
                    c["mill.speed_sp_hz"] = 0.0
                    brew.phase, brew.timer_s = "HLT_HEAT", 0.0
            case "HLT_HEAT":
                if p.mlt.liters < 50.0 and abs(p.hlt.temp_c - self.strike_c) < 1.5:
                    brew.phase, brew.timer_s = "MASH_IN", 0.0
            case "MASH_IN":
                c["mlt.strike_valve"] = p.mlt.liters < strike_l
                if not c["mlt.strike_valve"]:
                    brew.phase, brew.timer_s = "MASH_STEP", 0.0
            case "MASH_STEP":
                step = r.mash[min(brew.mash_step, len(r.mash) - 1)]
                err = step.temp_c - p.mlt.temp_c
                c["mlt.steam_valve_pct"] = _p_control(err, 40.0)
                c["mlt.rake_run"] = True
                c["mlt.rake_speed_pct"] = 20.0
                if not brew.on_temp:  # the step time starts on temperature
                    brew.on_temp = err < 1.0  # nothing cools a mash that is warmer
                    brew.timer_s = 0.0
                if brew.timer_s >= step.minutes * 60:
                    brew.mash_step += 1
                    brew.timer_s = 0.0
                    brew.on_temp = False
                    if brew.mash_step >= len(r.mash):
                        c["mlt.steam_valve_pct"] = 0.0
                        brew.phase = "VORLAUF"
            case "VORLAUF":
                c["mlt.rake_run"] = False
                # The kettle may still hold the brew before: it is free once that
                # brew has been knocked out.
                kettle_free = (
                    self.kettle_brew is None and p.kettle.level_pct <= KETTLE_HEEL_PCT
                )
                if brew.timer_s >= 10 * 60 and kettle_free:
                    brew.phase, brew.timer_s = "LAUTER", 0.0
                    self.kettle_brew = Brew(phase="LAUTER")
            case "LAUTER":
                full_l = r.pre_boil_l
                c["mlt.runoff_valve_pct"] = 70.0 if p.kettle.liters < full_l else 0.0
                free = p.mlt.liters - p.grain_kg * ABSORPTION_L_KG
                cover_l = 430.0 if c["mlt.sparge_valve_pct"] else 370.0
                c["mlt.sparge_valve_pct"] = (
                    60.0 if free < cover_l and p.kettle.liters < full_l - 150.0 else 0.0
                )
                dp = fed.bed_dp_psi
                c["mlt.rake_run"] = dp > 1.0 or (bool(c["mlt.rake_run"]) and dp > 0.6)
                c["mlt.rake_speed_pct"] = 30.0 if c["mlt.rake_run"] else 0.0
                if p.kettle.liters >= full_l:
                    c["mlt.runoff_valve_pct"] = c["mlt.sparge_valve_pct"] = 0.0
                    c["mlt.rake_run"], c["mlt.rake_speed_pct"] = False, 0.0
                    fed.grain_out()
                    self.mlt_brew = None
                    if self.kettle_brew is not None:
                        self.kettle_brew.phase, self.kettle_brew.timer_s = "BOIL", 0.0
                        p.boil_min = 0.0

    def _kettle(self, fed: BrewhouseFederate, kb: Brew, dt: float) -> None:
        c = fed.auto
        p = fed.proc
        kb.timer_s += dt
        match kb.phase:
            case "LAUTER":  # keep the first runnings hot, below the boil
                c["kettle.steam_valve_pct"] = (
                    _p_control(f_to_c(195.0) - p.kettle.temp_c, 30.0)
                    if p.kettle.liters > 300
                    else 0.0
                )
            case "BOIL":
                c["kettle.steam_valve_pct"] = 75.0 if p.boiling else 100.0
                for hop in self.recipe.hops:
                    key = f"{hop.name}@{hop.minutes}"
                    remaining = self.recipe.boil_minutes - p.boil_min
                    if (
                        hop.use == "boil"
                        and key not in self.hops_added
                        and (remaining <= hop.minutes and p.boiling)
                    ):
                        fed.add_hops(hop.alpha, hop.grams)
                        self.hops_added.add(key)
                if p.boil_min >= self.recipe.boil_minutes:
                    c["kettle.steam_valve_pct"] = 0.0
                    kb.phase, kb.timer_s = "WHIRLPOOL", 0.0
                    self.whirlpool_dosed = False
            case "WHIRLPOOL":
                c["kettle.whirlpool_valve"] = kb.timer_s < 10 * 60
                c["kettle.hop_doser"] = not self.whirlpool_dosed and kb.timer_s > 5
                if c["kettle.hop_doser"]:
                    for hop in self.recipe.hops:
                        if hop.use == "whirlpool":
                            fed.add_hops(hop.alpha, hop.grams)
                    self.whirlpool_dosed = True
                if kb.timer_s >= 20 * 60:
                    c["kettle.whirlpool_valve"] = False
                    kb.phase, kb.timer_s = "KNOCKOUT", 0.0
                    self.knockout_i = 0.0
            case "KNOCKOUT":
                c["knockout.pump_run"] = c["knockout.to_fv_valve"] = True
                c["knockout.pump_speed_pct"] = 80.0
                c["knockout.o2_sp_slpm"] = 1.0
                err = c_to_f(p.wort_out_c) - 64.0
                if p.wort_lpm > 0:  # with no wort the reading stands, as in plc-brewhouse
                    self.knockout_i = min(max(self.knockout_i + 0.1 * err * dt, 0.0), 100.0)
                c["knockout.glycol_valve_pct"] = min(
                    max(1.5 * err + self.knockout_i, 0.0), 100.0
                )
                if p.kettle.level_pct <= 5.0:  # as plc-brewhouse: the rest is trub,
                    self.kettle_brew = None  # and the plant dumps it (_knockout)


def _p_control(err: float, gain: float) -> float:
    return min(max(err * gain, 0.0), 100.0)


class BrewhouseFederate(Federate):
    """The brewhouse federate."""

    name: ClassVar[str] = "brewhouse"
    settings: BrewhouseSettings
    recipe: Recipe
    proc: Process
    auto: dict[str, Value]
    pilot: Autopilot
    mash_params: MashParams
    started_days: set[str]
    #: The ``batch_id`` of the latest ``start-batch`` event (ground truth only).
    batch_id: str
    #: Brews requested at the panel while the PLC drove (the 16-bit counter the
    #: panel publishes as ``panel.requests``).
    panel_requests: int
    #: Brews taken back from the batch engine (the 16-bit counter ``panel.withdrawn``).
    panel_withdrawn: int
    #: The requests with brews that have not started, the oldest first.
    waiting: list[BrewRequest]
    #: The ``batch_id`` of the brew that the autopilot started last.
    pilot_batch_id: str
    #: The mill has ground the grist of the brew at the mill already.
    grist_counted: bool
    #: Unaccepted requests at the last step, and when that count was reached.
    panel_pending_seen: int
    panel_pending_since: float
    panel_warned: bool
    #: True while the autopilot drove the last step (a takeover adopts the brews).
    pilot_drove: bool
    #: How long the PLC has driven, s.
    plc_drove_s: float
    #: How long the mill has run beside an idle tun and an idle kettle, s.
    tun_idle_s: float
    kettle_idle_s: float

    def __init__(self, cfg: FederateConfig, clock: SimClock | None = None) -> None:
        super().__init__(cfg, clock)
        self.settings = BrewhouseSettings.model_validate(cfg.sim)
        self.recipe = self.settings.load_recipe()
        self.proc = Process()
        self.auto = dict(DEFAULT_COMMANDS)
        self.pilot = Autopilot(self.recipe)
        self.mash_params = MashParams()
        self.started_days = set()
        self.batch_id = ""
        self.panel_requests = 0
        self.panel_withdrawn = 0
        self.waiting = []
        self.pilot_batch_id = ""
        self.grist_counted = False
        self.panel_pending_seen = 0
        self.panel_pending_since = 0.0
        self.panel_warned = False
        self.pilot_drove = True
        self.plc_drove_s = 0.0
        self.tun_idle_s = self.kettle_idle_s = 0.0

    # -- control authority -------------------------------------------------------------

    @property
    def autopilot(self) -> bool:
        """True while the built-in operator drives the commands."""
        mode = self.settings.autopilot
        return mode == "on" or (mode == "auto" and not self.plc_driving)

    def cmd(self, tag: str) -> Value:
        """The command in force: the autopilot's, or the last PLC write."""
        if self.autopilot:
            return self.auto[tag]
        return self.commands.get(tag, DEFAULT_COMMANDS[tag])

    def num(self, tag: str) -> float:
        """A numeric command as the equipment takes it: a valve does not open past
        100 %, whatever a register holds (6553.5 fits one)."""
        return min(max(float(self.cmd(tag)), 0.0), COMMAND_MAX.get(tag, 100.0))

    def on(self, tag: str) -> bool:
        """A binary command."""
        return bool(self.cmd(tag))

    def on_event(self, event: ScenarioEvent) -> None:
        """``start-batch`` requests a brew day (:meth:`request_brews`), and
        ``withdraw-batch`` takes back what has not started (:meth:`withdraw_brews`)."""
        super().on_event(event)
        if event.type == "start-batch":
            # simctl checks the recipe (the plant has one) and the brew count.
            self.batch_id = str(event.params.get("batch_id", ""))
            self.request_brews(int(event.params.get("brews", 2)), self.batch_id)
        elif event.type == "withdraw-batch":
            self.withdraw_brews(str(event.params.get("batch_id", "")))

    @property
    def phase(self) -> int:
        """The most advanced active phase. While a PLC drives, its phase register has
        no path to the federate, so this is the phase that the plant is in."""
        return self.pilot.phase if self.autopilot else PHASES[self._plant_phase()]

    def _plant_phase(self) -> str:
        """The phase by what the vessels hold and what moves (CIP_READY never shows)."""
        p = self.proc
        if p.knocking_out:
            return "KNOCKOUT"
        in_the_tun = p.grain_kg > 0
        boiling_up = self.num("kettle.steam_valve_pct") > 0 or not in_the_tun
        if p.kettle.level_pct > KETTLE_HEEL_PCT and boiling_up:
            dosed = self.pilot.whirlpool_dosed or self.on("kettle.whirlpool_valve")
            return "WHIRLPOOL" if dosed else "BOIL"
        if in_the_tun and p.runoff_l > 0:
            return "LAUTER"
        if self.on("mlt.strike_valve"):
            return "MASH_IN"
        if in_the_tun:  # the rake is down for the mash and up for the vorlauf
            return "MASH_STEP" if p.rake_in < 15.0 else "VORLAUF"
        if p.mill_hz > 1.0:
            return "MILL"
        # Milled grist waits for its liquor (a mash-in can leave a few kilograms).
        return "HLT_HEAT" if p.grist_kg > 0.5 * self.recipe.grain_kg else "IDLE"

    # -- brew requests -----------------------------------------------------------------

    def request_brews(self, brews: int, batch_id: str = "") -> None:
        """Ask for ``brews`` brews: queue them in the autopilot while it drives,
        else press the panel's request counter for the batch engine."""
        self.waiting.append(
            BrewRequest(batch_id=batch_id, brews=brews, at_panel=not self.autopilot)
        )
        if self.autopilot:
            self.pilot.start(brews)
            return
        self._press_panel(brews)

    def _press_panel(self, brews: int) -> None:
        self.panel_requests = (self.panel_requests + brews) % PANEL_COUNTER_MODULUS
        LOG.info(
            "brewhouse: %d brew(s) requested at the panel (counter %d)",
            brews,
            self.panel_requests,
        )

    def withdraw_brews(self, batch_id: str) -> None:
        """Take back the brews of the ``start-batch`` events with this ``batch_id`` that
        have not started: out of the autopilot's queue, or, at the panel, by the
        withdrawn counter, which the batch engine takes off its queue. A brew that has
        started is finished: an abort would dump it and stop the brewhouse (DESIGN.md 9.6)."""
        mine = [r for r in self.waiting if r.batch_id == batch_id]
        at_panel = sum(r.brews for r in mine if r.at_panel)
        at_pilot = sum(r.brews for r in mine) - at_panel
        self.waiting = [r for r in self.waiting if r.batch_id != batch_id]
        self.pilot.queue -= at_pilot
        self.panel_withdrawn = (self.panel_withdrawn + at_panel) % PANEL_COUNTER_MODULUS
        LOG.info(
            "brewhouse: %d waiting brew(s) of request %r withdrawn", at_panel + at_pilot, batch_id
        )

    def _started(self, *, at_panel: bool) -> str:
        """Count one brew of the oldest waiting request as started; returns its
        ``batch_id``. A brew that nobody requested (the Start of the Batch view) is
        counted against the request in front of it: the engine only counts brews."""
        for request in self.waiting:
            if request.at_panel == at_panel:
                request.brews -= 1
                if request.brews == 0:
                    self.waiting.remove(request)
                return request.batch_id
        return ""

    def _hand_over(self) -> None:
        """The autopilot's waiting brews go to the batch engine, and with them the one
        at its mill, which starts again."""
        brews = self.pilot.hand_over(self.proc)
        if not brews:
            return
        LOG.info("brewhouse: the PLC drives; the autopilot's waiting brews go to the panel")
        moved = [r for r in self.waiting if not r.at_panel]
        if brews > sum(r.brews for r in moved):
            moved.insert(0, BrewRequest(batch_id=self.pilot_batch_id, brews=1, at_panel=True))
        self.waiting = [r for r in self.waiting if r.at_panel]
        self.waiting += [r.model_copy(update={"at_panel": True}) for r in moved]
        self._press_panel(brews)

    def _watch_mill(self) -> None:
        """Count a brew of the batch engine as started once its grist is in the case:
        the engine's queue has no path to the federate, and the mill shows it."""
        bills = self.proc.grist_kg / self.recipe.grain_kg
        if bills < MILL_EMPTY_BILLS:
            self.grist_counted = False
        elif bills >= MILL_STARTED_BILLS and not self.grist_counted:
            self.grist_counted = True
            if not self.autopilot:
                self._started(at_panel=True)

    @property
    def panel_accepted(self) -> int:
        """The count the batch engine has accepted, as the PLC last wrote it."""
        return int(float(self.commands.get("panel.accepted", 0.0))) % PANEL_COUNTER_MODULUS

    @property
    def panel_pending(self) -> int:
        """Requests at the panel the engine has not accepted yet."""
        return (self.panel_requests - self.panel_accepted) % PANEL_COUNTER_MODULUS

    def _watch_panel(self) -> None:
        """Log once when a request has waited :data:`PANEL_ACK_WARN_S` unaccepted."""
        pending = self.panel_pending
        if pending != self.panel_pending_seen:
            self.panel_pending_seen = pending
            self.panel_pending_since = self.t
            self.panel_warned = False
        if (
            pending
            and not self.panel_warned
            and self.t - self.panel_pending_since >= PANEL_ACK_WARN_S
        ):
            self.panel_warned = True
            LOG.warning(
                "brewhouse: %d brew request(s) at the panel not accepted for %.0f s;"
                " the batch engine (scada-fuxa) or plc-brewhouse is not answering."
                " They stay queued at the panel",
                pending,
                self.t - self.panel_pending_since,
            )

    # -- helpers used by the autopilot -------------------------------------------------

    def add_hops(self, alpha: float, grams: float) -> None:
        """A hop addition to the kettle (α-acids in mg/L)."""
        liters = max(self.proc.kettle.liters, 1.0)
        self.proc.hops.append((alpha * grams * 1000.0 / liters, 0.0))

    def grain_out(self) -> None:
        """Spent grain out; the MLT is free."""
        p = self.proc
        # What the grain does not hold back goes to the drain, with the rinse.
        p.dump_l += max(p.mlt.liters - p.grain_kg * ABSORPTION_L_KG, 0.0) + TUN_RINSE_L
        p.mlt = Tank(capacity_l=p.mlt.capacity_l, temp_c=p.mlt.temp_c)
        p.grain_kg = p.extract_kg = p.dissolved_kg = 0.0
        p.mash = MashState()
        p.compaction = 1.0
        p.runoff_l = 0.0

    def _empty_kettle(self) -> None:
        """What is left in the kettle goes to the drain; the kettle is free."""
        p = self.proc
        if p.knockout_l >= KNOCKOUT_MIN_L:
            p.brews_completed += 1
        p.knocking_out = False
        p.knockout_l = 0.0
        p.dump_l += p.kettle.liters + KETTLE_RINSE_L
        p.kettle = Tank(capacity_l=p.kettle.capacity_l, temp_c=p.kettle.temp_c)
        p.hops.clear()
        p.boil_min = 0.0
        self.pilot.hops_added.clear()
        self.pilot.whirlpool_dosed = False

    def _brewer(self, dt: float) -> None:
        """The brewer's manual jobs while a PLC runs the phases. No field point
        commands them, so the model does them when the plant's state calls for
        them (the autopilot does its own):

        - the boil hop additions of the recipe, by the boil time left;
        - the whirlpool hops, when the PLC opens the hop doser;
        - graining out, once the mash has run off, the tun's valves are shut,
          and the kettle is on steam for the boil;
        - dumping what an aborted brew left in the tun and the kettle, when the
          mill grinds for the next one and nothing works on the vessel.

        Without them a PLC-driven brew leaves the spent grain in the tun, so
        the next mash-in ends at once on the level it finds there.
        """
        p = self.proc
        pilot = self.pilot
        if p.boiling:
            remaining = self.recipe.boil_minutes - p.boil_min
            for hop in self.recipe.hops:
                key = f"{hop.name}@{hop.minutes}"
                if hop.use == "boil" and key not in pilot.hops_added and remaining <= hop.minutes:
                    self.add_hops(hop.alpha, hop.grams)
                    pilot.hops_added.add(key)
        if self.on("kettle.hop_doser") and not pilot.whirlpool_dosed and p.kettle.liters > 100.0:
            for hop in self.recipe.hops:
                if hop.use == "whirlpool":
                    self.add_hops(hop.alpha, hop.grams)
            pilot.whirlpool_dosed = True
        tun_shut = not (
            self.on("mlt.strike_valve")
            or self.num("mlt.runoff_valve_pct") > 0
            or self.num("mlt.sparge_valve_pct") > 0
        )
        if (
            p.grain_kg > 0
            and tun_shut
            and p.runoff_l >= GRAIN_OUT_MIN_RUNOFF_L
            and self.num("kettle.steam_valve_pct") >= 50.0
        ):
            self.grain_out()
        milling = p.mill_hz > 1.0
        tun_idle = tun_shut and not (
            self.on("mlt.rake_run") or self.num("mlt.steam_valve_pct") > 0
        )
        kettle_idle = not (
            self.num("kettle.steam_valve_pct") > 0
            or self.on("kettle.whirlpool_valve")
            or self.on("knockout.pump_run")
        )
        self.tun_idle_s = self.tun_idle_s + dt if milling and tun_idle else 0.0
        self.kettle_idle_s = self.kettle_idle_s + dt if milling and kettle_idle else 0.0
        tun_left = self.tun_idle_s >= ABORT_CLEAR_S and p.mlt.liters > 0
        kettle_left = self.kettle_idle_s >= ABORT_CLEAR_S and p.kettle.liters > 0
        if tun_left or kettle_left:
            LOG.warning(
                "brewhouse: dumping an aborted brew: %.0f L in the tun, %.0f L in the kettle",
                p.mlt.liters if tun_left else 0.0,
                p.kettle.liters if kettle_left else 0.0,
            )
            p.brews_dumped += 1
        if tun_left:
            self.grain_out()
        if kettle_left:
            self._empty_kettle()

    @property
    def ambient_kpa(self) -> float:
        """Barometric pressure on site."""
        return self.input("weather/pressure.kpa", 83.4)

    @property
    def powered(self) -> bool:
        """Whether MCC-1, which feeds the brewhouse's motors, is live."""
        return self.input("power/bus.mcc1.energized", 1.0) >= 0.5

    @property
    def rake_running(self) -> bool:
        """The rake turns when it is commanded and has power."""
        return self.on("mlt.rake_run") and self.powered

    @property
    def bed_dp_psi(self) -> float:
        """False-bottom differential pressure."""
        if self.proc.grain_kg <= 0:
            return 0.0
        return BED_PSI_PER_LPM * self.proc.runoff_lpm * self.proc.compaction

    @property
    def ibu(self) -> float:
        """Bitterness the kettle wort carries now (Tinseth, derated)."""
        p = self.proc
        g = sg_from_plato(p.kettle.plato) if p.kettle.plato > 0 else 1.0
        big = tinseth_bigness(g)
        return sum(mg * big * (1 - math.exp(-0.04 * t)) / 4.15 for mg, t in p.hops)

    # -- dynamics ----------------------------------------------------------------------

    def advance(self, wall_dt_s: float) -> None:
        """Advance the brewhouse ``wall_dt_s`` seconds."""
        self._schedule()
        self._watch_panel()
        if self.autopilot:
            queued = self.pilot.queue
            if not self.pilot_drove:
                self.pilot.take_over(self)
            self.pilot.step(self, wall_dt_s)
            if self.pilot.queue < queued:
                self.pilot_batch_id = self._started(at_panel=False)
        self.pilot_drove = self.autopilot
        self.plc_drove_s = 0.0 if self.autopilot else self.plc_drove_s + wall_dt_s
        if self.plc_drove_s >= HAND_OVER_S:
            self._hand_over()
        p = self.proc
        dt = wall_dt_s
        powered = self.powered
        steam = min(max(self.input("utilities/steam.psig", 15.0) / 12.0, 0.0), 1.0)
        amb_c = f_to_c(self.input("weather/ambient.temp_f", 75.0))
        water_c = f_to_c(self.input("weather/groundwater.temp_f", 58.0))
        boil_c = wort_boiling_point_c(self.ambient_kpa, p.kettle.plato)
        overflow_before = p.overflow_l
        self._mill(dt, powered)
        self._watch_mill()
        # CLT: RO make-up at the groundwater temperature, as much as utilities has.
        p.ro_gpm = 0.0
        if self.on("clt.fill_valve"):
            supply = max(self.input("utilities/ro.supply_gpm", CLT_FILL_GPM), 0.0)
            p.ro_gpm = min(CLT_FILL_GPM, supply)
            p.overflow_l += p.clt.add(p.ro_gpm * LPM_PER_GPM / 60.0 * dt, water_c)
        if self.on("hlt.fill_valve"):
            p.overflow_l += p.hlt.add(
                p.clt.take(40.0 * LPM_PER_GPM / 60.0 * dt), p.clt.temp_c
            )
        # HLT, MLT, and kettle jackets, limited together by the 200 kW boiler.
        q_hlt = self.num("hlt.steam_valve_pct") / 100 * 120e3
        q_mlt = (
            self.num("mlt.steam_valve_pct") / 100 * 80e3 if p.mlt.liters > 100 else 0.0
        )
        q_ktl = (
            self.num("kettle.steam_valve_pct") / 100 * 180e3
            if p.kettle.liters > 100
            else 0.0
        )
        scale = steam * min(1.0, BOILER_W / max(q_hlt + q_mlt + q_ktl, 1.0))
        q_hlt, q_mlt, q_ktl = q_hlt * scale, q_mlt * scale, q_ktl * scale
        self._heat(
            p.hlt, q_hlt, amb_c, 30.0, dt, water_boiling_point_c(self.ambient_kpa)
        )
        self._mash(dt, q_mlt, amb_c)
        self._kettle(dt, q_ktl, amb_c, boil_c)
        self._knockout(dt, powered)
        if not self.autopilot:
            self._brewer(wall_dt_s)
        p.steam_w = q_hlt + q_mlt + q_ktl
        # Dumps leave at what the floor drains take, an overflow as it comes.
        drained = min(p.dump_l, DRAIN_LPM / 60.0 * dt)
        p.dump_l -= drained
        drained += p.overflow_l - overflow_before
        p.drain_lpm = drained / dt * 60.0
        p.drained_l += drained

    def _schedule(self) -> None:
        """Start the double batch at ``auto_start`` on brew days."""
        s = self.settings
        now = self.now
        if s.auto_start is None or now.weekday() not in s.brew_weekdays:
            return
        day = now.date().isoformat()
        hh, mm = (int(x) for x in s.auto_start.split(":"))
        if day not in self.started_days and (now.hour, now.minute) >= (hh, mm):
            self.started_days.add(day)
            if now.hour < hh + 2:  # not when the run starts late in the day
                self.request_brews(s.brews_per_day)

    def _mill(self, dt: float, powered: bool) -> None:
        p = self.proc
        target = (
            self.num("mill.speed_sp_hz") if self.on("mill.run") and powered else 0.0
        )
        p.mill_hz += max(min(target - p.mill_hz, 5.0 * dt), -5.0 * dt)
        if p.mill_hz > 1.0 and self.on("mill.auger_run"):
            # The case holds one grain bill; full, it stops the feed. So the grist of a
            # brew that was aborted after its milling goes into the next one.
            room = GRIST_CASE_BILLS * self.recipe.grain_kg - p.grist_kg
            kg = min(0.6 * p.mill_hz / 60.0 * dt, p.silo_kg, max(room, 0.0))
            p.silo_kg -= kg
            p.grist_kg += kg

    @staticmethod
    def _heat(
        tank: Tank, q_w: float, amb_c: float, ua: float, dt: float, t_max: float
    ) -> None:
        if tank.liters <= 1.0:
            return
        cap = tank.liters * WATER_CP
        tank.temp_c += (q_w - ua * (tank.temp_c - amb_c)) / cap * dt
        tank.temp_c = min(tank.temp_c, t_max)

    def _mash(self, dt: float, q_w: float, amb_c: float) -> None:
        p = self.proc
        r = self.recipe
        if self.on("mlt.strike_valve"):
            liters = p.hlt.take(150.0 / 60.0 * dt)
            grist = min(liters / r.mash_ratio_l_kg, p.grist_kg)
            p.grist_kg -= grist
            strike_c = p.hlt.temp_c - STRIKE_LOSS_K  # what the pipe and the tun take
            if grist > 0:  # grist at the room temperature enters the mash
                cap_old = p.mlt.liters * WATER_CP + p.grain_kg * GRAIN_CP
                cap_new = cap_old + liters * WATER_CP + grist * GRAIN_CP
                p.mlt.temp_c = (
                    cap_old * p.mlt.temp_c
                    + liters * WATER_CP * strike_c
                    + grist * GRAIN_CP * 18.3
                ) / cap_new
                p.mlt.liters += liters
                p.mash = add_grist(p.mash, grist / (p.grain_kg + grist))
            else:
                p.overflow_l += p.mlt.add(liters, strike_c)
            p.grain_kg += grist
            p.extract_kg += grist * EXTRACT_POTENTIAL
        p.sparge_lpm = self.num("mlt.sparge_valve_pct") / 100 * 40.0
        sparge = p.hlt.take(p.sparge_lpm / 60.0 * dt)
        p.sparge_lpm = sparge / dt * 60.0
        p.overflow_l += p.mlt.add(sparge, p.hlt.temp_c)
        if p.mlt.liters > 1.0:
            cap = p.mlt.liters * WATER_CP + p.grain_kg * GRAIN_CP
            p.mlt.temp_c += (q_w - 25.0 * (p.mlt.temp_c - amb_c)) / cap * dt
            if p.grain_kg > 0:
                before = p.mash.conversion
                p.mash = mash_step(p.mash, p.mlt.temp_c, dt / 60.0, self.mash_params)
                p.dissolved_kg += max(p.mash.conversion - before, 0.0) * p.extract_kg
        # Plato of the liquor: dissolved extract over liquor water plus extract.
        water_kg = max(p.mlt.liters, 1.0)
        p.mlt.plato = 100.0 * p.dissolved_kg / (water_kg + p.dissolved_kg)
        # Lauter runoff: valve-limited, no more than the bed passes and than the free
        # liquid. The wort leaves at the liquor's concentration, and the kettle gets
        # all of it: the water and the extract (a liter of wort counts as a kilogram
        # here).
        free = max(p.mlt.liters - p.grain_kg * ABSORPTION_L_KG, 0.0)
        extract = p.mlt.plato / 100.0
        p.runoff_lpm = min(
            self.num("mlt.runoff_valve_pct") / 100 * 40.0,
            free / (1.0 - extract) / dt * 60,
            BED_HEAD_PSI / (BED_PSI_PER_LPM * p.compaction),
        )
        out = p.runoff_lpm / 60.0 * dt
        p.mlt.take(out * (1.0 - extract))
        p.dissolved_kg -= out * extract
        p.runoff_l += out
        if out > 0:
            before_l = p.kettle.liters
            p.overflow_l += p.kettle.add(out, p.mlt.temp_c, p.mlt.plato)
            p.rescale_hops(before_l)
        rake = self.rake_running
        if p.runoff_lpm > 0 and not rake:
            p.compaction += 0.0006 * dt
        elif rake:
            p.compaction = max(1.0, p.compaction - 0.004 * dt)
        target_in = 6.0 if rake else 30.0
        p.rake_in += max(min(target_in - p.rake_in, 0.15 * dt), -0.15 * dt)

    def _kettle(self, dt: float, q_w: float, amb_c: float, boil_c: float) -> None:
        p = self.proc
        k = p.kettle
        p.hood_w = 0.0
        if k.liters <= 1.0:
            p.boiling = False
            return
        cap = k.liters * WORT_CP
        loss = 60.0 * (k.temp_c - amb_c)
        if self.on("kettle.whirlpool_valve") or (
            self.autopilot
            and self.pilot.kettle_brew is not None
            and self.pilot.kettle_brew.phase == "WHIRLPOOL"
        ):
            stand = f_to_c(180.0)
            if k.temp_c > stand:  # recirculation cooling to the stand temperature
                k.temp_c += (stand - k.temp_c) * dt / 300.0
        else:
            k.temp_c += (q_w - loss) / cap * dt
        p.boiling = k.temp_c >= boil_c - 0.05 and q_w > loss
        if k.temp_c >= boil_c:
            excess = (k.temp_c - boil_c) * cap  # energy above the boiling point
            k.temp_c = boil_c
            evap = excess / H_FG
            water = k.liters * (1 - k.plato / 100)
            extract = k.liters * k.plato / 100
            water = max(water - evap, 1.0)
            before_l = k.liters
            k.liters = water + extract
            p.rescale_hops(before_l)
            k.plato = 100.0 * extract / k.liters
            p.hood_w = evap * H_FG / dt
        if p.boiling:
            p.boil_min += dt / 60.0
        rate = (
            isomerization_rate_ratio(boil_c)
            if p.boiling
            else (hosom_relative_utilization(k.temp_c + 273.15))
        )
        p.hops = [(mg, t + rate * dt / 60.0) for mg, t in p.hops]
        p.hood_w += max(loss, 0.0)
        if not p.boiling and k.temp_c < 60.0:
            p.boil_min = 0.0

    def _knockout(self, dt: float, powered: bool) -> None:
        p = self.proc
        running = self.on("knockout.pump_run") and powered and p.kettle.liters > 1.0
        p.wort_lpm = (
            self.num("knockout.pump_speed_pct") / 100 * 120.0 if running else 0.0
        )
        # With every knockout inlet in the cellar shut, the pump runs against a
        # closed line and the wort stays in the kettle.
        if not self.on("knockout.to_fv_valve") or self.input("cellar/knockout.path_open", 1.0) < 0.5:
            p.wort_lpm = 0.0
        out = p.kettle.take(p.wort_lpm / 60.0 * dt)
        p.wort_lpm = out / dt * 60.0
        if p.wort_lpm > 0:
            p.knocking_out = True
            p.knockout_l += out
        elif p.knocking_out and p.kettle.level_pct <= KETTLE_HEEL_PCT:
            # The knockout is over: count the brew and dump the heel (trub) to
            # the drain. plc-brewhouse stops the pump at 5 % of the kettle, so
            # a count that waited for an empty kettle never came with a PLC.
            self._empty_kettle()
        o2_sp = self.num("knockout.o2_sp_slpm") if p.wort_lpm > 0 else 0.0
        p.o2_slpm += (o2_sp - p.o2_slpm) * min(dt / 2.0, 1.0)
        if p.wort_lpm <= 0:
            p.glycol_w = 0.0
            p.do_ppm = max(p.do_ppm - 0.05 * dt, 0.0)
            return
        m_wort = p.wort_lpm / 60.0 * 1.06
        c_wort = m_wort * WORT_CP
        # Stage 1: CLT water at 1.1x the wort flow, to the HLT (heat recovery). A
        # self-acting valve takes less when the wort leaves stage 1 under 68 °F: the city
        # water of early spring would cool it below its setpoint, and nothing after
        # stage 1 can warm it.
        cold = min(max(f_to_c(68.0) - p.stage1_out_c, 0.0), 10.0)
        water = p.clt.take((1.1 - 0.04 * cold) * p.wort_lpm / 60.0 * dt)
        c_water = water / dt * WATER_CP
        s1 = counterflow(p.kettle.temp_c, p.clt.temp_c, c_wort, c_water, 36000.0)
        p.overflow_l += p.hlt.add(water, s1.cold_out)
        # Stage 2: glycol trim. The valve passes its full flow from half the pump
        # speed up (the header pressure follows its square), and none without a pump.
        gly_c = f_to_c(self.input("utilities/glycol.supply_f", 28.0))
        psig = max(self.input("utilities/glycol.pump_psig", GLYCOL_FULL_PSIG), 0.0)
        c_gly = (
            min(math.sqrt(psig / GLYCOL_FULL_PSIG) / 0.5, 1.0)
            * self.num("knockout.glycol_valve_pct")
            / 100
            * 100.0
            / 60.0
            * 1.03
            * GLYCOL_CP
        )
        s2 = counterflow(s1.hot_out, gly_c, c_wort, c_gly, 15000.0)
        # The plates and piping hold heat: outlet temperatures lag (tau 15 s).
        lag = min(dt / 15.0, 1.0)
        p.stage1_out_c += (s1.hot_out - p.stage1_out_c) * lag
        p.wort_out_c += (s2.hot_out - p.wort_out_c) * lag
        p.glycol_w = s2.duty_w
        dosed = p.o2_slpm * 1430.0 / max(p.wort_lpm, 1e-6)  # mg O2 per L of wort
        p.do_ppm = min(0.6 * dosed, 25.0)

    # -- publications ------------------------------------------------------------------

    def point_value(self, pub: Publication) -> Value:
        """A rio-brewhouse point."""
        tag = f"{pub.device}.{pub.point}"
        if tag in DEFAULT_COMMANDS:
            return self.cmd(tag)
        p = self.proc
        values: dict[str, Value] = {
            "mill.silo_level_pct": 100.0 * p.silo_kg / p.silo_capacity_kg,
            "mill.speed_hz": p.mill_hz,
            "mill.running": p.mill_hz > 1.0,
            "clt.level_pct": p.clt.level_pct,
            "clt.temp_f": c_to_f(p.clt.temp_c),
            "clt.high_level": p.clt.level_pct > 95.0,
            "hlt.level_pct": p.hlt.level_pct,
            "hlt.temp_f": c_to_f(p.hlt.temp_c),
            # BH.HLT.LSL01 is made (true) while the liquor covers the jacket,
            # as plant.yaml describes it and plc-brewhouse uses it: steam only
            # while it is true. It drops below 15 %.
            "hlt.low_level": p.hlt.level_pct >= 15.0,
            "mlt.temp_f": c_to_f(p.mlt.temp_c),
            "mlt.level_pct": min(
                100.0 * (p.mlt.liters + 0.7 * p.grain_kg) / p.mlt.capacity_l, 100.0
            ),
            "mlt.bed_dp_psi": self.bed_dp_psi,
            "mlt.runoff_gpm": p.runoff_lpm / LPM_PER_GPM,
            "mlt.sparge_gpm": p.sparge_lpm / LPM_PER_GPM,
            "mlt.rake_height_in": p.rake_in,
            "mlt.rake_running": self.rake_running,
            "kettle.temp_f": c_to_f(p.kettle.temp_c),
            "kettle.level_pct": p.kettle.level_pct,
            "kettle.ambient_psia": self.ambient_kpa / KPA_PER_PSI,
            "kettle.high_level": p.kettle.level_pct > 95.0,
            "knockout.wort_gpm": p.wort_lpm / LPM_PER_GPM,
            "knockout.stage1_out_f": c_to_f(p.stage1_out_c),
            "knockout.wort_out_f": c_to_f(p.wort_out_c),
            "knockout.o2_slpm": p.o2_slpm,
            "knockout.do_ppm": p.do_ppm,
            "knockout.pump_running": p.wort_lpm > 0,
            "panel.requests": float(self.panel_requests),
            "panel.withdrawn": float(self.panel_withdrawn),
        }
        if tag not in values:
            raise KeyError(f"no model value for {pub.key}")
        value = values[tag]
        return value if isinstance(value, bool) else max(float(value), 0.0)

    def output_value(self, name: str) -> Value:
        """Outputs to utilities, building, cellar, and power."""
        p = self.proc
        match name:
            case "steam.demand_kw":
                return p.steam_w / 1e3
            case "glycol.load_kw":
                return p.glycol_w / 1e3
            case "drain.gpm":
                return p.drain_lpm / LPM_PER_GPM
            case "ro.draw_gpm":
                return p.ro_gpm
            case "hood.heat_kw":
                return p.hood_w / 1e3
            case "knockout.gpm":
                return (
                    p.wort_lpm / LPM_PER_GPM if self.on("knockout.to_fv_valve") else 0.0
                )
            case "knockout.plato":
                return p.kettle.plato
            case "batch.phase":
                return float(self.phase)
            case "batch.completed":
                return float(p.brews_completed)
            case "batch.active":
                return float(int(p.grain_kg > 0) + int(p.kettle.liters > 50.0))
            case "load.mcc1.kw":
                return self.mcc1_kw
        raise KeyError(f"no output {name}")

    @property
    def mcc1_kw(self) -> float:
        """MCC-1 electrical load: mill, auger, rake, wort pump, controls."""
        p = self.proc
        if not self.powered:
            return 0.0
        kw = 0.6
        kw += 7.5 * min(p.mill_hz / 60.0, 1.0)
        kw += 1.5 if p.mill_hz > 1 and self.on("mill.auger_run") else 0.0
        kw += 2.2 if self.rake_running else 0.0
        kw += (
            3.7 * (self.num("knockout.pump_speed_pct") / 100) ** 3
            if p.wort_lpm > 0
            else 0.0
        )
        return kw

    def truth(self) -> dict[str, Any]:
        """Published values plus the batch state."""
        doc = super().truth()
        p = self.proc
        doc["batch"] = {
            "phase": self.phase,
            "batch_id": self.batch_id,
            "autopilot": self.autopilot,
            "panel": {
                "requested": self.panel_requests,
                "accepted": self.panel_accepted,
                "pending": self.panel_pending,
                "withdrawn": self.panel_withdrawn,
            },
            "boil_min": p.boil_min,
            "kettle_plato": p.kettle.plato,
            "brews_dumped": p.brews_dumped,
            "overflow_l": p.overflow_l,
            "drained_l": p.drained_l,
            "ibu": self.ibu,
            "mash_fermentability": p.mash.fermentability,
            "wort_boil_c": wort_boiling_point_c(self.ambient_kpa, p.kettle.plato),
        }
        return doc

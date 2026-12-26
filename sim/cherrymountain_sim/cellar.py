"""Cellar process model: fermenters with kinetics, jackets, and headspace.

Combines the de Andrés-Toro kinetics (compressed time), the jacket thermal
model (wall time), and a headspace CO2 balance with an automatic spunding
valve (wall time). See DESIGN.md §6.3, §9.3, and §9.4. A ``spunding-fault``
event sticks a spunding valve at a pressure of its own: the vessel then holds
that pressure whatever setpoint the PLC or the autopilot writes, and the written
setpoint still reads back unchanged.

Simplifications: the headspace is treated as CO2 (it is purged quickly by
fermentation gas), dissolved CO2 is not tracked, and the spunding valve is
an ideal relief at its setpoint (shut when the setpoint is 0 psia).

Every fermenter and bright tank also has a spring-loaded pressure-relief valve
(PSV, :class:`cherrymountain_sim.relief.ReliefValve`) at the 15 psig MAWP. It
is the mechanical limit a written spunding setpoint cannot move: it lifts at
its set pressure, vents CO2 into the cellar room at up to its rated capacity,
and reseats once the head has blown down 10 %.
"""

from __future__ import annotations

import math
import random
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from cherrymountain_sim.carbonation import (
    MOLAR_VOLUME_STP_L,
    BrightTank,
    equilibrium_volumes,
)
from cherrymountain_sim.fermentation import (
    ALE,
    CO2_PER_ETHANOL,
    HEAT_KJ_PER_KG_EXTRACT,
    YEAST_KILL_C,
    Fermentation,
    FermentState,
    KineticParams,
    Wort,
    blend,
    killed,
    pitch,
)
from cherrymountain_sim.relief import ReliefValve
from cherrymountain_sim.thermal import JacketedVessel, Zone, c_to_f, f_to_c, glycol_flow
from cherrymountain_sim.timebase import TimeBase

LITERS_PER_BBL: float = 117.348
R_GAS: float = 8.314462  # J/(mol K)
CO2_G_PER_MOL: float = 44.01
PA_PER_PSI: float = 6894.757
#: Mechanical vacuum relief opens this far below ambient (psi).
VACUUM_RELIEF_PSI: float = 0.3
#: Longest kinetic sub-step, hours.
MAX_KINETIC_STEP_H: float = 0.05
LITERS_PER_GAL: float = 3.78541
#: The share of its equilibrium CO2 a racked beer still holds in the bright tank
#: (a transfer under counter-pressure loses some; an assumption, not a measurement).
RACK_CO2_KEPT: float = 0.8
#: CO2 the hop port's purge valve passes, standard L/min (an assumption: the 150 L of
#: the 3 minutes fill 195 L at the site's pressure, 2.2 times an 87 L doser).
HOP_PURGE_SLPM: float = 50.0
#: What the doser's open valve lets into the beer: the recipe's 2 lb/bbl for a
#: 30 bbl batch in plc-cellar's 60 s dose.
HOP_DOSE_LB_PER_S: float = 1.0
#: The recipe's fermentation temperature, °F, and the age at which its beer is
#: crashed, kinetic hours (the autopilot's profile; the initial state follows it).
FERMENT_F: float = 66.0
AUTO_CRASH_H: float = 240.0
#: The strongest wort the gravity and kinetics formulas are used for, °P.
MAX_WORT_PLATO: float = 25.0
#: A fermenter that holds a brew stays the knockout target this long after its
#: first wort: the batch engine's reservation (batch_engine.js, fv_reserve_s).
FILL_RESERVE_S: float = 12 * 3600.0
#: The brews that go into one fermenter: the batch engine's brews_per_fv.
BREWS_PER_FV: int = 2
#: With no brew in the brewhouse, a target that has had no wort for this long is
#: not waiting for a second brew. The next mash is in well within it. Wort that
#: comes sooner than this is the same brew, after a hold in its knockout.
SECOND_BREW_GAP_S: float = 2 * 3600.0
#: The kinetics of a fermenter that waits for its second brew.
REAL_TIME: TimeBase = TimeBase(compression=1.0)


class FermenterConfig(BaseModel):
    """Geometry and heat-transfer constants for one 30 bbl unitank."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    volume_bbl: float = 30.0
    headspace_l: float = 900.0
    side_fraction: float = 0.75  # liquid share of the side zone
    ua_side_w_k: float = 1050.0  # 300 W/m²K x 3.5 m²
    ua_cone_w_k: float = 360.0  # 300 W/m²K x 1.2 m²
    ua_mix_w_k: float = 400.0
    ua_ambient_side_w_k: float = 12.0
    ua_ambient_cone_w_k: float = 4.0
    steel_side_kg: float = 600.0
    steel_cone_kg: float = 200.0
    wort_kg_per_l: float = 1.04
    pitch_g_l: float = 2.5  # ale pitch (lager reference uses 4 g/L)
    wort: Wort = Field(default_factory=Wort)
    params: KineticParams = ALE

    @property
    def volume_l(self) -> float:
        """Working volume, L."""
        return self.volume_bbl * LITERS_PER_BBL


class Environment(BaseModel):
    """Boundary conditions from other federates (or their defaults)."""

    glycol_supply_f: float = 28.0
    glycol_psig: float = 30.0  # glycol supply pressure (0 with the pumps off)
    ambient_f: float = 68.0  # cellar room
    ambient_psia: float = 12.1
    knockout_gpm: float = 0.0  # wort arriving from the brewhouse
    knockout_f: float = 64.0  # its temperature
    knockout_plato: float = 16.1  # its strength
    brews_active: float = 0.0  # brews in the mash tun or the kettle
    beer_draw_gpm: float = 0.0  # beer leaving BBT-202 for packaging
    co2_supply_psig: float = 60.0


class Fluxes(BaseModel):
    """Real-time-equivalent fluxes exported by one fermenter."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    co2_gen_gps: float = 0.0  # CO2 evolved by fermentation, g/s
    co2_vent_gps: float = 0.0  # CO2 vented to the room by spunding, g/s
    psv_gps: float = 0.0  # CO2 vented to the room by the relief valve, g/s
    heat_w: float = 0.0  # fermentation heat, W
    jacket_w: float = 0.0  # heat removed by the glycol jackets, W


class InitialState(BaseModel):
    """Per-vessel initial state (from plantgen's federate config).

    Fermenters use ``empty`` or ``fermenting``; bright tanks use ``empty``,
    ``carbonating``, or ``serving`` with ``level_pct`` and ``co2_vol``.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    phase: Literal["empty", "fermenting", "carbonating", "serving"] = "empty"
    sim_hours: float = 0.0  # time since pitch
    temp_f: float = 66.0
    dry_hop_lb_per_bbl: float = 0.0
    spund_sp_psig: float | None = None
    level_pct: float | None = None
    co2_vol: float | None = None


class Transfer(BaseModel):
    """Beer moving from one vessel to another through the transfer pump."""

    src: str
    dst: str
    gpm: float = 30.0
    #: Liters that stay in the source (the yeast and trub racking leaves).
    leave_l: float = 0.0
    moved_l: float = 0.0
    #: The source ran dry (down to ``leave_l``) or the destination is full.
    done: bool = False


class Leak(BaseModel):
    """A scenario CO2 release into the cellar room (event API)."""

    unit: str
    gps: float
    remaining_s: float


class Fermenter:
    """One FV: kinetics, two jacket zones (side, cone), and headspace."""

    unit: str
    cfg: FermenterConfig
    env: Environment
    #: The wort this batch started from (of both brews, once they are mixed).
    wort: Wort
    kinetics: Fermentation
    state: FermentState | None
    vessel: JacketedVessel
    spund_sp_psia: float
    #: A stuck spunding valve's own set pressure (``spunding-fault``), or None.
    spund_fault_psia: float | None
    gas_mol: float
    spund_open: bool
    psv: ReliefValve
    fluxes: Fluxes
    co2_vented_g: float
    co2_generated_g: float
    liquid_l: float
    age_h: float
    #: Cleaned since it was last emptied (it matters while the vessel is empty).
    clean: bool
    #: Wort went in before the vessel was cleaned (this batch is at risk).
    dirty_fill: bool
    #: The knockout inlet valve (CEL.KO.XVnn) is open.
    inlet_open: bool

    def __init__(
        self,
        unit: str,
        env: Environment,
        cfg: FermenterConfig | None = None,
        temp_f: float = 66.0,
    ) -> None:
        self.unit = unit
        self.cfg = cfg or FermenterConfig()
        self.env = env
        self._set_wort(self.cfg.wort)
        self.state = None
        t_c = f_to_c(temp_f)
        self.vessel = JacketedVessel(
            [
                Zone(
                    name="side",
                    liquid_kg=0.0,
                    ua_jacket_w_k=self.cfg.ua_side_w_k,
                    ua_ambient_w_k=self.cfg.ua_ambient_side_w_k,
                    temp_c=t_c,
                    steel_kg=self.cfg.steel_side_kg,
                ),
                Zone(
                    name="cone",
                    liquid_kg=0.0,
                    ua_jacket_w_k=self.cfg.ua_cone_w_k,
                    ua_ambient_w_k=self.cfg.ua_ambient_cone_w_k,
                    temp_c=t_c,
                    steel_kg=self.cfg.steel_cone_kg,
                ),
            ],
            self.cfg.ua_mix_w_k,
        )
        self.spund_sp_psia = env.ambient_psia + 1.0
        self.spund_fault_psia = None
        self.gas_mol = self.mol_at(env.ambient_psia)
        self.spund_open = False
        self.psv = ReliefValve()
        self.fluxes = Fluxes()
        self.co2_vented_g = 0.0  # running totals for mass-balance checks
        self.co2_generated_g = 0.0
        self.liquid_l = 0.0
        self.age_h = 0.0  # kinetic hours since pitch (the autopilot stages on it)
        self.clean = True
        self.dirty_fill = False
        self.inlet_open = False

    # -- setup -------------------------------------------------------------------------

    def fill_and_pitch(self, temp_f: float | None = None) -> None:
        """Fill with wort and pitch yeast (knockout)."""
        self._set_liquid(self.cfg.volume_l)
        if temp_f is not None:
            self.vessel.zone("side").temp_c = f_to_c(temp_f)
            self.vessel.zone("cone").temp_c = f_to_c(temp_f)
        self._set_wort(self.cfg.wort)
        self.state = pitch(self.wort.fermentable, self.cfg.pitch_g_l)

    def _set_wort(self, wort: Wort) -> None:
        self.wort = wort
        self.kinetics = Fermentation(wort.fermentable, self.cfg.params)

    def _set_liquid(self, liters: float) -> None:
        self.liquid_l = liters
        liquid = liters * self.cfg.wort_kg_per_l
        side = self.vessel.zone("side")
        cone = self.vessel.zone("cone")
        side.liquid_kg = liquid * self.cfg.side_fraction
        cone.liquid_kg = liquid - side.liquid_kg

    def receive(self, liters: float, temp_f: float, plato: float | None = None) -> None:
        """Knockout: wort arrives (oxygenated and pitched in line), at ``plato``
        (the recipe's strength when not given).

        It mixes by volume with what the vessel holds: heat, sugar, yeast,
        ethanol, and the batch's age. So a second brew brings its own sugar
        and yeast, and dilutes what the first has fermented so far.
        """
        new = min(self.liquid_l + liters, self.cfg.volume_l)
        if new <= self.liquid_l:
            return
        recipe = self.cfg.wort
        og = recipe.og_plato if plato is None else min(max(plato, 0.0), MAX_WORT_PLATO)
        fresh = pitch(recipe.at(og).fermentable, self.cfg.pitch_g_l)
        if self.state is None:
            self.state = fresh
            self.dirty_fill = not self.clean
        share = (new - self.liquid_l) / new
        for z in self.vessel.zones:
            z.temp_c += share * (f_to_c(temp_f) - z.temp_c)
        self.state = blend(self.state, fresh, share)
        self.age_h *= 1.0 - share
        self._set_wort(recipe.at(self.wort.og_plato + share * (og - self.wort.og_plato)))
        self._set_liquid(new)

    def draw(self, liters: float) -> float:
        """Racking: beer leaves through the racking arm; returns the liters taken.
        The headspace is a constant volume at any fill, so the head does not change."""
        taken = min(max(liters, 0.0), self.liquid_l)
        self._set_liquid(self.liquid_l - taken)
        return taken

    def dump(self) -> float:
        """Empty the vessel after racking: the yeast and trub left in the cone go
        to the drain, and the vessel is dirty, and open until the next wort (see
        :meth:`step`). Its head is vented outdoors, so the room gets none of it.
        Returns the liters dumped."""
        left = self.liquid_l
        self._set_liquid(0.0)
        self.state = None
        self.age_h = 0.0
        self.clean = False
        self.dirty_fill = False
        self.gas_mol = self.mol_at(self.env.ambient_psia)
        return left

    def advance_kinetics(self, sim_hours: float, temp_f: float) -> None:
        """Run the kinetics alone (isothermal), e.g. to set an initial state."""
        if self.state is None:
            raise RuntimeError(f"{self.unit} is empty")
        t_k = f_to_c(temp_f) + 273.15
        n = max(1, math.ceil(sim_hours / MAX_KINETIC_STEP_H))
        for _ in range(n):
            self.state = self.kinetics.step(self.state, t_k, sim_hours / n)
        self.age_h += sim_hours

    def dry_hop(self, dose_lb_per_bbl: float) -> None:
        """Add dry hops; starts the hop-creep sugar source.

        Hop enzymes convert residual dextrins to fermentable sugar, so the
        converted extract moves from the residual pool (gravity unchanged).
        """
        if self.state is None:
            raise RuntimeError(f"{self.unit} is empty")
        extra = dose_lb_per_bbl * self.cfg.params.hop_creep_yield
        self.state = self.state.model_copy(
            update={
                "hop_extract": self.state.hop_extract + extra,
                "residual_offset": self.state.residual_offset - extra,
            }
        )

    # -- observables -------------------------------------------------------------------

    @property
    def filled(self) -> bool:
        """True when the vessel holds wort or beer."""
        return self.state is not None

    def zone_temp_f(self, zone: str) -> float:
        """Zone temperature, °F."""
        return c_to_f(self.vessel.zone(zone).temp_c)

    def valve(self, zone: str) -> bool:
        """Glycol solenoid state for a zone."""
        return self.vessel.zone(zone).valve_open

    def set_valve(self, zone: str, open_: bool) -> None:
        """Command a glycol solenoid."""
        self.vessel.zone(zone).valve_open = bool(open_)

    @property
    def level_pct(self) -> float:
        """Fill as a percentage of the 30 bbl working volume (no transmitter)."""
        return 100.0 * self.liquid_l / self.cfg.volume_l

    @property
    def gravity_plato(self) -> float:
        """Apparent extract the density meter reads (0 when empty)."""
        if self.state is None:
            return 0.0
        return self.wort.gravity(self.state)

    @property
    def pressure_psia(self) -> float:
        """Headspace pressure, psia (gas at the side-zone temperature)."""
        t_k = self.vessel.zone("side").temp_c + 273.15
        pa = self.gas_mol * R_GAS * t_k / (self.cfg.headspace_l / 1000.0)
        return pa / PA_PER_PSI

    def mol_at(self, psia: float) -> float:
        """Headspace gas moles that give ``psia`` at the current temperature."""
        t_k = self.vessel.zone("side").temp_c + 273.15
        return psia * PA_PER_PSI * (self.cfg.headspace_l / 1000.0) / (R_GAS * t_k)

    # -- dynamics ----------------------------------------------------------------------

    def step(self, wall_dt_s: float, tb: TimeBase) -> Fluxes:
        """Advance ``wall_dt_s`` wall seconds.

        Fluxes come from the kinetic rates at the start of the step, per sim
        hour, so they are real-time-equivalent (§9.4). The kinetic state then
        advances by ``wall_dt_s * compression``.
        """
        co2_gps = 0.0
        heat_w = 0.0
        if self.state is not None:
            if self.vessel.mean_temp_c >= YEAST_KILL_C:
                self.state = killed(self.state)
            t_k = self.vessel.mean_temp_c + 273.15
            r = self.kinetics.rates(self.state, t_k)
            vol = self.liquid_l
            co2_gps = tb.flux_per_second(CO2_PER_ETHANOL * r.ethanol * vol)
            extract_kg_per_h = max(r.sugar_consumed, 0.0) * vol / 1000.0
            heat_w = 1e3 * tb.flux_per_second(extract_kg_per_h * HEAT_KJ_PER_KG_EXTRACT)
            sim_h = tb.kinetic_hours(wall_dt_s)
            self.age_h += sim_h
            n = max(1, math.ceil(sim_h / MAX_KINETIC_STEP_H))
            for _ in range(n):
                self.state = self.kinetics.step(self.state, t_k, sim_h / n)

        flow = glycol_flow(self.env.glycol_psig)
        for zone in self.vessel.zones:
            zone.glycol_flow = flow
        jacket_w = self.vessel.step(
            wall_dt_s,
            heat_w,
            f_to_c(self.env.glycol_supply_f),
            f_to_c(self.env.ambient_f),
        )

        # Headspace: real-time CO2 inflow, ideal-gas pressure, spunding relief.
        self.gas_mol += co2_gps * wall_dt_s / CO2_G_PER_MOL
        self.co2_generated_g += co2_gps * wall_dt_s
        vent_g = 0.0
        # A setpoint of 0 psia or less holds the valve shut, so an output that
        # fell to 0 (a stopped OpenPLC) keeps the tank's gas; the PSV is the limit.
        # A stuck valve (spunding-fault) holds its own pressure, whatever the PLC writes.
        stuck = self.spund_fault_psia is not None
        sp = self.spund_fault_psia if stuck else self.spund_sp_psia
        sp = max(sp, self.env.ambient_psia)
        if (stuck or self.spund_sp_psia > 0) and self.pressure_psia > sp:
            excess = self.gas_mol - self.mol_at(sp)
            self.gas_mol -= excess
            vent_g = excess * CO2_G_PER_MOL
            self.spund_open = True
        else:
            self.spund_open = False
        # The PSV, set at the MAWP, limits a spunding setpoint written above it.
        ambient = self.env.ambient_psia
        reseat = self.mol_at(ambient + self.psv.cfg.reseat_psig)
        psv_g = self.psv.relieve(
            self.pressure_psia - ambient,
            (self.gas_mol - reseat) * CO2_G_PER_MOL,
            wall_dt_s,
        )
        self.gas_mol -= psv_g / CO2_G_PER_MOL
        floor = ambient - VACUUM_RELIEF_PSI
        if self.state is None:
            # An empty vessel stands open to the room, so its head does not rise as
            # it warms: plc-cellar takes the vented head for a sign that it is empty.
            self.gas_mol = self.mol_at(ambient)
        elif self.pressure_psia < floor:  # vacuum relief admits air
            self.gas_mol = self.mol_at(floor)
        self.co2_vented_g += vent_g + psv_g
        self.fluxes = Fluxes(
            co2_gen_gps=co2_gps,
            co2_vent_gps=vent_g / wall_dt_s,
            psv_gps=psv_g / wall_dt_s,
            heat_w=heat_w,
            jacket_w=jacket_w,
        )
        return self.fluxes


class Cellar:
    """All fermenters plus the sim clock and cellar-level aggregates."""

    tb: TimeBase
    env: Environment
    sim_hours: float
    fermenters: dict[str, Fermenter]
    bbts: dict[str, BrightTank]
    leaks: list[Leak]
    #: The fermenter that takes the wort, the brews it has had since it was empty,
    #: seconds since its first wort, and seconds since the last wort of any knockout.
    knockout_target: str | None
    fill_brews: int
    fill_s: float
    idle_s: float
    #: The transfer the pump is making (the crew sets and clears it).
    transfer: Transfer | None
    #: What the transfer pump moved in the last step, gal/min.
    transfer_gpm: float
    #: Wort that arrived with the fermenter full or none to take it, L.
    knockout_lost_l: float
    #: The hop port's CO2 purge valve is open (the doser belongs to no vessel).
    hop_purge: bool
    #: The dose valve is open, and the fermenters whose hop manifold valve is.
    hop_dose: bool
    hop_to: set[str]
    #: The built-in operator works the knockout inlets and the transfer
    #: permissive, by plc-cellar's rules. False while a PLC does.
    built_in: bool
    #: The permissive relay in the transfer pump's starter, as a PLC set it.
    permit: bool
    #: The vessels the CIP line is on (the utilities' swing panel), whether the
    #: wash returns, and the washes that were verified so far.
    cip_on: set[str]
    cip_flow: bool
    cip_verified: float

    def __init__(
        self,
        units: list[str],
        *,
        tb: TimeBase | None = None,
        env: Environment | None = None,
        initial: dict[str, InitialState] | None = None,
        start_sim_hours: float = 0.0,
        cfg: FermenterConfig | None = None,
        bbts: list[str] | None = None,
    ) -> None:
        self.tb = tb or TimeBase()
        self.env = env or Environment()
        self.sim_hours = start_sim_hours
        self.fermenters = {}
        self.bbts = {}
        self.leaks = []
        self.knockout_target = None
        self.fill_brews = 0
        self.fill_s = 0.0
        self.idle_s = 0.0
        self.transfer = None
        self.transfer_gpm = 0.0
        self.knockout_lost_l = 0.0
        self.hop_purge = False
        self.hop_dose = False
        self.hop_to = set()
        self.built_in = True
        self.permit = False
        self.cip_on = set()
        self.cip_flow = False
        self.cip_verified = 0.0
        self._knockout_flowing = False
        self._cip_counted = 0.0
        for unit in units:
            init = (initial or {}).get(unit) or InitialState()
            fv = Fermenter(unit, self.env, cfg, temp_f=init.temp_f)
            if init.phase == "fermenting":
                fv.fill_and_pitch(init.temp_f)
                # Beer past the crash age fermented warm before it got to temp_f.
                warm_h = min(init.sim_hours, AUTO_CRASH_H)
                if warm_h < init.sim_hours:
                    fv.advance_kinetics(warm_h, max(init.temp_f, FERMENT_F))
                    fv.advance_kinetics(init.sim_hours - warm_h, init.temp_f)
                elif warm_h > 0:
                    fv.advance_kinetics(warm_h, init.temp_f)
                if init.dry_hop_lb_per_bbl:
                    fv.dry_hop(init.dry_hop_lb_per_bbl)
            if init.spund_sp_psig is not None:
                fv.spund_sp_psia = self.env.ambient_psia + init.spund_sp_psig
                fv.gas_mol = fv.mol_at(fv.spund_sp_psia)
            self.fermenters[unit] = fv
        for unit in bbts or []:
            init = (initial or {}).get(unit) or InitialState(phase="empty", temp_f=34.0)
            phase = init.phase if init.phase != "fermenting" else "carbonating"
            self.bbts[unit] = BrightTank(
                unit,
                phase=phase,
                temp_f=init.temp_f,
                level_pct=init.level_pct or 0.0,
                co2_vol=init.co2_vol or 0.0,
                ambient_psia=self.env.ambient_psia,
            )

    def add_leak(self, unit: str, gps: float, seconds: float) -> None:
        """Start a CO2 release at ``unit`` (scenario event)."""
        if unit not in self.fermenters and unit not in self.bbts:
            raise KeyError(f"no vessel {unit}")
        self.leaks.append(Leak(unit=unit, gps=gps, remaining_s=seconds))

    def leak_gps(self, unit: str) -> float:
        """CO2 a scenario release lets out at ``unit``, g/s."""
        return sum(lk.gps for lk in self.leaks if lk.unit == unit)

    def psv(self, unit: str) -> ReliefValve:
        """The relief valve of a fermenter or bright tank."""
        if unit in self.fermenters:
            return self.fermenters[unit].psv
        return self.bbts[unit].psv

    def step(self, wall_dt_s: float) -> None:
        """Advance every vessel and the sim clock."""
        self._wash()
        self._knockout(wall_dt_s)
        self._transfer(wall_dt_s)
        self._dose(wall_dt_s)
        waiting = self.knockout_target if self.awaits_second_brew else None
        for unit, fv in self.fermenters.items():
            fv.step(wall_dt_s, REAL_TIME if unit == waiting else self.tb)
        serving = next(
            (u for u, b in self.bbts.items() if b.outlet_open and b.liquid_l > 0), None
        )
        for unit, bbt in self.bbts.items():
            bbt.step(
                wall_dt_s,
                glycol_f=self.env.glycol_supply_f,
                glycol_psig=self.env.glycol_psig,
                ambient_f=self.env.ambient_f,
                draw_gpm=self.env.beer_draw_gpm if unit == serving else 0.0,
                supply_psig=self.env.co2_supply_psig,
                ambient_psia=self.env.ambient_psia,
            )
        for leak in self.leaks:
            leak.remaining_s -= wall_dt_s
        self.leaks = [lk for lk in self.leaks if lk.remaining_s > 0]
        self.sim_hours += self.tb.kinetic_hours(wall_dt_s)

    @property
    def filling(self) -> bool:
        """True while the knockout target holds a brew and can take more wort: not
        full, not being racked, its first wort not FILL_RESERVE_S ago, and its last
        brew still to come or not over yet (a knockout that is held goes on in it)."""
        fv = self.fermenters.get(self.knockout_target or "")
        racked = self.transfer is not None and self.transfer.src == self.knockout_target
        return (
            fv is not None
            and fv.filled
            and fv.liquid_l < fv.cfg.volume_l
            and not racked
            and self.fill_s < FILL_RESERVE_S
            and (self.fill_brews < BREWS_PER_FV or self.idle_s < SECOND_BREW_GAP_S)
        )

    @property
    def awaits_second_brew(self) -> bool:
        """True while the filling fermenter takes wort or can expect more: a brew
        is in the brewhouse, or was until SECOND_BREW_GAP_S ago. Its kinetics
        then run in real time. The brewhouse does, and two brews a few hours
        apart are one batch; at 48x the first would be beer before the second
        came (DESIGN.md §9.4)."""
        return self.filling and (
            self.env.brews_active > 0 or self.idle_s < SECOND_BREW_GAP_S
        )

    def takes_wort(self, unit: str) -> bool:
        """True when nothing about the vessel itself speaks against wort: it was
        cleaned, and the CIP line is not on it (plc-cellar's CEL.KO.XSnn)."""
        return self.fermenters[unit].clean and unit not in self.cip_on

    def _choose(self) -> str | None:
        """The built-in operator's fermenter for a knockout, as the batch engine
        reserves one (batch_engine.js, chooseFv): the one it is filling, up to
        BREWS_PER_FV brews, or that is empty again, else the first empty one."""
        target = self.knockout_target
        if (
            target is not None
            and self.takes_wort(target)
            and (self.filling or not self.fermenters[target].filled)
        ):
            return target
        return next(
            (u for u, fv in self.fermenters.items() if not fv.filled and self.takes_wort(u)),
            None,
        )

    @property
    def wort_path(self) -> bool:
        """True while wort from the brewhouse has somewhere to go: a knockout inlet
        is open, or the built-in operator has a fermenter to open one for."""
        if self.built_in and not self._knockout_flowing:
            return self._choose() is not None
        return any(fv.inlet_open for fv in self.fermenters.values())

    def _knockout(self, wall_dt_s: float) -> None:
        """Knockout wort goes into the fermenter whose inlet is open.

        The built-in operator opens one when a knockout starts and keeps it open
        for the whole of it: wort that arrives once the vessel is full goes to the
        drain. It must not start a batch of its own in the next empty vessel.
        """
        gpm = self.env.knockout_gpm
        starting = gpm > 0 and not self._knockout_flowing
        self._knockout_flowing = gpm > 0
        self.fill_s += wall_dt_s
        self.idle_s += wall_dt_s
        if self.built_in:
            choice = self._choose() if starting else None
            for unit, fv in self.fermenters.items():
                fv.inlet_open = gpm > 0 and (
                    unit == choice if starting else fv.inlet_open and self.takes_wort(unit)
                )
        if gpm <= 0:
            return
        new_brew = starting and self.idle_s >= SECOND_BREW_GAP_S
        self.idle_s = 0.0
        liters = gpm * LITERS_PER_GAL / 60.0 * wall_dt_s
        inlets = [unit for unit, fv in self.fermenters.items() if fv.inlet_open]
        if not inlets:
            self.knockout_lost_l += liters
            return
        target = self.knockout_target
        if target not in inlets:
            target = inlets[0]
        if target != self.knockout_target or not self.fermenters[target].filled:
            self.fill_s, self.fill_brews = 0.0, 1
        elif new_brew:
            self.fill_brews += 1
        self.knockout_target = target
        for unit in inlets:  # more than one only when somebody forced it
            fv = self.fermenters[unit]
            share = liters / len(inlets)
            room = max(fv.cfg.volume_l - fv.liquid_l, 0.0)
            fv.receive(min(share, room), self.env.knockout_f, self.env.knockout_plato)
            self.knockout_lost_l += max(share - room, 0.0)

    def _wash(self) -> None:
        """A wash through the CIP line: the vessel is not clean while it runs, and
        clean once the utilities verified it. One that was cut short leaves the
        vessel for the crew to clean."""
        verified = self.cip_verified > self._cip_counted
        self._cip_counted = self.cip_verified
        for unit in self.cip_on:
            vessel = self.fermenters.get(unit) or self.bbts.get(unit)
            if vessel is None:
                continue
            if self.cip_flow:
                vessel.clean = False
            if verified:
                vessel.clean = True

    def _dose(self, wall_dt_s: float) -> None:
        """Hops from the doser's open valve into the fermenter that the manifold
        leads to. With every manifold valve shut they stay in the doser."""
        if not self.hop_dose:
            return
        beers = [
            fv for unit, fv in self.fermenters.items() if unit in self.hop_to and fv.liquid_l > 0
        ]
        for fv in beers:
            pounds = HOP_DOSE_LB_PER_S * wall_dt_s / len(beers)
            fv.dry_hop(pounds / (fv.liquid_l / LITERS_PER_BBL))

    @property
    def permitted(self) -> bool:
        """True while the permissive relay lets the transfer pump run: what the PLC
        set, or the built-in operator's own look at the panel (a route is made, and
        the CIP line is on neither of its vessels)."""
        if not self.built_in:
            return self.permit
        t = self.transfer
        return t is not None and not {t.src, t.dst} & self.cip_on

    def _transfer(self, wall_dt_s: float) -> None:
        """Move beer along the transfer in progress, at the pump's rate, until
        the source is down to what it keeps or the destination is full."""
        t = self.transfer
        self.transfer_gpm = 0.0
        if t is None or t.done or wall_dt_s <= 0:
            return
        dst = self.bbts[t.dst]
        want = t.gpm * LITERS_PER_GAL / 60.0 * wall_dt_s
        room = max(dst.capacity_l - dst.liquid_l, 0.0)
        fv = self.fermenters.get(t.src)
        if fv is not None:
            move = min(want, max(fv.liquid_l - t.leave_l, 0.0), room)
            temp_f = fv.zone_temp_f("cone")
            co2 = RACK_CO2_KEPT * equilibrium_volumes(temp_f, fv.pressure_psia)
            moved = dst.receive(fv.draw(move), temp_f, co2) if move > 0 else 0.0
        else:
            src = self.bbts[t.src]
            move = min(want, max(src.liquid_l - t.leave_l, 0.0), room)
            temp_f, co2 = src.temp_f, src.co2_vol
            moved = dst.receive(src.draw(move), temp_f, co2) if move > 0 else 0.0
        t.moved_l += moved
        t.done = move < want - 1e-9
        self.transfer_gpm = moved / LITERS_PER_GAL / wall_dt_s * 60.0

    @property
    def beer_supply_psia(self) -> float:
        """Pressure in the beer line to the filler: the head of the bright tank
        on line (outlet open, beer in it), or 0 with no tank on line."""
        return next(
            (b.pressure_psia for b in self.bbts.values() if b.outlet_open and b.liquid_l > 0),
            0.0,
        )

    @property
    def co2_vent_gps(self) -> float:
        """CO2 vented into the cellar room, g/s (to the building federate):
        spunding, every relief valve, the hop-port purge, and scenario releases."""
        fv_vent = sum(
            fv.fluxes.co2_vent_gps + fv.fluxes.psv_gps
            for fv in self.fermenters.values()
        )
        bbt_vent = sum(b.psv.vent_gps for b in self.bbts.values())
        purge = self.hop_purge_slpm / 60.0 / MOLAR_VOLUME_STP_L * CO2_G_PER_MOL
        return fv_vent + bbt_vent + purge + sum(lk.gps for lk in self.leaks)

    @property
    def hop_purge_slpm(self) -> float:
        """CO2 through the hop port's purge valve, standard L/min."""
        return HOP_PURGE_SLPM if self.hop_purge and self.env.co2_supply_psig > 0 else 0.0

    @property
    def co2_draw_slpm(self) -> float:
        """CO2 drawn from the supply by the bright tanks and the hop-port
        purge, standard L/min."""
        return sum(b.co2_slpm for b in self.bbts.values()) + self.hop_purge_slpm

    @property
    def glycol_load_kw(self) -> float:
        """Heat the jackets put into the glycol loop, kW (to utilities)."""
        fermenters = sum(fv.fluxes.jacket_w for fv in self.fermenters.values())
        return (fermenters + sum(b.jacket_w for b in self.bbts.values())) / 1e3


class Sensor:
    """Adds seeded Gaussian measurement noise to published values."""

    rng: random.Random
    enabled: bool

    def __init__(self, seed: int = 0, enabled: bool = True) -> None:
        self.rng = random.Random(seed)
        self.enabled = enabled

    def read(self, value: float, sigma: float) -> float:
        """Return ``value`` plus noise with standard deviation ``sigma``."""
        if not self.enabled or sigma <= 0:
            return value
        return value + self.rng.gauss(0.0, sigma)

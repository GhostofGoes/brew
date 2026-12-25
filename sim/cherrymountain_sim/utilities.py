"""Utilities federate: glycol, steam, air, CO2, RO, wastewater, CIP (DESIGN.md §9.3).

Lumped first-order models with tank volumes, mass and energy balances, and a
pH/conductivity mixing model, stepped at 1 s in wall time.

- **Glycol.** Reservoir energy balance m·c_p·dT/dt = ΣQ_jackets + Q_HX2 +
  Q_pump + Q_room − Q_chiller. The 15-ton chiller has two 26.5 kW stages in the
  mechanical room and its air-cooled condenser outdoors; capacity falls and the
  COP drops as the outdoor air warms (:func:`chiller_cop`). The reservoir and the
  piping are indoors and take heat from the cellar's air, summer and winter. The
  OEM controller's staging (stage 1 at SP + 1 °F, stage 2 at SP + 3 °F, with
  hysteresis) runs here, because the chiller's points expose the stage status,
  not stage commands. A 35 % propylene glycol c_p of 3.8 kJ/(kg·K) is used (CoolProp
  ``INCOMP::MPG[0.35]`` gives about 3.75 at 28 °F; CoolProp is optional).
- **Steam.** A 200 kW electric boiler (ASME Section IV low-pressure steam,
  15 psig MAWP; DESIGN.md §18A.3) modulating on header pressure at 12 psig,
  with a storage capacity of 400 kJ/psi; the hardwired low-water cutoff trips
  it, and the safety valve set at 15 psig caps the header (lifts are counted).
- **Air.** A 15 hp load/unload compressor (100/120 psig) on a 240 gal receiver.
- **CO2.** A 6,000 lb bulk tank at about 300 psig with a 60 psig supply
  regulator. The main valve fails closed: its solenoid is on EP-1 and wired
  through the bas-vent shutoff relay (``co2relay.co2_ok``, de-energize to trip,
  dropped at 30,000 ppm in any area or on loss of detection; DESIGN.md §6.7), so
  it opens only while EP-1 is live, the relay is healthy, and the PLC commands it.
- **RO.** A 10 gal/min skid fills a 1,000 gal permeate tank, and the brewhouse's
  cold liquor tank draws from it at up to 30 gal/min. The skid runs on the tank's
  level. Once the tank is empty the brewhouse gets what the skid makes, and
  nothing while it stands.
- **Refrigerant.** The chiller holds 45 lb of R-410A. A ``refrigerant-leak``
  event leaks it (the detector at the chiller reads the mechanical room's
  concentration), ``repair`` stops the leak, and ``recharge`` tops it off and
  writes the charge record 40 CFR 84 Subpart C asks for: the pounds added and
  the leak rate by the annualizing method against the 30 %/yr repair trigger
  for industrial process refrigeration. Below 85 % charge the capacity falls;
  below 60 % the OEM controller trips on low suction (the fault bit).
- **Wastewater.** A 2,000 gal neutralization tank. Net base equivalents set
  the pH through a buffered titration curve; caustic and acid dosing pumps and
  a discharge valve (permitted at pH 6.0-9.0). The tank keeps the record a
  POTW pretreatment permit asks for (DESIGN.md §18A): the pH range seen at
  the discharge point, the volume discharged today, hourly pH samples, the
  time the valve was commanded while the pH was outside the permit band, and
  what a full tank spilled. The dosing pumps are on the MSB, and the discharge
  valve fails closed without it.
- **CIP.** The supply solution's conductivity follows the dosed chemical; the
  return lags it; return flow needs both pumps and a swing-panel route. The
  caustic comes from a tank that the steam holds at 80 °C, so the supply is at
  the 175 °F setpoint in about 3 minutes (the 60 kW heater alone would need 40);
  with no steam through the valve there is no hot caustic. The water and the
  acid come at room temperature. Rinse
  water returns to drain, carrying the residual chemical to wastewater. Each
  wash is logged as one verification record, held or paused or not (circuit,
  chemical, peak temperature and return conductivity, contact time;
  DESIGN.md §5.3). plc-utilities' lamp on the skid says when a wash is on.

As in the brewhouse, a built-in operator (``autopilot``) keeps the utilities
running until the PLC writes.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

from cherrymountain_sim.federate import (
    Federate,
    FederateConfig,
    Publication,
    ScenarioEvent,
    SimClock,
    Value,
)

GLYCOL_CP: float = 3800.0
WATER_CP: float = 4180.0
LPM_PER_GPM: float = 3.785411784
#: CO2 density at 0 °C and 1 atm, kg per standard liter.
CO2_KG_PER_SL: float = 1.977e-3
#: Conductivity per mol/L of NaOH (about 75 mS/cm at 1.5 %), mS/cm.
MS_PER_MOLAR: float = 213.0
CIP_ROUTES: tuple[str, ...] = (
    "route_bh",
    "route_fv101",
    "route_fv102",
    "route_fv103",
    "route_fv104",
    "route_bbt201",
    "route_bbt202",
)
#: CIP verification (DESIGN.md §5.3, §6.3): a wash counts as verified when its
#: caustic had this long in contact with the vessel, a rinse after the acid then
#: brought the return under CIP_RINSED_MS, and the sanitizer was in contact for
#: CIP_MIN_SANITIZE_S. Only real contact counts: seconds in which the return flow
#: is proven, the return has at least half the strength of the tank it comes from
#: (40 mS/cm of caustic is about 0.75 % NaOH, and 10 of the acid), and the caustic
#: comes at 160 °F or more. In a pause the spray stops, and the walls drain and
#: cool: no second of it counts. The range's steps are compressed to 5 minutes
#: (from about 20), and so are these times: 2.5 minutes stand for 10.
CIP_MIN_CAUSTIC_F: float = 160.0
CIP_MIN_RETURN_MS: float = 40.0
CIP_MIN_ACID_MS: float = 10.0
CIP_MIN_CONTACT_S: float = 150.0
CIP_RINSED_MS: float = 5.0
CIP_MIN_SANITIZE_S: float = 120.0
#: A wash whose pumps have stood for this long is closed as it is: what was left on
#: the walls has dried there. A cellar transfer, which pauses a wash, takes half of it.
CIP_IDLE_S: float = 3600.0
#: The remote I/O sends the lamp and the pumps one by one, so they may reach the model in
#: different steps: within this time they belong together.
CIP_SETTLE_S: float = 5.0
#: The caustic tank the steam holds hot, the room the skid stands in, and how
#: fast the supply takes the temperature of the tank it draws from.
CIP_CAUSTIC_TANK_C: float = 80.0
CIP_ROOM_C: float = 20.0
CIP_SUPPLY_TAU_S: float = 60.0
#: Conductivity of plain rinse water, mS/cm: it carries no caustic or acid.
CIP_WATER_MS: float = 0.5
#: Each of the two CIP pumps while it runs (2 hp), kW.
CIP_PUMP_KW: float = 1.5
#: Records kept in the federate (ground truth carries them on).
CIP_RECORDS: int = 20
#: Boiler: ASME Section IV low-pressure steam, safety valve at the MAWP (psig).
BOILER_MAWP_PSIG: float = 15.0
#: The RO skid's permeate, and what the pipe from its tank to the CLT passes, gal/min.
RO_GPM: float = 10.0
RO_SUPPLY_GPM: float = 30.0
#: The permeate tank, L (1,000 gal). It carries a double-brew day's draw, which
#: comes in steps of up to 30 gal/min, on the skid's 10. Below the second figure
#: its outlet draws air.
RO_TANK_L: float = 3785.0
RO_TANK_MIN_L: float = 20.0
#: The built-in operator starts the skid below the first level and stops it at the
#: second, %, as plc-utilities does.
RO_START_PCT: float = 80.0
RO_STOP_PCT: float = 95.0
#: The autopilot reopens the CO2 supply this long after the shutoff relay is
#: healthy again (the operator's reset after ventilating), s.
CO2_AUTO_RESET_S: float = 600.0
#: Chiller refrigerant (DESIGN.md §18A.3): R-410A nameplate charge, lb.
REFRIGERANT: str = "R-410A"
REFRIG_NAMEPLATE_LB: float = 45.0
#: R-410A vapor density at the site (83.4 kPa, 68 °F), kg/m3.
REFRIG_RHO_SITE: float = 2.49
#: The chiller's COP, fans and controls in the electricity, at 95 °F outdoors. A maker's
#: table for a machine of this size and refrigerant (York YCAL0022EE, form 150.67-EG1)
#: has an EER of 9.5 at 95 °F and 13.5 at 75 °F, with 40 °F water. It ends there: its
#: slope, carried on to the 28 °F of this plant, gives 8.0 and 11.6, and the maker's
#: factors for 30 % propylene glycol and for 6,000 ft take 5 % off (DESIGN.md §5.4).
CHILLER_COP_95F: float = 2.2
#: What the COP gains for each °F of cooler air ...
CHILLER_COP_PER_F: float = 0.045
#: ... down to about 60 °F. In colder air the fans cycle to keep the head pressure up.
CHILLER_COP_MAX: float = 3.8
#: Heat the reservoir, the headers, and the valves take from the room, kW/K: about 150 m
#: of insulated pipe, the bare pumps and valves, and a 1,800 kg tank.
GLYCOL_GAIN_KW_PER_K: float = 0.1
#: What the glycol pumps draw at full speed. All of it ends as heat in the glycol.
GLYCOL_PUMP_KW: float = 2.2
#: The chiller's mechanical room and its ventilation.
REFRIG_ROOM_M3: float = 150.0
REFRIG_ROOM_M3S: float = 0.1
#: Full scale of the room's detector, ppm (the range of its tag).
REFRIG_DETECTOR_MAX_PPM: float = 10000.0
#: 40 CFR 84 Subpart C leak-rate trigger for industrial process refrigeration, %/yr.
REFRIG_LEAK_TRIGGER_PCT: float = 30.0
#: refrigerant-leak rates by name, lb/day: a slow leak no detector sees, and a
#: broken line.
REFRIG_LEAK_RATES: dict[str, float] = {"low": 1.0, "medium": 20.0, "high": 2880.0}
G_PER_LB: float = 453.59237
WWN_SAMPLES: int = 48
#: The built-in operator starts the discharge above the first share of the tank and
#: ends it at the second, as plc-utilities does.
WWN_DISCHARGE_HIGH: float = 0.25
WWN_DISCHARGE_LOW: float = 0.15

#: Command defaults: every writable point, as the autopilot leaves them.
AUTO_COMMANDS: dict[str, Value] = {
    "chiller.enable": True,
    "chiller.supply_sp_f": 28.0,
    "glycol.pump_run": True,
    "glycol.pump_speed_pct": 82.0,
    "boiler.enable": True,
    "boiler.pressure_sp_psig": 12.0,
    "aircomp.enable": True,
    "co2.main_valve": True,
    "ro.run": False,
    "wwn.caustic_pump": False,
    "wwn.acid_pump": False,
    "wwn.discharge_valve": False,
    "cip.supply_pump": False,
    "cip.return_pump": False,
    "cip.caustic_dose": False,
    "cip.acid_dose": False,
    "cip.steam_valve_pct": 0.0,
    "cip.wash_lamp": False,
}
#: What an unwritten command reads once the PLC has control.
PLC_DEFAULTS: dict[str, Value] = {
    k: (0.0 if isinstance(v, float) else False) for k, v in AUTO_COMMANDS.items()
}


class UtilitiesSettings(BaseModel):
    """Utilities sim settings (helics.json ``sim``)."""

    autopilot: Literal["auto", "on", "off"] = "auto"
    seed: int = 0


def chiller_cop(amb_f: float) -> float:
    """Heat the chiller takes from the glycol for each kWh, with the outdoor air at
    ``amb_f``."""
    cop = CHILLER_COP_95F + CHILLER_COP_PER_F * (95.0 - amb_f)
    return min(max(cop, 1.5), CHILLER_COP_MAX)


class Glycol(BaseModel):
    """Glycol reservoir and chiller."""

    mass_kg: float = 1800.0
    temp_c: float = -2.2
    return_c: float = 0.0
    #: The flow of the last two steps, kg/s, the older first: a new pressure comes back
    #: as the users' load two steps later.
    flows_kg_s: tuple[float, float] = (0.0, 0.0)
    stage1: bool = False
    stage2: bool = False
    failed: set[int] = set()
    chiller_kw: float = 0.0
    pump_psig: float = 0.0


class Boiler(BaseModel):
    """Electric steam boiler."""

    psig: float = 12.0
    power_kw: float = 0.0
    low_water: bool = False
    safety_lifts: int = 0
    safety_lifted: bool = False


class Air(BaseModel):
    """Air compressor and receiver."""

    psig: float = 110.0
    loaded: bool = False


class Co2(BaseModel):
    """Bulk CO2 tank."""

    kg: float = 1630.0
    capacity_kg: float = 2722.0
    supply_psig: float = 60.0
    valve_open: bool = False
    #: Seconds the shutoff relay has been healthy (for the autopilot's reset).
    relay_healthy_s: float = 0.0
    shutoffs: int = 0
    relay_was_ok: bool = False
    #: The autopilot's latch: set when a healthy relay drops, cleared once it
    #: has been healthy again for CO2_AUTO_RESET_S (a power-up is no trip).
    latched: bool = False


class ChargeRecord(BaseModel):
    """One refrigerant top-off: the record 40 CFR 84 Subpart C asks for."""

    time: str
    added_lb: float
    full_charge_lb: float
    days_since_last: float
    leak_rate_pct_yr: float
    exceeds_trigger: bool


class Refrigerant(BaseModel):
    """The chiller's refrigerant charge, a leak, and the room's concentration."""

    charge_lb: float = REFRIG_NAMEPLATE_LB
    leak_lb_day: float = 0.0
    room_ppm: float = 0.0
    last_service_t: float = 0.0
    records: list[ChargeRecord] = Field(default_factory=list)


class PhSample(BaseModel):
    """One hourly pH sample of the neutralization tank (permit self-monitoring)."""

    time: str
    ph: float
    level_pct: float
    discharging: bool


class Wastewater(BaseModel):
    """Neutralization tank: volume and net base equivalents (mol), and the
    discharge record a pretreatment permit asks for."""

    liters: float = 2500.0
    capacity_l: float = 7570.0
    base_mol: float = 0.0
    discharged_l: float = 0.0
    #: The permit band the discharge valve is permitted in (DESIGN.md §6.3).
    permit_low: float = 6.0
    permit_high: float = 9.0
    #: The operator is emptying the tank (from WWN_DISCHARGE_HIGH to _LOW).
    emptying: bool = False
    #: What came in while the tank was full, and spilled to the floor drain.
    overflow_l: float = 0.0
    day: str = ""
    discharged_l_day: float = 0.0
    overflow_l_day: float = 0.0
    discharge_ph_min: float = 14.0
    discharge_ph_max: float = 0.0
    #: Seconds that a discharge was due while the pH was out of band, and how many
    #: times that began: today (an inhibit that spans midnight counts on both days) and
    #: since the start. Due means that the valve is commanded open, or that the level
    #: calls for it: the controllers drop their command while the pH is out of band. A
    #: discharge that the pH cut short stays due down to the level where it would end.
    discharge_due: bool = False
    inhibited_s: float = 0.0
    inhibit_events: int = 0
    inhibit_events_total: int = 0
    inhibited: bool = False
    samples: list[PhSample] = Field(default_factory=list)


class CipRecord(BaseModel):
    """One wash of a circuit: the verification record of DESIGN.md §5.3."""

    circuit: str
    started: str
    #: When the pumps last ran; empty while the wash is on.
    ended: str = ""
    #: From the start to the end: ``flow_proven_s`` and ``paused_s``.
    duration_s: float = 0.0
    #: plc-utilities ran it (the skid's lamp was on), so its six steps are due.
    sequence: bool = False
    chemical: Literal["caustic", "acid", "none"] = "none"
    max_supply_f: float = 0.0
    max_return_ms: float = 0.0
    flow_proven_s: float = 0.0
    #: Holds and transfers that stopped the pumps, and how long they stood.
    pauses: int = 0
    paused_s: float = 0.0
    #: Seconds of real contact (see CIP_MIN_CONTACT_S) with the caustic, or with the
    #: acid of a wash that had none.
    contact_s: float = 0.0
    #: Doses from the acid tank since the caustic: the acid, then the sanitizer.
    acid_doses: int = 0
    #: The return's conductivity when the last of them began, and its contact time.
    rinsed_to_ms: float = 0.0
    last_dose_s: float = 0.0
    verified: bool = False

    @property
    def sanitized(self) -> bool:
        """The wash went on after its caustic to a rinsed and sanitized vessel."""
        return (
            self.acid_doses >= 2
            and self.rinsed_to_ms < CIP_RINSED_MS
            and self.last_dose_s >= CIP_MIN_SANITIZE_S
        )

    def judge(self) -> bool:
        """Whether the wash is verified. An acid wash alone is one that somebody ran by
        hand: the PLC's always has its caustic, so one without it has failed."""
        contact = self.contact_s >= CIP_MIN_CONTACT_S
        if self.sequence or self.chemical == "caustic":
            return self.chemical == "caustic" and contact and self.sanitized
        return self.chemical == "acid" and contact


class Cip(BaseModel):
    """CIP skid."""

    supply_c: float = CIP_ROOM_C
    supply_ms: float = CIP_WATER_MS
    return_ms: float = CIP_WATER_MS
    chem: int = 0  # +1 caustic, -1 acid: the chemical last dosed
    acid_on: bool = False  # the acid tank was dosed when the pumps last ran
    caustic_pct: float = 80.0
    acid_pct: float = 80.0
    return_lpm: float = 0.0
    routes: dict[str, bool] = {}
    run: CipRecord | None = None
    idle_s: float = 0.0  # how long the pumps of the run have stood
    unlit_s: float = 0.0  # how long they have run on without the lamp
    records: list[CipRecord] = Field(default_factory=list)
    #: Washes since the start; ``records`` keeps only the last ones.
    verified_total: int = 0
    unverified_total: int = 0


def ph_of(base_molar: float, buffer_molar: float = 0.004) -> float:
    """pH of a buffered water with ``base_molar`` net base (negative: acid).

    A titration-shaped curve: 7 at neutral, flattened by the buffer, and
    approaching pH 12.5 (0.03 M NaOH) or 1.5 for strong excess.
    """
    return 7.0 + 5.5 * math.tanh(base_molar / (buffer_molar + 0.03 * abs(base_molar)))


class UtilitiesFederate(Federate):
    """The utilities federate."""

    name: ClassVar[str] = "utilities"
    settings: UtilitiesSettings
    auto: dict[str, Value]
    gly: Glycol
    blr: Boiler
    air: Air
    co2: Co2
    wwn: Wastewater
    cip: Cip
    ref: Refrigerant
    ro_running: bool
    #: RO permeate in the storage tank, L.
    ro_l: float

    def __init__(self, cfg: FederateConfig, clock: SimClock | None = None) -> None:
        super().__init__(cfg, clock)
        self.settings = UtilitiesSettings.model_validate(cfg.sim)
        self.auto = dict(AUTO_COMMANDS)
        self.gly = Glycol()
        self.blr = Boiler()
        self.air = Air()
        self.co2 = Co2()
        self.wwn = Wastewater()
        self.cip = Cip(routes=dict.fromkeys(CIP_ROUTES, False))
        self.ref = Refrigerant()
        self.ro_running = False
        self.ro_l = 0.9 * RO_TANK_L

    @property
    def autopilot(self) -> bool:
        """True while the built-in operator drives the commands."""
        mode = self.settings.autopilot
        return mode == "on" or (mode == "auto" and not self.plc_driving)

    def cmd(self, tag: str) -> Value:
        """The command in force."""
        if self.autopilot:
            return self.auto[tag]
        return self.commands.get(tag, PLC_DEFAULTS[tag])

    def on(self, tag: str) -> bool:
        """A binary command."""
        return bool(self.cmd(tag))

    def num(self, tag: str) -> float:
        """A numeric command."""
        return float(self.cmd(tag))

    def bus(self, name: str) -> bool:
        """Whether a power bus is energized."""
        return self.input(f"power/bus.{name}.energized", 1.0) >= 0.5

    def on_event(self, event: ScenarioEvent) -> None:
        """``chiller-fault`` fails or clears a compressor stage; ``cip-panel``
        sets the swing panel (``circuit``: bh, fv101, ..., or none);
        ``refrigerant-leak`` leaks the chiller's charge (``action: leak``,
        ``rate`` low, medium, high, or lb/day), stops it (``repair``), or tops
        it off and writes the charge record (``recharge``)."""
        super().on_event(event)
        if event.type == "chiller-fault":
            stage = int(event.params.get("compressor", 1))  # 1 or 2 (simctl checks)
            if event.params.get("action", "fail") == "clear":
                self.gly.failed.discard(stage)
            else:
                self.gly.failed.add(stage)
        elif event.type == "cip-panel":
            circuit = str(event.params.get("circuit", "none")).lower().replace("-", "")
            for route in CIP_ROUTES:
                self.cip.routes[route] = route == f"route_{circuit}"
        elif event.type == "low-water":
            self.blr.low_water = event.params.get("action", "trip") == "trip"
        elif event.type == "refrigerant-leak":
            action = event.params.get("action", "leak")
            if action == "repair":
                self.ref.leak_lb_day = 0.0
            elif action == "recharge":
                self._recharge()
            else:
                rate = event.params.get("rate", "medium")
                lb = REFRIG_LEAK_RATES.get(str(rate))
                self.ref.leak_lb_day = float(rate) if lb is None else lb

    def _recharge(self) -> None:
        """Top the charge off to nameplate and record the leak rate
        (annualizing method: added / full charge x 365 / days since the last
        top-off or service, 40 CFR 84 Subpart C)."""
        r = self.ref
        added = REFRIG_NAMEPLATE_LB - r.charge_lb
        days = max((self.t - r.last_service_t) / 86400.0, 1.0 / 24.0)
        rate = added / REFRIG_NAMEPLATE_LB * min(365.0 / days, 365.0) * 100.0
        r.records.append(
            ChargeRecord(
                time=self.now.isoformat(),
                added_lb=round(added, 2),
                full_charge_lb=REFRIG_NAMEPLATE_LB,
                days_since_last=round(days, 3),
                leak_rate_pct_yr=round(rate, 1),
                exceeds_trigger=rate > REFRIG_LEAK_TRIGGER_PCT,
            )
        )
        del r.records[:-20]
        r.charge_lb = REFRIG_NAMEPLATE_LB
        r.last_service_t = self.t

    @property
    def co2_relay_ok(self) -> bool:
        """The bas-vent CO2 supply shutoff relay (DESIGN.md §6.7): healthy only
        while the building federate reports it energized; open until it does."""
        return self.input("building/vent.co2_shutoff_ok", 0.0) >= 0.5

    @property
    def charge_fraction(self) -> float:
        """Refrigerant charge as a fraction of nameplate."""
        return self.ref.charge_lb / REFRIG_NAMEPLATE_LB

    @property
    def low_charge_trip(self) -> bool:
        """The OEM controller's low-suction trip below 60 % charge."""
        return self.charge_fraction < 0.6

    # -- dynamics ----------------------------------------------------------------------

    def advance(self, wall_dt_s: float) -> None:
        """Advance every utility ``wall_dt_s`` seconds."""
        dt = wall_dt_s
        amb_f = self.input("weather/ambient.temp_f", 75.0)
        if self.autopilot:
            self._operator()
        self._refrigerant(dt)
        self._glycol(dt, amb_f)
        self._steam(dt)
        self._air(dt)
        self._co2(dt)
        self._ro(dt)
        self._cip(dt)
        self._wastewater(dt)

    def _operator(self) -> None:
        """Built-in wastewater neutralization and RO make-up (the rest holds its
        defaults)."""
        w = self.wwn
        ph = ph_of(w.base_mol / max(w.liters, 1.0))
        a = self.auto
        a["wwn.caustic_pump"] = ph < 6.5
        a["wwn.acid_pump"] = ph > 7.5
        level = w.liters / w.capacity_l
        w.emptying = w.permit_low <= ph <= w.permit_high and (
            level > WWN_DISCHARGE_HIGH or (w.emptying and level > WWN_DISCHARGE_LOW)
        )
        a["wwn.discharge_valve"] = w.emptying
        a["ro.run"] = self.ro_pct < RO_START_PCT or (
            bool(a["ro.run"]) and self.ro_pct < RO_STOP_PCT
        )
        # The CO2 supply shutoff latches: the operator reopens the valve only
        # once the relay has been healthy for CO2_AUTO_RESET_S (DESIGN.md §6.7).
        a["co2.main_valve"] = not self.co2.latched

    def _refrigerant(self, dt: float) -> None:
        """Leak the charge into the chiller's room; the detector reads the
        well-mixed concentration there."""
        r = self.ref
        lb = min(r.leak_lb_day / 86400.0 * dt, r.charge_lb)
        r.charge_lb -= lb
        gps = lb * G_PER_LB / dt if dt > 0 else 0.0
        g = gps / 1000.0 / REFRIG_RHO_SITE
        r.room_ppm += (g * 1e6 - REFRIG_ROOM_M3S * r.room_ppm) / REFRIG_ROOM_M3 * dt
        r.room_ppm = max(r.room_ppm, 0.0)

    def _glycol(self, dt: float, amb_f: float) -> None:
        g = self.gly
        sp = self.num("chiller.supply_sp_f")
        t_f = g.temp_c * 1.8 + 32
        powered = self.bus("ep1")
        enabled = self.on("chiller.enable") and powered and not self.low_charge_trip
        g.stage1 = (
            enabled
            and 1 not in g.failed
            and (t_f > sp + 1.0 or (g.stage1 and t_f > sp - 0.5))
        )
        g.stage2 = (
            enabled
            and 2 not in g.failed
            and (t_f > sp + 3.0 or (g.stage2 and t_f > sp + 1.0))
        )
        cap_kw = (
            26.5
            * max(1.0 - 0.008 * (amb_f - 95.0), 0.5)
            * min(self.charge_fraction / 0.85, 1.0)
        )
        q_chill = cap_kw * (int(g.stage1) + int(g.stage2))
        g.chiller_kw = q_chill / chiller_cop(amb_f)
        running = self.on("glycol.pump_run") and powered
        speed = self.num("glycol.pump_speed_pct") / 100.0 if running else 0.0
        g.pump_psig = 45.0 * speed**2
        room_c = (self.input("building/cellar.temp_f", 68.0) - 32.0) / 1.8
        q_in = (
            self.input("cellar/glycol.load_kw", 5.0)
            + self.input("brewhouse/glycol.load_kw", 0.0)
            + GLYCOL_PUMP_KW * speed**3
            + GLYCOL_GAIN_KW_PER_K * (room_c - g.temp_c)
        )
        g.temp_c += (q_in - q_chill) * 1e3 / (g.mass_kg * GLYCOL_CP) * dt
        # The load is divided by the flow it was computed with. With no flow the glycol
        # stands in the return line, and the reading stays.
        flow_kg_s, last_kg_s = g.flows_kg_s
        if flow_kg_s > 0:
            g.return_c = g.temp_c + q_in * 1e3 / (max(flow_kg_s, 0.1) * GLYCOL_CP)
        g.flows_kg_s = (last_kg_s, 3.0 * speed)

    def _steam(self, dt: float) -> None:
        b = self.blr
        demand = (
            self.input("brewhouse/steam.demand_kw", 0.0)
            + self.num("cip.steam_valve_pct") / 100 * 60.0
        )
        firing = self.on("boiler.enable") and self.bus("boiler") and not b.low_water
        sp = self.num("boiler.pressure_sp_psig")
        q = min(max(200.0 * (sp + 1.0 - b.psig) / 2.0, 0.0), 200.0) if firing else 0.0
        b.power_kw = q / 0.98
        b.psig = max(b.psig + (q - demand - 2.0) / 400.0 * dt, 0.0)
        # The safety valve, set at the 15 psig MAWP, caps the header.
        lifted = b.psig > BOILER_MAWP_PSIG
        if lifted:
            b.psig = BOILER_MAWP_PSIG
            if not b.safety_lifted:
                b.safety_lifts += 1
        b.safety_lifted = lifted

    def _air(self, dt: float) -> None:
        a = self.air
        enabled = self.on("aircomp.enable") and self.bus("msb")
        a.loaded = enabled and (a.psig < 100.0 or (a.loaded and a.psig < 120.0))
        supply = 60.0 if a.loaded else 0.0
        demand = self.input("packaging/air.demand_scfm", 10.0) + 5.0
        a.psig = min(max(a.psig + (supply - demand) / 60.0 * 0.5 * dt, 0.0), 125.0)

    def _co2(self, dt: float) -> None:
        c = self.co2
        slpm = self.input("cellar/co2.draw_slpm", 0.0) + self.input(
            "packaging/co2.draw_slpm", 0.0
        )
        leak = max(self.input("building/co2.leak_slpm", 0.0), 0.0)
        relay = self.co2_relay_ok
        c.relay_healthy_s = c.relay_healthy_s + dt if relay else 0.0
        if c.relay_was_ok and not relay:
            c.shutoffs += 1
            c.latched = True
        elif c.latched and c.relay_healthy_s >= CO2_AUTO_RESET_S:
            c.latched = False
        c.relay_was_ok = relay
        # Fail closed: EP-1 powers the solenoid through the relay contact.
        c.valve_open = self.on("co2.main_valve") and relay and self.bus("ep1")
        if c.valve_open and c.kg > 0.01 * c.capacity_kg:
            # A leak on the piping flows with the header pressure that it lowers.
            c.supply_psig = max(60.0 - 0.02 * slpm, 0.0) / (1.0 + 0.02 * leak / 60.0)
            slpm += leak * c.supply_psig / 60.0
            c.kg = max(c.kg - slpm / 60.0 * CO2_KG_PER_SL * dt, 0.0)
        else:
            c.supply_psig = max(c.supply_psig - 2.0 * dt, 0.0)

    def _ro(self, dt: float) -> None:
        """The skid fills the permeate tank, and the cold liquor tank draws on it. A
        full tank stops the skid by its own float, whatever the command."""
        self.ro_running = self.on("ro.run") and self.bus("msb") and self.ro_l < RO_TANK_L
        net = (RO_GPM if self.ro_running else 0.0) - self.input("brewhouse/ro.draw_gpm", 0.0)
        self.ro_l = min(max(self.ro_l + net * LPM_PER_GPM / 60.0 * dt, 0.0), RO_TANK_L)

    @property
    def ro_pct(self) -> float:
        """Level of the permeate tank, %."""
        return 100.0 * self.ro_l / RO_TANK_L

    @property
    def ro_supply_gpm(self) -> float:
        """What the brewhouse can draw: from the tank, or what the skid makes."""
        if self.ro_l > RO_TANK_MIN_L:
            return RO_SUPPLY_GPM
        return RO_GPM if self.ro_running else 0.0

    def _cip(self, dt: float) -> None:
        c = self.cip
        if self.on("cip.caustic_dose"):
            c.chem, target = 1, 80.0
            c.caustic_pct = max(c.caustic_pct - 0.0005 * dt, 0.0)
        elif self.on("cip.acid_dose"):
            c.chem, target = -1, 20.0
            c.acid_pct = max(c.acid_pct - 0.0005 * dt, 0.0)
        else:
            target = CIP_WATER_MS
        c.supply_ms += (target - c.supply_ms) * min(dt / 90.0, 1.0)
        c.return_ms += (c.supply_ms - c.return_ms) * min(dt / 60.0, 1.0)
        route = next((r for r, on in c.routes.items() if on), None)
        flowing = (
            self.on("cip.supply_pump")
            and self.on("cip.return_pump")
            and route is not None
            and self.bus("mcc1")
        )
        c.return_lpm = 40.0 * LPM_PER_GPM if flowing else 0.0
        q = (
            self.num("cip.steam_valve_pct")
            / 100
            * 60e3
            * min(self.blr.psig / 12.0, 1.0)
        )
        loss = (300.0 + (270.0 if flowing else 0.0)) * (c.supply_c - CIP_ROOM_C)
        c.supply_c += (q - loss) / (400.0 * WATER_CP) * dt
        # The pumps draw from a tank: the caustic is hot while steam holds it (with
        # the valve shut it only recirculates), the water and the acid are not.
        if flowing and (q > 0 or not self.on("cip.caustic_dose")):
            tank_c = CIP_CAUSTIC_TANK_C if self.on("cip.caustic_dose") else CIP_ROOM_C
            c.supply_c += (tank_c - c.supply_c) * min(dt / CIP_SUPPLY_TAU_S, 1.0)
        self._cip_record(dt, route, flowing)

    def _cip_record(self, dt: float, route: str | None, flowing: bool) -> None:
        """One record for each wash (DESIGN.md §5.3). A wash of plc-utilities lasts while
        the skid's lamp is on, so a hold or a pause for a transfer is a part of it, and
        what it has proven is added up over them. One that somebody runs at the pumps by
        hand has no lamp: it ends when they have stood for an hour, or when caustic comes
        after its acid, which is the next wash. A swing panel on another circuit ends both."""
        c = self.cip
        washing = self.on("cip.wash_lamp")
        caustic = self.on("cip.caustic_dose")
        circuit = (route or "").removeprefix("route_")
        r = c.run
        if r is not None:
            if washing and r.duration_s + c.idle_s <= CIP_SETTLE_S:
                r.sequence = True
            c.unlit_s = c.unlit_s + dt if r.sequence and not washing else 0.0
            over = (
                (washing and not r.sequence)
                or (c.unlit_s > 0 and (not flowing or c.unlit_s > CIP_SETTLE_S))
                or (flowing and r.circuit not in ("", circuit))
                or (flowing and caustic and r.acid_doses > 0)
            )
            if over or (c.idle_s >= CIP_IDLE_S and not r.ended):
                self._cip_close(r, finished=over or not washing)
            # A wash that is still held after its hour has been judged. What it does later
            # goes into the same record, and changes nothing.
            if over or (r.ended and not washing):
                r = c.run = None
        if r is None:
            if not flowing and not washing:
                return
            r = c.run = CipRecord(circuit=circuit, started=self.now.isoformat(), sequence=washing)
            c.acid_on, c.idle_s, c.unlit_s = False, 0.0, 0.0
        if not flowing:
            c.idle_s += dt
            return
        r.circuit = circuit
        if c.idle_s:
            r.pauses += r.flow_proven_s > 0
            r.paused_s += c.idle_s
            c.idle_s = 0.0
        r.flow_proven_s += dt
        r.duration_s = r.flow_proven_s + r.paused_s
        supply_f = c.supply_c * 1.8 + 32
        r.max_supply_f = max(r.max_supply_f, supply_f)
        r.max_return_ms = max(r.max_return_ms, c.return_ms)
        # The PLC starts the step of a held wash over, so a dose that a hold cut off
        # goes on as the same dose.
        acid_on, c.acid_on = c.acid_on, self.on("cip.acid_dose")
        if caustic:
            r.chemical = "caustic"
        elif c.acid_on:
            if r.chemical == "none":
                r.chemical = "acid"
            if not acid_on:
                r.acid_doses += 1
                r.rinsed_to_ms, r.last_dose_s = c.return_ms, 0.0
        acid_contact = c.chem < 0 and c.return_ms >= CIP_MIN_ACID_MS
        if acid_contact and c.acid_on:
            r.last_dose_s += dt
        if r.chemical == "acid":
            r.contact_s += dt if acid_contact else 0.0
        elif c.chem > 0 and c.return_ms >= CIP_MIN_RETURN_MS and supply_f >= CIP_MIN_CAUSTIC_F:
            r.contact_s += dt

    def _cip_close(self, r: CipRecord, *, finished: bool) -> None:
        """Judge a wash, count it, and put it on record, once. It ended when its pumps
        did. One that the PLC still holds after its hour is not finished, and so not
        verified, whatever it had until then."""
        c = self.cip
        judged, r.ended = bool(r.ended), self.clock.at(self.t - c.idle_s).isoformat()
        if judged:
            return
        r.verified = finished and r.judge()
        if r.verified:
            c.verified_total += 1
        else:
            c.unverified_total += 1
        c.records.append(r)
        del c.records[:-CIP_RECORDS]

    def _wastewater(self, dt: float) -> None:
        w = self.wwn
        c = self.cip
        day = self.now.date().isoformat()
        if day != w.day:
            w.day = day
            w.discharged_l_day = w.overflow_l_day = w.inhibited_s = 0.0
            w.inhibit_events = int(w.inhibited)
            w.discharge_ph_min, w.discharge_ph_max = 14.0, 0.0
        drain_lpm = self.input("brewhouse/drain.gpm", 0.0) * LPM_PER_GPM
        drain_mol = drain_lpm * -0.0005  # brewhouse rinse and trub: slightly acid
        if c.return_lpm > 0 and c.return_ms < 5.0:  # rinse water returns to drain
            drain_lpm += c.return_lpm
            residual_ms = max(c.return_ms - CIP_WATER_MS, 0.0)
            drain_mol += c.return_lpm * c.chem * residual_ms / MS_PER_MOLAR
        w.liters += drain_lpm / 60.0 * dt
        w.base_mol += drain_mol / 60.0 * dt
        powered = self.bus("msb")
        if self.on("wwn.caustic_pump") and powered:
            w.base_mol += 0.5 * dt  # 25 % NaOH at about 63 mL/s (1 gal/min)
        if self.on("wwn.acid_pump") and powered:
            w.base_mol -= 0.5 * dt
        ph = ph_of(w.base_mol / max(w.liters, 1.0))
        commanded = self.on("wwn.discharge_valve")
        permitted = w.permit_low <= ph <= w.permit_high
        discharging = commanded and permitted and powered and w.liters > 0
        if discharging:
            out = min(30.0 * LPM_PER_GPM / 60.0 * dt, w.liters)
            w.base_mol -= w.base_mol * out / max(w.liters, 1.0)
            w.liters -= out
            w.discharged_l += out
            w.discharged_l_day += out
            w.discharge_ph_min = min(w.discharge_ph_min, ph)
            w.discharge_ph_max = max(w.discharge_ph_max, ph)
        level = w.liters / w.capacity_l
        held = w.discharge_due and not permitted and level > WWN_DISCHARGE_LOW
        w.discharge_due = commanded or level > WWN_DISCHARGE_HIGH or held
        inhibited = w.discharge_due and not permitted
        if inhibited:
            w.inhibited_s += dt
            if not w.inhibited:
                w.inhibit_events += 1
                w.inhibit_events_total += 1
        w.inhibited = inhibited
        # A full tank spills, and what spills takes its acid or caustic with it.
        spill = max(w.liters - w.capacity_l, 0.0)
        if spill:
            w.base_mol -= w.base_mol * spill / w.liters
            w.liters = w.capacity_l
            w.overflow_l += spill
            w.overflow_l_day += spill
        if int(self.t) % 3600 == 0:
            w.samples.append(
                PhSample(
                    time=self.now.isoformat(),
                    ph=round(ph, 2),
                    level_pct=round(100.0 * w.liters / w.capacity_l, 1),
                    discharging=discharging,
                )
            )
            del w.samples[:-WWN_SAMPLES]

    # -- publications ------------------------------------------------------------------

    @property
    def ph(self) -> float:
        """Neutralization tank pH."""
        return ph_of(self.wwn.base_mol / max(self.wwn.liters, 1.0))

    def point_value(self, pub: Publication) -> Value:
        """A rio-utilities or glycol-chiller point."""
        tag = f"{pub.device}.{pub.point}"
        if tag in AUTO_COMMANDS:
            return self.cmd(tag)
        g, b, a, c, w, k = self.gly, self.blr, self.air, self.co2, self.wwn, self.cip
        if pub.device == "cippanel":
            return k.routes.get(pub.point or "", False)
        if pub.device_type == "gas-relay":
            return self.co2_relay_ok
        values: dict[str, Value] = {
            "chiller.supply_f": g.temp_c * 1.8 + 32,
            "chiller.return_f": g.return_c * 1.8 + 32,
            "chiller.power_kw": g.chiller_kw,
            "chiller.stage1_on": g.stage1,
            "chiller.stage2_on": g.stage2,
            "chiller.fault": bool(g.failed) or self.low_charge_trip,
            "chiller.refrig_ppm": min(self.ref.room_ppm, REFRIG_DETECTOR_MAX_PPM),
            "glycol.reservoir_pct": 85.0,
            "glycol.pump_psig": g.pump_psig,
            "glycol.pump_running": g.pump_psig > 1.0,
            "boiler.pressure_psig": b.psig,
            "boiler.power_kw": b.power_kw,
            "boiler.running": b.power_kw > 1.0,
            "boiler.low_water": b.low_water,
            "aircomp.header_psig": a.psig,
            "aircomp.running": a.loaded,
            "aircomp.dryer_fault": False,
            "co2.tank_psig": 300.0 if c.kg > 0 else 0.0,
            "co2.tank_level_pct": 100.0 * c.kg / c.capacity_kg,
            "co2.supply_psig": c.supply_psig,
            "co2.valve_open": c.valve_open,
            "ro.permeate_gpm": RO_GPM if self.ro_running else 0.0,
            "ro.conductivity_us": 12.0 if self.ro_running else 0.0,
            "ro.running": self.ro_running,
            "permeate.level_pct": self.ro_pct,
            "wwn.level_pct": 100.0 * w.liters / w.capacity_l,
            "wwn.ph": self.ph,
            "wwn.high_level": w.liters > 0.9 * w.capacity_l,
            "cip.supply_f": k.supply_c * 1.8 + 32,
            "cip.return_cond_ms": k.return_ms,
            "cip.return_gpm": k.return_lpm / LPM_PER_GPM,
            "cip.caustic_level_pct": k.caustic_pct,
            "cip.acid_level_pct": k.acid_pct,
            "cip.return_flow": k.return_lpm > 5.0,
        }
        if tag not in values:
            raise KeyError(f"no model value for {pub.key}")
        value = values[tag]
        return value if isinstance(value, bool) else max(float(value), 0.0)

    def output_value(self, name: str) -> Value:
        """Outputs to the cellar, brewhouse, packaging, and power."""
        match name:
            case "glycol.supply_f":
                return self.gly.temp_c * 1.8 + 32
            case "steam.psig":
                return self.blr.psig
            case "air.psig":
                return self.air.psig
            case "ro.supply_gpm":
                return self.ro_supply_gpm
            case "co2.supply_psig":
                return self.co2.supply_psig
            case "load.boiler.kw":
                return self.blr.power_kw
            case "load.chiller.kw":
                if not self.bus("ep1"):
                    return 0.0
                speed = (
                    self.num("glycol.pump_speed_pct") / 100
                    if self.on("glycol.pump_run")
                    else 0.0
                )
                return self.gly.chiller_kw + GLYCOL_PUMP_KW * speed**3
            case "load.air.kw":
                if not (self.on("aircomp.enable") and self.bus("msb")):
                    return 0.0
                return 12.0 if self.air.loaded else 3.5
            case "load.ro.kw":
                if not self.bus("msb"):
                    return 0.0
                return 4.0 if self.ro_running else 0.3
            case "load.cip.kw":
                if not self.bus("mcc1"):
                    return 0.0
                pumps = self.on("cip.supply_pump") + self.on("cip.return_pump")
                return CIP_PUMP_KW * pumps
            # Compliance counters for the KPI API (DESIGN.md §18A): run totals.
            case "wastewater.inhibit_events":
                return float(self.wwn.inhibit_events_total)
            case "cip.verified":
                return float(self.cip.verified_total)
            case "cip.unverified":
                return float(self.cip.unverified_total)
        raise KeyError(f"no output {name}")

    def truth(self) -> dict[str, Any]:
        """Published values plus faults, inventories, and the compliance records
        (the wastewater discharge log and the CIP verification records)."""
        doc = super().truth()
        w = self.wwn
        doc["utilities"] = {
            "chiller_failed_stages": sorted(self.gly.failed),
            "co2_kg": self.co2.kg,
            "boiler_safety_lifts": self.blr.safety_lifts,
            "wastewater_discharged_l": w.discharged_l,
            "wastewater_overflow_l": w.overflow_l,
            "autopilot": self.autopilot,
        }
        discharged = w.discharged_l_day > 0
        doc["wastewater"] = {
            "permit_band": [w.permit_low, w.permit_high],
            "day": w.day,
            "ph": round(self.ph, 2),
            "discharged_l_day": round(w.discharged_l_day, 1),
            "overflow_l_day": round(w.overflow_l_day, 1),
            "discharge_ph_min": round(w.discharge_ph_min, 2) if discharged else None,
            "discharge_ph_max": round(w.discharge_ph_max, 2) if discharged else None,
            "inhibited_s": round(w.inhibited_s, 1),
            "inhibit_events": w.inhibit_events,
            "samples": [s.model_dump() for s in w.samples[-24:]],
        }
        doc["co2_supply"] = {
            "shutoff_relay_ok": self.co2_relay_ok,
            "valve_open": self.co2.valve_open,
            "shutoffs": self.co2.shutoffs,
            "autopilot_latched": self.co2.latched,
        }
        r = self.ref
        doc["refrigerant"] = {
            "refrigerant": REFRIGERANT,
            "full_charge_lb": REFRIG_NAMEPLATE_LB,
            "charge_lb": round(r.charge_lb, 2),
            "leak_lb_day": r.leak_lb_day,
            "room_ppm": round(r.room_ppm, 1),
            "leak_rate_trigger_pct_yr": REFRIG_LEAK_TRIGGER_PCT,
            "records": [x.model_dump() for x in r.records[-10:]],
        }
        doc["cip"] = {
            "active": self.cip.run.model_dump() if self.cip.run else None,
            "records": [r.model_dump() for r in self.cip.records[-10:]],
        }
        return doc

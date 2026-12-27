"""plc-brewhouse's mash-in, mash step, deviation alarm, and knockout, in the program itself.

``plc/plc-brewhouse/plc-brewhouse.st`` is compiled by strucpp and g++
(``st_engine.py``) and scanned here with the mash tun's temperature set by
hand. The tests skip where the toolchain is not installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import st_engine

from cherrymountain_sim.brewhouse import BrewhouseFederate
from cherrymountain_sim.federate import HelicsConfig
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.plcloop import PlcLink

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full"

SCAN_NS: int = 100_000_000  # the task interval: 100 ms
MASH_STEP: int = 4
START: int = 1
RUNNING: int = 1
RAMP_MIN: int = 15   # MASH_RAMP_ALLOW
DELAY_MIN: int = 10  # the alarm's on-delay (alarms.json)


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    return st_engine.CompiledPlc.build("plc-brewhouse", "full", tmp_path_factory.mktemp("plc-brewhouse"))


class Bench:
    """A cold-started plc-brewhouse in a mash step, with the mash at ``below``
    degF under the step's setpoint."""

    def __init__(self, template: st_engine.CompiledPlc, below: float) -> None:
        self.plc = template.fresh()
        self.ns = 0
        self.scan(3)
        self.sp: int = self.plc.get("BH_MLT_TT01_SP")  # degF x 10
        self.mash(below)
        self.scan(2, BH_BATCH_XC01_PHASE=MASH_STEP)
        self.scan(2, BH_BATCH_XC01_CMD=START)
        assert self.plc.get("BH_BATCH_XS01_STATE") == RUNNING

    def scan(self, scans: int = 1, **inputs: int) -> None:
        for name, value in inputs.items():
            self.plc.set(name, value)
        for _ in range(scans):
            self.plc.scan(self.ns)
            self.ns += SCAN_NS

    def minutes(self, m: float) -> None:
        self.scan(round(m * 600))

    def mash(self, below: float) -> None:
        self.plc.set("BH_MLT_TT01_PV", self.sp - round(below * 10))

    @property
    def alarm(self) -> int:
        return self.plc.get("BH_MLT_TT01_ALM_DEVIATION")

    @property
    def enabled(self) -> int:
        return self.plc.get("BH_MLT_XS01_ACTIVE")

    @property
    def rest_ms(self) -> int:
        return self.plc.get("STEP_MS")


def test_a_mash_that_stays_cold_alarms(template: st_engine.CompiledPlc) -> None:
    """A mash more than 2 degF under its setpoint used to keep the alarm
    suppressed for good: a mash tun that lost its steam waited in silence."""
    b = Bench(template, below=5.0)
    assert b.plc.get("BH_MLT_TV01_OUT") > 0  # the jacket is asked for steam
    b.minutes(RAMP_MIN - 1)
    assert (b.enabled, b.alarm) == (0, 0)  # still within the time a ramp may take
    b.minutes(2)
    assert (b.enabled, b.alarm) == (1, 0)  # enabled; the on-delay runs
    b.minutes(DELAY_MIN - 2)
    assert b.alarm == 0
    b.minutes(2)
    assert b.alarm == 1
    assert b.rest_ms == 0  # and the rest has not counted a second of it
    # steam is back: the mash reaches its temperature, the alarm clears, the rest counts
    b.mash(0.0)
    b.minutes(1)
    assert b.alarm == 0 and b.rest_ms > 0


def test_a_mash_that_ramps_in_time_does_not_alarm(template: st_engine.CompiledPlc) -> None:
    b = Bench(template, below=16.0)  # a mash-out step: 152 to 168 degF
    for minute in range(14):
        b.mash(16.0 - minute * 1.1)
        b.minutes(1)
        assert b.alarm == 0
    b.mash(0.5)
    b.minutes(RAMP_MIN + DELAY_MIN)
    assert (b.enabled, b.alarm) == (1, 0)
    assert b.rest_ms > 0


def test_a_mash_at_temperature_alarms_when_it_runs_hot_or_cold(template: st_engine.CompiledPlc) -> None:
    """What worked before still does: at temperature the alarm is enabled at once."""
    b = Bench(template, below=0.0)
    b.minutes(1)
    assert (b.enabled, b.alarm) == (1, 0)
    b.mash(-3.0)  # 3 degF over
    b.minutes(DELAY_MIN + 1)
    assert b.alarm == 1
    b.mash(0.0)
    b.minutes(1)
    assert b.alarm == 0


def test_the_ramp_allowance_starts_over_with_each_step(template: st_engine.CompiledPlc) -> None:
    """The second mash step (the mash-out) is a new phase start: it gets its own
    fifteen minutes."""
    b = Bench(template, below=0.0)
    b.minutes(RAMP_MIN + 1)
    b.scan(2, BH_BATCH_XC01_CMD=4)  # abort the step
    b.scan(2, BH_BATCH_XC01_CMD=5)  # reset to Idle
    assert b.plc.get("BH_BATCH_XS01_STATE") == 0
    b.mash(10.0)
    b.scan(2, BH_BATCH_XC01_PHASE=MASH_STEP)
    b.scan(2, BH_BATCH_XC01_CMD=START)
    assert b.plc.get("BH_BATCH_XS01_STATE") == RUNNING
    b.minutes(RAMP_MIN - 1)
    assert (b.enabled, b.alarm) == (0, 0)


class Cold:
    """A cold-started plc-brewhouse, idle."""

    def __init__(self, template: st_engine.CompiledPlc) -> None:
        self.plc = template.fresh()
        self.ns = 0
        self.scan(3)

    def scan(self, scans: int = 1, **inputs: int) -> None:
        for name, value in inputs.items():
            self.plc.set(name, value)
        for _ in range(scans):
            self.plc.scan(self.ns)
            self.ns += SCAN_NS

    def start(self, phase: int, param: int = 0) -> None:
        self.scan(2, BH_BATCH_XC01_PHASE=phase, BH_BATCH_XC03_PARAM=param)
        self.scan(2, BH_BATCH_XC01_CMD=START)
        assert self.plc.get("BH_BATCH_XS01_STATE") == RUNNING

    def finish(self) -> None:
        self.scan(2, BH_BATCH_XC01_CMD=4)  # abort
        self.scan(2, BH_BATCH_XC01_CMD=5)  # reset
        assert self.plc.get("BH_BATCH_XS01_STATE") == 0

    def mash_in_ends_at(self, lo: int = 400, hi: int = 800) -> int:
        """The tun level (% x 10) at which a running mash-in completes."""
        for level in range(lo, hi):
            self.scan(1, BH_MLT_LT01_PV=level)
            if self.plc.get("BH_BATCH_XS01_STATE") == 5:
                return level
        raise AssertionError("the mash-in did not complete")


def test_the_grist_counts_only_while_the_mill_turns(template: st_engine.CompiledPlc) -> None:
    """The mill has no power in an outage: ten minutes of it in the milling used to
    end the phase on time with a third of the grain, and gave a 6 degP wort."""
    b = Cold(template)
    b.start(1, 100)  # 100 kg at 0.5 kg/s: 200 s
    b.scan(1000, BH_MILL_YS01_PV=1)
    b.scan(3000, BH_MILL_YS01_PV=0)
    assert b.plc.get("BH_BATCH_XS01_STATE") == RUNNING and b.plc.get("BH_MILL_HS01_CMD")
    b.scan(980, BH_MILL_YS01_PV=1)
    assert b.plc.get("BH_BATCH_XS01_STATE") == RUNNING
    b.scan(30)
    assert b.plc.get("BH_BATCH_XS01_STATE") == 5


@pytest.mark.parametrize("reading", [700, 300, 0])
def test_the_overfill_switch_stops_the_cold_liquor_fill(template: st_engine.CompiledPlc, reading: int) -> None:
    """The switch is there for the day that the level transmitter reads low. The program looked
    at it only from 60 % up, so a transmitter that failed at 0 let the CLT run over."""
    b = Cold(template)
    b.scan(2, BH_CLT_LT01_PV=300)
    b.scan(2, BH_CLT_LT01_PV=reading)
    assert b.plc.get("BH_CLT_XV01_CMD") == 1  # it fills to 90 % ...
    b.scan(20, BH_CLT_LSH01_PV=1)
    assert b.plc.get("BH_CLT_XV01_CMD") == 0  # ... or to the switch


MASH_IN: int = 3


def test_the_mash_in_takes_the_recipes_strike_liquor(template: st_engine.CompiledPlc) -> None:
    """The mash-in used to fill to 60 %: 140 L more liquor than the recipe's 1,310
    L, all of it at strike temperature, so the mash came out hot. The level is now
    the strike liquor plus what the grist takes up (0.7 L/kg) in the 3,000 L tun."""
    b = Cold(template)
    b.start(MASH_IN)  # the program's own recipe: 1,310 L on 503 kg
    assert b.plc.get("BH_MLT_XV01_CMD") == 1
    assert b.mash_in_ends_at() == 554  # (1310 + 0.7 x 503) / 3000 = 55.4 %
    b.scan(1)
    assert b.plc.get("BH_MLT_XV01_CMD") == 0
    b.finish()
    b.scan(2, BH_MLT_LT01_PV=0)
    b.start(MASH_IN, param=1500)  # the engine's parameter, in liters
    assert b.mash_in_ends_at() == 617
    b.finish()
    b.scan(2, BH_MLT_LT01_PV=0)
    b.start(1, param=400)  # a smaller grain bill was milled
    b.finish()
    b.start(MASH_IN, param=1040)
    assert b.mash_in_ends_at() == 440  # (1040 + 0.7 x 400) / 3000
    b.finish()
    b.scan(2, BH_MLT_LT01_PV=0)
    b.start(MASH_IN, param=60000)  # more than the tun holds: capped
    assert b.mash_in_ends_at(hi=901) <= 900


@pytest.mark.parametrize("phase", [MASH_IN, 9], ids=["mash in", "knockout"])
def test_the_hlt_takes_no_cold_liquor_while_hot_liquor_is_drawn(
    template: st_engine.CompiledPlc, phase: int
) -> None:
    """A refill that started while the strike liquor was drawn chilled the last
    of it by 15 degF. The knockout brings warm water, which ran over when the tank was
    full."""
    b = Cold(template)
    b.scan(5, BH_CLT_LT01_PV=800, BH_HLT_LT01_PV=500)  # the HLT is low: it fills
    assert b.plc.get("BH_HLT_XV01_CMD") == 1
    b.scan(2, BH_KTL_LT01_PV=500)  # wort in the kettle, or the knockout ends at once
    b.start(phase)
    assert b.plc.get("BH_HLT_XV01_CMD") == 0
    b.scan(50)
    assert b.plc.get("BH_HLT_XV01_CMD") == 0
    b.scan(50, BH_BATCH_XC01_CMD=2)  # held: the rest of the liquor is still to come
    assert b.plc.get("BH_BATCH_XS01_STATE") == 3
    assert b.plc.get("BH_HLT_XV01_CMD") == 0
    b.finish()
    b.scan(2)
    assert b.plc.get("BH_HLT_XV01_CMD") == 1  # and fills again when the phase is over
    for other in (1, 2, 4, 5):  # MILL, HLT_HEAT, MASH_STEP, VORLAUF
        b.start(other)
        assert b.plc.get("BH_HLT_XV01_CMD") == 1
        b.finish()


VORLAUF: int = 5
LAUTER: int = 6


@pytest.mark.parametrize("end", ["knockout", "restart", "abort", "next brew"])
def test_the_hlt_keeps_room_for_the_warm_water_of_the_knockout(
    template: st_engine.CompiledPlc, end: str
) -> None:
    """A refill during the sparge chilled the bed by 34 degF. One in a wait between two
    phases, for a fermenter that was not free, sent a cubic meter of hot water over, and
    so did one after a restart of the PLC in that wait."""
    b = Cold(template)
    b.scan(5, BH_CLT_LT01_PV=800, BH_HLT_LT01_PV=500, BH_KTL_LT01_PV=500)
    b.start(LAUTER)
    b.scan(50)
    assert b.plc.get("BH_HLT_XV01_CMD") == 0
    if end == "abort":
        b.scan(2, BH_BATCH_XC01_CMD=4)
        assert b.plc.get("BH_BATCH_XS01_STATE") == 6
        assert b.plc.get("BH_HLT_XV01_CMD") == 0  # the phase stands until the Reset
        b.scan(2, BH_BATCH_XC01_CMD=5)
        assert b.plc.get("BH_HLT_XV01_CMD") == 1
        return
    b.scan(3, BH_KTL_LT01_PV=800)  # the kettle is full: the lauter completes
    assert b.plc.get("BH_BATCH_XS01_STATE") == 5
    b.scan(2, BH_BATCH_XC01_CMD=5)  # the engine resets each phase
    if end == "restart":
        b.plc = b.plc.restart()
        b.scan(2, BH_CLT_LT01_PV=800, BH_HLT_LT01_PV=500, BH_KTL_LT01_PV=800)
    b.scan(6000)  # and waits ten minutes
    assert b.plc.get("BH_HLT_XV01_CMD") == 0
    if end in ("knockout", "restart"):
        b.start(9)
        b.scan(50)
        assert b.plc.get("BH_HLT_XV01_CMD") == 0
        b.scan(3, BH_KTL_LT01_PV=0)
        assert b.plc.get("BH_BATCH_XS01_STATE") == 5
        b.scan(2, BH_BATCH_XC01_CMD=5)
    else:
        b.start(1)
    assert b.plc.get("BH_HLT_XV01_CMD") == 1


def test_the_hlt_fills_for_the_sparge_and_no_further(template: st_engine.CompiledPlc) -> None:
    """Filled to 90 % after the mash-in, it had no room for the first knockout's warm water:
    440 L of hot liquor ran over on every brew day."""
    b = Cold(template)
    b.scan(5, BH_CLT_LT01_PV=800, BH_HLT_LT01_PV=500)
    b.start(4)  # MASH_STEP
    for level, valve in ((690, 1), (700, 0), (610, 0), (590, 1)):
        b.scan(2, BH_HLT_LT01_PV=level)
        assert b.plc.get("BH_HLT_XV01_CMD") == valve, level
    b.finish()
    for level, valve in ((800, 1), (900, 0)):  # no brew: to the top, for the next strike
        b.scan(2, BH_HLT_LT01_PV=level)
        assert b.plc.get("BH_HLT_XV01_CMD") == valve, level


def test_the_vorlauf_leaves_the_kettle_alone(template: st_engine.CompiledPlc) -> None:
    """The runoff valve leads to the kettle: VORLAUF opened it to 30 % and pumped 120 L
    of cloudy first runnings over."""
    b = Cold(template)
    b.scan(2, BH_MLT_LT01_PV=554)
    b.start(VORLAUF)
    b.scan(50)
    assert b.plc.get("BH_MLT_FV01_OUT") == 0


def test_the_lauter_sparges_a_covered_bed_and_stops_in_time(template: st_engine.CompiledPlc) -> None:
    """The first wort runs off undiluted, the sparge keeps the bed covered, and it stops
    before the kettle holds the recipe's 2,050 L (79.5 %), which ends the phase. A sparge
    that ran to the end left a third of the liquor, and the extract in it, in the tun."""
    b = Cold(template)
    b.scan(2, BH_MLT_LT01_PV=554, BH_KTL_LT01_PV=0)
    b.start(LAUTER)
    assert b.plc.get("BH_MLT_FV01_OUT") == 600
    assert b.plc.get("BH_MLT_FV02_OUT") == 0
    b.scan(2, BH_MLT_LT01_PV=374, BH_KTL_LT01_PV=300)  # near the bed: sparge
    assert b.plc.get("BH_MLT_FV02_OUT") == 600
    b.scan(2, BH_MLT_LT01_PV=394)  # a band, or the valve cycles every few seconds
    assert b.plc.get("BH_MLT_FV02_OUT") == 600
    b.scan(2, BH_MLT_LT01_PV=395)
    assert b.plc.get("BH_MLT_FV02_OUT") == 0
    b.scan(2, BH_MLT_LT01_PV=375)
    assert b.plc.get("BH_MLT_FV02_OUT") == 0
    b.scan(2, BH_MLT_LT01_PV=374)
    assert b.plc.get("BH_MLT_FV02_OUT") == 600
    b.scan(2, BH_KTL_LT01_PV=735)  # the tun holds the rest of the wort
    assert b.plc.get("BH_MLT_FV02_OUT") == 0
    b.scan(2, BH_KTL_LT01_PV=794)
    assert b.plc.get("BH_BATCH_XS01_STATE") == RUNNING
    b.scan(2, BH_KTL_LT01_PV=795)
    assert b.plc.get("BH_BATCH_XS01_STATE") == 5


def test_the_rake_runs_until_the_bed_is_open(template: st_engine.CompiledPlc) -> None:
    """Without a band the rake started 486 times in one lauter, for a second each time,
    and never came down: it takes 160 s to reach the bed."""
    b = Cold(template)
    b.scan(2, BH_MLT_LT01_PV=554, BH_KTL_LT01_PV=300, BH_MLT_PDT01_PV=60)
    b.start(LAUTER)
    for dp, runs in ((120, 0), (121, 1), (100, 1), (80, 1), (79, 0), (120, 0)):
        b.scan(2, BH_MLT_PDT01_PV=dp)
        assert b.plc.get("BH_MLT_HS01_CMD") == runs, dp


BOIL: int = 7
WHIRLPOOL: int = 8


def boil_scans(template: st_engine.CompiledPlc, minutes: int, dip_every: int = 0) -> int:
    """Scans that a BOIL of ``minutes`` takes, with one scan below the boiling point
    in every ``dip_every``."""
    b = Cold(template)
    b.scan(2, BH_KTL_PT01_PV=1210)  # 83.4 kPa: the site's boiling point
    boiling = b.plc.get("BH_KTL_TB01_PV")
    b.scan(2, BH_KTL_TT01_PV=boiling - 100)
    b.start(BOIL, param=minutes)
    scans = 0
    while b.plc.get("BH_BATCH_XS01_STATE") == RUNNING:
        scans += 1
        dip = dip_every and scans % dip_every == 0
        b.scan(1, BH_KTL_TT01_PV=boiling - (100 if dip else 0))
        assert scans < minutes * 1200, "the boil never ends"
    assert b.plc.get("BH_KTL_KI01_PV") == minutes * 10
    return scans


def test_the_boil_takes_the_recipes_minutes(template: st_engine.CompiledPlc) -> None:
    """The boil timer was a chain of 6 s timers, each of which lost two scans to its restart:
    a 60 min boil took 62."""
    assert boil_scans(template, 60) == pytest.approx(60 * 600, abs=10)


def test_a_dip_below_the_boil_costs_its_own_length(template: st_engine.CompiledPlc) -> None:
    """One scan below the boiling point every 5 s restarted the 6 s timer each time, so
    a kettle that flickered at its boiling point boiled for ever."""
    scans = boil_scans(template, 10, dip_every=50)
    assert scans == pytest.approx(10 * 600 * 50 / 49, abs=10)


#: The outputs that an entry locks out, by the number of the vessel's permit.
MASH_TUN, KETTLE = 1, 2
LOCKED: dict[int, tuple[str, ...]] = {
    MASH_TUN: ("BH_MLT_XV01_CMD", "BH_MLT_HS01_CMD", "BH_MLT_TV01_OUT", "BH_MLT_FV01_OUT", "BH_MLT_FV02_OUT",
               "BH_MLT_SC01_OUT"),
    KETTLE: ("BH_KTL_XV01_CMD", "BH_KTL_XV02_CMD", "BH_KTL_TV01_OUT"),
}


@pytest.mark.parametrize("vessel", LOCKED, ids=["mash tun", "kettle"])
def test_a_write_to_any_output_of_an_entered_vessel_alarms(template: st_engine.CompiledPlc, vessel: int) -> None:
    """A person is in the vessel. The program takes a rake start or an open steam valve back
    in the next scan, and the alarm is the only sign that somebody wrote it."""
    b = Cold(template)

    def violations() -> dict[int, int]:
        return {n: b.plc.get(f"BH_ENTRY_XA0{n}_PV") for n in LOCKED}

    for owner, outputs in LOCKED.items():
        for name in outputs:
            b.scan(2, **{f"BH_ENTRY_HS0{vessel}_ENTRY": 1})
            assert violations() == {MASH_TUN: 0, KETTLE: 0}
            b.scan(1, **{name: 1})
            assert violations() == {n: int(n == vessel == owner) for n in LOCKED}, name
            assert b.plc.get(name) == 0
            b.scan(2, **{f"BH_ENTRY_HS0{vessel}_ENTRY": 0})  # the end of the entry ends the alarm


@pytest.mark.parametrize(
    ("vessel", "phases"),
    [(MASH_TUN, (MASH_IN, MASH_STEP, LAUTER)), (KETTLE, (BOIL, WHIRLPOOL))],
    ids=["mash tun", "kettle"],
)
def test_an_entry_shuts_the_outputs_of_a_running_phase_at_once(
    template: st_engine.CompiledPlc, vessel: int, phases: tuple[int, ...]
) -> None:
    """The program holds the phase one scan after the permit. A steam valve that it left open
    until then would also look written, and raise the critical alarm on every such entry."""
    used: set[str] = set()
    for phase in phases:
        b = Cold(template)
        b.scan(2, BH_MLT_TT01_PV=1400)  # 12 degF under the setpoint: the mash asks for steam
        b.start(phase)
        used |= {name for name in LOCKED[vessel] if b.plc.get(name)}
        b.scan(1, **{f"BH_ENTRY_HS0{vessel}_ENTRY": 1})
        assert not any(b.plc.get(name) for name in LOCKED[vessel]), phase
        b.scan(5)
        assert b.plc.get("BH_BATCH_XS01_STATE") == 3  # Held
        assert b.plc.get("BH_ENTRY_XA01_PV") == 0 and b.plc.get("BH_ENTRY_XA02_PV") == 0, phase
    assert used == set(LOCKED[vessel])  # between them the phases open every one


class Knockout:
    """The program in a knockout of the simulated brewhouse, with a reading of the wort's
    temperature that is ``late`` seconds old and cold liquor at ``water_f``."""

    def __init__(self, template: st_engine.CompiledPlc, late: int, water_f: float) -> None:
        self.plc = template.fresh()
        late_plc = st_engine.LateInput(self.plc, "BH_KO_TT02_PV", late)
        link = PlcLink("plc-brewhouse", late_plc, GENERATED / "tags.json")
        self.lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), ["brewhouse"], [link])
        fed = self.lf.feds["brewhouse"]
        assert isinstance(fed, BrewhouseFederate)
        self.fed = fed
        fed.proc.kettle.liters, fed.proc.kettle.temp_c = 1900.0, 93.0
        fed.proc.clt.temp_c = (water_f - 32.0) / 1.8
        self.give("weather/groundwater.temp_f", water_f)
        self.lf.run(3)
        self.plc.set("BH_BATCH_XC01_PHASE", 9)
        self.lf.run(1)
        self.plc.set("BH_BATCH_XC01_CMD", START)

    def give(self, name: str, value: float) -> None:
        """An input of the brewhouse that no federate here publishes."""
        self.fed.apply_input(name, value)

    def run(self, seconds: int) -> tuple[list[float], list[float]]:
        """The wort's temperature (degF) and the glycol valve (%), every second."""
        wort: list[float] = []
        valve: list[float] = []
        for _ in range(seconds):
            self.lf.step(1.0)
            wort.append(float(self.lf.values["brewhouse/knockout.wort_out_f"]))
            valve.append(self.plc.get("BH_KO_TV01_OUT") / 10)
        return wort, valve


@pytest.mark.parametrize("water_f", [45.0, 58.7, 65.0], ids=lambda f: f"{f:.0f} degF water")
@pytest.mark.parametrize("late", [0, 3, 4])
def test_the_knockout_holds_the_wort_at_its_setpoint(
    template: st_engine.CompiledPlc, late: int, water_f: float
) -> None:
    """With the cold liquor of every season, and with a reading that comes late. The glycol
    valve once went from shut to 44 % and back for the whole knockout."""
    ko = Knockout(template, late, water_f)
    ko.run(300)
    wort, valve = ko.run(600)
    assert ko.plc.get("BH_BATCH_XS01_STATE") == RUNNING
    assert 63.0 < min(wort) and max(wort) < 65.0
    assert max(abs(b - a) for a, b in zip(valve, valve[1:], strict=False)) < 1.0
    assert not ko.plc.get("BH_KO_TT02_ALM_DEVIATION")


def test_the_knockout_goes_on_at_its_setpoint_after_an_outage(template: st_engine.CompiledPlc) -> None:
    """The valve went on opening while the wort pump had no power. The wort then came back
    at 50 degF: yeast that is pitched into it does not start."""
    ko = Knockout(template, late=2, water_f=58.7)
    ko.run(60)
    ko.give("power/bus.mcc1.energized", False)
    _, valve = ko.run(600)
    assert valve[-1] < 60.0
    ko.give("power/bus.mcc1.energized", True)
    wort, _ = ko.run(300)
    assert min(wort) > 61.0


def test_a_knockout_that_moves_no_wort_alarms(template: st_engine.CompiledPlc) -> None:
    """Every inlet in the cellar is shut: the pump runs against a closed line. The phase
    goes on waiting, and the alarm says so after a minute, not in the start of a knockout."""
    ko = Knockout(template, late=0, water_f=58.7)
    ko.run(300)
    assert not ko.plc.get("BH_WORT_XA01_ALM_STATE")
    ko.give("cellar/knockout.path_open", 0.0)
    ko.run(50)
    held = ko.fed.proc.kettle.liters
    assert held > 1000.0 and not ko.plc.get("BH_WORT_XA01_ALM_STATE")
    ko.run(20)
    assert ko.plc.get("BH_WORT_XA01_ALM_STATE")
    assert ko.plc.get("BH_BATCH_XS01_STATE") == RUNNING and ko.fed.proc.kettle.liters == held
    ko.give("cellar/knockout.path_open", 1.0)
    wort, _ = ko.run(120)
    assert not ko.plc.get("BH_WORT_XA01_ALM_STATE")
    assert ko.fed.proc.kettle.liters < held and min(wort) > 61.0

"""plc-cellar's fermentation profile and interlocks, in the program itself.

The full and lite plants' program (``plc/plc-cellar/plc-cellar-plant.st``) is
compiled by strucpp and g++ (``st_engine.py``) and scanned here: first alone,
with the fermenters' inputs set by hand, then in control of the cellar federate
with the crew at work, which is the whole way from a fill to a racked fermenter.
The tests skip where the toolchain is not installed.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import st_engine

from cherrymountain_sim.carbonation import BrightTank, site_gauge_psig
from cherrymountain_sim.cellar import Transfer
from cherrymountain_sim.federate import CellarFederate, HelicsConfig, build
from cherrymountain_sim.plcloop import PlcLink

FULL: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full"
SCAN_NS: int = 100_000_000  # the task interval: 100 ms
SETTLE: int = 600  # scans a reading must hold before it ends a stage (60 s)
EMPTY, FERMENTING, REST, CRASH = 0, 1, 2, 3
VESSELS: tuple[str, ...] = ("FV101", "FV102", "FV103", "FV104", "BBT201", "BBT202")  # as the permits


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    return st_engine.CompiledPlc.build("plc-cellar", "full", tmp_path_factory.mktemp("plc-cellar"))


class Bench:
    """A cold-started plc-cellar whose inputs the test sets."""

    def __init__(self, template: st_engine.CompiledPlc) -> None:
        self.plc = template.fresh()
        self.ns = 0

    def scan(self, scans: int = 1, **inputs: int) -> None:
        for name, value in inputs.items():
            self.plc.set(name, value)
        for _ in range(scans):
            self.plc.scan(self.ns)
            self.ns += SCAN_NS

    def restart(self) -> None:
        """A stop and a start of the PLC: only the retained variables keep their value."""
        self.plc = self.plc.restart()

    def beer(self, n: int, extract: float, temp_f: float) -> None:
        """What fermenter ``n``'s density meter and side probe read."""
        self.scan(
            2,
            **{f"CEL_FV10{n}_DT01_PV": round(extract * 100), f"CEL_FV10{n}_TT01_PV": round(temp_f * 100)},
        )

    def heads(self, psia: float) -> None:
        """What every vessel's head pressure transmitter reads."""
        self.scan(2, **{f"CEL_{v}_PT01_PV": round(psia * 100) for v in VESSELS})

    def at_rest(self) -> None:
        """What the remote I/O reads in a cellar with the CIP line off every vessel and
        every fermenter cleaned."""
        self.scan(1, **{f"CEL_VSL_ZS0{n}_CLEAR": 1 for n in range(1, 7)})
        self.scan(1, **{f"CEL_KO_HS0{n}_CLEANED": 1 for n in range(1, 5)})

    def empty(self) -> list[int]:
        return [self.plc.get(f"CEL_VSL_XS0{n}_EMPTY") for n in range(1, 7)]

    def ready(self) -> list[int]:
        return [self.plc.get(f"CEL_KO_XS0{n}_READY") for n in range(1, 5)]

    def inlets(self) -> list[int]:
        return [self.plc.get(f"CEL_KO_XV0{n}_CMD") for n in range(1, 5)]

    def locked(self) -> list[int]:
        return [self.plc.get(f"CEL_ENTRY_XS0{n}_LOCKED") for n in range(1, 7)]

    def cip_ok(self) -> list[int]:
        return [self.plc.get(f"CEL_ENTRY_XS1{n}_CIP_OK") for n in range(1, 7)]

    def stage(self, n: int) -> int:
        return self.plc.get(f"CEL_PROFILE_KS0{n}_STAGE")

    def setpoints(self, n: int) -> tuple[int, int]:
        return self.plc.get(f"CEL_FV10{n}_TT01_SP"), self.plc.get(f"CEL_FV10{n}_TT02_SP")


def test_the_recipe_is_loaded_and_every_fermenter_starts_on_the_profile(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3)
    recipe = [b.plc.get(f"CEL_PROFILE_{tag}_SP") for tag in ("TC01", "TC02", "TC03", "KC01")]
    assert recipe == [6600, 7000, 3400, 180]
    assert [b.plc.get(f"CEL_PROFILE_HS0{n}_AUTO") for n in range(1, 5)] == [1, 1, 1, 1]
    # nothing read yet: every vessel looks empty, and no setpoint is under the program's limit
    assert [b.stage(n) for n in range(1, 5)] == [EMPTY] * 4
    assert [b.setpoints(n) for n in range(1, 5)] == [(2000, 2000)] * 4


def test_a_start_of_the_plc_finds_each_fermenters_stage(template: st_engine.CompiledPlc) -> None:
    """The plant starts mid-production (DESIGN.md 9.4), and the program has not
    seen any of this beer being filled. Each setpoint starts from where its
    beer is."""
    b = Bench(template)
    b.scan(3)
    b.beer(2, 9.0, 66.0)  # day 2: still fermenting
    b.beer(3, 3.2, 68.0)  # day 5, warm: near terminal gravity, so its rest starts now
    b.beer(4, 3.0, 50.0)  # day 11, already cold: it was crashed before the start
    assert [b.stage(n) for n in range(1, 5)] == [EMPTY, FERMENTING, REST, CRASH]
    # fermenting at its temperature; resting a degree ahead of the beer on its way
    # to 70; crashing on from 50 degF
    assert [b.setpoints(n) for n in range(2, 5)] == [(6600, 6600), (6900, 6900), (5000, 5000)]


def test_a_fill_ferments_rests_for_its_minutes_and_is_crashed(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3)
    b.plc.set("CEL_PROFILE_KC01_SP", 2)  # a two-minute rest
    b.beer(1, 14.0, 64.0)  # wort pitched at 64 degF
    assert (b.stage(1), b.setpoints(1)) == (FERMENTING, (6500, 6500))  # a degree ahead of it
    b.beer(1, 5.2, 66.0)
    assert (b.stage(1), b.setpoints(1)) == (FERMENTING, (6600, 6600))  # and no higher than 66
    b.beer(1, 4.9, 66.0)
    b.scan(SETTLE - 3)
    assert b.stage(1) == FERMENTING  # under terminal gravity, but not for a minute yet
    b.scan(1)
    assert (b.stage(1), b.setpoints(1)) == (REST, (6700, 6700))  # the free rise begins
    b.beer(1, 5.1, 70.0)  # the meter's noise at the threshold does not restart the rest
    assert b.setpoints(1) == (7000, 7000)
    b.scan(1190)  # 119.4 s of the rest so far
    assert b.stage(1) == REST
    b.scan(10)
    assert b.stage(1) == CRASH
    assert 6990 <= b.setpoints(1)[0] <= 7000  # the crash starts from where the beer is
    b.beer(1, 2.8, 34.0)
    b.scan(3000)
    assert b.stage(1) == CRASH  # it stays crashed until the vessel is empty


def test_a_second_brew_on_top_of_finished_beer_ferments_again(template: st_engine.CompiledPlc) -> None:
    """The stages went one way until the vessel was empty: a brew that topped up a
    resting or crashed fermenter was crashed with its sugar still in it."""
    b = Bench(template)
    b.scan(3)
    b.beer(3, 3.2, 68.0)
    b.beer(4, 3.0, 50.0)
    assert (b.stage(3), b.stage(4)) == (REST, CRASH)
    for n in (3, 4):
        b.beer(n, 9.6, 60.0)
    b.scan(SETTLE - 10)
    assert (b.stage(3), b.stage(4)) == (REST, CRASH)  # a reading that has not held yet
    b.scan(10)
    assert (b.stage(3), b.stage(4)) == (FERMENTING, FERMENTING)
    assert b.setpoints(4) == (6100, 6100)  # up with the beer from here, not down to 34
    # and the profile runs again from there
    b.beer(4, 3.0, 66.0)
    b.scan(SETTLE)
    assert b.stage(4) == REST


def test_the_crash_setpoint_falls_as_a_jacketed_tank_cools(template: st_engine.CompiledPlc) -> None:
    """A quarter of what is left to the glycol's 28 degF each hour, down to the
    crash temperature: 70 degF is 60.7 after an hour and 34 after eight."""
    b = Bench(template)
    b.scan(3)
    b.plc.set("CEL_PROFILE_KC01_SP", 0)  # no rest: straight to the crash
    b.beer(3, 3.0, 70.0)
    b.scan(2)
    assert b.stage(3) == CRASH
    b.scan(36000)
    assert b.setpoints(3)[0] == pytest.approx(2800 + 4200 * 2.718281828 ** -0.25, abs=5)
    b.scan(7 * 36000)
    assert b.setpoints(3) == (3400, 3400)
    b.scan(36000)
    assert b.setpoints(3) == (3400, 3400)


def test_beer_that_falls_behind_the_crash_alarms(template: st_engine.CompiledPlc) -> None:
    """The setpoint is one the tank can follow, so that the deviation alarm still
    means a fault: with the cooling lost the beer is 2 degF behind after 12
    minutes, and the alarm's 15 minutes later it is up."""
    b = Bench(template)
    b.scan(3)
    b.plc.set("CEL_PROFILE_KC01_SP", 0)
    b.beer(4, 3.0, 70.0)  # and it stays at 70 degF
    b.scan(2)
    assert b.stage(4) == CRASH
    b.scan(20 * 600)
    assert b.plc.get("CEL_FV104_TT01_ALM_DEVIATION") == 0
    b.scan(10 * 600)
    assert b.plc.get("CEL_FV104_TT01_ALM_DEVIATION") == 1
    # a tank that follows the setpoint does not
    c = Bench(template)
    c.scan(3)
    c.plc.set("CEL_PROFILE_KC01_SP", 0)
    c.beer(4, 3.0, 70.0)
    for _ in range(9 * 60):
        c.scan(600, CEL_FV104_TT01_PV=c.setpoints(4)[0] + 40, CEL_FV104_TT02_PV=c.setpoints(4)[1] + 40)
        assert c.plc.get("CEL_FV104_TT01_ALM_DEVIATION") == 0
    assert c.setpoints(4) == (3400, 3400)


def test_beer_that_cools_in_a_rest_alarms(template: st_engine.CompiledPlc) -> None:
    """On the way up the setpoint leads the beer by a degree and does not come
    back down with it: beer that cools has a glycol valve that leaks."""
    b = Bench(template)
    b.scan(3)
    b.beer(3, 3.2, 68.0)
    assert (b.stage(3), b.setpoints(3)) == (REST, (6900, 6900))
    b.scan(20 * 600, CEL_FV103_TT01_PV=6850, CEL_FV103_TT02_PV=6850)  # rising: no alarm
    assert b.setpoints(3) == (6950, 6950) and b.plc.get("CEL_FV103_TT01_ALM_DEVIATION") == 0
    b.scan(14 * 600, CEL_FV103_TT01_PV=6600, CEL_FV103_TT02_PV=6600)  # 3.5 degF under
    assert b.setpoints(3) == (6950, 6950) and b.plc.get("CEL_FV103_TT01_ALM_DEVIATION") == 0
    b.scan(2 * 600)
    assert b.plc.get("CEL_FV103_TT01_ALM_DEVIATION") == 1


def test_an_emptied_fermenters_setpoint_stays_just_above_the_vessel(template: st_engine.CompiledPlc) -> None:
    """After racking the meter reads 0: the jackets must not go on cooling an
    empty vessel, the next wort must not be chilled on its way in, and an empty
    vessel must not stand in alarm for being 30 degF from a setpoint."""
    b = Bench(template)
    b.scan(3)
    b.beer(4, 3.0, 36.0)
    assert b.stage(4) == CRASH and 3590 <= b.setpoints(4)[0] <= 3600
    b.beer(4, 0.0, 36.0)
    b.scan(SETTLE)
    assert (b.stage(4), b.setpoints(4)) == (EMPTY, (3700, 3700))
    assert b.plc.get("CEL_FV104_TV01_CMD") == 0 and b.plc.get("CEL_FV104_TV02_CMD") == 0
    b.scan(20 * 600, CEL_FV104_TT01_PV=5500, CEL_FV104_TT02_PV=5500)  # the vessel warms up
    assert b.setpoints(4) == (5600, 5600)
    assert b.plc.get("CEL_FV104_TV01_CMD") == 0 and b.plc.get("CEL_FV104_TT01_ALM_DEVIATION") == 0
    b.beer(4, 14.2, 64.0)  # the next wort, at its pitching temperature
    assert (b.stage(4), b.setpoints(4)) == (FERMENTING, (6500, 6500))
    assert b.plc.get("CEL_FV104_TV01_CMD") == 0


@pytest.mark.parametrize("unread_s", [1, 20, 120])
def test_a_restart_of_the_remote_io_finds_each_fermenters_stage_again(
    template: st_engine.CompiledPlc, unread_s: int
) -> None:
    """ot-sim answers 0 for every point from its start until the simulation runs again,
    and the plant behind it is then a new one (DESIGN.md 15.9). When that took less than
    a minute the program kept the stages of the old one: beer that was due for its rest
    was crashed, with a deviation alarm for the hours that this takes."""
    b = Bench(template)
    b.scan(3)
    for n in (3, 4):
        b.beer(n, 2.5, 34.0)
    assert [b.stage(n) for n in (3, 4)] == [CRASH, CRASH]
    b.scan(unread_s * 10, **{f"CEL_FV10{n}_{tag}_PV": 0 for n in (3, 4) for tag in ("DT01", "TT01", "TT02")})
    for n, extract, temp_f in ((3, 3.4, 68.0), (4, 3.3, 50.0)):
        b.beer(n, extract, temp_f)
        b.plc.set(f"CEL_FV10{n}_TT02_PV", round(temp_f * 100))
    assert [b.stage(n) for n in (3, 4)] == [REST, CRASH]
    assert [b.setpoints(n) for n in (3, 4)] == [(6900, 6900), (5000, 5000)]  # each from where its beer is
    b.scan(20 * 600)
    assert not any(b.plc.get(f"CEL_FV10{n}_TT01_ALM_DEVIATION") for n in (3, 4))


def test_a_density_meter_that_drops_out_does_not_end_a_stage(template: st_engine.CompiledPlc) -> None:
    """One scan of 0 from the meter used to make a crashed fermenter "empty": its
    setpoint went back to 66 degF, and when the reading returned the beer was
    warmed for a second rest. A reading now has to hold for a minute."""
    b = Bench(template)
    b.scan(3)
    b.plc.set("CEL_PROFILE_KC01_SP", 2)  # a two-minute rest
    b.beer(2, 12.0, 66.0)  # fermenting
    b.beer(3, 3.2, 68.0)   # resting
    b.beer(4, 3.0, 36.0)   # crashed
    assert [b.stage(n) for n in (2, 3, 4)] == [FERMENTING, REST, CRASH]
    before = [b.setpoints(n)[0] for n in (2, 3, 4)]
    # every meter reads 0 for 30 s
    b.scan(300, CEL_FV102_DT01_PV=0, CEL_FV103_DT01_PV=0, CEL_FV104_DT01_PV=0)
    assert [b.stage(n) for n in (2, 3, 4)] == [FERMENTING, REST, CRASH]
    assert [b.setpoints(n)[0] for n in (2, 3, 4)] == pytest.approx(before, abs=10)
    # the readings come back: nothing started over
    b.scan(2, CEL_FV102_DT01_PV=1200, CEL_FV103_DT01_PV=320, CEL_FV104_DT01_PV=300)
    assert [b.stage(n) for n in (2, 3, 4)] == [FERMENTING, REST, CRASH]
    # the rest's clock waited through the dropout and did not restart: about two
    # minutes of rest in all, not two minutes after the dropout
    b.scan(1150)
    assert b.stage(3) == REST
    b.scan(60)
    assert b.stage(3) == CRASH
    # a low reading for a few seconds does not end a fermentation either
    b.scan(50, CEL_FV102_DT01_PV=300)
    b.scan(2, CEL_FV102_DT01_PV=1200)
    b.scan(SETTLE)
    assert b.stage(2) == FERMENTING


def test_a_fermenter_taken_off_the_profile_keeps_the_operators_setpoints(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3)
    b.beer(3, 3.2, 68.0)
    b.plc.set("CEL_PROFILE_HS03_AUTO", 0)
    b.plc.set("CEL_FV103_TT01_SP", 4500)
    b.plc.set("CEL_FV103_TT02_SP", 4800)
    b.scan(20)
    assert b.setpoints(3) == (4500, 4800)
    assert b.stage(3) == REST  # the stage is still shown
    b.plc.set("CEL_PROFILE_HS03_AUTO", 1)
    b.scan(2)
    assert b.setpoints(3) == (6900, 6900)


def test_the_recipes_values_are_the_operators_within_limits(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3)
    b.beer(2, 9.0, 66.0)
    b.beer(4, 3.0, 40.0)
    b.plc.set("CEL_PROFILE_TC01_SP", 6400)
    b.plc.set("CEL_PROFILE_TC03_SP", 3600)
    b.scan(2)
    assert b.setpoints(2) == (6400, 6400)
    b.scan(2 * 36000)  # the crash comes down from 40 degF and stops at the operator's 36
    assert b.setpoints(4) == (3600, 3600)
    b.plc.set("CEL_PROFILE_TC03_SP", 100)  # 1 degF would freeze the tank
    b.plc.set("CEL_PROFILE_TC02_SP", 20000)
    b.plc.set("CEL_PROFILE_KC01_SP", 65000)
    b.scan(2)
    assert b.plc.get("CEL_PROFILE_TC03_SP") == 2000 and b.plc.get("CEL_PROFILE_TC02_SP") == 9000
    assert b.plc.get("CEL_PROFILE_KC01_SP") == 6000
    b.scan(20 * 36000)
    assert 2800 <= b.setpoints(4)[0] <= 2830  # and no setpoint goes under the glycol at 28 degF


def test_the_spunding_setpoint_moves_once_at_terminal_gravity(template: st_engine.CompiledPlc) -> None:
    """The density meter's noise moved the valve between 1 and 12 psig, each time
    venting an 11 psi head, while the beer passed 5 degP."""
    b = Bench(template)
    seen: list[int] = []
    # a cold start reads 0 from every meter that has not been polled: the setpoint is
    # the high one (it vents nothing), and a fermenting tank goes to 1 psig from there
    for extract in [0.0, 9.6, *[5.02, 4.98] * 5, 5.19, 3.4, 5.2, 9.6]:
        b.scan(2, CEL_FV103_DT01_PV=round(extract * 100))
        sp = b.plc.get("CEL_FV103_PCV01_SP")
        if not seen or seen[-1] != sp:
            seen.append(sp)
    assert seen == [2410, 1310, 2410, 1310]


def test_each_vessel_is_cooled_and_spunded_by_its_own_instruments(template: st_engine.CompiledPlc) -> None:
    """A jacket on its neighbor's probe leaves one tank warm and freezes the other, and
    a fermenter on its neighbor's density meter keeps its gas in at the wrong time."""
    b = Bench(template)
    b.scan(3)
    b.scan(1, **{f"CEL_PROFILE_HS0{n}_AUTO": 0 for n in range(1, 5)})  # the setpoints are the operator's
    jackets = {f"CEL_FV10{n}_TT0{z}": f"CEL_FV10{n}_TV0{z}_CMD" for n in range(1, 5) for z in (1, 2)}
    jackets |= {f"CEL_BBT20{n}_TT01": f"CEL_BBT20{n}_TV01_CMD" for n in (1, 2)}
    at_rest = {f"{probe}_SP": 6600 for probe in jackets} | {f"{probe}_PV": 6000 for probe in jackets}

    def cooling() -> list[str]:
        return [valve for valve in jackets.values() if b.plc.get(valve)]

    b.scan(2, **at_rest)
    assert cooling() == []
    for probe, valve in jackets.items():
        for too_warm in ({f"{probe}_PV": 7000}, {f"{probe}_SP": 5000}):
            b.scan(2, **too_warm)
            assert cooling() == [valve], too_warm
            b.scan(2, **at_rest)
    meters = [f"CEL_FV10{n}_DT01_PV" for n in range(1, 5)]
    for meter in meters:
        b.scan(2, **dict.fromkeys(meters, 300) | {meter: 900})  # the one that ferments vents at 1 psig
        spunding = [b.plc.get(f"CEL_FV10{n}_PCV01_SP") for n in range(1, 5)]
        assert spunding == [1310 if m == meter else 2410 for m in meters]


def test_each_bright_tank_is_carbonated_by_its_own_instruments(template: st_engine.CompiledPlc) -> None:
    """A stone on the other tank's CO2 meter carbonates this one past its target, and one on
    the other tank's pressure transmitter fills the head until the relief valve lifts."""
    b = Bench(template)
    co2, head = (tuple(f"CEL_BBT20{n}_{tag}_PV" for n in (1, 2)) for tag in ("AT01", "PT01"))

    def open_stones() -> list[int]:
        return [n for n in (1, 2) if b.plc.get(f"CEL_BBT20{n}_FCV01_OUT")]

    b.scan(3)
    b.scan(610, CEL_SYS_XS01_CO2_OK=1, **dict.fromkeys(co2, 260), **dict.fromkeys(head, 2000))
    assert open_stones() == []  # both at their target
    for n in (1, 2):
        b.scan(2, **{co2[n - 1]: 200})
        assert open_stones() == [n]
        b.scan(2, **{co2[n - 1]: 260})
    b.scan(2, **dict.fromkeys(co2, 200))
    for n in (1, 2):
        assert open_stones() == [1, 2]
        b.scan(600, **{head[n - 1]: 2600})  # over the most that a stone may build
        assert open_stones() == [3 - n]
        b.scan(600, **{head[n - 1]: 2000})


def test_a_warm_setpoint_does_not_take_the_carbonation_target_with_it(template: st_engine.CompiledPlc) -> None:
    """At 60 degF the stone can reach 1.6 vol. The program wrote that back over the
    operator's target, which stayed there when the tank was cold again."""
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_BBT201_AT01_PV=200, CEL_BBT201_PT01_PV=2000)
    b.scan(610)  # the CO2 inhibit's release delay
    assert b.plc.get("CEL_BBT201_FCV01_OUT") == 1000
    b.scan(5, CEL_BBT201_TT01_SP=6000)
    assert b.plc.get("CEL_BBT201_FCV01_OUT") == 0  # 2.0 vol is over what 60 degF can hold
    assert b.plc.get("CEL_BBT201_PT01_SP") <= 2520
    assert b.plc.get("CEL_BBT201_AT01_SP") == 260
    b.scan(5, CEL_BBT201_TT01_SP=3400)
    assert b.plc.get("CEL_BBT201_AT01_SP") == 260 and b.plc.get("CEL_BBT201_FCV01_OUT") == 1000
    b.scan(2, CEL_BBT201_AT01_SP=900)
    assert b.plc.get("CEL_BBT201_AT01_SP") == 350  # the operator's range still holds


@pytest.mark.parametrize("vol", [2.1, 2.57])
def test_the_stone_settles_at_the_flow_the_beer_absorbs(template: st_engine.CompiledPlc, vol: float) -> None:
    """At the head limit the valve went from 0 to 100 % and back every few seconds,
    350 times an hour. Beer near its target absorbs next to nothing: that must not
    make the valve open and shut either."""
    fed = build(HelicsConfig.load(FULL / "helics.json"), "cellar")
    assert isinstance(fed, CellarFederate)
    bbt = fed.cellar.bbts["BBT201"]
    ambient = fed.cellar.env.ambient_psia
    bbt.co2_vol = vol
    bbt.gas_mol = bbt._mol_at(ambient + site_gauge_psig(bbt.temp_f, 2.6, ambient))  # the target's equilibrium
    plc = template.fresh()
    link = PlcLink("plc-cellar", plc, FULL / "tags.json")
    fed.apply_input("building/vent.co2_relay_ok", 1.0)
    ns = 0
    valve: list[float] = []
    serving: list[int] = []  # BBT-202, whose beer is at its target
    for _ in range(3600 + 600):
        for _ in range(9):
            plc.scan(ns)
            ns += SCAN_NS
        link.scan(fed.values(), {"cellar": fed}, ns / 1e9)
        ns += SCAN_NS
        fed.step(1.0)
        valve.append(plc.get("CEL_BBT201_FCV01_OUT") / 10)
        serving.append(plc.get("CEL_BBT202_FCV01_OUT"))
    assert max(valve) > 5.0
    hour = valve[-3600:]  # the head has been at its limit from before
    assert max(abs(b - a) for a, b in zip(hour, hour[1:], strict=False)) < 20.0
    for tank in (hour, serving):
        assert sum((a > 0) != (b > 0) for a, b in zip(tank, tank[1:], strict=False)) < 20
    assert bbt.co2_vol > min(vol + 0.08, 2.58)
    assert bbt.pressure_psia < (plc.get("CEL_BBT201_PT01_SP") + 55) / 100


# -- the bright tanks' temperature alarm ----------------------------------------------


class Jacket:
    """BBT-201 under plc-cellar, a scan a second, with no crew."""

    DELAY_MIN: float = 30.0  # the alarm's delay

    def __init__(self, template: st_engine.CompiledPlc, temp_f: float = 34.0) -> None:
        cfg = HelicsConfig.load(FULL / "helics.json")
        cfg.federates["cellar"].sim["crew"] = {"enabled": False}
        fed = build(cfg, "cellar")
        assert isinstance(fed, CellarFederate)
        self.fed = fed
        self.plc = template.fresh()
        self.link = PlcLink("plc-cellar", self.plc, FULL / "tags.json")
        self.t = 0
        self.stuck_shut = False
        self.glycol(28.0, 30.0)
        self.tank.vessel.zones[0].temp_c = (temp_f - 32.0) / 1.8
        self.minutes(2)

    @property
    def tank(self) -> BrightTank:
        return self.fed.cellar.bbts["BBT201"]

    @property
    def alarm(self) -> int:
        return self.plc.get("CEL_BBT201_TT01_ALM_DEVIATION")

    def glycol(self, supply_f: float, psig: float) -> None:
        self.fed.apply_input("utilities/glycol.supply_f", supply_f)
        self.fed.apply_input("utilities/glycol.pump_psig", psig)

    def second(self) -> None:
        self.link.scan(self.fed.values(), {"cellar": self.fed}, float(self.t))
        if self.stuck_shut:
            self.tank.write("valve", False)
        self.fed.step(1.0)
        self.t += 1

    def minutes(self, minutes: float) -> float | None:
        """Run, and say after how many minutes the alarm was raised."""
        raised = None
        for n in range(round(minutes * 60)):
            self.second()
            if raised is None and self.alarm:
                raised = n / 60
        return raised

    def rack(self, temp_f: float = 40.0) -> None:
        """FV-104's beer into the empty tank, at the transfer pump's 30 gal/min."""
        self.tank.draw(self.tank.liquid_l)
        for zone in self.fed.cellar.fermenters["FV104"].vessel.zones:
            zone.temp_c = (temp_f - 32.0) / 1.8
        self.fed.cellar.transfer = Transfer(src="FV104", dst="BBT201", gpm=30.0, leave_l=100.0)
        while not self.fed.cellar.transfer.done:
            self.second()
            assert not self.alarm
        self.fed.cellar.transfer = None
        assert self.tank.level_pct > 90.0


@pytest.mark.parametrize("glycol_f", [28.0, 30.5])
def test_warm_beer_that_cools_raises_no_alarm(template: st_engine.CompiledPlc, glycol_f: float) -> None:
    """A racking of 40 degF beer is over the limit for 85 minutes, and for two hours with
    glycol that is 2.5 degF warm. After 90 minutes the alarm said that something was wrong."""
    j = Jacket(template)
    j.glycol(glycol_f, 30.0)
    j.rack()
    assert j.minutes(45) is None and j.tank.temp_f > 36.0
    assert j.minutes(150) is None and j.tank.temp_f < 35.5


@pytest.mark.parametrize("fault", ["jacket valve", "glycol pumps"])
@pytest.mark.parametrize("after_min", [5, 20, 40])
def test_a_cool_down_that_stops_alarms_within_the_delay(
    template: st_engine.CompiledPlc, fault: str, after_min: int
) -> None:
    """The alarm had 90 minutes to wait from the start of the fill, whatever had gone wrong
    in the meantime: 55 minutes for a jacket that failed just after it."""
    j = Jacket(template)
    j.rack()
    assert j.minutes(after_min) is None
    if fault == "jacket valve":
        j.stuck_shut = True
    else:
        j.glycol(28.0, 0.0)
    raised = j.minutes(j.DELAY_MIN + 1)
    assert raised is not None and j.DELAY_MIN / 2 < raised <= j.DELAY_MIN
    if after_min == 20 and fault == "jacket valve":
        # repaired: the alarm stays until the beer is near its setpoint, and then goes
        j.stuck_shut = False
        j.minutes(30)
        assert j.alarm and j.tank.temp_f > 36.0
        j.minutes(75)
        assert not j.alarm and j.tank.temp_f < 35.6


def test_a_cold_tank_that_warms_up_alarms_after_the_delay(template: st_engine.CompiledPlc) -> None:
    """Its jacket has failed long before: a full tank needs 15 hours to warm up by the 2
    degF of the limit, and the alarm then took another 90 minutes."""
    j = Jacket(template, temp_f=35.8)
    j.stuck_shut = True
    crossed = raised = None
    while raised is None:
        j.second()
        if crossed is None and j.plc.get("CEL_BBT201_TT01_PV") > 3600:
            crossed = j.t
        raised = j.t if j.alarm else None
        assert j.t < 4 * 3600
    assert crossed is not None
    assert raised - crossed == pytest.approx(j.DELAY_MIN * 60, abs=5)


def test_a_new_setpoint_gives_the_tank_time_to_follow(template: st_engine.CompiledPlc) -> None:
    j = Jacket(template, temp_f=40.0)
    j.plc.set("CEL_BBT201_TT01_SP", 4000)
    assert j.minutes(10) is None
    j.plc.set("CEL_BBT201_TT01_SP", 3400)
    assert j.minutes(20) is None
    j.plc.set("CEL_BBT201_TT01_SP", 3200)  # a second step, while the first is still under way
    assert j.minutes(60) is None and j.tank.temp_f > 34.0
    # and one that the jacket does not follow alarms as the first beer above does
    j.stuck_shut = True
    raised = j.minutes(j.DELAY_MIN + 1)
    assert raised is not None and raised <= j.DELAY_MIN


def test_a_level_that_only_moves_does_not_hold_the_alarm_off(template: st_engine.CompiledPlc) -> None:
    """The delay starts over with a fill and not with a level meter's noise, nor with a
    tank that feeds the filler. The serving tank has its own level and its own alarm."""
    b = Bench(template)
    rest = {f"CEL_BBT20{n}_{tag}": v for n in (1, 2) for tag, v in (("TT01_PV", 3400), ("LT01_PV", 900))}
    b.scan(3, **rest)
    b.plc.scan(b.ns)
    raised: dict[int, int] = {}
    for second in range(31 * 60):
        # BBT-201 fills and gets warm; BBT-202 is warm, and its level goes down with noise
        b.plc.set("CEL_BBT201_LT01_PV", 300 + second // 3)
        b.plc.set("CEL_BBT202_LT01_PV", 900 - second // 5 + 15 * (second % 2))
        for n in (1, 2):
            b.plc.set(f"CEL_BBT20{n}_TT01_PV", 3900)
        b.ns += 9 * SCAN_NS
        b.scan(1)
        for n in (1, 2):
            if n not in raised and b.plc.get(f"CEL_BBT20{n}_TT01_ALM_DEVIATION"):
                raised[n] = second
    assert raised == {2: pytest.approx(30 * 60, abs=5)}


def dose_scans(b: Bench, scans: int) -> int:
    """Scans of the next ``scans`` with the dose valve open."""
    open_ = 0
    for _ in range(scans):
        b.scan()
        open_ += b.plc.get("CEL_DH_XV02_CMD")
    return open_


#: The purge of the hop port before a dose, in scans of 0.1 s.
PURGE_SCANS: int = 3 * 600


def test_the_hop_port_is_purged_for_three_minutes_before_a_dose(template: st_engine.CompiledPlc) -> None:
    """The manual of a hop doser asks for 3 minutes of purge before the hops go in. The
    purge took 30 s, which filled about a third of the doser's own volume."""
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_DHS_XC01_SEL=3)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.scan(610)
    b.plc.set("CEL_DH_XC01_CMD", 1)
    purge = dose = 0
    for _ in range(PURGE_SCANS + 700):
        b.scan()
        assert not (b.plc.get("CEL_DH_XV01_CMD") and b.plc.get("CEL_DH_XV02_CMD"))
        purge += b.plc.get("CEL_DH_XV01_CMD")
        dose += b.plc.get("CEL_DH_XV02_CMD")
        assert not dose or purge >= PURGE_SCANS - 1
    assert abs(purge - PURGE_SCANS) <= 2 and dose == 600


def test_an_entry_in_the_middle_of_a_dose_does_not_add_hops(template: st_engine.CompiledPlc) -> None:
    """The dose timer started over after an entry held it: up to twice the hops."""
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_DHS_XC01_SEL=3)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.scan(610)
    b.plc.set("CEL_DH_XC01_CMD", 1)
    first = dose_scans(b, PURGE_SCANS + 450)  # the purge and most of the dose
    assert 440 <= first <= 450 and b.plc.get("CEL_DH_XS01_STEP") == 2
    b.plc.set("CEL_ENTRY_HS02_ENTRY", 1)
    assert dose_scans(b, 1200) == 0
    b.plc.set("CEL_ENTRY_HS02_ENTRY", 0)
    rest = dose_scans(b, 1200)
    assert first + rest == 600
    assert b.plc.get("CEL_DH_XC01_CMD") == 0 and b.plc.get("CEL_DH_XS01_STEP") == 0


def test_the_operator_can_stop_a_dose(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_DHS_XC01_SEL=3)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.scan(610)
    b.plc.set("CEL_DH_XC01_CMD", 1)
    assert dose_scans(b, PURGE_SCANS + 100) > 0
    b.plc.set("CEL_DH_XC01_CMD", 0)
    assert dose_scans(b, 100) == 0 and b.plc.get("CEL_DH_XS01_STEP") == 0
    assert b.plc.get("CEL_DHS_KS01_WHY") == 3
    b.plc.set("CEL_DH_XC01_CMD", 1)  # a new request is a new, whole dose
    assert dose_scans(b, PURGE_SCANS + 900) == 600


def test_the_co2_relay_stops_every_flow_of_co2_at_once(template: st_engine.CompiledPlc) -> None:
    """At tier 2 of the gas detection this program alone closes the two carbonation stones
    and the hop port's purge. They stay shut until the relay has been healthy for a minute:
    a contact that chatters must not let more gas into the cellar."""
    b = Bench(template)

    def flows() -> list[int]:
        return [b.plc.get(name) for name in ("CEL_BBT201_FCV01_OUT", "CEL_BBT202_FCV01_OUT", "CEL_DH_XV01_CMD")]

    # all three want gas: two tanks that are short of CO2, and a dose that starts
    short = {f"CEL_BBT20{n}_AT01_PV": 200 for n in (1, 2)} | {f"CEL_BBT20{n}_PT01_PV": 2000 for n in (1, 2)}
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.scan(600, CEL_DHS_XC01_SEL=3, CEL_DH_XC01_CMD=1, **short)
    assert flows() == [0, 0, 0]  # the relay has not been read yet: that is a trip here
    for _ in range(2):
        b.scan(590, CEL_SYS_XS01_CO2_OK=1)
        assert flows() == [0, 0, 0] and b.plc.get("CEL_SYS_XS01_CO2_INHIBIT") == 1
        b.scan(20)
        assert all(flows()) and b.plc.get("CEL_SYS_XS01_CO2_INHIBIT") == 0
        b.scan(1, CEL_SYS_XS01_CO2_OK=0)
        assert flows() == [0, 0, 0] and b.plc.get("CEL_SYS_XS01_CO2_INHIBIT") == 1


def violations(b: Bench) -> list[int]:
    return [b.plc.get(f"CEL_ENTRY_XA0{n}_PV") for n in range(1, 7)]


def test_a_write_to_a_locked_out_vessel_raises_its_violation(template: st_engine.CompiledPlc) -> None:
    """An entered fermenter's spunding setpoint and the hop doser are locked out too,
    but a write to them raised nothing."""
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_DHS_XC01_SEL=3)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.scan(610)
    b.plc.set("CEL_DH_XC01_CMD", 1)
    assert dose_scans(b, PURGE_SCANS + 100) > 0
    # a permit in the middle of a dose stops the dose and is no violation
    b.plc.set("CEL_ENTRY_HS01_ENTRY", 1)
    b.plc.set("CEL_ENTRY_HS02_ENTRY", 1)
    b.scan(50)
    assert b.plc.get("CEL_FV101_PCV01_SP") == 1210 and violations(b) == [0] * 6
    b.scan(1, CEL_FV101_PCV01_SP=0)  # which shuts the valve that vents the head
    b.scan(5)
    assert violations(b) == [1, 0, 0, 0, 0, 0]
    b.plc.set("CEL_ENTRY_HS01_ENTRY", 0)
    b.scan(2)
    assert violations(b) == [0] * 6
    # the doser belongs to no vessel: every fermenter in entry alarms
    b.plc.set("CEL_ENTRY_HS03_ENTRY", 1)
    b.plc.set("CEL_ENTRY_HS05_ENTRY", 1)
    b.scan(5, CEL_DH_XC01_CMD=0)
    b.scan(1, CEL_DH_XV02_CMD=1)
    b.scan(5)
    assert violations(b) == [0, 1, 1, 0, 0, 0]


@pytest.mark.parametrize("n", range(1, 7))
def test_an_entry_shuts_every_output_of_its_vessel_and_guards_each(template: st_engine.CompiledPlc, n: int) -> None:
    """A person is in the vessel. An output that the lockout leaves out sends CO2 or hops in
    to them, or keeps the head closed, and one that the violation leaves out lets an
    attacker try that without an alarm."""
    b = Bench(template)
    fermenter = n if n < 5 else 1
    # everything wants to be open: warm tanks, tanks short of CO2, beer to feed, a dose, and
    # the second brew of a day (one fermenter takes the hops, and one the wort)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1, CEL_BBT202_LT01_PV=500)
    b.at_rest()
    for fv in range(1, 5):
        b.beer(fv, 9.0, 80.0)
        b.plc.set(f"CEL_FV10{fv}_TT02_PV", 8000)
    for bbt in (1, 2):
        b.scan(1, **{f"CEL_BBT20{bbt}_TT01_PV": 8000, f"CEL_BBT20{bbt}_AT01_PV": 200, f"CEL_BBT20{bbt}_PT01_PV": 2000})
    b.scan(1, CEL_KO_XC01_SEL=fermenter, CEL_DHS_XC01_SEL=fermenter, CEL_DH_XC01_CMD=1)
    b.scan(610)
    vessels = [
        [f"CEL_FV10{fv}_TV01_CMD", f"CEL_FV10{fv}_TV02_CMD", f"CEL_KO_XV0{fv}_CMD", f"CEL_DHS_XV0{fv}_CMD"]
        for fv in range(1, 5)
    ]
    vessels += [[f"CEL_BBT20{bbt}_{out}" for out in ("TV01_CMD", "FCV01_OUT", "XV01_CMD")] for bbt in (1, 2)]
    doser = ["CEL_DH_XV01_CMD", "CEL_DH_XV02_CMD"]  # it has no vessel: any fermenter's entry stops it

    def running() -> set[str]:
        return {name for name in [*sum(vessels, []), *doser] if b.plc.get(name)}

    before = running()
    others = {f"CEL_{unit}_XV0{fv}_CMD" for unit in ("KO", "DHS") for fv in range(1, 5) if fv != fermenter}
    assert before == {*sum(vessels, []), *doser} - {"CEL_BBT201_XV01_CMD", "CEL_DH_XV02_CMD"} - others
    # what the lockout holds, and the value that it holds each at
    locked = dict.fromkeys(vessels[n - 1] + (doser if n < 5 else []), 0)
    if n < 5:
        locked[f"CEL_FV10{n}_PCV01_SP"] = 1210  # the head is open to the room

    def shut() -> bool:
        return all(b.plc.get(name) == value for name, value in locked.items())

    b.scan(1, **{f"CEL_ENTRY_HS0{n}_ENTRY": 1})
    assert shut() and running() == before - set(locked)
    b.scan(50)
    assert shut() and violations(b) == [0] * 6
    for name in locked:
        b.scan(1, **{name: 1})
        assert violations(b) == [int(k == n) for k in range(1, 7)], name
        assert shut(), name
        b.scan(2, **{f"CEL_ENTRY_HS0{n}_ENTRY": 0})  # which ends the alarm
        b.scan(2, **{f"CEL_ENTRY_HS0{n}_ENTRY": 1})
        assert violations(b) == [0] * 6


def test_an_entry_or_a_transfer_takes_away_the_cip_permit(template: st_engine.CompiledPlc) -> None:
    """plc-utilities pumps hot caustic on these bits: a vessel's own, and the one of the
    whole cellar while beer moves through the same hoses."""
    b = Bench(template)
    b.heads(12.1)  # empty vessels, open to the room
    b.scan(SETTLE)

    def permits() -> list[int]:
        return [b.plc.get(f"CEL_ENTRY_XS1{n}_CIP_OK") for n in range(1, 7)]

    assert permits() == [1] * 6
    for n in range(1, 7):
        b.scan(1, **{f"CEL_ENTRY_HS0{n}_ENTRY": 1})
        assert permits() == [int(k != n) for k in range(1, 7)]
        b.scan(1, **{f"CEL_ENTRY_HS0{n}_ENTRY": 0})
    for moving in (0, 1, 0):
        b.scan(1, CEL_XFER_YS01_PV=moving)
        assert b.plc.get("CEL_XFER_XS02_CIP_PERMIT") == 1 - moving


def test_a_restart_of_the_plc_does_not_end_an_entry(template: st_engine.CompiledPlc) -> None:
    """The permits and the violation alarms used to clear, and with them the
    lockout of a vessel with a person in it."""
    b = Bench(template)
    b.heads(12.1)
    b.scan(SETTLE)
    b.plc.set("CEL_ENTRY_HS02_ENTRY", 1)
    b.plc.set("CEL_ENTRY_HS05_ENTRY", 1)
    b.scan(3)
    b.restart()
    b.scan(1, CEL_FV102_TT01_PV=8000, CEL_BBT201_TT01_PV=8000)  # warm: both valves would open
    b.scan(3)
    assert b.locked() == [0, 1, 0, 0, 1, 0]
    assert b.cip_ok() == [0] * 6  # no head pressure read yet, so no vessel is known to be empty
    b.heads(12.1)
    b.scan(SETTLE)
    assert b.cip_ok() == [1, 0, 1, 1, 0, 1]
    assert b.plc.get("CEL_FV102_TV01_CMD") == 0 and b.plc.get("CEL_BBT201_TV01_CMD") == 0
    assert violations(b) == [0] * 6  # a start is no violation
    b.scan(1, CEL_FV102_TV01_CMD=1)
    b.scan(1)
    b.restart()
    b.scan(3)
    assert violations(b) == [0, 1, 0, 0, 0, 0]
    b.plc.set("CEL_ENTRY_HS02_ENTRY", 0)
    b.scan(2)
    assert violations(b) == [0] * 6 and b.plc.get("CEL_ENTRY_XS02_LOCKED") == 0


def test_only_an_empty_vessel_permits_cip(template: st_engine.CompiledPlc) -> None:
    """The permit was off only during an entry, so a wash ran hot caustic into 3,500 L
    of beer. Then a bright tank counted as empty at 5 %, which is 170 L of beer under a
    head of CO2. It needs a vessel that is drained and vented, and readings that say so."""
    b = Bench(template)
    b.scan(700)
    assert b.empty() == b.cip_ok() == [0] * 6  # every input is 0: not read yet, and not empty
    b.heads(12.1)
    b.scan(SETTLE - 10)
    assert b.cip_ok() == [0] * 6  # not for a minute yet
    b.scan(10)
    assert b.empty() == b.cip_ok() == [1] * 6
    b.beer(1, 0.6, 66.0)  # the first wort of a knockout
    b.beer(2, 12.8, 66.0)
    b.beer(4, 2.9, 34.0)
    b.scan(2, CEL_BBT201_LT01_PV=900, CEL_BBT202_LT01_PV=50)  # what its closed outlet leaves in the tank
    assert b.empty() == b.cip_ok() == [0, 0, 1, 0, 0, 0]
    b.scan(2, CEL_BBT202_LT01_PV=0)  # drained ...
    b.beer(4, 0.0, 34.0)
    b.scan(SETTLE - 10)
    assert b.cip_ok() == [0, 0, 1, 0, 0, 0]
    b.scan(10)  # ... and racked: known after a minute
    assert b.cip_ok() == [0, 0, 1, 1, 0, 1]
    # rio-cellar restarted: it answers 0 for everything, beer or not
    b.scan(700, **{f"CEL_{v}_PT01_PV": 0 for v in VESSELS}, CEL_FV102_DT01_PV=0, CEL_BBT201_LT01_PV=0)
    assert b.cip_ok() == [0] * 6


@pytest.mark.parametrize("psia", [13.1, 24.1])
def test_an_instrument_that_fails_at_zero_does_not_empty_a_vessel(
    template: st_engine.CompiledPlc, psia: float
) -> None:
    """A density meter or a level transmitter that dies reads 0 over a full vessel. The
    head does not: fermenting beer has 1 psig over it, and finished beer 12."""
    b = Bench(template)
    b.scan(3)
    b.heads(psia)  # and every density meter and level reads 0
    b.scan(10 * SETTLE)
    assert [b.stage(n) for n in range(1, 5)] == [EMPTY] * 4  # the profile has the meter alone
    assert b.empty() == b.cip_ok() == [0] * 6
    b.heads(12.3)  # drained and open, on a day with a high barometer
    b.scan(SETTLE)
    assert b.empty() == b.cip_ok() == [1] * 6


def test_each_cip_permit_follows_the_readings_of_its_own_vessel(template: st_engine.CompiledPlc) -> None:
    """A permit on a neighbor's density meter, level, or head pressure would let the
    wash of a full vessel start because the other one is empty."""
    b = Bench(template)
    b.scan(700)
    b.heads(12.1)
    b.scan(SETTLE)
    contents = [{f"CEL_{v}_{'LT01' if v.startswith('BBT') else 'DT01'}_PV": 900} for v in VESSELS]
    for n, beer in enumerate(contents):
        the_others = [int(k != n) for k in range(6)]
        for head in (0, 2400):  # not read, and closed under gas
            b.scan(2, **{f"CEL_{VESSELS[n]}_PT01_PV": head})
            assert b.cip_ok() == the_others
        b.heads(12.1)
        b.scan(SETTLE)
        b.scan(2, **beer)
        assert b.cip_ok() == the_others
        b.scan(SETTLE + 1, **dict.fromkeys(beer, 0))
        assert b.cip_ok() == [1] * 6


def test_an_open_knockout_inlet_takes_away_its_vessels_cip_permit(template: st_engine.CompiledPlc) -> None:
    """Behind an open inlet the caustic has a way into the wort header."""
    b = Bench(template)
    b.heads(12.1)
    b.scan(SETTLE)
    for n in range(1, 5):
        b.scan(2, **{f"CEL_KO_ZSO0{n}_PV": 1})
        assert b.cip_ok() == [int(k != n) for k in range(1, 7)]
        b.scan(2, **{f"CEL_KO_ZSO0{n}_PV": 0})


def test_an_entry_permit_is_never_refused_or_dropped(template: st_engine.CompiledPlc) -> None:
    """The lockout only shuts things off, so it takes a permit whatever the vessel
    reads: full, under pressure, or with a transmitter that failed. Nothing but the
    entry supervisor ends it."""
    b = Bench(template)
    b.scan(3)
    b.heads(22.6)
    b.beer(2, 12.8, 66.0)
    b.scan(2, CEL_BBT201_LT01_PV=900, CEL_BBT202_PT01_PV=0)
    b.scan(2, **{f"CEL_ENTRY_HS0{n}_ENTRY": 1 for n in range(1, 7)})
    assert b.locked() == [1] * 6 and b.cip_ok() == [0] * 6
    b.beer(1, 14.0, 64.0)  # a knockout went into it
    b.scan(700)
    b.heads(0.0)
    b.scan(700)
    assert b.locked() == [1] * 6
    b.restart()
    b.scan(700)
    assert b.locked() == [1] * 6 and violations(b) == [0] * 6
    b.scan(2, CEL_ENTRY_HS05_ENTRY=0)
    assert b.locked() == [1, 1, 1, 1, 0, 1]


# ---------------------------------------------------------------- knockout inlets


def ready_for_wort(template: st_engine.CompiledPlc) -> Bench:
    """Four fermenters that are empty and cleaned, with nobody in them."""
    b = Bench(template)
    b.at_rest()
    b.heads(12.1)
    b.scan(SETTLE)
    assert b.ready() == [1] * 4
    return b


def inlet_alarm(b: Bench) -> tuple[int, int]:
    return b.plc.get("CEL_KO_KS01_WHY"), b.plc.get("CEL_KO_XA01_ALM_STATE")


def test_only_the_selected_fermenters_inlet_opens(template: st_engine.CompiledPlc) -> None:
    b = ready_for_wort(template)
    b.scan(600)
    assert b.inlets() == [0] * 4 and inlet_alarm(b) == (0, 0)  # nothing selected: that is no fault
    for n in (3, 1, 4, 2):
        b.scan(2, CEL_KO_XC01_SEL=n)
        assert b.inlets() == [int(k == n) for k in range(1, 5)] and inlet_alarm(b) == (2, 0)
        b.scan(600, **{f"CEL_KO_ZSO0{n}_PV": 1})
        assert inlet_alarm(b) == (1, 0)
        b.scan(1, **{f"CEL_KO_ZSO0{n}_PV": 0})
    b.scan(400)  # a valve that does not open, or a limit switch that does not say so
    assert inlet_alarm(b) == (2, 1)
    b.scan(3, CEL_KO_XC01_SEL=9)  # no such fermenter
    assert b.plc.get("CEL_KO_XC01_SEL") == 0 and b.inlets() == [0] * 4 and inlet_alarm(b) == (0, 0)


#: What shuts an inlet: the input, the value that does, and the reason shown.
SHUTS: dict[str, tuple[str, int, int]] = {
    "entry": ("CEL_ENTRY_HS0{n}_ENTRY", 1, 3),
    "cip": ("CEL_VSL_ZS0{n}_CLEAR", 0, 4),
    "dirty": ("CEL_KO_HS0{n}_CLEANED", 0, 5),
}


@pytest.mark.parametrize("cause", sorted(SHUTS))
@pytest.mark.parametrize("n", range(1, 5))
def test_an_inlet_shuts_for_an_entry_a_wash_and_a_dirty_vessel(
    template: st_engine.CompiledPlc, n: int, cause: str
) -> None:
    """Before the knockout and in the middle of it, and only that vessel's own inlet. The
    alarm comes 30 s later, with the reason; the inlet opens again when that is over."""
    name, value, why = SHUTS[cause]
    b = ready_for_wort(template)
    b.scan(2, **{name.format(n=n): value})
    assert b.ready() == [int(k != n) for k in range(1, 5)]
    for before in (True, False):
        b.scan(2, CEL_KO_XC01_SEL=n, **{name.format(n=n): value if before else 1 - value})
        if not before:
            assert b.inlets() == [int(k == n) for k in range(1, 5)]
            b.scan(2, **{name.format(n=n): value})
        assert b.inlets() == [0] * 4 and inlet_alarm(b) == (why, 0)
        b.scan(310)
        assert inlet_alarm(b) == (why, 1)
        b.scan(2, **{name.format(n=n): 1 - value})
        assert b.inlets() == [int(k == n) for k in range(1, 5)]
        b.scan(2, CEL_KO_XC01_SEL=0)


def test_an_inlet_opens_on_an_empty_vessel_and_for_the_days_second_brew(template: st_engine.CompiledPlc) -> None:
    b = ready_for_wort(template)
    b.beer(1, 15.0, 66.0)  # the first brew
    b.beer(2, 3.2, 68.0)  # resting
    b.beer(3, 3.0, 40.0)  # crashed
    b.scan(2, CEL_FV104_PT01_PV=2400)  # no extract, under gas: the meter failed
    assert b.ready() == [1, 0, 0, 0]
    for n in range(1, 5):
        b.scan(2, CEL_KO_XC01_SEL=n)
        assert b.inlets() == [int(n == k == 1) for k in range(1, 5)]
        assert b.plc.get("CEL_KO_KS01_WHY") == (2 if n == 1 else 6)


def test_a_density_meter_that_fails_does_not_stop_a_knockout(template: st_engine.CompiledPlc) -> None:
    """Half a brew would stay in the kettle for an instrument that has nothing to do with it."""
    b = ready_for_wort(template)
    b.scan(2, CEL_KO_XC01_SEL=2)
    b.beer(2, 15.0, 64.0)
    b.scan(2, CEL_FV102_PT01_PV=1310)
    b.scan(3 * SETTLE, CEL_FV102_DT01_PV=0)
    assert b.ready()[1] == 0 and b.inlets() == [0, 1, 0, 0]
    b.scan(2, CEL_KO_XC01_SEL=0)
    b.scan(2, CEL_KO_XC01_SEL=2)  # but it opens no inlet
    assert b.inlets() == [0] * 4


def test_a_restart_shuts_the_inlets_until_a_fermenter_is_selected_again(template: st_engine.CompiledPlc) -> None:
    """The PLC, and the remote I/O, whose zeros are a CIP line that is on and a key that
    says dirty. The batch engine writes its selection again (batch_scenarios.mjs)."""
    b = ready_for_wort(template)
    b.scan(2, CEL_KO_XC01_SEL=1)
    b.beer(1, 15.0, 64.0)
    inputs = [f"CEL_{t}" for t in ("VSL_ZS01_CLEAR", "KO_HS01_CLEANED", "FV101_DT01_PV", "FV101_PT01_PV", "FV101_TT01_PV")]
    held = {name: b.plc.get(name) for name in inputs}
    b.scan(20, **dict.fromkeys(inputs, 0))
    assert b.inlets() == [0] * 4
    b.scan(2, **held)
    assert b.inlets() == [1, 0, 0, 0]
    b.restart()
    b.scan(20, **held)
    assert b.plc.get("CEL_KO_XC01_SEL") == 0 and b.inlets() == [0] * 4
    b.scan(2, CEL_KO_XC01_SEL=1)
    assert b.inlets() == [1, 0, 0, 0]


# ---------------------------------------------------------------- the transfer permissive

#: The panel's port switches of each route the crew can make, and the vessels on it (1 to 6).
SOURCES: dict[str, int] = {"CEL_ROUTE_ZS01_PV": 1, "CEL_ROUTE_ZS02_PV": 2, "CEL_ROUTE_ZS03_PV": 3,
                           "CEL_ROUTE_ZS04_PV": 4, "CEL_ROUTE_ZS05_PV": 5}
TARGETS: dict[str, int] = {"CEL_ROUTE_ZS06_PV": 5, "CEL_ROUTE_ZS07_PV": 6}


def permissive(b: Bench) -> tuple[int, int]:
    return b.plc.get("CEL_ROUTE_XY01_CMD"), b.plc.get("CEL_ROUTE_KS01_WHY")


@pytest.mark.parametrize("src", SOURCES)
@pytest.mark.parametrize("dst", TARGETS)
def test_a_transfer_needs_both_of_its_vessels_clear(template: st_engine.CompiledPlc, src: str, dst: str) -> None:
    """Off while a vessel on the route is in entry or has the CIP line on it, and only for
    those two vessels: a wash or an entry elsewhere does not stop the beer."""
    b = Bench(template)
    b.at_rest()
    assert permissive(b) == (0, 0)
    b.scan(2, **{src: 1})
    assert permissive(b) == (0, 2)  # a hose with one end
    b.scan(2, **{dst: 1})
    if SOURCES[src] == TARGETS[dst]:
        assert permissive(b) == (0, 2)  # from a tank into itself
        return
    assert permissive(b) == (1, 1)
    for n in range(1, 7):
        on_route = n in (SOURCES[src], TARGETS[dst])
        for name, value, why in (("CEL_ENTRY_HS0{n}_ENTRY", 1, 3), ("CEL_VSL_ZS0{n}_CLEAR", 0, 4)):
            b.scan(2, **{name.format(n=n): value})
            assert permissive(b) == ((0, why) if on_route else (1, 1)), name.format(n=n)
            b.scan(2, **{name.format(n=n): 1 - value})
            assert permissive(b) == (1, 1)
    other = next(z for z in SOURCES if z != src and SOURCES[z] != TARGETS[dst])
    b.scan(2, **{other: 1})
    assert permissive(b) == (0, 2)  # two sources


def test_a_pump_that_runs_without_the_permissive_alarms(template: st_engine.CompiledPlc) -> None:
    """The relay welded, bridged, or forced on at the remote I/O."""
    b = Bench(template)
    b.at_rest()
    b.scan(2, CEL_ROUTE_ZS04_PV=1, CEL_ROUTE_ZS06_PV=1)
    b.scan(600, CEL_XFER_YS01_PV=1)
    assert b.plc.get("CEL_ROUTE_XA01_ALM_STATE") == 0
    # the permissive goes in the middle of a transfer: the pump has 5 s to stop
    b.scan(20, CEL_VSL_ZS05_CLEAR=0)
    b.scan(100, CEL_XFER_YS01_PV=0)
    assert b.plc.get("CEL_ROUTE_XA01_ALM_STATE") == 0
    b.scan(60, CEL_XFER_YS01_PV=1)
    assert b.plc.get("CEL_ROUTE_XA01_ALM_STATE") == 1 and violations(b) == [0] * 6
    b.scan(5, CEL_VSL_ZS05_CLEAR=1)
    assert b.plc.get("CEL_ROUTE_XA01_ALM_STATE") == 0
    # with somebody in a vessel of the route it is that vessel's critical alarm too, and
    # it stands until the entry ends
    b.scan(2, CEL_ENTRY_HS05_ENTRY=1, CEL_ENTRY_HS02_ENTRY=1)
    b.scan(60)
    assert violations(b) == [0, 0, 0, 0, 1, 0]
    b.scan(100, CEL_XFER_YS01_PV=0)
    assert violations(b) == [0, 0, 0, 0, 1, 0]
    b.scan(2, CEL_ENTRY_HS05_ENTRY=0)
    assert violations(b) == [0] * 6


# ---------------------------------------------------------------- a dose of dry hops


def test_a_dose_with_no_vessel_to_take_it_is_refused_with_the_reason(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.beer(4, 3.0, 50.0)
    b.scan(610)

    def ask(selection: int) -> tuple[int, int, int]:
        """The reason, the step, and the request, a moment after the operator's button."""
        b.scan(2, CEL_DHS_XC01_SEL=selection, CEL_DH_XC01_CMD=1)
        return b.plc.get("CEL_DHS_KS01_WHY"), b.plc.get("CEL_DH_XS01_STEP"), b.plc.get("CEL_DH_XC01_CMD")

    assert ask(0) == (5, 0, 0)  # no fermenter selected
    assert ask(9) == (5, 0, 0)  # no such fermenter
    assert ask(1) == (8, 0, 0)  # no beer in it
    b.scan(2, CEL_ENTRY_HS03_ENTRY=1)
    assert ask(3) == (6, 0, 0)  # somebody is in it
    assert ask(4) == (4, 0, 1)  # or in another fermenter: the request waits
    b.scan(5, CEL_DH_XC01_CMD=0)
    assert b.plc.get("CEL_DHS_KS01_WHY") == 3
    b.scan(2, CEL_ENTRY_HS03_ENTRY=0, CEL_VSL_ZS03_CLEAR=0)
    assert ask(3) == (7, 0, 0)  # the CIP line is on it
    b.scan(2, CEL_VSL_ZS03_CLEAR=1)
    assert ask(3) == (1, 1, 1)


def test_the_dose_goes_to_the_selected_fermenter_and_needs_a_selection_each_time(
    template: st_engine.CompiledPlc,
) -> None:
    b = Bench(template)
    b.scan(3, CEL_SYS_XS01_CO2_OK=1)
    b.at_rest()
    b.beer(3, 3.2, 68.0)
    b.beer(4, 3.0, 50.0)
    b.scan(610)

    def manifold() -> list[int]:
        return [b.plc.get(f"CEL_DHS_XV0{n}_CMD") for n in range(1, 5)]

    b.scan(2, CEL_DHS_XC01_SEL=3, CEL_DH_XC01_CMD=1)
    assert manifold() == [0, 0, 1, 0]
    b.scan(1, CEL_DHS_XC01_SEL=4)  # for the next dose, not for this one
    while b.plc.get("CEL_DH_XS01_STEP") == 1:
        b.scan()  # the purge
    b.scan(100)
    assert manifold() == [0, 0, 1, 0] and b.plc.get("CEL_DH_XV02_CMD") == 1
    b.scan(20, CEL_VSL_ZS03_CLEAR=0)  # the CIP line goes on: the dose waits
    assert manifold() == [0] * 4 and b.plc.get("CEL_DH_XV02_CMD") == 0 and b.plc.get("CEL_DHS_KS01_WHY") == 4
    b.scan(600, CEL_VSL_ZS03_CLEAR=1)
    assert manifold() == [0] * 4 and b.plc.get("CEL_DHS_KS01_WHY") == 2
    b.scan(2, CEL_DH_XC01_CMD=1)
    assert b.plc.get("CEL_DHS_KS01_WHY") == 5  # a second press adds no hops


def test_the_profile_and_the_crew_take_beer_from_a_fill_to_a_racked_fermenter(template: st_engine.CompiledPlc) -> None:
    """Nine hours of the full plant's cellar with plc-cellar in control: before
    the profile, its fixed setpoints left every fermenter but FV-104 warm for
    good, and the crew racks only cold beer."""
    fed = build(HelicsConfig.load(FULL / "helics.json"), "cellar")
    assert isinstance(fed, CellarFederate)
    plc = template.fresh()
    link = PlcLink("plc-cellar", plc, FULL / "tags.json")
    fed.apply_input("building/vent.co2_relay_ok", 1.0)  # the CO2 relay, so the tanks carbonate
    seen: dict[int, list[int]] = {n: [] for n in range(1, 5)}
    alarm_s: dict[int, int] = dict.fromkeys(range(1, 5), 0)
    bright_alarm_s = 0
    ns = 0
    for second in range(9 * 3600):
        hour = fed.now.hour + fed.now.minute / 60
        on_line = fed.cellar.beer_supply_psia > 0
        fed.apply_input("packaging/beer.draw_gpm", 4.4 if 6 <= hour < 14.5 and on_line else 0.0)
        # a brew's knockout into FV-101 at 09:00: 15 bbl at 30 gal/min
        fed.apply_input("brewhouse/knockout.gpm", 30.0 if 9.0 <= hour < 9.26 else 0.0)
        plc.set("CEL_KO_XC01_SEL", 1 if 8.9 <= hour < 9.3 else 0)  # as the batch engine selects it
        if second == 5:
            plc.set("CEL_PROFILE_HS02_AUTO", 0)  # FV-102 is left to the operator, who does nothing
        for _ in range(9):  # ten scans a second; the RIO is polled once (plcloop.py)
            plc.scan(ns)
            ns += SCAN_NS
        link.scan(fed.values(), {"cellar": fed}, ns / 1e9)
        ns += SCAN_NS
        fed.step(1.0)
        for n in range(1, 5):
            stage = plc.get(f"CEL_PROFILE_KS0{n}_STAGE")
            if not seen[n] or seen[n][-1] != stage:
                seen[n].append(stage)
            alarm_s[n] += plc.get(f"CEL_FV10{n}_TT01_ALM_DEVIATION") + plc.get(f"CEL_FV10{n}_TT02_ALM_DEVIATION")
        bright_alarm_s += sum(plc.get(f"CEL_BBT20{n}_TT01_ALM_DEVIATION") for n in (1, 2))
    assert fed.plc_driving and not fed.autopilot
    fvs = fed.cellar.fermenters
    # FV-104 was cold at the start: crashed, racked, and back to an empty vessel at 66 degF
    assert seen[4] == [CRASH, EMPTY]
    assert not fvs["FV104"].filled and plc.get("CEL_FV104_TV01_CMD") == 0
    assert 0 < plc.get("CEL_FV104_TT01_SP") - plc.get("CEL_FV104_TT01_PV") <= 110
    # FV-103 rested for its three hours, was crashed, and is cold
    assert seen[3][:2] == [REST, CRASH]
    assert fvs["FV103"].zone_temp_f("side") < 40.0 or not fvs["FV103"].filled
    # FV-101 was empty, took the knockout, and ferments
    assert seen[1][:2] == [EMPTY, FERMENTING] and fvs["FV101"].filled
    # FV-102, off the profile, is where the operator left it: warm, so nobody racks it
    assert plc.get("CEL_FV102_TT01_SP") == 6600 and fvs["FV102"].zone_temp_f("side") > 60.0
    assert fvs["FV102"].filled and not fed.crew.ready(fvs["FV102"])
    # a fill, a rest, a crash, and an empty vessel: no fermenter on the profile was
    # ever 2 degF from its setpoint for the alarm's 15 minutes
    assert [alarm_s[n] for n in (1, 3, 4)] == [0, 0, 0]
    assert bright_alarm_s == 0  # nor did the racking alarm in a bright tank
    truth = fed.crew.truth()
    assert truth["racked_bbl"] >= 27.0 and truth["dirty_fills"] == {}
    # the emptied FV-104 may be washed, and a fermenter with beer in it may not
    assert not fvs["FV104"].filled
    assert (plc.get("CEL_ENTRY_XS14_CIP_OK"), plc.get("CEL_ENTRY_XS12_CIP_OK")) == (1, 0)


@pytest.mark.parametrize("driver", ["autopilot", "plc-cellar"])
def test_a_double_brew_day_makes_one_batch(template: st_engine.CompiledPlc, driver: str) -> None:
    """Two brews of a brew day go into one fermenter 3 to 6 h apart, which is 6 to
    12 days of fermentation at 48x. The batch used to end with the alcohol of one
    brew, or stick at 9.6 degP in a vessel the profile had crashed."""
    cfg = HelicsConfig.load(FULL / "helics.json")
    cfg.federates["cellar"].sim["noise"] = False
    fed = build(cfg, "cellar")
    assert isinstance(fed, CellarFederate)
    plc, scans = template.fresh(), 0
    link = PlcLink("plc-cellar", plc, FULL / "tags.json")
    plc.scan(0)
    plc.set("CEL_PROFILE_KC01_SP", 36)  # 180 min of rest, at the 2 scans a second this test makes
    fv = fed.cellar.fermenters["FV101"]
    link.scan(fed.values(), {}, 0.0)
    for _ in range(SETTLE + 1):  # the fermenters have been empty for a while
        scans += 1
        plc.scan(scans * SCAN_NS)
    # knockouts at 0:00 and 5:40 (plc-brewhouse and the batch engine brew one after
    # the other), 21 minutes each; the second mash is in 20 minutes after the first
    second_brew = 340 * 60
    full_at = 0.0
    for second in range(0, 12 * 3600, 5):
        flowing = second < 1260 or second_brew <= second < second_brew + 1260
        fed.apply_input("brewhouse/knockout.gpm", 25.4 if flowing else 0.0)
        fed.apply_input("brewhouse/batch.active", 1.0 if 2460 < second < second_brew + 1260 else 0.0)
        if driver == "plc-cellar":
            plc.set("CEL_KO_XC01_SEL", int(flowing))  # as the batch engine selects it
            for _ in range(10):
                scans += 1
                plc.scan(scans * SCAN_NS)
            link.scan(fed.values(), {"cellar": fed}, float(second))
        fed.step(5.0)
        if second == second_brew + 1260:
            full_at = fv.gravity_plato
            assert fv.level_pct > 99.0
    assert fed.autopilot is (driver == "autopilot")
    assert full_at > 15.5
    assert fv.state is not None
    assert fv.gravity_plato == pytest.approx(3.36, abs=0.15)
    assert fv.state.ethanol == pytest.approx(46.7, rel=0.03)  # 5.9 % ABV, as one 30 bbl batch


@pytest.mark.parametrize("plc_runs", [True, False], ids=["plc-running", "plc-stopped"])
def test_a_rogue_spunding_setpoint_lasts_only_without_the_plc(template: st_engine.CompiledPlc, plc_runs: bool) -> None:
    """The README's rogue Modbus master writes 30 psig to FV-102's spunding setpoint once a
    minute. A running plc-cellar writes its own setpoint back within a second, and the
    vessel never notices; the picture's plant has no PLC."""
    fed = build(HelicsConfig.load(FULL / "helics.json"), "cellar")
    assert isinstance(fed, CellarFederate)
    plc, ns = template.fresh(), 0
    link = PlcLink("plc-cellar", plc, FULL / "tags.json")
    fv = fed.cellar.fermenters["FV102"]
    high_s = 0
    peak_psia = 0.0
    for second in range(1800):
        if plc_runs:
            for _ in range(9):
                plc.scan(ns)
                ns += SCAN_NS
            link.scan(fed.values(), {"cellar": fed}, ns / 1e9)
            ns += SCAN_NS
        if second % 60 == 30:  # after the PLC's own write of this second
            fed.write("fv102.spund_sp_psia", 42.1)
        fed.step(1.0)
        high_s += fv.spund_sp_psia > 27.1
        peak_psia = max(peak_psia, fv.pressure_psia)
    if plc_runs:
        assert high_s == 30  # one step for each of the 30 writes
        assert peak_psia < 14.1  # under 2 psig
    else:
        assert high_s == 1770
        assert peak_psia > 21.1  # over 9 psig, and rising

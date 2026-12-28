"""Beer moving through the cellar: transfers, the crew's hand work, the beer line
to the filler, and the knockout that keeps to one fermenter (crew.py, cellar.py)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cherrymountain_sim.carbonation import BrightTank, equilibrium_volumes
from cherrymountain_sim.cellar import (
    BREWS_PER_FV,
    FILL_RESERVE_S,
    LITERS_PER_BBL,
    RACK_CO2_KEPT,
    Cellar,
    Fermenter,
    InitialState,
    Transfer,
)
from cherrymountain_sim.crew import CellarCrew, CrewSettings
from cherrymountain_sim.federate import CellarFederate, HelicsConfig, build
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.packaging import (
    BOTTLES_PER_BBL,
    STOP_SUPPLY,
    STOP_UTILITY,
    PackagingFederate,
)
from cherrymountain_sim.packml import State
from cherrymountain_sim.timebase import TimeBase
from cherrymountain_sim.utilities import GLYCOL_CP, UtilitiesFederate

FULL: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
CI: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "ci" / "helics.json"
FVS: list[str] = ["FV101", "FV102", "FV103", "FV104"]
BBL: float = LITERS_PER_BBL
#: A fermenter a day into its crash, cold: ready to rack.
READY: InitialState = InitialState(phase="fermenting", sim_hours=264, temp_f=34, spund_sp_psig=12.0)


def cellar(**initial: InitialState) -> Cellar:
    """Four fermenters and two bright tanks; what ``initial`` leaves out is empty."""
    # No time compression: an hour of these tests is an hour of fermentation too.
    return Cellar(FVS, tb=TimeBase(compression=1.0), initial=initial, bbts=["BBT201", "BBT202"])


class Hands:
    """A cellar and its crew, stepped a second at a time."""

    def __init__(self, cel: Cellar, **settings: float | bool | str) -> None:
        self.cellar = cel
        self.crew = CellarCrew(cel, CrewSettings.model_validate(settings))
        self.t = 0.0
        self.powered = True
        self.jobs: list[str] = []

    def run(self, minutes: float) -> None:
        for _ in range(round(minutes * 60)):
            before = self.crew.job
            self.crew.step(self.t, self.powered)
            job = self.crew.job
            if job is not None and before is None:
                self.jobs.append(f"{job.kind} {job.src}")
            self.cellar.step(1.0)
            self.t += 1.0


# ---------------------------------------------------------------- transfers


def test_a_transfer_moves_beer_at_the_pumps_rate_and_stops_when_the_source_is_dry() -> None:
    cel = cellar(BBT201=InitialState(phase="carbonating", temp_f=36, level_pct=50, co2_vol=2.5))
    src, dst = cel.bbts["BBT201"], cel.bbts["BBT202"]
    head = dst.pressure_psia
    cel.transfer = Transfer(src="BBT201", dst="BBT202", gpm=30.0)
    cel.step(60.0)
    assert cel.transfer_gpm == pytest.approx(30.0)
    assert dst.liquid_l == pytest.approx(30.0 * 3.78541) and not cel.transfer.done
    for _ in range(40):
        cel.step(60.0)
    assert cel.transfer.done and cel.transfer_gpm == 0.0
    assert cel.transfer.moved_l == pytest.approx(15 * BBL)
    assert dst.liquid_l == pytest.approx(15 * BBL) and src.liquid_l == 0.0
    # the beer arrives with its CO2 (less what an empty tank's low head lets out
    # while it fills) and its temperature, against the tank's head
    assert 2.3 < dst.co2_vol <= 2.5
    assert dst.temp_f == pytest.approx(36.0, abs=1.0)
    assert head <= dst.pressure_psia < head + 3.0  # the gas the beer lets out
    # an emptied tank is dirty and holds no dissolved gas
    assert not src.clean and src.co2_vol == 0.0


def test_a_transfer_stops_when_the_destination_is_full() -> None:
    cel = cellar(
        BBT201=InitialState(phase="carbonating", temp_f=34, level_pct=90, co2_vol=2.6),
        BBT202=InitialState(phase="serving", temp_f=34, level_pct=40, co2_vol=2.6),
    )
    cel.env.beer_draw_gpm = 0.0
    cel.transfer = Transfer(src="BBT201", dst="BBT202", gpm=30.0)
    for _ in range(40):
        cel.step(60.0)
    assert cel.transfer.done
    assert cel.bbts["BBT202"].level_pct == pytest.approx(100.0)
    assert cel.bbts["BBT201"].level_pct == pytest.approx(30.0)
    assert cel.bbts["BBT201"].clean  # it still holds beer


def test_racking_leaves_the_yeast_and_keeps_part_of_the_beers_gas() -> None:
    cel = cellar(FV104=READY)
    fv, bbt = cel.fermenters["FV104"], cel.bbts["BBT201"]
    gas = RACK_CO2_KEPT * equilibrium_volumes(fv.zone_temp_f("cone"), fv.pressure_psia)
    cel.transfer = Transfer(src="FV104", dst="BBT201", gpm=30.0, leave_l=2.0 * BBL)
    for _ in range(40):
        cel.step(60.0)
    assert cel.transfer.done
    assert fv.liquid_l == pytest.approx(2.0 * BBL) and fv.filled  # not dumped yet
    assert bbt.liquid_l == pytest.approx(28.0 * BBL)
    assert 1.0 < bbt.co2_vol < 2.6 and bbt.co2_vol == pytest.approx(gas, abs=0.15)
    assert fv.dump() == pytest.approx(2.0 * BBL)
    assert not fv.filled and fv.gravity_plato == 0.0 and fv.level_pct == 0.0
    assert not fv.clean and fv.age_h == 0.0


def test_a_tank_takes_no_more_than_its_room() -> None:
    bbt = BrightTank("BBT201", phase="carbonating", level_pct=95, co2_vol=2.0)
    assert bbt.receive(10 * BBL, 34.0, 2.0) == pytest.approx(1.5 * BBL)
    assert bbt.receive(1.0, 34.0, 2.0) == 0.0
    assert bbt.draw(100 * BBL) == pytest.approx(30 * BBL)
    assert bbt.draw(1.0) == 0.0


# ---------------------------------------------------------------- the crew


def test_the_transfer_pump_stops_without_power_and_goes_on_after() -> None:
    """The pump racked beer at 30 gal/min through an outage of its bus."""
    h = Hands(cellar(FV104=READY, BBT202=InitialState(phase="serving", level_pct=70, co2_vol=2.6)))
    h.run(20)
    fv = h.cellar.fermenters["FV104"]
    assert h.crew.pumping and h.cellar.transfer_gpm == pytest.approx(30.0)
    left = fv.liquid_l
    h.powered = False
    h.run(30)
    assert not h.crew.pumping and h.cellar.transfer_gpm == 0.0
    assert fv.liquid_l == left and h.crew.route_set  # the hoses stay where they are
    h.powered = True
    h.run(1)
    assert h.crew.pumping and fv.liquid_l < left
    h.run(40)
    assert not fv.filled and h.crew.truth()["racked_bbl"] == pytest.approx(27.9, abs=0.05)


def test_the_crew_racks_a_ready_fermenter_dumps_it_and_cleans_it() -> None:
    h = Hands(cellar(FV104=READY, BBT202=InitialState(phase="serving", level_pct=70, co2_vol=2.6)))
    assert h.crew.ready(h.cellar.fermenters["FV104"])
    h.run(5)
    assert h.jobs == ["rack FV104"] and h.crew.job is not None and h.crew.job.stage == "setup"
    assert not h.crew.route_set and not h.crew.pumping and h.cellar.transfer is None
    h.run(10)
    assert h.crew.job.stage == "pump" and h.crew.route_set and h.crew.pumping
    assert h.cellar.transfer_gpm == pytest.approx(30.0)
    h.run(45)  # 27.9 bbl at 30 gal/min is 29 minutes
    fv = h.cellar.fermenters["FV104"]
    assert not fv.filled and not fv.clean
    assert h.jobs == ["rack FV104", "clean FV104"]
    assert h.cellar.bbts["BBT201"].level_pct == pytest.approx(93.0, abs=0.1)
    h.run(50)
    assert fv.clean and h.crew.job is None
    truth = h.crew.truth()
    assert truth["racked_bbl"] == pytest.approx(27.9, abs=0.05)
    assert truth["dumped_bbl"] == pytest.approx(2.1, abs=0.05)
    assert (truth["cleans"], truth["dirty"], truth["job"]) == (1, [], None)


def test_the_oldest_ready_fermenter_goes_first_and_the_next_waits_for_the_tank() -> None:
    older = READY.model_copy(update={"sim_hours": 300})
    h = Hands(cellar(FV102=READY, FV103=older))
    h.run(120)
    assert h.jobs == ["rack FV103", "clean FV103"]
    assert h.crew.truth()["ready_to_rack"] == ["FV102"]  # BBT-201 is full of FV-103's beer


def test_a_fermenter_that_is_not_cold_or_not_old_enough_is_left_alone() -> None:
    warm = READY.model_copy(update={"temp_f": 66})
    young = READY.model_copy(update={"sim_hours": 200})
    h = Hands(cellar(FV101=warm, FV102=young))
    for fv in h.cellar.fermenters.values():
        fv.set_valve("side", fv.unit == "FV102")
        fv.set_valve("cone", fv.unit == "FV102")
    h.run(30)
    assert h.jobs == [] and h.crew.truth()["ready_to_rack"] == []


def test_bright_beer_goes_to_the_filler_when_the_serving_tank_is_low() -> None:
    bright = InitialState(phase="carbonating", temp_f=34, level_pct=90, co2_vol=2.6)
    h = Hands(cellar(BBT201=bright, BBT202=InitialState(phase="serving", level_pct=30, co2_vol=2.6)))
    h.cellar.env.beer_draw_gpm = 4.0  # 9 bbl in the tank: 10 % after 47 minutes
    h.run(40)
    assert h.jobs == []  # not low yet
    h.run(20)
    assert h.jobs == ["to-filler BBT201"]
    h.run(60)
    assert h.jobs == ["to-filler BBT201", "clean BBT201"]
    assert h.cellar.bbts["BBT202"].level_pct > 60 and h.cellar.bbts["BBT201"].liquid_l == 0.0
    assert h.crew.truth()["to_filler_bbl"] == pytest.approx(27.0, abs=0.05)
    h.run(50)
    assert h.cellar.bbts["BBT201"].clean


def test_the_rest_of_the_conditioning_tank_goes_over_as_soon_as_it_fits() -> None:
    """93 % does not fit on top of 10 %, and a slow draw makes no room in the meantime. The
    rest kept the tank from the next racking until the serving tank was low again."""
    bright = InitialState(phase="carbonating", temp_f=34, level_pct=93, co2_vol=2.6)
    serving = InitialState(phase="serving", level_pct=10, co2_vol=2.6)
    h = Hands(cellar(FV104=READY, BBT201=bright, BBT202=serving))
    h.cellar.env.beer_draw_gpm = 0.3  # a pub on a good night: an hour for 2 % of the tank
    h.run(45)
    first, second = h.cellar.bbts["BBT201"], h.cellar.bbts["BBT202"]
    assert h.jobs == ["to-filler BBT201"] and h.crew.job is None  # it does not fit yet
    assert 1.0 < first.level_pct < 3.0 and second.level_pct > 99.0
    h.run(90)
    assert h.jobs[1:3] == ["to-filler BBT201", "clean BBT201"] and second.level_pct > 95.0
    h.run(100)
    assert h.jobs[3:] == ["rack FV104", "clean FV104"]
    assert not h.cellar.fermenters["FV104"].filled


def test_beer_that_is_not_bright_stays_in_the_conditioning_tank() -> None:
    flat = InitialState(phase="carbonating", temp_f=34, level_pct=90, co2_vol=1.8)
    h = Hands(cellar(BBT201=flat, FV104=READY))
    h.run(60)
    assert h.jobs == []  # nothing for the filler, and no room to rack into
    assert not h.crew.bright(h.cellar.bbts["BBT201"])


def test_the_conditioning_tank_is_cleaned_before_the_next_racking() -> None:
    h = Hands(cellar(FV104=READY))
    h.cellar.bbts["BBT201"].clean = False
    h.run(120)
    assert h.jobs == ["clean BBT201", "rack FV104", "clean FV104"]


def test_a_crew_that_is_off_does_nothing_and_the_ci_slice_has_no_tanks_to_work() -> None:
    h = Hands(cellar(FV104=READY), enabled=False)
    h.run(60)
    assert h.jobs == [] and h.cellar.fermenters["FV104"].filled
    assert h.crew.truth()["enabled"] is False
    fed = build(HelicsConfig.load(CI), "cellar")
    assert isinstance(fed, CellarFederate)
    assert fed.crew.serving is None and fed.crew.conditioning is None
    for _ in range(120):
        fed.step(1.0)
    assert fed.crew.job is None


def test_settings_the_crew_does_not_know_are_refused() -> None:
    with pytest.raises(ValueError, match="clean_minutes"):
        CrewSettings.model_validate({"clean_minutes": 30})


# ---------------------------------------------------------------- the knockout


def test_a_knockout_keeps_to_its_fermenter_and_the_overflow_goes_to_the_drain() -> None:
    """More wort than the fermenter holds used to be routed to the next empty
    one, where it would have started a batch of its own."""
    cel = cellar()
    cel.env.knockout_gpm = 60.0
    for _ in range(20):  # 1,200 gal: more than FV-101 holds
        cel.step(60.0)
    assert cel.knockout_target == "FV101"
    assert cel.fermenters["FV101"].level_pct == pytest.approx(100.0)
    assert not cel.fermenters["FV102"].filled
    assert cel.knockout_lost_l == pytest.approx(1200 * 3.78541 - 30 * BBL)
    cel.env.knockout_gpm = 0.0
    cel.step(60.0)
    cel.env.knockout_gpm = 60.0  # the next brew day starts a new knockout
    cel.step(60.0)
    assert cel.knockout_target == "FV102" and cel.fermenters["FV102"].filled


def knock_out(cel: Cellar, bbl: float, gpm: float = 60.0) -> None:
    """One brew's knockout of ``bbl`` barrels, and the minute after it."""
    cel.env.knockout_gpm = gpm
    for _ in range(round(bbl * 31.0 / gpm * 60)):
        cel.step(1.0)
    cel.env.knockout_gpm = 0.0
    cel.step(60.0)


def test_a_second_brew_brings_its_own_sugar_and_yeast() -> None:
    """The first brew's concentrations used to hold for the whole vessel, so wort
    that topped up fermented beer was fermented beer from the start."""
    cel = cellar()
    fv = cel.fermenters["FV101"]
    fv.receive(15 * BBL, 64.0)
    fv.advance_kinetics(200.0, 66.0)
    first = fv.state
    assert first is not None and fv.gravity_plato < 3.5 and first.ethanol > 45.0
    fv.dry_hop(2.0)
    dosed = fv.state
    assert dosed is not None
    fv.receive(15 * BBL, 64.0)
    mixed = fv.state
    assert mixed is not None
    wort = fv.cfg.wort
    assert mixed.ethanol == pytest.approx(first.ethanol / 2)
    assert mixed.sugar == pytest.approx((first.sugar + wort.fermentable) / 2)
    assert mixed.x_lag == pytest.approx((first.x_lag + 0.48 * fv.cfg.pitch_g_l) / 2)
    assert mixed.hop_extract == pytest.approx(dosed.hop_extract / 2)
    assert mixed.residual_offset == pytest.approx(dosed.residual_offset / 2)
    assert fv.age_h == pytest.approx(100.0)
    assert 9.0 < fv.gravity_plato < 10.5


def test_the_wort_ferments_at_the_strength_it_arrives_with() -> None:
    cel = cellar()
    weak, water, strong = (cel.fermenters[u] for u in ("FV101", "FV102", "FV103"))
    weak.receive(10 * BBL, 64.0, 10.0)
    assert weak.gravity_plato == pytest.approx(10.0, abs=0.05)
    water.receive(10 * BBL, 64.0, 0.0)
    strong.receive(10 * BBL, 64.0, 18.0)
    strong.receive(10 * BBL, 64.0, 14.0)
    assert strong.gravity_plato == pytest.approx(16.0, abs=0.05)
    for fv in (weak, water, strong):
        fv.advance_kinetics(200.0, 66.0)
    assert weak.gravity_plato == pytest.approx(10.0 * 3.1 / 16.1, abs=0.3)
    assert water.gravity_plato == pytest.approx(0.0, abs=0.01)
    assert water.state is not None and water.state.ethanol == 0.0
    assert strong.state is not None and weak.state is not None
    assert strong.state.ethanol > 1.4 * weak.state.ethanol > 30.0


def test_hot_wort_kills_the_yeast_it_is_pitched_with() -> None:
    """A knockout with no cooling (178 degF) used to arrive at 64 degF, and then
    to ferment at the kinetics' upper temperature limit."""
    cel = cellar()
    cel.env.knockout_f = 178.0
    knock_out(cel, 15.0)
    fv = cel.fermenters["FV101"]
    assert fv.zone_temp_f("side") == pytest.approx(178.0, abs=2.0)
    for _ in range(12 * 60):
        cel.step(60.0)
    assert fv.state is not None and fv.state.ethanol == 0.0
    assert fv.co2_generated_g == pytest.approx(0.0, abs=1.0)
    assert fv.gravity_plato == pytest.approx(16.1, abs=0.05)


@pytest.mark.parametrize("wait_h", [3.4, 5.4])
def test_a_first_brew_waits_for_the_second_in_real_time(wait_h: float) -> None:
    """At 48x the first brew of a brew day was finished beer when the second came,
    3 to 6 h of brewhouse time later. One batch: it must end as one brewed at once."""
    cel = Cellar(FVS, tb=TimeBase(compression=48.0), bbts=["BBT201", "BBT202"])
    fv = cel.fermenters["FV101"]
    knock_out(cel, 16.0)
    for minute in range(round(wait_h * 60)):
        cel.env.brews_active = 1.0 if minute >= 60 else 0.0  # the second mash is in after an hour
        cel.step(60.0)
    assert fv.gravity_plato > 15.5 and fv.age_h < wait_h + 0.5
    knock_out(cel, 16.0)
    cel.env.brews_active = 0.0
    assert fv.level_pct == pytest.approx(100.0) and fv.gravity_plato > 15.5
    whole = Cellar(["FV101"], tb=TimeBase(compression=48.0)).fermenters["FV101"]
    whole.fill_and_pitch(64.0)
    for _ in range(4 * 60):  # 8 days at 48x: the hold ended with the vessel full
        cel.step(60.0)
        whole.step(60.0, cel.tb)
    assert fv.state is not None and whole.state is not None
    assert fv.state.ethanol == pytest.approx(whole.state.ethanol, rel=0.02)
    assert fv.gravity_plato == pytest.approx(whole.gravity_plato, abs=0.1)


def test_a_single_brew_ferments_at_speed_once_no_other_is_coming() -> None:
    cel = Cellar(FVS, tb=TimeBase(compression=48.0))
    knock_out(cel, 15.0)
    for _ in range(118):
        cel.step(60.0)
    assert cel.awaits_second_brew and cel.fermenters["FV101"].age_h < 2.5
    for _ in range(62):
        cel.step(60.0)
    assert not cel.awaits_second_brew and cel.fermenters["FV101"].age_h > 40.0


def test_a_knockout_goes_where_the_batch_engine_reserves(  # batch_engine.js, chooseFv
) -> None:
    # a half-full fermenter is the engine's for 12 h, and then it takes no more wort
    cel = cellar()
    knock_out(cel, 15.0)
    for _ in range(11 * 60):
        cel.step(60.0)
    knock_out(cel, 1.0)
    assert cel.knockout_target == "FV101" and not cel.fermenters["FV102"].filled
    for _ in range(60):
        cel.step(60.0)
    knock_out(cel, 1.0)
    assert cel.knockout_target == "FV102"
    # nor does one that is being racked
    cel.transfer = Transfer(src="FV102", dst="BBT201", leave_l=100.0)
    knock_out(cel, 1.0)
    assert cel.knockout_target == "FV103"
    # one that is empty again keeps the reservation, whatever the lower numbers do ...
    cel.fermenters["FV101"].dump()
    cel.fermenters["FV103"].dump()
    cel.fermenters["FV101"].clean = cel.fermenters["FV103"].clean = True
    knock_out(cel, 1.0)
    assert cel.knockout_target == "FV103" and not cel.fermenters["FV101"].filled
    # ... unless it was not cleaned: no inlet opens on a dirty vessel
    cel.fermenters["FV103"].dump()
    knock_out(cel, 1.0)
    assert cel.knockout_target == "FV101" and not cel.fermenters["FV103"].filled


#: What plc-brewhouse knocks out: two brews leave a fermenter just short of full.
BREW_BBL: float = 14.8


@pytest.mark.parametrize("gap_h", [2.9, 5.4])
def test_a_third_brew_goes_to_the_next_fermenter(gap_h: float) -> None:
    """Two brews do not quite fill a fermenter, so the third was sent after them,
    and all but a few liters of it went to the drain beside three empty vessels."""
    cel = cellar()
    for brew in range(4):
        knock_out(cel, BREW_BBL, 26.0)
        assert cel.knockout_target == ("FV101" if brew < 2 else "FV102")
        for _ in range(round(gap_h * 60)):
            cel.step(60.0)
    level = pytest.approx(2 * BREW_BBL / 30 * 100, abs=0.2)
    assert [fv.level_pct for fv in cel.fermenters.values()] == [level, level, 0.0, 0.0]
    assert cel.knockout_lost_l == 0.0


@pytest.mark.parametrize("held", [0, 1])
def test_a_knockout_that_is_held_goes_on_in_its_fermenter(held: int) -> None:
    """Wort after a hold is the same brew: it does not count as the next one."""
    cel = cellar()
    for brew in range(3):
        for part in (0.4, 0.6) if brew == held else (1.0,):
            knock_out(cel, BREW_BBL * part, 26.0)
            for _ in range(30):
                cel.step(60.0)
            assert cel.knockout_target == ("FV101" if brew < 2 else "FV102")
        for _ in range(150):
            cel.step(60.0)
    assert cel.fermenters["FV101"].level_pct == pytest.approx(2 * BREW_BBL / 30 * 100, abs=0.3)
    assert cel.knockout_lost_l == 0.0


def test_the_cellar_reserves_by_the_batch_engines_numbers() -> None:
    project = (FULL.parents[3] / "fuxa" / "full" / "scada-fuxa-project.json").read_text()
    engine = {k: int(v) for k, v in re.findall(r'"(brews_per_fv|fv_reserve_s)\\": (\d+)', project)}
    assert engine == {"brews_per_fv": BREWS_PER_FV, "fv_reserve_s": FILL_RESERVE_S}


def test_wort_into_a_fermenter_that_was_not_cleaned_is_counted() -> None:
    h = Hands(cellar(), enabled=False)
    h.cellar.fermenters["FV101"].clean = False
    h.cellar.built_in = False  # plc-cellar keeps this inlet shut; somebody forced it open
    h.cellar.fermenters["FV101"].inlet_open = True
    h.cellar.env.knockout_gpm = 60.0
    h.run(2)
    assert h.cellar.fermenters["FV101"].dirty_fill
    assert h.crew.truth()["dirty_fills"] == {"FV101": 1}
    h.run(2)
    assert h.crew.truth()["dirty_fills"] == {"FV101": 1}  # once per fill


def test_wort_goes_where_an_inlet_is_open_and_nowhere_else() -> None:
    """The cellar chose the fermenter itself, whatever plc-cellar did."""
    cel = cellar()
    cel.built_in = False
    cel.env.knockout_gpm = 60.0
    assert not cel.wort_path
    cel.step(60.0)
    assert cel.knockout_lost_l == pytest.approx(60 * 3.78541)  # what was in the line
    cel.fermenters["FV103"].inlet_open = True
    assert cel.wort_path
    cel.step(60.0)
    assert cel.knockout_target == "FV103" and cel.fermenters["FV103"].liquid_l == pytest.approx(60 * 3.78541)
    cel.fermenters["FV102"].inlet_open = True  # two inlets share the wort
    cel.step(60.0)
    assert cel.fermenters["FV102"].liquid_l == pytest.approx(30 * 3.78541)
    assert [u for u, fv in cel.fermenters.items() if fv.filled] == ["FV102", "FV103"]


def test_the_built_in_operator_keeps_wort_out_of_a_vessel_in_a_wash() -> None:
    cel = cellar()
    cel.cip_on = {"FV101"}
    knock_out(cel, 5.0)
    assert cel.knockout_target == "FV102"
    # the line goes on that one in the middle of a knockout: the rest goes to the next
    cel.env.knockout_gpm = 60.0
    cel.step(1.0)
    cel.cip_on = {"FV102"}
    cel.step(1.0)
    assert not cel.wort_path  # the pump has nowhere to go ...
    cel.env.knockout_gpm = 0.0
    cel.step(1.0)
    assert cel.wort_path  # ... until another inlet is open
    knock_out(cel, 5.0)
    assert cel.knockout_target == "FV101" and cel.fermenters["FV101"].liquid_l == pytest.approx(5 * BBL, rel=0.03)
    for fv in cel.fermenters.values():
        fv.clean = False
    cel.cip_on = set()
    cel.fill_brews = BREWS_PER_FV
    cel.idle_s = 1e9
    assert not cel.wort_path  # no fermenter may take wort


# ---------------------------------------------------------------- the transfer permissive


def test_the_crew_waits_at_the_pump_for_the_permissive_and_comes_back_later() -> None:
    """The crew ran the pump in Hand whatever plc-cellar thought of the route."""
    h = Hands(cellar(FV104=READY, BBT202=InitialState(phase="serving", level_pct=70, co2_vol=2.6)))
    h.cellar.built_in = False  # a PLC has the relay, and it is off
    fv = h.cellar.fermenters["FV104"]
    full = fv.liquid_l
    h.run(15)
    assert h.crew.route_set and not h.crew.pumping and fv.liquid_l == full
    h.run(10)  # they gave up after ten minutes, with the hoses off
    assert not h.crew.route_set and h.crew.job is None and h.crew.truth()["refused_transfers"] == 1
    h.run(20)
    assert h.jobs == ["rack FV104"]
    h.run(15)  # 30 minutes later they try again, and the relay is on by then
    assert h.jobs == ["rack FV104"] * 2
    h.cellar.permit = True
    h.run(10)
    assert h.crew.pumping and 0.5 * full < fv.liquid_l < full
    h.cellar.permit = False  # it stops the pump in the middle, and lets it go on after
    h.run(5)
    left = fv.liquid_l
    h.run(1)
    assert fv.liquid_l == left and h.crew.route_set
    h.cellar.permit = True
    h.run(30)
    assert not fv.filled and h.crew.truth()["racked_bbl"] == pytest.approx(27.9, abs=0.05)


def test_the_built_in_operator_stops_a_transfer_when_the_cip_line_goes_on_its_vessels() -> None:
    """Without a PLC the relay follows the same rule: no beer to or from a vessel that
    somebody swings the CIP panel to in the middle of a transfer."""
    h = Hands(cellar(FV104=READY, BBT202=InitialState(phase="serving", level_pct=70, co2_vol=2.6)))
    fv = h.cellar.fermenters["FV104"]
    h.run(12)  # ten minutes for the hoses
    transfer = h.cellar.transfer
    assert h.crew.pumping and transfer is not None and transfer.dst == "BBT201"
    for unit in ("FV104", "BBT201"):
        h.cellar.cip_on = {unit}
        h.run(1)
        left = fv.liquid_l
        h.run(2)
        assert not h.crew.pumping and fv.liquid_l == left > 0, unit
        h.cellar.cip_on = {"FV102", "BBT202"}  # not on the route
        h.run(2)
        assert h.crew.pumping and fv.liquid_l < left, unit


def test_the_crew_plans_nothing_for_a_vessel_with_the_cip_line_on_it() -> None:
    h = Hands(cellar(FV103=READY, FV104=READY.model_copy(update={"sim_hours": 300})))
    h.cellar.fermenters["FV101"].clean = False
    h.cellar.cip_on = {"FV101", "FV104"}
    h.run(60)
    assert h.jobs[0] == "rack FV103"  # FV-104 is older, and FV-101 is dirty
    h.cellar.cip_on = {"BBT201"}
    assert h.cellar.bbts["BBT201"].liquid_l > 0
    h.run(60)
    assert not any("BBT201" in job for job in h.jobs)


def test_the_crew_stops_cleaning_a_vessel_that_gets_the_cip_line() -> None:
    """They start on a fermenter in the minute it is racked, so whoever washes it with the
    CIP skid finds them at it. They stayed in it, and it was clean while caustic ran."""
    h = Hands(cellar(FV103=READY))
    fv = h.cellar.fermenters["FV101"]
    fv.clean = False
    h.run(10)
    assert h.crew.job is not None and h.crew.job.src == "FV101"
    h.cellar.cip_on = {"FV101"}
    h.run(60)
    assert not fv.clean and h.crew.cleans == 0
    assert h.jobs[:2] == ["clean FV101", "rack FV103"]
    h.cellar.cip_on = set()  # the wash was cut short: it is theirs again
    h.run(120)
    assert fv.clean


# ---------------------------------------------------------------- the wash of a vessel


def test_the_crew_drains_and_vents_a_bright_tank_for_its_wash() -> None:
    """The serving tank shut its outlet with 5 % of beer in it under 11 psig of CO2, and
    nobody ever emptied it."""
    h = Hands(cellar(BBT202=InitialState(phase="serving", temp_f=34, level_pct=40, co2_vol=2.6)))
    tank = h.cellar.bbts["BBT202"]
    h.cellar.cip_on = {"BBT202"}
    h.run(30)
    assert h.jobs == [] and tank.level_pct > 39.0  # nobody drains good beer
    tank.draw(tank.liquid_l - 0.05 * tank.capacity_l)
    h.run(8)
    assert tank.level_pct == pytest.approx(5.0) and tank.pressure_psia > 20.0
    h.run(4)
    assert h.jobs == ["drain BBT202"] and h.crew.job is None
    assert tank.liquid_l == 0.0 and not tank.clean
    h.run(60)
    assert tank.pressure_psia == pytest.approx(12.1, abs=0.01)  # the regulator stays off
    assert h.jobs == ["drain BBT202"]
    # and with the line off again it takes beer, and the regulator gives it a head
    h.cellar.cip_on = set()
    tank.receive(BBL, 34.0, 2.6)
    h.run(60)
    assert tank.pressure_psia > 20.0


def test_an_empty_fermenter_stands_vented_while_it_warms() -> None:
    """The cold vessel was closed after its dump, so its head rose with the cellar's heat,
    past the 0.6 psi that plc-cellar takes for vented."""
    cel = cellar(FV104=READY)
    fv = cel.fermenters["FV104"]
    fv.dump()
    for _ in range(24 * 60):
        cel.step(60.0)
    assert fv.zone_temp_f("side") > 60.0
    assert fv.pressure_psia == pytest.approx(cel.env.ambient_psia)


def test_a_verified_wash_cleans_a_vessel_and_one_cut_short_does_not() -> None:
    cel = cellar(FV102=READY)
    cel.fermenters["FV102"].dump()
    for unit, vessel, before in (("FV101", cel.fermenters["FV101"], True), ("FV102", cel.fermenters["FV102"], False),
                                 ("BBT201", cel.bbts["BBT201"], True)):
        cel.cip_on = {unit}
        cel.step(1.0)
        assert vessel.clean is before  # the line alone does nothing
        cel.cip_flow = True
        cel.step(1.0)
        assert not vessel.clean
        cel.cip_flow = False
        cel.step(1.0)
        assert not vessel.clean
        cel.cip_verified += 1
        cel.step(1.0)
        assert vessel.clean
    assert cel.bbts["BBT202"].clean


# ---------------------------------------------------------------- the federate


@pytest.fixture
def fed() -> CellarFederate:
    built = build(HelicsConfig.load(FULL), "cellar")
    assert isinstance(built, CellarFederate)
    return built


def test_the_beer_line_has_pressure_only_with_a_tank_on_line(fed: CellarFederate) -> None:
    serving = fed.cellar.bbts["BBT202"]
    assert fed.output_value("beer.supply_psia") == pytest.approx(serving.pressure_psia)
    assert float(fed.values()["cellar/beer.supply_psia"]) > 20.0
    serving.write("outlet_valve", False)  # plc-cellar closes it under 5 %
    assert fed.output_value("beer.supply_psia") == 0.0
    serving.write("outlet_valve", True)
    serving.draw(serving.liquid_l)  # the tank runs dry with its outlet open
    assert fed.output_value("beer.supply_psia") == 0.0
    truth = fed.truth()
    assert truth["bright_tanks"]["BBT202"]["on_line"] is False
    assert truth["bright_tanks"]["BBT201"]["level_pct"] == pytest.approx(90.0)
    assert truth["crew"]["enabled"] is True and truth["knockout_lost_bbl"] == 0.0


def test_a_racking_does_not_raise_the_conditioning_tanks_alarm(fed: CellarFederate) -> None:
    """The crew racks beer of up to 40 degF into a tank that is held at 34. The alarm's
    delay starts over while the tank fills and with each step of the beer on its way down
    (test_plc_cellar.py runs the program itself): no step may take as long as the delay."""
    alarms = json.loads((FULL.parent / "alarms.json").read_text())["alarms"]
    alarm = next(a for a in alarms if a["name"] == "CEL.BBT201.TT01.ALM_DEVIATION")
    fv, bbt = fed.cellar.fermenters["FV104"], fed.cellar.bbts["BBT201"]
    bbt.draw(bbt.liquid_l)
    bbt.clean = True
    for zone in fv.vessel.zones:
        zone.temp_c = (50.0 - 32.0) / 1.8  # on its way through the crash
    over_s = longest_s = delay_s = nearest = level = 0.0
    for _ in range(8 * 3600):
        fed.step(1.0)
        over = bbt.liquid_l > 0 and bbt.temp_f > 34.0 + alarm["limit"]
        over_s += over
        delay_s = delay_s + 1.0 if over else 0.0
        if bbt.level_pct > level + 2.0 or bbt.temp_f <= nearest - alarm["approach"]:
            nearest, level, delay_s = bbt.temp_f, bbt.level_pct, 0.0
        level = min(level, bbt.level_pct)  # it was emptied
        longest_s = max(longest_s, delay_s)
    assert fed.crew.racked_l > 25 * BBL
    assert over_s > alarm["delay_s"]  # without the steps it would alarm
    assert 0 < longest_s < 0.5 * alarm["delay_s"]


def test_the_transfer_panel_shows_what_the_crew_does(fed: CellarFederate) -> None:
    def panel() -> tuple[bool, bool, float]:
        v = fed.values()
        return (
            bool(v["cellar/transfer.route_ok"]),
            bool(v["cellar/transfer.pump_running"]),
            float(v["cellar/transfer.flow_gpm"]),
        )

    assert panel() == (False, False, 0.0)
    # the permissive relay is in series with the starter: the run command alone does not
    # run the pump, and a pump that runs with no route open moves nothing
    fed.write("transfer.pump_run", True)
    fed.step(1.0)
    assert panel() == (False, False, 0.0)
    fed.write("xferroute.permit", True)
    fed.step(1.0)
    assert panel() == (False, True, 0.0)
    fed.write("transfer.pump_run", False)
    # the serving tank low and the conditioning tank bright: the crew transfers
    fed.cellar.bbts["BBT201"].co2_vol = 2.6
    fed.cellar.bbts["BBT202"].draw(fed.cellar.bbts["BBT202"].liquid_l * 0.95)
    for _ in range(11 * 60):
        fed.step(1.0)
    route, running, flow = panel()
    assert route and running and flow == pytest.approx(30.0)
    assert fed.truth()["crew"]["job"] == {"kind": "to-filler", "src": "BBT201", "dst": "BBT202", "stage": "pump"}


def test_the_filler_holds_without_beer_and_runs_again_when_a_tank_is_on_line() -> None:
    """Packaging used to read BBT-202's head pressure, which the regulator holds
    in an empty tank too: the line went on counting bottles from nothing."""
    lf = LocalFederation(HelicsConfig.load(FULL), names=["cellar", "packaging"])
    cel, pkg = lf.feds["cellar"], lf.feds["packaging"]
    assert isinstance(cel, CellarFederate) and isinstance(pkg, PackagingFederate)
    pkg.settings = pkg.settings.model_copy(update={"autopilot": "on"})
    pkg.clock = pkg.clock.model_copy(update={"start": pkg.clock.start.replace(hour=7)})
    for machine in pkg.machines.values():
        machine.next_jam = float("inf")
    lf.run(300)
    filler = pkg.machines["filler"]
    assert filler.pml.state == State.EXECUTE and pkg.bottles_total > 50
    serving = cel.cellar.bbts["BBT202"]
    serving.draw(serving.liquid_l)
    lf.run(60)
    assert filler.pml.state == State.HELD and filler.stop_reason == STOP_SUPPLY
    held_at = pkg.bottles_total
    lf.run(300)
    assert pkg.bottles_total <= held_at + 130  # only what was already past the filler
    serving.receive(10 * BBL, 34.0, 2.6)
    lf.run(120)
    assert filler.pml.state == State.EXECUTE
    lf.run(300)
    assert pkg.bottles_total > held_at + 130


# ---------------------------------------------------------------- the utilities it lives on


def cellar_and_utilities() -> tuple[LocalFederation, CellarFederate, UtilitiesFederate]:
    lf = LocalFederation(HelicsConfig.load(FULL), names=["cellar", "utilities"])
    cel, utl = lf.feds["cellar"], lf.feds["utilities"]
    assert isinstance(cel, CellarFederate) and isinstance(utl, UtilitiesFederate)
    utl.settings = utl.settings.model_copy(update={"autopilot": "off"})
    utl.commands.update({"glycol.pump_run": True, "glycol.pump_speed_pct": 70.0, "co2.main_valve": True})
    utl.commands.update({"chiller.enable": True, "chiller.supply_sp_f": 28.0})
    utl.apply_input("building/vent.co2_shutoff_ok", 1.0)
    return lf, cel, utl


def test_no_glycol_flow_cools_no_beer() -> None:
    """The jackets kept cooling with the glycol pumps off, and the loop took a
    smaller heat load than the tanks gave up when the pumps ran slow."""
    lf, cel, utl = cellar_and_utilities()
    cel.settings = cel.settings.model_copy(update={"autopilot": "off"})
    fv = cel.cellar.fermenters["FV104"]
    bbt = cel.cellar.bbts["BBT201"]
    fv.set_valve("side", True)
    bbt.write("valve", True)
    lf.run(60)
    full = fv.fluxes.jacket_w
    assert full > 5000.0 and bbt.jacket_w > 1000.0
    assert cel.output_value("glycol.load_kw") == pytest.approx((full + bbt.jacket_w) / 1e3)
    # a quarter of full speed is half of the rated flow, and the loop gets that heat, what
    # its pumps draw (they put ten times that into it), and what the room gives it
    utl.commands["glycol.pump_speed_pct"] = 25.0
    lf.run(60)
    assert fv.fluxes.jacket_w == pytest.approx(full / 2, rel=0.05)
    load = float(lf.values["cellar/glycol.load_kw"])
    lf.step()
    pump, room = 2.2 * 0.25**3, 0.1 * ((68.0 - 32) / 1.8 - utl.gly.temp_c)
    assert float(utl.output_value("load.chiller.kw")) - utl.gly.chiller_kw == pytest.approx(pump)
    taken = 3.0 * 0.25 * GLYCOL_CP * (utl.gly.return_c - utl.gly.temp_c) / 1e3
    assert taken == pytest.approx(load + pump + room, rel=0.01)
    # pumps off: the glycol stands in the return line, the valves are open, and the
    # beer warms
    before = utl.gly.return_c
    utl.commands["glycol.pump_run"] = False
    for _ in range(60):
        lf.step()
        assert utl.gly.return_c == pytest.approx(before, abs=0.5)
    assert fv.fluxes.jacket_w == 0.0 and bbt.jacket_w == 0.0
    assert cel.output_value("glycol.load_kw") == 0.0
    side = fv.zone_temp_f("side")
    lf.run(600)
    assert fv.valve("side") and fv.zone_temp_f("side") > side


@pytest.mark.parametrize("speed", [40.0, 10.0, 2.0, 0.1])
def test_a_slower_glycol_pump_makes_no_peak_in_the_return_temperature(speed: float) -> None:
    """The load of the old flow over the new one read as hot glycol for a step."""
    lf, cel, utl = cellar_and_utilities()
    cel.settings = cel.settings.model_copy(update={"autopilot": "off"})
    cel.cellar.fermenters["FV104"].set_valve("side", True)
    cel.cellar.bbts["BBT201"].write("valve", True)
    lf.run(60)
    utl.commands["glycol.pump_speed_pct"] = speed
    seen: list[float] = []
    for _ in range(60):
        lf.step()
        seen.append(utl.gly.return_c)
    assert max(seen) == pytest.approx(seen[-1], abs=0.5) and seen[-1] < 10.0


def test_a_closed_co2_supply_stops_the_stones_and_the_top_pressure() -> None:
    """The bright tanks drew CO2 at 60 psig with the supply valve shut (DESIGN.md 6.7)."""
    lf, cel, utl = cellar_and_utilities()
    cel.apply_input("building/vent.co2_relay_ok", 1.0)
    cel.apply_input("packaging/beer.draw_gpm", 4.4)
    serving, cond = cel.cellar.bbts["BBT202"], cel.cellar.bbts["BBT201"]
    lf.run(20)
    head = serving.pressure_psia
    assert cond.stone_slpm > 0.0 and serving.regulator_slpm > 0.0
    utl.apply_input("building/vent.co2_shutoff_ok", 0.0)  # the shutoff relay trips
    lf.run(60)
    assert lf.values["utilities/co2.supply_psig"] == 0.0
    assert cond.stone_slpm == 0.0 and serving.regulator_slpm == 0.0
    assert cel.output_value("co2.draw_slpm") == 0.0
    lf.run(2400)
    assert serving.pressure_psia < head - 5.0  # the filler draws the head down


def test_the_packaging_line_is_told_that_the_serving_tank_is_empty(fed: CellarFederate) -> None:
    """Before plc-cellar shuts the outlet at 5 %, so that the line never sees a tank
    that seems to have beer and gives none."""
    serving = fed.cellar.bbts["BBT202"]
    assert fed.output_value("beer.tank_empty") == 0.0
    serving.write("outlet_valve", False)
    assert fed.output_value("beer.tank_empty") == 0.0  # a shut valve is a fault, not a wait
    serving.write("outlet_valve", True)
    serving.draw(serving.liquid_l - 0.055 * serving.capacity_l)
    assert fed.output_value("beer.tank_empty") == 1.0
    assert float(fed.output_value("beer.supply_psia")) > 20.0


def test_the_hop_port_purge_draws_co2_and_lets_it_into_the_room(fed: CellarFederate) -> None:
    fed.step(1.0)
    draw, vent = fed.cellar.co2_draw_slpm, fed.cellar.co2_vent_gps
    fed.write("hopdoser.purge_valve", True)
    fed.step(1.0)
    assert fed.cellar.hop_purge_slpm == 50.0
    others = sum(b.co2_slpm for b in fed.cellar.bbts.values())
    assert fed.cellar.co2_draw_slpm == pytest.approx(others + 50.0) and draw >= 0.0
    assert fed.cellar.co2_vent_gps - vent == pytest.approx(1.64, abs=0.1)
    fed.apply_input("utilities/co2.supply_psig", 0.0)
    fed.step(1.0)
    assert fed.cellar.hop_purge_slpm == 0.0


def hops(vessel: Fermenter) -> float:
    """The hop extract in the beer of ``vessel``, which holds some."""
    assert vessel.state is not None
    return vessel.state.hop_extract


def test_a_dose_of_hops_reaches_the_fermenter_the_manifold_leads_to(fed: CellarFederate) -> None:
    """A dose changed no vessel."""
    fv = fed.cellar.fermenters
    before = {u: v.state.hop_extract for u, v in fv.items() if v.state is not None}
    assert set(before) == {"FV102", "FV103", "FV104"}
    fed.write("hopdoser.dose_valve", True)
    fed.step(1.0)
    assert {u: hops(fv[u]) for u in before} == pytest.approx(before, rel=0.01)
    fed.write("hopmanifold.fv102", True)
    fed.write("hopmanifold.fv101", True)  # empty: nothing to dose there
    for _ in range(60):
        fed.step(1.0)
    fed.write("hopdoser.dose_valve", False)
    fed.step(1.0)
    dosed = fv["FV102"]
    assert dosed.state is not None and not fv["FV101"].filled
    pounds = (dosed.state.hop_extract - before["FV102"]) / dosed.cfg.params.hop_creep_yield
    assert pounds == pytest.approx(2.0, rel=0.03)  # lb/bbl, as the recipe's (test_recipe.py)
    assert hops(fv["FV104"]) <= before["FV104"]


def test_the_cellars_contacts_follow_the_cip_line_the_keys_and_the_hoses(fed: CellarFederate) -> None:
    def bit(key: str) -> bool:
        return bool(fed.values()[f"cellar/{key}"])

    assert all(bit(f"cipline.{u}_clear") for u in ("fv101", "fv104", "bbt201", "bbt202"))
    fed.apply_input("utilities/cippanel.route_bbt202", 1.0)
    assert not bit("cipline.bbt202_clear") and bit("cipline.bbt201_clear")
    fed.apply_input("utilities/cippanel.route_bbt202", 0.0)
    assert bit("cipline.bbt202_clear")
    assert bit("fv101-inlet.cleaned") and not bit("fv101-inlet.open")
    fed.cellar.fermenters["FV101"].dump()
    assert not bit("fv101-inlet.cleaned")
    fed.write("fv103-inlet.valve", 1)
    assert bit("fv103-inlet.open") and not bit("fv101-inlet.open")
    fed.cellar.transfer = Transfer(src="FV104", dst="BBT201")
    assert [bit(f"xferroute.{p}") for p in ("from_fv104", "to_bbt201", "from_bbt201", "to_bbt202")] == [1, 1, 0, 0]


def test_the_operator_puts_the_serving_tank_on_line(fed: CellarFederate) -> None:
    """A PLC that stops writes 0 to the outlet valve; the built-in operator took the
    cellar over 300 s later and left the filler without beer."""
    serving = fed.cellar.bbts["BBT202"]
    fed.write("bbt202.outlet_valve", 0)
    fed.step(1.0)
    assert not fed.autopilot and fed.cellar.beer_supply_psia == 0.0
    for _ in range(310):
        fed.step(1.0)
    assert fed.autopilot and serving.outlet_open and fed.cellar.beer_supply_psia > 20.0
    assert not fed.cellar.bbts["BBT201"].outlet_open
    serving.draw(serving.liquid_l * 0.95)  # 3.5 % left
    fed.step(1.0)
    assert not serving.outlet_open


def test_the_transfer_pump_stands_still_on_a_dead_mcc1(fed: CellarFederate) -> None:
    """The bus reaches the crew's pump through the cellar federate's subscription."""
    fed.step(1.0)
    assert fed.crew.powered
    fed.apply_input("power/bus.mcc1.energized", 0.0)
    fed.step(1.0)
    assert not fed.crew.powered


def _line_and(other: str) -> tuple[LocalFederation, PackagingFederate]:
    """The packaging line, running its shift under its own operator, with one
    other federate."""
    lf = LocalFederation(HelicsConfig.load(FULL), names=[other, "packaging"])
    pkg = lf.feds["packaging"]
    assert isinstance(pkg, PackagingFederate)
    pkg.clock = pkg.clock.model_copy(update={"start": pkg.clock.start.replace(hour=7)})
    for machine in pkg.machines.values():
        machine.next_jam = float("inf")
    return lf, pkg


def test_the_line_packages_no_more_beer_than_leaves_the_bright_tank() -> None:
    """A run on a tank that goes empty: what the bottles and the kegs hold came
    out of the tank, but for the bottles still on the line."""
    lf, pkg = _line_and("cellar")
    cel = lf.feds["cellar"]
    assert isinstance(cel, CellarFederate)
    serving = cel.cellar.bbts["BBT202"]
    serving.draw(serving.liquid_l - 8 * BBL)
    lf.run(3600)
    assert all(pkg.machines[n].stop_reason == STOP_SUPPLY for n in ("filler", "kegger"))
    assert cel.cellar.transfer is None and cel.crew.to_filler_l == 0.0
    drawn = 8.0 - serving.liquid_l / BBL
    packaged = float(lf.values["packaging/ttb.bbl"])
    on_the_line = sum(b.level for b in pkg.buffers[2:]) / BOTTLES_PER_BBL
    assert drawn > 6.0 and packaged <= drawn + 0.01
    assert packaged + on_the_line == pytest.approx(drawn, abs=0.5 + 24 / BOTTLES_PER_BBL)  # a keg and a case begun


def test_the_fillers_stop_when_the_co2_supply_is_shut() -> None:
    """The fillers ran at full speed on a dead CO2 header, and went on venting
    gas they could not have drawn into the filler area."""
    lf, pkg = _line_and("utilities")
    utl = lf.feds["utilities"]
    # the building federate's relay: without it the bulk valve fails closed
    utl.apply_input("building/vent.co2_shutoff_ok", 1.0)
    utl.write("aircomp.enable", True)
    utl.write("co2.main_valve", True)
    lf.run(300)
    assert float(lf.values["packaging/co2.draw_slpm"]) > 5.0
    utl.write("co2.main_valve", False)
    lf.run(60)
    assert float(lf.values["utilities/co2.supply_psig"]) == 0.0
    fillers = [pkg.machines[n] for n in ("filler", "kegger")]
    assert all(m.pml.state == State.HELD and m.stop_reason == STOP_UTILITY for m in fillers)
    assert float(lf.values["packaging/co2.draw_slpm"]) == 0.0
    filled = [m.processed for m in fillers]
    lf.run(60)
    assert [m.processed for m in fillers] == filled
    utl.write("co2.main_valve", True)
    lf.run(120)
    assert all(m.pml.state == State.EXECUTE for m in fillers)
    assert float(lf.values["packaging/co2.draw_slpm"]) > 5.0

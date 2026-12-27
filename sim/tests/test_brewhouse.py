"""The brewhouse model: mass balances and the built-in operator (DESIGN.md 9.3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cherrymountain_sim.brewhouse import (
    ABSORPTION_L_KG,
    H_FG,
    KETTLE_RINSE_L,
    TUN_RINSE_L,
    BrewhouseFederate,
)
from cherrymountain_sim.brewing import counterflow
from cherrymountain_sim.federate import HelicsConfig, build

FULL: Path = (
    Path(__file__).resolve().parents[2]
    / "topology"
    / "plant"
    / "generated"
    / "full"
    / "helics.json"
)


def brewhouse(**sim: object) -> BrewhouseFederate:
    """The brewhouse federate of the full variant, with sim settings overridden."""
    cfg = HelicsConfig.load(FULL)
    fc = cfg.federates["brewhouse"].model_copy(deep=True)
    fc.sim = {**fc.sim, **sim}
    fed = build(
        cfg.model_copy(update={"federates": {**cfg.federates, "brewhouse": fc}}),
        "brewhouse",
    )
    assert isinstance(fed, BrewhouseFederate)
    return fed


class BrewDay:
    """The built-in operator's double-brew day, with the balances kept on the side."""

    def __init__(self) -> None:
        self.fed = fed = brewhouse()
        #: Gravity, volume, and boil loss in percent per hour of each finished boil.
        self.boils: list[tuple[float, float, float]] = []
        self.knocked_out: list[float] = []  # liters of each brew
        self.extract_out_kg = 0.0  # out of the tun
        self.extract_in_kg = 0.0  # into the kettle
        self.alpha_mg: list[float] = []  # α-acids in the kettle, each boiling step
        self.cooled_mash_in = False
        self.sparge_f: list[float] = []  # the liquor's temperature, each second of a sparge
        self.hlt_low = False  # the low-level switch dropped
        self.ran_over_l: list[float] = []  # hot liquor to the drain, up to each knockout's end
        self.water_in_l = 0.0  # what the cold liquor tank took
        self.evaporated_l = 0.0
        self.drained_l = 0.0  # the drain output, summed
        self.held_l = self._tanks()  # what the vessels held at the start
        phase, start_l, minutes, out_l = "", 0.0, 0.0, 0.0
        for _ in range(10 * 3600):
            p = fed.proc
            before = (p.grain_kg, p.dissolved_kg, p.mash.conversion, p.runoff_l)
            kettle_kg = p.kettle.liters * p.kettle.plato / 100.0
            fed.step(1.0)
            p = fed.proc
            if p.runoff_lpm > 0 and p.grain_kg > 0:
                gained = max(p.mash.conversion - before[2], 0.0) * p.extract_kg
                self.extract_out_kg += before[1] + gained - p.dissolved_kg
                self.extract_in_kg += p.kettle.liters * p.kettle.plato / 100.0 - kettle_kg
            out_l += p.wort_lpm / 60.0
            self.water_in_l += 30.0 * 3.785411784 / 60.0 * fed.on("clt.fill_valve")
            self.drained_l += float(fed.output_value("drain.gpm")) * 3.785411784 / 60.0
            if p.boiling:  # the hood takes the vapor and 60 W/K off the kettle's wall
                vapor_w = p.hood_w - 60.0 * (p.kettle.temp_c - (75.0 - 32.0) / 1.8)
                self.evaporated_l += vapor_w / H_FG
            now = fed.pilot.kettle_brew.phase if fed.pilot.kettle_brew else ""
            if now == "BOIL":
                if p.boiling and minutes == 0.0:
                    start_l = p.kettle.liters
                minutes += p.boiling / 60.0
                self.alpha_mg.append(sum(mg for mg, _ in p.hops) * p.kettle.liters)
            if phase == "BOIL" and now != "BOIL":
                lost = 100.0 * (start_l - p.kettle.liters) / start_l
                self.boils.append((p.kettle.plato, p.kettle.liters, lost / minutes * 60.0))
                minutes = 0.0
            if phase == "KNOCKOUT" and now != "KNOCKOUT":
                self.knocked_out.append(out_l)
                self.ran_over_l.append(p.overflow_l)
                out_l = 0.0
            if fed.on("mlt.strike_valve") and fed.on("hlt.fill_valve"):
                self.cooled_mash_in = True
            if p.sparge_lpm > 0:
                self.sparge_f.append(p.hlt.temp_c * 1.8 + 32.0)
            self.hlt_low |= not fed.values()["brewhouse/hlt.low_level"]
            phase = now
            if p.brews_completed == 2:
                break

    def _tanks(self) -> float:
        p = self.fed.proc
        return p.clt.liters + p.hlt.liters + p.mlt.liters + p.kettle.liters


@pytest.fixture(scope="module")
def day() -> BrewDay:
    return BrewDay()


def test_the_wort_reaches_the_recipes_gravity_and_volume(day: BrewDay) -> None:
    """Both brews end the boil at the recipe's original gravity and fill half a
    fermenter: 15 bbl, less the trub that stays in the kettle."""
    recipe = day.fed.recipe
    assert [plato for plato, _, _ in day.boils] == pytest.approx(
        [recipe.og_plato] * 2, abs=0.5
    )
    assert day.knocked_out == pytest.approx([recipe.batch_l] * 2, rel=0.04)


def test_the_kettle_gets_the_extract_that_leaves_the_tun(day: BrewDay) -> None:
    """The transfer used to lose 18 % of it, and a yield of 1.0 hid the loss."""
    assert day.extract_out_kg > 2 * 250.0
    assert day.extract_in_kg == pytest.approx(day.extract_out_kg, rel=0.001)


def test_the_water_of_a_brew_day_is_all_accounted_for(day: BrewDay) -> None:
    """What the tanks take in leaves as wort, vapor, wet grain, or drain. The hot
    liquor that ran over during a knockout, and what a tun held at its grain-out,
    used to vanish: well over 1,300 L a day never reached the wastewater tank."""
    p = day.fed.proc
    assert p.overflow_l > 100.0
    assert day.drained_l == pytest.approx(p.drained_l)
    taken_in = day.water_in_l + day.extract_in_kg + 2 * (TUN_RINSE_L + KETTLE_RINSE_L)
    wet_grain = 2 * day.fed.recipe.grain_kg * ABSORPTION_L_KG
    left = sum(day.knocked_out) + day.evaporated_l + wet_grain + day.drained_l + p.dump_l
    assert left + day._tanks() - day.held_l == pytest.approx(taken_in, rel=0.01)
    truth = day.fed.truth()["batch"]
    assert truth["overflow_l"] == p.overflow_l and truth["drained_l"] == p.drained_l


def test_the_hot_liquor_tank_has_room_for_the_first_knockout(day: BrewDay) -> None:
    """The operator filled it with cold liquor minutes before, for the second sparge: then
    1,050 L of the warm water that the wort cooler sends there ran to the drain."""
    assert day.ran_over_l[0] < 100.0


def test_the_operators_knockout_goes_on_at_its_setpoint_after_an_outage() -> None:
    """The glycol valve went on opening while the wort pump had no power, as plc-brewhouse's
    did: the wort then came back at 51 degF."""
    fed = brewhouse()
    running_s = 0
    while running_s < 60:
        fed.step(1.0)
        running_s += fed.proc.wort_lpm > 0
    fed.apply_input("power/bus.mcc1.energized", 0.0)
    for _ in range(600):
        fed.step(1.0)
    fed.apply_input("power/bus.mcc1.energized", 1.0)
    wort_f: list[float] = []
    for _ in range(300):
        fed.step(1.0)
        if fed.proc.wort_lpm > 0:
            wort_f.append(fed.proc.wort_out_c * 1.8 + 32.0)
    assert len(wort_f) > 250 and min(wort_f) > 61.0


def test_the_boil_evaporates_about_ten_percent_an_hour(day: BrewDay) -> None:
    """DESIGN.md 9.3. The first boil shares the boiler with the second mash."""
    first, second = (rate for _, _, rate in day.boils)
    assert second == pytest.approx(10.0, abs=1.0)
    assert 7.0 < first < second


@pytest.mark.parametrize("minutes", [9, 30, 60])
def test_the_grist_converts_whenever_it_arrives(minutes: int) -> None:
    """Grist that arrived after the first had converted counted as converted, so
    its extract was lost: a mash-in held half way made a wort of 9.4 °P."""
    fed = brewhouse(autopilot="off")
    recipe = fed.recipe
    p = fed.proc
    p.grist_kg = recipe.grain_kg
    p.hlt.temp_c = fed.pilot.strike_c
    strike_l = recipe.grain_kg * recipe.mash_ratio_l_kg
    for second in range(minutes * 60):  # pulse the valve to spread the mash-in
        fed.commands["mlt.strike_valve"] = p.mlt.liters < strike_l * second / (minutes * 60)
        fed.step(1.0)
    fed.commands["mlt.strike_valve"] = False
    for _ in range(60 * 60):
        fed.step(1.0)
    assert p.grain_kg == pytest.approx(recipe.grain_kg, rel=0.01)
    assert p.dissolved_kg == pytest.approx(p.extract_kg, rel=0.02)


def test_the_hlt_takes_no_cold_liquor_while_the_mash_is_struck(day: BrewDay) -> None:
    """The refill used to start inside the second mash-in and chill the last of its
    strike liquor by 20 °C: the mash landed at 144 °F."""
    assert not day.cooled_mash_in


def test_the_sparge_liquor_stays_hot(day: BrewDay) -> None:
    """The refill opened in the middle of the first sparge and rinsed the grain with
    liquor of 141 °F. The rest before it now fills the tank."""
    assert len(day.sparge_f) > 1000
    assert min(day.sparge_f) > 163.0
    assert not day.hlt_low


def test_boiling_off_water_keeps_the_alpha_acids(day: BrewDay) -> None:
    """The mass in the kettle changes only when hops go in."""
    levels: list[float] = []
    for mg in day.alpha_mg:
        if not levels or mg != pytest.approx(levels[-1], rel=1e-4):
            levels.append(mg)
    boil_hops = [h.alpha * h.grams * 1000.0 for h in day.fed.recipe.hops if h.use == "boil"]
    one_brew = [0.0, boil_hops[0], sum(boil_hops)]
    assert levels == pytest.approx(one_brew * 2, rel=0.001)


def test_a_command_out_of_range_does_no_more_than_a_full_one() -> None:
    """A register holds up to 6553.5: written to the pump speed it ran the wort at 65
    times full flow, and MCC-1 drew a gigawatt for it."""

    def knock_out(speed: float) -> tuple[float, float]:
        fed = brewhouse(autopilot="off")
        fed.proc.kettle.liters, fed.proc.kettle.temp_c = 1800.0, 82.0
        fed.write("knockout.pump_run", True)
        fed.write("knockout.to_fv_valve", True)
        fed.write("knockout.pump_speed_pct", speed)
        fed.write("knockout.o2_sp_slpm", speed)
        fed.write("mill.run", True)
        fed.write("mill.speed_sp_hz", speed)
        for _ in range(30):
            fed.step(1.0)
        assert fed.proc.mill_hz <= 60.0 and fed.proc.o2_slpm <= 20.0
        return float(fed.output_value("knockout.gpm")), fed.mcc1_kw

    assert knock_out(6553.5) == knock_out(100.0)


@pytest.mark.parametrize(("psig", "share"), [(45.0, 1.0), (11.25, 1.0), (2.8125, 0.5), (0.0, 0.0)])
def test_the_knockout_cools_with_the_glycol_that_is_pumped(psig: float, share: float) -> None:
    """With the pumps stopped the second stage still trimmed the wort to pitching
    temperature. Below half the pump speed the flow falls, and without a pump the
    wort leaves as warm as the first stage left it."""
    fed = brewhouse(autopilot="off")
    fed.proc.kettle.liters, fed.proc.kettle.temp_c = 1800.0, 82.0
    fed.commands.update({
        "knockout.pump_run": True,
        "knockout.to_fv_valve": True,
        "knockout.pump_speed_pct": 70.0,
        "knockout.glycol_valve_pct": 20.0,
    })
    fed.apply_input("utilities/glycol.pump_psig", psig)
    fed.apply_input("utilities/glycol.supply_f", 28.0)
    full = 0.2 * 100.0 / 60.0 * 1.03 * 3800.0  # W/K, the valve at 20 %
    for _ in range(300):
        fed.step(1.0)
    p = fed.proc
    assert p.wort_lpm > 0.0
    hot, out = p.stage1_out_c, p.wort_out_c
    cold = (28.0 - 32.0) / 1.8
    c_wort = p.wort_lpm / 60.0 * 1.06 * 4000.0
    expected = counterflow(hot, cold, c_wort, share * full, 15000.0)
    assert p.glycol_w == pytest.approx(expected.duty_w, rel=0.01)
    assert out == pytest.approx(expected.hot_out, abs=0.1)
    if share == 0.0:
        assert p.glycol_w == 0.0 and out == pytest.approx(hot)


def test_a_mash_waits_for_the_kettle_to_be_knocked_out() -> None:
    """MCC-1 open for 40 min in the first knockout: the second mash ran off into the
    wort still in the kettle, the pump sent the mixture on to the fermenter, and the
    count of the day's brews reached 8,820."""
    fed = brewhouse()
    knocked_out = 0.0
    for second in range(12 * 3600):
        hour = 4.5 + second / 3600.0
        fed.apply_input("power/bus.mcc1.energized", 0.0 if 9.62 <= hour < 10.29 else 1.0)
        fed.step(1.0)
        knocked_out += fed.proc.wort_lpm / 60.0
        assert not (fed.proc.wort_lpm > 0 and fed.proc.runoff_lpm > 0), "raw wort"
    assert fed.proc.brews_completed == 2
    assert knocked_out == pytest.approx(2 * fed.recipe.batch_l, rel=0.04)
    assert fed.pilot.mlt_brew is None and fed.pilot.kettle_brew is None


def write_for(fed: BrewhouseFederate, seconds: int, **commands: float) -> None:
    """Drive the plant as a PLC does: write the commands each second."""
    for _ in range(seconds):
        for tag, value in commands.items():
            fed.write(tag.replace("__", "."), value)
        fed.step(1.0)


def test_the_grist_of_an_aborted_brew_goes_into_the_next_one() -> None:
    """A brew aborted after its milling left its grist in the case, the next one milled a
    whole bill on top, and half of the two stayed for good: the ground truth then said
    HLT_HEAT whenever the brewhouse stood idle."""
    fed = brewhouse(autopilot="off")
    bill = fed.recipe.grain_kg
    mill: dict[str, float] = {"mill.run": True, "mill.auger_run": True, "mill.speed_sp_hz": 50.0}
    write_for(fed, 1010, **mill)
    silo = fed.proc.silo_kg
    assert fed.proc.grist_kg == pytest.approx(bill, rel=0.03)
    write_for(fed, 600, **{"mill.run": False, "mill.auger_run": False})  # aborted: nothing runs
    write_for(fed, 1010, **mill)
    assert fed.proc.grist_kg <= 1.03 * bill and silo - fed.proc.silo_kg < 0.03 * bill
    write_for(fed, 700, **{"mill.run": False, "mill.auger_run": False, "mlt.strike_valve": True})
    assert fed.proc.grist_kg < 0.05 * bill


def silence_the_plc(fed: BrewhouseFederate) -> None:
    """The PLC stops: after HANDOFF_TIMEOUT_S the autopilot drives."""
    assert not fed.autopilot
    for _ in range(int(fed.HANDOFF_TIMEOUT_S) + 5):
        fed.step(1.0)
    assert fed.autopilot


def brew_hours(fed: BrewhouseFederate, hours: float) -> float:
    """Run on; the liters knocked out."""
    out = 0.0
    for _ in range(int(hours * 3600)):
        fed.step(1.0)
        out += fed.proc.wort_lpm / 60.0
    return out


def test_the_autopilot_goes_on_with_the_mash_a_plc_left() -> None:
    """The next brew used to wait for the tun for ever."""
    fed = brewhouse(auto_start=None)
    write_for(fed, 1020, mill__run=1, mill__auger_run=1, mill__speed_sp_hz=50.0, hlt__steam_valve_pct=100.0)
    write_for(fed, 700, mill__run=0, mill__auger_run=0, mill__speed_sp_hz=0.0)
    write_for(fed, 524, mlt__strike_valve=1)
    write_for(fed, 600, mlt__strike_valve=0, mlt__rake_run=1, hlt__steam_valve_pct=0.0)
    grain = fed.proc.grain_kg
    assert grain == pytest.approx(fed.recipe.grain_kg, rel=0.01)
    silence_the_plc(fed)
    assert fed.pilot.mlt_brew is not None and fed.pilot.mlt_brew.phase == "MASH_STEP"
    fed.request_brews(1)
    out = brew_hours(fed, 14)
    assert fed.proc.brews_completed == 2
    assert out == pytest.approx(2 * fed.recipe.batch_l, rel=0.04)


def test_the_autopilot_boils_the_wort_a_plc_left() -> None:
    """The next mash used to run off onto the old wort: 1,200 L of first wort, with
    360 kg of extract, went to the drain with the spent grain."""
    fed = brewhouse(auto_start=None)
    p = fed.proc
    p.kettle.liters, p.kettle.temp_c, p.kettle.plato = 1950.0, 94.0, 15.5
    write_for(fed, 900, kettle__steam_valve_pct=80.0)
    boiled = p.boil_min
    assert boiled > 5.0
    silence_the_plc(fed)
    assert fed.pilot.kettle_brew is not None and fed.pilot.kettle_brew.phase == "BOIL"
    assert p.boil_min > boiled, "the boil goes on where it was"
    fed.request_brews(1)
    out = brew_hours(fed, 14)
    assert fed.proc.brews_completed == 2
    assert out > 2 * 0.9 * fed.recipe.batch_l


@pytest.mark.parametrize("hour", [0.55, 2.45, 3.9])
def test_a_single_write_costs_no_brew_of_the_day(hour: float) -> None:
    """One write from any host stops the autopilot for 300 s. While it milled, that lost
    the brew. A mash that it had already heated to the mash-out waited half a day to cool
    to the first step again."""
    fed = brewhouse()
    knocked_out = 0.0
    for second in range(12 * 3600):
        if second == int(hour * 3600):
            assert fed.pilot.mlt_brew is not None
            assert fed.pilot.mlt_brew.phase == ("VORLAUF" if hour == 2.45 else "MILL")
            fed.write("knockout.glycol_valve_pct", 0.0)
            assert not fed.autopilot
        fed.step(1.0)
        knocked_out += fed.proc.wort_lpm / 60.0
    assert fed.proc.brews_completed == 2
    assert knocked_out == pytest.approx(2 * fed.recipe.batch_l, rel=0.04)


def test_a_takeover_with_nothing_in_the_vessels_starts_nothing() -> None:
    fed = brewhouse(auto_start=None)
    write_for(fed, 60, hlt__steam_valve_pct=10.0)
    silence_the_plc(fed)
    assert fed.pilot.mlt_brew is None and fed.pilot.kettle_brew is None
    assert brew_hours(fed, 1) == 0.0 and fed.proc.brews_completed == 0


def lauter(fed: BrewhouseFederate, seconds: int) -> list[float]:
    """Run a converted mash off with the runoff valve at 60 %; the flow each second."""
    p = fed.proc
    p.grain_kg, p.mlt.liters, p.mlt.temp_c = fed.recipe.grain_kg, 1300.0, 75.0
    fed.commands.update({"mlt.runoff_valve_pct": 60.0, "mlt.sparge_valve_pct": 60.0})
    flow: list[float] = []
    for _ in range(seconds):
        fed.step(1.0)
        flow.append(p.runoff_lpm)
    return flow


def test_a_packed_bed_slows_the_runoff() -> None:
    """The differential pressure rose without end and the wort ran off as before, so a
    rake that failed had no effect."""
    fed = brewhouse(autopilot="off")
    flow = lauter(fed, 6000)
    assert flow[0] == pytest.approx(24.0) and flow[-1] < 0.8 * flow[0]
    assert fed.bed_dp_psi == pytest.approx(2.0, abs=0.01)
    fed.commands["mlt.rake_run"] = True  # the rake opens the bed again
    assert lauter(fed, 900)[-1] == pytest.approx(24.0)


def test_nothing_turns_on_a_dead_bus() -> None:
    """The rake went on turning, and MCC-1 reported its load, while the bus was dead."""
    fed = brewhouse(autopilot="off")
    fed.commands["mlt.rake_run"] = True
    fed.step(1.0)
    assert fed.values()["brewhouse/mlt.rake_running"] is True and fed.mcc1_kw > 2.0
    fed.apply_input("power/bus.mcc1.energized", 0.0)
    fed.step(1.0)
    assert fed.values()["brewhouse/mlt.rake_running"] is False
    assert fed.mcc1_kw == 0.0


def test_wort_stays_in_the_kettle_while_no_fermenter_takes_it() -> None:
    """The cellar has no knockout inlet open. The pump runs, and nothing is lost."""
    fed = brewhouse(autopilot="off")
    fed.proc.kettle.liters = 1000.0
    fed.commands.update({
        "knockout.pump_run": True,
        "knockout.to_fv_valve": True,
        "knockout.pump_speed_pct": 70.0,
    })
    fed.apply_input("cellar/knockout.path_open", 0.0)
    brew_hours(fed, 0.1)
    assert fed.output_value("knockout.gpm") == 0.0
    assert fed.proc.kettle.liters == 1000.0
    fed.apply_input("cellar/knockout.path_open", 1.0)
    brew_hours(fed, 0.1)
    assert float(fed.output_value("knockout.gpm")) > 0.0
    assert fed.proc.kettle.liters < 900.0


def test_a_splash_of_wort_is_not_a_brew() -> None:
    """A brew counts once a knockout has sent 500 L or more."""
    fed = brewhouse(autopilot="off")
    fed.proc.kettle.liters = 300.0
    fed.commands.update({
        "knockout.pump_run": True,
        "knockout.to_fv_valve": True,
        "knockout.pump_speed_pct": 100.0,
    })
    brew_hours(fed, 0.2)
    assert fed.proc.kettle.liters == 0.0 and fed.proc.brews_completed == 0

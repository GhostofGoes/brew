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
                out_l = 0.0
            if fed.on("mlt.strike_valve") and fed.on("hlt.fill_valve"):
                self.cooled_mash_in = True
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
    assert p.overflow_l > 500.0
    assert day.drained_l == pytest.approx(p.drained_l)
    taken_in = day.water_in_l + day.extract_in_kg + 2 * (TUN_RINSE_L + KETTLE_RINSE_L)
    wet_grain = 2 * day.fed.recipe.grain_kg * ABSORPTION_L_KG
    left = sum(day.knocked_out) + day.evaporated_l + wet_grain + day.drained_l + p.dump_l
    assert left + day._tanks() - day.held_l == pytest.approx(taken_in, rel=0.01)
    truth = day.fed.truth()["batch"]
    assert truth["overflow_l"] == p.overflow_l and truth["drained_l"] == p.drained_l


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

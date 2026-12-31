"""Building, utilities, weather, brewhouse, ground truth, and the whole federation."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import socket
import statistics
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, NamedTuple, cast

import pytest
import st_engine
from plc_power_model import DEMAND_DESIGN

from cherrymountain_sim import packaging, simctl, utilities
from cherrymountain_sim.brewhouse import BrewhouseFederate
from cherrymountain_sim.building import BuildingFederate
from cherrymountain_sim.federate import (
    CellarFederate,
    ClockConfig,
    Federate,
    HelicsConfig,
    Value,
    build,
)
from cherrymountain_sim.groundtruth import TruthWriter
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.plcloop import PlcEngine, PlcLink
from cherrymountain_sim.power import PowerFederate
from cherrymountain_sim.simctl import EVENT_TARGETS, EventApi, EventRequest
from cherrymountain_sim.tariff import Tariff
from cherrymountain_sim.utilities import (
    GLYCOL_CP,
    UtilitiesFederate,
    chiller_cop,
    ph_of,
)
from cherrymountain_sim.weather import (
    Epw,
    WeatherFederate,
    WeatherSettings,
    barometric_correction,
    groundwater_f,
    standard_pressure_kpa,
    synthetic,
)

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated"


@pytest.fixture(scope="module")
def full() -> HelicsConfig:
    """The full variant's helics.json."""
    return HelicsConfig.load(GENERATED / "full" / "helics.json")


def test_cellar_co2_steady_state_hand_calc(full: HelicsConfig) -> None:
    """V·dC/dt = G·1e6 + Q·(C_out - C): 1 g/s of CO2 at ρ = 1.51 kg/m³ into
    0.3 m³/s of exhaust and infiltration settles at 420 + 6.62e-4/0.3·1e6 =
    2,627 ppm. The panel acts on its highest sensor, which reads 1.25 x 1.04 of
    that (3,415 ppm), below the 3,500 ppm purge stop, so normal venting never
    cycles tier 1 and purge fans that run stop again."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    fed.commands["bas-vent.purge_fan_1"] = False  # hold the fans off
    fed.commands["bas-vent.purge_fan_2"] = False
    fed.apply_input("cellar/co2.vent_gps", 1.0)
    for _ in range(int(12 * 3600 / 10)):
        fed.step(10.0)
    assert fed.cel.co2_ppm == pytest.approx(420 + 1e-3 / 1.51 / 0.3 * 1e6, rel=0.01)
    assert fed.values()["building/bas-vent.co2_tier_1"] is False
    assert fed.values()["building/bas-vent.co2_4_ppm"] == pytest.approx(3415, rel=0.01)
    fed.cel.purge = True
    fed.step(10.0)
    assert fed.cel.purge is False


def test_purge_fans_start_at_tier_1(full: HelicsConfig) -> None:
    """A CO2 release trips tier 1 (5,000 ppm), the purge fans run, and the
    room recovers once the release stops."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    fed.apply_input("cellar/co2.vent_gps", 40.0)
    for _ in range(60):
        fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.co2_tier_1"] is True
    assert vals["building/bas-vent.purge_fan_1_status"] is True
    peak = fed.cel.co2_ppm
    fed.apply_input("cellar/co2.vent_gps", 0.0)
    for _ in range(360):
        fed.step(10.0)
    assert fed.cel.co2_ppm < peak / 3  # fans stop at 3,500 ppm sensed
    # a BACnet write overrides the local logic (priority array)
    fed.handle_message(json.dumps([{"tag": "bas-vent.purge_fan_1", "value": True}]))
    fed.step(10.0)
    assert fed.values()["building/bas-vent.purge_fan_1"] is True
    # ... until the write is released (a relinquish: a null value)
    released = json.dumps([{"tag": "bas-vent.purge_fan_1", "value": None}])
    assert fed.handle_message(released) == ["bas-vent.purge_fan_1"]
    fed.step(10.0)
    assert fed.values()["building/bas-vent.purge_fan_1"] is False


@pytest.mark.parametrize("name", ["brewhouse", "utilities", "power", "building"])
@pytest.mark.parametrize("value", ["abc", float("nan"), float("inf"), [1], {"a": 1}])
def test_a_write_that_is_not_a_number_is_dropped(
    full: HelicsConfig, name: str, value: object
) -> None:
    """These federates read commands with float() when they step, so a write
    they cannot use is refused when it arrives; it used to stop the federate
    at its next step, for the rest of the run."""
    fed = build(full, name)
    period = float(full.federates[name].period_s)
    fed.step(period)
    for tag in full.federates[name].accepted_updates:
        assert fed.handle_message(json.dumps([{"tag": tag, "value": value}])) == []
    fed.step(period)
    assert fed.t == 2 * period


@pytest.mark.parametrize(
    "name", ["brewhouse", "cellar", "utilities", "packaging", "power", "building"]
)
def test_a_write_past_the_range_acts_as_the_end_of_it(full: HelicsConfig, name: str) -> None:
    """A 16-bit register holds 6553.5 % for a pump speed, and the cube law made a
    gigawatt of that on MCC-1: the main breaker tripped and the plant went dark.
    No equipment goes past the range of its tag, so no output of the plant does
    either."""
    cfg = full.federates[name]
    assert cfg.update_ranges

    def outputs(past: float) -> dict[str, Value]:
        fed = build(full, name)
        for tag in cfg.accepted_updates:
            if tag in cfg.update_ranges:
                low, high = cfg.update_ranges[tag]
                fed.write(tag, high + past if past >= 0.0 else low + past)
            else:
                fed.write(tag, 1)  # every pump runs, every valve is open
        for _ in range(10):
            fed.step(cfg.period_s)
        return fed.values()

    assert outputs(6453.5) == outputs(0.0)
    assert outputs(-6553.5) == outputs(-1e-9)


def test_a_code_out_of_range_is_not_the_nearest_code(full: HelicsConfig) -> None:
    """PackML commands end at 9 (Clear): a write of 65535 clears nothing."""
    assert "filler.cmd" not in full.federates["packaging"].update_ranges
    fed = build(full, "packaging")
    fed.write("filler.cmd", 8)  # Abort
    fed.write("filler.cmd", 65535)
    assert fed.value(fed.devices["filler"].model_copy(update={"point": "cmd"})) == 8.0


def test_a_null_write_hands_a_point_back_to_the_controller(full: HelicsConfig) -> None:
    """The BACnet module sends a null value when the last command on a point is
    relinquished (the form ot-sim's I/O module passes on): the controller's own
    logic runs the point again. Life safety: a purge fan that was commanded off
    starts as soon as the override is given up."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    off = json.dumps([{"tag": "bas-vent.purge_fan_1", "value": 0.0}, {"tag": "bas-vent.purge_fan_2", "value": 0.0}])
    assert fed.handle_message(off) == ["bas-vent.purge_fan_1", "bas-vent.purge_fan_2"]
    fed.apply_input("cellar/co2.vent_gps", 40.0)
    for _ in range(60):
        fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.co2_tier_1"] is True
    assert not vals["building/bas-vent.purge_fan_1"]  # the override holds the fans off
    assert not vals["building/bas-vent.purge_fan_1_status"]
    assert fed.truth()["building"]["overrides"] == ["bas-vent.purge_fan_1", "bas-vent.purge_fan_2"]
    released = json.dumps([{"tag": "bas-vent.purge_fan_1", "value": None}])
    assert fed.handle_message(released) == ["bas-vent.purge_fan_1"]
    fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.purge_fan_1"] is True
    assert vals["building/bas-vent.purge_fan_1_status"] is True
    assert not vals["building/bas-vent.purge_fan_2"]  # still commanded off
    assert fed.truth()["building"]["overrides"] == ["bas-vent.purge_fan_2"]
    # A setpoint goes back to the controller's own value the same way.
    fed.handle_message(json.dumps([{"tag": "bas-coldroom.setpoint_f", "value": 40.0}]))
    assert fed.num("bas-coldroom.setpoint_f") == 40.0
    fed.handle_message(json.dumps([{"tag": "bas-coldroom.setpoint_f", "value": None}]))
    assert fed.num("bas-coldroom.setpoint_f") == 36.0


def test_co2_relay_trips_at_tier_2_and_without_detection(full: HelicsConfig) -> None:
    """The hardwired gas-detection relay to rio-cellar (DESIGN.md §6.6 #6) is
    energized below tier 2, drops at 15,000 ppm, and drops when the detection panel
    has no power: EP-1 is dead and its battery empty. EP-1 alone used to drop it,
    but the panel has a standby battery (DESIGN.md §6.7). The cellar federate
    republishes it as the rio-cellar discrete input that plc-cellar's carbonation
    interlock reads."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    assert bld.values()["building/vent.co2_relay_ok"] == 1.0
    bld.apply_input("cellar/co2.vent_gps", 400.0)
    while not bld.cel.tiers[1]:
        bld.step(10.0)
    assert bld.values()["building/vent.co2_relay_ok"] == 0.0
    bld2 = build(full, "building")
    assert isinstance(bld2, BuildingFederate)
    bld2.apply_input("power/bus.ep1.energized", False)
    bld2.step(10.0)
    assert bld2.values()["building/vent.co2_relay_ok"] == 1.0
    bld2.cel.battery_h = 0.0
    bld2.step(10.0)
    assert bld2.values()["building/vent.co2_relay_ok"] == 0.0

    cel = build(full, "cellar")
    # De-energize to trip: open until the building federate first reports.
    assert cel.values()["cellar/gasrelay.co2_ok"] is False
    cel.apply_input("building/vent.co2_relay_ok", 1.0)
    assert cel.values()["cellar/gasrelay.co2_ok"] is True
    cel.apply_input("building/vent.co2_relay_ok", 0.0)
    assert cel.values()["cellar/gasrelay.co2_ok"] is False


def test_the_building_vents_as_much_co2_as_the_cellar_released(full: HelicsConfig) -> None:
    """The spunding and relief valves vent in pulses of a second. A building that
    steps every 10 s sampled them: it missed 9 pulses of 10, or took one for ten."""
    assert full.federates["building"].period_s == full.federates["cellar"].period_s
    for offset in range(10):
        fed = build(full, "building")
        assert isinstance(fed, BuildingFederate)
        fed.settings = fed.settings.model_copy(update={"cellar_infiltration_m3s": 0.0})
        period = round(full.federates["building"].period_s)
        before = fed.cel.co2_ppm
        for t in range(0, 1200):  # 20 g/s for 1 s of every 10
            if t % period == 0:
                fed.apply_input("cellar/co2.vent_gps", 20.0 if t % 10 == offset else 0.0)
                fed.step(float(period))
        rise = 120 * 20.0 / 1000.0 / 1.51 / fed.settings.cellar_volume_m3 * 1e6
        assert fed.cel.co2_ppm - before == pytest.approx(rise, rel=0.01)


def test_defrost_and_occupancy_writes_reach_the_equipment(full: HelicsConfig) -> None:
    """A defrost command heated the coil but did not lock the compressor out, and
    an occupancy command moved the setpoints but not the fan and the outdoor air."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    fed.clock = fed.clock.model_copy(update={"start": fed.clock.start.replace(hour=1)})
    fed.apply_input("weather/ambient.temp_f", 60.0)
    fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-rtu-taproom.econ_pct"] == 0.0 and not vals["building/bas-rtu-taproom.supply_fan"]
    fed.write("bas-rtu-taproom.occ_mode", 1.0)
    fed.write("bas-coldroom.defrost", True)
    for _ in range(360 * 9 + 180):  # 9.5 h
        fed.step(10.0)
        assert not fed.values()["building/bas-coldroom.compressor"]
        if fed.t == 60.0:
            vals = fed.values()
            assert vals["building/bas-rtu-taproom.supply_fan"] is True
            assert float(vals["building/bas-rtu-taproom.econ_pct"]) >= 20.0
    assert float(fed.values()["building/bas-coldroom.room_temp_f"]) > 42.0


@pytest.mark.parametrize(
    ("mode", "outdoor_f", "zone_c", "damper", "compressors"),
    [
        (1.0, 64.0, 24.0, 100.0, 0),
        (1.0, 64.0, 25.5, 100.0, 1),
        (1.0, 90.0, 24.0, 20.0, 1),
        (1.0, 90.0, 25.5, 20.0, 2),
        (2.0, 64.0, 30.0, 0.0, 1),  # closed, so the damper stays shut
    ],
)
def test_the_economizer_takes_the_first_cooling_stage(
    full: HelicsConfig, mode: float, outdoor_f: float, zone_c: float, damper: float, compressors: int
) -> None:
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    fed.write("bas-rtu-taproom.occ_mode", mode)
    fed.apply_input("weather/ambient.temp_f", outdoor_f)
    fed.tap.t_air_c, fed.tap.co2_ppm = zone_c, 500.0
    fed.step(1.0)
    vals = fed.values()
    assert vals["building/bas-rtu-taproom.econ_pct"] == damper
    stages = [vals[f"building/bas-rtu-taproom.cool_stage{n}"] for n in (1, 2)]
    assert stages == [compressors >= 1, compressors == 2]
    assert vals["building/bas-rtu-taproom.power_kw"] == pytest.approx(1.5 + 5.25 * compressors)
    # The unit blows the outdoor air that the damper lets in, plus the fan's heat.
    if damper == 100.0:
        assert float(vals["building/bas-rtu-taproom.supply_air_f"]) < outdoor_f + 3.0
    if compressors:
        assert float(vals["building/bas-rtu-taproom.supply_air_f"]) < float(vals["building/bas-rtu-taproom.zone_temp_f"]) - 5.0


def test_the_fans_draw_nothing_with_their_bus_dead(full: HelicsConfig) -> None:
    """The ground truth showed the kilowatts of fans that stood."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    for point in ("purge_fan_1", "area_exhaust", "mua_enable"):
        fed.write(f"bas-vent.{point}", 1.0)
    # 3 kW, and the kettle exhaust at its idle speed
    assert fed.values()["building/load.fans.kw"] == pytest.approx(3.0, abs=0.05)
    fed.apply_input("power/bus.ep1.energized", 0.0)
    assert fed.values()["building/load.fans.kw"] == 0.0


def test_the_defrost_heater_is_off_with_its_bus_dead(full: HelicsConfig) -> None:
    """The heater warmed the cold room in an outage without a genset, and its
    kilowatt was on the dead bus."""
    warmed: dict[int, float] = {}
    for hour in (6, 7):  # a defrost starts at 06:00, none at 07:00
        fed = build(full, "building")
        assert isinstance(fed, BuildingFederate)
        fed.clock = fed.clock.model_copy(update={"start": fed.clock.start.replace(hour=hour, minute=0)})
        fed.rng.random = lambda: 1.0  # nobody opens the door
        fed.apply_input("power/bus.ep1.energized", 0.0)
        before = fed.cold.temp_c
        for _ in range(110):
            fed.step(10.0)
            assert fed.values()["building/load.coldroom.kw"] == 0.0
        assert fed.on("bas-coldroom.defrost") is (hour == 6)
        warmed[hour] = fed.cold.temp_c - before
    assert warmed[6] == pytest.approx(warmed[7]) and warmed[7] > 0.0


def test_taproom_and_cold_room_hold_setpoints(full: HelicsConfig) -> None:
    """On a hot afternoon RTU-1 holds the taproom near 74 °F and the cold room
    stays near 36 °F."""
    fed = build(full, "building")
    fed.apply_input("weather/ambient.temp_f", 95.0)
    fed.apply_input("weather/ghi.wm2", 800.0)
    fed.clock = fed.clock.model_copy(update={"start": fed.clock.start.replace(hour=12)})
    for _ in range(int(6 * 3600 / 10)):
        fed.step(10.0)
    vals = fed.values()
    assert 72.0 < float(vals["building/bas-rtu-taproom.zone_temp_f"]) < 77.0
    assert 33.0 < float(vals["building/bas-coldroom.room_temp_f"]) < 39.5
    assert float(vals["building/load.rtu.kw"]) > 1.0


def test_weather_models() -> None:
    """Barometric correction from Golden (1,829 m) to the site (1,585 m), the
    standard site pressure, and a July afternoon in the synthetic model."""
    p = barometric_correction(82.1, 1829.0, 1585.0, 15.0)
    assert p == pytest.approx(82.1 * 1.0298, rel=0.002)
    assert standard_pressure_kpa(1585.0) == pytest.approx(83.7, abs=0.1)
    noon = synthetic(dt.datetime.fromisoformat("2026-07-15T13:00:00-06:00"))
    night = synthetic(dt.datetime.fromisoformat("2026-07-15T03:00:00-06:00"))
    assert noon.ghi_wm2 > 800 and night.ghi_wm2 == 0
    assert 80 < noon.temp_c * 1.8 + 32 < 95 and night.temp_c < noon.temp_c
    assert groundwater_f(dt.datetime(2026, 9, 22)) > groundwater_f(
        dt.datetime(2026, 3, 22)
    )


def test_an_epw_file_is_read_in_the_stations_standard_time(tmp_path: Path) -> None:
    """EPW records are in standard time, and a TMY year has no 29 February. Read
    with the site's summer clock, the sun stood highest at noon MDT, an hour early,
    and after February of a leap year every day was the day after."""
    lines = ["LOCATION,Golden-NREL,CO,USA,TMY3,724666,39.74,-105.18,-7.0,1829.0", *["header"] * 7]
    day = dt.date(2001, 1, 1)
    for n in range(365):
        d = day + dt.timedelta(days=n)
        for hour in range(1, 25):  # the sun is highest at 12:00, between hours 12 and 13
            ghi = max(900.0 - 150.0 * abs(hour - 12.5), 0.0)
            f = [1998, d.month, d.day, hour, 0, "?", d.day + 100 * d.month, 0, 40, 82100, 0, 0, 0, ghi, 0, 0]
            lines.append(",".join(str(x) for x in f))
    path = tmp_path / "golden.epw"
    path.write_text("\n".join(lines), encoding="utf-8")
    epw = Epw(path, 1829.0, 1585.0)
    july = dt.datetime.fromisoformat("2026-07-15T00:00:00-06:00")
    hours = [july + dt.timedelta(minutes=30 * n) for n in range(48)]
    peak = [t.hour + t.minute / 60 for t in hours if epw.at(t).ghi_wm2 == epw.at(july.replace(hour=13)).ghi_wm2]
    assert sum(peak) / len(peak) == 13.0
    assert max(epw.at(t).ghi_wm2 for t in hours) == epw.at(july.replace(hour=13)).ghi_wm2
    # the synthetic "temperature" is the date: every date reads its own record
    for text, date in [
        ("2028-02-28", 228), ("2028-02-29", 228), ("2028-03-01", 301), ("2028-12-31", 1231), ("2026-12-31", 1231),
    ]:
        assert epw.at(dt.datetime.fromisoformat(f"{text}T12:00:00-07:00")).temp_c == date


def test_glycol_holds_and_a_chiller_fault_warms_it(full: HelicsConfig) -> None:
    """Two stages hold 28 °F under a 20 kW load; with one compressor failed the
    supply drifts up past the 34 °F alarm."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.apply_input("cellar/glycol.load_kw", 20.0)
    fed.apply_input("weather/ambient.temp_f", 95.0)
    for _ in range(3600):
        fed.step(1.0)
    assert fed.output_value("glycol.supply_f") == pytest.approx(28.0, abs=2.0)
    fed.apply_input("cellar/glycol.load_kw", 40.0)
    fed.handle_message(
        json.dumps({"event": {"type": "chiller-fault", "params": {"compressor": 2}}})
    )
    for _ in range(3 * 3600):
        fed.step(1.0)
    assert float(fed.output_value("glycol.supply_f")) > 34.0
    assert fed.values()["utilities/chiller.fault"] is True


def test_the_chillers_electricity_is_that_of_28_degree_glycol(full: HelicsConfig) -> None:
    """The COP was 3.2 at 95 °F outdoors and up to 5 in winter, as good as with 45 °F
    water. The maker's table (York YCAL0022EE, 40 to 50 °F water), carried on to 28 °F
    glycol at 6,000 ft, gives 2.2 at 95 °F and 3.2 at 75 °F, and the head pressure control
    holds the winter's at what it is at 60 °F."""
    lcwt = (40.0, 42.0, 44.0, 45.0, 46.0, 48.0, 50.0)
    eer = {95.0: (9.5, 9.7, 10.0, 10.1, 10.2, 10.5, 10.7), 75.0: (13.5, 13.8, 14.2, 14.3, 14.5, 14.8, 15.1)}
    site = (0.973 / 0.994) * (0.990 / 1.025)  # capacity and power: 30 % glycol, 6,000 ft
    for amb_f, row in eer.items():
        slope, start = statistics.linear_regression(lcwt, row)
        assert chiller_cop(amb_f) == pytest.approx((start + slope * 28.0) / 3.412 * site, abs=0.12), amb_f
    assert chiller_cop(20.0) == chiller_cop(55.0) == 3.8
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.apply_input("cellar/glycol.load_kw", 60.0)
    fed.apply_input("weather/ambient.temp_f", 95.0)
    for _ in range(1800):
        fed.step(1.0)
    assert fed.gly.stage1 and fed.gly.stage2
    assert fed.gly.chiller_kw == pytest.approx(2 * 26.5 / 2.2)


@pytest.mark.parametrize("outdoors_f", [0.0, 95.0])
def test_the_glycol_piping_takes_heat_from_the_room_it_is_in(full: HelicsConfig, outdoors_f: float) -> None:
    """The reservoir and the piping took their heat from the outdoor air: in a cold night
    they gained nothing, or cooled the glycol. They stand in a 68 °F cellar."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.commands |= {"chiller.enable": False, "glycol.pump_run": False}
    fed.settings = fed.settings.model_copy(update={"autopilot": "off"})
    fed.apply_input("cellar/glycol.load_kw", 0.0)
    fed.apply_input("weather/ambient.temp_f", outdoors_f)
    fed.apply_input("building/cellar.temp_f", 68.0)
    before = fed.gly.temp_c
    for _ in range(600):
        fed.step(1.0)
    gained_kw = (fed.gly.temp_c - before) * fed.gly.mass_kg * GLYCOL_CP / 600.0 / 1e3
    assert gained_kw == pytest.approx(0.1 * (20.0 - before), rel=0.01)


def test_the_evaporators_fans_heat_the_cold_room(full: HelicsConfig) -> None:
    """The fans draw 0.3 kW day and night, and none of it was in the room's heat balance."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    fed.clock = fed.clock.model_copy(update={"start": fed.clock.start.replace(hour=3, minute=0)})
    fed.cold.temp_c = 2.0  # under the setpoint: the compressor stands; nobody opens the door
    rate: dict[bool, float] = {}
    for live in (True, False):
        fed.apply_input("power/bus.ep1.energized", live)
        before = fed.cold.temp_c
        for _ in range(600):
            fed.step(1.0)
        assert not fed.cold.compressor and fed.cold.door_open_s == 0.0
        walls = fed.cold.ua * (20.0 - fed.cold.temp_c)
        rate[live] = (fed.cold.temp_c - before) * fed.cold.capacity_j_k / 600.0 - walls
    assert rate[True] == pytest.approx(300.0, abs=5.0) and rate[False] == pytest.approx(0.0, abs=5.0)


def test_wastewater_is_neutralized(full: HelicsConfig) -> None:
    """A caustic dump raises the pH; the dosing brings it back into 6-9 and the
    discharge runs."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.wwn.base_mol = 0.05 * fed.wwn.liters  # 0.05 M NaOH
    assert ph_of(0.05) > 11
    for _ in range(2 * 3600):
        fed.step(1.0)
    assert 6.0 <= fed.ph <= 9.0
    assert fed.wwn.discharged_l > 0
    assert ph_of(0.0) == pytest.approx(7.0)


def test_the_operator_empties_the_neutralization_tank_between_two_levels(full: HelicsConfig) -> None:
    """The built-in operator's discharge valve followed a small inflow at one level,
    as plc-utilities' did."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate) and fed.autopilot
    fed.apply_input("brewhouse/drain.gpm", 2.0)
    valve: list[bool] = []
    for _ in range(4 * 3600):
        fed.step(1.0)
        valve.append(fed.on("wwn.discharge_valve"))
    assert fed.wwn.discharged_l > 1000.0
    assert 2 <= sum(a != b for a, b in zip(valve, valve[1:], strict=False)) < 10


def test_the_ro_skid_makes_what_a_brew_day_takes(full: HelicsConfig) -> None:
    """The skid ran all day on every day, and the cold liquor tank filled at three
    times what it makes. It now runs for the liters the brewhouse takes, and its
    tank carries a double brew without running empty."""
    lf = LocalFederation(full, ["brewhouse", "utilities"])
    utl = lf.feds["utilities"]
    assert isinstance(utl, UtilitiesFederate)
    start_l = lowest_l = utl.ro_l
    made_l = taken_l = 0.0
    runs = 0
    for _ in range(14 * 3600):
        was_running = utl.ro_running
        lf.step(1.0)
        made_l += float(lf.values["utilities/ro.permeate_gpm"]) * utilities.LPM_PER_GPM / 60.0
        taken_l += float(lf.values["brewhouse/ro.draw_gpm"]) * utilities.LPM_PER_GPM / 60.0
        lowest_l = min(lowest_l, utl.ro_l)
        runs += utl.ro_running and not was_running
    assert taken_l > 5000.0
    assert made_l - taken_l == pytest.approx(utl.ro_l - start_l, abs=5.0)
    assert lowest_l > 0.2 * utilities.RO_TANK_L
    assert not utl.ro_running and utl.ro_pct >= utilities.RO_START_PCT  # full again
    assert runs <= 5


def test_the_cold_liquor_tank_takes_no_water_without_permeate(full: HelicsConfig) -> None:
    lf = LocalFederation(full, ["brewhouse", "utilities"])
    brew, utl = lf.feds["brewhouse"], lf.feds["utilities"]
    assert isinstance(brew, BrewhouseFederate) and isinstance(utl, UtilitiesFederate)

    def filled_l(seconds: int, run: bool) -> float:
        """What the cold liquor tank gains in this time, with its fill valve open."""
        brew.write("clt.fill_valve", True)
        utl.write("ro.run", run)
        lf.run(3)
        before = brew.proc.clt.liters
        lf.run(seconds)
        return brew.proc.clt.liters - before

    brew.proc.clt.liters = 1000.0
    minute_l = 10.0 * utilities.LPM_PER_GPM  # what the skid makes in one
    assert filled_l(60, run=False) == pytest.approx(3 * minute_l, rel=0.01)
    utl.ro_l = 0.0
    assert filled_l(60, run=False) == 0.0
    assert filled_l(60, run=True) == pytest.approx(minute_l, rel=0.05)
    assert utl.ro_l < 2 * utilities.RO_TANK_MIN_L


def test_brewhouse_brew_day(full: HelicsConfig) -> None:
    """The autopilot runs a double brew: knockout at 64 °F, steam within the
    200 kW boiler, two brews completed by mid-afternoon, and no motor left running
    after them (the rake turned in the empty tun until the next brew day)."""
    fed = build(full, "brewhouse")
    assert isinstance(fed, BrewhouseFederate)
    knockout: list[float] = []
    steam: list[float] = []
    for _ in range(10 * 3600):
        fed.step(1.0)
        steam.append(float(fed.output_value("steam.demand_kw")))
        if float(fed.output_value("knockout.gpm")) > 0:
            knockout.append(float(fed.values()["brewhouse/knockout.wort_out_f"]))
    assert fed.output_value("batch.completed") == 2.0
    assert not fed.rake_running and fed.mcc1_kw == pytest.approx(0.6)  # the controls
    assert max(steam) <= 200.0
    tail = knockout[len(knockout) // 4 :]
    assert sum(tail) / len(tail) == pytest.approx(64.0, abs=1.0)


def test_truth_documents(full: HelicsConfig) -> None:
    """Ground truth: one bulk index line plus one document per record."""
    fed = build(full, "cellar")
    writer = TruthWriter(None, "cellar", "full")
    wall = dt.datetime(2026, 11, 9, 23, 59, 30, tzinfo=dt.UTC)
    index, doc_id, doc = writer.document(fed, wall)
    # The wall clock dates the document and its index (the clock Malcolm and
    # Wazuh use); the simulated time rides along.
    assert index == "cherrymountain-truth-cellar-2026.11.09"
    assert doc["@timestamp"] == "2026-11-09T23:59:30+00:00"
    assert doc["sim_time"] == "2026-07-15T04:30:00-06:00"
    assert doc["federate"] == "cellar" and "fermenters" in doc
    body = TruthWriter.bulk_body([(index, doc_id, doc)]).decode().splitlines()
    assert json.loads(body[0]) == {"index": {"_index": index, "_id": doc_id}}


def test_ground_truth_has_what_was_published_and_the_state_without_noise(
    full: HelicsConfig,
) -> None:
    """``values`` are the readings the PLC got (each reading draws new noise),
    and the noise-free temperatures and pressures are beside them."""
    fed = build(full, "cellar")
    for _ in range(3):
        fed.step(1.0)
    published = fed.values()
    doc = TruthWriter(None, "cellar", "full").document(fed, values=published)[2]
    assert doc["values"] == published
    assert isinstance(fed, CellarFederate)
    fv = fed.cellar.fermenters["FV102"]
    truth = doc["fermenters"]["FV102"]
    assert truth["temp_side_f"] == fv.zone_temp_f("side")
    assert truth["temp_cone_f"] == fv.zone_temp_f("cone")
    assert (
        truth["pressure_psia"]
        == fv.pressure_psia
        != published["cellar/fv102.pressure_psia"]
    )
    bbt = doc["bright_tanks"]["BBT202"]
    assert bbt["pressure_psia"] == fed.cellar.bbts["BBT202"].read("pressure_psia")
    assert bbt["temp_f"] == pytest.approx(published["cellar/bbt202.temp_f"], abs=0.2)


def test_every_event_is_recorded_by_all_who_take_part(full: HelicsConfig) -> None:
    """One event of each kind through the API: the weather federate records that
    it was accepted and its owner that it was applied, each in a document of its
    own (the white cell's "Scenario events" panel). Only weather-step used to be
    recorded."""
    lf = LocalFederation(full)
    weather = lf.feds["weather"]
    assert isinstance(weather, WeatherFederate)
    weather.api = EventApi("full", weather.vessels())
    writers = {name: TruthWriter(None, name, "full") for name in lf.feds}
    needed: dict[str, dict[str, object]] = {
        "utility-breaker": {"action": "open"},
        "co2-release": {"fv": "FV-102"},
        "spunding-fault": {"fv": "FV-102"},
        "purge-fans": {"action": "on"},
        "weather-step": {"delta_f": 10},
        "co2-leak": {"zone": "tank"},
        "withdraw-batch": {"batch_id": "B-1"},
    }
    ids = {
        kind: weather.api.accept({"event": kind, **needed.get(kind, {})}).id
        for kind in EVENT_TARGETS
    }
    found: dict[tuple[str, str], set[str]] = {}
    for _ in range(12):
        lf.step()
        for name, fed in lf.feds.items():
            log, fed.event_log = fed.event_log, []
            for record in log:
                doc = writers[name].event_document(fed, record)[2]
                assert (
                    doc["federate"] == name and doc["event"]["target"] == record.target
                )
                key = (doc["event"]["id"], doc["event"]["type"])
                found.setdefault(key, set()).add(f"{name} {doc['event']['state']}")
    assert found == {
        (ids[kind], kind): {"weather accepted", f"{target} applied"}
        for kind, target in EVENT_TARGETS.items()
    }


@pytest.mark.parametrize(
    ("target", "event", "params"),
    [
        ("power", "utility-breaker", {"action": "open"}),
        ("brewhouse", "start-batch", {"brews": 1}),
        ("brewhouse", "withdraw-batch", {"batch_id": "B-1"}),
        ("power", "genset-exercise", {"action": "start"}),
        ("utilities", "chiller-fault", {"compressor": 1}),
        ("cellar", "co2-release", {"fv": "FV-102", "rate": "high", "duration": 240}),
        ("packaging", "jam", {"machine": "kegger", "duration": 60}),
        ("weather", "weather-step", {"delta_f": 40, "duration": 240}),
        ("utilities", "cip-panel", {"circuit": "bh"}),
        ("building", "co2-leak", {"zone": "tank", "rate": "high", "duration": 240}),
        ("building", "gas-detection", {"action": "fail"}),
        ("building", "gas-detection", {"action": "battery-fail"}),
        ("utilities", "refrigerant-leak", {"rate": "high"}),
        ("power", "bess-thermal", {"action": "start"}),
    ],
)
def test_an_event_moves_no_point_out_of_its_range(
    full: HelicsConfig, target: str, event: str, params: dict[str, object]
) -> None:
    """An outage took the glycol return to 114 degF, on a tag of 0 to 100."""
    tags = json.loads((GENERATED / "full" / "tags.json").read_text())["tags"]
    ranges = {t["helics_key"]: t["range"] for t in tags if t.get("range") and t.get("helics_key")}
    lf = LocalFederation(full)
    lf.run(60)
    lf.feds[target].handle_message(json.dumps({"event": {"type": event, "params": params}}))
    outside: dict[str, float] = {}
    for _ in range(300):
        lf.step()
        for key, (low, high) in ranges.items():
            value = float(lf.values.get(key, low))
            if not low - 1e-6 <= value <= high + 1e-6:
                outside[key] = value
    assert outside == {}


def test_an_event_a_federate_cannot_use_is_recorded_as_dropped(
    full: HelicsConfig,
) -> None:
    """A release at a vessel the plant does not have changes nothing: it used to
    gas the cellar while no vessel showed a leak."""
    fed = build(full, "cellar")
    event = {"type": "co2-release", "params": {"fv": "FV-999"}, "id": "x"}
    assert fed.handle_message(json.dumps({"event": event})) == []
    fed.step(1.0)
    assert [(r.state, r.event.id) for r in fed.event_log] == [("dropped", "x")]
    assert float(fed.output_value("co2.vent_gps")) < 5.0  # a release adds 40 g/s
    event["params"] = {"fv": "fv-102"}
    fed.handle_message(json.dumps({"event": event}))
    fed.step(1.0)
    assert fed.output_value("fv102.leak_gps") == 40.0


def test_event_durations_accept_sane_values() -> None:
    """Durations the federates can use pass: the defaults (absent), a day, and a
    zero weather-step (hold the step until the next one)."""
    good: list[dict[str, object]] = [
        {"event": "co2-release", "fv": "FV-102", "duration": 30},
        {"event": "co2-release", "fv": "bbt-202"},
        {"event": "jam", "duration": 86400},
        {"event": "jam", "machine": "filler", "duration": 12.5},
        {"event": "weather-step", "delta_f": -20, "duration": 0},
        {"event": "weather-step", "delta_f": 5.5, "duration": 3600},
    ]
    for body in good:
        EventRequest.model_validate(body)


def test_a_bad_event_or_message_does_not_stop_the_federate(
    full: HelicsConfig, caplog: pytest.LogCaptureFixture
) -> None:
    """An event whose parameters the federate cannot use, a malformed event, and
    a bad write are logged and dropped; the federate keeps stepping."""
    fed = build(full, "cellar")
    fed.step(1.0)
    t0 = fed.t
    bad_payloads: list[str] = [
        json.dumps({"event": {"type": "co2-release", "params": {"fv": "FV-102", "duration": "ten"}}}),
        json.dumps({"event": {"type": "co2-release", "params": {"fv": "FV-999"}}}),
        json.dumps({"event": 5}),
        json.dumps({"event": {"params": {}}}),
        json.dumps([5, "x", None]),
        json.dumps([{"tag": "fv101.spund_sp_psia", "value": "abc"}]),
        json.dumps(7),
    ]
    with caplog.at_level("WARNING"):
        for payload in bad_payloads:
            fed.handle_message(payload)
    assert not fed.events
    fed.step(1.0)
    fed.step(1.0)
    assert fed.t == t0 + 2.0
    # A good event after the bad ones still works.
    good = json.dumps(
        {"event": {"type": "co2-release", "params": {"fv": "FV-102", "duration": 30}}}
    )
    assert fed.handle_message(good) == ["event:co2-release"]
    assert len(fed.events) == 1


def test_the_event_api_knows_the_plant(full: HelicsConfig) -> None:
    """The lists the API checks an event against are the federates' own."""
    circuits = {route.removeprefix("route_") for route in utilities.CIP_ROUTES}
    assert set(simctl.CIP_CIRCUITS) == {*circuits, "none"}
    assert set(simctl.JAM_MACHINES) == {*packaging.SPECS, "capper", "depalletizer"}
    assert set(simctl.EVENT_PARAMS) == set(EVENT_TARGETS)
    weather, cellar = build(full, "weather"), build(full, "cellar")
    assert isinstance(weather, WeatherFederate) and isinstance(cellar, CellarFederate)
    assert weather.vessels() == {*cellar.cellar.fermenters, *cellar.cellar.bbts}


@pytest.mark.parametrize(
    ("site", "event", "missing"),
    [
        ("cs", {"event": "utility-breaker", "action": "open"}, "power"),
        ("fc", {"event": "genset-exercise"}, "power"),
        ("fc", {"event": "jam"}, "packaging"),
    ],
)
def test_the_event_api_refuses_an_event_for_an_area_that_a_site_lacks(
    site: str, event: dict[str, object], missing: str
) -> None:
    """Two sites of the fleet have no power system, and the pub packages nothing. The
    API took such an event with a 202, and the weather federate then dropped it."""
    fed = build(HelicsConfig.load(GENERATED / "fleet" / site / "helics.json"), "weather")
    assert isinstance(fed, WeatherFederate)
    fed.settings = fed.settings.model_copy(update={"event_api_port": 0})
    fed.start_api(site)
    assert fed.api is not None
    try:
        with pytest.raises(ValueError, match=f"no {missing} federate"):
            fed.api.accept(event)
        for good in ({"event": "start-batch"}, {"event": "weather-step", "delta_f": 5}):
            assert fed.api.accept(good).event == good["event"]
    finally:
        fed.api.close()


def test_the_event_api_leaves_8080_to_the_helics_broker(full: HelicsConfig) -> None:
    """phenix's helics app starts the root broker with its web server on port 8080
    of every interface of sim-ctl. The weather federate, on the same host, could
    not bind it and would end before it joins the federation."""
    fed = build(full, "weather")
    assert isinstance(fed, WeatherFederate)
    assert WeatherSettings().event_api_port == simctl.DEFAULT_PORT != 8080
    assert fed.settings.event_api_port != 8080


def test_event_api_contract(
    full: HelicsConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/v1/health, POST /api/v1/events and /events, GET /api/v1/kpis,
    and 400 for a bad event (apps/cherrymountain_apps/simctl.py contract)."""
    monkeypatch.setattr(simctl, "CLIENT_TIMEOUT_S", 1.0)
    fed = build(full, "weather")
    assert isinstance(fed, WeatherFederate)
    fed.settings = fed.settings.model_copy(update={"event_api_port": 0})
    port = fed.start_api("full")
    base = f"http://127.0.0.1:{port}"
    try:
        fed.step(1.0)

        def call(
            path: str, body: dict[str, object] | None = None
        ) -> tuple[int, dict[str, Any]]:
            data = json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(
                base + path, data=data, method="POST" if data else "GET"
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
                    return resp.status, json.loads(resp.read())
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read())

        assert call("/api/v1/health")[1]["status"] == "ok"
        code, reply = call(
            "/api/v1/events", {"event": "co2-release", "fv": "FV-102", "rate": "high"}
        )
        assert code == 202 and reply["target"] == "cellar"
        assert call("/events", {"event": "weather-step", "delta_f": 15})[0] == 202
        assert call("/api/v1/events", {"event": "utility-breaker"})[0] == 400
        assert call("/api/v1/events", {"event": "meteor"})[0] == 400
        bad_params: list[dict[str, object]] = [
            {"event": "chiller-fault", "compressor": 3},
            {"event": "start-batch", "recipe": "pilsner"},
            {"event": "start-batch", "brews": 0},
            {"event": "start-batch", "brews": "two"},
            {"event": "withdraw-batch"},
            {"event": "withdraw-batch", "batch_id": ""},
            {"event": "withdraw-batch", "batch_id": 7},
            {"event": "co2-release", "fv": "FV-999"},
            {"event": "co2-release", "fv": 5},
            {"event": "co2-release", "fv": True},
            {"event": "co2-release", "fv": "FV-102", "duration": 0},
            {"event": "co2-release", "fv": "FV-102", "duration": "ten"},
            {"event": "co2-release", "fv": "FV-102", "duration": True},
            {"event": "co2-release", "fv": "FV-102", "duration": 86401},
            {"event": "jam", "machine": "filler", "duration": -5},
            {"event": "jam", "duration": None},
            {"event": "jam", "machine": "conveyor3"},
            {"event": "jam", "machine": ["filler"]},
            {"event": "jam", "duration": float("nan")},
            {"event": "jam", "duration": 1e9},
            {"event": "weather-step", "delta_f": 10, "duration": -1},
            {"event": "weather-step", "delta_f": 10, "duration": False},
            {"event": "weather-step", "delta_f": 10, "duration": "1h"},
            {"event": "weather-step", "delta_f": True},
            {"event": "weather-step", "delta_f": 10, "duration": 10**400},
            {"event": "jam", "duration": -(10**400)},
            {"event": "co2-release", "fv": "FV-999"},
            {"event": "co2-release", "fv": "FV-105"},
            {"event": "co2-release", "fv": "banana"},
            {"event": "co2-release", "fv": 5},
            {"event": "co2-release", "fv": True},
            {"event": "co2-release", "fv": {"a": 1}},
            {"event": "co2-release", "fv": "FV-102", "durration": 30},
            {"event": "jam", "machine": "labeller"},
            {"event": "jam", "machine": ["labeler"]},
            {"event": "cip-panel", "circuit": "fv-105"},
            {"event": "cip-panel", "circuit": ["fv101"]},
            {"event": "gas-detection", "x": float("nan")},
        ]
        for bad in bad_params:
            code, reply = call("/api/v1/events", bad)
            assert code == 400 and reply["error"], bad
        code, reply = call("/api/v1/events", {"event": "co2-release", "fv": "FV-999"})
        assert "BBT201, BBT202, FV101, FV102, FV103, FV104" in str(reply["error"])
        for good in (
            {"event": "co2-release", "fv": "fv-103", "duration": 1},
            {"event": "co2-release", "fv": "BBT201", "duration": 1},
            {"event": "cip-panel", "circuit": "FV-101"},
        ):
            assert EventRequest.model_validate(good)
        fed.step(1.0)
        assert fed.outbox and fed.outbox[0][0] == "cellar/updates"
        assert fed.step_f == 15.0
        kpis = call("/api/v1/kpis")[1]
        assert set(kpis) >= {
            "batches_completed",
            "bottles_packaged",
            "energy_kwh",
            "peak_demand_kw",
        }
        assert len(call("/api/v1/events")[1]["events"]) == 2
        # A body that Python cannot nest, and one that never arrives whole.
        req = urllib.request.Request(base + "/events", data=b"[" * 16000)
        with pytest.raises(urllib.error.HTTPError, match="400"):
            urllib.request.urlopen(req, timeout=5)
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            sock.sendall(b"POST /events HTTP/1.1\r\nContent-Length: 100\r\n\r\n{")
            assert sock.recv(100) == b""
        for bad in ("abc", "-1"):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.putrequest("POST", "/api/v1/events")
            conn.putheader("Content-Length", bad)
            conn.endheaders()
            assert conn.getresponse().status == 400
            conn.close()
    finally:
        assert fed.api is not None
        fed.api.close()


def test_whole_federation_offline(full: HelicsConfig) -> None:
    """All seven federates for 30 minutes with the real pub/sub routing: every
    subscription receives a value, an event through sim-ctl reaches the cellar
    and raises the room CO2, and a utility outage puts EP-1 on the genset."""
    lf = LocalFederation(full)
    lf.run(600)
    for name, cfg in full.federates.items():
        for sub in cfg.subscriptions:
            assert sub.key in lf.values, (name, sub.key)
    weather = lf.feds["weather"]
    assert isinstance(weather, WeatherFederate)
    weather.outbox.append(
        (
            "cellar/updates",
            json.dumps({"event": {"type": "co2-release", "params": {"fv": "FV-102"}}}),
        )
    )
    weather.outbox.append(
        (
            "power/updates",
            json.dumps(
                {"event": {"type": "utility-breaker", "params": {"action": "open"}}}
            ),
        )
    )
    co2_before = float(lf.values["building/cellar.co2_ppm"])
    lf.run(600)
    assert float(lf.values["building/cellar.co2_ppm"]) > co2_before + 2000
    assert lf.values["power/bus.ep1.energized"] is True
    assert lf.values["power/bus.boiler.energized"] is False
    assert lf.values["power/gen-ats.on_emergency"] is True


def test_autopilot_takes_back_control_when_writes_stop(full: HelicsConfig) -> None:
    """The brewhouse hands over on a PLC write and takes control back after
    HANDOFF_TIMEOUT_S federate seconds without another write."""
    fed = build(full, "brewhouse")
    assert isinstance(fed, BrewhouseFederate)
    assert fed.autopilot
    tag = next(iter(fed.cfg.accepted_updates))
    fed.handle_message(json.dumps([{"tag": tag, "value": 0}]))
    assert not fed.autopilot
    for _ in range(int(fed.HANDOFF_TIMEOUT_S / 10) - 1):
        fed.step(10.0)
    assert not fed.autopilot  # still inside the window
    fed.step(20.0)
    assert fed.autopilot


def test_cellar_autopilot_runs_until_a_plc_writes(full: HelicsConfig) -> None:
    """Without a PLC the cellar federate's operator holds the fermenters and
    bright tanks (DESIGN.md 9.6); the first write hands the cellar to the PLC,
    and carbonation stops while the CO2 relay is open (§6.7)."""
    from cherrymountain_sim.federate import CellarFederate

    cel = build(full, "cellar")
    assert isinstance(cel, CellarFederate)
    assert cel.autopilot
    cel.apply_input("building/vent.co2_relay_ok", 1.0)
    fv104 = cel.cellar.fermenters["FV104"]  # cold crashing at the start
    start_f = fv104.zone_temp_f("side")
    carbonating = [u for u, b in cel.cellar.bbts.items() if float(b.read("co2_vol")) < 2.5]
    stone_ran: set[str] = set()
    for _ in range(600):
        cel.step(1.0)
        stone_ran |= {
            u for u in carbonating if float(cel.cellar.bbts[u].read("co2_valve_pct")) > 0
        }
    assert fv104.valve("side") and fv104.valve("cone")  # cooling toward 34 °F
    assert fv104.zone_temp_f("side") < start_f
    bbt = next(iter(cel.cellar.bbts.values()))
    assert 32.0 <= float(bbt.read("temp_f")) <= 37.0
    # The stone runs, cycling against the head-pressure limit, and the relief
    # valve never lifts in normal carbonation.
    assert carbonating and stone_ran == set(carbonating)
    assert all(b.psv.lifts == 0 for b in cel.cellar.bbts.values())
    cel.apply_input("building/vent.co2_relay_ok", 0.0)
    cel.step(1.0)
    assert all(float(b.read("co2_valve_pct")) == 0.0 for b in cel.cellar.bbts.values())
    cel.write("fv101-side.valve", True)  # a PLC write: hands over
    assert not cel.autopilot


def test_state_snapshot_and_kpis_come_from_the_subscriptions(full: HelicsConfig) -> None:
    """The weather federate subscribes to the snapshot keys (plant.yaml
    ``snapshot``): GET /api/v1/state serves the federation's values, and the
    KPIs, which were zeros while it subscribed to nothing, are real."""
    weather_cfg = full.federates["weather"]
    subs = {s.key for s in weather_cfg.subscriptions}
    assert {
        "building/cellar.co2_ppm",
        "cellar/fv102.level_pct",
        "cellar/bbt201-psv.lifted",
        "power/bess-pcs.soc_pct",
        "power/energy.kwh",
        "packaging/bottles.total",
        "utilities/cip.verified",
    } <= subs
    assert not any(k.startswith("weather/") for k in subs)

    lf = LocalFederation(full)
    weather = lf.feds["weather"]
    assert isinstance(weather, WeatherFederate)
    weather.settings = weather.settings.model_copy(update={"event_api_port": 0})
    port = weather.start_api("full")
    try:
        lf.run(899)
        # a subscription carries the publisher's value from the step before
        co2_ppm = lf.values["building/cellar.co2_ppm"]
        lf.run(1)

        def get(path: str) -> dict[str, Any]:
            url = f"http://127.0.0.1:{port}{path}"
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
                doc: dict[str, Any] = json.loads(resp.read())
                return doc

        state = get("/api/v1/state")
        values = state["values"]
        assert state["variant"] == "full" and state["seq"] == 900
        assert state["sim_time"] == weather.clock.at(899.0).isoformat()
        assert subs <= set(values)
        assert "weather/ambient.temp_f" in values  # its own outputs too
        assert values["building/cellar.co2_ppm"] == co2_ppm
        kpis = get("/api/v1/kpis")
        assert kpis["energy_kwh"] > 0 and kpis["demand_kw"] > 0
        assert {"ttb_bbl_packaged", "cip_runs_verified", "genset_test_hours_year"} <= set(kpis)
    finally:
        assert weather.api is not None
        weather.api.close()


class Sample(NamedTuple):
    """One federation step of the simulated week."""

    now: dt.datetime
    bess_kw: float
    soc_pct: float
    import_kw: float
    plc_onpeak: int
    plc_peak_kw: int
    meter_peak_kw: float
    exercise_cmd: int
    exercise_flag: int
    feeders_closed: bool
    shed: int
    low_charge_alarm: int


def _brewery_loads(now: dt.datetime) -> dict[str, float]:
    """A brewery week, kW by load: brew days Monday, Wednesday, and Friday from 05:00
    to 15:30 (steam, MCC-1, and one chiller stage, so EP-1 carries about 23 kW, as in a
    run of the whole federation); packaging shifts Tuesday and Thursday and with Monday's brew (a coincident
    peak); the everyday base on every other hour."""
    minute = now.hour * 60 + now.minute
    brew = now.weekday() in (0, 2, 4) and 5 * 60 <= minute < 15 * 60 + 30
    pack = (now.weekday() in (1, 3) and 6 <= now.hour < 14) or (brew and now.weekday() == 0)
    return {
        "boiler": 200.0 if brew else 0.0,
        "mcc1": 31.0 if brew else 0.0,
        "chiller": 15.0 if brew else 12.0,
        "air": 12.0 if brew else 3.0,
        "ro": 4.0 if brew else 0.0,
        "line": 25.0 if pack else 0.0,
        "kegwasher": 12.0 if pack else 0.0,
        "rtu": 12.0 if brew else 4.0,
        "coldroom": 2.5 if brew else 1.5,
        "fans": 3.5 if brew else 3.0,
        "lighting": 5.0,
        "otracks": 2.0,
    }


def _brew_day_ahead(now: dt.datetime) -> bool:
    """What the operator sets on the Power view (no program sets it): the next brew day
    (Monday, Wednesday, Friday, from 05:00 to 15:30) is today before it ends, or
    tomorrow from noon today."""
    minute = now.hour * 60 + now.minute
    today = now.weekday() in (0, 2, 4) and minute < 15 * 60 + 30
    tomorrow = (now.weekday() + 1) % 7 in (0, 2, 4) and minute >= 12 * 60
    return today or tomorrow


def _run_week(full: HelicsConfig, plc: PlcEngine) -> tuple[list[Sample], PowerFederate]:
    """A week, Monday 2026-06-29 00:00 to Monday 07-06, a minute per federation step,
    with plc-power's program in the loop and the other federates' loads from a profile.
    The battery starts at 20 % so the first brew day drains it (a high June peak)."""
    clock = ClockConfig(start="2026-06-29T00:00:00-06:00", speedup=1.0)
    config = full.model_copy(update={"clock": clock})
    link = PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(config, ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    power.grid.soc_pct = 20.0
    keys = {ld.name: ld.key for ld in power.cfg.loads}
    samples: list[Sample] = []
    for _ in range(7 * 1440):
        for name, kw in _brewery_loads(power.now).items():
            lf.values[keys[name]] = kw
        plc.set("PWR_DMD_XS03_BREWDAY", _brew_day_ahead(power.now))
        lf.step(60.0)
        samples.append(
            Sample(
                now=power.now,
                bess_kw=power.grid.bess_kw,
                soc_pct=power.grid.soc_pct,
                import_kw=power.grid.p_kw,
                plc_onpeak=plc.get("PWR_DMD_XS01_ONPEAK"),
                plc_peak_kw=plc.get("PWR_DMD_JY02_PV"),
                meter_peak_kw=power.meter.month_peak_kw,
                exercise_cmd=plc.get("PWR_GEN_HS01_CMD"),
                exercise_flag=plc.get("PWR_DMD_XS04_EXERCISE"),
                feeders_closed=all(power.energized[b] for b in ("boiler", "pkg", "rtu")),
                shed=plc.get("PWR_DMD_XS02_SHED"),
                low_charge_alarm=plc.get("PWR_BESS_EY01_ALM_LOW"),
            )
        )
    return samples, power


def test_a_simulated_week_under_the_plc_power_schedule(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """plc-power's program drives the power federate for a simulated week (Monday
    2026-06-29 to Sunday 07-05, which holds one month rollover and one Wednesday):

    - the on-peak flag is the tariff's window, minute for minute (weekdays 17:00 to
      21:00, from 16:00 in July), and never on the weekend;
    - the battery discharges through the window on the evenings it has energy, down to
      the brew-day reserve when the next day is a brew day, never past the site's
      import (no export), and recharges overnight to 95 % so the brew days start full;
    - the PLC's month-to-date peak resets at the billing-month rollover, once, and
      follows the meter's monthly peak on either side of it;
    - the genset is exercised once, Wednesday 10:00, 30 minutes under load, recorded as an
      exercise run that meets the NFPA 110 duration and not its 30 % load (EP-1 carries
      23 kW of the 30 kW it asks for, a brew day too), and the
      boiler, packaging, and RTU feeders stay closed through it;
    - the low-charge alarm stays off all week (the compiled program computes it), though
      the battery is under its 50 % limit for a good part of every weekday.
    """
    samples, power = _run_week(full, make_plc())
    tariff = Tariff()
    step = dt.timedelta(minutes=1)
    by_time = {s.now: s for s in samples}

    def at(when: str) -> Sample:
        return by_time[dt.datetime.fromisoformat(when + "-06:00")]

    # The flag the PLC raised on the clock it read is the window the meter bills.
    for sample in samples[3:]:
        assert bool(sample.plc_onpeak) == tariff.onpeak(sample.now - step), sample.now
    assert sum(s.plc_onpeak for s in samples) == 5 * 300  # June and July are both summer

    # Weekends: no window and no discharge from 16:00 to 21:00.
    for day in ("2026-07-04", "2026-07-05"):
        evening = [s for s in samples if s.now.date().isoformat() == day and 16 <= s.now.hour < 21]
        assert evening and all(s.plc_onpeak == 0 and s.bess_kw <= 0.5 for s in evening)

    # Tuesday and Thursday evenings: the battery carries the site (about 30 kW, no
    # export) until it reaches the 50 % reserve (Wednesday and Friday are brew days),
    # then holds it; it does not charge in the window.
    for day in ("2026-06-30", "2026-07-02"):
        evening = [s for s in samples if s.now.date().isoformat() == day and 16 <= s.now.hour < 21]
        early = [s for s in evening if s.now.hour < 18 and s.now.minute + s.now.hour * 60 > 16 * 60 + 4]
        assert early and all(s.bess_kw > 25.0 for s in early), day
        assert all(s.import_kw > -0.5 and s.bess_kw >= 0.0 for s in evening), day
        assert min(s.soc_pct for s in evening) >= 49.0, day
        assert at(f"{day}T21:00:00").soc_pct == pytest.approx(50.0, abs=1.0), day

    # Every night the battery recharges from the grid, and the brew days start full.
    for night in ("2026-06-29", "2026-06-30", "2026-07-01", "2026-07-02", "2026-07-03"):
        charging = [s for s in samples if s.now.isoformat().startswith(f"{night}T23:")]
        assert all(s.bess_kw < -25.0 for s in charging), night
    for brew_day in ("2026-06-29", "2026-07-01", "2026-07-03"):
        assert at(f"{brew_day}T05:00:00").soc_pct >= 50.0, brew_day
    assert at("2026-07-01T05:00:00").soc_pct == pytest.approx(95.0, abs=1.0)

    # The monthly demand: June's peak is Monday's coincident load (the battery was
    # empty), July's is Wednesday's brew day; the PLC register resets between.
    june = at("2026-06-30T23:58:00")
    assert june.meter_peak_kw > 300.0
    assert abs(june.plc_peak_kw - june.meter_peak_kw) <= 1.0
    drops = [b.now for a, b in zip(samples, samples[1:], strict=False) if b.plc_peak_kw < a.plc_peak_kw]
    assert len(drops) == 1
    assert dt.datetime.fromisoformat("2026-07-01T00:00:00-06:00") <= drops[0] <= dt.datetime.fromisoformat("2026-07-01T00:03:00-06:00")
    july = at("2026-07-03T12:00:00")
    assert july.meter_peak_kw < june.meter_peak_kw - 20.0
    assert abs(july.plc_peak_kw - july.meter_peak_kw) <= 1.0

    # One exercise, on a brew day, under load, and no load shed.
    runs = power.gen_runs
    assert [r.kind for r in runs] == ["exercise"]
    run = runs[0]
    assert dt.datetime.fromisoformat(run.started) == dt.datetime.fromisoformat("2026-07-01T10:00:00-06:00")
    assert run.loaded_s >= 1800.0 and run.nfpa110_duration_ok and not run.nfpa110_load_ok
    assert run.avg_kw == pytest.approx(23.0, abs=0.5)
    assert 0.5 < power.grid.gen_test_hours_year < 1.0
    window = [s for s in samples if "2026-07-01T10:00" <= s.now.isoformat() < "2026-07-01T10:40"]
    assert window and all(s.feeders_closed and s.shed == 0 for s in window)
    assert any(s.exercise_flag for s in window)
    starts = [b.now for a, b in zip(samples, samples[1:], strict=False) if b.exercise_cmd and not a.exercise_cmd]
    assert starts == [dt.datetime.fromisoformat("2026-07-01T10:01:00-06:00")]  # a step after it began
    assert all(s.shed == 0 for s in samples[3:])
    assert sum(s.soc_pct < 50.0 for s in samples) > 1000
    assert not any(s.low_charge_alarm for s in samples)


#: What the plant drew with two brews and a packaging shift on one day, kW by quarter
#: hour from 05:00: a Wednesday of all seven federates with the five compiled PLCs and
#: the FUXA batch engine in control.
COINCIDENT_DAY_KW: tuple[int, ...] = (
    74, 50, 146, 65, 58, 67, 106, 54, 55, 43, 51, 55, 52, 86, 196, 201,
    198, 177, 180, 47, 46, 77, 44, 69, 163, 60, 50, 70, 88, 44, 47, 44,
    44, 42, 42, 105, 184, 191, 189, 189, 184, 44, 62, 84, 54, 46, 48, 44,
    39, 44, 42, 44, 39, 41, 39, 41, 39, 40, 42, 36, 41, 37, 39, 36,
    39, 37, 37, 35, 21, 22, 20, 22, 20, 24, 30, 27, 27, 23, 24, 23,
    24, 21, 24, 21, 22, 22, 23, 18, 23, 22, 22, 22, 23, 23, 144, 142,
)  # fmt: skip


def test_the_demand_cap_has_work_and_energy_on_a_day_without_sun(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """The default target was 250 kW, above every hour of a day with two brews and a
    packaging shift, so the battery never discharged for the cap. It now holds both
    boils under the target with no sun, and has charge left when the on-peak shift
    starts at 16:00: from the 60 % that a run begins with, and more so on the next day, which
    begins full."""
    clock = ClockConfig(start="2026-07-15T05:00:00-06:00", speedup=1.0)
    plc = make_plc()
    lf = LocalFederation(full.model_copy(update={"clock": clock}), ["power"], [PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    boiler = next(ld.key for ld in power.cfg.loads if ld.name == "boiler")
    for ld in power.cfg.loads:
        lf.values[ld.key] = 0.0
    capped_kwh = 0.0
    soc: dict[int, float] = {}
    for minute in range(2 * 1440):
        lf.values[boiler] = float(COINCIDENT_DAY_KW[minute // 15 % 96])
        lf.step(60.0)
        soc[minute + 1] = power.grid.soc_pct
        assert not plc.get("PWR_MAIN_JT01_ALM_HIGH") and not plc.get("PWR_DMD_XS12_ALM_STATE")
        if minute < 12 * 60:
            capped_kwh += max(power.grid.bess_kw, 0.0) / 60.0
    target = plc.get("PWR_DMD_JY01_SP")
    assert target == power.settings.demand_target_kw
    assert power.meter.run_peak_kw < target < max(COINCIDENT_DAY_KW)
    assert capped_kwh > 20.0
    assert soc[11 * 60] > 30.0  # 16:00
    assert soc[24 * 60] == pytest.approx(95.0, abs=1.0)
    assert soc[35 * 60] > 60.0


@pytest.mark.parametrize(
    ("target", "load", "soc_pct", "utility", "held", "alarms"),  # kW from the design value
    [
        (0, 40, 95.0, {}, -10, (0, 0)),
        (40, 70, 95.0, {}, 30, (0, 1)),
        (-30, -5, 5.0, {}, -5, (1, 1)),
        (600 - DEMAND_DESIGN, 70, 95.0, {}, 70, (0, 1)),
        (0, 40, 95.0, {"bess-pcs.enable": False}, 40, (1, 0)),
        (0, -20, 50.0, {"bess-pcs.utility_p_sp_kw": -50.0}, 30, (1, 0)),
    ],
    ids=["held", "raised and held", "lowered, empty", "rogue", "disabled by the utility", "charged by the utility"],
)
def test_the_demand_alarms_with_the_battery_in_the_loop(
    full: HelicsConfig,
    st_plc: st_engine.CompiledPlc,
    target: int,
    load: int,
    soc_pct: float,
    utility: dict[str, bool | float],
    held: int,
    alarms: tuple[int, int],
) -> None:
    """The first alarm says that the battery does not hold the target that is set, for
    any reason, and the second that the target is not the design value. The first was
    fixed at the design value."""
    clock = ClockConfig(start="2026-07-15T08:00:00-06:00", speedup=1.0)
    link = PlcLink("plc-power", st_plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full.model_copy(update={"clock": clock}), ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    for ld in power.cfg.loads:
        lf.values[ld.key] = float(DEMAND_DESIGN + load) if ld.name == "boiler" else 0.0
    power.grid.soc_pct = soc_pct
    lf.run(60)
    assert not st_plc.get("PWR_MAIN_JT01_ALM_HIGH") and not st_plc.get("PWR_DMD_XS12_ALM_STATE")
    st_plc.set("PWR_DMD_JY01_SP", DEMAND_DESIGN + target)
    for point, value in utility.items():
        power.write(point, value)
    lf.run(330)
    assert power.grid.p_kw == pytest.approx(DEMAND_DESIGN + held, abs=3.0)
    assert (st_plc.get("PWR_MAIN_JT01_ALM_HIGH"), st_plc.get("PWR_DMD_XS12_ALM_STATE")) == alarms


def test_only_the_targets_alarm_tells_of_a_fluttering_target_with_a_charged_battery(
    full: HelicsConfig, st_plc: st_engine.CompiledPlc
) -> None:
    """An attacker writes 600 kW and gives the design value back for 10 seconds every 5
    minutes. A charged battery then holds the design value each time, so the demand alarm
    clears before its 5 minutes, while the 15-minute demand is far over the design value."""
    clock = ClockConfig(start="2026-07-15T08:00:00-06:00", speedup=1.0)
    link = PlcLink("plc-power", st_plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full.model_copy(update={"clock": clock}), ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    for ld in power.cfg.loads:
        lf.values[ld.key] = float(DEMAND_DESIGN + 60) if ld.name == "boiler" else 0.0
    power.grid.soc_pct = 95.0
    lf.run(60)
    kwh = 0.0
    for second in range(900):
        st_plc.set("PWR_DMD_JY01_SP", 600 if second % 300 < 290 else DEMAND_DESIGN)
        lf.run(1)
        kwh += power.grid.p_kw / 3600.0
        assert not st_plc.get("PWR_MAIN_JT01_ALM_HIGH")
        assert second < 1 or st_plc.get("PWR_DMD_XS12_ALM_STATE")
    assert kwh * 4 > DEMAND_DESIGN + 50


@pytest.mark.parametrize("device", ["pv-inverter", "bess-pcs"])
def test_a_utility_disable_stands_while_plc_power_runs(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine], device: str
) -> None:
    """The utility turns an inverter off once (rtu-der, DNP3 BO 4 or 5). plc-power
    writes all its outputs on every scan, but the enable is not one of them, so the
    inverter stays off until the utility turns it on again."""
    clock = ClockConfig(start="2026-07-15T12:00:00-06:00", speedup=1.0)
    config = full.model_copy(update={"clock": clock})
    link = PlcLink("plc-power", make_plc(), GENERATED / "full" / "tags.json")
    lf = LocalFederation(config, ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    keys = {ld.name: ld.key for ld in power.cfg.loads}
    lf.values |= {keys["boiler"]: 220.0, keys["chiller"]: 100.0, "weather/ghi.wm2": 400.0}

    def output() -> float:
        return power.grid.pv_kw if device == "pv-inverter" else power.grid.bess_kw

    lf.run(20)
    assert output() > 20.0  # PV in the sun, the battery holding the demand cap
    power.write(f"{device}.enable", False)
    for _ in range(60):
        lf.step(1.0)
        assert output() == 0.0
    power.write(f"{device}.enable", True)
    lf.run(5)
    assert output() > 20.0


def test_the_operator_resets_a_tripped_main_breaker(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """52-M trips on overcurrent and stays open. The Reset button on the Power view
    closes it again, and plc-power brings the feeders back one a minute."""
    plc = make_plc()
    link = PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full, ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    feeders = ("boiler", "pkg", "rtu")
    lf.run(20)
    assert all(power.energized[b] for b in ("msb", *feeders))
    power.grid.tripped = True
    lf.run(60)
    assert not power.energized["msb"] and power.grid.on_emergency
    plc.set("PWR_DMD_XS07_RELAYRESET", 1)
    lf.run(8)
    assert power.energized["msb"] and not power.grid.tripped
    assert not any(power.energized[b] for b in feeders)
    lf.run(330)  # the ATS retransfer timer, then a minute for each feeder
    assert all(power.energized[b] for b in feeders)
    assert plc.get("PWR_DMD_XS07_RELAYRESET") == 0


@pytest.mark.parametrize("fuel_pct", [85.0, 0.0, 0.02])
def test_plc_power_knows_when_ep1_is_dark(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine], fuel_pct: float
) -> None:
    """A genset test and an outage with a full tank, an empty one, and one that runs
    dry in the outage. The PLC's bit follows the panel in each, and so it is up for
    longer than its alarm's 30 s only when EP-1 is without power."""
    plc = make_plc()
    link = PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full, ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    for ld in power.cfg.loads:
        power.apply_input(ld.key, ld.rated_kw)
    dark: list[bool] = []
    said: list[int] = []

    def run(seconds: int, event: dict[str, object]) -> int:
        power.handle_message(json.dumps({"event": event}))
        for _ in range(seconds):
            lf.step(1.0)
            dark.append(not power.energized["ep1"])
            said.append(plc.get("PWR_DMD_XS11_EP1DEAD"))
        return sum(said[-seconds:])

    lf.run(20)
    assert run(120, {"type": "genset-exercise", "params": {"duration": 30}}) == 0
    power.grid.fuel_pct = fuel_pct
    seconds = run(300, {"type": "utility-breaker", "params": {"action": "open"}})
    if fuel_pct > 1.0:
        assert 5 <= seconds <= 12  # the transfer
    else:
        assert seconds > 200 and said[-1] == 1 and dark[-1]
    run(300, {"type": "utility-breaker", "params": {"action": "close"}})
    assert said[-1] == 0 and not dark[-1]
    late = [i for i in range(1, len(dark)) if said[i] not in (dark[i], dark[i - 1])]
    assert late == []  # the PLC reads the devices a second later


class Rogue:
    """Another Modbus client on FIELD-PWR that writes a trip after plc-power's own write in
    the seconds of ``at``, so that the breaker is open in those steps."""

    point: str
    at: set[int]

    def __init__(self, point: str) -> None:
        self.point = point
        self.at = set()

    def scan(self, values: Mapping[str, Value], feds: Mapping[str, Federate], t_s: float) -> None:
        if round(t_s) in self.at:
            feds["power"].write(self.point, True)


def _attacked(full: HelicsConfig, plc: PlcEngine, point: str) -> tuple[LocalFederation, PowerFederate, Rogue]:
    """The power federate with plc-power and a :class:`Rogue`, on a sunny noon with the
    boiler on, so that the PV runs and the battery holds the demand cap. plc-power has run
    for more than a minute: before that it takes every opening of 52-M for an outage."""
    clock = ClockConfig(start="2026-07-16T12:00:00-06:00", speedup=1.0)
    rogue = Rogue(point)
    link = PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full.model_copy(update={"clock": clock}), ["power"], [link, cast("PlcLink", rogue)])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    keys = {ld.name: ld.key for ld in power.cfg.loads}
    lf.values |= {keys["boiler"]: 220.0, keys["chiller"]: 60.0, "weather/ghi.wm2": 400.0}
    lf.run(90)
    assert power.grid.pv_kw > 20.0 and power.grid.bess_kw > 20.0
    return lf, power, rogue


FEEDER_BUSES: tuple[str, ...] = ("boiler", "pkg", "rtu")


@pytest.mark.parametrize("point", ["relay-main.trip", "msb.boiler_trip"])
def test_a_single_rogue_trip_lasts_one_step(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine], point: str
) -> None:
    """One Modbus trip that lands between two writes of plc-power opens the breaker for a
    step, and the load is back in the next one (DESIGN.md 7.3). After 52-M the PV and the
    battery still wait their 300 s (IEEE 1547), and take up the demand cap again."""
    plc = make_plc()
    lf, power, rogue = _attacked(full, plc, point)
    rogue.at = {round(lf.t)}
    main = point == "relay-main.trip"
    lf.step(1.0)
    assert not power.energized["boiler"] and power.energized["pkg"] is not main
    orders: list[int] = []
    for second in range(320):
        lf.step(1.0)
        assert all(power.energized.values()) and not plc.get("PWR_DMD_XS02_SHED"), second
        orders.append(plc.get("PWR_BESS_JC01_SP"))
        if main and second < 299:
            assert power.grid.pv_kw == power.grid.bess_kw == 0.0
    assert orders[0] == 0 and all(order > 0 for order in orders[1:])  # no load, no order
    assert power.grid.pv_kw > 20.0 and power.grid.bess_kw > 20.0
    assert not power.gen_runs and not power.grid.gen_running


@pytest.mark.parametrize(("seconds", "outage"), [(2, False), (5, True), (15, True)])
def test_a_longer_opening_of_the_main_breaker_is_an_outage(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine], seconds: int, outage: bool
) -> None:
    """plc-power leaves the feeders closed for the first 3 s. After a longer opening it
    closes them one a minute; after one of 15 s it waits for the ATS to go back first."""
    plc = make_plc()
    lf, power, rogue = _attacked(full, plc, "relay-main.trip")
    rogue.at = set(range(round(lf.t), round(lf.t) + seconds))
    lf.run(seconds)
    assert not power.energized["msb"] and bool(plc.get("PWR_DMD_XS02_SHED")) is outage
    transferred = seconds > 10
    assert power.grid.on_emergency is transferred is power.energized["ep1"]
    back: dict[str, int] = {}
    for second in range(400):
        lf.step(1.0)
        assert power.energized["msb"]
        for bus in FEEDER_BUSES:
            if power.energized[bus]:
                back.setdefault(bus, second)
    first = 60 + 120 * transferred
    expected = {bus: first + 60 * n if outage else 0 for n, bus in enumerate(FEEDER_BUSES)}
    assert {bus: pytest.approx(at, abs=3) for bus, at in expected.items()} == back


def test_a_loss_of_the_utility_is_an_outage_at_once(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """The ride-through is for 52-M alone: the ATS reports the utility itself."""
    plc = make_plc()
    lf, power, _ = _attacked(full, plc, "relay-main.trip")
    for action in ("open", "close"):
        power.handle_message(json.dumps({"event": {"type": "utility-breaker", "params": {"action": action}}}))
        lf.step(1.0)
    lf.step(1.0)
    assert power.energized["msb"] and not any(power.energized[bus] for bus in FEEDER_BUSES)
    lf.run(200)
    assert all(power.energized[bus] for bus in FEEDER_BUSES)


def test_repeated_trips_of_the_main_breaker_take_the_load_off(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """52-M opens for one second of every two. From the third opening on the feeders stay
    open, and the boiler is back a minute after the last one."""
    plc = make_plc()
    lf, power, rogue = _attacked(full, plc, "relay-main.trip")
    start = round(lf.t)
    rogue.at = set(range(start, start + 60, 2))
    starts = []  # the seconds in which the boiler has power again
    for second in range(60):
        lf.step(1.0)
        if power.energized["boiler"]:
            starts.append(second)
    assert starts == [1, 3]
    lf.run(55)
    assert power.energized["msb"] and not any(power.energized[bus] for bus in FEEDER_BUSES)
    lf.run(8)
    assert power.energized["boiler"] and not power.energized["pkg"]
    lf.run(125)
    assert all(power.energized[bus] for bus in FEEDER_BUSES)


def test_a_short_opening_leaves_an_exercise_running(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """EP-1 is on the genset, so it does not notice, and the ATS stays there until the
    test is over. The record says that an outage fell into the run."""
    plc = make_plc()
    lf, power, rogue = _attacked(full, plc, "relay-main.trip")
    power.handle_message(json.dumps({"event": {"type": "genset-exercise", "params": {"duration": 120}}}))
    lf.run(60)
    assert power.grid.exercising
    rogue.at = {round(lf.t)}
    for _ in range(60):
        lf.step(1.0)
        assert power.energized["ep1"] and power.grid.on_emergency
        assert not plc.get("PWR_DMD_XS02_SHED") and plc.get("PWR_DMD_XS04_EXERCISE")
    lf.run(400)
    assert not power.grid.on_emergency and not plc.get("PWR_DMD_XS04_EXERCISE")
    assert [run.kind for run in power.gen_runs] == ["emergency"]


def test_a_genset_exercise_event_is_not_an_outage_to_plc_power(
    full: HelicsConfig, make_plc: Callable[[], PlcEngine]
) -> None:
    """The ``genset-exercise`` event (the white cell's loaded test, here with a 20 kW
    load bank) puts the ATS on the genset with the utility healthy. plc-power sees an
    exercise: it keeps the boiler, packaging, and RTU feeders closed, raises its
    exercise flag, and the log has an exercise run. A real utility loss afterwards is
    an outage: the feeders open, the flag drops, and the run is an emergency run."""
    plc = make_plc()
    link = PlcLink("plc-power", plc, GENERATED / "full" / "tags.json")
    lf = LocalFederation(full, ["power"], [link])
    power = lf.feds["power"]
    assert isinstance(power, PowerFederate)
    lf.run(300)  # the PLC trusts the clock after two steady minutes
    assert plc.get("PWR_DMD_XS05_CLKOK") == 1
    event = {"type": "genset-exercise", "params": {"duration": 1900, "load_bank_kw": 20}}
    power.handle_message(json.dumps({"event": event}))
    closed: list[bool] = []
    flags: list[int] = []
    sheds: list[int] = []
    for _ in range(1900):
        lf.step(1.0)
        closed.append(all(power.energized[b] for b in ("boiler", "pkg", "rtu")))
        flags.append(plc.get("PWR_DMD_XS04_EXERCISE"))
        sheds.append(plc.get("PWR_DMD_XS02_SHED"))
    assert power.grid.exercising and all(closed) and not any(sheds) and flags[-1] == 1
    lf.run(400)  # the event ends the exercise; the engine cools down
    assert [r.kind for r in power.gen_runs] == ["exercise"]
    assert plc.get("PWR_DMD_XS04_EXERCISE") == 0 and not power.grid.gen_running

    power.handle_message(
        json.dumps({"event": {"type": "utility-breaker", "params": {"action": "open"}}})
    )
    lf.run(30)
    assert plc.get("PWR_DMD_XS02_SHED") == 1 and plc.get("PWR_DMD_XS04_EXERCISE") == 0
    assert power.grid.on_emergency and not power.energized["boiler"]
    power.handle_message(
        json.dumps({"event": {"type": "utility-breaker", "params": {"action": "close"}}})
    )
    lf.run(900)  # retransfer after 120 s, the feeders back in three stages, cool-down
    assert plc.get("PWR_DMD_XS02_SHED") == 0
    assert all(power.energized[b] for b in ("boiler", "pkg", "rtu"))
    assert [r.kind for r in power.gen_runs] == ["exercise", "emergency"]

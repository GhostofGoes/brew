"""Life-safety and equipment-safety points of DESIGN.md §6.7 and §18A.3: the
CO2 supply shutoff at tier 3 (Denver IFC 5307), CO2 detection beyond the
cellar, the chiller's refrigerant detector and charge record (ASHRAE 15,
40 CFR 84 Subpart C), the BESS cell temperature and off-gas detector
(NFPA 855, UL 9540A), and the Section IV boiler's safety valve."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from cherrymountain_sim.building import BuildingFederate
from cherrymountain_sim.federate import Federate, HelicsConfig, build
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.power import PowerFederate
from cherrymountain_sim.simctl import EventRequest
from cherrymountain_sim.utilities import (
    BOILER_MAWP_PSIG,
    CO2_AUTO_RESET_S,
    REFRIG_LEAK_TRIGGER_PCT,
    REFRIG_NAMEPLATE_LB,
    UtilitiesFederate,
)

FULL: Path = (
    Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
)
SCENARIO: Path = Path(__file__).resolve().parents[2] / "topology" / "phenix-configs" / "scenario-full.yml"


@pytest.fixture(scope="module")
def full() -> HelicsConfig:
    """The full variant's helics.json."""
    return HelicsConfig.load(FULL)


def _event(fed: Federate, kind: str, **params: object) -> None:
    fed.handle_message(json.dumps({"event": {"type": kind, "params": params}}))


def tag_range(name: str) -> tuple[float, float]:
    """The range of one tag in plant.yaml."""
    tags = json.loads(FULL.with_name("tags.json").read_text(encoding="utf-8"))["tags"]
    low, high = next(t["range"] for t in tags if t["name"] == name)
    return low, high


def test_shutoff_relay_drops_at_tier_3_in_any_area(full: HelicsConfig) -> None:
    """A large leak at the bulk tank trips the area's tiers; at 30,000 ppm the
    horns and strobes run and the shutoff relay to rio-utilities drops. The
    cellar's own relay (tier 2 in the cellar) stays healthy."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    vals = bld.values()
    assert vals["building/vent.co2_shutoff_ok"] == 1.0
    assert vals["building/bas-vent.co2_shutoff_ok"] is True
    _event(bld, "co2-leak", zone="tank", rate="high", duration=3600)
    for _ in range(120):
        bld.step(10.0)
        if bld.cel.areas["tank"].tiers[2]:
            break
    vals = bld.values()
    assert float(vals["building/bas-vent.co2_5_ppm"]) >= 30000.0
    assert vals["building/bas-vent.co2_area_tier_1"] is True
    assert vals["building/bas-vent.area_exhaust"] is True
    assert vals["building/bas-vent.horn_strobe"] is True
    assert vals["building/vent.co2_shutoff_ok"] == 0.0
    assert vals["building/vent.co2_relay_ok"] == 1.0  # the cellar is clear


def _relays(bld: Federate) -> tuple[object, object]:
    """The cellar's relay and the supply shutoff relay."""
    vals = bld.values()
    return vals["building/vent.co2_relay_ok"], vals["building/vent.co2_shutoff_ok"]


def _empty_battery(bld: BuildingFederate) -> None:
    """EP-1 is dead, and the detection panel's battery at its end."""
    bld.apply_input("power/bus.ep1.energized", False)
    bld.cel.battery_h = 5.0 / 3600.0


def test_the_detection_panel_goes_on_through_a_transfer_to_the_genset(full: HelicsConfig) -> None:
    """Both relays used to drop with EP-1, so each outage (10 s until the genset carries
    it) latched the CO2 supply shut. The panel's battery keeps them, and the detection."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.step(1.0)
    bld.apply_input("power/bus.ep1.energized", False)
    for _ in range(3600):
        bld.step(1.0)
        assert _relays(bld) == (1.0, 1.0)
    assert bld.truth()["building"]["co2_detection_battery_h"] == 23.0
    _event(bld, "co2-leak", zone="tank", rate="high", duration=3600)
    for _ in range(1200):
        bld.step(1.0)
    vals = bld.values()
    assert float(vals["building/bas-vent.co2_5_ppm"]) > 30000.0 and vals["building/bas-vent.horn_strobe"] is True
    assert _relays(bld) == (1.0, 0.0)  # a leak in the dark still trips
    assert vals["building/bas-vent.area_exhaust"] is True  # commanded; the fans wait for EP-1


def test_the_detection_battery_runs_a_day_and_recharges_in_two(full: HelicsConfig) -> None:
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.apply_input("power/bus.ep1.energized", False)
    for minute in range(1, 24 * 60):
        bld.step(60.0)
        assert _relays(bld) == (1.0, 1.0), minute
    bld.step(120.0)
    assert _relays(bld) == (0.0, 0.0)
    bld.apply_input("power/bus.ep1.energized", True)
    bld.step(60.0)
    assert _relays(bld) == (1.0, 1.0)
    for _ in range(24 * 60 - 1):
        bld.step(60.0)
    assert bld.cel.battery_h == pytest.approx(12.0)
    for _ in range(25 * 60):
        bld.step(60.0)
    assert bld.cel.battery_h == 24.0


def test_loss_of_detection_or_power_drops_both_relays(full: HelicsConfig) -> None:
    """De-energize to trip: a failed detection panel, or one without EP-1 and with an
    empty battery, opens the cellar relay and the supply shutoff relay (Denver IFC 5307
    8.c.ii)."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    _event(bld, "gas-detection", action="fail")
    bld.step(10.0)
    vals = bld.values()
    assert vals["building/vent.co2_shutoff_ok"] == 0.0
    assert vals["building/vent.co2_relay_ok"] == 0.0
    _event(bld, "gas-detection", action="restore")
    bld.step(10.0)
    assert bld.values()["building/vent.co2_shutoff_ok"] == 1.0
    _empty_battery(bld)
    bld.step(10.0)
    assert _relays(bld) == (0.0, 0.0)


def _trouble(bld: Federate) -> object:
    """The trouble contact of the detection panel, on bas-vent."""
    return bld.values()["building/bas-vent.detection_trouble"]


def test_a_dead_battery_shows_only_when_ep1_is_lost(full: HelicsConfig) -> None:
    """The panel works on EP-1 with a dead battery, so only its trouble contact tells of
    it. The next loss of EP-1, however short, is then a loss of detection."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.step(1.0)
    assert _trouble(bld) is False
    _event(bld, "gas-detection", action="battery-fail")
    for _ in range(600):
        bld.step(1.0)
        assert _relays(bld) == (1.0, 1.0)
    vals = bld.values()
    assert vals["building/bas-vent.purge_fan_1"] is False and vals["building/bas-vent.area_exhaust"] is False
    assert _trouble(bld) is True
    truth = bld.truth()["building"]
    assert truth["co2_detection_battery_ok"] is False and truth["co2_detection_battery_h"] == 0.0
    assert truth["co2_detection_ok"] is True
    bld.apply_input("power/bus.ep1.energized", False)
    bld.step(1.0)
    assert _relays(bld) == (0.0, 0.0)
    bld.apply_input("power/bus.ep1.energized", True)
    bld.step(1.0)
    assert _relays(bld) == (1.0, 1.0) and _trouble(bld) is True


def test_a_new_battery_starts_empty_and_charges(full: HelicsConfig) -> None:
    """The repair ends the trouble. The battery then charges on EP-1 as an empty one does:
    two minutes of charge carry the panel for one. Fitted while EP-1 is dead, it holds
    nothing yet. To restore a battery that works leaves its charge."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    _event(bld, "gas-detection", action="battery-restore")
    bld.step(1.0)
    assert bld.cel.battery_h == 24.0
    _event(bld, "gas-detection", action="battery-fail")
    bld.apply_input("power/bus.ep1.energized", False)
    bld.step(1.0)
    _event(bld, "gas-detection", action="battery-restore")
    for _ in range(60):
        bld.step(1.0)
        assert _relays(bld) == (0.0, 0.0)
    bld.apply_input("power/bus.ep1.energized", True)
    for _ in range(120):
        bld.step(1.0)
    assert _relays(bld) == (1.0, 1.0) and _trouble(bld) is False
    assert bld.truth()["building"]["co2_detection_battery_ok"] is True
    assert bld.cel.battery_h == pytest.approx(60.0 / 3600.0)
    bld.apply_input("power/bus.ep1.energized", False)
    held = 0
    while _relays(bld) == (1.0, 1.0):
        bld.step(1.0)
        held += 1
    assert held in (60, 61)


def test_a_battery_replaced_in_the_step_it_died_is_empty_too(full: HelicsConfig) -> None:
    """Two events can reach the federate between two steps: the charge of the dead battery
    does not come back with the new one, and the ground truth never shows one in a dead one."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.step(1.0)
    _event(bld, "gas-detection", action="battery-fail")
    assert bld.truth()["building"]["co2_detection_battery_h"] == 0.0
    _event(bld, "gas-detection", action="battery-restore")
    bld.apply_input("power/bus.ep1.energized", False)
    bld.step(1.0)
    assert _relays(bld) == (0.0, 0.0)


@pytest.mark.parametrize("first", ["restore", "battery-restore"])
def test_the_panel_and_its_battery_are_repaired_apart(full: HelicsConfig, first: str) -> None:
    """The relays need the panel, and the trouble contact both."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    _event(bld, "gas-detection", action="battery-fail")
    _event(bld, "gas-detection", action="fail")
    bld.step(1.0)
    assert _relays(bld) == (0.0, 0.0) and _trouble(bld) is True
    _event(bld, "gas-detection", action=first)
    bld.step(1.0)
    healthy = 1.0 if first == "restore" else 0.0
    assert _relays(bld) == (healthy, healthy) and _trouble(bld) is True
    _event(bld, "gas-detection", action="restore" if first == "battery-restore" else "battery-restore")
    bld.step(1.0)
    assert _relays(bld) == (1.0, 1.0) and _trouble(bld) is False


@pytest.mark.parametrize("cause", ["the panel failed", "EP-1 is lost"])
def test_the_trouble_contact_tells_of_the_panel_and_its_supply(full: HelicsConfig, cause: str) -> None:
    """It is on for a failed panel, and while the panel runs on its battery."""
    bld = build(full, "building")
    bld.step(1.0)
    assert _trouble(bld) is False
    if cause == "EP-1 is lost":
        bld.apply_input("power/bus.ep1.energized", False)
    else:
        _event(bld, "gas-detection", action="fail")
    bld.step(1.0)
    assert _trouble(bld) is True
    bld.apply_input("power/bus.ep1.energized", True)
    _event(bld, "gas-detection", action="restore")
    bld.step(1.0)
    assert _trouble(bld) is False


def test_an_outage_with_a_dead_battery_latches_the_supply_without_a_plc(full: HelicsConfig) -> None:
    """The utilities autopilot latches as plc-utilities does, at the transfer to the genset
    and again when the genset's fuel ends, and opens the valve 10 minutes after the relay
    is healthy. A genset exercise has no moment without EP-1, so it does not find the
    battery."""
    lf = LocalFederation(full)
    bld, utl, power = lf.feds["building"], lf.feds["utilities"], lf.feds["power"]
    assert isinstance(utl, UtilitiesFederate) and isinstance(power, PowerFederate)
    lf.run(5)
    _event(bld, "gas-detection", action="battery-fail")
    _event(power, "genset-exercise", action="start", duration=60)
    lf.run(400)
    assert power.gen_runs and power.gen_runs[-1].kind == "exercise"
    assert utl.co2.shutoffs == 0 and utl.co2.valve_open
    _event(power, "utility-breaker", action="open")
    lf.run(60)
    assert power.grid.on_emergency and utl.co2.latched and utl.co2.shutoffs == 1
    assert _relays(bld) == (1.0, 1.0) and not utl.co2.valve_open
    power.grid.fuel_pct = 0.0
    lf.run(60)
    assert _relays(bld) == (0.0, 0.0) and utl.co2.shutoffs == 2
    _event(power, "utility-breaker", action="close")
    lf.run(CO2_AUTO_RESET_S - 10)
    assert _relays(bld) == (1.0, 1.0) and utl.co2.latched and not utl.co2.valve_open
    lf.run(30)
    assert not utl.co2.latched and utl.co2.valve_open and utl.co2.shutoffs == 2


@pytest.mark.parametrize("cause", ["failed", "unpowered"])
def test_a_dead_detection_panel_detects_nothing(full: HelicsConfig, cause: str) -> None:
    """A panel that has failed, or that has no power (EP-1 is dead and the battery
    empty), went on reading the rooms, raising tiers and sounding the horns. It now
    shows its last readings and no tier. Loss of detection fails toward ventilation:
    the fans are commanded on, and run while EP-1 is live."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.step(10.0)
    ppm = [f"building/bas-vent.co2_{n}_ppm" for n in range(1, 8)]
    before = [bld.values()[k] for k in ppm]
    if cause == "failed":
        _event(bld, "gas-detection", action="fail")
    else:
        _empty_battery(bld)
    bld.apply_input("cellar/co2.vent_gps", 400.0)
    _event(bld, "co2-leak", zone="tank", rate="high", duration=3600)
    for _ in range(120):
        bld.step(10.0)
    assert bld.cel.co2_ppm > 30000.0 and bld.cel.areas["tank"].co2_ppm > 30000.0  # the rooms
    vals = bld.values()
    assert [vals[k] for k in ppm] == before
    assert not any(vals[f"building/bas-vent.co2_tier_{n}"] for n in (1, 2, 3))
    assert vals["building/bas-vent.co2_area_tier_1"] is False
    assert vals["building/bas-vent.horn_strobe"] is False
    assert vals["building/bas-vent.purge_fan_1"] is True and vals["building/bas-vent.area_exhaust"] is True
    assert vals["building/bas-vent.purge_fan_1_status"] is (cause == "failed")
    # The panel is back: it reads the rooms, and the horns sound at tier 3.
    _event(bld, "gas-detection", action="restore")
    bld.apply_input("power/bus.ep1.energized", True)
    bld.step(10.0)
    vals = bld.values()
    assert vals["building/bas-vent.co2_tier_3"] is True and vals["building/bas-vent.horn_strobe"] is True


def test_the_highest_sensor_trips_the_tiers(full: HelicsConfig) -> None:
    """The panel compared the average reading: sensor 4 read up to 4 % over a tier
    that was still off, with the relay healthy."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    bld.apply_input("cellar/co2.vent_gps", 150.0)
    for _ in range(3000):
        bld.step(1.0)
        vals = bld.values()
        highest = max(float(vals[f"building/bas-vent.co2_{n}_ppm"]) for n in range(1, 5))
        for n, limit in enumerate((5000.0, 15000.0, 30000.0), start=1):
            assert vals[f"building/bas-vent.co2_tier_{n}"] is (highest >= limit)
        if highest > 30000.0:
            break
    assert highest > 30000.0
    assert vals["building/vent.co2_shutoff_ok"] == 0.0


@pytest.mark.parametrize("room", ["cellar", "tank"])
def test_the_exhaust_runs_from_tier_1_until_the_air_is_clear(full: HelicsConfig, room: str) -> None:
    """The purge fans (cellar) and the area exhaust (the other rooms) start at 5,000 ppm
    and stop below 3,500 ppm. A later start leaves people in tier 1 without ventilation,
    and one limit for both would start and stop the fans every few minutes."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    sensors, fan = ((1, 2, 3, 4), "purge_fan_1") if room == "cellar" else ((5,), "area_exhaust")
    if room == "tank":
        _event(bld, "co2-leak", zone="tank", rate="medium", duration=300)
    seen: set[bool] = set()
    running = False
    for second in range(3600):
        bld.apply_input("cellar/co2.vent_gps", 60.0 if room == "cellar" and second < 300 else 0.0)
        bld.step(1.0)
        vals = bld.values()
        ppm = max(float(vals[f"building/bas-vent.co2_{n}_ppm"]) for n in sensors)
        running = ppm >= 5000.0 or (running and ppm >= 3500.0)
        assert vals[f"building/bas-vent.{fan}"] is running, (second, ppm)
        seen.add(running)
    assert seen == {False, True} and not running


def test_the_purge_fans_need_ep1(full: HelicsConfig) -> None:
    """While EP-1 is dark nothing clears the cellar: the fans that bas-vent commands on
    move no air."""
    ppm: dict[bool, float] = {}
    for live in (True, False):
        bld = build(full, "building")
        assert isinstance(bld, BuildingFederate)
        bld.cel.co2_ppm = 20000.0
        bld.apply_input("power/bus.ep1.energized", live)
        for _ in range(600):
            bld.step(1.0)
        vals = bld.values()
        assert vals["building/bas-vent.purge_fan_1"] is True
        assert vals["building/bas-vent.purge_fan_1_status"] is live
        ppm[live] = bld.cel.co2_ppm
    assert ppm[True] < 0.5 * ppm[False]


def test_the_makeup_air_starts_with_the_kettle_hood(full: HelicsConfig) -> None:
    """Without it the hood's exhaust pulls the building under the outside pressure."""
    bld = build(full, "building")
    for heat_kw, runs in ((0.0, False), (60.0, True), (0.0, False)):
        bld.apply_input("brewhouse/hood.heat_kw", heat_kw)
        bld.step(1.0)
        assert bld.values()["building/bas-vent.mua_enable"] is runs


def test_a_supply_leak_comes_out_of_the_bulk_tank(full: HelicsConfig) -> None:
    """What a leak puts into a room leaves the header and the tank, so the header
    pressure falls and the stones and the filler notice."""
    lf = LocalFederation(full)
    lf.run(60)
    utl, bld = lf.feds["utilities"], lf.feds["building"]
    assert isinstance(utl, UtilitiesFederate) and isinstance(bld, BuildingFederate)
    drawn = ("cellar/co2.draw_slpm", "packaging/co2.draw_slpm")
    before = utl.co2.supply_psig
    _event(bld, "co2-leak", zone="tank", rate="high", duration=3600)
    lf.run(3)
    kg, vented = utl.co2.kg, 0.0
    for _ in range(60):
        lf.step(1.0)
        kg -= sum(utl.input(k, 0.0) for k in drawn) / 60.0 * 1.977e-3
        vented += 40.0 * bld.input("utilities/co2.supply_psig", 0.0) / 60.0 / 1000.0
    assert utl.co2.valve_open and utl.co2.supply_psig < before - 15.0
    assert kg - utl.co2.kg == pytest.approx(vented, rel=0.01)


def test_supply_valve_is_hardwired_through_the_relay(full: HelicsConfig) -> None:
    """EP-1 powers the valve's solenoid through the relay: a PLC (or attacker)
    write of 1 opens it only while EP-1 is live and the relay is healthy, and the
    limit switch tells the truth. The relay reads open until the building first
    reports."""
    utl = build(full, "utilities")
    assert isinstance(utl, UtilitiesFederate)
    assert utl.values()["utilities/co2relay.co2_ok"] is False
    utl.write("co2.main_valve", True)
    utl.step(1.0)
    assert utl.values()["utilities/co2.valve_open"] is False
    utl.apply_input("building/vent.co2_shutoff_ok", 1.0)
    utl.write("co2.main_valve", True)
    utl.step(1.0)
    vals = utl.values()
    assert vals["utilities/co2relay.co2_ok"] is True
    assert vals["utilities/co2.valve_open"] is True
    utl.apply_input("power/bus.ep1.energized", False)
    utl.step(1.0)
    assert utl.values()["utilities/co2.valve_open"] is False
    utl.apply_input("power/bus.ep1.energized", True)
    utl.step(1.0)
    assert utl.values()["utilities/co2.valve_open"] is True  # and nobody has to reset it
    assert utl.truth()["co2_supply"]["shutoffs"] == 0
    utl.apply_input("building/vent.co2_shutoff_ok", 0.0)
    utl.write("co2.main_valve", True)
    for _ in range(60):
        utl.step(1.0)
    vals = utl.values()
    assert vals["utilities/co2.valve_open"] is False
    assert vals["utilities/co2.supply_psig"] == 0.0
    assert utl.truth()["co2_supply"]["shutoffs"] == 1


def test_shutoff_stops_a_supply_leak_and_the_autopilot_latches(full: HelicsConfig) -> None:
    """The whole federation: a high leak at the filler reaches tier 3, the
    shutoff closes the bulk valve, the supply header bleeds down and the leak
    stops, the area clears, and the autopilot reopens the supply only after
    the relay has been healthy for CO2_AUTO_RESET_S (a latching shutoff)."""
    lf = LocalFederation(full)
    lf.run(60)
    utl = lf.feds["utilities"]
    bld = lf.feds["building"]
    assert isinstance(utl, UtilitiesFederate) and isinstance(bld, BuildingFederate)
    assert utl.co2.valve_open
    _event(bld, "co2-leak", zone="filler", rate="high", duration=1500)
    for _ in range(1800):
        lf.step(1.0)
        if not utl.co2.valve_open:
            break
    assert not utl.co2.valve_open and utl.co2.latched
    for _ in range(1800):
        lf.step(1.0)
        if lf.values["building/vent.co2_shutoff_ok"] == 1.0:
            break
    assert bld.cel.areas["filler"].co2_ppm * 1.25 < 27000.0
    assert lf.values["building/vent.co2_shutoff_ok"] == 1.0
    assert not utl.co2.valve_open  # still latched
    lf.run(400)  # the leak's 1500 s end, while the shutoff holds the supply closed
    lf.run(int(CO2_AUTO_RESET_S) + 30)
    assert utl.co2.valve_open and not utl.co2.latched
    assert utl.co2.shutoffs == 1  # the leak ended, so the reopened supply holds


@pytest.mark.parametrize(("zone", "trips_within_s"), [("tank", 200), ("draft", 200), ("filler", 1200)])
def test_a_full_size_leak_reaches_the_shutoff_in_every_area(full: HelicsConfig, zone: str, trips_within_s: int) -> None:
    """The largest leak that the event API accepts. In the tank room and the cold room it
    reaches tier 3 within about three minutes. The packaging hall has 12 times the air of
    the tank room, so there it takes about 19 minutes, and tier 2 comes after about 7."""
    lf = LocalFederation(full)
    lf.run(60)
    utl = lf.feds["utilities"]
    bld = lf.feds["building"]
    assert isinstance(utl, UtilitiesFederate) and isinstance(bld, BuildingFederate)
    leak = EventRequest.model_validate({"event": "co2-leak", "zone": zone, "rate": "high", "duration": 1800})
    _event(bld, leak.event, **leak.params)
    area = bld.cel.areas[zone]
    tripped_after = tier_2_after = 0
    for second in range(trips_within_s):
        lf.step(1.0)
        tier_2_after = tier_2_after or (second if area.tiers[1] else 0)
        if not utl.co2.valve_open:
            tripped_after = second
            break
    assert tripped_after and utl.co2.latched and area.tiers[2]
    if zone == "filler":
        # The hall fills no faster than its volume lets it, and the operators have the time
        # between the tiers.
        assert 300 < tier_2_after < 600 < tripped_after


@pytest.mark.parametrize(("zone", "rate"), [("tank", "low"), ("draft", "low"), ("filler", "low"), ("filler", "medium")])
def test_a_small_leak_stays_in_tier_1(full: HelicsConfig, zone: str, rate: str) -> None:
    """The exhaust that starts at tier 1 holds it, however long it runs."""
    bld = build(full, "building")
    assert isinstance(bld, BuildingFederate)
    _event(bld, "co2-leak", zone=zone, rate=rate, duration=6 * 3600)
    seen = False
    for _ in range(6 * 360):
        bld.step(10.0)
        tiers = bld.cel.areas[zone].tiers
        seen = seen or tiers[0]
        assert not tiers[1]
    assert seen


def test_refrigerant_leak_detector_and_charge_record(full: HelicsConfig) -> None:
    """A broken line empties the charge: the detector passes the 1,000 ppm OEL,
    capacity falls and the controller trips on low suction; a recharge writes
    the 40 CFR 84 Subpart C record with its leak rate."""
    utl = build(full, "utilities")
    assert isinstance(utl, UtilitiesFederate)
    _event(utl, "refrigerant-leak", rate="high")
    for _ in range(15 * 60):
        utl.step(1.0)
    vals = utl.values()
    # The room holds more than the detector can read: it stays at its full scale.
    low, high = tag_range("UTL.CHL.AT01.PV")
    assert low < 1000.0 < high < utl.truth()["refrigerant"]["room_ppm"]
    assert vals["utilities/chiller.refrig_ppm"] == high
    assert vals["utilities/chiller.fault"] is True
    _event(utl, "refrigerant-leak", action="repair")
    _event(utl, "refrigerant-leak", action="recharge")
    rec = utl.truth()["refrigerant"]["records"][-1]
    assert rec["added_lb"] > 0.4 * REFRIG_NAMEPLATE_LB
    assert rec["leak_rate_pct_yr"] > REFRIG_LEAK_TRIGGER_PCT and rec["exceeds_trigger"]
    utl.step(1.0)
    assert utl.values()["utilities/chiller.fault"] is False


def test_bess_thermal_event_trips_the_pcs(full: HelicsConfig) -> None:
    """A failing cell heats; the BMS trips the PCS at 140 °F, and past 176 °F
    the off-gas detector reads the venting cell (UL 9540A)."""
    pytest.importorskip("opendssdirect")
    pwr = build(full, "power")
    assert isinstance(pwr, PowerFederate)
    pwr.step(1.0)
    vals = pwr.values()
    assert float(vals["power/bess-pcs.cell_temp_f"]) < 100.0
    assert vals["power/bess-pcs.fault"] is False
    assert vals["power/bess-pcs.connected"] is True
    _event(pwr, "bess-thermal")
    for _ in range(150):
        pwr.step(1.0)
        if pwr.grid.bess_fault:
            break
    assert 140.0 <= pwr.grid.cell_f < 142.0 and pwr.grid.offgas_ppm == 0.0
    for _ in range(90):
        pwr.step(1.0)
    vals = pwr.values()
    assert float(vals["power/bess-pcs.cell_temp_f"]) > 176.0
    assert float(vals["power/bess-pcs.offgas_ppm"]) > 50.0
    assert vals["power/bess-pcs.fault"] is True
    assert vals["power/bess-pcs.p_kw"] == 0.0
    assert vals["power/bess-pcs.connected"] is False  # the PCS opened
    _event(pwr, "bess-thermal", action="clear")
    pwr.step(1.0)
    assert pwr.values()["power/bess-pcs.fault"] is False
    assert pwr.values()["power/bess-pcs.connected"] is True


def test_bess_cell_temperature_stays_in_the_range_of_its_tag(full: HelicsConfig) -> None:
    """A runaway ends at 900 °F, and the tag of the BMS reading covers that."""
    pytest.importorskip("opendssdirect")
    low, high = tag_range("PWR.BESS.TT01.PV")
    pwr = build(full, "power")
    _event(pwr, "bess-thermal")
    for _ in range(20):
        pwr.step(60.0)
        assert low <= float(pwr.values()["power/bess-pcs.cell_temp_f"]) <= high
    assert pwr.values()["power/bess-pcs.cell_temp_f"] == 900.0


def test_boiler_header_stays_under_the_section_iv_safety_valve(full: HelicsConfig) -> None:
    """The Section IV boiler runs at 12 psig; a 30 psig setpoint write (a PLC
    fault or an attacker) is capped by the safety valve at the 15 psig MAWP,
    and each lift is counted."""
    utl = build(full, "utilities")
    assert isinstance(utl, UtilitiesFederate)
    for _ in range(600):
        utl.step(1.0)
    assert 11.0 <= utl.blr.psig <= 13.5
    for _ in range(600):
        utl.write("boiler.enable", True)
        utl.write("boiler.pressure_sp_psig", 30.0)
        utl.step(1.0)
    assert utl.blr.psig == BOILER_MAWP_PSIG
    assert utl.truth()["utilities"]["boiler_safety_lifts"] >= 1


@pytest.mark.parametrize("cause", ["low water", "a tripped feeder"])
def test_the_boiler_does_not_fire_without_water_or_power(full: HelicsConfig, cause: str) -> None:
    """The low-water cutoff is a hardwired trip (DESIGN.md §6.3): a PLC or an attacker
    that enables the boiler does not fire it dry."""
    utl = build(full, "utilities")
    assert isinstance(utl, UtilitiesFederate)
    utl.apply_input("brewhouse/steam.demand_kw", 100.0)
    for stopped in (False, True, False):
        if cause == "low water":
            _event(utl, "low-water", action="trip" if stopped else "clear")
        else:
            utl.apply_input("power/bus.boiler.energized", not stopped)
        utl.write("boiler.enable", True)
        utl.write("boiler.pressure_sp_psig", 12.0)
        for _ in range(10):
            utl.step(1.0)
        assert (utl.blr.power_kw == 0.0) is stopped


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"event": "co2-leak"}, "zone"),
        ({"event": "co2-leak", "zone": "cellar"}, "zone"),
        ({"event": "co2-leak", "zone": "tank", "rate": "huge"}, "rate"),
        ({"event": "gas-detection", "action": "reset"}, "fail, restore, battery-fail, battery-restore"),
        ({"event": "gas-detection", "action": ["battery-fail"]}, "battery-fail"),
        ({"event": "gas-detection", "action": "battery-fail", "duration": 60}, "does not take duration"),
        ({"event": "refrigerant-leak", "action": "vent"}, "leak, repair, or recharge"),
        ({"event": "bess-thermal", "action": "stop"}, "start or clear"),
    ],
)
def test_new_event_validation(body: dict[str, object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        EventRequest.model_validate(body)


def test_new_events_are_accepted() -> None:
    for body in (
        {"event": "co2-leak", "zone": "draft", "rate": "low", "duration": 300},
        {"event": "gas-detection"},
        {"event": "gas-detection", "action": "battery-fail"},
        {"event": "gas-detection", "action": "battery-restore"},
        {"event": "refrigerant-leak", "rate": "low"},
        {"event": "bess-thermal"},
    ):
        EventRequest.model_validate(body)


def test_the_scorch_run_looks_at_the_purge_while_it_runs(full: HelicsConfig) -> None:
    """The cellar-co2-leak run of scenario-full.yml releases CO2, waits, and reads bas-vent's
    purge-fan status and tier 1. Both clear soon after the release ends, so the wait must
    end well before that: the read is still true two minutes later than planned."""
    apps = yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))["spec"]["apps"]
    scorch = next(app for app in apps if app["name"] == "scorch")["metadata"]
    steps = {step["name"]: step for step in scorch["components"]}
    run = next(run for run in scorch["runs"] if run["name"] == "cellar-co2-leak")
    order = run["start"]
    assert order[order.index("co2-release") :] == ["co2-release", "co2-spread", "check-purge"]
    release = dict(steps["co2-release"]["metadata"]["events"][0])
    pause = steps["co2-spread"]["metadata"]["duration"]
    assert pause.endswith("m")
    federation = LocalFederation(full)
    federation.run(5.0)
    _event(federation.feds["cellar"], release.pop("event"), **release)
    federation.run(60.0 * int(pause[:-1]))
    for _ in range(120):
        vals = federation.feds["building"].values()
        assert vals["building/bas-vent.co2_tier_1"] is True, federation.t
        assert vals["building/bas-vent.purge_fan_1_status"] is True, federation.t
        federation.step(1.0)

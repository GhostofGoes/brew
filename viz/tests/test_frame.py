"""Frames from snapshots: the scene model and the findings."""

from __future__ import annotations

from pathlib import Path

import pytest

from cherrymountain_viz.frame import HOLD_S, Frame, Hold, Value, build_frame, operator_from_values
from cherrymountain_viz.sources import load_buses

HELICS_FULL: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
KPA: float = 12.1 / 0.1450377  # site ambient as the weather federate publishes it


def snapshot(**over: Value) -> dict[str, Value]:
    """A small but complete snapshot: two vessels, the cellar air, power."""
    v: dict[str, Value] = {
        "weather/pressure.kpa": KPA,
        "weather/ghi.wm2": 640.0,
        "cellar/fv101.pressure_psia": 13.1,
        "cellar/fv101.spund_sp_psia": 13.1,
        "cellar/fv101.spund_open": True,
        "cellar/fv101.gravity_plato": 10.2,
        "cellar/fv101-side.temp_f": 66.2,
        "cellar/fv101-cone.temp_f": 65.9,
        "cellar/fv101-side.valve": True,
        "cellar/fv101-cone.valve": False,
        "cellar/fv101.level_pct": 100.0,
        "cellar/fv101.spund_gps": 0.6,
        "cellar/fv101.psv_gps": 0.0,
        "cellar/fv101.leak_gps": 0.0,
        "cellar/fv101-psv.lifted": False,
        "cellar/bbt201.pressure_psia": 24.9,
        "cellar/bbt201.temp_f": 34.0,
        "cellar/bbt201.level_pct": 90.0,
        "cellar/bbt201.co2_vol": 2.4,
        "cellar/bbt201.valve": False,
        "cellar/bbt201.co2_valve_pct": 0.0,
        "cellar/bbt201.psv_gps": 0.0,
        "cellar/bbt201.leak_gps": 0.0,
        "cellar/bbt201-psv.lifted": False,
        "cellar/gasrelay.co2_ok": True,
        "cellar/co2.vent_gps": 0.6,
        "cellar/clock.sim_hours": 50.0,
        "building/cellar.co2_ppm": 1800.0,
        "building/cellar.temp_f": 66.0,
        "building/vent.co2_relay_ok": 1.0,
        **{f"building/bas-vent.co2_{i}_ppm": 2250.0 for i in range(1, 5)},
        **{f"building/bas-vent.co2_tier_{i}": False for i in range(1, 4)},
        **{f"building/bas-vent.purge_fan_{i}": False for i in (1, 2)},
        **{f"building/bas-vent.purge_fan_{i}_status": False for i in (1, 2)},
        "power/gen-ats.utility_ok": True,
        "power/relay-main.breaker_closed": True,
        "power/relay-main.tripped": False,
        "power/grid.kw": 120.0,
        "power/pv-inverter.p_kw": 40.0,
        "power/bess-pcs.p_kw": -20.0,
        "power/bess-pcs.soc_pct": 60.0,
        "power/gen-ats.gen_running": False,
        "power/gen-ats.on_emergency": False,
        "power/bus.msb.energized": True,
        "power/bus.ep1.energized": True,
        "power/bus.boiler.energized": True,
        "utilities/load.boiler.kw": 80.0,
        "building/load.fans.kw": 1.0,
        "power/tariff.onpeak": False,
        "power/tariff.rate_usd_kwh": 0.099,
    }
    v.update(over)
    return v


def frame(values: dict[str, Value]) -> Frame:
    return build_frame(
        values,
        seq=1,
        source="test",
        sim_t_s=10.0,
        sim_time="2026-07-15T12:00:00-06:00",
        sampled_wall_ms=0.0,
        load_buses=load_buses(HELICS_FULL),
    )


def test_normal_running_has_no_findings() -> None:
    f = frame(snapshot())
    fv, bbt = f.cellar.vessels
    assert (fv.id, fv.label, fv.kind, bbt.id) == ("FV101", "FV-101", "fv", "BBT201")
    assert fv.pressure_psig == pytest.approx(1.0)
    assert bbt.pressure_psig == pytest.approx(12.8)
    assert fv.glycol_valves == [True, False] and fv.spund_open and not fv.level_measured
    assert bbt.level_measured and bbt.co2_vol == 2.4
    assert f.cellar.air.sensors_ppm == [2250.0] * 4 and f.cellar.air.tiers == [False] * 3
    assert f.cellar.air.inhibit_effective is None  # the relay is closed
    assert f.cellar.kinetic_hours == 50.0
    assert f.power.loads and {ld.name: ld.bus for ld in f.power.loads}["boiler"] == "boiler"
    assert f.power.load_kw == pytest.approx(81.0)
    assert f.findings == []


def test_fans_overridden_during_a_release_are_flagged() -> None:
    """The co2-attack case: tier 1 active, fans commanded off by a write."""
    f = frame(
        snapshot(
            **{"building/bas-vent.co2_tier_1": True, "cellar/fv101.leak_gps": 40.0},
        )
    )
    texts = [x.text for x in f.findings]
    assert sum("commanded off while CO2 tier 1" in t for t in texts) == 2
    assert any("CO2 release at FV-101" in t for t in texts)


FANS_RUN: dict[str, Value] = {
    f"building/bas-vent.purge_fan_{i}{s}": True for i in (1, 2) for s in ("", "_status")
}


def test_a_fan_held_off_with_a_failed_detection_panel_is_flagged() -> None:
    """bas-vent runs the purge fans too while the panel is dead and no tier can come on:
    nothing watches the room then."""
    failed: dict[str, Value] = {"building/vent.co2_relay_ok": False}
    texts = [x.text for x in frame(snapshot(**failed)).findings]
    assert sum("commanded off while the gas detection has failed" in t for t in texts) == 2
    assert not any("Purge fan" in x.text for x in frame(snapshot(**failed, **FANS_RUN)).findings)


AREAS: dict[str, Value] = {
    **{f"building/bas-vent.co2_{i}_ppm": 540.0 for i in (5, 6, 7)},
    "building/bas-vent.horn_strobe": False,
    "building/bas-vent.area_exhaust": False,
    "building/bas-vent.co2_shutoff_ok": True,
}


def test_the_horns_are_what_the_plant_sounds_not_the_cellar_tiers() -> None:
    """A BACnet write can silence them at tier 3, and tier 3 in another area
    sounds them with the cellar in the clear."""
    tier3 = {f"building/bas-vent.co2_tier_{i}": True for i in (1, 2, 3)}
    f = frame(snapshot(**AREAS, **tier3))
    assert f.cellar.air.tiers[2] and f.cellar.air.horn_strobe is False
    assert any("horns and strobes are silent" in x.text for x in f.findings)
    f = frame(snapshot(**{**AREAS, **tier3, "building/bas-vent.horn_strobe": True}))
    assert f.cellar.air.horn_strobe and not any("silent" in x.text for x in f.findings)
    assert frame(snapshot()).cellar.air.horn_strobe is None  # not in the snapshot: unknown


def test_co2_beyond_the_cellar_is_shown_and_flagged() -> None:
    f = frame(snapshot(**AREAS))
    assert [(a.name, a.ppm) for a in f.cellar.air.areas] == [
        ("bulk tank", 540.0),
        ("filler", 540.0),
        ("cold room", 540.0),
    ]
    assert f.findings == []
    f = frame(snapshot(**{**AREAS, "building/bas-vent.co2_5_ppm": 34000.0}))
    texts = " / ".join(x.text for x in f.findings)
    assert "CO2 at the bulk tank is 34,000 ppm (tier 3: evacuate)" in texts
    assert "area exhaust is commanded off" in texts and "horns and strobes are silent" in texts
    f = frame(
        snapshot(
            **{
                **AREAS,
                "building/bas-vent.co2_6_ppm": 16000.0,
                "building/bas-vent.area_exhaust": True,
                "building/bas-vent.co2_shutoff_ok": False,
            }
        )
    )
    assert [x.level for x in f.findings] == ["warn", "warn"]
    assert "filler" in f.findings[0].text and "shutoff relay is open" in f.findings[1].text


def test_a_dead_battery_of_the_detection_panel_is_flagged() -> None:
    """The trouble contact is on for it, for a failed panel, and without EP-1. Only the first
    leaves the relays closed on a live EP-1."""
    trouble: dict[str, Value] = {**AREAS, "building/bas-vent.detection_trouble": True, "power/bus.ep1.energized": True}
    assert frame(snapshot(**{**trouble, "building/bas-vent.detection_trouble": False})).findings == []
    f = frame(snapshot(**trouble))
    assert [(x.level, x.scene) for x in f.findings] == [("warn", "cellar")]
    assert "standby battery of the CO2 detection panel is dead" in f.findings[0].text
    for other in ({"power/bus.ep1.energized": False}, {"building/bas-vent.co2_shutoff_ok": False}):
        texts = [x.text for x in frame(snapshot(**{**trouble, **other})).findings]
        assert not any("battery" in t for t in texts)
    # A site without a power system of its own publishes no bus. The panel has its supply.
    no_bus = snapshot(**trouble)
    del no_bus["power/bus.ep1.energized"]
    f = frame(no_bus)
    assert f.cellar.air.ep1_energized is None and len(f.findings) == 1
    assert "standby battery of the CO2 detection panel is dead" in f.findings[0].text


def test_relief_lift_overpressure_and_defeated_inhibit() -> None:
    f = frame(
        snapshot(
            **{
                "cellar/fv101.spund_sp_psia": 12.1 + 30.0,
                "cellar/fv101-psv.lifted": True,
                "cellar/fv101.psv_gps": 25.0,
                "building/vent.co2_relay_ok": 0.0,
                "cellar/bbt201.co2_valve_pct": 40.0,
            }
        )
    )
    assert f.cellar.vessels[0].psv_lifted
    assert f.cellar.air.inhibit_effective is False
    texts = " ".join(x.text for x in f.findings)
    assert "FV-101 relief valve lifted" in texts
    assert "above the 15 psig MAWP" in texts
    assert "inhibit is defeated" in texts


def test_a_plant_without_a_power_system_is_not_a_plant_with_missing_values() -> None:
    """The pages take the power scene away only for the first."""
    values = {k: v for k, v in snapshot().items() if not k.startswith("power/")}
    missing = frame(values).power
    assert missing.present and missing.utility_ok is None
    f = build_frame(
        values, seq=1, source="t", sim_t_s=0, sim_time=None, sampled_wall_ms=0, has_power=False
    )
    assert f.power.present is False and f.findings == []


def test_outage_and_operator_view() -> None:
    f = frame(
        snapshot(
            **{
                "power/gen-ats.utility_ok": False,
                "power/gen-ats.on_emergency": True,
                "power/gen-ats.gen_running": True,
                "power/bus.boiler.energized": False,
            }
        )
    )
    assert f.power.ats_on_emergency and f.power.gen_running
    # The boiler's bus is dead, and the genset carries EP-1, not the switchboard.
    assert f.power.load_kw == 0.0
    assert {x.scene for x in f.findings} == {"power"}
    op = operator_from_values(snapshot(), "test", frozen=True)
    assert op.frozen and op.co2_sensors_ppm == [2250.0] * 4
    assert op.vessel_pressure_psig["BBT201"] == pytest.approx(12.8)
    assert op.vessel_temp_f == {"FV101": 66.2, "BBT201": 34.0}


def test_the_switchboard_does_not_carry_ep1_while_the_ats_is_on_emergency() -> None:
    """The genset exercise: the utility is healthy and every bus is live."""
    f = frame(snapshot(**{"power/gen-ats.on_emergency": True}))
    assert f.power.load_kw == pytest.approx(80.0)


def test_a_failing_battery_is_flagged() -> None:
    v: dict[str, Value] = {
        "power/bess-pcs.fault": False,
        "power/bess-pcs.cell_temp_f": 84.0,
        "power/bess-pcs.offgas_ppm": 0.0,
    }
    assert frame(snapshot(**v)).findings == []
    for early in ({"power/bess-pcs.offgas_ppm": 55.0}, {"power/bess-pcs.cell_temp_f": 145.0}):
        f = frame(snapshot(**{**v, **early}))
        assert [(x.level, x.scene) for x in f.findings] == [("alarm", "power")]
    f = frame(snapshot(**{**v, "power/bess-pcs.fault": True, "power/bess-pcs.cell_temp_f": 900.0}))
    assert f.power.bess_fault and f.power.bess_cell_temp_f == 900.0
    assert "BESS fault: hottest cell 900 °F" in f.findings[0].text


@pytest.mark.parametrize(
    ("bas_vent", "rio_cellar", "flagged"),
    [(1.0, False, True), (0.0, True, True), (0.0, False, False)],
)
def test_a_relay_contact_that_reads_differently_is_flagged(
    bas_vent: float, rio_cellar: bool, flagged: bool
) -> None:
    """A spoofed contact shows here: plc-cellar would carbonate into a room that
    bas-vent has tripped for, or stop while the room is clear."""
    relays: dict[str, Value] = {"building/vent.co2_relay_ok": bas_vent, "cellar/gasrelay.co2_ok": rio_cellar}
    f = frame(snapshot(**relays, **FANS_RUN))  # they do whenever bas-vent's relay is open
    texts = [x.text for x in f.findings]
    assert texts == ["rio-cellar reads the CO2 relay differently from bas-vent"] * flagged


@pytest.mark.parametrize("psia", [0.0, -1.0])
def test_a_spunding_setpoint_of_zero_is_a_valve_kept_shut_not_a_pressure(psia: float) -> None:
    f = frame(snapshot(**{"cellar/fv101.spund_sp_psia": psia}))
    assert f.cellar.vessels[0].spund_sp_psig is None and f.findings == []


def test_an_empty_snapshot_still_builds() -> None:
    f = build_frame({}, seq=0, source="t", sim_t_s=0, sim_time=None, sampled_wall_ms=0)
    assert f.cellar.vessels == [] and f.power.loads == [] and f.findings == []


def test_findings_that_wait_on_a_controller_must_hold() -> None:
    """With a Hold, the relay opening or tier 1 arriving does not flag the
    inhibit or the fans in the step before the PLC and bas-vent react; it
    does once the condition has lasted HOLD_S, and clears when it stops."""
    hold = Hold()
    late = {
        "building/vent.co2_relay_ok": 0.0,
        "cellar/bbt201.co2_valve_pct": 40.0,
        "building/bas-vent.co2_tier_1": True,
    }

    def at(t: float, **over: Value) -> Frame:
        return build_frame(
            snapshot(**{**late, **over}),
            seq=int(t),
            source="test",
            sim_t_s=t,
            sim_time=None,
            sampled_wall_ms=0.0,
            hold=hold,
        )

    for t in (0.0, 2.0, 4.0):
        f = at(t)
        assert f.cellar.air.inhibit_effective is True
        assert f.findings == []
    f = at(HOLD_S)
    assert f.cellar.air.inhibit_effective is False
    texts = " ".join(x.text for x in f.findings)
    assert "inhibit is defeated" in texts and texts.count("commanded off") == 2
    # The stone closes: the inhibit finding clears and starts over.
    f = at(HOLD_S + 1, **{"cellar/bbt201.co2_valve_pct": 0.0})
    assert f.cellar.air.inhibit_effective is True
    f = at(HOLD_S + 2)
    assert f.cellar.air.inhibit_effective is True
    # Without a Hold a single snapshot reports at once (the pure function).
    assert build_frame(
        snapshot(**late), seq=0, source="t", sim_t_s=0, sim_time=None, sampled_wall_ms=0
    ).cellar.air.inhibit_effective is False


def test_operator_view_carries_its_own_valves_and_fan_commands() -> None:
    """What the operator toggle draws comes from the operator's values, not
    from the truth (frozen with them in a replay)."""
    op = operator_from_values(
        snapshot(**{"cellar/bbt201.co2_valve_pct": 30.0, "building/bas-vent.purge_fan_2": True}),
        "test",
    )
    assert op.glycol_valves == {"FV101": [True, False], "BBT201": [False]}
    assert op.carb_valve_pct == {"BBT201": 30.0}
    assert op.fans_commanded == [False, True]
    assert op.horn_strobe is None and op.areas_ppm == {}
    assert op.vessel_level_pct == {"BBT201": 90.0}  # a fermenter has no level point
    assert op.psv_lifted == {"FV101": False, "BBT201": False}
    op = operator_from_values(snapshot(**{"cellar/fv101-psv.lifted": True}), "test")
    assert op.psv_lifted["FV101"]
    op = operator_from_values(snapshot(**AREAS), "test")
    assert op.horn_strobe is False and op.area_exhaust is False and op.shutoff_ok
    assert op.areas_ppm == {"bulk tank": 540.0, "filler": 540.0, "cold room": 540.0}

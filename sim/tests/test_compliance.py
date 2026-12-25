"""Compliance records the federates keep (DESIGN.md §18A): the genset test log
(NFPA 110, 40 CFR 60.4211(f)), the wastewater discharge record (40 CFR 403.5,
the POTW permit), CIP verification records, fill-level inspection against the
NIST Handbook 133 MAV and the 27 CFR 25.142(d) net-contents tolerance, and the
TTB barrel figures of 27 CFR 25.158."""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pytest

from cherrymountain_sim.federate import HelicsConfig, Value, build
from cherrymountain_sim.packaging import (
    BBL_PER_CASE_24X12,
    LABELED_FLOZ,
    MAV_FLOZ,
    TTB_NET_CONTENTS_TOLERANCE_PCT,
    PackagingFederate,
)
from cherrymountain_sim.power import PowerFederate
from cherrymountain_sim.simctl import EventRequest
from cherrymountain_sim.utilities import (
    CIP_IDLE_S,
    CIP_MIN_CAUSTIC_F,
    CIP_MIN_CONTACT_S,
    CIP_MIN_RETURN_MS,
    CIP_MIN_SANITIZE_S,
    CIP_RECORDS,
    CIP_ROOM_C,
    CIP_WATER_MS,
    LPM_PER_GPM,
    UtilitiesFederate,
)

FULL: Path = (
    Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
)


@pytest.fixture(scope="module")
def full() -> HelicsConfig:
    """The full variant's helics.json."""
    return HelicsConfig.load(FULL)


def _event(fed: PowerFederate | UtilitiesFederate, kind: str, **params: object) -> None:
    fed.handle_message(json.dumps({"event": {"type": kind, "params": params}}))


def test_genset_exercise_runs_under_load_and_is_logged(full: HelicsConfig) -> None:
    """A remote start (plc-power's weekly exercise) transfers EP-1 to the set,
    so the test runs under load, and the run is logged with its hours. With
    every EP-1 load at its rating (33 kW, more than the plant draws) the 30 %
    of nameplate NFPA 110 asks for is met; the hour meter and the calendar-year test hours advance."""
    pytest.importorskip("opendssdirect")
    fed = build(full, "power")
    assert isinstance(fed, PowerFederate)
    for ld in fed.cfg.loads:
        fed.apply_input(ld.key, ld.rated_kw)
    fed.write("gen-ats.gen_start", True)
    for _ in range(40 * 60):
        fed.step(1.0)
    g = fed.grid
    assert g.gen_running and g.on_emergency and g.exercising
    assert fed.energized["ep1"] and fed.energized["msb"]
    assert fed.values()["power/gen-ats.gen_kw"] == pytest.approx(33.0, abs=0.5)
    assert fed.values()["power/gen-ats.utility_ok"] is True
    fed.write("gen-ats.gen_start", False)
    fed.step(1.0)
    assert not g.on_emergency and not g.exercising  # retransfer at once
    for _ in range(301):
        fed.step(1.0)
    assert not g.gen_running  # cool-down done
    assert len(fed.gen_runs) == 1
    run = fed.gen_runs[0]
    assert run.kind == "exercise"
    assert run.nfpa110_duration_ok and run.nfpa110_load_ok
    assert run.loaded_s == pytest.approx(40 * 60 - 8, abs=2.0)
    assert run.avg_kw == pytest.approx(33.0, abs=0.5)
    assert g.gen_hours_total == pytest.approx((40 * 60 + 302) / 3600, abs=0.01)
    assert g.gen_test_hours_year == pytest.approx(g.gen_hours_total)
    truth = fed.truth()["genset"]
    assert truth["test_hours_cap"] == 100.0 and truth["runs"][0]["kind"] == "exercise"


def test_genset_exercise_event_with_a_load_bank(full: HelicsConfig) -> None:
    """At the plant's everyday EP-1 load the monthly test falls short of 30 %
    of nameplate (the annual supplemental load test of NFPA 110 would be due),
    and a timed ``genset-exercise`` event with a load bank makes it up. The
    event ends the exercise by itself, and a utility outage during a test turns
    the run into an emergency run."""
    pytest.importorskip("opendssdirect")
    fed = build(full, "power")
    assert isinstance(fed, PowerFederate)
    for ld in fed.cfg.loads:
        fed.apply_input(ld.key, 12.0 if ld.name == "chiller" else 1.0)
    _event(fed, "genset-exercise")  # 30 minutes under load, after the warm-up
    for _ in range(1800 + 20):
        fed.step(1.0)
    assert not fed.grid.exercising and fed.gen_runs == []  # still cooling down
    for _ in range(300):
        fed.step(1.0)
    run = fed.gen_runs[-1]
    assert run.kind == "exercise" and run.nfpa110_duration_ok
    assert run.loaded_s == pytest.approx(1800.0, abs=2.0)
    assert not run.nfpa110_load_ok and run.avg_kw < 30.0

    _event(fed, "genset-exercise", duration=1800, load_bank_kw=40)
    for _ in range(1800 + 320):
        fed.step(1.0)
    run = fed.gen_runs[-1]
    assert run.load_bank_kw == 40.0 and run.nfpa110_load_ok
    assert fed.grid.gen_test_hours_year == pytest.approx(fed.grid.gen_hours_total)

    _event(fed, "genset-exercise", duration=3600)
    for _ in range(60):
        fed.step(1.0)
    _event(fed, "utility-breaker", action="open")
    for _ in range(30):
        fed.step(1.0)
    assert fed.grid.on_emergency and not fed.grid.exercising
    assert fed.grid.run is not None and fed.grid.run.kind == "emergency"


def test_the_load_bank_never_takes_the_set_past_its_nameplate(full: HelicsConfig) -> None:
    """A bank set to 100 kW beside EP-1's 33 kW takes the 67 kW that are left, and
    the log records what it took."""
    pytest.importorskip("opendssdirect")
    fed = build(full, "power")
    assert isinstance(fed, PowerFederate)
    for ld in fed.cfg.loads:
        fed.apply_input(ld.key, ld.rated_kw)
    _event(fed, "genset-exercise", duration=60, load_bank_kw=100)
    for _ in range(400):
        fed.step(1.0)
    run = fed.gen_runs[-1]
    assert run.max_kw == pytest.approx(100.0)
    assert run.load_bank_kw == pytest.approx(67.0, abs=0.5)


def test_genset_exercise_event_validation() -> None:
    """The event API refuses a load bank above nameplate, a boolean, a bad
    action, and a bad duration; sane requests pass."""
    good: list[dict[str, object]] = [
        {"event": "genset-exercise"},
        {"event": "genset-exercise", "action": "stop"},
        {"event": "genset-exercise", "load_bank_kw": 40, "duration": 1800},
    ]
    for body in good:
        EventRequest.model_validate(body)
    bad: list[dict[str, object]] = [
        {"event": "genset-exercise", "action": "run"},
        {"event": "genset-exercise", "load_bank_kw": 150},
        {"event": "genset-exercise", "load_bank_kw": True},
        {"event": "genset-exercise", "load_bank_kw": "forty"},
        {"event": "genset-exercise", "duration": 0},
    ]
    for body in bad:
        with pytest.raises(ValueError):
            EventRequest.model_validate(body)


def test_wastewater_discharge_record(full: HelicsConfig) -> None:
    """The permit record: a caustic slug is held back (inhibited time and an
    inhibit event are logged), the discharge that follows stays inside the
    6.0-9.0 band, the day's volume and pH range are recorded, and hourly
    samples accumulate."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.settings = fed.settings.model_copy(update={"autopilot": "off"})
    fed.write("wwn.discharge_valve", True)  # the PLC asks to discharge...
    fed.wwn.base_mol = 0.05 * fed.wwn.liters  # ...into a pH 12 caustic dump
    for _ in range(120):
        fed.step(1.0)
    w = fed.wwn
    assert w.inhibit_events == 1 and w.inhibited_s == pytest.approx(120.0)
    assert w.discharged_l_day == 0.0
    fed.write("wwn.acid_pump", True)
    for _ in range(4 * 3600):
        fed.step(1.0)
        if fed.ph < 7.2:
            fed.write("wwn.acid_pump", False)
    assert w.discharged_l_day > 0
    assert w.permit_low <= w.discharge_ph_min <= w.discharge_ph_max <= w.permit_high
    assert len(w.samples) >= 4 and all(0 <= s.ph <= 14 for s in w.samples)
    rec = fed.truth()["wastewater"]
    assert rec["permit_band"] == [6.0, 9.0] and rec["inhibit_events"] == 1
    assert rec["discharge_ph_min"] is not None


def _utilities(full: HelicsConfig, start: str = "") -> UtilitiesFederate:
    """The utilities federate with the PLC in control: only what a test writes runs."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    fed.settings = fed.settings.model_copy(update={"autopilot": "off"})
    if start:
        hour, minute = map(int, start.split(":"))
        fed.clock = fed.clock.model_copy(
            update={"start": fed.clock.start.replace(hour=hour, minute=minute)}
        )
    return fed


def _cip_pumps(fed: UtilitiesFederate, on: bool) -> None:
    fed.write("cip.supply_pump", on)
    fed.write("cip.return_pump", on)


def test_an_inhibit_that_spans_midnight_stays_in_the_run_total(full: HelicsConfig) -> None:
    """The KPI is the run's count. It used to be the day's, so it went back to 0 at
    midnight, and the new day's record had inhibited time with no event."""
    fed = _utilities(full, start="23:50")
    fed.write("wwn.discharge_valve", True)
    fed.wwn.base_mol = 0.05 * fed.wwn.liters
    for _ in range(300):
        fed.step(1.0)
    assert fed.output_value("wastewater.inhibit_events") == 1.0
    for _ in range(600):
        fed.step(1.0)
    rec = fed.truth()["wastewater"]
    assert fed.now.hour == 0 and fed.wwn.inhibited
    assert fed.output_value("wastewater.inhibit_events") == 1.0
    assert rec["inhibit_events"] == 1 and rec["inhibited_s"] == pytest.approx(300.0, abs=2.0)
    fed.wwn.base_mol = 0.0  # neutralized, then a second slug the same day
    fed.step(1.0)
    fed.wwn.base_mol = 0.05 * fed.wwn.liters
    fed.step(1.0)
    assert fed.output_value("wastewater.inhibit_events") == 2.0


@pytest.mark.parametrize("level", [0.4, 0.2])
def test_an_inhibit_counts_although_the_controller_shuts_the_valve(
    full: HelicsConfig, level: float
) -> None:
    """plc-utilities and the built-in operator drop their command as soon as the pH leaves
    the band, so a slug that held the discharge for minutes was on record as one second,
    or not at all. A discharge that the slug cut short counts below the start level too."""
    fed = build(full, "utilities")
    assert isinstance(fed, UtilitiesFederate)
    w = fed.wwn
    w.liters = 0.3 * w.capacity_l
    fed.step(1.0)
    assert fed.on("wwn.discharge_valve")
    w.liters = level * w.capacity_l
    w.base_mol = 0.05 * w.liters
    seconds = 0
    while fed.ph > w.permit_high or not seconds:
        fed.step(1.0)
        seconds += 1
    assert seconds > 60 and not fed.on("wwn.discharge_valve")
    assert w.inhibit_events == 1 and w.inhibited_s == pytest.approx(seconds, abs=2.0)
    w.liters, w.base_mol = 0.1 * w.capacity_l, 0.05 * w.liters
    fed.step(1.0)
    assert w.inhibit_events == 1  # nothing to discharge, so nothing is held back


def test_plain_rinse_water_carries_no_chemical(full: HelicsConfig) -> None:
    """An hour of clean rinse leaves the tank neutral, whatever was dosed last. The
    water's own conductivity used to count as caustic, or as acid, and moved the tank
    out of the permit band. A rinse that still holds caustic does raise the pH."""
    for chem in (1, -1):
        fed = _utilities(full)
        _event(fed, "cip-panel", circuit="fv102")
        fed.cip.chem = chem
        fed.wwn.liters = 0.0
        _cip_pumps(fed, True)
        for _ in range(3600):
            fed.step(1.0)
        assert fed.wwn.liters > 0.9 * fed.wwn.capacity_l
        assert fed.ph == pytest.approx(7.0, abs=1e-6)
    fed.cip.chem = 1
    fed.cip.supply_ms = fed.cip.return_ms = 4.9
    fed.wwn.liters, fed.wwn.base_mol = 100.0, 0.0
    fed.step(60.0)
    assert fed.cip.return_ms > CIP_WATER_MS and fed.ph > 8.0


def test_a_full_neutralization_tank_spills_what_came_in(full: HelicsConfig) -> None:
    """With the discharge shut, the tank's pH never passes that of the drain that
    fills it, and the volume that did not fit is on record. The tank used to keep the
    acid of the water it had spilled."""
    fed = _utilities(full)
    w = fed.wwn
    w.liters = 0.0
    fed.apply_input("brewhouse/drain.gpm", 40.0)
    fed.step(1.0)
    drain_ph = fed.ph
    for _ in range(3 * 3600):
        fed.step(1.0)
    assert w.liters == w.capacity_l
    assert drain_ph < 6.5 and fed.ph == pytest.approx(drain_ph, abs=1e-6)
    came_in = 40.0 * LPM_PER_GPM / 60.0 * (3 * 3600 + 1)
    assert w.overflow_l == pytest.approx(came_in - w.capacity_l, rel=1e-6)
    assert fed.truth()["wastewater"]["overflow_l_day"] == pytest.approx(w.overflow_l_day, abs=0.1)


def test_no_dosing_or_discharge_without_the_main_switchboard(full: HelicsConfig) -> None:
    """The dosing pumps are on the MSB, and the discharge valve fails closed."""
    fed = _utilities(full)
    w = fed.wwn
    w.base_mol = 0.05 * w.liters
    fed.apply_input("power/bus.msb.energized", 0.0)
    for tag in ("wwn.acid_pump", "wwn.discharge_valve"):
        fed.write(tag, True)
    for _ in range(600):
        fed.step(1.0)
    assert w.base_mol == 0.05 * w.liters and w.discharged_l == 0.0
    w.base_mol = 0.0  # in the permit band, and still nothing leaves
    fed.write("wwn.acid_pump", False)
    fed.step(1.0)
    assert w.discharged_l == 0.0
    fed.apply_input("power/bus.msb.energized", 1.0)
    fed.step(1.0)
    assert w.discharged_l > 0.0


def test_an_unheated_cip_circuit_settles_at_room_temperature(full: HelicsConfig) -> None:
    """The flow used to take a fixed 15 kW, which cooled the water below freezing."""
    fed = _utilities(full)
    fed.apply_input("weather/ambient.temp_f", 10.0)  # the skid is indoors
    _event(fed, "cip-panel", circuit="fv102")
    _cip_pumps(fed, True)
    fed.cip.supply_c = 60.0
    coldest = fed.cip.supply_c
    for _ in range(6 * 3600):
        fed.step(1.0)
        coldest = min(coldest, fed.cip.supply_c)
    assert coldest >= CIP_ROOM_C and fed.cip.supply_c == pytest.approx(CIP_ROOM_C, abs=0.1)


def test_the_cip_counts_are_run_totals(full: HelicsConfig) -> None:
    """The KPIs used to count the records kept, which are the last 20, so the totals
    stopped growing and a verified wash went out of the count again."""
    fed = _utilities(full)
    counts: list[tuple[Value, Value]] = []
    for run in range(CIP_RECORDS + 6):  # by hand, and each on another circuit than the one before
        _event(fed, "cip-panel", circuit=("fv101", "fv102")[run % 2])
        acid = run < 3  # an acid wash of 11 minutes is verified, a short rinse is not
        fed.write("cip.acid_dose", acid)
        _cip_pumps(fed, True)
        for _ in range(660 if acid else 60):
            fed.step(1.0)
        counts.append((fed.output_value("cip.verified"), fed.output_value("cip.unverified")))
        _cip_pumps(fed, False)
        fed.step(1.0)
    assert counts[0] == (0.0, 0.0)  # the wash goes on
    assert counts[3] == (3.0, 0.0) and counts[-1] == (3.0, CIP_RECORDS + 2.0)
    assert len(fed.cip.records) == CIP_RECORDS


def test_the_cip_pumps_are_a_load_on_mcc1(full: HelicsConfig) -> None:
    """The pumps draw power while they run, and stop with MCC-1: the federate follows
    that bus (it used to ask for a bus it did not subscribe to, so they never did)."""
    fed = _utilities(full)
    _event(fed, "cip-panel", circuit="fv102")
    assert "power/bus.mcc1.energized" in {s.key for s in fed.cfg.subscriptions}
    assert fed.output_value("load.cip.kw") == 0.0
    _cip_pumps(fed, True)
    fed.step(1.0)
    assert fed.output_value("load.cip.kw") == 3.0 and fed.cip.return_lpm > 0.0
    fed.apply_input("power/bus.mcc1.energized", 0.0)
    fed.step(1.0)
    assert fed.output_value("load.cip.kw") == 0.0 and fed.cip.return_lpm == 0.0


class HandWash:
    """The skid with steam and FV-102 on the panel, stepped through a wash dose by dose."""

    WHOLE: ClassVar[list[tuple[str, int]]] = [
        ("cip.caustic_dose", 400), ("", 300), ("cip.acid_dose", 300), ("", 300), ("cip.acid_dose", 300)
    ]

    def __init__(self, full: HelicsConfig, lamp: bool) -> None:
        self.fed = _utilities(full)
        self.lamp = lamp
        _event(self.fed, "cip-panel", circuit="fv102")
        self.fed.write("boiler.enable", True)  # the PLC keeps the steam up for the heater
        self.fed.write("boiler.pressure_sp_psig", 12.0)
        self.fed.write("cip.steam_valve_pct", 100.0)
        self.run(600)

    def run(self, seconds: int) -> None:
        for _ in range(seconds):
            self.fed.step(1.0)

    def wash(self, steps: list[tuple[str, int]]) -> None:
        """The doses with their seconds, then the pumps (and the PLC's lamp) off."""
        fed = self.fed
        fed.write("cip.wash_lamp", self.lamp)
        _cip_pumps(fed, True)
        for tag, seconds in steps:
            for name in ("cip.caustic_dose", "cip.acid_dose"):
                fed.write(name, name == tag)
            self.run(seconds)
        for name in ("cip.caustic_dose", "cip.acid_dose", "cip.wash_lamp"):
            fed.write(name, False)
        _cip_pumps(fed, False)
        self.run(1)


def test_cip_verification_record(full: HelicsConfig) -> None:
    """A caustic wash is verified when 160 °F caustic of 40 mS/cm was in contact with the
    vessel for 2.5 minutes and a rinsed and sanitized vessel followed; a wash that stops
    before that (even in the sanitizer) and a rinse alone are not verified."""
    w = HandWash(full, lamp=True)
    whole = w.WHOLE
    cut_off = {
        "stopped in the caustic": [(whole[0][0], 240)],
        "after the caustic": whole[:1],
        "after the acid": whole[:3],
        "in the sanitizer": [*whole[:4], ("cip.acid_dose", 200)],
        "acid not rinsed out": [*whole[:3], ("", 20), whole[4]],
        "no caustic": [("", 400), *whole[1:]],
        "a rinse": [("", 120)],
    }
    for name, steps in cut_off.items():
        w.wash(steps)
        r = w.fed.cip.records.pop()
        assert not r.verified and r.sequence, name
        assert (r.contact_s >= CIP_MIN_CONTACT_S) == (name not in ("stopped in the caustic", "a rinse")), name
    assert w.fed.output_value("cip.unverified") == len(cut_off) and w.fed.output_value("cip.verified") == 0.0
    w.wash(whole)
    (r,) = w.fed.cip.records
    assert r.chemical == "caustic" and r.verified and r.circuit == "fv102"
    assert r.max_supply_f >= CIP_MIN_CAUSTIC_F and r.max_return_ms >= CIP_MIN_RETURN_MS
    assert CIP_MIN_CONTACT_S <= r.contact_s < 400 and r.last_dose_s >= CIP_MIN_SANITIZE_S
    assert r.duration_s == r.flow_proven_s == 1600.0
    assert w.fed.truth()["cip"]["records"][-1]["verified"] is True


@pytest.mark.parametrize("lacking", ["heat", "strength"])
def test_only_hot_and_strong_caustic_counts_as_contact(full: HelicsConfig, lacking: str) -> None:
    """The time in the record was that of the pumps: ten minutes of any flow, with a minute of
    hot caustic somewhere in it, passed for ten minutes of contact."""
    w = HandWash(full, lamp=True)
    seconds = 400
    if lacking == "heat":
        w.fed.write("cip.steam_valve_pct", 0.0)
    else:
        seconds = 100  # the return is not yet at 40 mS/cm
    w.wash([("", 300), ("cip.caustic_dose", seconds), *w.WHOLE[1:]])
    (r,) = w.fed.cip.records
    assert r.contact_s < 60 and r.sanitized and not r.verified and r.flow_proven_s > 1200


@pytest.mark.parametrize("first", ["pumps", "lamp"])
def test_the_lamp_and_the_pumps_may_come_a_second_apart(full: HelicsConfig, first: str) -> None:
    """The remote I/O sends each coil by itself, and a step of the model may fall in between:
    that is still one wash, and not a second one of a second."""
    w = HandWash(full, lamp=True)
    fed = w.fed

    def lamp(on: bool) -> None:
        fed.write("cip.wash_lamp", on)

    for on in (True, False):
        if first == "lamp":
            lamp(on)
        else:
            _cip_pumps(fed, on)
        w.run(1)
        lamp(on)
        _cip_pumps(fed, on)
        w.run(600 if on else 60)
    (r,) = fed.cip.records
    assert r.sequence and r.pauses == 0 and r.duration_s == pytest.approx(601, abs=1) and fed.cip.run is None
    # pumps that somebody tried for two seconds, long before the lamp, are no part of the wash
    _cip_pumps(fed, True)
    w.run(2)
    _cip_pumps(fed, False)
    w.run(1200)
    lamp(True)
    _cip_pumps(fed, True)
    w.run(600)
    lamp(False)
    _cip_pumps(fed, False)
    w.run(1)
    tried, r = fed.cip.records[1:]
    assert (tried.sequence, tried.duration_s) == (False, 2.0)
    assert r.sequence and r.pauses == 0 and r.duration_s == 600.0
    del fed.cip.records[1:]
    # pumps that somebody keeps running after the lamp went off are another wash
    lamp(True)
    _cip_pumps(fed, True)
    w.run(60)
    lamp(False)
    w.run(60)
    assert [r.sequence for r in fed.cip.records] == [True, True]
    assert fed.cip.run is not None and not fed.cip.run.sequence


def test_a_wash_by_hand_ends_with_its_hour_or_the_next_one(full: HelicsConfig) -> None:
    """Somebody runs the pumps and valves at the remote I/O: no lamp says when the wash is
    over. A stop of the pumps does not end it, but an hour does, and so does the caustic of
    the next wash or a panel on another vessel."""
    w = HandWash(full, lamp=False)
    fed, whole = w.fed, w.WHOLE
    w.wash(whole[:1])
    w.run(600)
    w.wash(whole[1:])  # the same wash
    assert fed.cip.records == [] and fed.cip.run is not None
    w.run(int(CIP_IDLE_S) + 1)
    (r,) = fed.cip.records
    assert r.verified and not r.sequence and r.pauses == 1 and r.paused_s == pytest.approx(601, abs=2)
    assert r.duration_s == pytest.approx(1600 + 601, abs=2) and fed.cip.run is None  # not the hour after it
    w.wash(whole)
    w.wash(whole)  # its caustic is a new wash
    assert [r.verified for r in fed.cip.records] == [True, True]
    _event(fed, "cip-panel", circuit="bbt201")
    w.wash([("", 120)])
    assert [r.circuit for r in fed.cip.records] == ["fv102"] * 3
    fed.write("cip.wash_lamp", True)  # the PLC starts a wash
    w.run(1)
    assert [r.verified for r in fed.cip.records] == [True, True, True, False]
    assert fed.cip.records[-1].circuit == "bbt201" and fed.cip.records[-1].chemical == "none"


def test_fill_level_inspection_follows_hb133(full: HelicsConfig) -> None:
    """Bottles below the labeled 12 fl oz by more than the 0.5 fl oz MAV are
    rejected, the accepted lot averages at least the labeled quantity, the
    quarterly net-contents variance stays inside the TTB 0.5 % tolerance, and
    the packaged barrels follow the 27 CFR 25.158 case table."""
    fed = build(full, "packaging")
    assert isinstance(fed, PackagingFederate)
    fed.clock = fed.clock.model_copy(
        update={"start": fed.clock.start.replace(hour=5, minute=59)}
    )
    for _ in range(3 * 3600):
        fed.step(1.0)
    f = fed.fill
    filler = fed.machines["filler"]
    assert f.count > 3000
    assert f.mean_floz >= LABELED_FLOZ
    assert 0.15 < f.std_floz < 0.25
    assert f.under_mav >= 1 and f.under_mav <= filler.defective
    assert f.under_mav / (f.count + f.under_mav) < 0.01
    assert abs(f.quarter_variance_pct) <= TTB_NET_CONTENTS_TOLERANCE_PCT
    ttb = fed.ttb()
    assert ttb["bbl_bottled"] == pytest.approx(fed.cases * BBL_PER_CASE_24X12)
    assert MAV_FLOZ == 0.5 and fed.truth()["fill"]["under_mav_rejects"] == f.under_mav

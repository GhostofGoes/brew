"""Power flow (ANSI C84.1 Range A), outage ride-through, and the SV-SGT tariff (§17)."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cherrymountain_sim.federate import HelicsConfig, SimClock, build
from cherrymountain_sim.power import (
    AUTO_COMMANDS,
    RANGE_A,
    TRIP_AMPS,
    ClockRegisters,
    PowerFederate,
)
from cherrymountain_sim.tariff import Meter, Tariff, holidays

FULL: Path = (
    Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full" / "helics.json"
)


@pytest.fixture
def power() -> PowerFederate:
    """The power federate of the full variant."""
    pytest.importorskip("opendssdirect")
    fed = build(HelicsConfig.load(FULL), "power")
    assert isinstance(fed, PowerFederate)
    return fed


def test_a_load_on_a_dead_bus_draws_nothing() -> None:
    """In an outage the lighting, the air compressor, and the RO skid went on reporting
    their load: cm-viz showed 16 kW of light on a panel with no power."""
    config = HelicsConfig.load(FULL)
    for load in config.federates["power"].loads:
        name, output = load.key.split("/")
        fed = build(config, name)
        fed.apply_input(f"power/bus.{load.bus}.energized", 1.0)
        fed.step(1.0)
        fed.apply_input(f"power/bus.{load.bus}.energized", 0.0)
        fed.step(1.0)
        assert fed.output_value(output) == 0.0, f"{load.key} on {load.bus}"


SECOND_THREAD: str = """
import os, threading
from cherrymountain_sim.power import DssFlow
flow = DssFlow({"brewhouse": "mcc1"})
os.environ.update({f"CM_TEST_{n}": "x" * 50 for n in range(500)})  # glibc moves the environment
buses = dict.fromkeys(("msb", "lp1", "ep1", "mcc1"), True)
solve = lambda: print(round(flow.solve(buses, {}, {"brewhouse": 40.0}, 0.0, 0.0, False).p_kw))
thread = threading.Thread(target=solve)
thread.start()
thread.join()
"""


def test_a_second_thread_may_solve_the_circuit() -> None:
    """cm-viz's offline mode loads OpenDSS in one thread and solves in another. With no
    locale set, that ended the process with a segmentation fault: the library read the
    environment where it was at its load, and numpy's import had moved it since."""
    pytest.importorskip("opendssdirect")
    env = {k: v for k, v in os.environ.items() if k != "LANG" and not k.startswith("LC_")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    run = subprocess.run(  # noqa: S603 - fixed argv
        [sys.executable, "-c", SECOND_THREAD], env=env, capture_output=True, text=True, timeout=120, check=False
    )
    assert (run.returncode, run.stdout.strip()) == (0, "40"), run.stderr


def _load(fed: PowerFederate, fraction: float) -> None:
    for ld in fed.cfg.loads:
        fed.apply_input(ld.key, ld.rated_kw * fraction)


@pytest.mark.parametrize("fraction", [0.0, 0.5, 1.0])
def test_voltages_within_range_a(power: PowerFederate, fraction: float) -> None:
    """MSB, MCC-1, LP-1 (208 V), and EP-1 stay within ±5 % from no load to the
    336 kW nameplate (no PV, no battery)."""
    power.settings = power.settings.model_copy(update={"demand_target_kw": 1e6})
    power.grid.soc_pct = 50.0
    _load(power, fraction)
    power.auto["bess-pcs.enable"] = False
    for _ in range(3):
        power.step(1.0)
    flow = power.flow_model.solve(
        power.energized,
        {
            "utility": True,
            "main": True,
            "fdr_boiler": True,
            "fdr_pkg": True,
            "fdr_rtu": True,
            "ats_normal": True,
            "ats_emergency": False,
        },
        {ld.name: ld.rated_kw * fraction for ld in power.cfg.loads},
        0.0,
        0.0,
        False,
    )
    for bus in ("msb", "mcc1", "lp1", "ep1"):
        assert RANGE_A[0] <= flow.v_pu[bus] <= RANGE_A[1], (bus, flow.v_pu[bus])
    if fraction == 1.0:  # the figures DESIGN.md 9.6 gives
        assert flow.v_pu["msb"] == pytest.approx(0.980, abs=0.002)
        assert flow.v_pu["lp1"] == pytest.approx(0.968, abs=0.002)
    assert flow.p_kw == pytest.approx(336.0 * fraction, rel=0.03, abs=0.5)


def test_bess_shaves_the_peak(power: PowerFederate) -> None:
    """With 220 kW of load and no sun the battery holds import near 170 kW."""
    power.grid.soc_pct = 80.0
    _load(power, 220 / 336)
    for _ in range(20):
        power.step(1.0)
    assert power.grid.bess_kw == pytest.approx(50.0, abs=2.0)
    assert power.grid.p_kw == pytest.approx(170.0, abs=3.0)


def test_utility_outage_and_return(power: PowerFederate) -> None:
    """§7.3: the MSB drops, PV and BESS trip, the genset carries EP-1 within
    about 10 s, and the ATS retransfers after the stable-source timer."""
    _load(power, 0.5)
    power.apply_input("weather/ghi.wm2", 800.0)
    for _ in range(5):
        power.step(1.0)
    assert power.grid.pv_kw > 0
    power.handle_message(
        json.dumps({"event": {"type": "utility-breaker", "params": {"action": "open"}}})
    )
    power.step(1.0)
    assert (
        not power.energized["msb"] and power.grid.pv_kw == 0 and power.grid.bess_kw == 0
    )
    for _ in range(12):
        power.step(1.0)
    assert (
        power.grid.on_emergency
        and power.energized["ep1"]
        and not power.energized["boiler"]
    )
    assert power.values()["power/bus.ep1.energized"] is True
    power.handle_message(
        json.dumps(
            {"event": {"type": "utility-breaker", "params": {"action": "close"}}}
        )
    )
    for _ in range(int(power.settings.retransfer_s) - 5):
        power.step(1.0)
    assert power.grid.on_emergency  # the utility has to prove itself first
    for _ in range(10):
        power.step(1.0)
    assert not power.grid.on_emergency and power.energized["msb"]
    assert not power.grid.pv_connected  # IEEE 1547 return-to-service delay


@pytest.mark.parametrize("cause", ["outage", "exercise"])
def test_the_genset_stops_when_the_tank_is_empty(power: PowerFederate, cause: str) -> None:
    """A dry tank stops the set. In an outage EP-1 goes dark and stays dark until the
    utility returns; in an exercise the ATS puts EP-1 back on the utility."""
    _load(power, 0.5)
    power.step(1.0)
    if cause == "outage":
        power.handle_message(json.dumps({"event": {"type": "utility-breaker", "params": {"action": "open"}}}))
    else:
        power.write("gen-ats.gen_start", 1)
    for _ in range(30):
        power.step(1.0)
    assert power.grid.gen_running and power.grid.on_emergency and power.energized["ep1"]
    power.grid.fuel_pct = 0.0005
    for _ in range(60):
        power.step(1.0)
    g = power.grid
    assert g.fuel_pct == 0.0 and not g.gen_running and not g.exercising and power.gen_kw == 0.0
    assert [r.kind for r in power.gen_runs] == ["emergency" if cause == "outage" else "exercise"]
    assert power.energized["ep1"] is (cause == "exercise")
    power.write("gen-ats.gen_start", 0)
    power.handle_message(json.dumps({"event": {"type": "utility-breaker", "params": {"action": "close"}}}))
    power.step(1.0)
    power.step(1.0)
    assert power.energized["ep1"] and not g.on_emergency and not g.gen_running


def test_a_stopped_plc_leaves_the_site_on(power: PowerFederate) -> None:
    """OpenPLC writes 0 to every output when it stops or takes a program upload.
    Zero opens no breaker: the MSB and every feeder stay energized."""
    _load(power, 0.5)
    for tag in AUTO_COMMANDS:
        if "utility" not in tag:  # rtu-der writes those, not plc-power
            power.write(tag, 0)
    for _ in range(30):
        power.step(1.0)
    assert all(power.energized.values()), power.energized
    assert power.values()["power/relay-main.breaker_closed"] is True


@pytest.mark.parametrize("feeder", ["boiler", "pkg", "rtu"])
def test_a_trip_command_holds_its_feeder_open(power: PowerFederate, feeder: str) -> None:
    """1 opens one feeder and nothing else; 0 closes it again."""
    for command, closed in ((1, False), (0, True)):
        power.write(f"msb.{feeder}_trip", command)
        power.step(1.0)
        assert power.values()[f"power/msb.{feeder}_closed"] is closed
        assert power.energized[feeder] is closed
        assert all(on for bus, on in power.energized.items() if bus != feeder)


@pytest.mark.parametrize(("amps", "trips"), [(780.0, False), (850.0, True)])
def test_52m_trips_above_its_rating(power: PowerFederate, amps: float, trips: bool) -> None:
    """The breaker and the switchboard are 800 A (DESIGN.md §7.2), and the relay let
    1,000 A through them for good."""
    power.auto["bess-pcs.enable"] = False
    kw = 200.0
    for _ in range(20):  # the boiler feeder's load that draws this current
        power.apply_input(power.load_key["boiler"], kw)
        power.step(0.001)
        kw += (amps - power.grid.amps) * 0.8
    assert power.grid.amps == pytest.approx(amps, abs=1.0)
    for _ in range(9):
        power.step(1.0)
    assert not power.grid.tripped
    for _ in range(600):
        power.step(1.0)
    assert power.grid.tripped is trips


def test_the_plants_own_loads_stay_under_the_trip(power: PowerFederate) -> None:
    """Every load at its rating, no sun, and the battery charging at full power:
    DESIGN.md §7.3 says that nothing in the plant reaches 52-M's pickup."""
    _load(power, 1.0)
    power.write("bess-pcs.p_sp_kw", -100.0)
    power.grid.soc_pct = 50.0
    for _ in range(20):
        power.step(1.0)
    assert power.grid.bess_kw == pytest.approx(-100.0)
    assert power.grid.amps == pytest.approx(545.0, abs=5.0) and power.grid.amps < TRIP_AMPS


def test_an_overcurrent_trip_stands_until_the_trip_command_is_released(
    power: PowerFederate,
) -> None:
    """52-M's relay locks out: a write of 0 with nothing to release changes nothing,
    and a trip command that comes and goes resets the relay and closes 52-M."""
    power.grid.tripped = True
    power.write("relay-main.trip", 0)
    for _ in range(5):
        power.step(1.0)
    assert not power.energized["msb"]
    power.write("relay-main.trip", 1)
    power.step(1.0)
    assert not power.energized["msb"]
    power.write("relay-main.trip", 0)
    power.step(1.0)
    assert power.energized["msb"] and not power.grid.tripped


def test_tariff_numbers_from_the_design() -> None:
    """§7.4: each 50 kW of shaved peak saves about $20k/yr; summer demand is
    $37.78/kW-month; on-peak is weekdays 17:00-21:00, and from 16:00 in summer."""
    t = Tariff()
    assert 50 * t.annual_demand_rate() == pytest.approx(19796.0)
    assert t.demand_rate(7) == pytest.approx(37.78)
    wed = dt.datetime(2026, 7, 15, 18, 0)
    assert t.onpeak(wed) and t.energy_rate(wed) == pytest.approx(0.37267)
    assert not t.onpeak(wed.replace(day=18))  # Saturday
    assert t.energy_rate(dt.datetime(2026, 1, 14, 18)) == pytest.approx(0.22695)
    for day, first in (("05-13", 17), ("06-17", 16), ("09-16", 16), ("10-14", 17)):  # Wednesdays
        hours = [dt.datetime.fromisoformat(f"2026-{day}") + dt.timedelta(hours=h) for h in range(24)]
        assert [h.hour for h in hours if t.onpeak(h)] == list(range(first, 21))


def test_the_rates_follow_from_the_tariff_sheets() -> None:
    """The rates of December 2026, computed from the sheets of the utility's tariff
    (COLO. PUC No. 8 Electric; DESIGN.md 7.4 has the sheet numbers and dates): the base
    rate raised by the GRSA, plus the riders, plus what is a share of the whole bill."""
    grsa = 1.1533  # Sheet 132, from 2026-10-19
    of_the_bill = 1 + 0.0100 + 0.0100 + 0.0125  # RESA, CEPA, CEPR: Sheets 150 to 152
    # $/kW of G&T demand: PCCA, DSMCA, TCA, WMA, TEPA, GMAC (Sheets 141, 140, 142, 148, 146, 149)
    per_kw = 1.25 + 2.65 + 0.71 + 2.30 + 1.15 + 0.27
    # The same riders and the ECA (Sheet 143) for SG-TOU: a share of the base energy rate.
    per_kwh = 0.0507 + 0.1077 + 0.0286 + 0.0892 + 0.0467 + 0.0117 + 0.4627
    eeac = 0.86  # $/month, Sheet 122A
    t = Tariff()
    assert t.distribution_demand_per_kw == pytest.approx(9.36 * grsa * of_the_bill, abs=0.005)
    assert t.gt_demand_summer_per_kw == pytest.approx((15.14 * grsa + per_kw) * of_the_bill, abs=0.005)
    assert t.gt_demand_other_per_kw == pytest.approx((9.11 * grsa + per_kw) * of_the_bill, abs=0.005)
    assert t.fixed_per_month == pytest.approx((88.07 * grsa + eeac) * of_the_bill, abs=0.005)
    for rate, base in (
        (t.energy_onpeak_summer_per_kwh, 0.18504),
        (t.energy_onpeak_other_per_kwh, 0.11269),
        (t.energy_offpeak_per_kwh, 0.04787),
    ):
        assert rate == pytest.approx(base * (grsa + per_kwh) * of_the_bill, abs=1.5e-5)


def test_meter_demand_and_bill() -> None:
    """A month at a flat 200 kW: 15-minute demand 200 kW; the bill is the fixed
    charge plus TOU energy plus 200 kW x $37.78."""
    m = Meter()
    start = dt.datetime(2026, 7, 1)
    for i in range(0, 30 * 86400, 60):
        m.add(i, start + dt.timedelta(seconds=i), 200.0, 60.0)
    assert m.month_peak_kw == pytest.approx(200.0)
    assert m.month_kwh == pytest.approx(200.0 * 720)
    onpeak_hours = 5 * 22  # 22 weekdays in July 1-30, 2026, 16:00 to 21:00
    energy = 200 * (onpeak_hours * 0.37267 + (720 - onpeak_hours) * 0.09641)
    assert m.month_to_date_usd == pytest.approx(105.76 + energy + 200 * 37.78, rel=1e-6)


def test_a_month_starts_with_none_of_the_old_months_demand() -> None:
    """200 kW from 23:50 to midnight on July 31 and nothing after it: the demand
    interval that is running at midnight is July's, whole, and August has no peak."""
    m = Meter()
    start = dt.datetime(2026, 7, 31, 23, 50)
    peaks: dict[int, float] = {}
    for i in range(0, 3600, 10):
        now = start + dt.timedelta(seconds=i)
        m.add(i, now, 200.0 if now.month == 7 else 0.0, 10.0)
        peaks[now.month] = m.month_peak_kw
        if i == 700:  # two minutes into August
            assert m.last_demand_kw == pytest.approx(200.0)
    assert peaks[8] == 0.0 and m.last_demand_kw == 0.0
    assert m.run_peak_kw == pytest.approx(200.0)
    assert m.month_to_date_usd == pytest.approx(105.76)


def test_the_on_peak_window_skips_the_tariffs_holidays() -> None:
    """The eleven holidays of the utility's tariff book, checked on known dates. One
    that falls on a weekend moves nothing: Friday 2026-07-03 is a billing weekday."""
    days = sorted(holidays(2026))
    assert [d.isoformat()[5:] for d in days] == [
        "01-01", "01-19", "02-16", "05-25", "06-19", "07-04", "09-07", "10-05", "11-11", "11-26", "12-25",
    ]  # fmt: skip
    tariff = Tariff()
    assert not any(tariff.onpeak(dt.datetime(d.year, d.month, d.day, 18)) for d in days)
    assert tariff.onpeak(dt.datetime(2026, 7, 3, 18)) and tariff.onpeak(dt.datetime(2026, 11, 27, 18))


@pytest.mark.parametrize(
    ("start", "load_kw", "soc", "bess_kw"),
    [
        ("2026-07-15T18:00:00-06:00", 20.0, 90.0, 20.0),  # on-peak: no export
        ("2026-07-15T18:00:00-06:00", 150.0, 90.0, 50.0),
        ("2026-07-15T18:00:00-06:00", 150.0, 50.0, 0.0),  # the reserve
        ("2026-07-15T22:00:00-06:00", 40.0, 60.0, -30.0),  # the recharge starts at 21:00
        ("2026-07-15T01:00:00-06:00", 165.0, 60.0, -5.0),  # and stays under the cap
        ("2026-07-15T06:00:00-06:00", 40.0, 60.0, 0.0),
    ],
)
def test_the_built_in_dispatch_has_the_limits_of_plc_power(
    start: str, load_kw: float, soc: float, bess_kw: float
) -> None:
    """Before plc-power writes, the federate's own dispatch does not export in the
    on-peak window and does not lift the import past the demand target at night."""
    fed = _clocked(start)
    fed.grid.soc_pct = soc
    fed.apply_input(next(ld.key for ld in fed.cfg.loads if ld.name == "boiler"), load_kw)
    for _ in range(5):
        fed.step(1.0)
    assert fed.grid.bess_kw == pytest.approx(bess_kw, abs=0.5)


def test_an_explicit_zero_kw_utility_dispatch_holds_the_bess(power: PowerFederate) -> None:
    """A utility dispatch of 0 kW is a command, not "no command": it holds the
    BESS at 0 while the site would discharge, and the site dispatch resumes once
    the hold (utility_dispatch_hold_s) passes without another utility write.
    Before any utility write the site dispatch runs."""
    _load(power, 1.0)
    for _ in range(5):
        power.step(1.0)
    assert power.grid.bess_kw > 10.0  # peak shaving, no utility command yet
    power.write("bess-pcs.utility_p_sp_kw", 0.0)
    for _ in range(5):
        power.step(1.0)
    assert power.grid.bess_kw == 0.0
    power.settings.utility_dispatch_hold_s = 10.0
    for _ in range(15):
        power.step(1.0)
    assert power.grid.bess_kw > 10.0


@pytest.mark.parametrize("point", ["enable", "site_enable"])
def test_the_battery_runs_only_while_both_enables_are_on(
    power: PowerFederate, point: str
) -> None:
    """The utility and the site can each take the battery off line; a stopped
    plc-power writes 0 to the site's enable."""
    _load(power, 1.0)
    power.step(1.0)
    power.step(1.0)
    assert power.grid.bess_kw > 10.0
    power.write(f"bess-pcs.{point}", 0)
    power.step(1.0)
    assert power.grid.bess_kw == 0.0


@pytest.mark.parametrize(
    ("soc_pct", "command_kw", "bess_kw"),
    [(10.5, 50.0, 50.0), (10.0, 50.0, 0.0), (94.5, -50.0, -50.0), (95.0, -50.0, 0.0)],
)
def test_the_battery_stops_at_10_and_at_95_percent(
    power: PowerFederate, soc_pct: float, command_kw: float, bess_kw: float
) -> None:
    """The PCS has its own limits: a rogue dispatch cannot run the battery flat."""
    _load(power, 1.0)
    power.write("bess-pcs.p_sp_kw", command_kw)
    power.grid.soc_pct = soc_pct
    power.step(1.0)
    assert power.grid.bess_kw == bess_kw


@pytest.mark.parametrize(("site_pct", "utility_pct"), [(100.0, 30.0), (30.0, 100.0)])
def test_the_lower_pv_limit_holds(power: PowerFederate, site_pct: float, utility_pct: float) -> None:
    """plc-power and the utility each have a limit. A site limit of 100 % must not
    undo the utility's curtailment, nor the other way round."""
    power.apply_input("weather/ghi.wm2", 900.0)
    power.step(1.0)
    assert power.grid.pv_kw > 60.0
    power.write("pv-inverter.site_limit_pct", site_pct)
    power.write("pv-inverter.utility_limit_pct", utility_pct)
    power.step(1.0)
    assert power.grid.pv_kw == pytest.approx(30.0)


# -- the ATS controller clock (DESIGN.md §7.3, §9.4) --------------------------------------

MDT: dt.timezone = dt.timezone(dt.timedelta(hours=-6))
CLOCK_KEYS: tuple[str, str, str] = (
    "power/gen-ats.clock_min",
    "power/gen-ats.clock_day",
    "power/gen-ats.clock_month",
)


def _clocked(start: str, speedup: float = 1.0) -> PowerFederate:
    """A power federate whose simulation clock starts at ``start`` (ISO, with offset)."""
    cfg = HelicsConfig.load(FULL).federates["power"]
    clock = SimClock(start=dt.datetime.fromisoformat(start), speedup=speedup)
    return PowerFederate(cfg, clock)


def _registers(fed: PowerFederate) -> tuple[int, int, int]:
    """The clock registers a reader of gen-ats sees: minute, day, month."""
    values = fed.values()
    registers: list[int] = []
    for key in CLOCK_KEYS:
        # A publication is a HELICS double, so 270 reads 270.0; a register
        # holds only a whole number.
        value = values[key]
        assert isinstance(value, int | float) and float(value).is_integer(), (key, value)
        registers.append(int(value))
    minute, day, month = registers
    return minute, day, month


def test_clock_registers_at_the_default_start(power: PowerFederate) -> None:
    """The design's default clock is Wednesday 2026-07-15 04:30 local: minute 270,
    day 20649 (days since 1970-01-01), month 7, and the weekday from the day is
    Wednesday (3, with Sunday 0)."""
    assert _registers(power) == (270, 20649, 7)
    assert power.clock_registers.weekday == 3
    cfg = HelicsConfig.load(FULL).federates["power"]
    published = {p.key: p.tag for p in cfg.publications if p.key in CLOCK_KEYS}
    assert published == {
        "power/gen-ats.clock_min": "PWR.GEN.KI01.PV",
        "power/gen-ats.clock_day": "PWR.GEN.KI02.PV",
        "power/gen-ats.clock_month": "PWR.GEN.KI03.PV",
    }


@pytest.mark.parametrize(
    ("start", "seconds", "before", "after"),
    [
        # a day boundary: 23:59 on Wednesday to 00:00 on Thursday
        ("2026-07-15T23:59:00-06:00", 60, (1439, 20649, 7, 3), (0, 20650, 7, 4)),
        # a week boundary: Sunday 23:59 to Monday 00:00
        ("2026-07-19T23:59:00-06:00", 60, (1439, 20653, 7, 0), (0, 20654, 7, 1)),
        # a month boundary
        ("2026-07-31T23:59:00-06:00", 60, (1439, 20665, 7, 5), (0, 20666, 8, 6)),
        # a year boundary: the month register goes 12 -> 1 and the date keeps counting
        ("2026-12-31T23:59:00-07:00", 60, (1439, 20818, 12, 4), (0, 20819, 1, 5)),
        # a leap day, then March
        ("2028-02-28T23:59:00-07:00", 60, (1439, 21242, 2, 1), (0, 21243, 2, 2)),
        ("2028-02-29T23:59:00-07:00", 60, (1439, 21243, 2, 2), (0, 21244, 3, 3)),
    ],
)
def test_clock_registers_across_a_boundary(
    start: str,
    seconds: int,
    before: tuple[int, int, int, int],
    after: tuple[int, int, int, int],
) -> None:
    """Each boundary the schedule cares about: the minute wraps to 0, the date
    counts on, the month register changes, and the weekday follows the date."""
    fed = _clocked(start)
    assert (*_registers(fed), fed.clock_registers.weekday) == before
    for _ in range(seconds):
        fed.step(1.0)
    assert (*_registers(fed), fed.clock_registers.weekday) == after


def test_clock_registers_use_the_local_offset_of_the_start() -> None:
    """``clock.start`` carries a fixed UTC offset, so the registers are local civil
    time in that offset with no daylight-saving shift: 2026-11-02 is after the
    real Denver fall-back, and the clock still runs on the start's -06:00."""
    fed = _clocked("2026-11-01T22:00:00-06:00")
    assert _registers(fed) == (22 * 60, 20758, 11)
    for _ in range(3 * 3600):
        fed.step(1.0)
    assert _registers(fed) == (60, 20759, 11)  # 01:00, 2026-11-02, not 00:00 or 02:00


@pytest.mark.parametrize("speedup", [1.0, 10.0, 60.0, 600.0])
def test_clock_registers_under_time_compression(speedup: float) -> None:
    """``clock.speedup`` multiplies the calendar, not the physics: one federate
    second advances the registers by ``speedup`` seconds, a minute of calendar
    takes ``60 / speedup`` seconds, and the day register rolls with the minute."""
    fed = _clocked("2026-07-15T23:30:00-06:00", speedup)
    assert _registers(fed)[0] == 23 * 60 + 30
    minutes_seen: list[int] = []
    seconds = int(1800 / speedup)  # 30 simulated minutes
    for _ in range(seconds):
        fed.step(1.0)
        minutes_seen.append(_registers(fed)[0])
    assert _registers(fed) == (0, 20650, 7)
    # Monotonic until the midnight wrap on the last step, and never more than
    # ceil(speedup / 60) minutes per step (the PLC accepts up to 60 minutes
    # between two readings, so it follows a clock up to 3,600 times real time).
    before_wrap = minutes_seen[:-1]
    assert minutes_seen[-1] == 0 and before_wrap == sorted(before_wrap)
    assert max(b - a for a, b in zip(before_wrap, before_wrap[1:], strict=False)) <= -(-speedup // 60)
    assert fed.now == fed.clock.at(fed.t)


def test_clock_registers_agree_with_the_tariff_calendar() -> None:
    """The window the PLC derives from the registers (weekday 1 to 5, minute 1020 to
    1259, from 960 in months 6 to 9, not a holiday) is the window the meter bills
    (``Tariff.onpeak``), for every minute of a leap year; the registers always fit 16 bits, to the last day (2149-06-06)."""
    tariff = Tariff()
    when = dt.datetime(2028, 1, 1, tzinfo=MDT)
    for _ in range(366 * 1440):
        regs = ClockRegisters.of(when)
        first = 960 if 6 <= regs.month <= 9 else 1020
        derived = 1 <= regs.weekday <= 5 and first <= regs.minute < 1260 and not regs.holiday
        assert derived == tariff.onpeak(when), when
        assert regs.weekday == (when.weekday() + 1) % 7
        assert regs.month == when.month
        when += dt.timedelta(minutes=1)
    last = ClockRegisters.of(dt.datetime(2149, 6, 6, 23, 59, tzinfo=MDT))
    assert (last.minute, last.day) == (1439, 65535)

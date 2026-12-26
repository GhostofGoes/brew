"""plc-power's schedule: clock trust, on-peak window, demand reset, exercise, BESS.

The program (``plc/plc-power/plc-power.st``) runs here two ways. ``model`` is
``plc_power_model.PlcPowerModel``, a Python transcription that always runs.
``st`` is the program's strucpp C++ built with g++ and driven scan by scan
(``st_engine.py``), which runs only where Node, a built strucpp checkout, and
g++ exist (``plc/common/build_zip.sh`` builds the checkout); the test skips
otherwise. ``test_compiled_st_agrees_with_the_model`` ties the two together, so
the model's results hold for the program wherever the compiled run is available.
What neither proves is the OpenPLC runtime (image-table binding, the Modbus
master's polling and tearing, scan jitter); see ``sim/README.md``.
"""

from __future__ import annotations

import datetime as dt
import json
import random
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import NotRequired, Protocol, TypedDict, cast

import plc_power_model as model
import pytest
import st_engine

from cherrymountain_sim.plcloop import PlcEngine
from cherrymountain_sim.power import ClockRegisters
from cherrymountain_sim.tariff import Tariff

REPO: Path = Path(__file__).resolve().parents[2]
PROGRAM: Path = REPO / "plc" / "plc-power" / "plc-power.st"
GENERATED: Path = REPO / "topology" / "plant" / "generated"
NS: int = 1_000_000_000

# plc-power's field and memory variables the tests read.
SHED = "PWR_DMD_XS02_SHED"
ONPEAK = "PWR_DMD_XS01_ONPEAK"
EXERCISE = "PWR_DMD_XS04_EXERCISE"
CLOCK_OK = "PWR_DMD_XS05_CLKOK"
GEN_START = "PWR_GEN_HS01_CMD"
DISPATCH = "PWR_BESS_JC01_SP"
PEAK = "PWR_DMD_JY02_PV"
BESS_OFF = "PWR_DMD_XS06_BESSOFF"
BESS_ENABLE = "PWR_BESS_HS02_CMD"
RELAY_RESET = "PWR_DMD_XS07_RELAYRESET"
MAIN_TRIP = "PWR_MAIN_HS01_CMD"
#: The trip commands of the boiler, packaging, and RTU-1 feeders (1 opens, 0 no action).
FEEDER_TRIPS: tuple[str, ...] = ("PWR_MAIN_HS02_CMD", "PWR_MAIN_HS03_CMD", "PWR_MAIN_HS04_CMD")
#: Their status, beside 52-M's own in the status word of its relay.
FEEDERS: tuple[str, ...] = ("PWR_MAIN_ZS02_PV", "PWR_MAIN_ZS03_PV", "PWR_MAIN_ZS04_PV")
OUTPUTS: tuple[str, ...] = (
    "PWR_MAIN_HS01_CMD", "PWR_MAIN_HS02_CMD", "PWR_MAIN_HS03_CMD", "PWR_MAIN_HS04_CMD",
    "PWR_PV_JC01_SP", "PWR_BESS_HS02_CMD", DISPATCH, GEN_START,
    "PWR_DMD_JY01_SP", "PWR_DMD_EY01_SP", PEAK, ONPEAK, SHED, EXERCISE, CLOCK_OK,
    BESS_OFF, RELAY_RESET,
    "PWR_DMD_XS08_SERVICE", "PWR_DMD_XS09_RESERVE", "PWR_DMD_XS10_FUELLOW", "PWR_DMD_XS11_EP1DEAD",
    "PWR_DMD_XS12_OFFDESIGN",
)  # fmt: skip


class RestartablePlc(PlcEngine, Protocol):
    """Both engines can be restarted: only the ``VAR RETAIN`` values survive."""

    def restart(self) -> RestartablePlc: ...


class Rig:
    """One PLC scanned against a simulated ATS clock and a few plant inputs."""

    plc: PlcEngine
    now: dt.datetime
    t_ns: int
    clock_running: bool
    relay_read: bool
    regs: tuple[int, int, int] | None
    field: dict[str, int]

    def __init__(
        self, plc: PlcEngine, start: str, *, soc: int = 800, import_x10: int = 300
    ) -> None:
        self.plc = plc
        self.now = dt.datetime.fromisoformat(start)
        self.t_ns = 0
        self.clock_running = True
        self.relay_read = True  # the 52-M relay shows the feeders
        self.regs = None  # a raw override of (minute, day, month)
        self.field = {
            "PWR_GEN_ZS02_PV": 1,  # utility service healthy
            "PWR_MAIN_ZS01_PV": 1,  # 52-M closed
            "PWR_BESS_EY01_PV": soc,
            "PWR_MAIN_JT01_PV": import_x10,
        }
        for name, value in self.field.items():
            plc.set(name, value)

    def restart(self, down: dt.timedelta = dt.timedelta(seconds=30), **field: int) -> None:
        """Stop the PLC for ``down`` and start it: a cold start with its retained
        values, against the same field devices (``field`` adds to them)."""
        self.plc = cast("RestartablePlc", self.plc).restart()
        self.now += down
        self.t_ns += int(down.total_seconds()) * NS
        for name, value in (self.field | field).items():
            self.plc.set(name, value)

    def scan(self, seconds: float = 1.0) -> None:
        """Advance ``seconds`` (the clock too, while it runs), then scan once."""
        self.t_ns += round(seconds * NS)
        if self.clock_running:
            self.now += dt.timedelta(seconds=seconds)
        minute, day, month = self.regs or self._clock()
        self.plc.set("PWR_GEN_KI01_PV", minute)
        self.plc.set("PWR_GEN_KI02_PV", day)
        self.plc.set("PWR_GEN_KI03_PV", month)
        self.plc.set("PWR_GEN_XS01_PV", ClockRegisters.of(self.now).holiday)
        for closed, trip in zip(FEEDERS, FEEDER_TRIPS, strict=True):
            self.plc.set(closed, self.relay_read and not self.plc.get(trip))
        self.plc.scan(self.t_ns)

    def _clock(self) -> tuple[int, int, int]:
        regs = ClockRegisters.of(self.now)
        return regs.minute, regs.day, regs.month

    def run(self, seconds: float, step: float = 1.0) -> None:
        """Scan every ``step`` seconds for ``seconds``."""
        for _ in range(round(seconds / step)):
            self.scan(step)

    def run_until(self, when: str, step: float = 1.0) -> None:
        """Scan until the simulation clock reaches ``when`` (local, ISO)."""
        target = dt.datetime.fromisoformat(when)
        while self.now < target:
            self.scan(step)

    def trust(self) -> None:
        """Scan until the PLC trusts the clock (two steady minutes)."""
        for _ in range(200):
            self.scan(1.0)
            if self.plc.get(CLOCK_OK):
                return
        raise AssertionError("the clock was never trusted")

    def get(self, name: str) -> int:
        """A PLC variable."""
        return self.plc.get(name)


# -- structure: the program is wired the way the plant and the design say (always runs) ----


def _located(variant: str) -> dict[str, str]:
    """Located variable -> IEC address, from plantgen's located_vars.st."""
    text = (GENERATED / variant / "openplc" / "plc-power" / "located_vars.st").read_text(
        encoding="utf-8"
    )
    return dict(re.findall(r"^\s*(\w+) AT (%\w+(?:\.\d)?) :", text, re.MULTILINE))


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_program_checks_pass_and_every_schedule_tag_is_wired(variant: str) -> None:
    """plcbuild's checks (every RIO output and PLC-computed tag assigned, no
    alarm bit assigned) pass, and the program reads the three clock registers and
    writes the on-peak, exercise-running, and clock-trusted tags and the genset
    start. No Node needed."""
    done = subprocess.run(  # noqa: S603
        ["python3", "-I", str(REPO / "plc/common/plcbuild.py"), "plc-power",
         "--variant", variant, "--check-only"],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    located = _located(variant)
    code = re.sub(r"\(\*.*?\*\)", "", PROGRAM.read_text(encoding="utf-8"), flags=re.DOTALL)
    for tag in ("PWR_GEN_KI01_PV", "PWR_GEN_KI02_PV", "PWR_GEN_KI03_PV"):
        assert located[tag].startswith("%IW"), tag  # read-only registers
        assert re.search(rf"UINT_TO_DINT\({tag}\)", code), tag
    for tag in (ONPEAK, EXERCISE, CLOCK_OK, GEN_START, DISPATCH, PEAK):
        assert re.search(rf"^\s*{tag} :=", code, re.MULTILINE), tag
    # The clock is read from the ATS controller, never from the cellar's clock.
    assert "CEL_CLK" not in code


def test_reference_model_uses_only_located_variables() -> None:
    """Every ``PWR_*`` name in the Python model is a variable plantgen locates, so
    the model cannot drift to a name the PLC does not have."""
    names = set(re.findall(r'"(PWR_\w+)"', Path(model.__file__).read_text(encoding="utf-8")))
    assert names
    assert names <= set(_located("full")), sorted(names - set(_located("full")))


def test_clock_alarm_comes_from_alarms_json() -> None:
    """The clock alarm is a state alarm on the trusted bit at limit 0 (alarm when
    untrusted) with a 5-minute on-delay, and the outage alarm is suppressed unless
    the plant is shedding (so a weekly exercise is not an outage)."""
    for variant in ("full", "lite"):
        alarms = json.loads((GENERATED / variant / "alarms.json").read_text(encoding="utf-8"))
        by_name = {a["name"]: a for a in alarms["alarms"]}
        clk = by_name["PWR.DMD.XS05.ALM_STATE"]
        assert (clk["kind"], clk["limit"], clk["delay_s"]) == ("state", 0, 300)
        assert clk["source"] == "PWR.DMD.XS05.CLKOK" and clk["plc"] == "plc-power"
        assert by_name["PWR.GEN.ZS01.ALM_STATE"]["suppress"] == "PWR.DMD.XS02.SHED"


def test_exercise_window_ends_before_the_on_peak_window() -> None:
    """The last exercise start plus the command still ends before the earliest on-peak
    window (16:00, in summer), so the window is off-peak (the design's "fixed off-peak
    time")."""
    assert model.EX_END + model.EX_RUN_NS // (60 * NS) < model.ONPEAK_SUMMER < model.ONPEAK_START
    assert model.EX_RUN_NS >= 30 * 60 * NS  # NFPA 110: 30 minutes under load, plus warm-up
    tariff = Tariff()
    for minute in range(model.EX_START, model.EX_END + model.EX_RUN_NS // (60 * NS)):
        at = dt.datetime(2026, 7, 15, minute // 60, minute % 60)  # a Wednesday
        assert at.weekday() == 2 and not tariff.onpeak(at)


# -- the clock: trusted only while steady -------------------------------------------------


def test_cold_start_loads_the_design_defaults(make_plc: Callable[[], PlcEngine]) -> None:
    """The first scan sets the cap (the design value) and the 50 % reserve and clears the peak."""
    plc = make_plc()
    plc.scan(0)
    assert (plc.get("PWR_DMD_JY01_SP"), plc.get("PWR_DMD_EY01_SP"), plc.get(PEAK)) == (model.DEMAND_DESIGN, 50, 0)


def test_the_clock_is_trusted_after_two_steady_minutes(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The first reading is only a baseline; each later minute is a step; two steady
    steps restore trust. Until then the on-peak flag stays off, even at 18:00."""
    rig = Rig(make_plc(), "2026-07-15T18:00:20")
    second_tick = dt.datetime(2026, 7, 15, 18, 2, 0)
    while True:
        rig.scan()
        if rig.now >= second_tick:
            break
        assert not rig.get(CLOCK_OK) and not rig.get(ONPEAK), rig.now
    assert rig.get(CLOCK_OK) and rig.get(ONPEAK)


@pytest.mark.parametrize(
    ("start", "window_min"),
    [
        ("2028-02-22", [10 * 240]),  # ten weekdays of four hours, over a leap day
        ("2028-05-23", [6 * 240, 3 * 300]),  # six in May (not Memorial Day), three in June
        ("2028-09-24", [5 * 300, 4 * 240]),  # five in September, four in October (not Cabrini Day)
    ],
)
def test_the_on_peak_flag_is_the_tariffs_window(
    make_plc: Callable[[], PlcEngine], start: str, window_min: list[int]
) -> None:
    """Over two weeks that cross a month, scanned once a simulated minute, the on-peak
    flag equals ``Tariff.onpeak`` at every minute once the clock is trusted: weekdays
    17:00 up to 21:00, from 16:00 in June to September, nothing on weekends."""
    tariff = Tariff()
    rig = Rig(make_plc(), f"{start}T00:00:00")
    rig.run(180, 60)
    seen_on = 0
    for _ in range(14 * 1440):
        rig.scan(60)
        assert rig.get(CLOCK_OK)
        assert bool(rig.get(ONPEAK)) == tariff.onpeak(rig.now), rig.now
        seen_on += rig.get(ONPEAK)
    assert seen_on == sum(window_min)


def test_a_holiday_has_no_on_peak_window(make_plc: Callable[[], PlcEngine]) -> None:
    """Thanksgiving 2026: no on-peak flag and no energy shift; the Friday after it is
    an ordinary weekday."""
    for day, onpeak in (("2026-11-26", 0), ("2026-11-27", 1)):
        rig = Rig(make_plc(), f"{day}T18:00:00", import_x10=400)
        rig.trust()
        assert rig.get(ONPEAK) == onpeak and rig.get(DISPATCH) == 400 * onpeak


def test_on_peak_flag_over_a_whole_year_with_the_model() -> None:
    """The same agreement across 2027 with the Python model, holidays included, read
    every 5 minutes (both window edges are multiples of 5; the test above reads every
    minute)."""
    tariff = Tariff()
    rig = Rig(model.PlcPowerModel(), "2027-01-01T00:00:00")
    rig.run(900, 300)
    for _ in range(365 * 288):
        rig.scan(300)
        assert rig.get(CLOCK_OK)
        assert bool(rig.get(ONPEAK)) == tariff.onpeak(rig.now), rig.now


def test_a_stopped_clock_is_distrusted_and_recovers(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """A clock that stops advancing is trusted for CLK_STALE (3 minutes) and then
    not; the schedule goes to its fallback (no on-peak flag, no shift). When it
    runs again, two steady minutes restore it."""
    rig = Rig(make_plc(), "2026-07-15T17:30:00", import_x10=400)
    rig.trust()
    assert rig.get(ONPEAK) and rig.get(DISPATCH) == 400
    rig.clock_running = False
    rig.run(175)
    assert rig.get(CLOCK_OK)
    rig.run(10)
    assert not rig.get(CLOCK_OK) and not rig.get(ONPEAK) and rig.get(DISPATCH) == 0
    rig.clock_running = True
    rig.run(200)
    assert rig.get(CLOCK_OK) and rig.get(ONPEAK)


@pytest.mark.parametrize(
    "jump_minutes", [-1440, -1, 61, 120, 600], ids=["day back", "1 min back", "61 ahead", "2 h", "10 h"]
)
def test_a_jump_is_not_acted_on_and_is_rebaselined(
    make_plc: Callable[[], PlcEngine], jump_minutes: int
) -> None:
    """A reading that goes backwards or more than an hour ahead is not trusted at
    once, and after CLK_REJECT (10 s) the PLC takes the new time as its baseline and
    wants two steady minutes again. (One minute back is a clock that stepped back.)"""
    rig = Rig(make_plc(), "2026-07-15T17:30:00", import_x10=400)
    rig.trust()
    rig.now += dt.timedelta(minutes=jump_minutes)
    rig.scan()
    assert not rig.get(CLOCK_OK) and not rig.get(ONPEAK) and rig.get(DISPATCH) == 0
    rig.run(15)
    assert not rig.get(CLOCK_OK)  # re-baselined, not yet trusted
    rig.run(150)
    assert rig.get(CLOCK_OK)
    assert bool(rig.get(ONPEAK)) == Tariff().onpeak(rig.now)


def test_a_torn_read_costs_one_scan_not_two_minutes(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """If the minute register wraps to 0 a scan before the date register counts on
    (or the other way round), that one reading does not fit and is ignored; the next
    consistent reading is trusted at once."""
    rig = Rig(make_plc(), "2026-07-15T23:55:00")
    rig.trust()
    rig.run_until("2026-07-15T23:59:59")
    day = ClockRegisters.of(rig.now).day
    rig.regs = (0, day, 7)  # minute wrapped, date not yet
    rig.scan()
    assert not rig.get(CLOCK_OK)
    rig.regs = None
    rig.scan()  # the time is now 00:00:01 on the next day, consistently
    assert rig.get(CLOCK_OK)
    rig.regs = (1439, day + 1, 7)  # date counted on, minute not yet wrapped
    rig.scan()
    assert not rig.get(CLOCK_OK)
    rig.regs = None
    rig.scan()
    assert rig.get(CLOCK_OK)


@pytest.mark.parametrize(
    "regs", [(0, 0, 0), (1440, 20649, 7), (600, 20649, 0), (600, 20649, 13), (600, 0, 7)],
    ids=["unwritten", "minute 1440", "month 0", "month 13", "day 0"],
)  # fmt: skip
def test_garbage_registers_are_never_trusted(
    make_plc: Callable[[], PlcEngine], regs: tuple[int, int, int]
) -> None:
    """Registers that read zero before the federate publishes, or out of range,
    leave the clock untrusted: nothing is scheduled from them."""
    rig = Rig(make_plc(), "2026-07-15T17:30:00")
    rig.regs = regs
    rig.run(600, 10)
    assert not rig.get(CLOCK_OK) and not rig.get(ONPEAK) and not rig.get(EXERCISE)
    assert rig.get(GEN_START) == 0


def test_a_fast_clock_is_followed_up_to_an_hour_per_reading(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """Under ``clock.speedup`` the clock moves several minutes per reading. The PLC
    follows it up to CLK_MAX_STEP (60 minutes) per reading and no further."""
    for step_min, trusted in ((10, True), (60, True), (61, False)):
        rig = Rig(make_plc(), "2026-07-14T00:00:00")
        for _ in range(6):
            rig.now += dt.timedelta(minutes=step_min)
            rig.scan()
        assert bool(rig.get(CLOCK_OK)) is trusted, step_min


# -- the monthly demand reset --------------------------------------------------------------


def test_the_peak_resets_at_the_month_rollover(make_plc: Callable[[], PlcEngine]) -> None:
    """The peak follows the meter's 15-minute demand; at the billing-month rollover it
    resets once, and the meter's last interval (the old month's, still on the register)
    is ignored for one demand interval and a minute, then the peak follows the meter
    again."""
    plc = make_plc()
    rig = Rig(plc, "2026-06-30T23:30:00")
    plc.set("PWR_MAIN_JQ01_PV", 2400)  # 240 kW, an interval of June's
    rig.trust()
    assert rig.get(PEAK) == 240
    rig.run_until("2026-06-30T23:59:40", 10)
    assert rig.get(PEAK) == 240
    rig.run_until("2026-07-01T00:00:30", 10)
    assert rig.get(PEAK) == 0, "reset at the rollover"
    rig.run_until("2026-07-01T00:14:00", 10)
    assert rig.get(PEAK) == 0, "the old month's last interval is not July's"
    plc.set("PWR_MAIN_JQ01_PV", 1300)  # the first July interval: 130 kW
    rig.run_until("2026-07-01T00:15:30", 10)
    assert rig.get(PEAK) == 0, "the hold is longer than one interval: the polls are not in step"
    rig.run_until("2026-07-01T00:17:00", 10)
    assert rig.get(PEAK) == 130
    plc.set("PWR_MAIN_JQ01_PV", 900)
    rig.run(3600, 10)
    assert rig.get(PEAK) == 130, "a lower interval does not lower the peak, and no second reset"


def test_the_peak_resets_at_a_year_rollover_too(make_plc: Callable[[], PlcEngine]) -> None:
    """December to January changes the month register 12 -> 1, which is a rollover."""
    plc = make_plc()
    rig = Rig(plc, "2026-12-31T23:40:00")
    plc.set("PWR_MAIN_JQ01_PV", 1800)
    rig.trust()
    assert rig.get(PEAK) == 180
    rig.run_until("2027-01-01T00:01:00", 10)
    assert rig.get(PEAK) == 0


def test_a_compressed_clock_does_not_carry_the_old_month_over(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """``clock.speedup`` moves the calendar, not the meter: at 60 times real time the
    old month's interval stands on the register for 15 calendar hours into the new
    month. It is not taken as the new month's demand."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-31T12:00:00")
    plc.set("PWR_MAIN_JQ01_PV", 2000)

    def run(seconds: int) -> None:
        for _ in range(seconds):
            rig.now += dt.timedelta(seconds=59)  # and one more in scan()
            rig.scan(1.0)

    run(719)
    assert rig.get(PEAK) == 200 and rig.now.month == 7
    run(900)  # the meter's interval that the month ended in
    assert rig.get(PEAK) == 0 and rig.now.month == 8
    plc.set("PWR_MAIN_JQ01_PV", 300)
    run(900)
    assert rig.get(PEAK) == 30


# -- what a restart keeps (VAR RETAIN) ---------------------------------------------------


def test_the_months_peak_survives_a_restart(make_plc: Callable[[], PlcEngine]) -> None:
    """The first scan after a restart publishes the peak again, a lower demand does
    not lower it, and a higher one still raises it."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T10:00:00")
    plc.set("PWR_MAIN_JQ01_PV", 2400)
    rig.trust()
    assert rig.get(PEAK) == 240
    rig.restart(PWR_MAIN_JQ01_PV=900)
    rig.scan()
    assert rig.get(PEAK) == 240
    rig.run(300)
    assert rig.get(PEAK) == 240
    rig.plc.set("PWR_MAIN_JQ01_PV", 2600)
    rig.scan()
    assert rig.get(PEAK) == 260


def test_a_month_that_ended_while_the_plc_was_down_resets_the_peak(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The month the peak belongs to is retained too, so the first trusted reading
    after a restart in the next month is a rollover, not a first reading."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-31T23:30:00")
    plc.set("PWR_MAIN_JQ01_PV", 2400)
    rig.trust()
    rig.restart(dt.timedelta(hours=2), PWR_MAIN_JQ01_PV=500)
    rig.scan()
    assert rig.get(PEAK) == 240, "the clock is not trusted yet"
    rig.trust()
    assert rig.get(PEAK) == 0
    rig.run(17 * 60)
    assert rig.get(PEAK) == 50


def test_a_restart_just_after_the_rollover_keeps_the_hold(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The old month's last interval is still on the meter's register when a PLC
    restarts minutes after the rollover, and it is still not the new month's."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-31T23:50:00")
    plc.set("PWR_MAIN_JQ01_PV", 2400)
    rig.trust()
    rig.run_until("2026-08-01T00:05:00")
    assert rig.get(PEAK) == 0
    rig.restart(PWR_MAIN_JQ01_PV=2400)
    rig.run_until("2026-08-01T00:14:59")
    assert rig.get(PEAK) == 0
    rig.plc.set("PWR_MAIN_JQ01_PV", 600)
    rig.run(20 * 60)
    assert rig.get(PEAK) == 60


def test_a_restart_in_the_window_does_not_exercise_the_genset_twice(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The day of the last exercise is retained: a PLC that restarts at noon on
    Wednesday, after the 10:00 run, does not start the set again until next week."""
    rig = Rig(make_plc(), "2026-07-15T09:57:00")
    rig.trust()
    rig.run_until("2026-07-15T10:05:00")
    assert rig.get(GEN_START) == 1
    rig.run_until("2026-07-15T12:00:00", 5)
    rig.restart()
    starts = 0
    while rig.now < dt.datetime(2026, 7, 15, 17, 0):
        rig.scan(5)
        starts += rig.get(GEN_START)
    assert starts == 0
    rig.now = dt.datetime(2026, 7, 22, 9, 55)
    rig.run_until("2026-07-22T10:10:00", 5)
    assert rig.get(GEN_START) == 1


def test_no_reset_on_an_untrusted_clock_and_one_when_it_returns(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """A rollover is never taken from a clock the PLC does not trust: while the
    registers are garbage the peak stands, and the reset happens once the clock is
    steady again and shows the new month."""
    plc = make_plc()
    rig = Rig(plc, "2026-06-30T23:50:00")
    plc.set("PWR_MAIN_JQ01_PV", 2000)
    rig.trust()
    assert rig.get(PEAK) == 200
    rig.regs = (600, 20649, 13)  # garbage
    rig.run(120, 10)
    assert rig.get(PEAK) == 200 and not rig.get(CLOCK_OK)
    rig.regs = None
    rig.now = dt.datetime(2026, 7, 1, 6, 0)  # the real clock: July, a long jump
    rig.run(300, 10)
    assert rig.get(CLOCK_OK)
    assert rig.get(PEAK) == 0


def test_the_peak_is_not_reset_at_startup(make_plc: Callable[[], PlcEngine]) -> None:
    """The first trusted reading only records the month (the program's own startup
    already clears the peak); the meter's reading is taken at once, not held."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T10:00:00")
    plc.set("PWR_MAIN_JQ01_PV", 700)
    rig.run(300, 10)
    assert rig.get(CLOCK_OK) and rig.get(PEAK) == 70


# -- BESS dispatch ---------------------------------------------------------------------------


class DispatchState(TypedDict):
    """The state of the site that a dispatch case sets."""

    soc: int
    import_x10: int
    brewday: NotRequired[bool]
    reserve: NotRequired[int]


def _dispatch(
    make_plc: Callable[[], PlcEngine],
    when: str,
    *,
    soc: int,
    import_x10: int,
    brewday: bool = False,
    reserve: int | None = None,
    trusted: bool = True,
) -> int:
    """The BESS setpoint (kW x 10, discharge positive) at ``when`` in a given state."""
    plc = make_plc()
    start = dt.datetime.fromisoformat(when) - dt.timedelta(minutes=3)
    rig = Rig(plc, start.isoformat(), soc=soc, import_x10=import_x10)
    plc.set("PWR_DMD_XS03_BREWDAY", brewday)
    rig.scan()  # the first scan loads the defaults, so a set point goes in after it
    if reserve is not None:
        plc.set("PWR_DMD_EY01_SP", reserve)
    if trusted:
        rig.run_until(when)
        assert rig.get(CLOCK_OK)
    else:
        rig.regs = (0, 0, 0)  # an unwritten clock
        rig.run(180)
    return rig.get(DISPATCH)


WED_EVENING = "2026-07-15T18:00:00"
SAT_EVENING = "2026-07-18T18:00:00"
WED_NIGHT = "2026-07-15T23:00:00"
THU_PRE_BREW = "2026-07-16T03:00:00"


@pytest.mark.parametrize(
    ("when", "state", "expected"),
    [
        # Priority 2, the on-peak shift: 50 kW, never more than the site imports.
        (WED_EVENING, {"soc": 800, "import_x10": 900}, 500),
        ("2026-07-15T16:00:00", {"soc": 800, "import_x10": 900}, 500),  # from 16:00 in summer
        ("2026-07-15T15:59:00", {"soc": 800, "import_x10": 900}, 0),
        ("2026-10-14T17:00:00", {"soc": 800, "import_x10": 900}, 500),  # from 17:00 in winter
        ("2026-10-14T16:59:00", {"soc": 800, "import_x10": 900}, 0),
        (WED_EVENING, {"soc": 800, "import_x10": 300}, 300),
        (WED_EVENING, {"soc": 800, "import_x10": 0}, 0),
        (WED_EVENING, {"soc": 100, "import_x10": 900}, 0),  # empty
        (WED_EVENING, {"soc": 120, "import_x10": 900}, 500),
        (SAT_EVENING, {"soc": 800, "import_x10": 900}, 0),  # weekend: off-peak
        ("2026-07-15T21:00:00", {"soc": 800, "import_x10": 900}, -300),  # over: recharge
        # The brew-day reserve (50 % set point): the shift stops at it, not at 10 %.
        (WED_EVENING, {"soc": 510, "import_x10": 900, "brewday": True}, 500),
        (WED_EVENING, {"soc": 500, "import_x10": 900, "brewday": True}, 0),
        (WED_EVENING, {"soc": 300, "import_x10": 900, "brewday": False}, 500),
        (WED_EVENING, {"soc": 700, "import_x10": 900, "brewday": True, "reserve": 80}, 0),
        # Priority 1, the demand cap (180 kW less a 10 kW margin), at any hour.
        ("2026-07-15T10:00:00", {"soc": 800, "import_x10": 1900}, 200),
        ("2026-07-15T10:00:00", {"soc": 800, "import_x10": 4000}, 1000),
        ("2026-07-15T10:00:00", {"soc": 100, "import_x10": 4000}, 0),
        (WED_EVENING, {"soc": 800, "import_x10": 1800}, 500),  # shift beats a small shave
        (WED_EVENING, {"soc": 800, "import_x10": 2300}, 600),  # shave beats the shift
        # PV surplus is stored at any hour.
        ("2026-07-15T12:00:00", {"soc": 500, "import_x10": -600}, -600),
        ("2026-07-15T12:00:00", {"soc": 950, "import_x10": -600}, 0),
        # Overnight (21:00 to 05:00) grid recharge at 30 kW, never past the cap.
        (WED_NIGHT, {"soc": 500, "import_x10": 300}, -300),
        (WED_NIGHT, {"soc": 950, "import_x10": 300}, 0),
        (WED_NIGHT, {"soc": 500, "import_x10": 1650}, -50),
        (WED_NIGHT, {"soc": 500, "import_x10": 1750}, 50),  # over the cap: the shave wins
        ("2026-07-15T12:00:00", {"soc": 500, "import_x10": 300}, 0),  # not by day
        # A brew day below its reserve before 05:00 charges at full rate.
        (THU_PRE_BREW, {"soc": 300, "import_x10": 300, "brewday": True}, -1000),
        (THU_PRE_BREW, {"soc": 300, "import_x10": 300}, -300),
        (THU_PRE_BREW, {"soc": 600, "import_x10": 300, "brewday": True}, -300),
        (THU_PRE_BREW, {"soc": 300, "import_x10": 1300, "brewday": True}, -400),
        ("2026-07-16T05:00:00", {"soc": 300, "import_x10": 300, "brewday": True}, 0),
    ],
)  # fmt: skip
def test_bess_dispatch_priorities(
    make_plc: Callable[[], PlcEngine], when: str, state: DispatchState, expected: int
) -> None:
    """The dispatch in each regime of DESIGN.md 7.3 (kW x 10, discharge positive)."""
    assert _dispatch(make_plc, when, **state) == expected


@pytest.mark.parametrize(
    ("when", "state", "expected"),
    [
        # No trusted clock: no on-peak shift and no grid recharge, ...
        (WED_EVENING, {"soc": 800, "import_x10": 900}, 0),
        (WED_NIGHT, {"soc": 500, "import_x10": 300}, 0),
        (THU_PRE_BREW, {"soc": 300, "import_x10": 300, "brewday": True}, 0),
        # ... but the demand cap and the PV surplus are the clock-free priorities.
        (WED_EVENING, {"soc": 800, "import_x10": 2300}, 600),
        (WED_EVENING, {"soc": 500, "import_x10": -600}, -600),
    ],
)  # fmt: skip
def test_bess_dispatch_falls_back_without_a_clock(
    make_plc: Callable[[], PlcEngine], when: str, state: DispatchState, expected: int
) -> None:
    """The conservative fallback on an untrusted clock."""
    assert _dispatch(make_plc, when, trusted=False, **state) == expected


def test_the_demand_alarm_ends_when_the_battery_takes_the_peak(
    st_plc: st_engine.CompiledPlc,
) -> None:
    """The battery is off line for five minutes after an outage, so a boil raises the
    alarm. The default deadband (15 kW) was more than the 10 kW by which the battery
    then holds the import under the target, and the alarm stood until the boil ended."""
    rig = Rig(st_plc, "2026-07-15T10:00:00", import_x10=2000)
    rig.run(6 * 60)
    assert rig.get("PWR_MAIN_JT01_ALM_HIGH")
    held_x10 = 2000 - rig.get(DISPATCH)  # the import once the battery follows the dispatch
    assert held_x10 == 1700
    st_plc.set("PWR_MAIN_JT01_PV", held_x10)
    rig.run(10)
    assert not rig.get("PWR_MAIN_JT01_ALM_HIGH")


# -- load shed, and the weekly exercise ---------------------------------------------------------


def test_an_exercise_transfer_is_not_a_load_shed(make_plc: Callable[[], PlcEngine]) -> None:
    """The ATS on the genset with the utility healthy (the exercise, or a
    genset-exercise event) does not open the boiler, packaging, and RTU feeders;
    an outage does, and they stay open until the ATS retransfers, then reclose in
    stages a minute apart."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T08:00:00")
    rig.trust()
    plc.set("PWR_GEN_YS01_PV", 1)
    plc.set("PWR_GEN_ZS01_PV", 1)
    rig.run(120)
    assert not rig.get(SHED) and rig.get(EXERCISE)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 0, 0]
    plc.set("PWR_GEN_ZS01_PV", 0)
    plc.set("PWR_GEN_YS01_PV", 0)
    rig.run(10)
    assert not rig.get(EXERCISE) and not rig.get(SHED)
    plc.set("PWR_GEN_ZS02_PV", 0)  # a real outage
    rig.run(2)
    assert rig.get(SHED) and not rig.get(EXERCISE)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [1, 1, 1]
    plc.set("PWR_GEN_ZS01_PV", 1)  # the genset carries EP-1
    plc.set("PWR_GEN_YS01_PV", 1)
    rig.run(30)
    plc.set("PWR_GEN_ZS02_PV", 1)  # the utility is back; the ATS has not retransferred
    rig.run(200)
    assert rig.get(SHED) and not rig.get(EXERCISE)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [1, 1, 1]
    plc.set("PWR_GEN_ZS01_PV", 0)
    plc.set("PWR_GEN_YS01_PV", 0)
    rig.run(2)
    assert not rig.get(SHED)
    seen = []
    for _ in range(4):
        rig.run(61)
        seen.append([rig.get(trip) for trip in FEEDER_TRIPS])
    assert seen == [[0, 1, 1], [0, 0, 1], [0, 0, 0], [0, 0, 0]]
    assert rig.get("PWR_MAIN_HS01_CMD") == 0, "the PLC never trips 52-M itself"


def test_a_start_on_a_healthy_grid_opens_no_breaker(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The first scans run before the Modbus master has read the remote I/O, so
    every input is 0, which looks like an outage. No breaker is tripped then or when
    the healthy inputs arrive; an outage that the ATS reports at the start sheds
    after the settling time."""
    plc = make_plc()
    for t in range(4):
        plc.scan(t * NS)
        assert not plc.get(SHED) and not any(plc.get(trip) for trip in FEEDER_TRIPS)
    plc.set("PWR_GEN_ZS02_PV", 1)
    plc.set("PWR_MAIN_ZS01_PV", 1)
    for t in range(4, 200):
        plc.scan(t * NS)
        assert not plc.get(SHED) and not any(plc.get(trip) for trip in FEEDER_TRIPS)
    # All inputs at 0 for 7 s stood for the outage here. That is a remote I/O which
    # nobody has read: in an outage the ATS controller still shows its month.
    dark = make_plc()
    dark.set("PWR_GEN_KI03_PV", 7)
    dark.set("PWR_MAIN_ZS01_PV", 1)
    for t in range(7):
        dark.scan(t * NS)
    assert dark.get(SHED) and all(dark.get(trip) for trip in FEEDER_TRIPS)


@pytest.mark.parametrize("first", ["the relay", "the ATS", "both"])
def test_a_restart_of_the_field_devices_sheds_no_load(
    make_plc: Callable[[], PlcEngine], first: str
) -> None:
    """ot-sim answers 0 for every point from its start until the simulation sends the
    first values. That used to read as an outage, so each restart of the simulation
    opened the boiler, packaging, and RTU-1 feeders for up to three minutes."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()

    def relay(read: bool) -> None:
        rig.relay_read = read
        rig.plc.set("PWR_MAIN_ZS01_PV", read)

    def ats(read: bool) -> None:
        rig.regs = None if read else (0, 0, 0)
        rig.plc.set("PWR_GEN_ZS02_PV", read)

    def check(seconds: int) -> None:
        for _ in range(seconds):
            rig.scan()
            assert not rig.get(SHED) and not any(rig.get(trip) for trip in FEEDER_TRIPS)

    if first != "the ATS":
        relay(False)
        check(20 if first == "the relay" else 0)
    ats(False)
    check(20)
    relay(False)
    check(60)
    ats(True)
    check(20 if first == "the ATS" else 0)
    relay(True)
    check(200)
    rig.plc.set("PWR_GEN_ZS02_PV", 0)  # and a real outage sheds on the next scan
    rig.scan()
    assert rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.plc.set("PWR_GEN_ZS02_PV", 1)
    rig.run(300)
    assert not any(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)  # so does an open 52-M
    rig.run(60)  # with its three feeders open too, the relay's status word is 0
    assert rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)


def test_an_outage_outlives_a_restart_of_the_field_devices(make_plc: Callable[[], PlcEngine]) -> None:
    """The feeders stay open until the ATS or the relay says that the outage is over."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    rig.plc.set("PWR_GEN_ZS02_PV", 0)
    rig.run(10)
    rig.regs, rig.relay_read = (0, 0, 0), False
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.run(120)
    assert rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.regs, rig.relay_read = None, True
    rig.plc.set("PWR_GEN_ZS02_PV", 1)
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    rig.run(200)
    assert not rig.get(SHED) and not any(rig.get(trip) for trip in FEEDER_TRIPS)


def test_an_outage_with_all_four_breakers_open_is_one(make_plc: Callable[[], PlcEngine]) -> None:
    """Somebody who opens 52-M and the three feeders at once, through the relay or
    plc-power, leaves the same 0 in the relay's status word as a relay that has not been
    read. EP-1 on the genset tells the two apart, at once: the ATS has waited its 10 s.
    Without that the site was dark and the Power view said "genset exercise", with no
    load shed and no outage alarm."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    rig.relay_read = False
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.run(10)
    rig.plc.set("PWR_GEN_YS01_PV", 1)
    rig.plc.set("PWR_GEN_ZS01_PV", 1)
    for _ in range(60):
        rig.scan()
        assert rig.get(SHED) and not rig.get(EXERCISE) and all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.relay_read = True  # 52-M is closed again, and the feeders follow one by one
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    rig.run(120)
    assert rig.get(SHED)  # the ATS waits before it goes back
    rig.plc.set("PWR_GEN_ZS01_PV", 0)
    closed = [0] * 3
    for _ in range(200):
        rig.scan()
        closed = [n + (not rig.get(trip)) for n, trip in zip(closed, FEEDER_TRIPS, strict=True)]
    assert not rig.get(SHED) and closed[0] > closed[1] > closed[2] > 0


def test_a_field_restart_during_the_restoration_sheds_and_recovers(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """The price of the rule below: a relay that answers 0 for 40 s, because the simulation
    restarts, counts as an open 52-M while a feeder is still held open. All of them close
    again once it answers. With no feeder held open, the same zeros shed nothing."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    for staged in (True, False):
        if staged:
            for closed, wait in ((0, 60), (1, 100)):
                rig.plc.set("PWR_MAIN_ZS01_PV", closed)
                rig.run(wait)
            assert not all(rig.get(trip) for trip in FEEDER_TRIPS)
            assert any(rig.get(trip) for trip in FEEDER_TRIPS)
        rig.relay_read = False
        rig.regs = (0, 0, 0)
        rig.plc.set("PWR_MAIN_ZS01_PV", 0)
        rig.plc.set("PWR_GEN_ZS02_PV", 0)
        rig.run(40)
        assert bool(rig.get(SHED)) is staged
        rig.relay_read, rig.regs = True, None
        rig.plc.set("PWR_MAIN_ZS01_PV", 1)
        rig.plc.set("PWR_GEN_ZS02_PV", 1)
        rig.run(260)
        assert not rig.get(SHED) and not any(rig.get(trip) for trip in FEEDER_TRIPS)


@pytest.mark.parametrize("seconds", [5, 58, 90, 150])
def test_a_second_opening_of_the_main_breaker_sheds_again(
    make_plc: Callable[[], PlcEngine], seconds: int
) -> None:
    """52-M opens again while the feeders are still held open after the first time. With
    every breaker open the relay's status word is 0, as it is before anybody has read the
    relay. The shed comes after the 3 s that every opening has, and no feeder closes on the
    dead bus in them."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    for closed, wait in ((0, 60), (1, seconds)):
        rig.plc.set("PWR_MAIN_ZS01_PV", closed)
        rig.run(wait)
    before = [rig.get(trip) for trip in FEEDER_TRIPS]
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    for _ in range(3):
        rig.scan()
        assert [rig.get(trip) for trip in FEEDER_TRIPS] == before
    rig.scan()
    assert rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    rig.run(200)
    assert not rig.get(SHED) and not any(rig.get(trip) for trip in FEEDER_TRIPS)


# -- short openings of 52-M ----------------------------------------------------------------------


def _open_main(rig: Rig, seconds: float) -> bool:
    """Open 52-M for ``seconds``, polled four times a second, and close it again. True if
    plc-power took that for an outage: the shed bit, or a feeder that it moved."""
    shed = False
    before = [rig.get(trip) for trip in FEEDER_TRIPS]
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    for _ in range(round(seconds * 4)):
        rig.scan(0.25)
        assert not rig.get("PWR_DMD_XS08_SERVICE") and rig.get("PWR_DMD_XS11_EP1DEAD")
        assert rig.get(DISPATCH) == 0  # no order to a battery on a dead bus
        shed = shed or bool(rig.get(SHED)) or [rig.get(trip) for trip in FEEDER_TRIPS] != before
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    return shed


@pytest.mark.parametrize(("seconds", "outage"), [(0.25, False), (1, False), (2.75, False), (3.5, True), (8, True)])
def test_a_short_opening_of_the_main_breaker_is_no_outage(
    make_plc: Callable[[], PlcEngine], seconds: float, outage: bool
) -> None:
    """One opening of a second used to shed the three feeders and to close them again
    after 1, 2, and 3 minutes. The battery gets its next order as soon as the bus is back."""
    rig = Rig(make_plc(), "2026-07-15T22:00:00", import_x10=300)
    rig.trust()
    assert rig.get(DISPATCH) == -300  # the overnight recharge
    assert _open_main(rig, seconds) is outage
    rig.scan(0.25)
    assert not rig.get(SHED) and rig.get(DISPATCH) == -300
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [int(outage)] * 3
    seen = []
    for _ in range(3):
        rig.run(60.5, 0.25)
        seen.append([rig.get(trip) for trip in FEEDER_TRIPS])
    assert seen == ([[0, 1, 1], [0, 0, 1], [0, 0, 0]] if outage else [[0, 0, 0]] * 3)


def test_a_breaker_that_opens_again_and_again_sheds_the_load(make_plc: Callable[[], PlcEngine]) -> None:
    """Somebody trips 52-M for one second of every two. Each opening is short, and without
    a count every motor and the boiler would start again every two seconds. The third is an
    outage, and the load stays off for as long as it goes on and a minute more."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    shed = []
    for _ in range(60):
        shed.append(_open_main(rig, 1))
        rig.run(1, 0.25)
        assert all(rig.get(trip) == shed[-1] for trip in FEEDER_TRIPS)
    assert shed == [False] * 2 + [True] * 58
    rig.run(58, 0.25)
    assert all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.run(2, 0.25)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 1, 1]
    assert not _open_main(rig, 1) and [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 1, 1]
    rig.run(200)
    for _ in range(5):  # one a minute stays below the count
        assert not _open_main(rig, 1)
        rig.run(61, 0.25)


def test_a_short_opening_starts_the_minute_of_the_next_feeder_again(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """An opening in the middle of the restoration opens no feeder that has closed, and
    none closes during it, on a dead bus, or right after it."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    assert _open_main(rig, 10)
    rig.run(119, 0.25)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 1, 1]
    assert not _open_main(rig, 2.5)
    rig.run(59, 0.25)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 1, 1]
    rig.run(2, 0.25)
    assert [rig.get(trip) for trip in FEEDER_TRIPS] == [0, 0, 1]


def test_an_overcurrent_trip_is_an_outage_at_once(make_plc: Callable[[], PlcEngine]) -> None:
    """The relay does not close 52-M again by itself, and more than 800 A opened it: the
    load must not come back all at once with the operator's Reset."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    rig.plc.set("PWR_MAIN_YA01_PV", 1)
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.scan(0.25)
    assert rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)
    rig.plc.set(RELAY_RESET, 1)
    rig.run(3, 0.25)
    assert rig.get(MAIN_TRIP) == 1
    rig.scan(0.25)
    assert rig.get(MAIN_TRIP) == 0
    rig.plc.set("PWR_MAIN_YA01_PV", 0)
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    rig.run(59, 0.25)
    assert not rig.get(SHED) and all(rig.get(trip) for trip in FEEDER_TRIPS)


@pytest.mark.parametrize("still_open", [True, False])
def test_a_restart_of_the_plc_in_the_middle_of_an_opening(
    make_plc: Callable[[], RestartablePlc], still_open: bool
) -> None:
    """A restart takes longer than a short opening, so one that is still there is an
    outage at once. If 52-M is closed again, the restart sheds nothing."""
    rig = Rig(make_plc(), "2026-07-15T08:00:00")
    rig.trust()
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.run(1, 0.25)
    rig.restart(dt.timedelta(seconds=8), **{feeder: 1 for feeder in FEEDERS}, PWR_MAIN_ZS01_PV=not still_open)
    for _ in range(40):
        rig.scan(0.25)
        assert bool(rig.get(SHED)) is still_open
        assert all(bool(rig.get(trip)) is still_open for trip in FEEDER_TRIPS)


@pytest.mark.parametrize(("seconds", "stops"), [(2, False), (4, True)])
def test_a_short_opening_does_not_end_the_weekly_exercise(
    make_plc: Callable[[], PlcEngine], seconds: float, stops: bool
) -> None:
    rig = Rig(make_plc(), "2026-07-15T09:57:00")
    rig.trust()
    rig.run_until("2026-07-15T10:05:00")
    _ats_on(rig.plc, True)
    rig.scan()
    assert rig.get(GEN_START) == 1
    rig.plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.run(seconds, 0.25)
    rig.plc.set("PWR_MAIN_ZS01_PV", 1)
    rig.run(5, 0.25)
    assert bool(rig.get(GEN_START)) is bool(rig.get(EXERCISE)) is (not stops)


# -- the operator's controls on the Power view ------------------------------------------------


def test_the_operator_holds_the_battery_off(
    make_plc: Callable[[], RestartablePlc],
) -> None:
    """Off takes the site's enable away at once and it stays away, over a restart
    of the PLC too; On gives it back."""
    rig = Rig(make_plc(), "2026-07-15T18:00:00")
    rig.run(5)
    assert rig.get(BESS_ENABLE) == 1
    rig.plc.set(BESS_OFF, 1)
    rig.scan()
    assert rig.get(BESS_ENABLE) == 0
    rig.restart()
    for _ in range(30):
        rig.scan()
        assert rig.get(BESS_ENABLE) == 0 and rig.get(BESS_OFF) == 1
    rig.plc.set(BESS_OFF, 0)
    rig.scan()
    assert rig.get(BESS_ENABLE) == 1


def test_the_relay_reset_is_one_pulse_and_only_on_a_tripped_relay(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """On a healthy service the request is dropped and 52-M gets no trip command.
    On a tripped relay it gives one trip pulse (the relay resets when the pulse
    ends) and clears itself; a relay that does not reset gets no second pulse."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T18:00:00")
    rig.run(10)
    plc.set(RELAY_RESET, 1)
    for _ in range(10):
        rig.scan()
        assert rig.get(MAIN_TRIP) == 0 and rig.get(RELAY_RESET) == 0
    plc.set("PWR_MAIN_YA01_PV", 1)
    plc.set("PWR_MAIN_ZS01_PV", 0)
    rig.run(60)
    assert rig.get(MAIN_TRIP) == 0, "the PLC does not reset the relay by itself"
    plc.set(RELAY_RESET, 1)
    pulse = []
    for _ in range(60):
        rig.scan()
        pulse.append(rig.get(MAIN_TRIP))
    assert pulse[:3] == [1, 1, 1] and pulse[3:] == [0] * 57
    assert rig.get(RELAY_RESET) == 0


def _ats_on(plc: PlcEngine, on: bool) -> None:
    """Put the ATS on the genset (with the utility healthy) or back on the utility."""
    plc.set("PWR_GEN_YS01_PV", on)
    plc.set("PWR_GEN_ZS01_PV", on)


def test_the_weekly_exercise_runs_once_in_its_window(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """Wednesday at 10:00 the PLC commands the genset for 32 minutes (30 under load
    plus the warm-up), then not again that day, and again the next Wednesday; never
    on another weekday and not before 10:00."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-13T09:00:00")  # a Monday
    rig.trust()
    starts: list[dt.datetime] = []
    ends: list[dt.datetime] = []
    last = 0
    for _ in range(15 * 24 * 60):  # to the Tuesday after next
        rig.scan(60)
        cmd = rig.get(GEN_START)
        _ats_on(plc, bool(cmd))
        if cmd and not last:
            starts.append(rig.now)
        if last and not cmd:
            ends.append(rig.now)
        last = cmd
    assert [s.isoformat(sep=" ") for s in starts] == ["2026-07-15 10:00:00", "2026-07-22 10:00:00"]
    assert [(e - s).total_seconds() / 60 for s, e in zip(starts, ends, strict=True)] == [32.0, 32.0]


@pytest.mark.parametrize(
    ("name", "block", "unblock"),
    [
        ("utility lost", ("PWR_GEN_ZS02_PV", 0), ("PWR_GEN_ZS02_PV", 1)),
        ("52-M open", ("PWR_MAIN_ZS01_PV", 0), ("PWR_MAIN_ZS01_PV", 1)),
        ("ATS on the genset", ("PWR_GEN_ZS01_PV", 1), ("PWR_GEN_ZS01_PV", 0)),
        ("genset running", ("PWR_GEN_YS01_PV", 1), ("PWR_GEN_YS01_PV", 0)),
    ],
)  # fmt: skip
def test_the_exercise_does_not_start_in_a_blocked_plant(
    make_plc: Callable[[], PlcEngine],
    name: str,
    block: tuple[str, int],
    unblock: tuple[str, int],
) -> None:
    """During an outage or load shed (utility lost, 52-M open), with the ATS on the
    genset, or with the set already running, the exercise does not start inside its
    window; once the plant allows it (feeders restored after an outage), it starts."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T09:55:00")
    rig.trust()
    plc.set(*block)
    rig.run_until("2026-07-15T10:20:00", 5)
    assert rig.get(GEN_START) == 0, name
    plc.set(*unblock)
    rig.run(300, 5)  # three feeder stages of a minute each after an outage
    assert rig.get(GEN_START) == 1, name


@pytest.mark.parametrize(("restored", "runs"), [("14:58:00", 1), ("15:00:00", 0)])
def test_the_exercise_starts_before_three_or_not_that_day(
    make_plc: Callable[[], PlcEngine], restored: str, runs: int
) -> None:
    """A set that is at rest again by 14:58 is still exercised, and is done before the
    summer window opens at 16:00. From 15:00 on the exercise waits for the next week."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T14:50:00")
    plc.set("PWR_GEN_YS01_PV", 1)
    rig.trust()
    rig.run_until(f"2026-07-15T{restored}", 5)
    assert rig.get(GEN_START) == 0
    plc.set("PWR_GEN_YS01_PV", 0)
    rig.run(60, 5)
    assert rig.get(GEN_START) == runs
    rig.run_until("2026-07-15T16:00:00", 5)
    assert rig.get(GEN_START) == 0


def test_the_exercise_does_not_start_on_an_untrusted_clock(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """With garbage on the clock registers inside the window nothing starts; once the
    clock is steady and still inside the window, it does."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T09:55:00")
    rig.trust()
    rig.regs = (0, 0, 0)
    rig.run_until("2026-07-15T10:20:00", 5)
    assert rig.get(GEN_START) == 0
    rig.regs = None
    rig.run(200, 5)
    assert rig.get(CLOCK_OK) and rig.get(GEN_START) == 1


def test_the_exercise_waits_for_the_feeders_to_reclose(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """A utility loss just before the window: the exercise does not start when the
    window opens or when the utility returns, but after the three feeder stages (a
    minute apart) have restored the load."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T09:50:00")
    rig.trust()
    rig.run_until("2026-07-15T09:58:00")
    plc.set("PWR_GEN_ZS02_PV", 0)  # an outage; the ATS retransfers the moment it ends
    rig.run_until("2026-07-15T09:59:00")
    plc.set("PWR_GEN_ZS02_PV", 1)
    rig.run_until("2026-07-15T10:01:30")
    assert rig.get(GEN_START) == 0 and rig.get("PWR_MAIN_HS04_CMD") == 1
    rig.run_until("2026-07-15T10:02:30")
    assert rig.get("PWR_MAIN_HS04_CMD") == 0 and rig.get(GEN_START) == 1


def test_the_exercise_stops_for_an_outage_and_does_not_resume(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """A utility loss during the exercise drops the start command at once (the ATS
    starts the set itself), and the PLC does not exercise again that day."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T09:57:00")
    rig.trust()
    rig.run_until("2026-07-15T10:05:00")
    assert rig.get(GEN_START) == 1
    plc.set("PWR_GEN_ZS02_PV", 0)
    rig.scan()
    assert rig.get(GEN_START) == 0 and rig.get(SHED)
    plc.set("PWR_GEN_ZS02_PV", 1)
    rig.run_until("2026-07-15T11:30:00", 5)
    assert rig.get(GEN_START) == 0


def test_a_running_exercise_finishes_on_its_own_timer_without_a_clock(
    make_plc: Callable[[], PlcEngine],
) -> None:
    """If the clock fails during the exercise, the command still ends on the 32-minute
    timer (the run is bounded and does not depend on the clock), and no new one starts."""
    plc = make_plc()
    rig = Rig(plc, "2026-07-15T09:57:00")
    rig.trust()
    rig.run_until("2026-07-15T10:10:00")
    assert rig.get(GEN_START) == 1
    rig.regs = (0, 0, 0)
    rig.run(10 * 60)
    assert rig.get(GEN_START) == 1
    rig.run(25 * 60)
    assert rig.get(GEN_START) == 0


# -- the alarms, from the generated logic (compiled ST only) -------------------------------------


def test_clock_alarm_rises_and_clears(st_plc: st_engine.CompiledPlc) -> None:
    """A stopped clock raises the clock alarm through the generated CmAlarm logic
    (3 minutes stale plus its 5-minute on-delay), and a steady clock clears it."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    rig.trust()
    assert not rig.get("PWR_DMD_XS05_ALM_STATE")
    rig.clock_running = False
    rig.run(7 * 60)
    assert not rig.get("PWR_DMD_XS05_ALM_STATE")
    rig.run(2 * 60)
    assert rig.get("PWR_DMD_XS05_ALM_STATE")
    rig.clock_running = True
    rig.run(240)
    assert rig.get(CLOCK_OK) and not rig.get("PWR_DMD_XS05_ALM_STATE")


def test_clock_alarm_does_not_fire_at_a_normal_start(st_plc: st_engine.CompiledPlc) -> None:
    """A PLC that boots beside a healthy clock is trusted in two minutes, well inside
    the alarm's 5-minute on-delay, so a normal start raises nothing."""
    rig = Rig(st_plc, "2026-07-15T08:00:07")
    for _ in range(10 * 60):
        rig.scan()
        assert not rig.get("PWR_DMD_XS05_ALM_STATE")
    assert rig.get(CLOCK_OK)


#: The demand alarm (the import over the target of the moment), and the one that says
#: that the target is not the design value.
OVER_TARGET = "PWR_MAIN_JT01_ALM_HIGH"
OFF_DESIGN = "PWR_DMD_XS12_ALM_STATE"
TARGET = "PWR_DMD_JY01_SP"
DESIGN: int = model.DEMAND_DESIGN


def _alarms(rig: Rig, seconds: int, *, target_kw: int | None = None, import_kw: int | None = None) -> list[tuple[int, int]]:
    """The demand alarm and the target's alarm after each of ``seconds``, from a change
    of the target and of the import on."""
    if target_kw is not None:
        rig.plc.set(TARGET, target_kw)
    if import_kw is not None:
        rig.plc.set("PWR_MAIN_JT01_PV", import_kw * 10)
    seen: list[tuple[int, int]] = []
    for _ in range(seconds):
        rig.run(1, 0.5)  # an alarm without a delay comes on the second scan
        seen.append((rig.get(OVER_TARGET), rig.get(OFF_DESIGN)))
    return seen


def test_the_demand_alarm_follows_the_operators_target(st_plc: st_engine.CompiledPlc) -> None:
    """Its limit was the design value, 180 kW. With a target of 220 kW it stood through a
    peak that the battery held at 210 kW, as told; with one of 150 kW, an empty battery,
    and 175 kW it said nothing. The target's own alarm tells of both changes."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=50)
    rig.trust()
    assert set(_alarms(rig, 600, import_kw=DESIGN - 10)) == {(0, 0)}
    assert set(_alarms(rig, 1800, target_kw=DESIGN + 40, import_kw=DESIGN + 30)) == {(0, 1)}
    assert set(_alarms(rig, 300, target_kw=DESIGN - 30, import_kw=DESIGN - 5)) == {(0, 1)}  # its 5 minutes
    assert rig.get(DISPATCH) == 0  # an empty battery
    assert set(_alarms(rig, 600)) == {(1, 1)}
    back = _alarms(rig, 600, target_kw=DESIGN, import_kw=DESIGN - 10)
    assert back[299] == (1, 0) and back[-1] == (0, 0)


@pytest.mark.parametrize(
    ("soc", "off"), [(50, 0), (800, 1), (800, 0)], ids=["empty", "held off", "over 100 kW"]
)
def test_a_battery_that_does_not_hold_the_target_raises_the_demand_alarm(
    st_plc: st_engine.CompiledPlc, soc: int, off: int
) -> None:
    """The alarm looks at the import alone, so it sounds whatever the reason."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=soc)
    rig.scan()
    st_plc.set(BESS_OFF, off)
    seen = _alarms(rig, 310, target_kw=150, import_kw=300)
    assert seen[290][0] == 0 and seen[-1][0] == 1


def test_a_rogue_target_raises_its_alarm_at_once(st_plc: st_engine.CompiledPlc) -> None:
    """600 kW takes the battery off the peak, and 300 kW is within that target: only the
    target's alarm tells. A restart of the PLC brings the design value back, and with it
    the demand alarm."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=50)
    assert set(_alarms(rig, 60)) == {(0, 0)}  # the first scans
    assert set(_alarms(rig, 1200, target_kw=600, import_kw=300)) == {(0, 1)}
    rig.restart(PWR_MAIN_JT01_PV=3000)
    seen = _alarms(rig, 310)
    assert rig.get(TARGET) == DESIGN
    assert seen[290] == (0, 0) and seen[-1] == (1, 0)


@pytest.mark.parametrize(("high_s", "low_s"), [(1, 1), (1, 59), (59, 1), (290, 10), (240, 60)])
def test_a_target_written_up_and_down_hides_neither_alarm(
    st_plc: st_engine.CompiledPlc, high_s: int, low_s: int
) -> None:
    """An attacker writes 600 kW and the design value in turn, faster than the demand
    alarm's 5 minutes, while an empty battery leaves the import above the design value. Each change
    would start both alarms' delays again. The target's alarm stands from the first
    write on, and the demand alarm comes when the import is over the design value for
    the first time after its 5 minutes, and stays."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=50)
    seen = _alarms(rig, 60, import_kw=DESIGN + 10)
    for _ in range(1800 // (high_s + low_s)):
        seen += _alarms(rig, high_s, target_kw=600)
        seen += _alarms(rig, low_s, target_kw=DESIGN)
    assert all(off_design for _, off_design in seen[60:])
    first = next(i for i, (over, _) in enumerate(seen) if over)
    assert 295 <= first <= 305 + high_s
    assert all(over for over, _ in seen[first:])


def test_a_target_changed_in_an_excess_never_brings_a_false_demand_alarm(
    st_plc: st_engine.CompiledPlc,
) -> None:
    """The operator raises the target over an import that has been above it for 3
    minutes: no alarm comes for the old target. He lowers it under the import, and the
    battery brings the import down in seconds: no alarm comes either. An alarm that
    stands ends when the higher target has stood for 5 minutes."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    assert not any(over for over, _ in _alarms(rig, 180, import_kw=DESIGN + 20))
    assert not any(over for over, _ in _alarms(rig, 1200, target_kw=DESIGN + 40))
    assert not any(over for over, _ in _alarms(rig, 5, import_kw=DESIGN + 30))
    assert not any(over for over, _ in _alarms(rig, 3, target_kw=DESIGN))
    assert not any(over for over, _ in _alarms(rig, 1200, import_kw=DESIGN - 10))
    assert _alarms(rig, 310, import_kw=DESIGN + 20)[-1] == (1, 0)
    ends = _alarms(rig, 310, target_kw=DESIGN + 40)
    assert ends[290] == (1, 1) and ends[-1] == (0, 1)


def test_a_short_excess_after_a_raised_target_is_no_demand_alarm(st_plc: st_engine.CompiledPlc) -> None:
    """The target is raised two minutes into an excess, and the battery holds the new
    one. A load that starts takes the import over it for 3 seconds, until the battery
    follows: the 5 minutes over the old target do not bring the alarm, also when the
    operator changes the target once more. An excess of 5 minutes over the higher
    target does, on time."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    seen = _alarms(rig, 120, import_kw=DESIGN + 20)
    seen += _alarms(rig, 150, target_kw=DESIGN + 40, import_kw=DESIGN + 30)
    seen += _alarms(rig, 60, target_kw=DESIGN + 50, import_kw=DESIGN + 40)
    for _ in range(8):
        seen += _alarms(rig, 3, import_kw=DESIGN + 60)
        seen += _alarms(rig, 57, import_kw=DESIGN + 40)
    assert not any(over for over, _ in seen)
    assert not any(over for over, _ in _alarms(rig, 60, target_kw=DESIGN, import_kw=DESIGN - 10))
    seen = _alarms(rig, 60, import_kw=DESIGN + 60) + _alarms(rig, 250, target_kw=DESIGN + 20)
    assert not seen[295][0] and seen[-1][0]


def test_a_raised_target_ends_the_demand_alarm_of_an_import_within_it(st_plc: st_engine.CompiledPlc) -> None:
    """The operator raises the target 3 kW over the import. The deadband holds an alarm
    when the import falls, and not when the target that it is judged by goes over it."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=50)
    assert _alarms(rig, 310, import_kw=DESIGN + 20)[-1] == (1, 0)
    assert set(_alarms(rig, 60, import_kw=DESIGN - 4)) == {(1, 0)}
    assert _alarms(rig, 5, import_kw=DESIGN - 5)[-1] == (0, 0)
    assert _alarms(rig, 310, import_kw=DESIGN + 20)[-1] == (1, 0)
    ends = _alarms(rig, 310, target_kw=DESIGN + 23)
    assert ends[290] == (1, 1) and ends[-1] == (0, 1)
    assert not any(over for over, _ in _alarms(rig, 900))


@pytest.mark.parametrize("high_s", [50, 20])
def test_a_target_that_goes_up_and_down_over_the_old_one_ends_no_demand_alarm(
    st_plc: st_engine.CompiledPlc, high_s: int
) -> None:
    """The alarm stands. An attacker writes 600 kW and a target in turn that is over the
    old one and under the import: the lower of the two is what counts."""
    rig = Rig(st_plc, "2026-07-15T08:00:00", soc=50)
    assert _alarms(rig, 310, import_kw=DESIGN + 50)[-1] == (1, 0)
    for _ in range(20):
        assert all(over for over, _ in _alarms(rig, high_s, target_kw=600))
        assert all(over for over, _ in _alarms(rig, 60 - high_s, target_kw=DESIGN + 20))


def test_the_demand_alarm_waits_for_the_relay_and_ends_in_an_outage(
    st_plc: st_engine.CompiledPlc,
) -> None:
    """The relay's import is 0 until the first poll and in an outage. After one the
    battery stays off line for 5 minutes, and the feeders come back in stages."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    assert set(_alarms(rig, 600, import_kw=0)) == {(0, 0)}
    assert _alarms(rig, 310, import_kw=DESIGN + 20)[-1] == (1, 0)
    st_plc.set("PWR_GEN_ZS02_PV", 0)
    assert _alarms(rig, 60, import_kw=0)[-1] == (0, 0)
    st_plc.set("PWR_GEN_ZS02_PV", 1)
    assert set(_alarms(rig, 240, import_kw=DESIGN + 20)) == {(0, 0)}  # the battery is not back yet
    assert set(_alarms(rig, 600, import_kw=DESIGN - 10)) == {(0, 0)}  # it holds the target again


def test_the_design_value_is_one_number() -> None:
    """The program starts with the constant that its bit compares with, and the power
    federate dispatches at the same target while no PLC does."""
    code = re.sub(r"\(\*.*?\*\)", "", PROGRAM.read_text(encoding="utf-8"), flags=re.DOTALL)
    assert re.findall(r"DEMAND_DESIGN : UINT := (\d+);", code) == [str(DESIGN)]
    assert "PWR_DMD_JY01_SP := DEMAND_DESIGN;" in code
    config = json.loads((GENERATED / "full" / "helics.json").read_text(encoding="utf-8"))
    assert _values_of(config, "demand_target_kw") == [DESIGN]


def _values_of(node: object, key: str) -> list[object]:
    """Every value of ``key`` in a JSON document."""
    if isinstance(node, dict):
        return [v for k, v in node.items() if k == key] + [f for v in node.values() for f in _values_of(v, key)]
    return [f for v in node for f in _values_of(v, key)] if isinstance(node, list) else []


def test_outage_alarm_is_for_outages_not_exercises(st_plc: st_engine.CompiledPlc) -> None:
    """The ATS on the genset raises the utility-outage alarm during an outage, and not
    during an exercise (the ATS on the genset with the utility healthy)."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    rig.trust()
    _ats_on(st_plc, True)
    rig.run(30)
    assert not rig.get("PWR_GEN_ZS01_ALM_STATE")  # an exercise
    _ats_on(st_plc, False)
    st_plc.set("PWR_GEN_ZS02_PV", 0)
    rig.run(10)
    _ats_on(st_plc, True)
    rig.run(10)
    assert rig.get("PWR_GEN_ZS01_ALM_STATE")  # an outage


def test_the_low_voltage_alarm_is_for_a_sag_not_an_outage(
    st_plc: st_engine.CompiledPlc,
) -> None:
    """440 V with the service live raises the low-voltage alarm after its minute. A
    lost utility, or an open 52-M, reads 0 V and has its own alarms, not this one."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    st_plc.set("PWR_MAIN_ET01_PV", 4800)
    rig.run(120)
    assert not rig.get("PWR_MAIN_ET01_ALM_LOW")
    st_plc.set("PWR_MAIN_ET01_PV", 4400)
    rig.run(70)
    assert rig.get("PWR_MAIN_ET01_ALM_LOW")
    st_plc.set("PWR_MAIN_ET01_PV", 4800)
    rig.run(10)
    assert not rig.get("PWR_MAIN_ET01_ALM_LOW")
    for dead in ("PWR_GEN_ZS02_PV", "PWR_MAIN_ZS01_PV"):
        st_plc.set(dead, 0)
        st_plc.set("PWR_MAIN_ET01_PV", 0)
        for _ in range(300):
            rig.scan()
            assert not rig.get("PWR_MAIN_ET01_ALM_LOW"), dead
        st_plc.set(dead, 1)
        st_plc.set("PWR_MAIN_ET01_PV", 4800)
        rig.run(10)


@pytest.mark.parametrize(("brewday", "soc", "alarm"), [(1, 400, True), (1, 600, False), (0, 100, False)])
def test_the_low_charge_alarm_is_for_a_reserve_that_is_due(
    st_plc: st_engine.CompiledPlc, brewday: int, soc: int, alarm: bool
) -> None:
    """The battery is meant to run down in the evening, so a low charge is an alarm
    only when the reserve is due: a brew day, from 03:00 to its start at 05:00."""
    rig = Rig(st_plc, "2026-07-14T16:00:00", soc=soc)
    st_plc.set("PWR_DMD_XS03_BREWDAY", brewday)
    hours: set[int] = set()
    while rig.now < dt.datetime(2026, 7, 15, 9, 0):
        rig.scan(30)
        if rig.get("PWR_BESS_EY01_ALM_LOW"):
            hours.add(rig.now.hour)
    assert hours == ({3, 4} if alarm else set())


def test_low_fuel_raises_an_alarm(st_plc: st_engine.CompiledPlc) -> None:
    """Under 25 % for a minute; the start of the program does not count."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    st_plc.set("PWR_GEN_LT01_PV", 250)
    rig.run(120)
    assert not rig.get("PWR_DMD_XS10_ALM_STATE")
    st_plc.set("PWR_GEN_LT01_PV", 249)
    rig.run(70)
    assert rig.get("PWR_DMD_XS10_ALM_STATE")


@pytest.mark.parametrize("opened", ["PWR_GEN_ZS02_PV", "PWR_MAIN_ZS01_PV"])
def test_ep1_without_power_raises_an_alarm(st_plc: st_engine.CompiledPlc, opened: str) -> None:
    """A genset that did not start, or ran dry, left EP-1 dark with nothing but the
    low-fuel alarm, or with an alarm that says that EP-1 runs on the genset."""
    alarm = "PWR_DMD_XS11_ALM_STATE"
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    for _ in range(120):
        rig.scan()
        assert not rig.get(alarm)  # a start of the PLC
    _ats_on(st_plc, True)
    rig.run(60)
    assert not rig.get(alarm)  # an exercise
    _ats_on(st_plc, False)
    st_plc.set(opened, 0)
    rig.run(10)
    _ats_on(st_plc, True)
    rig.run(600)
    assert not rig.get(alarm)  # an outage: EP-1 was dark for the 10 s of the transfer
    st_plc.set("PWR_GEN_YS01_PV", 0)  # out of fuel; the ATS stays where it is
    rig.run(25)
    assert not rig.get(alarm)
    rig.run(10)
    assert rig.get(alarm) and rig.get("PWR_GEN_ZS01_ALM_STATE")
    st_plc.set(opened, 1)
    _ats_on(st_plc, False)
    rig.run(240)  # the feeders are closed again
    assert not rig.get(alarm)
    st_plc.set(opened, 0)  # the next outage, and the set does not start
    rig.run(25)
    assert not rig.get(alarm)
    rig.run(10)
    assert rig.get(alarm) and not rig.get("PWR_GEN_ZS01_ALM_STATE")


def test_unread_inputs_do_not_say_that_ep1_is_dead(st_plc: st_engine.CompiledPlc) -> None:
    """Every input is 0 until the first poll, which looks like a dead EP-1."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    rig.regs = (0, 0, 0)
    for name in rig.field:
        st_plc.set(name, 0)
    for _ in range(60):
        rig.scan()
        assert not rig.get("PWR_DMD_XS11_EP1DEAD")


def test_a_restart_of_the_ats_controller_does_not_say_that_ep1_is_dead(st_plc: st_engine.CompiledPlc) -> None:
    """It answers 0 for every point until the simulation writes it again: in an
    outage, too, that is no word about the genset."""
    rig = Rig(st_plc, "2026-07-15T08:00:00")
    rig.run(20)
    st_plc.set("PWR_GEN_ZS02_PV", 0)
    _ats_on(st_plc, True)
    rig.run(60)
    rig.regs = (0, 0, 0)
    _ats_on(st_plc, False)
    rig.run(120)
    assert not rig.get("PWR_DMD_XS11_EP1DEAD") and not rig.get("PWR_DMD_XS11_ALM_STATE")


# -- the program against its model --------------------------------------------------------------


def test_compiled_st_agrees_with_the_model(st_plc: st_engine.CompiledPlc) -> None:
    """Both run 40,000 scans of the same random plant: a clock that runs, freezes,
    jumps, tears, or reads garbage; the utility and the ATS (a small model of
    each); load, battery, meter, and operator inputs; and field devices that
    restart and read 0. Every output agrees on every scan, and the run covers a
    month rollover, a Wednesday exercise, the on-peak window, outages, and every
    clock fault."""
    rng = random.Random(2026)
    operator = random.Random(52)
    devices = random.Random(20)
    unread = {"PWR_MAIN_": 0, "PWR_GEN_": 0}  # the scans that a restarted device has left
    ref = model.PlcPowerModel()
    now = dt.datetime(2026, 6, 29, 20, 0)
    t_ns = 0
    clock_mode, mode_left = "run", 0
    state: dict[str, int] = {
        "PWR_GEN_ZS02_PV": 1, "PWR_MAIN_ZS01_PV": 1, "PWR_GEN_ZS01_PV": 0, "PWR_GEN_YS01_PV": 0,
        "PWR_BESS_EY01_PV": 700, "PWR_MAIN_JT01_PV": 300, "PWR_BESS_JT01_PV": 0,
        "PWR_MAIN_JQ01_PV": 300, "PWR_DMD_XS03_BREWDAY": 0, "PWR_GEN_LT01_PV": 850,
        "PWR_GEN_XS01_PV": 0,
    }  # fmt: skip
    seen: dict[str, set[int]] = {name: set() for name in OUTPUTS}
    ats_start = ats_end = -1.0
    for i in range(40_000):
        step = rng.choice([1, 1, 1, 1, 2, 10, 30, 59, 61])
        t_ns += step * NS
        if clock_mode == "run":
            now += dt.timedelta(seconds=step)
        mode_left -= 1
        if mode_left <= 0:
            clock_mode = rng.choices(
                ["run", "freeze", "back", "ahead", "tear", "garbage"], [30, 1, 1, 1, 1, 1]
            )[0]
            mode_left = rng.randint(1, 300) if clock_mode != "run" else rng.randint(200, 4000)
            if clock_mode in ("back", "ahead"):
                now += dt.timedelta(minutes=rng.choice([-1440, -90, -5, 61, 200]))
                clock_mode = "run"
        regs = ClockRegisters.of(now)
        reading = [regs.minute, regs.day, regs.month]
        if clock_mode == "tear":
            reading[rng.choice([0, 1])] += rng.choice([-1, 1]) * rng.choice([1, 1439, 1])
        elif clock_mode == "garbage":
            reading = [rng.choice([0, 1440, 65535]), rng.choice([0, 20649]), rng.choice([0, 13, 7])]
        # Plant inputs: slow random walks and rare events, and a small ATS.
        # Outages are rare and short: lost at 0.04 % a scan, back at 1 %.
        if rng.random() < (0.0004 if state["PWR_GEN_ZS02_PV"] else 0.01):
            state["PWR_GEN_ZS02_PV"] ^= 1
        if rng.random() < (0.0002 if state["PWR_MAIN_ZS01_PV"] else 0.01):
            state["PWR_MAIN_ZS01_PV"] ^= 1
        if rng.random() < 0.002:
            state["PWR_DMD_XS03_BREWDAY"] ^= 1
        state["PWR_BESS_EY01_PV"] = min(max(state["PWR_BESS_EY01_PV"] + rng.randint(-40, 40), 50), 990)
        state["PWR_MAIN_JT01_PV"] = rng.choice([-800, 0, 300, 900, 2300, 2600, 3500])
        state["PWR_BESS_JT01_PV"] = rng.choice([-300, 0, 500])
        if rng.random() < 0.1:
            state["PWR_MAIN_JQ01_PV"] = rng.randint(0, 3200)
        if rng.random() < 0.0002:
            ref.set("PWR_DMD_JY01_SP", rng.choice([10, 150, 250, 700]))
            st_plc.set("PWR_DMD_JY01_SP", ref.get("PWR_DMD_JY01_SP"))
            ref.set("PWR_DMD_EY01_SP", rng.choice([0, 50, 80, 200]))
            st_plc.set("PWR_DMD_EY01_SP", ref.get("PWR_DMD_EY01_SP"))
        if operator.random() < 0.001:
            ref.set(BESS_OFF, 1 - ref.get(BESS_OFF))
            st_plc.set(BESS_OFF, ref.get(BESS_OFF))
        if operator.random() < 0.002:
            state["PWR_GEN_XS01_PV"] ^= 1
        if operator.random() < 0.001:
            state["PWR_GEN_LT01_PV"] = operator.choice([0, 249, 250, 850])
        # The relay trips now and then; the operator presses Reset at any time.
        state["PWR_MAIN_YA01_PV"] = int(operator.random() < 0.9 and not state["PWR_MAIN_ZS01_PV"])
        if operator.random() < 0.01:
            ref.set(RELAY_RESET, 1)
            st_plc.set(RELAY_RESET, 1)
        outage = not state["PWR_GEN_ZS02_PV"] or not state["PWR_MAIN_ZS01_PV"]
        want_set = outage or bool(st_plc.get(GEN_START))
        if want_set and ats_start < 0:
            ats_start, ats_end = t_ns / NS, -1.0
        if not want_set and ats_start >= 0 and ats_end < 0:
            ats_end = t_ns / NS
        if ats_end >= 0 and t_ns / NS - ats_end > 120:
            ats_start = -1.0
        state["PWR_GEN_YS01_PV"] = int(ats_start >= 0 and state["PWR_GEN_LT01_PV"] > 0)
        state["PWR_GEN_ZS01_PV"] = int(ats_start >= 0 and t_ns / NS - ats_start >= 9)
        for n in range(3):
            state[f"PWR_GEN_KI0{n + 1}_PV"] = reading[n] & 0xFFFF
        for closed, trip in zip(FEEDERS, FEEDER_TRIPS, strict=True):
            state[closed] = 1 - st_plc.get(trip)
        for device, left in unread.items():
            unread[device] = max(left - 1, 0)
            if devices.random() < 0.0005:
                unread[device] = devices.randint(1, 60)
        for engine in (ref, st_plc):
            for name, value in state.items():
                engine.set(name, 0 if any(n and name.startswith(d) for d, n in unread.items()) else value)
            engine.scan(t_ns)
        for name in OUTPUTS:
            got, want = st_plc.get(name), ref.get(name)
            assert got == want, (i, now, name, got, want)
            seen[name].add(got)
    # The run exercised what it claims to.
    assert seen[ONPEAK] == {0, 1} and seen[SHED] == {0, 1} and seen[EXERCISE] == {0, 1}
    assert seen[CLOCK_OK] == {0, 1} and seen[GEN_START] == {0, 1}
    assert seen[MAIN_TRIP] == {0, 1} and seen[BESS_ENABLE] == {0, 1}
    assert seen["PWR_DMD_XS09_RESERVE"] == {0, 1} and seen["PWR_DMD_XS10_FUELLOW"] == {0, 1}
    assert seen["PWR_DMD_XS11_EP1DEAD"] == {0, 1} and seen["PWR_DMD_XS12_OFFDESIGN"] == {0, 1}
    assert min(seen[DISPATCH]) < 0 < max(seen[DISPATCH])
    assert 0 in seen[PEAK] and max(seen[PEAK]) > 100

"""A brew day through the real control path, offline (DESIGN.md 12.1, 12.2, 15.6).

The ``start-batch`` event reaches the brewhouse federate; with a PLC driving, it
presses the brewhouse panel's request counter; the plc-brewhouse program (its ST,
compiled by strucpp and g++) carries the counter to the FUXA batch engine (the script of the
generated project, run under Node) over the OPC UA values; the engine accepts it,
sequences the ten ISA-88 phases through the PLC's command registers, and the PLC's
outputs drive the federate. plc-cellar's program runs too: the engine selects the
fermenter there, and it opens that vessel's knockout inlet. No autopilot runs. This is
the Phase 3 exit criterion, "a full brew-day batch runs unattended", as far as it can be
shown without VMs.
"""

from __future__ import annotations

import importlib.util
import logging
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import st_engine
from brewhouse_sil import ROOT, SELECTOR, ControlPath, skip_reason, variable

from cherrymountain_sim.federate import CellarFederate, HelicsConfig

WHY: str | None = skip_reason()
pytestmark = pytest.mark.skipif(WHY is not None, reason=WHY or "")

#: ISA-88 phase numbers of one brew as the engine runs them: MASH_STEP twice (the
#: recipe's saccharification rest and mash-out).
WHOLE_BREW: list[int] = [1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10]
COMPLETE: int = 3


@pytest.fixture(scope="module")
def plc_template(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    """plc-brewhouse's ST, compiled once; each test cold-starts its own PLC."""
    return st_engine.CompiledPlc.build("plc-brewhouse", "full", tmp_path_factory.mktemp("plc-brewhouse"))


@pytest.fixture(scope="module")
def cellar_template(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    """plc-cellar's ST, compiled once: the knockout inlets are its."""
    return st_engine.CompiledPlc.build("plc-cellar", "full", tmp_path_factory.mktemp("plc-cellar"))


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The scada-fuxa project as the builder makes it now."""
    spec = importlib.util.spec_from_file_location("cm_fuxa_build_project", ROOT / "topology" / "fuxa" / "build_project.py")
    assert spec is not None and spec.loader is not None
    builder = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)
    path = tmp_path_factory.mktemp("fuxa") / "scada-full.json"
    path.write_text(builder.render(builder.build_project("full", "scada-fuxa")), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def full() -> HelicsConfig:
    cfg = HelicsConfig.load(ROOT / "topology" / "plant" / "generated" / "full" / "helics.json")
    brewhouse = cfg.federates["brewhouse"].model_copy(deep=True)
    brewhouse.sim = {**brewhouse.sim, "auto_start": None}  # the test, not the 05:00 schedule, asks
    return cfg.model_copy(update={"federates": {**cfg.federates, "brewhouse": brewhouse}})


@pytest.fixture()
def path(
    full: HelicsConfig,
    plc_template: st_engine.CompiledPlc,
    cellar_template: st_engine.CompiledPlc,
    project: Path,
) -> Iterator[ControlPath]:
    cp = ControlPath(full, plc_template.fresh(), cellar_template.fresh(), project)
    try:
        yield cp
    finally:
        cp.close()


def test_a_start_batch_event_brews_a_double_brew_day_through_the_plc_and_the_engine(
    path: ControlPath,
) -> None:
    """What the baseline-brew-day run posts: ``start-batch`` with its default of two
    brews. Two brews, sequenced one after the other by the engine, into one fermenter."""
    cp = path
    cp.run(40)                                    # the PLC writes, the engine initialises
    assert not cp.bh.autopilot, "a PLC is driving"
    assert cp.tag("BATCH.STATE") == 0
    cp.event("start-batch", recipe="fire-of-the-phenix", batch_id="T-0001")  # brews: 2
    assert cp.bh.pilot.queue == 0 and cp.bh.panel_pending == 2

    cellar = cp.lf.feds["cellar"]
    assert isinstance(cellar, CellarFederate)
    fv = cellar.cellar.fermenters["FV101"]
    seen: list[int] = []        # the phase of each Start the PLC took (state left Idle)
    published: list[float] = [0.0]  # the phases the federate published, in order
    first_wort: dict[str, float] = {}
    kettle_plato: list[float] = []  # the strength of the wort while it is knocked out
    state = 0
    mash_alarm_s = 0
    mashed_in_f: list[float] = []  # the mash's temperature as each mash-in completes
    lauter_from_l: list[float] = []  # what the kettle holds as each lauter starts
    boiled_plato: list[float] = []  # the wort's gravity as each boil completes
    sparge: list[int] = [0]  # the sparge valve in the lauters, in order
    rake: list[int] = [0]  # and the rake
    rake_in = 30.0  # the lowest that it came
    ran_over_l = -1.0  # hot liquor and wort to the drain, up to the end of the first brew
    for _ in range(14 * 3600):
        mash_alarm_s += int(cp.plc.get("BH_MLT_TT01_ALM_DEVIATION"))
        phase = float(cp.lf.values["brewhouse/batch.phase"])
        if phase != published[-1]:
            published.append(phase)
        now = int(cp.plc.get("BH_BATCH_XS01_STATE"))
        if state == 0 and now in (1, 5):
            seen.append(int(cp.plc.get("ACTIVE")))
        if state == 1 and now == 5 and int(cp.plc.get("ACTIVE")) == 3:
            mashed_in_f.append(cp.bh.proc.mlt.temp_c * 1.8 + 32.0)
        if state == 0 and now == 1 and int(cp.plc.get("ACTIVE")) == 6:
            lauter_from_l.append(cp.bh.proc.kettle.liters)
        if state == 1 and now == 5 and int(cp.plc.get("ACTIVE")) == 7:
            boiled_plato.append(cp.bh.proc.kettle.plato)
        state = now
        if cp.bh.proc.wort_lpm > 0:
            kettle_plato.append(cp.bh.proc.kettle.plato)
        if int(cp.plc.get("ACTIVE")) == 6:
            for seen_so_far, tag in ((sparge, "BH_MLT_FV02_OUT"), (rake, "BH_MLT_HS01_CMD")):
                if int(cp.plc.get(tag)) != seen_so_far[-1]:
                    seen_so_far.append(int(cp.plc.get(tag)))
            rake_in = min(rake_in, cp.bh.proc.rake_in)
        if cp.bh.proc.brews_completed == 1 and not first_wort:
            first_wort = {"liters": fv.liquid_l, "plato": fv.gravity_plato, "t": cp.t}
            ran_over_l = cp.bh.proc.overflow_l
        if cp.tag("BATCH.STATE") == COMPLETE and cp.bh.proc.brews_completed == 2:
            break
        cp.second()
    else:
        pytest.fail(f"no brew day after 14 h: {cp.tag('BATCH.STATUS')}; phases {seen}")

    # the ten phases of each brew, in order, with MASH_STEP once per recipe step
    assert seen == WHOLE_BREW + WHOLE_BREW
    # the federate publishes the phase that the plant is in, for the ground truth, though no
    # autopilot runs one (it said 0, idle, all day). The second brew finds the HLT hot.
    one_brew = [float(n) for n in range(1, 10)]
    assert published[:11] == [0.0, *one_brew, 0.0]
    assert [n for n in published[11:] if n != 2.0] == [1.0, *one_brew[2:], 0.0]
    # the request was accepted (both brews) and the plant knows
    assert cp.bh.panel_requests == 2 and cp.bh.panel_accepted == 2 and cp.bh.panel_pending == 0
    assert cp.tag("BATCH.NUMBER") == 2 and cp.tag("BATCH.COMPLETED") == 2
    # and saw both brews start at the mill, so a withdrawal now takes no brew of anybody else
    assert cp.bh.waiting == []
    assert cp.tag("BATCH.ID") == "FOP-0002"
    # no autopilot drove any of it
    assert not cp.bh.autopilot and cp.bh.pilot.phase == 0 and cp.bh.pilot.queue == 0
    # the first brew really brewed: the grain was milled to the recipe (about 16 degP,
    # not the 5 a short mill gives), and the wort reached the fermenter the engine reserved
    assert cp.tag("BATCH.FV") == 1 and cp.tag("BATCH.FV_BREWS") == 2
    assert fv.filled and first_wort["liters"] > 1500.0
    assert 12.0 < first_wort["plato"] < 20.0
    assert first_wort["plato"] == pytest.approx(kettle_plato[0], abs=0.1), "at the kettle's strength"
    # both boils end at the recipe's original gravity (they were 1.3 degP short), and the
    # vorlauf left the kettle empty
    og = cp.bh.recipe.og_plato
    assert boiled_plato == pytest.approx([og, og], abs=0.5)
    assert lauter_from_l == [0.0, 0.0]
    # the lauter does not cycle its valve and motor: the sparge switched 1,500 times a day
    # and the rake started every few seconds, too briefly to come down to the bed
    assert 0 < sparge.count(600) <= 20
    assert 0 < rake.count(1) <= 10 and rake_in < 10.0
    # the hot liquor tank had room for the warm water of the first knockout: 440 L ran over
    assert 0.0 <= ran_over_l < 100.0
    # the second brew topped the same fermenter up: two 15 bbl brews less the trub fill a
    # 30 bbl FV to about 97 %. The kettle was filled to 85 %, and two brews overfilled it.
    assert fv.liquid_l == pytest.approx(2 * cp.bh.recipe.batch_l, rel=0.04)
    assert fv.liquid_l < fv.cfg.volume_l
    # none of it to the drain: the pump stops before the inlet shuts, twice
    assert cellar.cellar.knockout_lost_l == 0.0  # type: ignore[attr-defined]
    # and the first was still wort then, 6 h on: it waited for the second in real time
    both = (kettle_plato[0] + kettle_plato[-1]) / 2
    assert fv.gravity_plato == pytest.approx(both, abs=0.5)
    # the crew's tasks happened (the control system leaves them to people): hops went
    # in, the spent grain and the trub are out, so the second brew started clean
    assert cp.max_ibu > 40.0, "the boil and whirlpool hops went in"
    assert cp.bh.proc.grain_kg == 0.0 and cp.bh.proc.mlt.liters == 0.0 and cp.bh.proc.kettle.liters == 0.0
    assert cp.bh.proc.silo_kg < 18000.0 - 2 * 480.0, "the silo gave up two grain bills"
    # Both mashes land on the recipe's 152 degF, a little under it (the jacket can
    # warm a mash and cannot cool one), so the mash deviation alarm never comes up.
    # The second used to land 2.5 degF over and stand in alarm for 48 minutes.
    assert len(mashed_in_f) == 2
    assert all(151.0 <= f <= 152.3 for f in mashed_in_f), mashed_in_f
    assert mash_alarm_s == 0
    # every alarm of the engine is clear, and the PLC is back to Idle
    assert [cp.tag(f"BATCH.ALM_{k}") for k in ("TIMEOUT", "PLC", "REFUSED", "NOFV", "ENGINE")] == [0] * 5
    assert int(cp.plc.get("BH_BATCH_XS01_STATE")) == 0
    # a double-brew day takes about 11.5 h (DESIGN.md 9.4): the engine runs the brews one
    # after the other, the second brew's mash-in about 5.5 h after the first's
    assert 10 * 3600 < cp.t < 13 * 3600


def test_a_request_made_while_fuxa_is_down_waits_at_the_panel(
    path: ControlPath, caplog: pytest.LogCaptureFixture
) -> None:
    """PLC present, FUXA down: the event is counted at the panel and warned about,
    not lost; the engine takes it when it is back."""
    cp = path
    cp.run(40)
    cp.engine_up = False
    caplog.set_level(logging.WARNING, logger="cherrymountain_sim.brewhouse")
    cp.event("start-batch", brews=2)
    cp.run(10 * 60)
    assert cp.bh.panel_pending == 2 and cp.bh.panel_requests == 2
    assert int(cp.plc.get("BH_BATCH_XI02_REQUESTS")) == 2, "the PLC sees the counter"
    assert [r for r in caplog.records if "not accepted" in r.getMessage()], "and it is not silent"
    assert int(cp.plc.get("ACTIVE")) == 0 and not cp.bh.on("mill.run"), "nothing brews"
    cp.engine_up = True
    cp.until(lambda: cp.bh.panel_pending == 0 and cp.bh.on("mill.run"), 300, "the engine to take it and mill")
    assert cp.tag("BATCH.QUEUE") == 1 and cp.tag("BATCH.NUMBER") == 1
    assert int(cp.plc.get("BH_BATCH_XC02_ACCEPTED")) == 2
    assert int(cp.plc.get("BH_BATCH_XI03_ACCEPTED")) == 2


@pytest.mark.parametrize(("until", "brews"), [("requested", 0), ("milled", 1)])
def test_a_canceled_brew_day_leaves_no_brew_that_starts_later(path: ControlPath, until: str, brews: int) -> None:
    """The cleanup of ``baseline-brew-day``: the brew that runs goes on, and no other starts."""
    cp = path
    cp.run(40)
    cp.event("start-batch", batch_id="run")
    if until == "milled":
        cp.until(lambda: int(cp.plc.get("ACTIVE")) == 2, 30 * 60, "the end of the milling")
        assert cp.tag("BATCH.QUEUE") == 1
    cp.event("withdraw-batch", batch_id="run")
    cp.run(5 * 60)
    assert cp.tag("BATCH.QUEUE") == 0 and cp.tag("BATCH.NUMBER") == brews
    assert int(cp.plc.get("BH_BATCH_XS01_STATE")) == brews, "0 is Idle, 1 is Running"
    assert cp.bh.panel_pending == 0
    assert [cp.tag(f"BATCH.ALM_{k}") for k in ("TIMEOUT", "PLC", "REFUSED", "NOFV", "ENGINE")] == [0] * 5


def test_an_outage_in_the_milling_costs_time_and_no_grain(path: ControlPath) -> None:
    """The SCORCH run ``utility-outage`` (ten minutes) while the first brew mills."""
    cp = path
    cp.run(40)
    cp.event("start-batch")
    cp.until(lambda: cp.bh.proc.mill_hz > 1.0, 120, "the mill to turn")
    started = cp.t
    cp.run(5 * 60)
    cp.lf.values["power/bus.mcc1.energized"] = 0.0
    cp.run(10 * 60)
    assert cp.bh.proc.mill_hz == 0.0
    cp.lf.values["power/bus.mcc1.energized"] = 1.0
    cp.until(lambda: int(cp.plc.get("ACTIVE")) == 2, 20 * 60, "the end of the milling")
    assert cp.bh.proc.grist_kg == pytest.approx(cp.bh.recipe.grain_kg, rel=0.02)
    assert cp.t - started == pytest.approx(10 * 60 + 2 * cp.bh.recipe.grain_kg, abs=60)


def test_the_brew_day_schedule_starts_the_engine_without_an_event(
    full: HelicsConfig,
    plc_template: st_engine.CompiledPlc,
    cellar_template: st_engine.CompiledPlc,
    project: Path,
) -> None:
    """05:00 on a brew day presses the panel; the engine starts the brew on its own."""
    cfg = full.model_copy(deep=True)
    cfg.federates["brewhouse"].sim["auto_start"] = "05:00"
    cp = ControlPath(cfg, plc_template.fresh(), cellar_template.fresh(), project)
    try:
        cp.run(31 * 60)                            # the clock starts at 04:30
        assert cp.bh.now.hour == 5 and not cp.bh.autopilot
        assert cp.bh.panel_requests == 2
        cp.until(lambda: cp.bh.on("mill.run"), 300, "the first mill run")
        assert cp.tag("BATCH.STATE") == 1 and cp.tag("BATCH.QUEUE") == 1
    finally:
        cp.close()


def test_a_knockout_whose_inlet_is_shut_waits_in_the_kettle_and_goes_on(path: ControlPath) -> None:
    """The wort goes only where plc-cellar has an inlet open. Three times in one knockout it
    has none: that PLC restarts, stops for a while, and finds the CIP line on the vessel."""
    cp = path
    cp.run(40)
    cp.event("start-batch", brews=1)
    cellar = cp.lf.feds["cellar"]
    fv = cellar.cellar.fermenters["FV101"]  # type: ignore[attr-defined]
    cp.until(lambda: cp.bh.proc.wort_lpm > 0.0, 8 * 3600, "the knockout")
    assert int(cp.cellar_plc.get(variable(SELECTOR))) == 1
    assert int(cp.plc.get("BH_WORT_XA01_ALM_STATE")) == 0

    def waits(seconds: int) -> None:
        """The wort stays in the kettle, and none of it is lost, for this long."""
        cp.run(5)
        held = cp.bh.proc.kettle.liters
        assert cp.bh.proc.wort_lpm == 0.0 and held > 500.0
        cp.run(seconds)
        assert cp.bh.proc.kettle.liters == pytest.approx(held, abs=1.0)
        assert int(cp.plc.get("ACTIVE")) == 9 and cp.tag("BATCH.STATE") == 1

    def goes_on() -> None:
        cp.until(lambda: cp.bh.proc.wort_lpm > 0.0, 60, "the wort to move again")
        cp.run(4 * 60)
        assert int(cp.plc.get("BH_WORT_XA01_ALM_STATE")) == 0

    cp.run(4 * 60)
    # a restart: no selection is retained, and the engine gives it again
    cp.stop_cellar_plc()
    waits(10)
    cp.start_cellar_plc()
    assert int(cp.cellar_plc.get(variable(SELECTOR))) == 0
    goes_on()
    # a stop: the pump that moves nothing is alarmed at the brewhouse
    cp.stop_cellar_plc()
    waits(90)
    assert int(cp.plc.get("BH_WORT_XA01_ALM_STATE")) == 1
    cp.start_cellar_plc()
    goes_on()
    # the CIP line on the vessel: the alarm at plc-cellar and the engine say why
    cp.lf.values["utilities/cippanel.route_fv101"] = 1.0
    waits(90)
    assert int(cp.cellar_plc.get("CEL_KO_XA01_ALM_STATE")) == 1
    assert int(cp.cellar_plc.get("CEL_KO_KS01_WHY")) == 4
    assert int(cp.plc.get("BH_WORT_XA01_ALM_STATE")) == 1
    assert "inlet" in cp.tag("BATCH.STATUS")
    cp.lf.values["utilities/cippanel.route_fv101"] = 0.0
    goes_on()
    assert int(cp.cellar_plc.get("CEL_KO_XA01_ALM_STATE")) == 0
    # and the brew ends as any other: all of the wort is in the one fermenter
    cp.until(lambda: cp.tag("BATCH.STATE") == COMPLETE, 2 * 3600, "the end of the brew")
    assert fv.liquid_l == pytest.approx(cp.bh.recipe.batch_l, rel=0.05)
    cp.run(5)
    assert int(cp.cellar_plc.get(variable(SELECTOR))) == 0
    assert not any(cp.cellar_plc.get(f"CEL_KO_ZSO0{n}_PV") for n in range(1, 5))

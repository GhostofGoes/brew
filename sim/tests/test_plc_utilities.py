"""plc-utilities' CIP sequence and CO2 shutoff latch, in the program itself.

The full and lite plants' program (``plc/plc-utilities/plc-utilities.st``) is
compiled by strucpp and g++ (``st_engine.py``) and scanned here with its inputs
set by hand, and, for whole washes, in control of the utilities federate. The
tests skip where the toolchain is not installed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import st_engine

from cherrymountain_sim.federate import HelicsConfig
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.plcloop import PlcLink
from cherrymountain_sim.utilities import (
    BOILER_MAWP_PSIG,
    CIP_IDLE_S,
    CIP_MIN_CAUSTIC_F,
    CIP_MIN_CONTACT_S,
    CIP_MIN_SANITIZE_S,
    CIP_ROOM_C,
    CIP_ROUTES,
    CipRecord,
    UtilitiesFederate,
)

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full"

SCAN_NS: int = 100_000_000  # the task interval: 100 ms
START, HOLD, ABORT, RESUME = 1, 2, 3, 0
STEP_S: int = 300  # each wash step (CIP_STEP_TIME)
PROVE_S: int = 30  # the return flow switch must make within this (CIP_FLOW_PROVE)
DONE: int = 7


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> st_engine.CompiledPlc:
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    return st_engine.CompiledPlc.build("plc-utilities", "full", tmp_path_factory.mktemp("plc-utilities"))


class Bench:
    """A cold-started plc-utilities whose inputs the test sets."""

    def __init__(self, template: st_engine.CompiledPlc) -> None:
        self.plc = template.fresh()
        self.ns = 0
        self.pump_stops = 0
        self.scan(3)

    def scan(self, scans: int = 1, **inputs: int) -> None:
        for name, value in inputs.items():
            self.plc.set(name, value)
        for _ in range(scans):
            before = self.plc.get("UTL_CIP_HS02_CMD")
            self.plc.scan(self.ns)
            self.ns += SCAN_NS
            if before and not self.plc.get("UTL_CIP_HS02_CMD"):
                self.pump_stops += 1

    def seconds(self, s: float, **inputs: int) -> None:
        self.scan(round(s * 10), **inputs)

    def line_up(self, circuit: int = 2, flow: bool = True) -> None:
        """Swing the panel onto a circuit (2 is FV-101), with the cellar's permits,
        and say whether the return flow switch makes while the pumps run."""
        self.scan(
            2,
            UTL_CIP_XC01_CIRCUIT=circuit,
            **{f"UTL_CIP_ZS0{circuit}_PV": 1},
            UTL_CIP_XS04_PV=1,  # the cellar permits CIP
            **{f"UTL_CIP_XS{circuit + 3:02d}_PV": 1},  # the vessel is empty and not in entry
            UTL_CIP_FS01_PV=int(flow),
        )

    def command(self, value: int) -> None:
        self.scan(2, UTL_CIP_XC01_CMD=value)

    @property
    def step(self) -> int:
        return self.plc.get("UTL_CIP_XS01_STEP")

    @property
    def pumps(self) -> tuple[int, int]:
        return self.plc.get("UTL_CIP_HS01_CMD"), self.plc.get("UTL_CIP_HS02_CMD")

    @property
    def flow_lost(self) -> tuple[int, int]:
        """The held state (no return flow, or the route lost) and its alarm bit."""
        return self.plc.get("UTL_CIP_XA01_PV"), self.plc.get("UTL_CIP_XA01_ALM_STATE")


def test_a_wash_with_return_flow_runs_its_six_steps(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.line_up()
    assert b.plc.get("UTL_CIP_XS02_ROUTE_OK") == 1
    b.command(START)
    assert b.step == 1 and b.pumps == (1, 1)
    seen: dict[int, set[tuple[int, int]]] = {}  # the caustic valve, and the acid and sanitizer valve
    lamp: dict[int, set[int]] = {}
    for _ in range(6 * STEP_S + 20):
        seen.setdefault(b.step, set()).add((b.plc.get("UTL_CIP_XV01_CMD"), b.plc.get("UTL_CIP_XV02_CMD")))
        lamp.setdefault(b.step, set()).add(b.plc.get("UTL_CIP_YL01_CMD"))
        b.seconds(1)
    assert list(seen) == [1, 2, 3, 4, 5, 6, DONE]
    assert lamp == {n: {int(n < DONE)} for n in lamp}
    # caustic, then acid, then sanitizer, with water alone before, between, and after them
    assert seen == {n: {(int(n == 2), int(n in (4, 6)))} for n in seen}
    assert b.pumps == (0, 0) and b.pump_stops == 1 and b.flow_lost == (0, 0)


def test_a_wash_with_no_return_flow_is_held_and_stays_held(template: st_engine.CompiledPlc) -> None:
    """The hold used to release itself: it stopped the return pump, which made its
    own condition false, so the pumps started again every 30 s for good, the step
    never advanced, and nothing alarmed."""
    b = Bench(template)
    b.line_up(flow=False)
    b.command(START)
    b.seconds(PROVE_S - 2)
    assert b.pumps == (1, 1) and b.flow_lost == (0, 0)  # the switch still has time to make
    b.seconds(4)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1)
    b.seconds(2 * STEP_S)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1) and b.step == 1
    assert b.pump_stops == 1
    assert b.plc.get("UTL_CIP_YL01_CMD") == 1  # a held wash is still a wash
    # the flow switch making now changes nothing: the pumps are off
    b.seconds(60, UTL_CIP_FS01_PV=1)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1)


def test_hold_and_resume_try_a_held_wash_again(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.line_up(flow=False)
    b.command(START)
    b.seconds(PROVE_S + 5)
    assert b.flow_lost == (1, 1)
    b.command(HOLD)  # the operator has seen it and found the closed valve
    assert b.flow_lost == (0, 0) and b.pumps == (0, 0)
    b.plc.set("UTL_CIP_FS01_PV", 1)
    b.command(RESUME)
    assert b.pumps == (1, 1)
    b.seconds(STEP_S + 5)
    assert b.step == 2 and b.flow_lost == (0, 0)
    # and a resume that still has no flow is held again
    b.command(HOLD)
    b.plc.set("UTL_CIP_FS01_PV", 0)
    b.command(RESUME)
    b.seconds(PROVE_S + 5)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1) and b.step == 2


def test_an_abort_ends_a_held_wash(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.line_up(flow=False)
    b.command(START)
    b.seconds(PROVE_S + 5)
    assert b.flow_lost == (1, 1)
    b.command(ABORT)
    assert b.step == 0 and b.pumps == (0, 0) and b.flow_lost == (0, 0)
    assert b.plc.get("UTL_CIP_YL01_CMD") == 0


def test_flow_lost_in_the_middle_of_a_wash_holds_it(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.line_up()
    b.command(START)
    b.seconds(STEP_S + 60)
    assert b.step == 2 and b.plc.get("UTL_CIP_XV01_CMD") == 1  # caustic
    b.seconds(PROVE_S - 5, UTL_CIP_FS01_PV=0)
    assert b.pumps == (1, 1)
    # a switch that chatters for less than the proving time is not a lost flow
    b.seconds(10, UTL_CIP_FS01_PV=1)
    b.seconds(PROVE_S - 5, UTL_CIP_FS01_PV=0)
    assert b.pumps == (1, 1) and b.flow_lost == (0, 0)
    b.seconds(10)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1)
    assert b.plc.get("UTL_CIP_XV01_CMD") == 0 and b.plc.get("UTL_CIP_TV01_OUT") == 0


@pytest.mark.parametrize("circuit", [8, 9, 9999, 65535])
def test_a_number_that_is_no_circuit_selects_none(template: st_engine.CompiledPlc, circuit: int) -> None:
    """The selector used to be capped at 7, so 8 washed BBT-202 when its panel
    was on."""
    b = Bench(template)
    b.scan(2, UTL_CIP_ZS07_PV=1, UTL_CIP_XS04_PV=1, UTL_CIP_XS10_PV=1, UTL_CIP_FS01_PV=1)
    b.scan(2, UTL_CIP_XC01_CIRCUIT=circuit)
    assert b.plc.get("UTL_CIP_XC01_CIRCUIT") == 0
    assert b.plc.get("UTL_CIP_XS02_ROUTE_OK") == 0
    b.command(START)
    assert b.step == 0 and b.pumps == (0, 0)
    b.scan(2, UTL_CIP_XC01_CIRCUIT=7)  # the real circuit still works
    b.command(START)
    assert b.step == 1 and b.pumps == (1, 1)


@pytest.mark.parametrize("missing", ["UTL_CIP_ZS02_PV", "UTL_CIP_XS05_PV"])
def test_a_start_without_a_route_is_dropped(template: st_engine.CompiledPlc, missing: str) -> None:
    """The panel is not on the circuit, or the vessel is not empty (or in entry)."""
    b = Bench(template)
    b.line_up()
    b.scan(2, **{missing: 0})
    b.command(START)
    assert b.step == 0 and b.plc.get("UTL_CIP_XC01_CMD") == 0
    b.scan(20, **{missing: 1})  # swinging the panel later must not start the wash
    assert b.step == 0


def test_a_start_on_a_held_wash_leaves_it_held(template: st_engine.CompiledPlc) -> None:
    """Start and Hold share one register. A refused start used to leave 0 there,
    which is Resume, so the pumps of a held wash started again."""
    b = Bench(template)
    b.line_up()
    b.command(START)
    b.seconds(STEP_S + 60)
    b.command(HOLD)
    assert b.step == 2 and b.pumps == (0, 0)
    b.command(START)
    b.seconds(10)
    assert b.pumps == (0, 0) and b.plc.get("UTL_CIP_XC01_CMD") == HOLD
    b.command(RESUME)
    assert b.step == 2 and b.pumps == (1, 1)
    # nothing is left of the hold once the wash has ended
    b.command(HOLD)
    b.command(ABORT)
    assert b.step == 0 and b.plc.get("UTL_CIP_XC01_CMD") == 0
    b.command(START)
    assert b.step == 1 and b.pumps == (1, 1)


@pytest.mark.parametrize("circuit", range(1, 8))
def test_a_circuit_needs_its_own_panel_and_its_own_vessels_permit(
    template: st_engine.CompiledPlc, circuit: int
) -> None:
    """A route that is proven by the permit of the tank beside it sends hot caustic to
    the person in this one."""
    b = Bench(template)
    panels = {n: f"UTL_CIP_ZS0{n}_PV" for n in range(1, 8)}
    permits = {n: f"UTL_CIP_XS{n + 3:02d}_PV" for n in range(2, 8)}  # of the cellar's six vessels
    cellar = "UTL_CIP_XS04_PV"  # no transfer in the cellar
    everything = [*panels.values(), *permits.values(), cellar]
    b.scan(2, UTL_CIP_XC01_CIRCUIT=circuit, **dict.fromkeys(everything, 1))
    assert b.plc.get("UTL_CIP_XS02_ROUTE_OK") == 1
    needed: list[str] = []
    for name in everything:
        b.scan(1, **{name: 0})
        if not b.plc.get("UTL_CIP_XS02_ROUTE_OK"):
            needed.append(name)
        b.scan(1, **{name: 1})
    # the brewhouse has no vessel of the cellar in its circuit
    assert needed == [panels[circuit], *([permits[circuit], cellar] if circuit > 1 else [])]


@pytest.mark.parametrize("lost", ["UTL_CIP_XS05_PV", "UTL_CIP_ZS02_PV"])
def test_a_wash_that_loses_its_route_stays_held(template: st_engine.CompiledPlc, lost: str) -> None:
    """An entry permit on the vessel, or a swung panel, used to hold the wash only
    while it lasted: the pumps and the caustic started again on the next scan after
    it, whenever that was, and nothing alarmed."""
    b = Bench(template)
    b.line_up()
    b.command(START)
    b.seconds(STEP_S + 60)
    assert b.step == 2 and b.plc.get("UTL_CIP_XV01_CMD") == 1
    b.seconds(3600, **{lost: 0})
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1)
    b.seconds(60, **{lost: 1})
    assert b.plc.get("UTL_CIP_XS02_ROUTE_OK") == 1
    assert b.pumps == (0, 0) and b.plc.get("UTL_CIP_XV01_CMD") == 0 and b.flow_lost == (1, 1)
    # the operator's Hold and Resume take it up again, but not while the route is lost
    b.scan(2, **{lost: 0})
    b.command(HOLD)
    assert b.flow_lost == (0, 0)
    b.command(RESUME)
    assert b.pumps == (0, 0) and b.flow_lost == (1, 1)
    b.scan(2, **{lost: 1})
    b.command(HOLD)
    b.command(RESUME)
    assert b.step == 2 and b.pumps == (1, 1) and b.flow_lost == (0, 0)


def test_a_cellar_transfer_only_pauses_a_wash(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.line_up()
    b.command(START)
    b.seconds(60)
    b.seconds(600, UTL_CIP_XS03_PV=1, UTL_CIP_XS04_PV=0)  # beer is being racked
    assert b.step == 1 and b.pumps == (0, 0) and b.flow_lost == (0, 0)
    b.seconds(1, UTL_CIP_XS03_PV=0, UTL_CIP_XS04_PV=1)
    assert b.step == 1 and b.pumps == (1, 1)


def test_the_selector_does_not_move_a_wash_to_another_circuit(template: st_engine.CompiledPlc) -> None:
    """Writing another circuit number used to be enough to pump this wash's caustic
    or acid into that vessel, with no start on it."""
    b = Bench(template)
    b.line_up()  # FV-101
    b.scan(2, UTL_CIP_ZS06_PV=1, UTL_CIP_XS09_PV=1)  # BBT-201 could be washed too
    b.command(START)
    b.seconds(STEP_S + 60)
    b.scan(2, UTL_CIP_XC01_CIRCUIT=6)
    assert b.plc.get("UTL_CIP_XC01_CIRCUIT") == 2 and b.step == 2 and b.pumps == (1, 1)
    # held in the acid step, because the panel was swung from FV-101 to BBT-201
    b.seconds(2 * STEP_S)
    assert b.step == 4
    b.scan(2, UTL_CIP_ZS02_PV=0)
    assert b.pumps == (0, 0)
    b.scan(2, UTL_CIP_XC01_CIRCUIT=6)
    b.command(HOLD)
    b.command(RESUME)
    b.scan(20)
    assert b.pumps == (0, 0) and b.plc.get("UTL_CIP_XV02_CMD") == 0
    # once that wash is aborted, the selector is free and a start takes the new circuit
    b.command(ABORT)
    b.scan(2, UTL_CIP_XC01_CIRCUIT=6)
    b.command(START)
    assert b.plc.get("UTL_CIP_XC01_CIRCUIT") == 6 and b.step == 1 and b.pumps == (1, 1)


# -- the wash against the skid's model ----------------------------------------------


class Skid:
    """plc-utilities in control of the utilities federate, a scan a second."""

    def __init__(self, template: st_engine.CompiledPlc, circuit: int = 2) -> None:
        self.plc = template.fresh()
        link = PlcLink("plc-utilities", self.plc, GENERATED / "tags.json")
        self.lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), ["utilities"], [link])
        fed = self.lf.feds["utilities"]
        assert isinstance(fed, UtilitiesFederate)
        self.fed = fed
        name = CIP_ROUTES[circuit - 1].removeprefix("route_")
        fed.handle_message(json.dumps({"event": {"type": "cip-panel", "params": {"circuit": name}}}))
        # what plc-cellar's coils say (peer reads, not field points): CIP is permitted
        for n in range(4, 11):
            self.plc.set(f"UTL_CIP_XS{n:02d}_PV", 1)
        self.lf.run(60)
        self.plc.set("UTL_CIP_XC01_CIRCUIT", circuit)

    @property
    def step(self) -> int:
        return self.plc.get("UTL_CIP_XS01_STEP")

    @property
    def active(self) -> CipRecord:
        """The record of the wash in progress."""
        assert self.fed.cip.run is not None
        return self.fed.cip.run

    def start(self) -> None:
        self.plc.set("UTL_CIP_XC01_CMD", START)

    def command(self, value: int) -> None:
        """The operator's command, and the seconds the skid needs to follow it."""
        self.plc.set("UTL_CIP_XC01_CMD", value)
        self.lf.run(3)

    def wash(self) -> tuple[dict[int, float], set[int]]:
        """One wash from Start to done: the supply temperature (degF) at the end of
        each step, and the steps in which the temperature deviation alarm was on."""
        self.start()
        ends: dict[int, float] = {}
        alarmed: set[int] = set()
        for _ in range(6 * STEP_S + 60):
            self.lf.step(1.0)
            step = self.plc.get("UTL_CIP_XS01_STEP")
            ends[step] = self.fed.cip.supply_c * 1.8 + 32
            if self.plc.get("UTL_CIP_TT01_ALM_DEVIATION"):
                alarmed.add(step)
        assert list(ends) == [1, 2, 3, 4, 5, 6, DONE]
        return ends, alarmed


def test_a_wash_run_by_the_plc_is_hot_and_verified(template: st_engine.CompiledPlc) -> None:
    """The skid's heater used to warm the supply by 14 degF in the caustic step, so
    no wash the PLC ran could be verified, and the temperature alarm stood through
    every one of its steps. Three in a row: a wash must not depend on the one before."""
    skid = Skid(template)
    room_f = CIP_ROOM_C * 1.8 + 32
    for n in range(1, 4):
        ends, alarmed = skid.wash()
        assert alarmed == set()
        assert ends[2] == pytest.approx(175.0, abs=2.0)
        assert ends[1] == pytest.approx(room_f, abs=2.0)
        assert ends[6] == pytest.approx(room_f, abs=2.0)  # sanitized cold
        record = skid.fed.cip.records[-1]
        assert record.verified and record.chemical == "caustic" and record.circuit == "fv101"
        assert skid.fed.output_value("cip.verified") == n
    assert skid.fed.output_value("cip.unverified") == 0
    assert 6.0 <= skid.fed.ph <= 9.0


def test_a_wash_that_is_aborted_after_its_caustic_is_not_verified(template: st_engine.CompiledPlc) -> None:
    """The record used to call it verified, although nothing had rinsed the caustic out."""
    skid = Skid(template)
    skid.plc.set("UTL_CIP_XC01_CMD", START)
    skid.lf.run(2 * STEP_S + 30)
    assert skid.plc.get("UTL_CIP_XS01_STEP") == 3
    skid.plc.set("UTL_CIP_XC01_CMD", ABORT)
    skid.lf.run(5)
    record = skid.fed.cip.records[-1]
    assert record.chemical == "caustic" and record.max_supply_f >= CIP_MIN_CAUSTIC_F and not record.verified
    skid.wash()
    assert skid.fed.cip.records[-1].verified


def test_a_held_wash_has_one_record_of_all_of_it(template: st_engine.CompiledPlc) -> None:
    """A hold closed the record: the first part was not verified, and the second passed for
    the whole wash. The hold is a part of the wash, and its time counts as no contact."""
    whole = Skid(template)
    whole.wash()
    plain = whole.fed.cip.records[-1]
    skid = Skid(template)
    skid.start()
    skid.lf.run(STEP_S + 250)  # caustic, hot and strong
    assert skid.step == 2 and skid.active.contact_s > 60
    skid.command(HOLD)
    before = skid.active.contact_s
    skid.lf.run(1800)
    assert skid.fed.cip.records == [] and skid.active.contact_s == before
    assert (skid.fed.output_value("cip.verified"), skid.fed.output_value("cip.unverified")) == (0, 0)
    skid.command(RESUME)
    skid.lf.run(5 * STEP_S + 60)  # the caustic step starts over
    assert skid.step == DONE
    (record,) = skid.fed.cip.records
    assert skid.fed.cip.run is None and record.verified and record.sequence
    assert (record.circuit, record.chemical, record.acid_doses) == ("fv101", "caustic", 2)
    assert record.pauses == 1 and record.paused_s == pytest.approx(1800, abs=5)
    assert record.flow_proven_s == pytest.approx(6 * STEP_S + 250, abs=10)
    assert record.duration_s == record.flow_proven_s + record.paused_s
    # the contact of both parts, and none of the half hour in between
    assert before + 0.8 * plain.contact_s < record.contact_s < before + 1.2 * plain.contact_s
    assert (skid.fed.output_value("cip.verified"), skid.fed.output_value("cip.unverified")) == (1, 0)


@pytest.mark.parametrize(("held_in", "minutes"), [(3, 1), (4, 30)])
def test_a_wash_that_is_held_and_then_aborted_is_not_verified(
    template: st_engine.CompiledPlc, held_in: int, minutes: int
) -> None:
    """Held after its caustic, resumed, and aborted before the sanitizer: the second
    record had no caustic in it, so it passed as an acid wash of ten minutes."""
    skid = Skid(template)
    skid.start()
    skid.lf.run((held_in - 1) * STEP_S + 100)
    assert skid.step == held_in
    skid.command(HOLD)
    skid.lf.run(60 * minutes)
    skid.command(RESUME)
    skid.lf.run((5 - held_in) * STEP_S + 150)
    assert skid.step == 5
    skid.command(ABORT)
    (record,) = skid.fed.cip.records
    assert not record.verified and record.contact_s > CIP_MIN_CONTACT_S and record.pauses == 1
    assert (skid.fed.output_value("cip.verified"), skid.fed.output_value("cip.unverified")) == (0, 1)
    # and the next whole wash of the vessel starts afresh
    skid.wash()
    record = skid.fed.cip.records[-1]
    assert len(skid.fed.cip.records) == 2
    assert record.verified and record.acid_doses == 2 and record.pauses == 0
    assert record.duration_s == pytest.approx(6 * STEP_S, abs=10)


def test_a_wash_that_is_aborted_in_its_hold_ends_there(template: st_engine.CompiledPlc) -> None:
    """The pumps already stand, so they do not show the abort: the skid's lamp does. A wash
    that starts right after it is another one."""
    skid = Skid(template)
    skid.start()
    skid.lf.run(2 * STEP_S + 100)
    skid.command(HOLD)
    skid.lf.run(120)
    skid.command(ABORT)
    (record,) = skid.fed.cip.records
    assert not record.verified and record.ended and record.duration_s < 2 * STEP_S + 110
    skid.wash()
    assert [r.verified for r in skid.fed.cip.records] == [False, True]


def test_a_wash_paused_in_its_sanitizer_is_verified_at_its_end(template: st_engine.CompiledPlc) -> None:
    """A cellar transfer only pauses a wash, and the sanitizer then starts over. Neither of
    its two records had it all, so a vessel that got every step had no verified wash."""
    skid = Skid(template)
    skid.start()
    skid.lf.run(5 * STEP_S + 60)
    assert skid.step == 6
    skid.plc.set("UTL_CIP_XS03_PV", 1)
    skid.lf.run(60)
    skid.plc.set("UTL_CIP_XS03_PV", 0)
    skid.lf.run(STEP_S + 60)
    assert skid.step == DONE
    (record,) = skid.fed.cip.records
    assert record.verified and record.acid_doses == 2 and record.last_dose_s >= CIP_MIN_SANITIZE_S


@pytest.mark.parametrize(("held_in", "after_s"), [(3, 100), (6, 250)])
def test_a_wash_that_stands_for_an_hour_is_closed_and_not_verified(
    template: st_engine.CompiledPlc, held_in: int, after_s: int
) -> None:
    """What was left on the walls has dried there, the sanitizer too, which had its two
    minutes before the second of these holds. The record does not wait for somebody to abort
    the wash, and a late Resume neither opens a second one nor makes this one good."""
    skid = Skid(template)
    skid.start()
    skid.lf.run((held_in - 1) * STEP_S + after_s)
    assert skid.step == held_in
    skid.command(HOLD)
    skid.lf.run(CIP_IDLE_S - 60)
    assert skid.fed.cip.records == []
    skid.lf.run(120)
    (record,) = skid.fed.cip.records
    assert not record.verified and record.ended
    skid.command(RESUME)
    skid.lf.run((7 - held_in) * STEP_S + 60)
    assert skid.step == DONE and skid.fed.cip.run is None
    assert skid.fed.cip.records == [record] and not record.verified
    assert record.sanitized and record.paused_s > CIP_IDLE_S  # it is all on record
    assert (skid.fed.output_value("cip.verified"), skid.fed.output_value("cip.unverified")) == (0, 1)
    skid.wash()
    assert [r.verified for r in skid.fed.cip.records] == [False, True]


def test_a_wash_that_loses_its_bus_goes_on_in_its_record(template: st_engine.CompiledPlc) -> None:
    """MCC-1 carries the pumps. Without it the PLC finds no return flow and holds the wash."""
    skid = Skid(template)
    skid.start()
    skid.lf.run(STEP_S + 200)
    skid.fed.apply_input("power/bus.mcc1.energized", 0.0)
    skid.lf.run(300)
    assert skid.plc.get("UTL_CIP_XA01_PV") == 1 and skid.fed.cip.records == []
    skid.fed.apply_input("power/bus.mcc1.energized", 1.0)
    skid.command(HOLD)
    skid.command(RESUME)
    skid.lf.run(5 * STEP_S + 60)
    assert skid.step == DONE
    (record,) = skid.fed.cip.records
    assert record.verified and record.pauses == 1 and record.paused_s == pytest.approx(300, abs=10)


def test_a_wash_whose_caustic_never_came_is_not_an_acid_wash(
    template: st_engine.CompiledPlc, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The caustic valve stands shut: what is left of the wash is acid and sanitizer, which
    would do for an acid wash that somebody runs by hand."""
    skid = Skid(template)
    on = skid.fed.on
    monkeypatch.setattr(skid.fed, "on", lambda tag: tag != "cip.caustic_dose" and on(tag))
    skid.wash()
    (record,) = skid.fed.cip.records
    assert record.chemical == "acid" and record.contact_s >= CIP_MIN_CONTACT_S and not record.verified


@pytest.mark.parametrize("fault", ["boiler", "steam valve"])
def test_a_wash_without_steam_alarms_and_is_not_verified(
    template: st_engine.CompiledPlc, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    skid = Skid(template)
    if fault == "boiler":
        skid.fed.blr.low_water = True
    else:
        num = skid.fed.num
        monkeypatch.setattr(skid.fed, "num", lambda tag: 0.0 if tag == "cip.steam_valve_pct" else num(tag))
    ends, alarmed = skid.wash()
    assert ends[2] < CIP_MIN_CAUSTIC_F and alarmed == {2}
    assert not skid.fed.cip.records[-1].verified
    assert (skid.fed.output_value("cip.verified"), skid.fed.output_value("cip.unverified")) == (0, 1)


# -- steam, the chiller, and the wastewater ------------------------------------------


def test_the_boiler_stays_under_its_safety_valve_and_the_chiller_runs(template: st_engine.CompiledPlc) -> None:
    """A setpoint over the 15 psig of the safety valve vents steam for good, and with the
    chiller off every tank in the cellar warms up. Nobody but the program sets either,
    so a value that somebody else wrote is gone in the next scan."""
    b = Bench(template)
    for _ in range(2):
        # the burner goes on to a psi over its setpoint
        assert 0 < b.plc.get("UTL_STM_PC01_SP") / 10 < BOILER_MAWP_PSIG - 1
        assert b.plc.get("UTL_CHL_HS01_CMD") == 1
        b.scan(1, UTL_STM_PC01_SP=300, UTL_CHL_HS01_CMD=0)


@pytest.mark.parametrize(
    ("ph", "level", "opened"),
    [(6.0, 50, 1), (7.0, 50, 1), (9.0, 50, 1), (5.9, 50, 0), (9.1, 50, 0), (12.0, 50, 0), (7.0, 10, 0)],
)
def test_the_wastewater_goes_out_only_inside_its_permit(
    template: st_engine.CompiledPlc, ph: float, level: int, opened: int
) -> None:
    """The permit's band is pH 6.0 to 9.0: the caustic of a wash waits in the tank until the
    dosing has neutralized it, and does not go to the sewer."""
    b = Bench(template)
    b.scan(3, UTL_WWN_AT01_PV=round(ph * 100), UTL_WWN_LT01_PV=level * 10)
    assert b.plc.get("UTL_WWN_XV03_CMD") == opened


# -- the glycol pumps ----------------------------------------------------------------


@pytest.mark.parametrize("late", [0, 3])
def test_the_glycol_pumps_hold_the_pressure_setpoint(template: st_engine.CompiledPlc, late: int) -> None:
    """The controller had a loop gain of 3 with a step of delay: the pumps went from
    20 % to 100 % and back every second, and the tanks got 70 % of their cooling."""
    plc = template.fresh()
    link = PlcLink("plc-utilities", st_engine.LateInput(plc, "UTL_GLY_PT01_PV", late), GENERATED / "tags.json")
    lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), ["utilities"], [link])
    for setpoint in (30.0, 38.0, 20.0):
        lf.run(1)  # the first scan sets the setpoint of the design
        plc.set("UTL_GLY_PT01_SP", round(setpoint * 10))
        lf.run(120)
        psig: list[float] = []
        speed: list[float] = []
        for _ in range(60):
            lf.step(1.0)
            psig.append(float(lf.values["utilities/glycol.pump_psig"]))
            speed.append(plc.get("UTL_GLY_SC01_OUT") / 10)
        assert min(psig) > setpoint - 0.5 and max(psig) < setpoint + 0.5
        assert max(speed) - min(speed) < 1.0


@pytest.mark.parametrize(("psig", "alarm"), [(30.0, 0), (11.0, 0), (9.0, 1), (0.0, 1)])
def test_a_stopped_glycol_pump_raises_an_alarm(
    template: st_engine.CompiledPlc, psig: float, alarm: int
) -> None:
    """The reservoir stays at 28 °F without its pumps, so the supply temperature, the
    only other sign, never told anybody that all six tanks had lost their cooling."""
    b = Bench(template)
    b.seconds(59, UTL_GLY_PT01_PV=round(psig * 10), UTL_CHL_TT01_PV=280)
    assert b.plc.get("UTL_GLY_PT01_ALM_LOW") == 0  # the genset takes EP-1 within the delay
    b.seconds(5)
    assert b.plc.get("UTL_GLY_PT01_ALM_LOW") == alarm


# -- the RO skid --------------------------------------------------------------------


def test_the_ro_skid_runs_on_the_level_of_its_tank(template: st_engine.CompiledPlc) -> None:
    """The program commanded the skid on for good: it made 14,400 gal on a day on
    which the brewhouse took nothing."""
    plc = template.fresh()
    link = PlcLink("plc-utilities", plc, GENERATED / "tags.json")
    lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), ["utilities"], [link])
    fed = lf.feds["utilities"]
    assert isinstance(fed, UtilitiesFederate)
    lf.run(600)
    assert not fed.autopilot and not fed.ro_running and fed.ro_pct == pytest.approx(90.0, abs=2.0)
    lf.values["brewhouse/ro.draw_gpm"] = 30.0  # the cold liquor tank fills
    while not fed.ro_running:
        lf.step(1.0)
    assert fed.ro_pct == pytest.approx(80.0, abs=0.2)
    lf.run(300)
    assert fed.ro_running and fed.ro_pct < 80.0
    lf.values["brewhouse/ro.draw_gpm"] = 0.0
    while fed.ro_running:
        lf.step(1.0)
    assert fed.ro_pct == pytest.approx(95.0, abs=0.2)
    lf.run(600)
    assert not fed.ro_running


# -- the CO2 supply shutoff ---------------------------------------------------------


#: What rio-utilities reads beside the relay while the simulation runs: the bulk tank's
#: pressure and level, and the wastewater pH.
READ: dict[str, int] = {"UTL_CO2_PT01_PV": 3000, "UTL_CO2_LT01_PV": 599, "UTL_WWN_AT01_PV": 700}
#: ... and what it answers from a restart until the simulation sends the first values.
UNREAD: dict[str, int] = {name: 0 for name in ("UTL_CO2_XS01_CO2_OK", *READ)}


def _co2(b: Bench) -> tuple[int, int]:
    """The shutoff latch and the supply valve's command."""
    return b.plc.get("UTL_CO2_XS02_SHUTOFF"), b.plc.get("UTL_CO2_XV01_CMD")


def test_the_co2_shutoff_latches_from_the_first_healthy_reading(template: st_engine.CompiledPlc) -> None:
    """The latch used to arm only after the relay had been healthy for a minute, so a
    trip before that reopened the supply by itself."""
    b = Bench(template)
    b.seconds(30)  # the relay has not been read yet: that is no trip
    assert _co2(b) == (0, 0)
    b.seconds(1, UTL_CO2_XS01_CO2_OK=1, **READ)
    assert _co2(b) == (0, 1)
    b.seconds(5, UTL_CO2_XS01_CO2_OK=0)  # tier 3
    assert _co2(b) == (1, 0) and b.plc.get("UTL_CO2_XS02_ALM_STATE") == 1
    b.seconds(30, UTL_CO2_XS01_CO2_OK=1)
    assert _co2(b) == (1, 0)
    b.scan(2, UTL_CO2_XC01_RESET=1)  # refused: healthy for 30 s only
    assert _co2(b) == (1, 0) and b.plc.get("UTL_CO2_XC01_RESET") == 0
    b.seconds(35)
    assert _co2(b) == (1, 0)
    b.scan(2, UTL_CO2_XC01_RESET=1)
    assert _co2(b) == (0, 1)


def test_only_the_reset_clears_the_co2_shutoff(template: st_engine.CompiledPlc) -> None:
    """Neither a write to the latch's coil nor a restart of the PLC reopens the supply."""
    b = Bench(template)
    b.seconds(1, UTL_CO2_XS01_CO2_OK=1, **READ)
    b.seconds(1, UTL_CO2_XS01_CO2_OK=0)
    b.seconds(120, UTL_CO2_XS01_CO2_OK=1)
    b.scan(1, UTL_CO2_XS02_SHUTOFF=0)
    assert _co2(b) == (1, 0)
    b.plc = b.plc.restart()
    b.scan(3)
    assert _co2(b) == (1, 0)
    b.seconds(120, UTL_CO2_XS01_CO2_OK=1)
    assert _co2(b) == (1, 0)
    b.scan(2, UTL_CO2_XC01_RESET=1)
    assert _co2(b) == (0, 1)


@pytest.mark.parametrize("late_s", [0, 3])
def test_a_restart_of_the_remote_io_is_no_co2_trip(template: st_engine.CompiledPlc, late_s: int) -> None:
    """ot-sim answers 0 for every point from its start until the simulation sends the
    first values, and the first state of the relay can come after them. That latched the
    CO2 supply shut on each restart of the simulation."""
    b = Bench(template)
    b.seconds(60, UTL_CO2_XS01_CO2_OK=1, **READ)
    assert _co2(b) == (0, 1)
    b.scan(1, **UNREAD)
    assert _co2(b) == (0, 0)  # closed at once: the relay may be open
    b.seconds(60)
    assert _co2(b) == (0, 0)
    assert b.plc.get("UTL_WWN_XV01_CMD") == 0  # nor does it dose caustic on a pH of 0
    b.seconds(late_s, **READ)
    b.seconds(1, UTL_CO2_XS01_CO2_OK=1)
    assert _co2(b) == (0, 1)
    b.scan(1, UTL_CO2_XS01_CO2_OK=0)  # a real trip after it latches in the same scan
    assert _co2(b) == (1, 0)
    # The latch outlives a restart of the remote I/O.
    b.seconds(60, **UNREAD)
    b.seconds(120, UTL_CO2_XS01_CO2_OK=1, **READ)
    assert _co2(b) == (1, 0)


@pytest.mark.parametrize("dead", sorted(READ))
def test_one_dead_transmitter_does_not_disarm_the_co2_shutoff(template: st_engine.CompiledPlc, dead: str) -> None:
    b = Bench(template)
    b.seconds(1, UTL_CO2_XS01_CO2_OK=1, **READ | {dead: 0})
    b.scan(1, UTL_CO2_XS01_CO2_OK=0)
    assert _co2(b) == (1, 0)


def test_a_small_inflow_does_not_move_the_discharge_valve(template: st_engine.CompiledPlc) -> None:
    """The valve opened and closed at one level, 20 %: it followed every liter that a
    rinse or a drain brought in, hundreds of times an hour."""
    plc = template.fresh()
    link = PlcLink("plc-utilities", plc, GENERATED / "tags.json")
    lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), ["utilities"], [link])
    lf.feds["utilities"].apply_input("brewhouse/drain.gpm", 2.0)
    valve: list[int] = []
    level: list[float] = []
    for _ in range(5 * 3600):
        lf.step(1.0)
        valve.append(plc.get("UTL_WWN_XV03_CMD"))
        level.append(float(lf.values["utilities/wwn.level_pct"]))
    settled = level[3600:]
    assert min(settled) == pytest.approx(15.0, abs=0.5) and max(settled) == pytest.approx(25.0, abs=0.5)
    assert 2 <= sum(a != b for a, b in zip(valve, valve[1:], strict=False)) < 10


def test_the_ph_shuts_the_discharge_valve_at_any_level(template: st_engine.CompiledPlc) -> None:
    b = Bench(template)
    b.scan(2, UTL_WWN_AT01_PV=700, UTL_WWN_LT01_PV=260)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 1
    b.scan(2, UTL_WWN_LT01_PV=200)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 1  # the tank is still being emptied
    b.scan(2, UTL_WWN_AT01_PV=590)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 0 and b.plc.get("UTL_WWN_XS01_INHIBIT") == 1
    b.scan(2, UTL_WWN_AT01_PV=700)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 0  # it does not open again by itself under 25 %
    b.scan(2, UTL_WWN_LT01_PV=260)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 1
    b.scan(2, UTL_WWN_LT01_PV=150)
    assert b.plc.get("UTL_WWN_XV03_CMD") == 0


def test_no_dosing_before_the_remote_io_has_been_read(template: st_engine.CompiledPlc) -> None:
    """The pH reads 0 until the first poll of rio-utilities, which used to run
    the caustic pump for the first scans after every start."""
    plc = template.fresh()
    ns = 0
    for _ in range(40):  # 4 s, every input still 0
        plc.scan(ns)
        ns += SCAN_NS
        assert plc.get("UTL_WWN_XV01_CMD") == 0 and plc.get("UTL_WWN_XV02_CMD") == 0
    plc.set("UTL_WWN_AT01_PV", 700)  # the poll: pH 7.00
    for _ in range(30):
        plc.scan(ns)
        ns += SCAN_NS
    assert plc.get("UTL_WWN_XV01_CMD") == 0 and plc.get("UTL_WWN_XV02_CMD") == 0
    plc.set("UTL_WWN_AT01_PV", 600)  # and the dosing works as before: caustic under pH 6.5
    plc.scan(ns)
    assert plc.get("UTL_WWN_XV01_CMD") == 1 and plc.get("UTL_WWN_XV02_CMD") == 0
    plc.set("UTL_WWN_AT01_PV", 900)
    plc.scan(ns + SCAN_NS)
    assert plc.get("UTL_WWN_XV01_CMD") == 0 and plc.get("UTL_WWN_XV02_CMD") == 1

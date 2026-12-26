"""The cellar's interlocks from end to end (DESIGN.md 6.6 #4, #14, and #15, 6.8).

plc-cellar and plc-utilities, compiled by strucpp and g++ (``st_engine.py``), control the
cellar and utilities federates with the crew at work. The one thing that the two programs
exchange is the peer reads of plc-utilities; the CIP line's position reaches plc-cellar
through its own contacts at the swing panel. The tests skip where the toolchain is not
installed. The programs alone are in ``test_plc_cellar.py`` and ``test_plc_utilities.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import st_engine

from cherrymountain_sim.cellar import LITERS_PER_BBL, Fermenter
from cherrymountain_sim.federate import CellarFederate, HelicsConfig
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.plcloop import PlcLink
from cherrymountain_sim.utilities import UtilitiesFederate

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "full"
SCANS: int = 10  # a second: the task interval is 100 ms, and the programs count scans
START, DONE = 1, 7  # UTL.CIP.XC01.CMD and XS01.STEP
WASH_S: int = 6 * 300 + 60
PLCS: tuple[str, str] = ("plc-cellar", "plc-utilities")
#: What plc-utilities reads from plc-cellar (plant.yaml ``peer``).
PEERS: dict[str, str] = {
    "UTL.CIP.XS03.PV": "CEL.XFER.XS01.ACTIVE",
    "UTL.CIP.XS04.PV": "CEL.XFER.XS02.CIP_PERMIT",
    **{f"UTL.CIP.XS{n + 4:02d}.PV": f"CEL.ENTRY.XS1{n}.CIP_OK" for n in range(1, 7)},
}

type Programs = dict[str, st_engine.CompiledPlc]


@pytest.fixture(scope="module")
def programs(tmp_path_factory: pytest.TempPathFactory) -> Programs:
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    return {p: st_engine.CompiledPlc.build(p, "full", tmp_path_factory.mktemp(p)) for p in PLCS}


class Cellar:
    """The cellar, the CIP skid, and their two PLCs, a second at a time."""

    def __init__(self, programs: Programs) -> None:
        self.lf = LocalFederation(HelicsConfig.load(GENERATED / "helics.json"), names=["cellar", "utilities"])
        fed, utl = self.lf.feds["cellar"], self.lf.feds["utilities"]
        assert isinstance(fed, CellarFederate) and isinstance(utl, UtilitiesFederate)
        self.fed, self.utl, self.model = fed, utl, fed.cellar
        # the building's gas detection is healthy
        fed.apply_input("building/vent.co2_relay_ok", 1.0)
        utl.apply_input("building/vent.co2_shutoff_ok", 1.0)
        tags = GENERATED / "tags.json"
        self.plc = {p: programs[p].fresh() for p in PLCS}
        self.links = {p: PlcLink(p, engine, tags) for p, engine in self.plc.items()}
        self.t = 0
        self.forced: dict[str, bool] = {}  # what somebody writes to rio-cellar behind the PLC's back

    def get(self, tag: str) -> int:
        return self.plc[PLCS[tag.startswith("UTL")]].get(tag.replace(".", "_"))

    def put(self, tag: str, value: int) -> None:
        self.plc[PLCS[tag.startswith("UTL")]].set(tag.replace(".", "_"), value)

    def panel(self, circuit: str) -> None:
        """A cellar worker swings the CIP line."""
        self.utl.handle_message(json.dumps({"event": {"type": "cip-panel", "params": {"circuit": circuit}}}))

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds)):
            self.lf.step(1.0)
            self.t += 1
            for tag, source in PEERS.items():
                self.put(tag, self.get(source))
            for plc, link in self.links.items():
                for k in range(SCANS - 1):
                    self.plc[plc].scan(round((self.t + k / SCANS) * 1e9))
                link.scan(self.lf.values, self.lf.feds, self.t + (SCANS - 1) / SCANS)
            for point, value in self.forced.items():
                self.fed.write(point, value)

    def start_wash(self, circuit: int) -> int:
        """The operator's Start; the step a few seconds later (0: it was refused)."""
        self.put("UTL.CIP.XC01.CIRCUIT", circuit)
        self.put("UTL.CIP.XC01.CMD", START)
        self.run(5)
        return self.get("UTL.CIP.XS01.STEP")


@pytest.fixture()
def plant(programs: Programs) -> Cellar:
    c = Cellar(programs)
    c.run(90)  # both programs have read their inputs, and the empty vessels are known
    assert not c.fed.autopilot
    return c


def test_a_bright_tank_with_beer_in_it_is_not_washed_and_a_drained_one_is(plant: Cellar) -> None:
    """BBT-202 with its outlet shut at 5 % holds 170 L of beer under CO2. That counted as
    empty: the wash started, and the tank went into it with its head closed."""
    c = plant
    tank = c.model.bbts["BBT202"]
    c.model.bbts["BBT201"].co2_vol = 2.6  # bright beer that waits for this tank
    c.panel("bbt202")
    c.run(120)
    assert tank.level_pct > 60 and c.start_wash(7) == 0
    tank.draw(tank.liquid_l - 0.05 * tank.capacity_l)
    c.run(120)
    assert tank.level_pct == pytest.approx(5.0) and tank.pressure_psia > 20.0
    assert c.get("CEL.ENTRY.XS16.CIP_OK") == 0 and c.start_wash(7) == 0
    c.run(10 * 60)  # the crew drains it and blows it down ...
    assert tank.liquid_l == 0.0 and tank.pressure_psia < 12.7
    assert c.get("CEL.VSL.XS06.EMPTY") == 1 and c.start_wash(7) == 1  # ... and now the wash runs
    for _ in range(WASH_S // 60):
        c.run(60)
        assert c.fed.crew.job is None and c.model.transfer is None  # no beer into the caustic
    assert c.get("UTL.CIP.XS01.STEP") == DONE and tank.clean
    assert c.utl.cip.records[-1].verified and c.utl.cip.records[-1].circuit == "bbt202"
    # the line comes off: the bright beer goes in, and the filler has a tank again
    c.panel("none")
    c.run(75 * 60)
    assert tank.level_pct > 80 and tank.outlet_open and tank.pressure_psia > 20.0


def test_a_fermenter_is_washed_once_it_was_racked_and_takes_no_wort_meanwhile(plant: Cellar) -> None:
    c = plant
    c.panel("fv104")
    c.run(5)
    assert c.start_wash(5) == 0  # beer in it
    c.model.fermenters["FV104"].dump()
    c.run(30)
    assert c.start_wash(5) == 0  # not known to be empty yet
    c.run(40)
    assert c.start_wash(5) == 1
    c.run(20 * 60)
    fv = c.model.fermenters["FV104"]
    assert not fv.clean and c.fed.crew.job is None  # nobody opens the manway on hot caustic
    c.put("CEL.KO.XC01.SEL", 4)
    c.run(60)
    assert not fv.inlet_open and c.lf.values["cellar/knockout.path_open"] == 0.0
    assert (c.get("CEL.KO.KS01.WHY"), c.get("CEL.KO.XA01.ALM_STATE")) == (4, 1)
    c.run(12 * 60)
    assert c.get("UTL.CIP.XS01.STEP") == DONE and fv.clean
    assert c.get("CEL.KO.KS01.WHY") == 4  # washed, with the line still on it
    c.panel("none")
    c.run(5)
    assert fv.inlet_open and c.lf.values["cellar/knockout.path_open"] == 1.0
    assert (c.get("CEL.KO.KS01.WHY"), c.get("CEL.KO.XA01.ALM_STATE")) == (1, 0)
    assert c.get("CEL.ENTRY.XS14.CIP_OK") == 0  # the inlet is open now


def test_an_entry_stops_a_transfer_and_a_bridged_relay_is_seen(plant: Cellar) -> None:
    """The pump is run at its local starter, so before the relay an entry permit on the
    tank it fills did nothing to it."""
    c = plant
    serving = c.model.bbts["BBT202"]
    c.model.bbts["BBT201"].co2_vol = 2.6
    serving.draw(serving.liquid_l - 0.08 * serving.capacity_l)
    c.run(12 * 60)
    assert c.fed.crew.job is not None and c.fed.crew.job.kind == "to-filler" and c.model.transfer_gpm > 0
    c.put("CEL.ENTRY.HS06.ENTRY", 1)
    c.run(3)
    level = serving.level_pct
    c.run(120)
    assert c.model.transfer_gpm == 0.0 and serving.level_pct == pytest.approx(level, abs=0.01)
    quiet = ("CEL.ROUTE.XA01.ALM_STATE", "CEL.ENTRY.XA06.ALM_STATE")
    assert [c.get(a) for a in quiet] == [0, 0] and c.get("CEL.ROUTE.KS01.WHY") == 3
    c.forced = {"xferroute.permit": True}  # written after the PLC's own write, every second
    c.run(15)
    assert serving.level_pct > level and [c.get(a) for a in quiet] == [1, 1]
    c.forced = {}
    c.run(10)
    assert c.model.transfer_gpm == 0.0 and c.get("CEL.ROUTE.XA01.ALM_STATE") == 0
    assert c.get("CEL.ENTRY.XA06.ALM_STATE") == 1  # it stands until the entry ends
    c.put("CEL.ENTRY.HS06.ENTRY", 0)
    c.run(5)
    assert c.model.transfer_gpm > 0 and [c.get(a) for a in quiet] == [0, 0]


def hops(vessel: Fermenter) -> float:
    """The hop extract in the beer of ``vessel``, which holds some."""
    assert vessel.state is not None
    return vessel.state.hop_extract


def test_a_dose_reaches_the_beer_of_the_selected_fermenter_alone(plant: Cellar) -> None:
    """The dose changed no vessel: the doser had no selector."""
    c = plant
    fvs = c.model.fermenters
    before = {u: fv.state.hop_extract for u, fv in fvs.items() if fv.state is not None}
    draw = 0.0
    c.put("CEL.DH.XC01.CMD", 1)  # nothing selected
    c.run(120)
    assert c.get("CEL.DHS.KS01.WHY") == 5 and c.get("CEL.DH.XC01.CMD") == 0
    assert all(hops(fvs[u]) <= x for u, x in before.items())
    c.put("CEL.DHS.XC01.SEL", 2)
    c.put("CEL.DH.XC01.CMD", 1)
    while c.get("CEL.DH.XC01.CMD"):  # plc-cellar clears it when the dose is in
        c.run(1)
        draw = max(draw, c.model.hop_purge_slpm)
    assert draw > 0 and c.get("CEL.DHS.KS01.WHY") == 2 and c.get("CEL.DHS.XC01.SEL") == 0
    fv = fvs["FV102"]
    assert fv.state is not None
    pounds = (fv.state.hop_extract - before["FV102"]) / fv.cfg.params.hop_creep_yield * fv.liquid_l / LITERS_PER_BBL
    assert pounds == pytest.approx(60.0, rel=0.05)
    assert all(hops(fvs[u]) <= before[u] for u in ("FV103", "FV104"))

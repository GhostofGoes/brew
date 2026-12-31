"""The white cell's hand switches: ``purge-fans`` and ``spunding-fault``.

The Luanti world's console sends these through the sim-ctl event API
(luanti/README.md). Unlike a BACnet or Modbus write, they act below the
controllers, the way a hand-off-auto switch or a stuck valve would, so the PLCs
and the BAS cannot write them away, and nothing on their networks shows a write
that nobody sent.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cherrymountain_sim.building import BuildingFederate
from cherrymountain_sim.federate import CellarFederate, Federate, HelicsConfig, build
from cherrymountain_sim.simctl import EventRequest

FULL: Path = (
    Path(__file__).resolve().parents[2]
    / "topology"
    / "plant"
    / "generated"
    / "full"
    / "helics.json"
)
FANS: tuple[str, str] = ("bas-vent.purge_fan_1", "bas-vent.purge_fan_2")


@pytest.fixture(scope="module")
def full() -> HelicsConfig:
    """The full variant's helics.json."""
    return HelicsConfig.load(FULL)


def _event(fed: Federate, kind: str, **params: object) -> list[str]:
    return fed.handle_message(json.dumps({"event": {"type": kind, "params": params}}))


def test_purge_fans_hand_overrides_a_bacnet_write(full: HelicsConfig) -> None:
    """An attacker holds both fans off over BACnet during a release. "on" runs
    them anyway and clears the room; "auto" hands them back to the BAS, where
    the attacker's write is still in force."""
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    off = json.dumps([{"tag": t, "value": False} for t in FANS])
    assert fed.handle_message(off) == list(FANS)
    fed.apply_input("cellar/co2.vent_gps", 40.0)
    for _ in range(60):
        fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.co2_tier_1"] is True
    assert vals["building/bas-vent.purge_fan_1_status"] is False
    held = fed.cel.co2_ppm

    assert _event(fed, "purge-fans", action="on") == ["event:purge-fans"]
    fed.apply_input("cellar/co2.vent_gps", 0.0)
    for _ in range(60):
        fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.purge_fan_1_status"] is True
    assert vals["building/bas-vent.purge_fan_2_status"] is True
    assert fed.cel.co2_ppm < held / 2
    # The attacker's write is still what BACnet reads, or the evidence is gone.
    assert [vals[f"building/{t}"] for t in FANS] == [False, False]

    _event(fed, "purge-fans", action="auto")
    fed.step(10.0)
    assert fed.values()["building/bas-vent.purge_fan_1_status"] is False


def test_purge_fans_off_beats_the_tier_1_logic(full: HelicsConfig) -> None:
    fed = build(full, "building")
    assert isinstance(fed, BuildingFederate)
    _event(fed, "purge-fans", action="off")
    fed.apply_input("cellar/co2.vent_gps", 40.0)
    for _ in range(60):
        fed.step(10.0)
    vals = fed.values()
    assert vals["building/bas-vent.co2_tier_1"] is True
    assert [vals[f"building/{t}_status"] for t in FANS] == [False, False]
    # The BAS still commands them on: a trainee must not see a command nobody sent.
    assert [vals[f"building/{t}"] for t in FANS] == [True, True]
    stopped_kw = float(fed.output_value("load.fans.kw"))
    _event(fed, "purge-fans", action="auto")
    assert fed.output_value("load.fans.kw") == pytest.approx(stopped_kw + 1.5)


def test_purge_fans_need_power(full: HelicsConfig) -> None:
    """The switch is at the starter, so the fans still need EP-1."""
    fed = build(full, "building")
    _event(fed, "purge-fans", action="on")
    fed.apply_input("power/bus.ep1.energized", 0.0)
    fed.step(10.0)
    assert fed.values()["building/bas-vent.purge_fan_1_status"] is False


def test_spunding_fault_holds_pressure_over_the_plc(full: HelicsConfig) -> None:
    """A stuck spunding valve lets the head climb past the MAWP whatever the
    controller writes, and the written setpoint reads back unchanged; the PSV
    lifts. "clear" frees the valve, which vents down to the setpoint."""
    cel = build(full, "cellar")
    assert isinstance(cel, CellarFederate)
    fv = cel.cellar.fermenters["FV102"]
    ambient = cel.cellar.env.ambient_psia
    assert _event(cel, "spunding-fault", fv="FV-102") == ["event:spunding-fault"]
    fv.gas_mol = fv.mol_at(ambient + 14.0)
    for _ in range(600):
        cel.step(1.0)
    assert fv.psv.lifts >= 1
    # The PSV, not the spunding valve, holds the pressure.
    assert fv.pressure_psia - ambient > 13.4
    assert fv.spund_sp_psia < ambient + 13.0  # what the controller wrote
    readback = cel.values()["cellar/fv102.spund_sp_psia"]
    assert readback == pytest.approx(fv.spund_sp_psia, abs=0.5)
    assert not fv.spund_open

    _event(cel, "spunding-fault", fv="FV-102", action="clear")
    for _ in range(120):
        cel.step(1.0)
    assert fv.pressure_psia == pytest.approx(fv.spund_sp_psia, abs=0.2)


def test_spunding_fault_beats_every_setpoint(full: HelicsConfig) -> None:
    """The valve sticks at its own pressure when the controller writes 0 (which
    holds a healthy valve shut) and when it writes a new setpoint, and only at the
    fermenter that the event names."""
    cel = build(full, "cellar")
    assert isinstance(cel, CellarFederate)
    fv, other = cel.cellar.fermenters["FV102"], cel.cellar.fermenters["FV103"]
    ambient = cel.cellar.env.ambient_psia
    _event(cel, "spunding-fault", fv="fv102", psig=5)
    assert other.spund_fault_psia is None
    for setpoint in (0.0, ambient + 12.0):
        write = json.dumps([{"tag": "fv102.spund_sp_psia", "value": setpoint}])
        assert cel.handle_message(write) == ["fv102.spund_sp_psia"]
        fv.gas_mol = fv.mol_at(ambient + 10.0)
        cel.step(1.0)
        assert fv.pressure_psia == pytest.approx(ambient + 5.0, abs=0.05)


def test_spunding_fault_at_a_low_pressure_vents(full: HelicsConfig) -> None:
    cel = build(full, "cellar")
    assert isinstance(cel, CellarFederate)
    fv = cel.cellar.fermenters["FV102"]
    ambient = cel.cellar.env.ambient_psia
    fv.gas_mol = fv.mol_at(ambient + 10.0)
    _event(cel, "spunding-fault", fv="FV-102", psig=2)
    cel.step(1.0)
    assert fv.pressure_psia == pytest.approx(ambient + 2.0, abs=0.05)


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"event": "purge-fans"}, "on, off, or auto"),
        ({"event": "purge-fans", "action": "hand"}, "on, off, or auto"),
        ({"event": "spunding-fault"}, "needs fv"),
        ({"event": "spunding-fault", "fv": "BBT-201"}, "needs fv"),
        ({"event": "spunding-fault", "fv": "FV-105"}, "needs fv"),
        ({"event": "spunding-fault", "fv": 102}, "needs fv"),
        (
            {"event": "spunding-fault", "fv": "FV-102", "action": "stick"},
            "fail or clear",
        ),
        ({"event": "spunding-fault", "fv": "FV-102", "psig": 46}, "psig is 0 to 45"),
        ({"event": "spunding-fault", "fv": "FV-102", "psig": True}, "psig is 0 to 45"),
        ({"event": "spunding-fault", "fv": "FV-102", "psig": "30"}, "psig is 0 to 45"),
    ],
)
def test_event_validation(body: dict[str, object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        EventRequest.model_validate(body)


def test_events_are_accepted() -> None:
    for body in (
        {"event": "purge-fans", "action": "on"},
        {"event": "purge-fans", "action": "auto"},
        {"event": "spunding-fault", "fv": "FV-104"},
        {"event": "spunding-fault", "fv": "fv104"},
        {"event": "spunding-fault", "fv": "FV-101", "psig": 20.5},
        {"event": "spunding-fault", "fv": "FV-103", "action": "clear"},
        {"event": "purge-fans", "action": "off", "source": "luanti:whitecell"},
        {"event": "co2-release", "fv": "FV-102", "source": "luanti:whitecell"},
    ):
        EventRequest.model_validate(body)


@pytest.mark.parametrize("source", ["", "x" * 65, 7])
def test_source_is_a_short_name(source: object) -> None:
    with pytest.raises(ValueError, match="source is a name"):
        EventRequest.model_validate({"event": "purge-fans", "action": "on", "source": source})

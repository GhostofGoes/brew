"""Cellar federate logic against plantgen's generated HELICS lists."""

from __future__ import annotations

import json
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from cherrymountain_sim import __version__
from cherrymountain_sim.federate import CellarFederate, HelicsConfig, build

HELICS_JSON: Path = (
    Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "ci" / "helics.json"
)
#: Every variant and every site of the fleet: directories of plant/generated.
PLANTS: list[str] = ["ci", "lite", "full", "fleet/fr", "fleet/ep", "fleet/cs", "fleet/fc"]


@pytest.fixture
def config() -> HelicsConfig:
    """The committed ci variant HELICS config."""
    return HelicsConfig.load(HELICS_JSON)


@pytest.fixture
def fed(config: HelicsConfig) -> CellarFederate:
    """A cellar federate for the ci variant."""
    return CellarFederate(config.federates["cellar"])


def test_helics_not_needed_for_logic(fed: CellarFederate) -> None:
    """The federate logic imports without pyhelics (it is imported lazily)."""
    assert "cherrymountain_sim.federate" in sys.modules
    assert set(fed.cellar.fermenters) == {"FV101", "FV102", "FV103", "FV104"}


def test_the_package_has_one_version() -> None:
    """``pip show`` on a sim node reports ``cherrymountain_sim.__version__``."""
    toml = Path(__file__).parents[1] / "pyproject.toml"
    doc = tomllib.loads(toml.read_text(encoding="utf-8"))
    assert "version" not in doc["project"] and doc["project"]["dynamic"] == ["version"]
    attr = doc["tool"]["setuptools"]["dynamic"]["version"]["attr"]
    assert attr == "cherrymountain_sim.__version__" and __version__


def test_publishes_every_listed_key(fed: CellarFederate, config: HelicsConfig) -> None:
    """Values exist for every key rio-cellar subscribes to."""
    values = fed.values()
    raw = json.loads(HELICS_JSON.read_text(encoding="utf-8"))
    for key in raw["io_federates"]["rio-cellar"]["subscriptions"]:
        assert key in values
    assert "cellar/co2.vent_gps" in values and "cellar/clock.sim_hours" in values
    for pub in config.federates["cellar"].publications:
        v = values[pub.key]
        assert isinstance(v, bool) if pub.type == "boolean" else float(v) >= 0.0


def test_fv101_temperature_changes(fed: CellarFederate) -> None:
    """The e2e check needs a changing CEL.FV101.TT01.PV (2-decimal register)."""
    key = "cellar/fv101-side.temp_f"
    seen = set()
    for _ in range(30):
        fed.step(1.0)
        seen.add(round(float(fed.values()[key]), 2))
    assert len(seen) > 5
    assert all(60.0 < v < 72.0 for v in seen)


def test_writes_through_updates_endpoint(fed: CellarFederate) -> None:
    """ot-sim writes arrive as JSON lists; read-only points are rejected."""
    msg = json.dumps(
        [
            {"tag": "fv101-side.valve", "value": True},
            {"tag": "fv101.spund_sp_psia", "value": 24.1},
            {"tag": "fv101-side.temp_f", "value": 10.0},
        ]
    )
    assert fed.handle_message(msg) == ["fv101-side.valve", "fv101.spund_sp_psia"]
    values = fed.values()
    assert values["cellar/fv101-side.valve"] is True
    assert values["cellar/fv101-cone.valve"] is False
    assert values["cellar/fv101.spund_sp_psia"] == pytest.approx(24.1)
    assert fed.handle_message("not json") == []


def test_a_write_to_an_unlisted_tag_is_not_applied(config: HelicsConfig) -> None:
    """plantgen lists the points that a register writes. A message for another one, which
    the model could apply, changes nothing."""
    cfg = config.federates["cellar"]
    listed = [tag for tag in cfg.accepted_updates if tag != "fv101-side.valve"]
    assert len(listed) == len(cfg.accepted_updates) - 1
    fed = CellarFederate(cfg.model_copy(update={"accepted_updates": listed}))
    msg = [{"tag": f"fv101-{zone}.valve", "value": True} for zone in ("side", "cone")]
    assert fed.handle_message(json.dumps(msg)) == ["fv101-cone.valve"]
    assert fed.values()["cellar/fv101-side.valve"] is False
    assert fed.values()["cellar/fv101-cone.valve"] is True


def test_a_write_is_held_to_the_range_of_its_tag(config: HelicsConfig) -> None:
    """plantgen lists the range beside the accepted writes; a write past it reads
    back as the end of the range, and one without a range as it came."""
    ranges = {"fv101.spund_sp_psia": (0.0, 40.0)}
    fed = CellarFederate(config.federates["cellar"].model_copy(update={"update_ranges": ranges}))
    for written, held in ((655.35, 40.0), (24.1, 24.1), (0.0, 0.0), (-5.0, 0.0)):
        fed.write("fv101.spund_sp_psia", written)
        assert fed.values()["cellar/fv101.spund_sp_psia"] == held
        assert fed.cellar.fermenters["FV101"].spund_sp_psia == held
    fed.write("fv102.spund_sp_psia", 655.35)
    assert fed.values()["cellar/fv102.spund_sp_psia"] == 655.35


def test_open_valve_cools_zone(fed: CellarFederate) -> None:
    """Commanding the side glycol valve pulls the side zone down."""
    t0 = fed.cellar.fermenters["FV101"].zone_temp_f("side")
    fed.handle_message(json.dumps([{"tag": "fv101-side.valve", "value": True}]))
    for _ in range(600):
        fed.step(1.0)
    assert fed.cellar.fermenters["FV101"].zone_temp_f("side") < t0 - 0.5
    assert fed.cellar.glycol_load_kw > 5.0


def test_input_defaults_and_updates(fed: CellarFederate) -> None:
    """Absent federates fall back to defaults; subscriptions update the env."""
    env = fed.cellar.env
    assert env.glycol_supply_f == 28.0 and env.ambient_f == 68.0
    assert env.ambient_psia == pytest.approx(12.1, abs=0.01)  # 83.4 kPa
    fed.apply_input("utilities/glycol.supply_f", 34.0)
    assert env.glycol_supply_f == 34.0


def test_initial_state_from_config(fed: CellarFederate) -> None:
    """FV-103 is dry hopped mid-fermentation; FV-104 is near terminal."""
    fvs = fed.cellar.fermenters
    assert fvs["FV103"].state is not None and fvs["FV103"].state.hop_extract > 0
    assert fvs["FV104"].gravity_plato < 4.0
    assert fvs["FV101"].gravity_plato > fvs["FV102"].gravity_plato


@pytest.mark.parametrize("variant", PLANTS)
def test_the_vessels_start_as_the_design_says(variant: str) -> None:
    """The start table of DESIGN.md 9.4. The beer past its crash age fermented warm:
    its whole history was run at the crash temperature, which left 35 g/L of ethanol
    in a beer that has 49."""
    path = HELICS_JSON.parents[1] / variant / "helics.json"
    fed = CellarFederate(HelicsConfig.load(path).federates["cellar"])
    table = {"FV102": 13.0, "FV103": 3.45, "FV104": 3.25}
    for unit, plato in table.items():
        fv = fed.cellar.fermenters.get(unit)
        if fv is None or fv.state is None:
            continue
        assert fv.gravity_plato == pytest.approx(plato, abs=0.1)
        if fv.age_h > 240.0:
            assert fv.state.ethanol > 45.0
            # the recipe's 7.1 %. The kinetics' own ethanol would say 6.1 %.
            assert fed.truth()["fermenters"][unit]["abv"] == pytest.approx(7.1, abs=0.3)


def unread(given: dict[str, Any], used: dict[str, Any], path: str = "") -> Iterator[str]:
    """The settings of ``given`` that the settings model did not take."""
    for key, value in given.items():
        if key not in used:
            yield f"{path}{key}"
        elif isinstance(value, dict):
            yield from unread(value, used[key], f"{path}{key}.")


@pytest.mark.parametrize("variant", PLANTS)
def test_every_subscription_is_one_the_federate_knows(
    variant: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The cellar logged 'ignoring unknown input' each second for the MCC-1 bus, which
    its crew uses, and nobody finds a real warning among 86,000 a day."""
    config = HelicsConfig.load(HELICS_JSON.parents[1] / variant / "helics.json")
    for name, fcfg in config.federates.items():
        fed = build(config, name)
        for sub in fcfg.subscriptions:
            fed.apply_input(sub.key, "" if sub.type == "string" else 1.0)
    assert [r.getMessage() for r in caplog.records if "unknown" in r.getMessage()] == []


@pytest.mark.parametrize("variant", PLANTS)
def test_every_sim_setting_of_plant_yaml_is_one_the_federate_reads(variant: str) -> None:
    """A federate ignores a setting it does not know, because an older cm-sim image
    must run a newer helics.json. So a misspelled one leaves the model on its default,
    and only this test sees it."""
    config = HelicsConfig.load(HELICS_JSON.parents[1] / variant / "helics.json")
    for name, cfg in config.federates.items():
        settings: BaseModel = vars(build(config, name))["settings"]  # each has its own model
        assert not list(unread(cfg.sim, settings.model_dump())), name
        if cfg.sim:
            assert list(unread({**cfg.sim, "demand_traget_kw": 1}, settings.model_dump())) == ["demand_traget_kw"]

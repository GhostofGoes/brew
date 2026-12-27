"""The recipe file, and its way to the brewhouse (DESIGN.md 3.2)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_sim import recipe
from cherrymountain_sim.brewhouse import BrewhouseFederate, BrewhouseSettings
from cherrymountain_sim.federate import HelicsConfig, build

GENERATED: Path = (
    Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated"
)
#: The released BeerJSON schema, v1.0.2: its 20 files in one.
SCHEMA: Path = Path(__file__).with_name("beerjson-1.0.2.json")
KG_PER_LB: float = 0.45359237


def test_the_recipe_is_valid_beerjson() -> None:
    """Four fermentables had no yield and the yeast no amount, so a BeerJSON tool that
    validates its input refused the file."""
    jsonschema = pytest.importorskip("jsonschema")
    referencing = pytest.importorskip("referencing")
    from referencing.jsonschema import DRAFT7

    schemas: dict[str, Any] = json.loads(SCHEMA.read_text(encoding="utf-8"))["schemas"]
    registry = referencing.Registry().with_resources(
        [(s["$id"], DRAFT7.create_resource(s)) for s in schemas.values()]
    )
    validator = jsonschema.Draft7Validator(schemas["beer.json"], registry=registry)
    doc = json.loads(recipe.RECIPE_PATH.read_text(encoding="utf-8"))
    assert [e.message for e in validator.iter_errors(doc)] == []
    del doc["beerjson"]["recipes"][0]["ingredients"]["fermentable_additions"][0]["yield"]
    assert list(validator.iter_errors(doc)), "the validator reads the nested files"


def test_the_dry_hops_are_for_one_brew() -> None:
    """2 lb/bbl of the recipe's own 15 bbl batch: the amounts were for the 30 bbl that
    a fermenter takes from two brews, which made 4."""
    r = recipe.load()
    pounds = sum(h.grams for h in r.hops if h.use == "dry-hop") / 1000.0 / KG_PER_LB
    assert pounds / (r.batch_l / recipe.LITERS_PER_BBL) == pytest.approx(2.0, abs=0.02)


def test_the_built_in_copy_is_the_recipe() -> None:
    """The copy for a run without a recipe follows the file, all but the dry hops."""
    built_in, file = recipe.default(), recipe.load()
    assert built_in.name == file.name
    for field in (
        "batch_l", "og_plato", "fg_plato", "ibu_target", "pre_boil_l", "boil_minutes",
        "grain_kg", "mash_ratio_l_kg", "pitch_temp_c", "ferment_temp_c",
    ):
        assert getattr(built_in, field) == pytest.approx(getattr(file, field), rel=0.02), field
    assert [(s.name, s.minutes) for s in built_in.mash] == [(s.name, s.minutes) for s in file.mash]
    assert [s.temp_c for s in built_in.mash] == pytest.approx([s.temp_c for s in file.mash], abs=0.1)
    kettle = [h for h in file.hops if h.use != "dry-hop"]
    assert [(h.name, h.use, h.minutes) for h in built_in.hops] == [(h.name, h.use, h.minutes) for h in kettle]
    assert [h.alpha * h.grams for h in built_in.hops] == pytest.approx([h.alpha * h.grams for h in kettle])


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_the_federate_brews_the_recipe_that_helics_json_carries(variant: str) -> None:
    """An installed package has no recipe file: it brewed a built-in copy, whatever the
    file in the topology said, while the FUXA batch engine followed the file."""
    cfg = HelicsConfig.load(GENERATED / variant / "helics.json")
    fed = build(cfg, "brewhouse")
    assert isinstance(fed, BrewhouseFederate)
    assert fed.recipe == recipe.load()
    edited = cfg.federates["brewhouse"].model_copy(deep=True)
    edited.sim["beerjson"]["recipes"][0]["boil"]["boil_time"]["value"] = 90
    assert BrewhouseSettings.model_validate(edited.sim).load_recipe().boil_minutes == 90.0


def test_a_run_without_a_recipe_says_so(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="cherrymountain_sim.brewhouse")
    assert BrewhouseSettings().load_recipe() == recipe.default()
    assert "no recipe in helics.json" in caplog.text
    with pytest.raises(ValueError, match="no-such-beer"):
        BrewhouseSettings(recipe="no-such-beer").load_recipe()

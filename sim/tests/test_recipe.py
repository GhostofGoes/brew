"""The recipe file (DESIGN.md 3.2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_sim import recipe

#: The released BeerJSON schema, v1.0.2: its 21 files in one.
SCHEMA: Path = Path(__file__).with_name("beerjson-1.0.2.json")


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

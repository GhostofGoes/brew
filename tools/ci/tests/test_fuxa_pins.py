"""The integration test runs the FUXA release and the Modbus driver of the cm-fuxa image."""

from __future__ import annotations

import re
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[3]
IMAGE: str = (ROOT / "images" / "cm-fuxa.yml").read_text(encoding="utf-8")
SLICE: str = (ROOT / "tests" / "integration" / "ci_slice_docker.sh").read_text(encoding="utf-8")


def one(pattern: str, text: str) -> str:
    """The one value the pattern's group finds in the text."""
    (value,) = set(re.findall(pattern, text))
    return str(value)


def test_the_integration_test_runs_the_release_the_image_builds() -> None:
    """The image pins a commit and names its release in the comment above it."""
    release: str = one(r"The commit is the v([\d.]+) release tag", IMAGE)
    assert one(r"frangoteam/fuxa:([\d.]+)", SLICE) == release


def test_the_integration_test_installs_the_modbus_driver_of_the_image() -> None:
    assert one(r'"type":"Modbus","version":"([\d.]+)"', SLICE) == one(r"modbus-serial@([\d.]+)", IMAGE)

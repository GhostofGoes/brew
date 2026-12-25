"""The packages that the image configs (``images/cm-*.yml``) take from APT: which
versions two images must share."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

IMAGES: Path = Path(__file__).resolve().parents[3] / "images"
SPECS: dict[str, dict[str, Any]] = {
    path.stem: yaml.safe_load(path.read_text())["spec"] for path in sorted(IMAGES.glob("cm-*.yml"))
}


def test_both_docker_images_pin_the_same_docker() -> None:
    """An unpinned package takes the newest build of the day, and nobody notices which."""
    packages = ("docker-ce", "docker-ce-cli", "containerd.io", "docker-compose-plugin")
    found: dict[str, dict[str, str]] = {}
    for image, spec in SPECS.items():
        text = "\n".join(spec["scripts"].values())
        if "download.docker.com" not in text:
            continue
        variables = dict(re.findall(r"^([A-Z_]+)='?([^'\n]+)'?$", text, re.MULTILINE))
        found[image] = {
            name: variables[pin[1]] if (pin := re.search(rf'"{re.escape(name)}=\$([A-Z_]+)"', text)) else "not pinned"
            for name in packages
        }
    assert sorted(found) == ["cm-guacamole", "cm-malcolm"]
    assert found["cm-guacamole"] == found["cm-malcolm"]
    assert "not pinned" not in found["cm-malcolm"].values()

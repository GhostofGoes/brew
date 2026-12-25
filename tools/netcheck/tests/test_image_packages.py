"""The packages that the image configs (``images/cm-*.yml``) install: which versions
two images must share, and which fit the packages of this repository."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import yaml
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT: Path = Path(__file__).resolve().parents[3]
IMAGES: Path = ROOT / "images"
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


def test_the_sim_image_holds_versions_that_its_packages_accept() -> None:
    """The constraints of cm-sim against the ranges of sim/ and viz/. pip stops a build where the
    two disagree, and that build runs long after the commit that moved a range."""
    script: str = SPECS["cm-sim"]["scripts"]["INSTALL_SIM"]
    block = re.search(r"^cat > /tmp/constraints\.txt <<'EOF'\n(.+?)^EOF$", script, re.MULTILINE | re.DOTALL)
    assert block is not None
    held: dict[str, str] = dict(line.split("==") for line in block[1].split())
    sim, viz = (tomllib.loads((ROOT / name / "pyproject.toml").read_text())["project"] for name in ("sim", "viz"))
    wanted = sim["dependencies"] + sim["optional-dependencies"]["power"] + viz["dependencies"]
    for requirement in map(Requirement, [*wanted, f"helics=={re.findall(r'HELICS_VERSION=(.+)', script)[0]}"]):
        version = held[canonicalize_name(requirement.name)]
        assert requirement.specifier.contains(version), f"{requirement} does not accept {version}"

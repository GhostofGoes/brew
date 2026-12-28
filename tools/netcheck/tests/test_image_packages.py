"""The packages that the image configs (``images/cm-*.yml``) install: which versions
two images must share, and which fit the packages of this repository."""

from __future__ import annotations

import os
import re
import subprocess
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


def test_every_image_starts_with_the_update_pockets() -> None:
    """The upgrade comes before the other scripts, so it replaces no file that one of them edited."""
    first = {image: spec["script_order"][0] for image, spec in SPECS.items()}
    assert set(first.values()) == {"INSTALL_UPDATES"}, first
    assert len({spec["scripts"]["INSTALL_UPDATES"] for spec in SPECS.values()}) == 1, "keep the copies the same"


def test_the_update_script_adds_the_pockets_and_leaves_one_kernel(tmp_path: Path) -> None:
    """The script on a stand-in root, with an apt-get that only notes what it is asked."""
    for name in ("etc/apt/sources.list.d", "boot", "bin"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "etc/apt/sources.list").write_text(
        "deb http://us.archive.ubuntu.com/ubuntu noble main restricted universe multiverse\n"
    )
    (tmp_path / "etc/os-release").write_text("ID=ubuntu\nVERSION_CODENAME=noble\n")
    (tmp_path / "boot/vmlinuz-6.8.0-163-generic").touch()
    apt = tmp_path / "bin/apt-get"
    apt.write_text(f'#!/bin/sh\necho "$*" >> {tmp_path}/calls\n')
    apt.chmod(0o755)
    script = re.sub(r"(?<![\w/])/(etc|boot)\b", rf"{tmp_path}/\1", SPECS["cm-svc"]["scripts"]["INSTALL_UPDATES"])
    env = {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}"}

    def build() -> subprocess.CompletedProcess[str]:
        return subprocess.run(["sh", "-ec", script], env=env, capture_output=True, text=True, check=False)

    done = build()
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "etc/apt/sources.list.d/ubuntu.sources").read_text().splitlines()[1:4] == [
        "URIs: http://us.archive.ubuntu.com/ubuntu",
        "Suites: noble noble-updates noble-security",
        "Components: main restricted universe multiverse",
    ]
    calls = (tmp_path / "calls").read_text().splitlines()
    assert calls.index("update") < calls.index("dist-upgrade -y") < len(calls) - 1
    assert "deb " not in (tmp_path / "etc/apt/sources.list").read_text()
    # grub's step runs later, with the disks of the build host in sight
    assert [p.read_text() for p in (tmp_path / "etc/default/grub.d").iterdir()] == ["GRUB_DISABLE_OS_PROBER=true\n"]

    (tmp_path / "etc/apt/sources.list").write_text("deb http://us.archive.ubuntu.com/ubuntu noble main\n")
    (tmp_path / "boot/vmlinuz-6.8.0-31-generic").touch()
    assert build().returncode != 0, "two kernels must stop the build"


def test_the_docker_images_pin_the_same_docker() -> None:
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
    assert sorted(found) == ["cm-guacamole", "cm-malcolm", "cm-sensor"]
    assert found["cm-guacamole"] == found["cm-malcolm"] == found["cm-sensor"]
    assert "not pinned" not in found["cm-malcolm"].values()


def test_the_dev_container_has_the_versions_of_the_images() -> None:
    """The dev container runs FUXA's batch engine and the PLC compiler on the Node of the range,
    and its Docker CLI is not a distribution's own package, so it needs a pin as well."""
    dockerfile = (ROOT / ".devcontainer/Dockerfile").read_text()
    args = dict(re.findall(r"^ARG ([A-Z0-9_]+)=(\S+)$", dockerfile, re.MULTILINE))
    fuxa: str = SPECS["cm-fuxa"]["scripts"]["INSTALL_FUXA"]
    malcolm = "\n".join(SPECS["cm-malcolm"]["scripts"].values())
    assert f"\nNODE_VERSION={args['NODE_VERSION']}\n" in fuxa
    assert f"\nNODE_SHA256={args['NODE_SHA256_AMD64']}\n" in fuxa
    assert f"\nDOCKER_VERSION='{args['DOCKER_CLI_VERSION']}'\n" in malcolm
    assert '"docker-ce-cli=${DOCKER_CLI_VERSION}"' in dockerfile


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

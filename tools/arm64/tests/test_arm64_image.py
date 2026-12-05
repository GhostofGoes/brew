"""tools/arm64/arm64_image.py: arm64 builds of the image configs in images/.

The conversion rules run against the real ci configs, so a new arch-specific
line in one of them fails here before it fails a build.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT: Path = Path(__file__).resolve().parents[3]
SCRIPT: Path = ROOT / "tools" / "arm64" / "arm64_image.py"
sys.path.insert(0, str(SCRIPT.parent))

import arm64_image as ai  # noqa: E402

CI_IMAGES: list[str] = ["cm-sim", "cm-otsim", "cm-openplc", "cm-fuxa"]


def converted(name: str) -> str:
    return ai.convert_text(name, (ROOT / "images" / f"{name}.yml").read_text())


# --- convert: the config ----------------------------------------------------


def test_renames_config() -> None:
    assert yaml.safe_load(converted("cm-sim"))["metadata"]["name"] == "cm-sim-arm64"


def test_ports_mirror() -> None:
    assert yaml.safe_load(converted("cm-sim"))["spec"]["mirror"] == "http://ports.ubuntu.com/ubuntu-ports/"


def test_apt_architectures() -> None:
    text = converted("cm-sim")
    assert "Architectures: amd64" not in text
    assert text.count("Architectures: arm64") == 2


def test_fuxa_node_tarball() -> None:
    text = converted("cm-fuxa")
    assert "node-v$NODE_VERSION-linux-arm64.tar.xz" in text
    assert "NODE_SHA256=08bfbf538bad0e8cbb0269f0173cca28d705874a67a22f60b57d99dc99e30050" in text
    assert "linux-x64" not in text
    assert "69b09dba5c8dcb05c4e4273a4340db1005abeafe3927efda2bc5b249e80437ec" not in text


def test_fuxa_can_build_node_snap7() -> None:
    # node-snap7 has no arm64 prebuild, so npm compiles it, and its gyp imports
    # distutils, which Python 3.12 only has through setuptools.
    text = converted("cm-fuxa")
    assert "git xz-utils python3 python3-setuptools build-essential libsqlite3-dev" in text


def test_guard_names_line() -> None:
    text = (ROOT / "images" / "cm-sim.yml").read_text()
    text += "      curl -fsSL -o /tmp/x.deb https://example.org/foo_amd64.deb\n"
    with pytest.raises(ai.ArchLeft, match=r"cm-x.*foo_amd64\.deb"):
        ai.convert_text("cm-x", text)


@pytest.mark.parametrize("name", CI_IMAGES)
def test_ci_images_convert(name: str) -> None:
    assert yaml.safe_load(converted(name))["metadata"]["name"] == f"{name}-arm64"


def test_ferrofire_downloads() -> None:
    """The ferrofire variant's own image: rustup and HELICS for aarch64, with their pins."""
    text = converted("cm-ferrofire")
    assert yaml.safe_load(text)["metadata"]["name"] == "cm-ferrofire-arm64"
    assert "rustup/archive/$RUSTUP_VERSION/aarch64-unknown-linux-gnu/rustup-init" in text
    assert "RUSTUP_SHA256=e3853c5a252fca15252d07cb23a1bdd9377a8c6f3efa01531109281ae47f841c" in text
    assert "Helics-shared-$HELICS_VERSION-Linux-aarch64.tar.gz" in text
    assert "HELICS_SHA256=32e8fbf63525c6f00ff580bd6281fa5372683ca8194dd328f1a0c3a0c01a1120" in text


def test_cli_leaves_source(tmp_path: Path) -> None:
    src = ROOT / "images" / "cm-sim.yml"
    before = src.read_bytes()
    out = tmp_path / "cm-sim-arm64.yml"
    assert ai.main(["convert", str(src), str(out)]) == 0
    assert src.read_bytes() == before
    assert yaml.safe_load(out.read_text())["metadata"]["name"] == "cm-sim-arm64"


# --- uefi: the image build --------------------------------------------------

# What `phenix image build --dry-run` wrote for cm-sim-arm64 (phenix 6cc94b2):
# msdos with one root partition and grub bios.
VMDB: Path = Path(__file__).parent / "fixtures" / "cm-sim.vmdb"


def test_gpt_and_esp() -> None:
    steps = yaml.safe_load(ai.uefi_text(VMDB.read_text()))["steps"]
    assert {"mklabel": "gpt", "device": "{{ output }}"} in steps
    parts = [s for s in steps if "mkpart" in s]
    assert [(p["tag"], p["start"], p["end"]) for p in parts] == [("efi", "1M", "257M"), ("root", "257M", "100%")]
    assert {"mkfs": "vfat", "partition": "efi"} in steps
    assert {"mount": "efi", "mount-on": "root", "dirname": "/boot/efi"} in steps
    assert {"grub": "uefi", "tag": "root", "efi": "efi"} in steps


def test_esp_mounted_after_debootstrap() -> None:
    text = ai.uefi_text(VMDB.read_text())
    assert text.index("mkfs: vfat") < text.index("mkfs: ext4")
    assert text.index("debootstrap") < text.index("mount: efi") < text.index("virtual-filesystems")


def test_uefi_idempotent() -> None:
    once = ai.uefi_text(VMDB.read_text())
    assert ai.uefi_text(once) == once


def test_uefi_mismatch_names_step() -> None:
    text = VMDB.read_text().replace("  - grub: bios\n", "  - grub: something-else\n")
    with pytest.raises(ai.VmdbMismatch, match="grub: bios"):
        ai.uefi_text(text)


def test_cli_patches_in_place(tmp_path: Path) -> None:
    vmdb = tmp_path / "cm-sim-arm64.vmdb"
    vmdb.write_text(VMDB.read_text())
    assert ai.main(["uefi", str(vmdb)]) == 0
    assert "grub: uefi" in vmdb.read_text()

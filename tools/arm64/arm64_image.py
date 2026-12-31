"""arm64 builds of the image configs in images/.

    python tools/arm64/arm64_image.py convert <images/NAME.yml> <out.yml>
    python tools/arm64/arm64_image.py uefi <NAME-arm64.vmdb>

convert writes NAME-arm64, the same image for arm64: the Ubuntu ports mirror,
arm64 in the apt sources that pin an architecture, and the per-image
substitutions below. It fails, naming the image and the line, when an
architecture name is left, so a new arch-specific line in a config breaks the
arm64 build instead of building an image that fails at boot. The config in
images/ is never changed.

uefi rewrites, in place, the vmdb2 file that `phenix image build --dry-run`
writes: an msdos disk with one root partition and grub for BIOS becomes a GPT
disk with an EFI system partition (1M-257M) and grub for UEFI, which the arm64
virt machine boots with AAVMF. The root filesystem is partition 2 afterwards.
It fails, naming the step, when the vmdb is not the layout it expects.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

RULES: list[tuple[str, str]] = [
    ("mirror: http://us.archive.ubuntu.com/ubuntu/", "mirror: http://ports.ubuntu.com/ubuntu-ports/"),
    ("Architectures: amd64", "Architectures: arm64"),
]

# Downloads that name their architecture, per image.
PER_IMAGE: dict[str, list[tuple[str, str]]] = {
    "cm-fuxa": [
        ("linux-x64.tar.xz", "linux-arm64.tar.xz"),
        # node-snap7 has no arm64 prebuild, so npm compiles it; its gyp imports distutils,
        # which Python 3.12 only has through setuptools.
        (
            "git xz-utils python3 build-essential libsqlite3-dev",
            "git xz-utils python3 python3-setuptools build-essential libsqlite3-dev",
        ),
        # https://nodejs.org/dist/v22.24.0/SHASUMS256.txt, node-v22.24.0-linux-arm64.tar.xz
        (
            "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2",
            "2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152",
        ),
    ],
    "cm-ferrofire": [
        ("x86_64-unknown-linux-gnu/rustup-init", "aarch64-unknown-linux-gnu/rustup-init"),
        # https://static.rust-lang.org/rustup/archive/1.28.2/aarch64-unknown-linux-gnu/rustup-init.sha256
        (
            "20a06e644b0d9bd2fbdbfd52d42540bdde820ea7df86e92e533c073da0cdd43c",
            "e3853c5a252fca15252d07cb23a1bdd9377a8c6f3efa01531109281ae47f841c",
        ),
        ("Linux-x86_64.tar.gz", "Linux-aarch64.tar.gz"),
        # The aarch64 pin of ferrofire's infra/docker/Dockerfile (Helics-shared-3.7.1-Linux-aarch64.tar.gz).
        (
            "6f4ad54f1330ecdec951661be7c3851fa055febdf7cb9e6d3753cbff9b4d1a8d",
            "32e8fbf63525c6f00ff580bd6281fa5372683ca8194dd328f1a0c3a0c01a1120",
        ),
    ],
}

# Letters and digits only around it: deb file names write foo_amd64.deb.
ARCH: re.Pattern[str] = re.compile(r"(?<![A-Za-z0-9])(amd64|x86_64|x64|i386)(?![A-Za-z0-9])")


class ArchLeft(Exception):
    """An architecture name is still in the converted config."""


def convert_text(name: str, text: str) -> str:
    """The arm64 config NAME-arm64 for the config text of image NAME."""
    for old, new in [*RULES, *PER_IMAGE.get(name, [])]:
        text = text.replace(old, new)
    left = [line.strip() for line in text.splitlines() if ARCH.search(line)]
    if left:
        raise ArchLeft(f"{name}: architecture name left in: {left[0]}")
    config = yaml.safe_load(text)
    old_name = config["metadata"]["name"]
    return re.sub(rf"(?m)^(  name: ){re.escape(old_name)}$", rf"\g<1>{old_name}-arm64", text, count=1)


ESP: str = """\
  - mkpart: primary
    device: "{{ output }}"
    start: 1M
    end: 257M
    tag: efi
  - mkpart: primary
    device: "{{ output }}"
    start: 257M
    end: 100%
    tag: root
"""

# (the step it changes, pattern, replacement), in vmdb order
UEFI: list[tuple[str, str, str]] = [
    ("mklabel: msdos", r"mklabel: msdos", "mklabel: gpt"),
    (
        "mkpart root 1M-100%",
        r'  - mkpart: primary\n    device: "\{\{ output \}\}"\n    start: 1M\n    end: 100%\n    tag: root\n',
        ESP,
    ),
    ("mkfs: ext4 root", r"(  - mkfs: ext4\n    partition: root\n)", "  - mkfs: vfat\n    partition: efi\n\\1"),
    # the ESP is mounted after debootstrap, which needs an empty target
    (
        "virtual-filesystems: root",
        r"(  - virtual-filesystems: root\n)",
        "  - mount: efi\n    mount-on: root\n    dirname: /boot/efi\n\\1",
    ),
    ("grub: bios", r"  - grub: bios\n    tag: root\n", "  - grub: uefi\n    tag: root\n    efi: efi\n"),
]


class VmdbMismatch(Exception):
    """The vmdb does not have a step uefi rewrites."""


def uefi_text(vmdb: str) -> str:
    """The vmdb for a UEFI boot; a vmdb it already rewrote is returned as it is."""
    if "tag: efi" in vmdb:
        return vmdb
    for step, pattern, replacement in UEFI:
        vmdb, n = re.subn(pattern, replacement, vmdb, count=1)
        if n != 1:
            raise VmdbMismatch(f"vmdb has no step {step!r} to rewrite for UEFI")
    return vmdb


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "convert":
        src, out = Path(argv[1]), Path(argv[2])
        out.write_text(convert_text(src.stem, src.read_text()))
        return 0
    if len(argv) == 2 and argv[0] == "uefi":
        vmdb = Path(argv[1])
        vmdb.write_text(uefi_text(vmdb.read_text()))
        return 0
    sys.stderr.write(__doc__ or "")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

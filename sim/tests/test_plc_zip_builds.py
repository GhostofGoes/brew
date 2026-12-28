"""The committed OpenPLC program ZIPs are what ``build_zip.sh`` builds from the sources.

``sync.py --check`` compares the ST program and the configs with the ones in each ZIP.
This also compiles the program, so it sees a ZIP that was built with another strucpp, or
with other build scripts. It needs the toolchain that :mod:`st_engine` describes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import st_engine

ZIPS: Path = st_engine.REPO / "topology" / "phenix-injects" / "openplc"
#: The ci variant's one program has a builder of its own.
BUILDS: list[list[str]] = [
    ["plc/plc-cellar/build_zip.sh"],
    *(
        ["plc/common/build_zip.sh", path.stem, "--variant", path.parent.name]
        for path in sorted(ZIPS.glob("*/*.zip"))
    ),
]


def test_every_zip_has_a_build() -> None:
    assert len(BUILDS) == len(list(ZIPS.rglob("*.zip")))


@pytest.mark.parametrize("build", BUILDS, ids=lambda build: "-".join(build[1::2]) or "ci")
def test_the_committed_zip_is_a_fresh_build(build: list[str]) -> None:
    if gap := st_engine.toolchain_gap():
        pytest.skip(f"compiled ST unavailable: {gap}")
    result = subprocess.run(
        ["bash", *build, "--check"],
        cwd=st_engine.REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

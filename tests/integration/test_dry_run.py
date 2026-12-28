"""dry_run.sh with a stub docker: what it does before the first container starts."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

SCRIPT: Path = Path(__file__).resolve().parent / "dry_run.sh"
ROOT: Path = SCRIPT.parents[2]
#: The commit of phenix-apps that the tests of the range's apps run against.
PINNED: str = re.findall(r"sceptre-phenix-apps@([0-9a-f]{40})#", (ROOT / "prek.toml").read_text())[0]


def dry_run(tmp_path: Path, apps_commit: str = PINNED, **settings: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run the script until its first ``docker run``, which fails, and return the calls
    of docker. The phenix image says that it has ``apps_commit`` of phenix-apps."""
    calls: Path = tmp_path / "calls"
    stub: Path = tmp_path / "docker"
    label: str = f"github.com/GhostofGoes/sceptre-phenix-apps@{apps_commit}"
    stub.write_text(f'#!/bin/sh\necho "$*" >>{calls}\n[ "$1 $2" != "image inspect" ] || echo "{label}"\n[ "$1" != run ]\n')
    stub.chmod(0o755)
    env: dict[str, str] = {
        **{k: v for k, v in os.environ.items() if not k.startswith("CM_")},
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "CM_PREFIX": "t",
        **settings,
    }
    done = subprocess.run(["bash", str(SCRIPT), "ci"], env=env, capture_output=True, text=True, check=False)
    assert "FAILED" in done.stdout, done.stderr
    return done, calls.read_text().splitlines()


def test_the_containers_of_an_earlier_run_do_not_stop_the_next(tmp_path: Path) -> None:
    """CM_KEEP=1 and a killed run leave containers with the names of the next run, which
    built its images for minutes and then failed on them."""
    _, made = dry_run(tmp_path, CM_KEEP="1")
    first_run: int = next(i for i, call in enumerate(made) if call.startswith("run "))
    assert made.index("rm -f t-phenix t-minimega") < first_run
    assert made.index("volume rm t-minimega t-images") < first_run


def test_an_image_with_another_phenix_apps_is_refused(tmp_path: Path) -> None:
    """The tests of the range's apps would then say nothing about the image that the
    range runs. An image or a commit that the caller names is taken as it is."""
    other: str = "0" * 40
    done, made = dry_run(tmp_path, other)
    assert f"prek.toml pins {PINNED}" in done.stderr
    assert not any(call.startswith(("build ", "run ")) for call in made)
    for settings in ({"CM_PHENIX_IMAGE": "mine"}, {"CM_APPS_COMMIT": other}):
        _, made = dry_run(tmp_path, other, **settings)
        assert any(call.startswith("run ") for call in made), settings


def test_the_guide_starts_the_minimega_of_the_dry_run() -> None:
    pin = re.search(r"^MINIMEGA_IMAGE=(\S+@sha256:[0-9a-f]{64})$", SCRIPT.read_text(), re.MULTILINE)
    assert pin is not None
    assert f"MINIMEGA_IMAGE={pin[1]}" in (ROOT / "docs" / "get-started" / "install.md").read_text()

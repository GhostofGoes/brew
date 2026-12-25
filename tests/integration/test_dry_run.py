"""dry_run.sh with a stub docker: what it does before the first container starts."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRIPT: Path = Path(__file__).resolve().parent / "dry_run.sh"


def test_the_containers_of_an_earlier_run_do_not_stop_the_next(tmp_path: Path) -> None:
    """CM_KEEP=1 and a killed run leave containers with the names of the next run, which
    built its images for minutes and then failed on them."""
    calls: Path = tmp_path / "calls"
    stub: Path = tmp_path / "docker"
    # No container starts, so the script ends at the first `docker run`.
    stub.write_text(f'#!/bin/sh\necho "$*" >>{calls}\n[ "$1" != run ]\n')
    stub.chmod(0o755)
    env: dict[str, str] = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "CM_PREFIX": "t",
        "CM_KEEP": "1",
    }
    env.pop("CM_EXTRA_CA", None)
    done = subprocess.run(["bash", str(SCRIPT), "ci"], env=env, capture_output=True, text=True, check=False)
    assert "FAILED" in done.stdout, done.stderr
    made: list[str] = calls.read_text().splitlines()
    first_run: int = next(i for i, call in enumerate(made) if call.startswith("run "))
    assert made.index("rm -f t-phenix t-minimega") < first_run
    assert made.index("volume rm t-minimega t-images") < first_run

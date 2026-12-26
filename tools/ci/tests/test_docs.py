"""The commands that the documents give fit the tools that they run."""

from __future__ import annotations

import re
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[3]


def test_the_readme_runs_the_generators_in_the_order_of_their_inputs() -> None:
    """plantgen reads phenix-wan.yml, which wangen writes, and sync.py copies what both and the FUXA build write."""
    section: str = (ROOT / "README.md").read_text(encoding="utf-8").split("\n## Regenerate and test\n")[1]
    commands: str = section.split("```shell\n")[1].split("```")[0]
    assert re.findall(r"python (?:-m )?(wangen|plantgen|sync\.py|topology/fuxa/build_project\.py)", commands) == [
        "wangen",
        "plantgen",
        "sync.py",
        "topology/fuxa/build_project.py",
        "sync.py",
    ]

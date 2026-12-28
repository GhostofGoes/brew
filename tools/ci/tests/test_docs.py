"""The commands that the documents give fit the tools that they run."""

from __future__ import annotations

import re
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[3]


def test_the_page_runs_the_generators_in_the_order_of_their_inputs() -> None:
    """plantgen reads phenix-wan.yml, which wangen writes, and sync.py copies what both and the FUXA build write."""
    section: str = (ROOT / "docs" / "development" / "regenerate.md").read_text(encoding="utf-8").split("\n## Regenerate\n")[1]
    commands: str = section.split("```shell\n")[1].split("```")[0]
    assert re.findall(r"python (?:-m )?(wangen|plantgen|sync\.py|topology/fuxa/build_project\.py)", commands) == [
        "wangen",
        "plantgen",
        "sync.py",
        "topology/fuxa/build_project.py",
        "sync.py",
    ]


def test_the_guide_installs_the_pydantic_that_plantgen_needs() -> None:
    guide: str = (ROOT / "docs" / "multisite" / "run.md").read_text(encoding="utf-8")
    project: str = (ROOT / "topology/tools/plantgen/pyproject.toml").read_text(encoding="utf-8")
    (installed,) = re.findall(r"brew-venv/bin/pip install 'pydantic>=([\d.]+)'", guide)
    (named,) = re.findall(r"with `pydantic` ([\d.]+) or later", guide)
    (needed,) = re.findall(r'"pydantic>=([\d.]+)"', project)
    assert installed == named == needed

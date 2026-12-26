"""Write the wan variant's phenix files, or check that the committed ones are current.

  python -m wangen            write the files
  python -m wangen --check    exit 1 when a file differs from what wan.yaml gives
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Final

from wangen import model, phenix

#: The repository root.
ROOT: Final[Path] = Path(__file__).resolve().parents[3]
WAN: Path = model.DEFAULT_PATH
OUTPUTS: Final[dict[str, Path]] = {
    "topology": ROOT / "topology" / "phenix-configs" / "topology-wan.yml",
    "scenario": ROOT / "topology" / "phenix-configs" / "scenario-wan.yml",
    "workflow": ROOT / "topology" / "phenix-wan.yml",
}


def rendered() -> dict[Path, str]:
    """What the loaded model gives for each file. A model that one of them refuses gives none."""
    try:
        return {path: phenix.render(kind) for kind, path in OUTPUTS.items()}
    except model.WanError as ex:
        raise model.WanError(f"{WAN.name}: {ex}") from ex


def stale() -> list[Path]:
    """The output files that differ from what the loaded model gives."""
    return [
        path for path, text in rendered().items() if not path.is_file() or path.read_text(encoding="utf-8") != text
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wangen", description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare the committed files, and write nothing")
    args = parser.parse_args(argv)
    try:
        return run(check=args.check)
    except model.WanError as ex:
        print(f"wangen: {ex}", file=sys.stderr)
        return 1


def run(*, check: bool) -> int:
    """Write the files, or compare them."""
    model.load(WAN)
    if check:
        differ = stale()
        for path in differ:
            print(f"{path.relative_to(ROOT)} is not current: run `python -m wangen` in tools/wangen", file=sys.stderr)
        return 1 if differ else 0
    for path, text in rendered().items():
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0

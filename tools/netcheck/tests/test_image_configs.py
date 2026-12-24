"""The image configs (``images/cm-*.yml``), as far as they can be checked unbuilt.

A build takes about 20 minutes and boots nothing, so a mistake in what a script
writes into the image shows only on a running range. These tests hold what went
wrong once.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "lint"))

import check_units  # noqa: E402
from image_scripts import Unit, embedded_units  # noqa: E402

CONFIGS: list[Path] = sorted((ROOT / "images").glob("cm-*.yml"))


# --- the unit lint reads drop-ins --------------------------------------------

DROP_IN: str = """    INSTALL_X: |
      install -d -m 0755 /etc/systemd/system/opensearch.service.d
      cat > /etc/systemd/system/opensearch.service.d/10-cm.conf <<'EOF'
      [Unit]
      ConditionPathExists=/etc/cherrymountain/ground-truth.env
      [Service]
      TimeoutStartSec=300
      EOF
"""


def _config(tmp_path: Path, scripts: str) -> Path:
    path: Path = tmp_path / "cm-x.yml"
    path.write_text(f"kind: Image\nspec:\n  script_order: [INSTALL_X]\n  scripts:\n{scripts}")
    return path


def test_the_lint_finds_the_drop_ins_of_the_real_configs() -> None:
    found: list[str] = [unit.name for config in CONFIGS for unit in embedded_units(config) if ".d/" in unit.name]
    assert sorted(name.partition("/")[0] for name in found) == [
        "grafana-server.service.d",  # cm-historian
        "grafana-server.service.d",  # cm-sim
        "opensearch.service.d",
    ]


def test_a_drop_in_has_its_place_in_the_file(tmp_path: Path) -> None:
    path: Path = _config(tmp_path, DROP_IN)
    unit: Unit
    (unit,) = embedded_units(path)
    assert unit.name == "opensearch.service.d/10-cm.conf"
    assert path.read_text().splitlines()[unit.first_line - 1].strip() == "[Unit]"


@pytest.mark.skipif(
    shutil.which("systemd-analyze") is None and not os.environ.get("CI"), reason="systemd-analyze is not installed"
)
def test_the_lint_reports_a_misspelled_key_of_a_drop_in(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert check_units.main([str(_config(tmp_path, DROP_IN))]) == 0
    capsys.readouterr()
    for key in ("ConditionPathExists", "TimeoutStartSec"):
        wrong: str = DROP_IN.replace(key, key[:-1])
        assert check_units.main([str(_config(tmp_path, wrong))]) == 1, key
        assert key[:-1] in capsys.readouterr().out

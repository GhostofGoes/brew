"""tools/ci/check_image_defaults.py: the phenix defaults in the image configs.

The comparison with phenix itself needs its source, so the Images workflow makes
it. Here the parser and the comparison run on a small example, and the real
configs are compared with each other: they all copy the same defaults.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "ci"))

import check_image_defaults as cd  # noqa: E402

CONFIGS: list[Path] = sorted((ROOT / "images").glob("cm-*.yml"))

CONSTANTS: str = """package image

const PostbuildNoRootPasswd = `
# --- No Root Password ---
passwd -d root
`

const PostbuildPhenixBase = `
cat > /etc/x <<EOF
[Service]
User=root

EOF
for file in *; do
\techo \\$file
done
`

var DefaultPackages = []string{"curl"}
"""

CONFIG: str = """spec:
  scripts:
    INSTALL_X: |
      apt-get update
    POSTBUILD_NO_ROOT_PASSWD: |
      # --- No Root Password ---
      passwd -d root
    POSTBUILD_PHENIX_BASE: |
      cat > /etc/x <<EOF
      [Service]
      User=root

      EOF
      for file in *; do
      \techo \\$file
      done
  size: 8G
"""


def _run(tmp_path: Path, config: str) -> int:
    (tmp_path / "constants.go").write_text(CONSTANTS)
    (tmp_path / "cm-x.yml").write_text(config)
    return cd.main([str(tmp_path / "constants.go"), str(tmp_path / "cm-x.yml")])


def test_a_verbatim_copy_passes(tmp_path: Path) -> None:
    assert _run(tmp_path, CONFIG) == 0


def test_a_copy_without_a_line_of_the_default_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(tmp_path, CONFIG.replace("      User=root\n", "")) == 1
    out: str = capsys.readouterr().out
    assert "POSTBUILD_PHENIX_BASE: the copy differs from phenix" in out
    assert "+User=root" in out
    assert "POSTBUILD_NO_ROOT_PASSWD" not in out


def test_a_script_that_phenix_does_not_have_is_reported(tmp_path: Path) -> None:
    assert _run(tmp_path, CONFIG.replace("POSTBUILD_NO_ROOT_PASSWD", "POSTBUILD_OTHER")) == 1


def test_a_config_whose_copies_cannot_be_found_is_reported(tmp_path: Path) -> None:
    assert _run(tmp_path, "spec:\n  scripts: {}\n") == 1


def test_the_real_configs_copy_the_same_defaults() -> None:
    first: dict[str, str] = {}
    for path in CONFIGS:
        copies: dict[str, str] = cd.copied_defaults(path.read_text(encoding="utf-8"))
        assert {"POSTBUILD_PHENIX_BASE", "POSTBUILD_NO_ROOT_PASSWD"} <= set(copies), path.name
        for name, copy in copies.items():
            assert copy == first.setdefault(name, copy), f"{path.name}: {name} differs from the other configs"
    # phenix starts miniccc as root with HOME set since October 2026.
    assert "User=root\nEnvironment=HOME=/root\n" in first["POSTBUILD_PHENIX_BASE"]
    # And a VM that was reset boots without 30 seconds at the menu of grub since December 2026.
    assert "\necho 'GRUB_RECORDFAIL_TIMEOUT=0' > /etc/default/grub.d/phenix.cfg" in first["POSTBUILD_PHENIX_BASE"]


def test_the_images_workflow_makes_the_comparison() -> None:
    workflow: str = (ROOT / ".github" / "workflows" / "images.yml").read_text(encoding="utf-8")
    build: str = workflow.split("\n  build:\n", 1)[1]
    assert "tools/ci/check_image_defaults.py phenix/src/go/api/image/constants.go" in build
    sparse: list[str] = build.split("sparse-checkout: |", 1)[1].split("persist-credentials", 1)[0].split()
    assert "tools/ci" in sparse

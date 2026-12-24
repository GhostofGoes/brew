"""The image configs (``images/cm-*.yml``), as far as they can be checked unbuilt.

A build takes about 20 minutes and boots nothing, so a mistake in what a script
writes into the image shows only on a running range. These tests hold what went
wrong once.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "lint"))

import check_units  # noqa: E402
from image_scripts import Unit, embedded_units, own_scripts  # noqa: E402

CONFIGS: list[Path] = sorted((ROOT / "images").glob("cm-*.yml"))
EWS: Path = ROOT / "images" / "cm-ews.yml"

#: How electron-builder's AppRun finds its directory and starts the program.
APPRUN: str = """#!/bin/bash
set -e
if [ -z "$APPDIR" ] ; then
  path="$(dirname "$(readlink -f "$0")")"
  while [[ "$path" != "" && ! -e "$path/$1" ]]; do
    path=${path%/*}
  done
  APPDIR="$path"
fi
exec "$APPDIR/open-plc-editor" "$@"
"""


def _script(config: Path) -> str:
    """The scripts of a config that are ours, without the comment lines."""
    text: str = "\n".join(script.text for script in own_scripts(config))
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _heredoc(text: str, target: str) -> str:
    """What a script writes into ``target`` with a heredoc."""
    match: re.Match[str] | None = re.search(
        rf"^cat > {re.escape(target)} <<'EOF'\n(.*?)^EOF$", text, re.MULTILINE | re.DOTALL
    )
    assert match is not None, f"no heredoc writes {target}"
    return match[1]


# --- cm-ews: the OpenPLC Editor and the browser ------------------------------


def test_the_editor_launcher_starts_the_unpacked_program(tmp_path: Path) -> None:
    """Without APPDIR, AppRun looked for a file --no-sandbox and started nothing."""
    editor: Path = tmp_path / "openplc-editor"
    editor.mkdir()
    launcher: Path = tmp_path / "launcher"
    text: str = "\n".join(script.text for script in own_scripts(EWS))
    launcher.write_text(
        _heredoc(text, "/usr/local/bin/openplc-editor").replace("/opt/openplc-editor", str(editor))
    )
    (editor / "AppRun").write_text(APPRUN)
    (editor / "open-plc-editor").write_text('#!/bin/sh\necho "started: $*"\n')
    for path in (launcher, editor / "AppRun", editor / "open-plc-editor"):
        path.chmod(0o755)
    environ: dict[str, str] = {k: v for k, v in os.environ.items() if k != "APPDIR"}
    done = subprocess.run(
        [str(launcher), "project.json"], capture_output=True, text=True, check=False, env=environ
    )
    assert (done.returncode, done.stdout) == (0, "started: --no-sandbox project.json\n"), done.stderr


def test_an_unpacked_appimage_is_readable_for_every_account() -> None:
    """--appimage-extract makes its directories 0700; the technicians are not root."""
    unpacked: int = 0
    for config in CONFIGS:
        text: str = _script(config)
        for match in re.finditer(r"--appimage-extract.*?^mv \S+ (\S+)$", text, re.MULTILINE | re.DOTALL):
            unpacked += 1
            assert f"\nchmod -R a+rX {match[1]}\n" in text[match.end() :], f"{config.name}: {match[1]}"
    assert unpacked, "no config unpacks an AppImage"


def test_the_default_browser_of_the_ews_is_chromium() -> None:
    """noble's firefox and thunderbird are stubs for snaps that the image lacks."""
    text: str = _script(EWS)
    assert re.search(r"^apt-get purge -y firefox thunderbird$", text, re.MULTILINE)
    assert "WebBrowser=chromium" in text
    for defaults in ("/etc/xdg/xfce4/helpers.rc", "/etc/xdg/xdg-xubuntu/xfce4/helpers.rc"):
        assert defaults in text
    assert "x-www-browser gnome-www-browser" in text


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

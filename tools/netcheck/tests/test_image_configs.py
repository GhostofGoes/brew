"""The image configs (``images/cm-*.yml``), as far as they can be checked unbuilt.

A build takes about 20 minutes and boots nothing, so a mistake in what a script
writes into the image shows only on a running range. These tests hold what went
wrong once: the OpenPLC Editor's launcher, the default browser, packages that
pip picks by itself, root's SSH login, and drop-ins that the unit lint did not
read. They also hold the ot-sim of the integration test to the one of the image.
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
from image_scripts import Unit, embedded_units, load_image, own_scripts  # noqa: E402

CONFIGS: list[Path] = sorted((ROOT / "images").glob("cm-*.yml"))
EWS: Path = ROOT / "images" / "cm-ews.yml"

#: How electron-builder's AppRun found its directory and started the program up to Editor
#: 4.3.5. The one of 4.4.1 looks for a file named AppRun, so this is the harder case.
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
    assert (done.returncode, done.stdout) == (0, "started: --no-sandbox project.json\n"), (
        done.stderr
    )


def test_an_unpacked_appimage_is_readable_for_every_account() -> None:
    """--appimage-extract makes its directories 0700; the technicians are not root."""
    unpacked: int = 0
    for config in CONFIGS:
        text: str = _script(config)
        for match in re.finditer(
            r"--appimage-extract.*?^mv \S+ (\S+)$", text, re.MULTILINE | re.DOTALL
        ):
            unpacked += 1
            assert f"\nchmod -R a+rX {match[1]}\n" in text[match.end() :], (
                f"{config.name}: {match[1]}"
            )
    assert unpacked, "no config unpacks an AppImage"


def test_the_default_browser_of_the_ews_is_chromium() -> None:
    """noble's firefox and thunderbird are stubs for snaps that the image lacks."""
    text: str = _script(EWS)
    assert re.search(r"^apt-get purge -y firefox thunderbird$", text, re.MULTILINE)
    assert "WebBrowser=chromium" in text
    for defaults in ("/etc/xdg/xfce4/helpers.rc", "/etc/xdg/xdg-xubuntu/xfce4/helpers.rc"):
        assert defaults in text
    assert "x-www-browser gnome-www-browser" in text


# --- sshd: no image lets root in over the network -----------------------------


def test_no_image_lets_root_or_an_empty_password_in_over_ssh() -> None:
    """The phenix default makes root's password empty and opens root's SSH login, and no
    firewall is between two hosts of one zone: a technician on the EWS was one
    `ssh root@10.20.30.10` away from the SCADA server."""
    servers: list[Path] = [config for config in CONFIGS if "openssh-server" in load_image(config).spec.packages]
    assert servers
    plain: set[str] = set()
    for config in servers:
        spec = load_image(config).spec
        assert "INSTALL_SSHD_HARDENING" in spec.script_order, f"{config.name}: root can sign in over SSH"
        script: str = spec.scripts["INSTALL_SSHD_HARDENING"]
        settings: list[str] = _heredoc(script, "/etc/ssh/sshd_config.d/00-cm-hardening.conf").splitlines()
        assert {"PermitRootLogin no", "PermitEmptyPasswords no"} <= set(settings), config.name
        if config.stem not in {"cm-ews", "cm-guacamole", "cm-wireguard"}:  # the vendor path has more settings
            plain.add(script)
    assert len(plain) == 1, "keep the copies the same"


# --- cm-otsim: the same ot-sim everywhere ------------------------------------


def _patches(text: str) -> list[tuple[str, str]]:
    """Each patch without context lines, with what the script does up to it."""
    found: list[tuple[str, str]] = []
    for match in re.finditer(r"apply --unidiff-zero <<'EOF'\n(.*?)^EOF$", text, re.MULTILINE | re.DOTALL):
        found.append((text[: match.start()], match[1]))
    return found


@pytest.mark.parametrize("config", CONFIGS, ids=lambda p: p.stem)
def test_a_patch_without_context_goes_into_the_file_it_was_made_for(config: Path) -> None:
    """git puts such a patch into any file that is long enough, at the lines the patch
    names. A file with two more lines at the top then builds, and does something else."""
    for before, patch in _patches(_script(config)):
        files: list[str] = re.findall(r"^\+\+\+ b/(\S+)$", patch, re.MULTILINE)
        assert files
        named: dict[str, str] = dict(re.findall(r"^(\w+)=(\S+)$", before, re.MULTILINE))
        checked: set[str] = {
            named.get(name.strip('"$'), name)
            for name in re.findall(r"^test \"\$\(git hash-object (\S+)\)\" = [0-9a-f]{40}$", before, re.MULTILINE)
        }
        assert set(files) <= checked, set(files) - checked


def test_the_integration_test_builds_the_ot_sim_of_the_image() -> None:
    """The same commit, patch, and versions, or the test proves another ot-sim.
    The serial spike builds the commit too, but no Python, so it needs no patch."""
    image: str = _script(ROOT / "images" / "cm-otsim.yml")
    dockerfile: str = (ROOT / "tests" / "integration" / "Dockerfile.otsim").read_text(
        encoding="utf-8"
    )
    spike: str = (ROOT / "spikes" / "serial" / "build_otsim.sh").read_text(encoding="utf-8")
    refs: list[list[str]] = [
        re.findall(r"^\s*(?:ARG )?OTSIM_REF=\D*?([0-9a-f]{40})\b", text, re.MULTILINE)
        for text in (image, dockerfile, spike)
    ]
    assert len(refs[0]) == 1 and refs[0] == refs[1] == refs[2], refs
    patch: re.Match[str] | None = re.search(
        r"^git apply --unidiff-zero <<'EOF'\n(.*?)^EOF$",
        "\n".join(script.text for script in own_scripts(ROOT / "images" / "cm-otsim.yml")),
        re.DOTALL | re.MULTILINE,
    )
    assert patch is not None
    assert patch[1] == (ROOT / "tests" / "integration" / "otsim-io.patch").read_text(
        encoding="utf-8"
    )
    assert "apply --unidiff-zero /tmp/otsim-io.patch" in dockerfile
    hashes: list[set[tuple[str, str]]] = [
        set(re.findall(r'hash-object (\S+)\)" = ([0-9a-f]{40})', text)) for text in (image, dockerfile)
    ]
    assert hashes[0] and hashes[0] == hashes[1], hashes
    held: dict[str, str] = dict(
        line.split("==") for line in _heredoc(image, "/tmp/constraints.txt").split()
    )
    pins: list[tuple[str, str]] = re.findall(r'"([\w.-]+)==([\w.]+)"', dockerfile)
    assert {package for package, _ in pins} == {"helics", "pydantic", "pyzmq"}
    for package, version in pins:
        assert held[package] == version, f"Dockerfile.otsim: {package}"


# --- pip: every version is ours, not that of the day of the build ------------

_PIP: re.Pattern[str] = re.compile(r"\bpip3? install\b(?P<args>(?:[^\n]*\\\n)*[^\n]*)")
_PINNED: re.Pattern[str] = re.compile(r"^[A-Za-z0-9._-]+==[0-9][\w.]*$")

#: The configs with a constraints file, and a package that nothing else holds.
CONSTRAINED: dict[str, str] = {
    "cm-ews": "cryptography",
    "cm-openplc": "flask",
    "cm-otsim": "numpy",
    "cm-sim": "numpy",
}


@pytest.mark.parametrize("name", sorted(CONSTRAINED))
def test_a_constraints_file_holds_what_pip_adds_by_itself(name: str) -> None:
    text: str = _script(ROOT / "images" / f"{name}.yml")
    lines: list[str] = _heredoc(text, "/tmp/constraints.txt").split()
    loose: list[str] = [line for line in lines if not _PINNED.match(line)]
    assert not loose, f"{name}: not pinned: {loose}"
    names: list[str] = [line.partition("==")[0] for line in lines]
    assert names == sorted(set(names)), f"{name}: keep the list sorted, each package once"
    assert CONSTRAINED[name] in names
    # pip reads the file: with -c, or from the variable while the installs run.
    before, _, after = text.partition("EOF\nexport PIP_CONSTRAINT=/tmp/constraints.txt\n")
    if after:
        installs, unset, rest = after.partition("\nunset PIP_CONSTRAINT\n")
        assert unset, f"{name}: PIP_CONSTRAINT stays set for the scripts after this one"
        assert "pip install" not in rest
        assert "pip install" in installs or "install.sh" in installs
    else:
        assert re.search(r"/pip install [^\n]*-c /tmp/constraints\.txt ", before)


def test_the_build_tools_of_a_compiled_package_are_held_too() -> None:
    """pip fetches them for `--no-binary pyzmq` and for ot-sim's own package."""
    lines: list[str] = _heredoc(
        _script(ROOT / "images" / "cm-otsim.yml"), "/tmp/constraints.txt"
    ).split()
    names: set[str] = {line.partition("==")[0] for line in lines}
    assert {"cython", "ninja", "packaging", "pathspec", "scikit-build-core", "setuptools"} <= names


def test_a_pin_on_a_pip_line_agrees_with_the_constraints() -> None:
    """pip stops the build when they differ; this says so before the build."""
    for name in CONSTRAINED:
        text: str = _script(ROOT / "images" / f"{name}.yml")
        held: dict[str, str] = dict(
            line.split("==") for line in _heredoc(text, "/tmp/constraints.txt").split()
        )
        for match in _PIP.finditer(text):
            for package, version in re.findall(
                r'"([A-Za-z0-9_.-]+)==([0-9][\w.]*)"', match["args"]
            ):
                assert held.get(package.lower(), version) == version, f"{name}: {package}"


_PYDANTIC: set[str] = {
    "pydantic",
    "annotated-types",
    "pydantic-core",
    "typing-extensions",
    "typing-inspection",
}
_REQUESTS: set[str] = {"requests", "certifi", "charset-normalizer", "idna", "urllib3"}
#: A pip line without a constraints list, by the package it is there for, and all that it installs.
PIP_LINES: dict[str, set[str]] = {
    "bacpypes3": {"bacpypes3"} | _PYDANTIC,
    "python-dotenv": {"python-dotenv", "ruamel.yaml"} | _REQUESTS,
    "pydantic": _PYDANTIC,
}


def test_a_pip_line_without_a_constraints_list_names_every_package() -> None:
    seen: list[str] = []
    for path in sorted((ROOT / "images").glob("cm-*.yml")):
        text: str = _script(path)
        constrained: str = "".join(
            re.findall(r"export PIP_CONSTRAINT=.*?unset PIP_CONSTRAINT", text, re.S)
        )
        for match in _PIP.finditer(text):
            args: str = match["args"]
            if match[0] in constrained or "-c /tmp/constraints.txt" in args:
                continue
            names: list[str] = re.findall(r'"([\w.-]+)==[\w.]+"', args)
            seen.append(f"{path.stem}: {names[0]}")
            assert set(names) == PIP_LINES[names[0]], path.name
    assert {"cm-svc: bacpypes3", "cm-malcolm: python-dotenv", "cm-ews: pydantic"} <= set(seen)


def test_fuxa_updates_the_packages_with_known_flaws() -> None:
    """The versions in the lockfile of FUXA 1.3.6 let a guest fill the server's memory."""
    text: str = _script(ROOT / "images" / "cm-fuxa.yml")
    updates: list[re.Match[str]] = list(
        re.finditer(r'npm update [^\n]*--before="\$(NPM|WS)_BEFORE" ([^\n]+)', text)
    )
    updated: dict[str, str] = {name: line[1] for line in updates for name in line[2].split()}
    assert {"socket.io-parser", "engine.io"} <= updated.keys()
    # the fix of ws (8.23.4, 2026-12-18) is newer than the date of the others
    assert updated["ws"] == "WS"
    dates: dict[str, str] = dict(re.findall(r"^ *(NPM|WS)_BEFORE=([\dTZ:-]+)$", text, re.M))
    assert dates["NPM"] < "2026-12-18T17:26:21Z" < dates["WS"]
    for line in updates:
        assert text.index("node-bacnet@") < line.start() < text.index("npm prune")


def test_the_projects_fit_in_the_requests_that_fuxa_takes() -> None:
    limit: re.Match[str] | None = re.search(
        r"grep -q .*apiMaxLength: '(\d+)mb'", _script(ROOT / "images" / "cm-fuxa.yml")
    )
    assert limit is not None
    projects: list[Path] = sorted((ROOT / "topology" / "fuxa").glob("*/*-fuxa-project.json"))
    assert projects
    assert all(2 * path.stat().st_size < int(limit[1]) * 1_000_000 for path in projects)


@pytest.mark.parametrize("config", CONFIGS, ids=lambda path: path.stem)
def test_no_file_of_a_build_script_needs_its_blank_lines(config: Path) -> None:
    """phenix drops them before it runs the scripts, and a patch without them is corrupt.
    Only the login message has some, for the looks."""
    for script in own_scripts(config):
        for start, _, body in re.findall(
            r"^(.*<<-?\s*(['\"]?)EOF\2.*)\n(.*?)^EOF$", script.text, re.MULTILINE | re.DOTALL
        ):
            assert "/etc/motd" in start or "\n\n" not in "\n" + body, f"{script.name}: {start}"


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
    found: list[str] = [
        unit.name for config in CONFIGS for unit in embedded_units(config) if ".d/" in unit.name
    ]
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
    shutil.which("systemd-analyze") is None and not os.environ.get("CI"),
    reason="systemd-analyze is not installed",
)
def test_the_lint_reports_a_misspelled_key_of_a_drop_in(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_units.main([str(_config(tmp_path, DROP_IN))]) == 0
    capsys.readouterr()
    for key in ("ConditionPathExists", "TimeoutStartSec"):
        wrong: str = DROP_IN.replace(key, key[:-1])
        assert check_units.main([str(_config(tmp_path, wrong))]) == 1, key
        assert key[:-1] in capsys.readouterr().out

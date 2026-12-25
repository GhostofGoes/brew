"""cm-openplc-provision on stand-ins for the runtime's web API, zip, and unzip (DESIGN.md 12.1): which
plugins it turns on, and when it reports that a PLC runs its program. The Docker tests in
tests/integration upload to a real runtime, with a script of their own (openplc_provision.sh)."""

from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from soc_paths import INJECTS
from test_boot_scripts import calls, run_with

PROVISION: Path = INJECTS / "openplc" / "cm-openplc-provision.sh"
PASSWORD: str = "range-only-secret"  # noqa: S105 - a stand-in
ACCEPTED: str = '{"UploadFileFail": "", "CompilationStatus": "COMPILING"}'
#: Each look at a status takes the next word of $BUILD or $STATES, and the last one again and again.
CURL: str = r"""
look() { local at; at=$(grep -c "/$1\$" "$CALLS"); shift; [ "$at" -le $# ] || at=$#; echo "${!at}"; }
case "${!#}" in
  */create-user) cat > /dev/null; printf 201 ;;
  */login) cat > /dev/null; echo '{"access_token": "token"}' ;;
  */upload-file*)
    for arg in "$@"; do case "$arg" in file=@*) cp "${arg#file=@}" "$UPLOADED" ;; esac; done
    echo "$REPLY_TO_UPLOAD" ;;
  */compilation-status) echo "{\"status\": \"$(look compilation-status $BUILD)\"}" ;;
  */status) echo "{\"status\": \"STATUS:$(look status $STATES)\\n\"}" ;;
esac
"""
STAND_INS: dict[str, str] = {
    "curl": CURL,
    "sleep": "",
    "unzip": '[ "$1" = -q ] && [ "$3" = -d ] && python3 -m zipfile -e "$2" "$4"',
    "zip": '[ "$1" = -qr ] && python3 -m zipfile -c "$2" "$3"',
}


def provision(
    tmp_path: Path, build: str = "COMPILING SUCCESS", states: str = "RUNNING", reply: str = ACCEPTED, timeout: str = "900"
) -> subprocess.CompletedProcess[str]:
    """One run. The program's ZIP has two plugin configs of its own; the app injected one."""
    text: str = PROVISION.read_text()
    assert "\nSTATE=/var/lib/cm-openplc\n" in text
    (tmp_path / "provision").write_text(text.replace("\nSTATE=/var/lib/cm-openplc\n", f"\nSTATE={tmp_path / 'state'}\n"))
    (tmp_path / "conf").mkdir(exist_ok=True)
    (tmp_path / "conf" / "modbus_master.json").write_text('{"from": "the app"}')
    with zipfile.ZipFile(tmp_path / "plc.zip", "w") as program:
        program.writestr("generated.cpp", "// the program")
        program.writestr("conf/modbus_master.json", '{"from": "the build"}')
        program.writestr("conf/s7comm.json", '{"from": "the build"}')
    return run_with(
        STAND_INS,
        tmp_path / "provision",
        tmp_path,
        CM_PLC_ZIP=str(tmp_path / "plc.zip"),
        CM_PLC_CONF=str(tmp_path / "conf"),
        OPENPLC_PASSWORD=PASSWORD,
        OPENPLC_COMPILE_TIMEOUT=timeout,
        BUILD=build,
        STATES=states,
        REPLY_TO_UPLOAD=reply,
        UPLOADED=str(tmp_path / "uploaded.zip"),
    )


def provisioned(tmp_path: Path) -> bool:
    return (tmp_path / "state" / "provisioned").exists()


def test_the_upload_turns_on_the_plugins_that_the_app_injected_and_no_other(tmp_path: Path) -> None:
    """The runtime starts a plugin for every conf/<name>.json of the ZIP. A file left over from the
    build is a server or a master that this PLC must not run, or an old register map."""
    result = provision(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert provisioned(tmp_path)
    with zipfile.ZipFile(tmp_path / "uploaded.zip") as uploaded:
        files: list[str] = [name for name in uploaded.namelist() if not name.endswith("/")]
        assert sorted(files) == ["conf/modbus_master.json", "generated.cpp"]
        assert json.loads(uploaded.read("conf/modbus_master.json")) == {"from": "the app"}
    assert not any(PASSWORD in call for call in calls(tmp_path)), "ps shows every command line"


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ({"reply": '{"UploadFileFail": "Uploaded ZIP file failed safety checks"}'}, "upload rejected"),
        ({"build": "COMPILING FAILED"}, "compilation failed"),
        # The state of an earlier build, before the runtime has looked at this one.
        ({"build": "SUCCESS COMPILING FAILED"}, "compilation failed"),
        ({"build": "COMPILING", "timeout": "0"}, "compile timeout"),
        ({"states": "EMPTY"}, "PLC is not RUNNING"),
        ({"states": "STOPPED"}, "PLC is not RUNNING"),
    ],
    ids=["rejected", "failed", "failed-after-a-stale-success", "endless", "empty", "stopped"],
)
def test_a_plc_that_does_not_run_its_program_is_not_provisioned(tmp_path: Path, fault: dict[str, str], reason: str) -> None:
    """systemd tries again only after an exit that is not 0. With a 0, the area stays without control
    and the unit says PASS."""
    result = provision(tmp_path, **fault)
    assert result.returncode == 1 and f"FAIL: {reason}" in result.stdout, result.stdout + result.stderr
    assert "PASS" not in result.stdout and not provisioned(tmp_path)


@pytest.mark.parametrize(
    ("states", "orders"),
    [("INIT RUNNING", []), ("EMPTY " * 24 + "RUNNING", ["upload-file?clean=0", "start-plc"])],
    ids=["runs", "does-not-run"],
)
def test_a_later_boot_uploads_only_when_the_program_does_not_run(tmp_path: Path, states: str, orders: list[str]) -> None:
    """The runtime starts the stored program by itself, and a compile takes minutes without control.
    A new program runs only after a start."""
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "provisioned").touch()
    result = provision(tmp_path, states=states)
    assert result.returncode == 0, result.stdout + result.stderr
    last_words = [call.rsplit("/", 1)[-1] for call in calls(tmp_path)]
    assert [word for word in last_words if word.startswith(("upload-file", "start-plc"))] == orders

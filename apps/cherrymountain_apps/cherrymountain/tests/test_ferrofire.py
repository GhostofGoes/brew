"""The ferrofire variant (docs/range/ferrofire.md): the ci experiment with rio-cellar as
a ferrofire field device. The scenario has no ot-sim app, so this app gives the
node its federate annotation and checks other processes on it; the PLC program
and the FUXA project are the ci ones."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest
from phenix_apps.common.error import AppError

from cherrymountain_apps.cherrymountain import soh
from cherrymountain_apps.cherrymountain.metadata import FerrofireHost
from cherrymountain_apps.cherrymountain.tests.conftest import (
    EXPERIMENT,
    HERE,
    ROOT,
    RunApp,
    app_block,
    node,
)
from cherrymountain_apps.cherrymountain.tests.test_soh_sim import SLEEP, run

FERROFIRE: dict[str, Any] = json.loads(
    (HERE / "fixtures" / "experiment-ferrofire.json").read_text()
)
#: Where the cm-ferrofire image's unit reads the device's two files.
DEVICE_FILES: tuple[str, ...] = ("/etc/ferrofire/config.xml", "/etc/ferrofire/helics.json")
#: How the member process of a federate starts on the range.
MEMBER: str = "/usr/bin/python3 -I /usr/local/bin/cm-federation member --coordinator 172.16.10.1"


@pytest.fixture
def ferrofire(tmp_path: Path) -> dict[str, Any]:
    exp: dict[str, Any] = copy.deepcopy(FERROFIRE)
    exp["spec"]["baseDir"] = str(tmp_path / "exp")
    app_block(exp)["metadata"]["sourceDir"] = str(ROOT)
    return exp


def host_md(app: Any, hostname: str) -> Any:
    return next(h for h in app.app.hosts if h.hostname == hostname).metadata


def injections(app: Any, hostname: str) -> dict[str, Any]:
    return {i.dst: i for i in app.extract_node(hostname).get("injections") or []}


def test_the_scenario_has_no_ot_sim_app() -> None:
    names = [a["name"] for a in FERROFIRE["spec"]["scenario"]["apps"]]
    assert "ot-sim" not in names
    assert names.index("cherrymountain") < names.index("helics")


def test_only_rio_cellar_differs_from_the_ci_experiment() -> None:
    """The variant changes the field device and nothing else: every other node
    is the ci node, but for sim-process, which takes this variant's
    helics.json (the same federation under the variant's name)."""
    for ci in EXPERIMENT["spec"]["topology"]["nodes"]:
        name: str = ci["general"]["hostname"]
        other: dict[str, Any] = copy.deepcopy(node(FERROFIRE, name))
        if name == "rio-cellar":
            assert other["hardware"]["drives"][0]["image"] == "cm-ferrofire.qc2"
            assert [i["dst"] for i in other["injections"]] == list(DEVICE_FILES)
            assert other["network"] == ci["network"]
            continue
        if name == "sim-process":
            first: dict[str, Any] = other["injections"][0]
            assert first["src"].endswith("/ferrofire/sim/helics.json")
            other["injections"][0] = ci["injections"][0]
        assert other == ci, name


def test_configure_annotates_the_ferrofire_device(
    run_app: RunApp, ferrofire: dict[str, Any]
) -> None:
    """No ot-sim app runs here, so the node would have no annotation and the
    helics app would start the broker for one federate too few."""
    del node(ferrofire, "rio-cellar")["annotations"]
    app: Any = run_app("configure", exp=ferrofire)
    assert isinstance(app.hosts_md["rio-cellar"], FerrofireHost)
    for host in ("rio-cellar", "sim-process"):
        annotation = app.extract_node(host).annotations["helics/federate"]
        assert annotation.to_list() == [{"broker": "sim-ctl|mgmt", "fed-count": 1}]


def test_configure_writes_the_ferrofire_soh_profile(
    run_app: RunApp, ferrofire: dict[str, Any]
) -> None:
    app = run_app("configure", exp=ferrofire)
    rio = host_md(app, "rio-cellar").sohProfile
    assert rio.processes == [soh.FERROFIRE_PROCESS]
    assert rio.listeners == [":502"]
    # The broker still waits for two federate hosts: sim-process and rio-cellar.
    sim_ctl = host_md(app, "sim-ctl").sohProfile
    assert "want=2" in sim_ctl.customTests[0].testScript
    # The PLC reads the same register of the same device as in ci.
    modbus = host_md(app, "plc-cellar").sohProfile.customTests[1]
    assert modbus.name == "modbus-read-rio-cellar"
    assert "10.20.12.10" in modbus.testScript


def test_the_process_check_finds_the_device_and_not_its_member_process() -> None:
    """cm-federation has the command of the device in its own, and stays while the
    device is down."""
    device = "/usr/local/bin/ferrofire field-device --strict --file /etc/ferrofire/config.xml"
    assert re.search(soh.FERROFIRE_PROCESS, device)
    assert not re.search(soh.FERROFIRE_PROCESS, f"{MEMBER} rio-cellar -- {device}")


#: ``ferrofire probe read`` of a clock that stands still, and of one that moves.
STILL: str = 'echo "clock.sim_hours=1.853333"'
MOVES: str = (
    'n=$(cat "$STATE/n" 2>/dev/null || echo 0); echo $((n + 1)) > "$STATE/n"\n'
    'echo "clock.sim_hours=1.85333$n"'
)
SILENT: str = 'echo "Error: no reply from tcp://127.0.0.1:1340 within 2s" >&2; exit 1'


def test_the_plant_check_wants_a_value_that_moves(
    run_app: RunApp, ferrofire: dict[str, Any], tmp_path: Path
) -> None:
    """A device whose plant stopped keeps its process, its Modbus port, and its last
    values, and its own status says that all is well."""
    app = run_app("configure", exp=ferrofire)
    (test,) = host_md(app, "rio-cellar").sohProfile.customTests
    assert (test.name, test.testStdout) == ("ferrofire-plant-values", "plant-moves")
    script = test.testScript.replace("/usr/local/bin/ferrofire", "ferrofire")
    script = script.replace('"${SECONDS}" -lt 240', '"${SECONDS}" -lt 0')
    assert "/usr/local/bin" not in script
    assert "-lt 0" in script
    out = run(script, tmp_path, ferrofire=MOVES, sleep=SLEEP)
    assert out == "plant-moves clock.sim_hours=1.853331"
    for answer in (STILL, SILENT):
        out = run(script, tmp_path, ferrofire=answer, sleep=SLEEP)
        assert out.startswith("plant-still"), out
        assert test.testStdout not in out
    # The unit has the control port where the check looks for it.
    (control,) = re.findall(r"--server (\S+)", test.testScript)
    assert f" --control {control} " in (ROOT.parent / "images/cm-ferrofire.yml").read_text(encoding="utf-8")
    # It reads the point by the name that the device's config gives it.
    device = ROOT / "phenix-injects/ferrofire/rio-cellar/config.xml"
    assert "<tag>clock.sim_hours</tag>" in device.read_text(encoding="utf-8")


def test_prestart_makes_the_device_a_member_of_the_federation(
    run_app: RunApp, ferrofire: dict[str, Any]
) -> None:
    """The unit of the image puts FEDERATION_MEMBER before the command of the device."""
    app = run_app("pre-start", exp=ferrofire)
    rio = injections(app, "rio-cellar")
    program = rio["/usr/local/bin/cm-federation"]
    assert Path(program.src).read_bytes() == (ROOT / "phenix-injects/sim/cm_federation.py").read_bytes()
    assert program.permissions == "0755"
    settings = Path(rio["/etc/default/ferrofire"].src).read_text(encoding="utf-8").splitlines()
    assert settings[1:] == [f'FEDERATION_MEMBER="{MEMBER} --no-retry rio-cellar --"']
    unit = (ROOT.parent / "images/cm-ferrofire.yml").read_text(encoding="utf-8")
    assert "ExecStart=/usr/bin/env $FEDERATION_MEMBER /usr/local/bin/ferrofire field-device " in unit
    assert "EnvironmentFile=-/etc/default/ferrofire\n" in unit
    # The coordinator lets only the federates of helics.json join.
    helics = json.loads((ROOT / "plant/generated/ferrofire/helics.json").read_text())
    assert helics["io_federates"]["rio-cellar"]["federate_name"] == "rio-cellar"


def test_prestart_keeps_the_device_files_and_uses_the_ci_program(
    run_app: RunApp, ferrofire: dict[str, Any]
) -> None:
    app = run_app("pre-start", exp=ferrofire)
    rio = injections(app, "rio-cellar")
    for dst in DEVICE_FILES:
        assert rio[dst].src.startswith("/phenix/injects/")
    # Nothing of ot-sim is rendered for the device.
    assert "/etc/ot-sim/config.xml" not in rio
    assert "/etc/cherrymountain/nftables-mgmt.nft" in rio
    # plc-cellar runs the ci program ZIP (the registers are the same).
    plc = injections(app, "plc-cellar")
    program = Path(plc["/opt/cherrymountain/openplc/plc-cellar.zip"].src)
    assert program.read_bytes() == (ROOT / "phenix-injects/openplc/plc-cellar.zip").read_bytes()
    assert "/etc/cherrymountain/fuxa/project.json" in injections(app, "scada-fuxa")


def test_a_ferrofire_host_must_be_a_field_host(
    run_app: RunApp, ferrofire: dict[str, Any]
) -> None:
    """The type is for the Modbus field hosts; on a PLC it is a mistake."""
    for host in app_block(ferrofire)["hosts"]:
        if host["hostname"] == "plc-cellar":
            host["metadata"] = {"type": "ferrofire"}
    with pytest.raises(AppError):
        run_app("configure", exp=ferrofire)

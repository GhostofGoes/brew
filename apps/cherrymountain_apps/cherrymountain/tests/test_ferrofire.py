"""The ferrofire variant (DESIGN.md 12.7): the ci experiment with rio-cellar as
a ferrofire field device. The scenario has no ot-sim app, so this app gives the
node its federate annotation and checks other processes on it; the PLC program
and the FUXA project are the ci ones."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from phenix_apps.common.error import AppError

from cherrymountain_apps.cherrymountain.metadata import FerrofireHost
from cherrymountain_apps.cherrymountain.tests.conftest import (
    EXPERIMENT,
    HERE,
    ROOT,
    RunApp,
    app_block,
    node,
)

FERROFIRE: dict[str, Any] = json.loads(
    (HERE / "fixtures" / "experiment-ferrofire.json").read_text()
)
#: Where the cm-ferrofire image's unit reads the device's two files.
DEVICE_FILES: tuple[str, ...] = ("/etc/ferrofire/config.xml", "/etc/ferrofire/helics.json")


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
    assert rio.processes == ["ferrofire field-device"]
    assert rio.listeners == [":502"]
    # The broker still waits for two federate hosts: sim-process and rio-cellar.
    sim_ctl = host_md(app, "sim-ctl").sohProfile
    assert "want=2" in sim_ctl.customTests[0].testScript
    # The PLC reads the same register of the same device as in ci.
    modbus = host_md(app, "plc-cellar").sohProfile.customTests[1]
    assert modbus.name == "modbus-read-rio-cellar"
    assert "10.20.12.10" in modbus.testScript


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

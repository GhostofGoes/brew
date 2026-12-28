"""plantgen: the ferrofire variant (docs/range/ferrofire.md).

The variant is the ci cellar slice with rio-cellar on ferrofire in place of
ot-sim. These tests hold the two halves of that sentence: the device config
serves ot-sim's registers and bytes and writes in the form the federate
reads, and nothing else differs from ci.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
import yaml

from plantgen import checks, ferrofire
from plantgen.allocate import Allocation, allocate
from plantgen.cli import DEFAULT_PLANT, generate
from plantgen.model import MAX_REGISTER, Plant, PlantError, load
from plantgen.render import render_all

CONFIGS: Path = DEFAULT_PLANT.parents[1] / "phenix-configs"
CONFIG_XML: str = "ferrofire/rio-cellar/config.xml"
HELICS_JSON: str = "ferrofire/rio-cellar/helics.json"


@pytest.fixture(scope="module")
def plant() -> Plant:
    """The ferrofire variant."""
    return load(DEFAULT_PLANT, "ferrofire")


@pytest.fixture(scope="module")
def alloc(plant: Plant) -> Allocation:
    """Its address map."""
    return allocate(plant)


@pytest.fixture(scope="module")
def files(plant: Plant, alloc: Allocation) -> dict[str, str]:
    """Its rendered files."""
    return render_all(plant, alloc)


@pytest.fixture(scope="module")
def device(files: dict[str, str]) -> ET.Element:
    """The ``<field-device>`` of rio-cellar's config.xml."""
    fd = ET.fromstring(files[CONFIG_XML]).find("field-device")
    assert fd is not None
    return fd


def write_plant(tmp_path: Path, data: dict[str, Any]) -> Path:
    """Write ``data`` as a plant.yaml and return its path."""
    out = tmp_path / "plant.yaml"
    out.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return out


def raw() -> dict[str, Any]:
    """plant.yaml as data."""
    return yaml.safe_load(DEFAULT_PLANT.read_text(encoding="utf-8"))


# -- the device config ----------------------------------------------------------------


def test_the_variant_renders_the_device_files_and_no_otsim_app(
    files: dict[str, str],
) -> None:
    """ferrofire has no phenix app, so plantgen writes the device's two files."""
    assert CONFIG_XML in files and HELICS_JSON in files
    assert "phenix/ot-sim.yaml" not in files


def test_the_device_serves_the_registers_of_the_ci_otsim_device(
    device: ET.Element,
) -> None:
    """Every register of ci's rio-cellar is served at the same address."""
    ci = load(DEFAULT_PLANT, "ci")
    want = {
        (r.space, r.address): f"{r.device.name}.{r.point}"
        for r in allocate(ci).rio_registers["rio-cellar"]
    }
    got = {
        (space, int(reg.findtext("address", "-1"))): reg.findtext("tag")
        # Written out: the names are what ferrofire reads, and not what plantgen thinks.
        for space, element in (
            ("coil", "coil"),
            ("discrete", "discrete-input"),
            ("input", "input-register"),
            ("holding", "holding-register"),
        )
        for reg in device.iterfind(f"comms/modbus-server/{element}")
    }
    assert got == want
    assert device.findtext("comms/modbus-server/endpoint") == "tcp://10.20.12.10:502"


@pytest.mark.parametrize("scaling", [0, 1, 2, 3])
def test_a_register_holds_the_bytes_otsim_serves(scaling: int) -> None:
    """bennu's range arithmetic with our max is ot-sim's ``value * 10^n``."""
    top = ferrofire.register_max(scaling)
    slope = MAX_REGISTER / top
    assert slope == 10**scaling
    for value in (0.0, 0.04, 1.5, 12.34, 65.99, top):
        assert math.trunc(slope * value) == math.trunc(value * 10**scaling)


def test_a_scaling_without_an_exact_range_is_refused() -> None:
    """A slope that is not the power of ten would be off by one count.

    ``65535 / (65535 / 10**6)`` is not ``10**6`` in floating point.
    """
    with pytest.raises(PlantError, match="no exact register range"):
        ferrofire.register_max(6)


def test_every_point_is_fed_from_the_key_its_federate_publishes(
    plant: Plant, device: ET.Element, files: dict[str, str]
) -> None:
    """Each point maps to a global key, and the HELICS JSON subscribes to it."""
    published = {
        p["key"]
        for f in json.loads(files["helics.json"])["federates"].values()
        for p in f["publications"]
    }
    keys = {p.findtext("key") for p in device.iterfind("helics/subscribe/*")}
    hjson = json.loads(files[HELICS_JSON])
    assert keys == {s["key"] for s in hjson["subscriptions"]}
    assert keys <= published
    assert len(keys) == len(device.findall("tags/external-tag"))


def test_writes_leave_as_json_to_the_federates_updates_endpoint(
    device: ET.Element, files: dict[str, str]
) -> None:
    """One JSON command to ``cellar/updates`` carries every writable point."""
    cellar = json.loads(files["helics.json"])["federates"]["cellar"]
    hjson = json.loads(files[HELICS_JSON])
    assert hjson["endpoints"] == [{"name": "cellar", "destination": "cellar/updates"}]
    (command,) = device.findall("helics/command")
    assert command.findtext("endpoint") == "cellar"
    assert command.findtext("format") == "json"
    sent = {p.findtext("name") for p in command if p.tag in {"analog", "binary"}}
    assert sent == set(cellar["accepted_updates"])
    outputs = {
        t.findtext("name")
        for t in device.iterfind("tags/external-tag")
        if (t.findtext("io") or "").startswith("O")
    }
    assert sent == outputs


def test_the_device_is_a_realtime_federate_at_the_plants_period(
    plant: Plant, device: ET.Element, files: dict[str, str]
) -> None:
    """It keeps the wall clock and the period of the federate it reads."""
    hjson = json.loads(files[HELICS_JSON])
    period = plant.federates["cellar"].period_s
    assert hjson["name"] == "rio-cellar"
    assert (hjson["period"], hjson["realtime"]) == (period, True)
    assert hjson["core_init_string"].endswith("--broker_address=172.16.10.1")
    assert device.findtext("cycle-time") == str(round(period * 1000))
    assert device.findtext("helics/config") == ferrofire.HELICS_FILE
    assert device.findtext("helics/pace") == "realtime"


def test_the_device_keeps_no_log_of_each_modbus_request(device: ET.Element) -> None:
    """The log has no size limit, and a PLC that polls every 100 ms fills the disk."""
    assert device.findtext("comms/modbus-server/event-logging") == "/dev/null"


def test_the_timing_is_that_of_the_federates(files: dict[str, str]) -> None:
    """Real time with the same lag is why no federate waits for one that is gone."""
    federate = (
        DEFAULT_PLANT.parents[2] / "sim" / "cherrymountain_sim" / "federate.py"
    ).read_text(encoding="utf-8")
    hjson = json.loads(files[HELICS_JSON])
    for name in ("rt_lag", "rt_lead"):
        assert f"PROPERTY_TIME_{name.upper()}, {hjson[name]}" in federate, name


# -- nothing else differs from ci -----------------------------------------------------


def test_everything_but_the_field_device_is_the_ci_output(
    files: dict[str, str],
) -> None:
    """The PLC, FUXA, and federate files are ci's but for the variant name."""
    ci = generate(DEFAULT_PLANT, "ci")
    ours = {
        rel: text.replace("variant ferrofire", "variant ci").replace(
            '"variant": "ferrofire"', '"variant": "ci"'
        )
        for rel, text in files.items()
        if not rel.startswith("ferrofire/")
    }
    differ = {rel for rel in set(ci) | set(ours) if ci.get(rel) != ours.get(rel)}
    assert differ == {"phenix/ot-sim.yaml", "phenix/cherrymountain.yaml"}
    app = yaml.safe_load(ours["phenix/cherrymountain.yaml"])
    types = {h["hostname"]: h["metadata"]["type"] for h in app["hosts"]}
    assert types["rio-cellar"] == "ferrofire"
    assert app["metadata"]["variant"] == "ferrofire"
    assert files["phenix/cherrymountain.yaml"] != ci["phenix/cherrymountain.yaml"]


def test_the_topology_is_the_ci_topology_but_for_two_nodes() -> None:
    """Only rio-cellar and the path of sim-process's helics.json change."""

    def nodes(variant: str) -> dict[str, Any]:
        doc = yaml.safe_load(
            (CONFIGS / f"topology-{variant}.yml").read_text(encoding="utf-8")
        )
        return {n["general"]["hostname"]: n for n in doc["spec"]["nodes"]}

    ci, ours = nodes("ci"), nodes("ferrofire")
    assert list(ci) == list(ours)
    assert {name for name in ci if ci[name] != ours[name]} == {
        "sim-process",
        "rio-cellar",
    }
    sim = json.loads(
        json.dumps(ours["sim-process"])
        .replace("/ferrofire/sim/", "/sim/")
        .replace(" (variant ferrofire)", "")
    )
    assert sim == ci["sim-process"]
    rio, ci_rio = ours["rio-cellar"], ci["rio-cellar"]
    assert rio["hardware"]["drives"][0]["image"] == "cm-ferrofire.qc2"
    assert rio["annotations"]["helics/federate"] == [
        {"broker": "sim-ctl|mgmt", "fed-count": 1}
    ]
    assert {i["dst"] for i in rio["injections"]} == {
        f"{ferrofire.CONFIG_DIR}/config.xml",
        f"{ferrofire.CONFIG_DIR}/{ferrofire.HELICS_FILE}",
    }
    # The rest of the node is ci's: its CPU and memory, its network, and its start.
    rio["hardware"]["drives"][0]["image"] = ci_rio["hardware"]["drives"][0]["image"]
    rio["general"]["description"] = ci_rio["general"]["description"]
    del rio["annotations"], rio["injections"]
    assert rio == ci_rio


def test_the_scenario_is_the_ci_scenario_but_for_the_device() -> None:
    """The helics and soh blocks are written by hand, from ci's. Only the device's app,
    its type, and its process are other ones."""

    def apps(variant: str) -> dict[str, Any]:
        doc = yaml.safe_load(
            (CONFIGS / f"scenario-{variant}.yml").read_text(encoding="utf-8")
        )
        assert list(doc["spec"]) == ["apps"]
        return {a["name"]: a for a in doc["spec"]["apps"]}

    ci, ours = apps("ci"), apps("ferrofire")
    del ci["ot-sim"]
    assert list(ours) == list(ci)
    for variant, blocks, device, processes in (
        ("ci", ci, "rio", ["ot-sim-cpu-module", "ot-sim-modbus-module"]),
        ("ferrofire", ours, "ferrofire", ["^/usr/local/bin/ferrofire.field-device"]),
    ):
        app = blocks["cherrymountain"]
        assert app["metadata"].pop("variant") == variant
        (rio,) = [h for h in app["hosts"] if h["hostname"] == "rio-cellar"]
        assert rio["metadata"].pop("type") == device
        assert blocks["soh"]["metadata"]["hostProcesses"].pop("rio-cellar") == processes
    assert ours == ci


def test_the_workflow_is_the_ci_workflow_but_for_its_names() -> None:
    """Also written by hand. A setting that only one of the two has would be a second
    difference between the experiments."""

    def spec(variant: str) -> dict[str, Any]:
        path = CONFIGS.parent / f"phenix-{variant}.yml"
        return yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]

    ci, ours = spec("ci"), spec("ferrofire")
    for key in ("topology", "scenario", "defaultBridge"):
        assert ci.pop(key) != ours.pop(key), key
    assert ours == ci


# -- failure detection ----------------------------------------------------------------


def test_detects_hosts_a_ferrofire_device_cannot_serve(tmp_path: Path) -> None:
    """The full plant has BACnet, DNP3, telnet, and signed registers."""
    data = raw()
    data["variants"]["full"]["field_device"] = "ferrofire"
    with pytest.raises(PlantError) as caught:
        generate(write_plant(tmp_path, data), "full")
    text = str(caught.value)
    for want in (
        "bas-vent has role bas: ferrofire's BACnet server maps points only to inputs and outputs",
        "rtu-der has role fep: plantgen writes no ferrofire config",
        "utility-derms has role dnp3-master: plantgen writes no ferrofire config",
        "relay-main needs telnet",
        "p_sp_kw is a signed register, and ferrofire's Modbus server has only unsigned",
    ):
        assert want in text, want


def test_detects_a_register_moved_in_the_device_config(
    plant: Plant, alloc: Allocation, files: dict[str, str]
) -> None:
    """A register that leaves its address of the map is caught on read-back."""
    moved = dict(files)
    moved[CONFIG_XML] = files[CONFIG_XML].replace(
        "<address>30002</address>", "<address>30099</address>"
    )
    assert moved != files
    errs = checks.file_checks(plant, alloc, moved)
    assert any("map says ('input', 30002" in e for e in errs), errs


def broken(
    plant: Plant, alloc: Allocation, files: dict[str, str], name: str, *swaps: tuple[str, str]
) -> list[str]:
    """What the read-back says after a change to one of the device's files."""
    text = files[name]
    for i, (old, _) in enumerate(swaps):
        assert old in text, old
        text = text.replace(old, f"@{i}@")
    for i, (_, new) in enumerate(swaps):
        text = text.replace(f"@{i}@", new)
    return checks.file_checks(plant, alloc, {**files, name: text})


def test_detects_two_points_in_each_others_place(
    plant: Plant, alloc: Allocation, files: dict[str, str]
) -> None:
    """The device goes from a register to its tag, and by the tag's <io> to the point.
    Its control port goes the same way, so no client of the device can see an exchange."""
    for element in ("io", "id"):
        one, three = f"<{element}>I1</{element}>", f"<{element}>I3</{element}>"
        errs = broken(plant, alloc, files, CONFIG_XML, (one, three), (three, one))
        assert any("fv101-side.temp_f: its tag is fv101.pressure_psia" in e for e in errs), errs


@pytest.mark.parametrize("low", ["", "<min-value>-10</min-value>"])
def test_detects_a_register_range_that_does_not_start_at_zero(
    plant: Plant, alloc: Allocation, files: dict[str, str], low: str
) -> None:
    """Without a lower end ferrofire takes -1000 to 2000, and 0 reads 21845."""
    errs = broken(plant, alloc, files, CONFIG_XML, ("<min-value>0</min-value>", low))
    assert any("fv101-side.temp_f: serves" in e for e in errs), errs


def test_detects_a_subscription_of_another_type(
    plant: Plant, alloc: Allocation, files: dict[str, str]
) -> None:
    """The device ends at its start when a key is a double and its point is binary."""
    errs = broken(plant, alloc, files, HELICS_JSON, ('"type": "boolean"', '"type": "double"'))
    assert any("fv101-side.valve: not fed from cellar/fv101-side.valve as boolean" in e for e in errs), errs


def test_detects_a_command_that_is_not_json(
    plant: Plant, alloc: Allocation, files: dict[str, str]
) -> None:
    """The federate reads JSON, so a command in the bennu text form is caught."""
    text = dict(files)
    text[CONFIG_XML] = files[CONFIG_XML].replace(
        "<format>json</format>", "<format>text</format>"
    )
    errs = checks.file_checks(plant, alloc, text)
    assert any("no JSON command to cellar/updates" in e for e in errs), errs

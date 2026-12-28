"""plantgen: the full and lite variants, and the outputs only they have."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from plantgen import checks
from plantgen.allocate import allocate
from plantgen.apps import bacnet_read_property
from plantgen.cli import DEFAULT_PLANT, generate
from plantgen.model import (
    ClockSpec,
    Plant,
    PlantError,
    PointSpec,
    SimSpec,
    load,
    load_file,
)
from plantgen.render import render_all
from plantgen.wgkeys import derive, public_key, x25519

VARIANTS: list[str] = list(load_file(DEFAULT_PLANT).variants)
#: The variants whose field devices the ot-sim app renders. For the config that plantgen
#: writes for a ferrofire device, checks.ferrofire_agrees has the same checks.
OTSIM_VARIANTS: list[str] = [
    name for name, v in load_file(DEFAULT_PLANT).variants.items() if v.field_device == "ot-sim"
]
GENERATED: Path = DEFAULT_PLANT.parent / "generated"
#: What finds a federate of the simulation and nothing else (pgrep -f).
FEDERATE_PROCESS: str = "^/opt/cherrymountain/venv/bin/python.-m.cherrymountain_sim"


@pytest.fixture(scope="module")
def full() -> Plant:
    """The full variant."""
    return load(DEFAULT_PLANT, "full")


@pytest.fixture(scope="module")
def full_files(full: Plant) -> dict[str, str]:
    """Rendered files of the full variant."""
    return render_all(full, allocate(full))


@pytest.mark.parametrize("variant", VARIANTS)
def test_every_variant_passes_every_check(variant: str) -> None:
    """Database and cross-file checks pass for ci, full, and lite (§17)."""
    plant = load(DEFAULT_PLANT, variant)
    alloc = allocate(plant)
    assert checks.plant_checks(plant, alloc) == []
    files = render_all(plant, alloc)
    assert checks.file_checks(plant, alloc, files) == []


@pytest.mark.parametrize("variant", VARIANTS)
def test_committed_outputs_are_current(variant: str) -> None:
    """generated/<variant> holds exactly what plantgen renders now."""
    files = generate(DEFAULT_PLANT, variant)
    root = GENERATED / variant
    have = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert have == set(files)
    for rel, text in files.items():
        assert (root / rel).read_text(encoding="utf-8") == text, rel


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_cellar_clock_register_covers_the_run(variant: str) -> None:
    """ot-sim keeps the low 16 bits of a value that is too large, so the clock of
    a one-week run would start again near 0."""
    plant = load(DEFAULT_PLANT, variant)
    clock = plant.tag("CEL.CLK.KI01.PV")
    end_h = plant.spec.helics.end_time_s / 3600 * plant.spec.sim.compression
    assert clock.range is not None and clock.range[1] >= end_h
    assert end_h * 10**clock.scaling <= 65535


@pytest.mark.parametrize("variant", VARIANTS)
def test_every_tag_has_an_owner_and_alarms_are_rationalized(variant: str) -> None:
    """§17: every tag has an owner, every alarm has its rationalization."""
    plant = load(DEFAULT_PLANT, variant)
    for t in plant.tags:
        assert t.owner in plant.hosts, t.name
    for a in plant.alarms:
        assert a.priority and a.cause and a.consequence and a.action
        assert a.response_time_s > 0


def test_variant_sizes_match_the_design(full: Plant) -> None:
    """§11: full is 44 VMs, lite 37 (no SOC, no vendor access), ci 5.

    ferrofire is the ci slice on another field device (docs/range/ferrofire.md).
    """
    sizes = {v: len(load(DEFAULT_PLANT, v).hosts) for v in VARIANTS}
    assert sizes == {"ci": 5, "ferrofire": 5, "full": 44, "lite": 37}
    lite = load(DEFAULT_PLANT, "lite")
    gone = set(full.hosts) - set(lite.hosts)
    assert gone == {
        "malcolm",
        "wazuh",
        "soc-analyst",
        "soc-purple",
        "vendor-ws",
        "dmz-vpn",
        "dmz-jump",
    }


def test_ci_keeps_only_the_fermentation_cell() -> None:
    """The ci register map must not move: no BBTs or shared cellar equipment."""
    ci = load(DEFAULT_PLANT, "ci")
    assert {t.unit for t in ci.tags} == {"CLK", "FV101", "FV102", "FV103", "FV104"}


def test_fv_addresses_are_the_same_in_ci_and_full(full: Plant) -> None:
    """New cellar units are appended, so FV registers keep their numbers."""
    ci = load(DEFAULT_PLANT, "ci")
    a_ci, a_full = allocate(ci), allocate(full)
    for name in ("CEL.FV101.TT01.PV", "CEL.FV104.ZSO01.PV", "CEL.FV103.PCV01.SP"):
        ci_a, full_a = a_ci.tags[name], a_full.tags[name]
        assert (ci_a.rio_space, ci_a.rio_address, str(ci_a.plc_iec)) == (
            full_a.rio_space,
            full_a.rio_address,
            str(full_a.plc_iec),
        )


# -- ot-sim app block -----------------------------------------------------------


def test_otsim_devices_name_their_federate_endpoint(full_files: dict[str, str]) -> None:
    """Devices outside the default federate set ``endpoint: updates``, which the
    app resolves against the device's own federate."""
    app = yaml.safe_load(full_files["phenix/ot-sim.yaml"])
    default = app["metadata"]["helics"]["federate"]
    for host in app["hosts"]:
        proto = host["metadata"].get("modbus") or host["metadata"].get("bacnet")
        if not proto:
            continue
        for dev in proto["devices"]:
            fed = dev["name"].split("/")[0]
            assert (dev.get("endpoint") == "updates") == (fed != default), dev


def test_signed_points_are_int16(full_files: dict[str, str]) -> None:
    """BESS and service power are int16 registers; the PLC declares INT."""
    app = yaml.safe_load(full_files["phenix/ot-sim.yaml"])
    infra = app["metadata"]["infrastructures"]["brewery"]
    assert infra["bess-pcs"]["p_kw"]["modbus"]["data-type"] == "int16"
    assert infra["bess-pcs"]["soc_pct"]["modbus"]["data-type"] == "uint16"
    st = full_files["openplc/plc-power/located_vars.st"]
    assert "PWR_BESS_JT01_PV AT %IW109 : INT;" in st


@pytest.mark.parametrize("variant", OTSIM_VARIANTS)
def test_every_register_has_the_scaling_of_its_point(variant: str) -> None:
    """plc-power and FUXA divide the powers of the meter and the battery by ten. A device
    that served them in whole kW would show 80 kW of import as 8."""
    plant = load(DEFAULT_PLANT, variant)
    app = yaml.safe_load(render_all(plant, allocate(plant))["phenix/ot-sim.yaml"])
    source = load_file(DEFAULT_PLANT).device_types
    served = app["metadata"]["infrastructures"]["brewery"]
    assert served
    for device, points in served.items():
        want = {
            name: {"data-type": "int16" if p.signed else "uint16", "scaling": p.scaling}
            for name, p in source[device].items()
            if p.type.startswith("analog") and p.bacnet is None
        }
        assert {name: p["modbus"] for name, p in points.items() if "modbus" in p} == want, device


def test_bacnet_host_metadata(full_files: dict[str, str]) -> None:
    """BAS controllers carry the proposed bacnet host metadata (§16)."""
    app = yaml.safe_load(full_files["phenix/ot-sim.yaml"])
    vent = next(h for h in app["hosts"] if h["hostname"] == "bas-vent")
    assert vent["metadata"]["bacnet"]["interface"] == "IF0:47808"
    assert vent["metadata"]["bacnet"]["instance"] == 3003
    infra = app["metadata"]["infrastructures"]["brewery"]
    assert infra["vent"]["co2_1_ppm"]["bacnet"] == {
        "object-type": "analog-input",
        "units": "partsPerMillion",
    }
    assert infra["vent"]["purge_fan_1"]["bacnet"]["commandable"] is True
    # A value object that takes writes is commandable too; one that is only
    # read is not.
    assert infra["coldroom"]["setpoint_f"]["bacnet"]["commandable"] is True
    assert infra["rtu-1"]["occ_mode"]["bacnet"]["commandable"] is True
    assert "commandable" not in infra["vent"]["co2_tier_1"]["bacnet"]
    assert "commandable" not in infra["coldroom"]["door_open_min"]["bacnet"]


def test_fep_and_dnp3_master(full_files: dict[str, str]) -> None:
    """rtu-der polls the DER devices and serves DNP3; utility-derms polls it."""
    app = yaml.safe_load(full_files["phenix/ot-sim.yaml"])
    hosts = {h["hostname"]: h["metadata"] for h in app["hosts"]}
    assert hosts["rtu-der"]["upstream"] == ["relay-main", "pv-inverter", "bess-pcs"]
    assert hosts["rtu-der"]["dnp3"] == {"interface": "IF0:20000"}
    assert hosts["utility-derms"] == {
        "type": "fd-client",
        "connected_rtus": ["rtu-der"],
    }
    dnp3 = json.loads(full_files["dnp3/rtu-der.json"])
    for kind, count in (("ai", 12), ("bi", 8)):  # every measurement and state, no gap
        idx = [p["index"] for p in dnp3["points"] if p["kind"] == kind]
        assert idx == list(range(count)), kind


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_the_utility_operates_its_own_points_and_no_others(variant: str) -> None:
    """The map listed every output of the power devices, so a DNP3 command could trip the
    main breaker or a feeder, or write a setpoint of plc-power's (DESIGN.md 7.5). The four
    outputs of the utility keep the index they had: the detections and the DERMS name it."""
    files = generate(DEFAULT_PLANT, variant)
    points = json.loads(files["dnp3/rtu-der.json"])["points"]
    outputs = {(p["kind"], p["index"]): p["plant_tag"] for p in points if p["kind"] in ("ao", "bo")}
    assert outputs == {
        ("bo", 4): "PWR.PV.HS01.CMD",
        ("bo", 5): "PWR.BESS.HS01.CMD",
        ("ao", 1): "PWR.PV.JC02.SP",
        ("ao", 3): "PWR.BESS.JC02.SP",
    }
    # What plc-power writes, the utility cannot.
    tags = {t["name"]: t for t in json.loads(files["tags.json"])["tags"]}
    assert all(tags[name]["written_by"] == "rtu-der" for name in outputs.values())


# -- OpenPLC ------------------------------------------------------------------------


def test_externally_written_holding_registers_are_read_with_fc3(
    full_files: dict[str, str],
) -> None:
    """The utility limit is written by rtu-der, so plc-power reads it (FC3)
    into %IW and never writes it back with FC16."""
    cfg = json.loads(full_files["openplc/plc-power/modbus_master.json"])
    pv = next(d for d in cfg if d["name"] == "pv-inverter")
    blocks = [
        (p["fc"], p["offset"], p["iec_location"], p["len"])
        for p in pv["config"]["io_points"]
    ]
    assert (16, "40001", "%QW100", 1) in blocks
    assert (3, "40002", "%IW108", 1) in blocks


def test_externally_written_coils_are_read_with_fc1(full_files: dict[str, str]) -> None:
    """rtu-der writes the inverter enables, so plc-power reads them (FC1) into
    %IX and never writes them back with FC15. The site's own enable for the
    battery, on the same coils, is still written."""
    cfg = json.loads(full_files["openplc/plc-power/modbus_master.json"])
    coils = {
        d["name"]: [
            (p["fc"], p["offset"], p["iec_location"][:3], p["len"])
            for p in d["config"]["io_points"]
            if p["fc"] in (1, 5, 15)
        ]
        for d in cfg
    }
    assert coils["pv-inverter"] == [(1, "1", "%IX", 1)]
    assert coils["bess-pcs"] == [(1, "1", "%IX", 1), (15, "2", "%QX", 1)]
    tags = {t["name"]: t for t in json.loads(full_files["tags.json"])["tags"]}
    assert tags["PWR.PV.HS01.CMD"]["written_by"] == "rtu-der"


@pytest.mark.parametrize("kind", ["analog-read", "binary-read"])
def test_written_by_needs_a_point_a_host_can_write(kind: str) -> None:
    with pytest.raises(ValueError, match="written_by applies"):
        PointSpec.model_validate({"type": kind, "written_by": "rtu-der"})


def test_opcua_and_s7_plcs_have_no_modbus_slave(full_files: dict[str, str]) -> None:
    """plc-brewhouse (OPC UA) and plc-packaging (S7) keep Modbus only south."""
    assert "openplc/plc-brewhouse/modbus_slave.json" not in full_files
    assert "openplc/plc-packaging/modbus_slave.json" not in full_files
    assert "openplc/plc-cellar/modbus_slave.json" in full_files
    fuxa = json.loads(full_files["fuxa/scada-fuxa-tags.json"])
    types = {d["name"]: d["type"] for d in fuxa["devices"]}
    assert types["plc-brewhouse"] == "OPCUA"
    assert types["plc-packaging"] == "SiemensS7"
    bh = next(d for d in fuxa["devices"] if d["name"] == "plc-brewhouse")
    tag = next(t for t in bh["tags"] if t["name"] == "BH.KTL.TT01.PV")
    assert tag["variable"] == "BH_KTL_TT01_PV" and tag["address"] is None


# -- FUXA and BACnet ----------------------------------------------------------------


def test_scada_fuxa_bacnet_leaves_broadcast_unset(full_files: dict[str, str]) -> None:
    """scada-fuxa is off the BAS subnet: Who-Is must go to 255.255.255.255.

    The OPS BBMD hears that limited broadcast and forwards it across fw-ot
    (spikes/bbmd); a directed broadcast of FUXA's own subnet would not reach
    the BAS controllers.
    """
    doc = json.loads(full_files["fuxa/scada-fuxa-tags.json"])
    bacnet = [d for d in doc["devices"] if d["type"] == "BACnet"]
    assert bacnet, "scada-fuxa reads BAS points over BACnet"
    for dev in bacnet:
        assert "broadcastAddress" not in dev["property"]


def test_bas_fuxa_reads_every_bacnet_object(
    full: Plant, full_files: dict[str, str]
) -> None:
    """bas-fuxa: one BACnet client device; memaddress is the remote device."""
    doc = json.loads(full_files["fuxa/bas-fuxa-tags.json"])
    (dev,) = doc["devices"]
    assert dev["type"] == "BACnet"
    assert dev["property"] == {
        "address": "10.30.10.10",
        "broadcastAddress": "10.30.10.255",
    }
    tags = {t["name"]: t for t in dev["tags"]}
    assert len(tags) == sum(1 for t in full.tags if t.bacnet)
    co2 = tags["FAC.VENT.AT01.PV"]
    assert (co2["address"], co2["memaddress"]) == ("0-1", "3003")
    assert tags["FAC.VENT.FAN01.CMD"]["access"] == "read-write"


def test_scada_fuxa_reads_cellar_co2_through_the_bbmds(
    full_files: dict[str, str],
) -> None:
    """§6.6 #6: scada-fuxa reads only bas-vent's CO2 objects."""
    doc = json.loads(full_files["fuxa/scada-fuxa-tags.json"])
    bac = next(d for d in doc["devices"] if d["type"] == "BACnet")
    names = {t["name"] for t in bac["tags"]}
    assert "FAC.VENT.AT04.PV" in names and "FAC.VENT.AY01.TIER2" in names
    assert not any(n.startswith(("FAC.RTU1", "FAC.CR")) for n in names)
    assert all(t["memaddress"] == "3003" for t in bac["tags"])
    assert bac["property"]["address"] == "10.20.30.10"


def test_only_the_bas_front_end_writes_bacnet(full_files: dict[str, str]) -> None:
    """§10.3: scada-fuxa never writes BACnet, so its copy of a commandable
    object (the horns) is read-only; bas-fuxa writes analog and binary objects
    but not the multi-state one, which FUXA's driver cannot write."""
    scada = json.loads(full_files["fuxa/scada-fuxa-tags.json"])
    bac = next(d for d in scada["devices"] if d["type"] == "BACnet")
    assert "FAC.VENT.XA01.CMD" in {t["name"] for t in bac["tags"]}
    assert {t["access"] for t in bac["tags"]} == {"read"}
    bas = json.loads(full_files["fuxa/bas-fuxa-tags.json"])
    tags = {t["name"]: t for t in bas["devices"][0]["tags"]}
    assert tags["FAC.VENT.XA01.CMD"]["access"] == "read-write"
    assert tags["FAC.RTU1.HS01.MODE"]["object_type"] == "multi-state-value"
    assert tags["FAC.RTU1.HS01.MODE"]["access"] == "read"
    writable = {t["object_type"] for t in tags.values() if t["access"] == "read-write"}
    assert writable <= {"analog-output", "analog-value", "binary-output", "binary-value"}


def test_bacnet_object_table(full_files: dict[str, str]) -> None:
    """Instances count from 1 per object type, in point order."""
    doc = json.loads(full_files["bacnet/bas-vent.json"])
    assert doc["device"] == {"instance": 3003, "name": "BAS-VENT-1"}
    assert (
        doc["endpoint"]["address"] == "10.30.10.22" and doc["endpoint"]["prefix"] == 24
    )
    ai = [o["instance"] for o in doc["objects"] if o["object_type"] == "analog-input"]
    # The four cellar sensors, the MUA discharge, then the three areas beyond
    # the cellar (DESIGN.md 6.7), appended so no cellar object moves.
    assert ai == [1, 2, 3, 4, 5, 6, 7, 8]
    tank = next(o for o in doc["objects"] if o["name"] == "FAC.VENT.AT05.PV")
    assert (tank["object_type"], tank["instance"]) == ("analog-input", 6)
    fan = next(o for o in doc["objects"] if o["name"] == "FAC.VENT.FAN01.CMD")
    assert fan["commandable"] and fan["object_type"] == "binary-output"
    # Every object the building federate accepts a write for is commandable,
    # and no other: the BACnet module refuses a write to the rest.
    accepted = set(json.loads(full_files["helics.json"])["federates"]["building"]["accepted_updates"])
    for host in ("bas-rtu-taproom", "bas-coldroom", "bas-vent"):
        for o in json.loads(full_files[f"bacnet/{host}.json"])["objects"]:
            assert o["commandable"] == (o["tag"] in accepted), o["name"]


def test_bas_alarms_are_evaluated_by_fuxa(full_files: dict[str, str]) -> None:
    """BACnet alarms have no PLC bit; CO2 >= 30,000 ppm is Critical (§6.5)."""
    alarms = {a["name"]: a for a in json.loads(full_files["alarms.json"])["alarms"]}
    crit = alarms["FAC.VENT.AT01.ALM_HIGHHIGH"]
    assert crit["priority"] == "critical" and crit["limit"] == 30000.0
    assert crit["evaluator"] == "fuxa" and crit["plc_iec"] is None
    assert crit["owner"] == "bas-vent"
    assert alarms["FAC.VENT.AT01.ALM_HIGH"]["limit"] == 15000.0
    held = alarms["PKG.LINE.PACKML.ALM_STATE"]
    assert held["limit"] == 11.0 and held["delay_s"] == 600.0
    jam = alarms["PKG.LABELER.YA01.ALM_STATE"]
    assert jam["suppress"] == "PKG.LINE.XS01.RUN"


def test_every_machine_that_reports_a_jam_has_the_alarm(full: Plant, full_files: dict[str, str]) -> None:
    """The keg washer/filler stood jammed without an alarm: the six on the bottling
    line had one."""
    jams = {t.name: t for t in full.tags if t.point == "jammed"}
    assert len(jams) == 6 and "PKG.KEG.YA01.PV" in jams
    alarms = {a["source"]: a for a in json.loads(full_files["alarms.json"])["alarms"]}
    for name in jams:
        alarm = alarms[name]
        assert (alarm["kind"], alarm["limit"], alarm["delay_s"], alarm["priority"]) == ("state", 1.0, 30.0, "low")
        assert alarm["cause"] == load_file(DEFAULT_PLANT).alarm_rationale["machine-jam"].cause


# -- HELICS -------------------------------------------------------------------------


def test_power_subscribes_to_every_load(full_files: dict[str, str]) -> None:
    """§9.2: the power federate subscribes to each load plantgen enumerates;
    each publisher follows its bus."""
    doc = json.loads(full_files["helics.json"])
    power = doc["federates"]["power"]
    keys = {s["key"] for s in power["subscriptions"]}
    for entry in power["loads"]:
        assert entry["key"] in keys
    assert sum(e["rated_kw"] for e in power["loads"]) == 336  # §7.2
    utl = {s["key"] for s in doc["federates"]["utilities"]["subscriptions"]}
    assert {"power/bus.boiler.energized", "power/bus.ep1.energized", "power/bus.mcc1.energized"} <= utl
    assert checks.helics_closed(load(DEFAULT_PLANT, "full"), full_files) == []
    assert doc["clock"]["start"].startswith("2026-07-15T04:30")
    assert doc["ground_truth"]["endpoint"] == "http://172.16.10.1:9200"


def test_the_clock_start_has_an_offset_and_no_second_time_zone() -> None:
    """The start's offset is the one time zone of the simulation. Without it the
    sun would follow the guest's UTC clock, six hours off from the shifts."""
    start = "2026-07-15T04:30:00"
    assert ClockSpec(start=f"{start}-06:00").start == f"{start}-06:00"
    with pytest.raises(ValidationError, match="clock.start needs a UTC offset"):
        ClockSpec(start=start)
    with pytest.raises(ValidationError, match="Extra inputs"):
        ClockSpec.model_validate({"start": f"{start}-06:00", "timezone": "Asia/Tokyo"})


@pytest.mark.parametrize(
    ("unit", "state", "problem"),
    [
        ("FV102", {"level_pct": 12.0}, "level_pct has no effect on a fermenter"),
        ("FV101", {"co2_vol": 2.6}, "co2_vol has no effect on a fermenter"),
        ("FV101", {"phase": "serving"}, "a fermenter is never serving"),
        ("BBT202", {"spund_sp_psig": 12.0}, "spund_sp_psig has no effect on a bright tank"),
        ("BBT202", {"phase": "fermenting"}, "a bright tank is never fermenting"),
    ],
)
def test_a_vessel_has_no_state_of_the_other_kind(unit: str, state: dict[str, Any], problem: str) -> None:
    """The simulation ignores such a field, in a variant and at a site."""
    with pytest.raises(ValidationError, match=f"{unit}: {problem}"):
        SimSpec.model_validate({"initial_state": {unit: state}})


def test_helics_lists_are_closed_in_every_variant() -> None:
    """Every subscription has a publisher, every RIO write is accepted."""
    for variant in VARIANTS:
        plant = load(DEFAULT_PLANT, variant)
        files = render_all(plant, allocate(plant))
        assert checks.helics_closed(plant, files) == [], variant


def test_written_points_carry_the_range_of_their_tag(full_files: dict[str, str]) -> None:
    """``update_ranges`` holds a write to what the equipment takes. A code (a
    PackML command, the panel's counter) and a bit have none."""
    feds = json.loads(full_files["helics.json"])["federates"]
    for fed in feds.values():
        assert set(fed["update_ranges"]) <= set(fed["accepted_updates"])
    brewhouse, power = feds["brewhouse"]["update_ranges"], feds["power"]["update_ranges"]
    assert brewhouse["knockout.pump_speed_pct"] == [0.0, 100.0]
    assert brewhouse["mill.speed_sp_hz"] == [0.0, 60.0]
    assert "panel.accepted" not in brewhouse and "knockout.pump_run" not in brewhouse
    assert power["bess-pcs.p_sp_kw"] == [-100.0, 100.0]
    assert set(feds["packaging"]["update_ranges"]) == {
        f"{m}.speed_sp_bpm" for m in ("filler", "rinser", "coder", "labeler", "packer")
    }


def test_detects_unpublished_subscription(
    full: Plant, full_files: dict[str, str]
) -> None:
    """A subscription nobody publishes is caught."""
    doc: dict[str, Any] = json.loads(full_files["helics.json"])
    doc["federates"]["cellar"]["subscriptions"].append(
        {"key": "utilities/nothing", "type": "double", "units": None}
    )
    files = dict(full_files, **{"helics.json": json.dumps(doc)})
    assert checks.helics_closed(full, files) == [
        "HELICS: no publisher for utilities/nothing"
    ]


# -- soh, wireguard, scorch -----------------------------------------------------------


def test_bacnet_read_property_packet() -> None:
    """The DESIGN.md §15.4 probe for Device 3003 object-name."""
    assert bacnet_read_property(3003) == "gQoAEQEEAAUBDAwCAAu7GU0="


def test_soh_flows(full_files: dict[str, str]) -> None:
    """SoH tests each PLC to its field devices, FUXA to what it polls, DNP3,
    and the explicit conduits; VyOS hosts are skipped."""
    soh = yaml.safe_load(full_files["phenix/soh.yaml"])["metadata"]
    flows = {
        (f["src"], f["dst"], f["proto"], f["port"])
        for f in soh["testCustomReachability"]
    }
    assert ("plc-cellar", "rio-cellar|IF0", "tcp", 502) in flows
    assert ("plc-power", "bess-pcs|IF0", "tcp", 502) in flows
    assert ("scada-fuxa", "plc-brewhouse|IF0", "tcp", 4840) in flows
    assert ("scada-fuxa", "plc-packaging|IF0", "tcp", 102) in flows
    assert ("utility-derms", "rtu-der|IF0", "tcp", 20000) in flows
    assert ("scada-fuxa", "bas-vent|IF0", "udp", 47808) in flows
    assert ("dmz-jump", "ews|IF0", "tcp", 3389) in flows
    assert {"fw-ot", "fw-edge", "isp-rtr", "util-rtr"} <= set(soh["skipHosts"])
    assert soh["hostProcesses"]["sim-ctl"] == [FEDERATE_PROCESS, "helics_broker", "chronyd"]
    # FUXA renames its process once it listens, so its command line does not find it.
    assert soh["hostProcesses"]["scada-fuxa"] == soh["hostProcesses"]["bas-fuxa"] == ["^FUXA"]


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_scenarios_look_for_the_daemon_of_every_time_server(variant: str) -> None:
    """The I/O and the field devices take their time from sim-ctl. No network test covers
    UDP 123, so only the process shows that a server is down."""
    path: Path = DEFAULT_PLANT.parents[1] / "phenix-configs" / f"scenario-{variant}.yml"
    apps: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["apps"]
    (soh,) = [a["metadata"] for a in apps if a["name"] == "soh"]
    (ntp,) = [a["hosts"] for a in apps if a["name"] == "ntp"]
    servers: dict[str, str] = {
        h["hostname"]: h["metadata"]["server"] for h in ntp if "server" in h["metadata"]
    }
    assert "sim-ctl" in servers
    for host, daemon in servers.items():
        assert soh["hostProcesses"][host].count(daemon) == 1, host


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_scenarios_look_for_fuxa_only_by_its_process_name(variant: str) -> None:
    """plant/soh/<variant>.yaml can add a second, looser pattern for a FUXA host."""
    path: Path = DEFAULT_PLANT.parents[1] / "phenix-configs" / f"scenario-{variant}.yml"
    apps: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["apps"]
    (soh,) = [a["metadata"] for a in apps if a["name"] == "soh"]
    # In ci, scada-fuxa is also the time server, and SoH looks for its daemon.
    fuxa: dict[str, Any] = {
        h: [p for p in patterns if p != "chronyd"]
        for h, patterns in soh["hostProcesses"].items()
        if h.endswith("-fuxa")
    }
    assert "scada-fuxa" in fuxa
    assert all(patterns == ["^FUXA"] for patterns in fuxa.values()), fuxa


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_scenarios_do_not_take_the_member_process_for_its_federate(variant: str) -> None:
    """cm-federation has the command of the federate that it starts in its own command line,
    and stays while the federate is down (DESIGN.md 15.9)."""
    path: Path = DEFAULT_PLANT.parents[1] / "phenix-configs" / f"scenario-{variant}.yml"
    apps: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))["spec"]["apps"]
    (soh,) = [a["metadata"] for a in apps if a["name"] == "soh"]
    federate = "/opt/cherrymountain/venv/bin/python -m cherrymountain_sim --federate cellar"
    assert re.search(FEDERATE_PROCESS, federate)
    assert FEDERATE_PROCESS in soh["hostProcesses"]["sim-process"]
    member = "/usr/bin/python3 -I /usr/local/bin/cm-federation member --coordinator 172.16.10.1 cellar --"
    for host, patterns in soh["hostProcesses"].items():
        for command in (federate, "ot-sim-io-module /etc/ot-sim/config.xml"):
            found = [p for p in patterns if re.search(p, f"{member} {command}")]
            assert not found, (host, found)


def test_the_documents_give_the_counts_of_the_database() -> None:
    """The numbers of the README and of the process page of the documentation
    (docs/range/process.md, which has what DESIGN.md 6.4 and 12.6 had)."""
    root: Path = DEFAULT_PLANT.parents[2]
    generated: Path = DEFAULT_PLANT.parent / "generated" / "full"
    tags: list[dict[str, Any]] = json.loads((generated / "tags.json").read_text())["tags"]
    alarms: list[Any] = json.loads((generated / "alarms.json").read_text())["alarms"]
    hosts: int = len(load(DEFAULT_PLANT, "full").hosts)
    design: str = (root / "docs" / "range" / "process.md").read_text(encoding="utf-8")
    readme: str = (root / "README.md").read_text(encoding="utf-8")
    assert f"{hosts} hosts, {len(tags)} tags, {len(alarms)} alarms" in readme
    assert re.search(rf"{hosts} hosts, {len(tags)} tags .*\s+and {len(alarms)} rationalized", design)
    field: list[dict[str, Any]] = [t for t in tags if t["source"] == "io"]
    kinds: tuple[str, ...] = ("analog-read", "analog-read-write", "binary-read", "binary-read-write")
    areas: dict[str, str] = {
        "Brewhouse": "BH",
        "Cellar": "CEL",
        "Packaging": "PKG",
        "Utilities": "UTL",
        "Electrical": "PWR",
        "Facilities (BACnet objects)": "FAC",
    }
    for title, area in areas.items():
        got = [sum(t["type"] == k and t["name"].startswith(f"{area}.") for t in field) for k in kinds]
        assert f"| {title} | {' | '.join(map(str, got))} |" in design, title
    assert f"\n{len(field)} in all." in design


def test_lite_soh_drops_soc_and_vendor_flows() -> None:
    """lite has no wazuh, malcolm, dmz-jump: their flows are dropped."""
    plant = load(DEFAULT_PLANT, "lite")
    files = render_all(plant, allocate(plant))
    soh = yaml.safe_load(files["phenix/soh.yaml"])["metadata"]
    for f in soh["testCustomReachability"]:
        assert f["src"] in plant.hosts and f["dst"].split("|")[0] in plant.hosts
    assert "phenix/wireguard.yaml" not in files


def test_x25519_rfc7748_vectors() -> None:
    """RFC 7748 §5.2 and §6.1 test vectors."""
    k = bytes.fromhex(
        "a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4"
    )
    u = bytes.fromhex(
        "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c"
    )
    assert x25519(k, u).hex() == (
        "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"
    )
    alice = bytes.fromhex(
        "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a"
    )
    pub = base64.b64encode(alice).decode()
    assert base64.b64decode(public_key(pub)).hex() == (
        "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"
    )


def test_wireguard_keys_pair_up(full_files: dict[str, str]) -> None:
    """Each side's peer key is the other side's public key."""
    app = yaml.safe_load(full_files["phenix/wireguard.yaml"])
    hosts = {h["hostname"]: h["metadata"] for h in app["hosts"]}
    server, client = hosts["dmz-vpn"], hosts["vendor-ws"]
    assert server["peers"][0]["public_key"] == public_key(
        client["interface"]["private_key"]
    )
    assert client["peers"][0]["public_key"] == public_key(
        server["interface"]["private_key"]
    )
    assert client["peers"][0]["allowed_ips"] == "10.10.20.11/32"
    assert client["peers"][0]["server_endpoint"] == "203.0.113.2:51820"
    assert derive("seed", "a") == derive("seed", "a") != derive("seed", "b")


def test_scorch_capture_lists(full_files: dict[str, str]) -> None:
    """§15.6 capture VMs and interfaces per run."""
    runs = yaml.safe_load(full_files["scorch/pcap.yaml"])["runs"]
    vms = runs["utility-outage"]["metadata"]["vms"]
    assert {"hostname": "plc-power", "interface": "IF1"} in vms
    assert runs["cellar-co2-leak"]["type"] == "pcap"


# -- failure detection ----------------------------------------------------------------


def write_plant(tmp_path: Path, data: dict[str, Any]) -> Path:
    """Write ``data`` as a plant.yaml and return its path."""
    out = tmp_path / "plant.yaml"
    out.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return out


def raw() -> dict[str, Any]:
    """plant.yaml as data."""
    return yaml.safe_load(DEFAULT_PLANT.read_text(encoding="utf-8"))


def test_detects_duplicate_ip(tmp_path: Path) -> None:
    """Two hosts with one address are caught."""
    data = raw()
    data["hosts"]["bas-vent"]["interfaces"]["IF0"]["ip"] = "10.30.10.21/24"
    with pytest.raises(PlantError, match=r"10\.30\.10\.21 is also on"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_address_outside_its_vlan(tmp_path: Path) -> None:
    """An address outside the VLAN's subnet is caught."""
    data = raw()
    data["hosts"]["ews"]["interfaces"]["IF0"]["ip"] = "10.20.31.12/24"
    with pytest.raises(PlantError, match="is not in OPS"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_signed_range_overflow(tmp_path: Path) -> None:
    """A signed range that does not fit int16 after scaling is caught."""
    data = raw()
    area = next(a for a in data["areas"] if a["id"] == "PWR")
    bess = next(u for u in area["units"] if u["id"] == "BESS")
    bess["tags"][0]["range"] = [-5000, 150]
    with pytest.raises(PlantError, match="int16"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_unknown_suppression_tag(tmp_path: Path) -> None:
    """State-based suppression must name an existing bit of the same owner."""
    data = raw()
    area = next(a for a in data["areas"] if a["id"] == "UTL")
    stm = next(u for u in area["units"] if u["id"] == "STM")
    stm["tags"][0]["alarms"][0]["suppress"] = "HS09.CMD"
    with pytest.raises(PlantError, match="suppression tag UTL.STM.HS09.CMD"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_an_unknown_recipe(tmp_path: Path) -> None:
    """A recipe that has no file is caught here, not on sim-process."""
    data = raw()
    data["variants"]["full"]["federate_sim"]["brewhouse"]["recipe"] = "no-such-beer"
    with pytest.raises(PlantError, match=r"no-such-beer\.json"):
        generate(write_plant(tmp_path, data), "full")


Mutation = Callable[[dict[str, Any]], object]


def _tag(data: dict[str, Any], area: str, unit: str, tag: str) -> dict[str, Any]:
    """One tag of the raw plant.yaml data, for mutation."""
    units = next(a for a in data["areas"] if a["id"] == area)["units"]
    tags = next(u for u in units if u["id"] == unit)["tags"]
    return next(t for t in tags if t["id"] == tag)


def _alarm(data: dict[str, Any], area: str, unit: str, tag: str, kind: str) -> dict[str, Any]:
    alarms = _tag(data, area, unit, tag)["alarms"]
    return next(a for a in alarms if a["kind"] == kind)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d["hosts"]["scada-fuxa"]["fuxa"][4].update(host="plc-powr"), "unknown host 'plc-powr'"),
        (
            lambda d: d["hosts"]["scada-fuxa"]["fuxa"][5]["tags"].append("FAC.VNET.*"),
            "'FAC.VNET.*' matches no tag of bas-vent",
        ),
        (lambda d: d["hosts"]["historian"]["interfaces"]["IF0"].update(vlan="OSP"), "unknown VLAN 'OSP'"),
        (lambda d: d["hosts"]["plc-power"]["interfaces"]["IF0"].update(vlan="OSP"), "unknown VLAN 'OSP'"),
        # A router with no interface there: the hosts of OPS had no way out of it.
        (
            lambda d: d["networks"]["OPS"].update(gateway="fw-edge"),
            "networks.OPS: the gateway fw-edge has no interface on OPS",
        ),
        (
            lambda d: d["variants"]["full"]["helics"]["broker"].update(hostname="sim-ctlx"),
            "variants.full.helics.broker: unknown host 'sim-ctlx'",
        ),
        # A host of the plant that the variant does not have. This was a KeyError.
        (
            lambda d: d["variants"]["ci"]["helics"]["broker"].update(hostname="sim-power"),
            "variants.ci.helics.broker: unknown host 'sim-power'",
        ),
        # These two ended in a traceback that did not name the entry.
        (
            lambda d: d["networks"]["DERLINK"].update(subnet="10.20.15.0/2x4"),
            "networks.DERLINK.subnet",
        ),
        (
            lambda d: d["hosts"]["historian"]["interfaces"]["IF0"].update(ip="10.20.30.11"),
            "hosts.historian.interfaces.IF0.ip",
        ),
        (lambda d: d["soh"]["conduits"][0].update(src="hmi-brewhuose"), "unknown host 'hmi-brewhuose'"),
        (lambda d: d["soh"]["conduits"][0].update(dst="scada-fuxxa"), "unknown host 'scada-fuxxa'"),
        (lambda d: d["soh"]["skip_hosts"].append("fw-edgy"), "unknown host 'fw-edgy'"),
        (lambda d: d["soh"]["host_profiles"].update({"ot-scv": {}}), "unknown host 'ot-scv'"),
        (lambda d: d["soh"]["profiles"].update({"scda": {}}), "unknown role 'scda'"),
        (
            lambda d: d["scorch"]["captures"]["cellar-co2-leak"].append("bas-vnet|IF0"),
            "unknown host 'bas-vnet'",
        ),
        (
            lambda d: d["variants"]["full"]["app"]["wazuh"]["agents"].append("historain"),
            "unknown host 'historain'",
        ),
        (
            # The list of variants that an output had before `in_slice`: it would do nothing.
            lambda d: d["federates"]["cellar"]["outputs"][0].update(variants=["full", "lite"]),
            "federates.cellar.outputs.0.variants\n  Extra inputs are not permitted",
        ),
        (
            lambda d: d["variants"]["full"]["federate_sim"].update({"utility": {}}),
            "unknown federate 'utility'",
        ),
        (
            lambda d: d["variants"]["full"]["sim"]["initial_state"].update({"FV140": {"phase": "empty"}}),
            "unknown unit 'FV140'",
        ),
        (lambda d: d["variants"]["full"]["areas"].append("PWN"), "PWN"),
    ],
)
def test_detects_a_misspelled_name(tmp_path: Path, mutate: Mutation, message: str) -> None:
    """A renderer leaves out what a variant lacks, so a name that exists nowhere
    must be an error: a whole PLC could be missing from the SCADA tags."""
    data = raw()
    mutate(data)
    with pytest.raises(PlantError, match=re.escape(message)):
        generate(write_plant(tmp_path, data), "full")


def test_a_name_of_another_variant_is_no_error(tmp_path: Path) -> None:
    """ci lacks most hosts; their conduits, sources, and captures are left out."""
    data = raw()
    assert "bas-vent" not in data["variants"]["ci"]["hosts"]
    generate(write_plant(tmp_path, data), "ci")


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda d: _tag(d, "CEL", "FV101", "TT01.SP").update(scaling=1),
            "CEL.FV101.TT01.SP has another scaling or unit than CEL.FV101.TT01.PV",
        ),
        (
            lambda d: _tag(d, "CEL", "FV101", "TT01.SP").update(units="degC"),
            "CEL.FV101.TT01.SP has another scaling or unit than CEL.FV101.TT01.PV",
        ),
        (
            lambda d: _alarm(d, "CEL", "FV101", "TT01.PV", "deviation").update(deadband=2.5),
            "deadband 2.5 never lets it clear",
        ),
        (
            lambda d: _alarm(d, "PWR", "BESS", "TT01.PV", "high").update(deadband=900),
            "deadband 900.0 never lets it clear",
        ),
        (
            lambda d: _alarm(d, "UTL", "WWN", "AT01.PV", "low").update(deadband=8.5),
            "deadband 8.5 never lets it clear",
        ),
        (
            lambda d: _alarm(d, "UTL", "WWN", "AT01.PV", "low").update(limit=9.5),
            "alarms of UTL.WWN.AT01.PV: low limit 9.5 is not below the high limit 9.0",
        ),
        (
            lambda d: _alarm(d, "PWR", "BESS", "TT01.PV", "highhigh").update(limit=100),
            "alarms of PWR.BESS.TT01.PV: high limit 122.0 is not below the highhigh limit 100.0",
        ),
        (
            lambda d: d["alarm_rationale"].update(spare=dict(d["alarm_rationale"]["fv-temp-high"])),
            "alarm_rationale.spare: no alarm uses it",
        ),
    ],
)
def test_detects_an_alarm_that_cannot_work(tmp_path: Path, mutate: Mutation, message: str) -> None:
    """The PLC compares raw registers and clears at the limit less the deadband."""
    data = raw()
    mutate(data)
    with pytest.raises(PlantError, match=re.escape(message)):
        generate(write_plant(tmp_path, data), "full")


def test_a_high_alarm_can_follow_a_setpoint(full_files: dict[str, str]) -> None:
    """The demand alarm's limit is the target that the operator set: the alarm list says
    so, and the coils of plc-power stay where its clients read them."""
    alarms = {a["name"]: a for a in json.loads(full_files["alarms.json"])["alarms"]}
    demand = alarms["PWR.MAIN.JT01.ALM_HIGH"]
    assert (demand["kind"], demand["limit"], demand["setpoint"]) == ("high", 0.0, "PWR.DMD.JY01.SP")
    assert (demand["delay_s"], demand["deadband"], demand["priority"]) == (300.0, 5.0, "medium")
    assert demand["text"] == "Demand above the target" and demand["plc_iec"] == "%QX0.0"
    changed = alarms["PWR.DMD.XS12.ALM_STATE"]
    assert (changed["source"], changed["priority"]) == ("PWR.DMD.XS12.OFFDESIGN", "low")
    assert (changed["delay_s"], changed["off_delay_s"]) == (0.0, 60.0)
    assert changed["text"] == "The demand target is not the design value"
    assert "set the target back to the design value" in changed["action"]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda d: _alarm(d, "PWR", "MAIN", "JT01.PV", "high").update(setpoint="DMD.JY09.SP"),
            "the setpoint tag PWR.DMD.JY09.SP does not exist",
        ),
        (
            lambda d: _alarm(d, "PWR", "MAIN", "JT01.PV", "high").update(setpoint="DMD.EY01.SP"),
            "PWR.DMD.EY01.SP has another owner or unit than PWR.MAIN.JT01.PV",
        ),
        (
            lambda d: _tag(d, "PWR", "DMD", "JY01.SP").update(scaling=2),
            "PWR.DMD.JY01.SP has another owner or unit than PWR.MAIN.JT01.PV, or more decimals",
        ),
        (
            lambda d: _tag(d, "PWR", "DMD", "JY01.SP").update(range=[50, 1200]),
            "a setpoint in (50.0, 1200.0) takes the limit out of the range (-500.0, 1000.0)",
        ),
        (
            lambda d: _alarm(d, "PWR", "MAIN", "ET01.PV", "low").update(setpoint="DMD.JY01.SP"),
            "only a deviation alarm and a PLC's high alarm have a setpoint",
        ),
        (
            lambda d: _alarm(d, "FAC", "VENT", "AT01.PV", "high").update(setpoint="AT02.PV"),
            "only a deviation alarm and a PLC's high alarm have a setpoint",
        ),
    ],
)
def test_detects_an_alarm_that_cannot_follow_its_setpoint(
    tmp_path: Path, mutate: Mutation, message: str
) -> None:
    """The PLC compares the two registers in the source's counts, and FUXA compares
    with a fixed number only."""
    data = raw()
    mutate(data)
    with pytest.raises(PlantError, match=re.escape(message)):
        generate(write_plant(tmp_path, data), "full")


def test_the_bess_temperature_alarms_clear_close_to_their_limits(full: Plant) -> None:
    """The span of the tag covers a runaway, so 1 % of it is no deadband for 122 °F."""
    bess = [a for a in full.alarms if a.source == "PWR.BESS.TT01.PV"]
    assert [(a.limit, a.deadband) for a in bess] == [(122.0, 4.0), (140.0, 4.0)]


def test_every_routed_wazuh_agent_is_probed(full: Plant, full_files: dict[str, str]) -> None:
    """State of Health sees an agent host that cannot reach the manager: its events
    and enrollment ports, from plantgen's checks or the hand-written ones."""
    by_hand = (DEFAULT_PLANT.parent / "soh" / "full.yaml").read_text(encoding="utf-8")
    probes: set[tuple[str, int]] = set()
    for text in (full_files["phenix/soh.yaml"], by_hand):
        for p in yaml.safe_load(text)["metadata"]["testCustomReachability"]:
            if p["dst"].startswith("wazuh|"):
                probes.add((p["src"], p["port"]))
    for agent in full.spec.app["wazuh"]["agents"]:
        if all(i.vlan != "SOC" for i in full.hosts[agent].interfaces.values()):
            assert {(agent, 1514), (agent, 1515)} <= probes


def test_detects_unreachable_ntp_source(tmp_path: Path) -> None:
    """A FIELD-only device cannot use ot-svc as its NTP source."""
    data = raw()
    data["variants"]["full"]["ntp"]["roles"]["rio"] = {"client": "chrony"}
    with pytest.raises(PlantError, match="rio-brewhouse cannot reach ot-svc"):
        generate(write_plant(tmp_path, data), "full")


def test_bacnet_point_must_fit_its_object_type(tmp_path: Path) -> None:
    """A binary-input object cannot carry a writable point."""
    data = raw()
    data["device_types"]["coldroom"]["door"]["type"] = "binary-read-write"
    with pytest.raises(PlantError, match="binary-input cannot carry"):
        load_file(write_plant(tmp_path, data))


@pytest.mark.parametrize("variant", VARIANTS)
def test_cherrymountain_app_block_matches_the_app_fixtures(variant: str) -> None:
    """phenix/cherrymountain.yaml has the shape the app's tests use."""
    plant = load(DEFAULT_PLANT, variant)
    app = yaml.safe_load(
        render_all(plant, allocate(plant))["phenix/cherrymountain.yaml"]
    )
    assert app["name"] == "cherrymountain"
    assert app["metadata"]["variant"] == variant
    hosts = {h["hostname"]: h["metadata"]["type"] for h in app["hosts"]}
    assert hosts["sim-ctl"] == "sim-ctl" and hosts["scada-fuxa"] == "fuxa"
    assert set(hosts) <= set(plant.hosts)
    # The app has no lite fixture: lite is the full block without the SOC and the DMZ.
    base = "full" if variant == "lite" else variant
    fixture = (
        DEFAULT_PLANT.parents[2]
        / "apps"
        / "cherrymountain_apps"
        / (f"cherrymountain/tests/fixtures/app-{base}.yml")
    )
    want = yaml.safe_load(fixture.read_text(encoding="utf-8"))
    want_hosts = {h["hostname"]: h["metadata"] for h in want["hosts"]}
    if variant == "lite":
        want["metadata"]["variant"] = "lite"
        del want["metadata"]["wazuh"], want_hosts["wazuh"], want_hosts["dmz-jump"]
    assert app["metadata"] == want["metadata"]
    assert {h["hostname"]: h["metadata"] for h in app["hosts"]} == want_hosts


# -- truth outputs, relief valves, and the ground-truth snapshot ---------------


def test_unit_outputs_follow_the_variant_units(full_files: dict[str, str]) -> None:
    """``unit_outputs`` publish one key per unit of the listed models: the
    fermenters' fill in every variant, the relief-valve vent on the bright
    tanks too, and only for units the variant keeps."""
    cellar = json.loads(full_files["helics.json"])["federates"]["cellar"]
    keys = {p["key"]: p for p in cellar["publications"]}
    for unit in ("fv101", "fv102", "fv103", "fv104"):
        for name in ("level_pct", "spund_gps", "psv_gps", "leak_gps"):
            assert keys[f"cellar/{unit}.{name}"]["output"] == f"{unit}.{name}"
    assert "cellar/bbt201.psv_gps" in keys and "cellar/bbt201.spund_gps" not in keys
    assert keys["cellar/bbt201.level_pct"]["device"] == "bbt201"  # LT01, not truth
    ci = load(DEFAULT_PLANT, "ci")
    ci_keys = {
        p["key"]
        for p in json.loads(render_all(ci, allocate(ci))["helics.json"])["federates"][
            "cellar"
        ]["publications"]
    }
    assert "cellar/fv101.level_pct" in ci_keys
    assert not any(k.startswith("cellar/bbt") for k in ci_keys)


def test_relief_valve_lift_switches_are_full_plant_only(full: Plant) -> None:
    """Six lift switches in the appended PSV unit, each with a High alarm; ci
    keeps its register map (test_fv_addresses_are_the_same_in_ci_and_full)."""
    psv = [t for t in full.tags if t.unit == "PSV" and not t.generated]
    assert [t.device.zone for t in psv if t.device] == [
        "FV101", "FV102", "FV103", "FV104", "BBT201", "BBT202",
    ]
    assert all(t.alarms[0].kind == "state" and t.alarms[0].priority == "high" for t in psv)
    assert not [t for t in load(DEFAULT_PLANT, "ci").tags if t.unit == "PSV"]


def test_snapshot_subscribes_the_weather_federate(full_files: dict[str, str]) -> None:
    """plant.yaml ``snapshot`` expands to the weather federate's subscriptions:
    the KPI keys and the 3D view's keys, each published by another federate,
    none of the weather federate's own."""
    doc = json.loads(full_files["helics.json"])
    subs = {s["key"] for s in doc["federates"]["weather"]["subscriptions"]}
    published = {
        p["key"]
        for name, fed in doc["federates"].items()
        if name != "weather"
        for p in fed["publications"]
    }
    assert subs <= published
    assert {
        "brewhouse/batch.completed",
        "packaging/bottles.total",
        "power/energy.kwh",
        "power/demand.peak_kw",
        "building/cellar.co2_ppm",
        "building/bas-vent.purge_fan_1_status",
        "cellar/fv103-psv.lifted",
        "cellar/fv103.level_pct",
        "power/gen-ats.on_emergency",
        "building/load.fans.kw",
    } <= subs
    assert not any(k.startswith("weather/") for k in subs)


def test_detects_unit_output_for_an_unknown_model(tmp_path: Path) -> None:
    """A unit_outputs model no unit uses (a typo) would publish nothing."""
    data = raw()
    data["federates"]["cellar"]["unit_outputs"][0]["models"] = ["fermentr"]
    with pytest.raises(PlantError, match=r"unknown unit model\(s\) \['fermentr'\]"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_unit_output_that_shadows_a_device_point(tmp_path: Path) -> None:
    """bbt201.level_pct is the bright tank's LT01 point; a truth output with
    that key would be a second publication of one HELICS key."""
    data = raw()
    outputs = data["federates"]["cellar"]["unit_outputs"]
    outputs.append({"key": "level_pct", "type": "double", "models": ["bbt"]})
    with pytest.raises(PlantError, match=r"cellar/bbt201\.level_pct is published twice"):
        generate(write_plant(tmp_path, data), "full")


def test_detects_snapshot_pattern_that_matches_nothing(tmp_path: Path) -> None:
    """A snapshot pattern with no publication behind it is a typo or a stale
    key, and the 3D view would silently lose that data."""
    data = raw()
    data["snapshot"]["keys"].append("cellar/fv*.no_such_point")
    with pytest.raises(PlantError, match=r"match no publication"):
        generate(write_plant(tmp_path, data), "full")

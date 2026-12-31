"""ferrofire field devices (docs/range/ferrofire.md).

A variant whose ``field_device`` is ``ferrofire`` runs its Modbus field hosts
on `ferrofire <https://github.com/adamsrnmsu/ferrofire>`_ in place of ot-sim.
``ferrofire field-device`` reads a bennu ``config.xml``, and a ``<helics>``
element in it makes the device a HELICS federate of its own, so there is no
phenix app to render it: plantgen writes both files of each host.

- ``ferrofire/<host>/config.xml``: the points, the Modbus server, and the map
  from HELICS keys to points.
- ``ferrofire/<host>/helics.json``: the HELICS side (name, broker, period,
  subscriptions, and one endpoint per federate the host commands).

The registers are the ones the ot-sim app gives the same devices
(:mod:`plantgen.allocate`), so the PLC program and its ``modbus_master``
config do not change. ot-sim serves an analog point as ``value * 10^scaling``
in one unsigned register. ferrofire scales a register over a range, as bennu
does: ``register = 65535 / (max - min) * (value - min)``. With ``min`` 0 and
``max`` ``65535 / 10^scaling`` that is the same product, and both truncate it,
so the two serve the same bytes for a value inside the range. (Outside it, ot-sim
wraps the number and ferrofire serves 0 or 65535.)

Writes leave as HELICS messages in the JSON form
(``<format>json</format>``): the list of ``{"tag", "value"}`` that ot-sim's
I/O module sends, which is what the federates of ``cherrymountain_sim`` read.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from plantgen.allocate import Allocation, RioRegister, rio_devices
from plantgen.model import (
    MAX_REGISTER,
    MODBUS_IO_ROLES,
    Host,
    ModbusEndpoint,
    Plant,
    PlantError,
    is_analog,
    is_writable,
)

#: Where the device reads its files on the VM (the cm-ferrofire image's unit).
CONFIG_DIR: str = "/etc/ferrofire"
#: The HELICS JSON, named in ``<config>`` relative to config.xml.
HELICS_FILE: str = "helics.json"
#: The log of the Modbus server. It has a line for each read and for each written point,
#: with no client and no value, and no limit: a PLC that polls every 100 ms makes 1.2 GB
#: of it a day. A packet capture shows more.
EVENT_LOG: str = "/dev/null"
#: ot-sim register space -> the bennu Modbus element.
ELEMENT: dict[str, str] = {
    "coil": "coil",
    "discrete": "discrete-input",
    "input": "input-register",
    "holding": "holding-register",
}
#: The host roles that a ferrofire variant cannot have, and why. ferrofire itself has a
#: DNP3 outstation and a DNP3 master.
UNSUPPORTED_ROLES: dict[str, str] = {
    "bas": "ferrofire's BACnet server maps points only to inputs and outputs, "
    "with fixed names and units",
    "fep": "plantgen writes no ferrofire config for a DNP3 gateway",
    "dnp3-master": "plantgen writes no ferrofire config for a DNP3 master",
}


def hosts(plant: Plant) -> list[Host]:
    """The variant's Modbus field hosts that serve devices, in host order."""
    return [
        h for h in plant.hosts_by_role(*MODBUS_IO_ROLES) if rio_devices(plant, h.name)
    ]


def unsupported(plant: Plant) -> list[str]:
    """What the variant has that a ferrofire device cannot serve like ot-sim."""
    errs: list[str] = []
    for host in plant.hosts_by_role(*UNSUPPORTED_ROLES):
        errs.append(
            f"ferrofire: {host.name} has role {host.role}: "
            f"{UNSUPPORTED_ROLES[host.role]}"
        )
    for host in hosts(plant):
        if (host.app or {}).get("telnet"):
            errs.append(f"ferrofire: {host.name} needs telnet, which ferrofire lacks")
        for dev in rio_devices(plant, host.name):
            for point in plant.device_types[dev.type].values():
                where = f"ferrofire: {host.name} {dev.name}.{point.name}"
                if point.bacnet is not None:
                    errs.append(f"{where} is a BACnet object")
                if point.signed:
                    errs.append(
                        f"{where} is a signed register, and ferrofire's Modbus "
                        "server has only unsigned ones"
                    )
    return errs


def register_max(scaling: int) -> float:
    """``max-value`` of a register that holds ``value * 10^scaling``.

    The device computes ``65535 / max`` as the slope; it must be the power of
    ten exactly, or a register would differ from ot-sim's by one count.
    """
    top = MAX_REGISTER / 10**scaling
    if MAX_REGISTER / top != 10**scaling:
        raise PlantError(f"ferrofire: scaling {scaling} has no exact register range")
    return top


def _point_name(reg: RioRegister) -> str:
    """The point as the federate names it in a write: ``<device>.<point>``."""
    return f"{reg.device.name}.{reg.point}"


def _kind(tag_type: str) -> str:
    return "analog" if is_analog(tag_type) else "binary"


def _points(plant: Plant, alloc: Allocation, host: str) -> list[dict[str, Any]]:
    """Every point of ``host`` in device and point order, with its I/O id.

    Read-only points are inputs (``I<n>``) and writable ones outputs
    (``O<n>``), numbered apart from 0, as a bennu config numbers them.
    """
    by_point = {(r.device.name, r.point): r for r in alloc.rio_registers.get(host, [])}
    counters = {"I": 0, "O": 0}
    out: list[dict[str, Any]] = []
    for dev in rio_devices(plant, host):
        for point in plant.device_types[dev.type].values():
            reg = by_point.get((dev.name, point.name))
            if reg is None:
                raise PlantError(
                    f"ferrofire: {host} {dev.name}.{point.name} has no register"
                )
            side = "O" if is_writable(point.type) else "I"
            out.append(
                {
                    "id": f"{side}{counters[side]}",
                    "name": _point_name(reg),
                    "kind": _kind(point.type),
                    "writable": side == "O",
                    "key": f"{dev.topic}.{point.name}",
                    "federate": dev.federate,
                    "space": reg.space,
                    "address": reg.address,
                    "scaling": point.scaling or 0,
                }
            )
            counters[side] += 1
    return out


def _text(parent: ET.Element, tag: str, text: str) -> ET.Element:
    el = ET.SubElement(parent, tag)
    el.text = text
    return el


def _map_point(parent: ET.Element, p: dict[str, Any], *, key: bool) -> None:
    el = ET.SubElement(parent, p["kind"])
    _text(el, "id", p["id"])
    _text(el, "name", p["name"])
    if key:
        _text(el, "key", p["key"])


def config_xml(plant: Plant, alloc: Allocation, host: Host) -> str:
    """The bennu ``config.xml`` of one ferrofire field device."""
    points = _points(plant, alloc, host.name)
    mb = host.modbus or ModbusEndpoint()
    root = ET.Element("SCEPTRE")
    fd = ET.SubElement(root, "field-device")
    _text(fd, "name", host.name)
    # One scan a second: the federates publish once a second (period_s).
    _text(fd, "cycle-time", str(round(_period(plant, host.name) * 1000)))
    tags = ET.SubElement(fd, "tags")
    for p in points:
        tag = ET.SubElement(tags, "external-tag")
        _text(tag, "name", p["name"])
        _text(tag, "io", p["id"])
        _text(tag, "type", p["kind"])
    server = ET.SubElement(ET.SubElement(fd, "comms"), "modbus-server")
    _text(server, "endpoint", f"tcp://{host.ip(mb.interface)}:{mb.port}")
    _text(server, "event-logging", EVENT_LOG)
    for p in sorted(
        points, key=lambda p: (list(ELEMENT).index(p["space"]), p["address"])
    ):
        reg = ET.SubElement(server, ELEMENT[p["space"]])
        _text(reg, "address", str(p["address"]))
        _text(reg, "tag", p["name"])
        if p["kind"] == "analog":
            _text(reg, "min-value", "0")
            _text(reg, "max-value", repr(register_max(p["scaling"])))
    helics = ET.SubElement(fd, "helics")
    _text(helics, "config", HELICS_FILE)
    _text(helics, "pace", "realtime")
    subscribe = ET.SubElement(helics, "subscribe")
    for p in points:
        _map_point(subscribe, p, key=True)
    for federate in _commanded(points):
        command = ET.SubElement(helics, "command")
        _text(command, "endpoint", federate)
        _text(command, "format", "json")
        for p in points:
            if p["writable"] and p["federate"] == federate:
                _map_point(command, p, key=False)
    ET.indent(root)
    header = (
        f"<!-- Generated by plantgen from plant/plant.yaml (variant {plant.variant}). "
        "Do not edit. -->\n"
    )
    return header + ET.tostring(root, encoding="unicode") + "\n"


def _commanded(points: list[dict[str, Any]]) -> list[str]:
    """The federates the host writes to, in point order."""
    return list(dict.fromkeys(p["federate"] for p in points if p["writable"]))


def _period(plant: Plant, host: str) -> float:
    """The shortest period of the federates whose devices ``host`` serves."""
    return min(plant.federates[d.federate].period_s for d in rio_devices(plant, host))


def helics_json(plant: Plant, alloc: Allocation, host: Host) -> dict[str, Any]:
    """The HELICS config of one ferrofire field device.

    The device is a federate named after its host, as an ot-sim I/O module is
    (``io_federates`` in helics.json). It runs at the wall clock with the lag
    and lead the federates of ``cherrymountain_sim`` use, so none of them waits
    for a device that is gone, and the device waits for none. Each endpoint is
    named after the federate it sends to and targets that federate's global
    updates endpoint.
    """
    points = _points(plant, alloc, host.name)
    broker = plant.spec.helics.broker
    address = plant.hosts[broker.hostname].ip(broker.interface)
    return {
        "name": host.name,
        "core_type": "zmq",
        "core_init_string": f"--federates=1 --broker_address={address}",
        "period": _period(plant, host.name),
        "realtime": True,
        "rt_lag": 1.0,
        "rt_lead": 1.0,
        "uninterruptible": True,
        "subscriptions": [
            {"key": p["key"], "type": "double" if p["kind"] == "analog" else "boolean"}
            for p in points
        ],
        "endpoints": [
            {
                "name": federate,
                "destination": f"{federate}/{plant.federates[federate].endpoint}",
            }
            for federate in _commanded(points)
        ],
    }

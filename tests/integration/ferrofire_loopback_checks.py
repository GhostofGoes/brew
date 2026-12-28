#!/usr/bin/env python3
"""Assertions for ``ferrofire_loopback.sh`` (the ferrofire field device).

The device is rio-cellar of the ferrofire variant, on this host. The checks
are a Modbus client, as plc-cellar is to the device on the range.

``read``
    Every register of rio-cellar in ``registers.json`` answers at its address,
    with the function code of its register space. The fermenter temperatures
    arrive (they are not 0) and one of them changes, so the values come from
    the running plant model and not from a default. Each register holds the value
    of the point that its tag names, which the device's control port gives by name:
    two registers in each other's place would pass every other check.
``write``
    A glycol valve coil is written with FC15 and a spunding setpoint with
    FC16, the function codes of OpenPLC's ``modbus_master``. The device sends
    both to the federate as JSON. The coil reads back, and the plant answers
    the setpoint: the head pressure of the tank falls to it, which only the
    federate's model can do.

Prints every asserted value; exits non-zero if any assertion fails.

Usage:
    python ferrofire_loopback_checks.py --port 15020 --registers registers.json \\
        --tags tags.json --ferrofire ferrofire --control tcp://127.0.0.1:15021
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from pymodbus.client import ModbusTcpClient

RIO: str = "rio-cellar"
#: Seconds to wait for the federation to start and for the plant to answer.
START_S: float = 60.0
ANSWER_S: float = 15.0
#: The tags the write phase uses: a glycol valve of FV-101, and the spunding
#: setpoint of FV-103 with the head pressure that follows it. FV-103 is under
#: pressure at the start (about 24 psia), so a setpoint 2 psi lower is still
#: above the ambient pressure, the floor of the spunding valve.
VALVE: str = "CEL.FV101.TV01.CMD"
SETPOINT: str = "CEL.FV103.PCV01.SP"
PRESSURE: str = "CEL.FV103.PT01.PV"
TEMPERATURE: str = "CEL.FV101.TT01.PV"
#: How far below the pressure the setpoint goes (2.00 psi, in counts), and how
#: close the pressure must come (the model adds noise).
DROP: int = 200
CLOSE: int = 25

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def read(client: ModbusTcpClient, reg: dict[str, Any]) -> int:
    """One register, with the function code of its space."""
    address: int = reg["otsim_register"]
    match reg["rio_space"]:
        case "coil":
            return int(client.read_coils(address, count=1).bits[0])
        case "discrete":
            return int(client.read_discrete_inputs(address, count=1).bits[0])
        case "input":
            return client.read_input_registers(address, count=1).registers[0]
        case _:
            return client.read_holding_registers(address, count=1).registers[0]


def wait_for(what: str, seconds: float, done: Any) -> bool:
    """Poll ``done()`` twice a second until it holds or ``seconds`` pass."""
    end: float = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return True
        time.sleep(0.5)
    print(f"timeout after {seconds:.0f} s: {what}", flush=True)
    return False


def points(ferrofire: str, control: str) -> dict[str, float]:
    """The value of every point by its name, from the control port of the device."""
    out: str = subprocess.run(
        [ferrofire, "probe", "--server", control, "--json", "read", "*"],
        capture_output=True, text=True, check=True, timeout=10,
    ).stdout
    return {p["tag"]: float(p["value"]) for p in map(json.loads, out.splitlines())}


def fits(raw: int, value: float, scaling: int) -> bool:
    """Whether a register holds ``value * 10^scaling``, cut to a whole number. The
    control port rounds to six decimals, so a value at an edge may be on either side."""
    scaled: float = value * 10**scaling
    return raw in {int(scaled - 1e-3), int(scaled + 1e-3)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--registers", type=Path, required=True)
    ap.add_argument("--tags", type=Path, required=True)
    ap.add_argument("--ferrofire", required=True)
    ap.add_argument("--control", required=True)
    args = ap.parse_args()

    registers: dict[str, dict[str, Any]] = {
        r["tag"]: r
        for r in json.loads(args.registers.read_text(encoding="utf-8"))["registers"]
        if r.get("rio") == RIO
    }
    # pymodbus logs each refused connection while the device starts.
    logging.getLogger("pymodbus").setLevel(logging.CRITICAL)
    client = ModbusTcpClient(args.host, port=args.port)
    check(
        wait_for("the Modbus server", START_S, client.connect),
        f"the device listens on {args.host}:{args.port}",
    )
    if failures:
        return 1

    # -- read ------------------------------------------------------------------
    check(
        wait_for(
            "a temperature from the federate",
            START_S,
            lambda: read(client, registers[TEMPERATURE]) > 0,
        ),
        f"{TEMPERATURE} arrives from the federate",
    )
    first: dict[str, int] = {tag: read(client, reg) for tag, reg in registers.items()}
    for tag, value in first.items():
        reg = registers[tag]
        print(f"     {tag:24} {reg['rio_space']:8} {reg['otsim_register']:5} = {value}")
    check(len(first) == len(registers), f"all {len(registers)} registers of {RIO} answer")
    names: dict[str, str] = {
        t["name"]: f"{t['device']}.{t['point']}"
        for t in json.loads(args.tags.read_text(encoding="utf-8"))["tags"]
        if t["name"] in registers
    }
    wrong: dict[str, Any] = {}
    for _ in range(5):  # the plant moves once a second, perhaps between the two reads
        named = points(args.ferrofire, args.control)
        now = {tag: read(client, reg) for tag, reg in registers.items()}
        if points(args.ferrofire, args.control) != named:
            continue
        wrong = {
            tag: (now[tag], named[names[tag]])
            for tag, reg in registers.items()
            if not fits(now[tag], named[names[tag]], reg["scaling"] or 0)
        }
        break
    else:
        wrong = {"every register": "the values did not hold still for one read"}
    check(not wrong, f"every register holds the point that its tag names {wrong or ''}")
    temps: list[str] = [t for t in registers if ".TT0" in t and t.endswith(".PV")]
    check(all(first[t] > 0 for t in temps), f"all {len(temps)} temperatures are set")
    check(
        wait_for(
            "a temperature that changes",
            ANSWER_S,
            lambda: any(read(client, registers[t]) != first[t] for t in temps),
        ),
        "a temperature changes (the plant model is running)",
    )

    # -- write -----------------------------------------------------------------
    valve, setpoint, pressure = registers[VALVE], registers[SETPOINT], registers[PRESSURE]
    want_valve: int = 1 - read(client, valve)
    client.write_coils(valve["otsim_register"], [bool(want_valve)])  # FC15
    check(
        wait_for(
            "the valve command",
            ANSWER_S,
            lambda: read(client, valve) == want_valve,
        ),
        f"{VALVE} reads back {want_valve} after FC15",
    )
    before: int = read(client, pressure)
    want_sp: int = before - DROP
    client.write_registers(setpoint["otsim_register"], [want_sp])  # FC16
    check(
        wait_for(
            "the setpoint",
            ANSWER_S,
            # The device turns the register into psia and the answer of the plant back
            # into a register, and cuts it: 18.08 psia comes back as 1807.
            lambda: read(client, setpoint) in (want_sp, want_sp - 1),
        ),
        f"{SETPOINT} reads back {want_sp} after FC16, or one count less",
    )
    check(
        wait_for(
            "the head pressure",
            ANSWER_S,
            lambda: abs(read(client, pressure) - want_sp) <= CLOSE,
        ),
        f"{PRESSURE} falls from {before} to the setpoint {want_sp} "
        f"(now {read(client, pressure)}): the federate took the write",
    )
    client.close()
    print("RESULT", "ok" if not failures else f"FAIL ({len(failures)})", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

---
description: Reach the engineering workstation and use its tools to read and write PLCs over Modbus, OPC UA, and BACnet, or load a PLC program again.
tags:
  - role:operator
  - role:red-team
  - component:openplc
  - component:ot-sim
  - zone:ops
  - zone:ctrl
  - protocol:modbus
  - protocol:opc-ua
  - protocol:bacnet
  - protocol:s7
  - protocol:rdp
---

# Engineering workstation

This page applies to `lite` and `full`.

The engineering workstation `ews` (10.20.30.12) is where the plant's controls engineer, and
the vendor's technician, work on the PLCs. It has the tools. You can reach it in two ways:

- Open its screen from the phenix page (click its screenshot). You're `root`.
- Create a port forward to its port 3389
  ([Connect](../get-started/connect.md#more-about-the-tunneler-and-the-phenix-page)) and use an
  RDP client as a technician. [Vendor remote access](vendor.md) has the account.

## The tools

| Task | Command on the EWS |
|---|---|
| PLC status | `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py status --plc plc-cellar --host 10.20.10.12` (expect `STATUS:RUNNING`) |
| Read a Modbus value (fermenter 101 temperature. 6600 is 66.00 °F) | `mbpoll -m tcp -a 1 -0 -1 -t 3 -r 101 10.20.10.12` |
| Write a Modbus setpoint (bright tank 201 temperature. 3500 is 35.00 °F, and the start value is 3400) | `mbpoll -m tcp -a 1 -0 -1 -t 4 -r 114 10.20.10.12 3500` |
| Read an OPC UA value from plc-brewhouse (1680 is 168.0 °F) | `/opt/ews-venv/bin/uaread -u opc.tcp://10.20.10.11:4840/openplc/opcua -n "ns=2;s=BH.HLT.TT01.PV"` |
| Load a PLC program again | `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py upload --plc plc-cellar --host 10.20.10.12 --zip /opt/cherrymountain/ews/programs/plc-cellar.zip` |
| Read and command a BACnet point | The BAC0 example in the [ot-sim notes](https://github.com/GhostofGoes/brew/blob/main/topology/phenix-injects/otsim/README.md#check-it-on-a-running-range) |

!!! warning "An upload stops the PLC for a few minutes"

    The PLC compiles the program after an upload, and it's stopped for that time, with all its
    outputs at 0. For `plc-cellar`, cooling and carbonation stop, and the filler holds without
    beer. After 5 minutes the built-in operator takes over until the program runs.

**Expect a SOC alert after a write to a life-safety point.** The detections look for a write
from the EWS to one of those points, so the blue team will see it (and should).

## The PLCs

| PLC | Address | Protocol to SCADA |
|---|---|---|
| plc-brewhouse | 10.20.10.11 | OPC UA, port 4840 |
| plc-cellar | 10.20.10.12 | Modbus TCP, port 502 |
| plc-packaging | 10.20.10.13 | S7, port 102. Read it through FUXA, because the EWS has no S7 tool |
| plc-utilities | 10.20.10.14 | Modbus TCP, port 502 |
| plc-power | 10.20.10.15 | Modbus TCP, port 502 |

OpenPLC has no web page in this version. It only has an API at `https://<plc>:8443/api` (user
`admin`).

[Registers](../reference/registers.md) has the address of every value, and
[Addressing conventions](../range/control.md#addressing-conventions) explains the off-by-one
traps before you fall into them.

Next: [Historian](historian.md).

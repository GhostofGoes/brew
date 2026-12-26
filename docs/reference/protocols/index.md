---
description: Which industrial protocol each part of the range speaks, to whom, and on which port - Modbus, DNP3, BACnet, S7, and OPC UA - with a page for each.
tags:
  - role:red-team
  - role:blue-team
  - protocol:modbus
  - protocol:dnp3
  - protocol:bacnet
  - protocol:s7
  - protocol:opc-ua
---

# Protocols

The range speaks five industrial protocols, and that's on purpose: a real plant is a pile of
purchases, and each one brought its own.

| Protocol | Port | Who speaks it | Page |
|---|---|---|---|
| Modbus TCP | TCP 502 | SCADA to three PLCs, every PLC to its field devices, and `rtu-der` to the power devices | [Modbus](modbus.md) |
| OPC UA | TCP 4840 | SCADA to `plc-brewhouse` | [OPC UA](opc-ua.md) |
| S7comm | TCP 102 | SCADA to `plc-packaging` | [S7](s7.md) |
| BACnet/IP | UDP 47808 | `bas-fuxa` to the building controllers, and SCADA to them through two BBMDs | [BACnet](bacnet.md) |
| DNP3 | TCP 20000 | The utility to `rtu-der`, over IPsec | [DNP3](dnp3.md) |

Each page has the same four things: who talks to whom, a read you can try, what the SOC sees,
and the traps.

**None of these protocols authenticates anybody here.** A device answers whoever reaches it.
What stands between an attacker and a write is the [conduit matrix](../../range/network.md#the-conduit-matrix),
and what tells the blue team about one is a rule on the source address
([Detections](../detections.md)).

!!! warning "Not run on VMs yet"

    The commands on these pages were run against parts of the range offline. Nobody has run
    them against a booted range ([Known limits](../../known-limits.md)).

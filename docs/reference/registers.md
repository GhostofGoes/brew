---
description: Every Modbus address of the plant, PLC by PLC - the table, the address, the IEC address in the program, and the field device behind it.
tags:
  - role:red-team
  - role:blue-team
  - role:developer
  - component:openplc
  - component:ot-sim
  - protocol:modbus
---

# Registers

Every register of the `full` plant, grouped by the PLC that owns it.

**Download:** [registers.csv](data/registers.csv) or [registers.json](data/registers.json).

How to read a row:

- **Modbus table and Address** are what you ask the PLC for on port 502. The address is the
  zero-based one that goes on the wire.
- **IEC address** is the same point inside the PLC program (`%IW100`, `%IX100.0`).
- **Field device and Device register** are where the PLC gets the value from, or sends it to,
  on its FIELD network.
- **SCADA** is whether FUXA may only read the point (`read`) or also write it (`read-write`).

**ot-sim numbers registers differently from the wire.** [Addressing
conventions](../range/control.md#addressing-conventions) has the three formats side by side,
and [Modbus](protocols/modbus.md) has a worked read.

This table is generated from `topology/plant/generated/full/registers.json`.

--8<-- "registers-full.md"

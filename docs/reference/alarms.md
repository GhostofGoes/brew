---
description: Every rationalized alarm of the plant by area - its limit, priority, likely cause, and what the operator does - with CSV and JSON downloads.
tags:
  - role:operator
  - role:blue-team
  - role:developer
---

# Alarms

Every alarm of the `full` plant, by area. Each one was rationalized the ISA-18.2 way: it has
a cause, a consequence, and something the operator can do about it.
[Alarms](../range/process.md#alarms) explains the philosophy and the priorities.

**Download:** [alarms.csv](data/alarms.csv) or [alarms.json](data/alarms.json).

**The PLC decides, and FUXA displays.** Every alarm is a bit that the PLC computes, and FUXA
watches the bit. Neither has a threshold the other doesn't know about.

This table is generated from `topology/plant/generated/full/alarms.json`.

--8<-- "alarms-full.md"

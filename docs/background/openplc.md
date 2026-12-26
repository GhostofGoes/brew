---
description: What OpenPLC is, how the range's five PLCs use the v4 runtime, and the behaviors of that runtime that matter in an exercise - above all, what a stop does.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:openplc
  - protocol:modbus
  - protocol:opc-ua
  - protocol:s7
---

# OpenPLC

[OpenPLC](https://autonomylogic.com/) is an open-source PLC: an editor for IEC 61131-3
programs, and a runtime that executes them on ordinary hardware. The range's five PLCs are the
[v4 runtime](https://github.com/Autonomy-Logic/openplc-runtime), one VM each.

It's a real PLC runtime running real compiled programs. It isn't a simulator of one.

## What it does here

Each PLC runs a Structured Text program from `plc/<plc>/`. A `modbus_master` plugin polls the
PLC's remote I/O, and one more plugin serves SCADA:

| PLC | SCADA protocol |
|---|---|
| `plc-brewhouse` | OPC UA (4840) |
| `plc-cellar`, `plc-utilities`, `plc-power` | Modbus TCP (502) |
| `plc-packaging` | S7comm (102) |

The runtime also has a REST API on port 8443, which is how a program is uploaded, started, and
stopped. That's what the engineering workstation's tools use
([Tour: engineering workstation](../tour/ews.md)).

## Behaviors that matter

**A stopped runtime writes 0 to every output.** An upload stops it too. So every output in the
range is designed so that 0 is its safe value. (The breaker outputs of `plc-power` used to be
close commands, and a stop opened the main breaker. They're trip commands now.)

**A stall of about a second stops the program.** A watchdog service starts it again after about
half a minute. If PLCs stop by themselves, the host is short of CPU
([Troubleshooting](../get-started/troubleshooting.md#a-plc-stopped-by-itself-and-all-its-outputs-are-0)).

**It trusts whoever writes.** Modbus has no authentication, the OPC UA server gives an
anonymous session the operator role, and the programs have no security layer
([Risks](../range/risks.md#decided-on-purpose)). This is what a lot of real plants look like.

**It keeps the last value from a lost remote I/O**, and marks nothing as stale.

**The first compile is slow.** A PLC takes 3 to 8 minutes to come up, because the runtime
compiles the program at upload.

## Learn more

- [Control system](../range/control.md) for the programs and the addressing
- [Registers](../reference/registers.md) for every address
- [Autonomy-Logic/openplc-runtime](https://github.com/Autonomy-Logic/openplc-runtime)

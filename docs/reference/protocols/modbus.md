---
description: Modbus TCP in the range - which hosts are masters and which answer, a read and a write with mbpoll from the EWS, the detections, and the addressing traps.
tags:
  - role:red-team
  - role:blue-team
  - protocol:modbus
  - component:openplc
  - component:ot-sim
  - zone:ctrl
  - zone:field
---

# Modbus

Modbus TCP is everywhere in this plant: it's how SCADA reads three of the five PLCs, and how
every PLC reads its own I/O.

## Who talks to whom

| Master | Server | Network | What for |
|---|---|---|---|
| `scada-fuxa` | `plc-cellar`, `plc-utilities`, `plc-power` | OPS to CTRL, through `fw-ot` | SCADA polling and setpoints |
| `ews` | The same PLCs | OPS to CTRL, through `fw-ot` | Engineering |
| Each PLC | Its remote I/O and devices | Its own FIELD network | Inputs and outputs |
| `rtu-der` | `pv-inverter`, `bess-pcs`, `relay-main` | FIELD-PWR | The utility's telemetry and dispatch |

All on TCP 502. [Registers](../registers.md) has every address.

**A field network has no firewall in it.** A host that gets onto FIELD-CEL can write to
`rio-cellar` directly, under the PLC. That's the
[rogue Modbus master](../../exercises/rogue-modbus-master.md) exercise.

## Try it

On the EWS, with `mbpoll`:

```shell
# Read fermenter 101's temperature from plc-cellar. 6600 is 66.00 °F.
mbpoll -m tcp -a 1 -0 -1 -t 3 -r 101 10.20.10.12

# Write bright tank 201's temperature setpoint. 3500 is 35.00 °F, and the start value is 3400.
mbpoll -m tcp -a 1 -0 -1 -t 4 -r 114 10.20.10.12 3500
```

`-0` makes the address zero-based, as it goes on the wire, and `-t 3` and `-t 4` are input and
holding registers. Values are integers with a fixed scale, which [Registers](../registers.md)
gives for each tag.

## What the SOC sees

Zeek parses Modbus, so the reads and writes are in Malcolm. The range's own rules go by who's
writing:

| Detection | Fires on |
|---|---|
| Suricata 9000110 | A Modbus write from a host other than `scada-fuxa`, the EWS, a PLC, or `rtu-der` |
| Suricata 9000170 | A coil write to `rio-utilities` from a host other than `plc-utilities`. Coil 4 is the bulk CO₂ valve |
| Suricata 9000171 | A write to a PLC's RIO output image (coil 800 and up), which no supervisory host writes |
| Suricata 9000172 | The CO₂ shutoff reset (`plc-utilities` coil 12) from a host other than `scada-fuxa` |
| Suricata 9000173 | A confined-space entry permit (`plc-cellar` coils 35 to 40) from a host other than `scada-fuxa` |
| Suricata 9000174 | A knockout inlet, the transfer permissive, or a hop valve (`rio-cellar` coils 16 to 24) from a host other than `plc-cellar` |
| Zeek `Transfer_Not_Permitted` | The transfer pump runs without its permissive (`plc-cellar` coil 81), so the relay or its coil was bypassed |
| Suricata 9000140, Zeek `Field_Host_Unknown` | A host that isn't in the plant inventory on a field VLAN |
| Zeek `Life_Safety_Write` | A write to a life-safety coil |

**A write from the EWS to an ordinary setpoint raises nothing.** The EWS is a trusted writer,
which is exactly why the [vendor path](../../range/vendor-access.md) matters.

## Traps

- **Three components count registers three ways.** ot-sim uses literal register numbers
  (30001), OpenPLC packs its holding registers back to back, and FUXA is 1-based.
  [Addressing conventions](../../range/control.md#addressing-conventions) has all of it.
- **Suricata's Modbus rules can miss a write** on a session it picked up midstream. Zeek reads
  the session the right way round ([Monitoring](../../range/monitoring.md#known-gaps-in-malcolm)).
- **A running PLC wins.** It writes its own value back within a second, so a rogue write to a
  RIO's output doesn't last while the PLC runs.

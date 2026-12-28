---
description: What ot-sim is, which devices it plays in the range, the BACnet module the range adds to it, and why you must never restart just one of its devices.
tags:
  - role:range-builder
  - role:red-team
  - component:ot-sim
  - component:bacnet-stack
  - protocol:modbus
  - protocol:dnp3
  - protocol:bacnet
---

# ot-sim

[ot-sim](https://ot-sim.patsec.dev) is a set of small modules that together act like an OT
device. One module holds the device's points, one talks to a simulation, and the others speak
protocols: Modbus, DNP3, and more. You compose a device from an XML config.

## What it does here

**Every field device of `ci`, `lite`, and `full` is ot-sim**: the remote I/O of each PLC, the protective relay, the PV
inverter, the battery's power conversion system, the transfer switch, the DER gateway, and the
three building controllers.

```mermaid
flowchart LR
  SIM[Plant simulation] -- HELICS --> IO[I/O module]
  IO --> CPU[CPU module]
  CPU --> MB[Modbus module] --> PLC[PLC]
  CPU --> DNP[DNP3 module] --> UTIL[Utility master]
  CPU --> BAC[BACnet module] --> BAS[FUXA]
```

A device's I/O module is a [HELICS](helics.md) federate. It receives what the plant simulation
publishes, and sends back what a PLC writes. The protocol modules are the device's face on the
network.

## What the range adds

- **A BACnet/IP module.** ot-sim has none, so the range ships one (built on BACpypes3) for the
  three building controllers. A version for upstream is on a branch of the ot-sim fork.
- **A patch to publish every value on every step.** Upstream sends an unchanged value only
  every 60th step. Without the patch, a write that the simulation refused read back as accepted
  for about 50 seconds.
- **A rebuild on Ubuntu noble**, with pyzmq built from source.

## Behaviors that matter

!!! note "A restarted device costs a new federation"

    A restarted I/O module can't rejoin a running federation. `cm-federation` forms a new one
    by itself, in about half a minute, and the plant goes on where it was
    ([Operations](../range/operations.md#the-federation-forms-again-by-itself)).

- **From its start until the next federation runs, a device serves 0 for every point.** That
  holds for a restart of its VM or of the whole `ot-sim.service`. When only its I/O module
  ends, it keeps its last values.
- **A device answers anyone.** There's no authentication on Modbus, DNP3, or BACnet.
- `relay-main` also has a telnet service on port 23. It's there on purpose, and there's a
  detection for it.

## Learn more

- [Control system: field devices](../range/control.md#field-devices)
- [The ferrofire variant](../range/ferrofire.md), which runs one device on another program and
  lists what differs
- [ot-sim documentation](https://ot-sim.patsec.dev) and
  [patsec/ot-sim](https://github.com/patsec/ot-sim)

---
description: What HELICS is, how the range uses it to couple seven plant models and twelve field devices, and why a federation can't take back a member that left.
tags:
  - role:range-builder
  - role:developer
  - component:helics
  - component:cm-sim
---

# HELICS

[HELICS](https://docs.helics.org/) is a co-simulation framework. Separate simulators
(**federates**) each model one thing, and a **broker** passes values between them and keeps
their clocks in step. It comes from the US national labs' grid modernization work, which is why
it's good at coupling a power model to everything else.

## What it does here

The plant's physics is seven federates, written in Python (`sim/`):

| Federate | Models |
|---|---|
| `brewhouse` | Mash, lauter, boil, and knockout |
| `cellar` | Fermentation, tank temperatures and pressures, and the CO₂ that leaves them |
| `packaging` | The bottling and kegging lines |
| `utilities` | Glycol, steam, air, CO₂ supply, water, wastewater, and CIP |
| `power` | The electrical system, on [OpenDSS](opendss.md) |
| `building` | The rooms, the HVAC, and the CO₂ in the air |
| `weather` | Denver weather. It also serves the event API and the KPIs |

Twelve [ot-sim](ot-sim.md) devices join the same federation through their I/O modules. That's
the link between physics and network: a federate publishes a temperature, an I/O module
receives it, and a Modbus module serves it to a PLC.

The root broker runs on `sim-ctl`, and all of it travels on the MGMT network, where players
can't see it.

## Behaviors that matter

- **It runs in real time.** Only fermentation kinetics are compressed (48×).
- **Nobody can join a federation that's already executing.** So a federate that dies costs a
  new federation. `cm-federation` forms it by itself, and the plant goes on where it was
  ([Operations](../range/operations.md#the-federation-forms-again-by-itself)).
- **`sim-ctl` is a single point of failure** for the simulation. Without the broker, the field
  devices hold their last values and the PLCs run on stale inputs.
- **The simulation ends after 7 days** (24 hours in `ci` and `ferrofire`).

## Learn more

- [Simulation](../range/simulation.md) for the models and the event API
- [Python API](../reference/api/index.md) for the code
- [HELICS documentation](https://docs.helics.org/)

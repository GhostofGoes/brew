---
description: What OpenDSS is and what it solves in the range - the brewery's one-line, the island on the generator, and the numbers the power devices report.
tags:
  - role:range-builder
  - component:opendss
  - component:cm-sim
---

# OpenDSS

[OpenDSS](https://opendss.epri.com/) is EPRI's distribution system simulator: you describe
buses, lines, transformers, loads, and sources, and it solves the power flow. The range drives
it from Python through
[OpenDSSDirect.py](https://github.com/dss-extensions/OpenDSSDirect.py).

## What it does here

The `power` federate holds the brewery's electrical one-line as an OpenDSS circuit: the
utility service, the main switchboard and its feeders, the emergency panel behind the transfer
switch, the PV array, the battery, and the generator.

Every second, the other federates publish what their motors, heaters, and compressors draw.
The power federate puts those loads on the circuit, solves it, and publishes the voltages,
currents, and powers that the protective relay, the inverter, and the meters then report over
Modbus and DNP3.

So when a breaker opens, a bus really is dead, and everything on it really does stop.

## One thing worth knowing

**An island needs a source.** When the site runs on its generator, the generator is modeled as
a switched voltage source so the islanded circuit still solves.

## Learn more

- [Electrical and energy](../range/power.md)
- [Exercise: utility outage](../exercises/utility-outage.md)
- [OpenDSS documentation](https://opendss.epri.com/)

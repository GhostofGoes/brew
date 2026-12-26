---
description: The control system - five OpenPLC programs, two FUXA servers, the ot-sim field devices, the historian and EWS, and the Modbus addressing traps.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - component:openplc
  - component:fuxa
  - component:ot-sim
  - component:influxdb
  - component:grafana
  - component:telegraf
  - zone:ctrl
  - zone:ops
  - zone:field
  - protocol:modbus
  - protocol:opc-ua
  - protocol:s7
  - protocol:bacnet
  - protocol:mqtt
---

# Control system

Five PLCs, two SCADA servers, about twenty field devices, a historian, and an engineering
workstation. All of it is real open-source software doing its real job: the PLCs run compiled
IEC 61131-3 programs, FUXA polls them over three different protocols, and the field devices
answer Modbus, DNP3, and BACnet from a simulation behind them.

## The PLCs

Every PLC is [OpenPLC](../background/openplc.md), the v4 runtime (4.3.2). Each one runs
`modbus_master` to poll its remote I/O, plus one northbound plugin for SCADA. The three
protocols are on purpose: a blue team should see more than Modbus.

| PLC | Area | To SCADA | What its program does |
|---|---|---|---|
| `plc-brewhouse` | Brewhouse | OPC UA | ISA-88 phase state machines, one phase per Start, sequenced by the FUXA batch engine. Altitude-aware boil detection |
| `plc-cellar` | Cellar | Modbus TCP | Glycol deadband control per zone, the fermentation profile, spunding, carbonation, the CO₂ inhibit, and the entry lockout |
| `plc-packaging` | Packaging | S7comm | Coordinates the PackML state machines of the machines, plus PackTags and interlocks |
| `plc-utilities` | Utilities | Modbus TCP | Glycol, steam, air, CO₂, RO water, wastewater, and the CIP sequence with route verification |
| `plc-power` | Electrical | Modbus TCP | Load shed, battery dispatch, the PV site limit, and the generator exercise |

The programs are Structured Text in `plc/<plc>/`, built headless with strucpp into a ZIP that
the runtime compiles at upload. The ZIPs are committed through Git LFS, and **you never edit
them or the generated config inside them by hand**
([Regenerate and test](../development/regenerate.md)).

**The programs are simpler than a real plant's.** `plc-brewhouse` uses proportional valves and
not PID. `plc-cellar` runs one fermentation profile and two fixed spunding steps.
`plc-packaging` isn't a port of a vendor PackML library. The gaps are on the
[roadmap](../development/roadmap.md), and none of them is hidden.

### What a PLC does when things go wrong

This matters to both teams, so here it is in one place.

| Event | What happens |
|---|---|
| **A stop, or a program upload** | The runtime writes 0 to every output, once. An upload stops the PLC for the minutes the compile takes |
| **A stall of about 1 second** | The watchdog stops the program: every output at 0, state `ERROR`. `cm-openplc-watch.service` starts it again after two `ERROR` readings, so the outputs are 0 for about half a minute. A program that keeps faulting backs off, up to 10 minutes |
| **A crash of the runtime's core** | It repairs itself in 17 to 24 seconds. The remote I/O keeps the last commands meanwhile |
| **`STATUS:STOPPED`** | A stop by a person: an engineer or an attacker. **Nothing restarts it**, and it stays visible in the health checks until somebody starts the program |

A phenix host that's short of CPU can stall several PLCs at once, so keep the host's load below
its number of cores.

**`STATUS:RUNNING` doesn't mean OPC UA answers.** After a stop and start, the OPC UA server of
`plc-brewhouse` answered 9 to 27 seconds later than the status said `RUNNING`.

### What a restart keeps

The runtime stores `VAR RETAIN` variables every second and restores them before the first scan.
It drops them when the program changes, and the store is on the VM's disk, which a new start of
the experiment rebuilds.

- `plc-power`: the month's demand peak, the day of the last generator exercise, and the
  operator's battery hold.
- `plc-cellar`: the entry permits and the violation latches.
- `plc-utilities`: the CO₂ shutoff latch.
- `plc-brewhouse`: that a brew is between its lauter and the end of its knockout. Not the
  phase.
- `plc-packaging`: nothing.

## FUXA

Two [FUXA](../background/fuxa.md) servers, both pinned to the 1.3.6 release and built from
source with the four protocol drivers baked in, so the range runs offline.

**scada-fuxa** is the process SCADA: the Overview, six area screens, the Batch view, and a
generated points table for each controller. It follows the ISA-101 high-performance style (gray
is normal, color means something). It also runs the one server script that's built, the ISA-88
batch engine. [Operate the plant](../tour/operate.md) is the user's view of it.

**bas-fuxa** is the building front end: one Building screen and its points table, reading the
three BACnet controllers on its own VLAN.

Everything in both projects is generated from `plant.yaml`: the devices, the tags, the alarms,
and the screens. Tag ids are derived from tag names, so the screens stay bound when the project
is regenerated.

### Who may do what

| Who | Can |
|---|---|
| A guest (any client with no session) | See every view and alarm. Write nothing |
| `operator` | Write tags from a view, and acknowledge alarms. The session lasts 12 hours |
| `admin` | Open the editor, use the project, users, and settings APIs, and `POST /api/setTagValue` |

Two of those rules hold only because the generated project says so. FUXA by itself lets anyone
acknowledge an alarm or run a server script that names no user group. So each alarm names the
Operator group, and the batch engine's script names the Administrator group.

**`POST /api/project` replaces the whole project.** It clears everything first. Worth knowing
whichever team you're on.

### The batch engine

`topology/fuxa/batch_engine.js` runs in scada-fuxa every second, with the recipe embedded. For
each of a brew's eleven phase runs it writes the setpoints and the parameter, commands Start,
waits for Complete, and commands Reset.

- It keeps its whole state in tags of FUXA's own server device, so a FUXA restart resumes the
  batch.
- It starts a brew only when the PLC is Idle, no brewhouse vessel is in entry, and
  `plc-cellar` reports a fermenter empty and lined up.
- It holds the batch with an alarm on a phase timeout, an unanswered command, or a lost PLC
  link.

[Brew a batch](../tour/brew.md) is the operator's side.

### Not built yet

A daily production report (the TTB record), and the PackTags/OEE publisher over MQTT. The
historian's Telegraf already subscribes for the second one, which is why its PackTags panel is
empty.

## Field devices

Every remote I/O, power device, and BAS controller is [ot-sim](../background/ot-sim.md),
rebuilt on Ubuntu noble. A device's I/O module is a HELICS federate
([Simulation](simulation.md)), and its protocol modules serve what the simulation publishes.

| Kind | Devices | Serves |
|---|---|---|
| Remote I/O | `rio-brewhouse`, `rio-cellar`, `rio-packaging`, `rio-utilities`, `glycol-chiller` | Modbus TCP to its PLC |
| Power devices | `relay-main`, `pv-inverter`, `bess-pcs`, `gen-ats` | Modbus TCP to `plc-power` and `rtu-der` |
| DER gateway | `rtu-der` | DNP3 outstation to the utility, Modbus client to the power devices |
| BAS controllers | `bas-rtu-taproom`, `bas-coldroom`, `bas-vent` | BACnet/IP, from a module this range adds to ot-sim |

Things that will save you an afternoon:

- **The range patches ot-sim to publish every value on every step.** Upstream sends an
  unchanged value only every 60th step. Without the patch, a write that the simulation refused
  read back as accepted for about 50 seconds.
- **Don't restart one ot-sim device in a running range.** A restarted I/O module can't rejoin
  the federation ([Operations](operations.md)).
- `relay-main` also runs ot-sim's telnet module on FIELD-PWR, port 23. Only `plc-power` and
  `rtu-der` can reach it, so a session there is lateral movement, and there's a detection for
  it.
- The OEM-style local logic (chiller staging, the BAS interlocks, the PV limit rule, the relay
  trip) lives in the simulation for now, not in ot-sim `logic` blocks.
- opendnp3, which ot-sim's DNP3 is built on, reached end of life in 2022. Its ports are
  reachable only inside the range.

## Historian and engineering workstation

**`historian`** is InfluxDB 2, Telegraf, Mosquitto, and Grafana.

- FUXA's DAQ writes to the buckets `scada` and `bas`, kept 30 days.
- A fourth bucket, `records`, is kept three years. A daily task copies the series a TTB or
  excise audit draws on: packaging counts, bright tank levels, fermenter extract. That's what
  27 CFR 25.300 asks a brewery to keep.
- It stays on InfluxDB 2 because the dashboards and the records task are written in Flux,
  which InfluxDB 3 doesn't support.
- Grafana has one starter dashboard. The energy, demand cost, and glycol panels aren't built.

**`ews`** is an Ubuntu desktop with the OpenPLC Editor, a browser, Wireshark, `mbpoll`, BAC0,
pymodbus, and the asyncua command-line tools, plus xrdp for vendor sessions.
[Engineering workstation](../tour/ews.md) shows the tools in use.

## Addressing conventions

Three components, three ways to count. **This is where off-by-one errors live.**

| Component | Convention |
|---|---|
| ot-sim | Literal register numbers: coils from 1, discrete inputs from 10001, input registers from 30001, holding registers from 40001. The first input register is read with FC4 at 30001 |
| OpenPLC `modbus_slave` | Coils are `%QX` bits from 0. Holding registers are packed back to back: `%QW`, then `%MW`, then `%MD` (2 registers each), then `%ML` (4 each). So `%MW0` of `plc-cellar` is holding register 106 in `full` and `lite`, and 104 in `ci` |
| FUXA Modbus | A `memaddress` area (0, 100000, 300000, 400000) plus a **1-based** address. FUXA subtracts 1 |
| Suricata `modbus: address` | Counts from 1, so a rule names the coil number plus 1 |

plantgen assigns every address from `plant.yaml` and renders all the formats from that one
source, so you shouldn't have to do this arithmetic. [Registers](../reference/registers.md) has
the result.

Two rules keep it honest:

- **Registers are contiguous.** OpenPLC and FUXA both read blocks, and ot-sim rejects a read of
  an unconfigured address. A check fails on gaps.
- **Adding one `%QW` moves every `%MW`** of that PLC. So regenerate and rebuild the ZIP
  together, every time.

## The tag database

`topology/plant/plant.yaml` is the single source of truth for the plant: every host, tag, and
alarm. A tag looks like this:

```yaml
- id: TT01
  desc: FV-101 side temperature
  type: analog-read
  units: degF
  range: [20, 90]
  scada: {protocol: modbus, area: holding}
  alarms:
    - {kind: deviation, limit: 2.0, delay: 15m, priority: high,
       cause: glycol valve stuck or chiller fault,
       action: check TV01 and glycol supply}
```

Tag names follow ISA-5.1 inside the ISA-88 hierarchy: `<AREA>.<UNIT>.<LOOP><FUNC><NN>.<ATTR>`.
`CEL.FV101.TT01.PV` is the cellar, fermenter 101, temperature transmitter 1, process value.
[Tags](../reference/tags.md) and [Alarms](../reference/alarms.md) list them all, generated from
this file.

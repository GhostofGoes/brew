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
| `plc-cellar` | Cellar | Modbus TCP | Glycol deadband control per zone, the fermentation profile, spunding, the knockout inlets, the transfer permissive, carbonation, the CO₂ inhibit, and the entry lockout |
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

### The S7 server needs a patch

The `s7comm` plugin of OpenPLC 4.3.2 gets the size of a request from Snap7 in elements of the
type that the client names, and the address of a bit in bits. It takes both for bytes. So a
client that wrote a `WORD`, an `INT`, or a `REAL` got an OK and nothing was stored, one that
read it got 0, and a bit was looked for at another address.

FUXA reads the data blocks as bytes and writes a tag as one `WORD`. **So the values of
`plc-packaging` were right on its screens, and the operator's buttons did nothing.**

The `cm-openplc` image patches the plugin: a request that's answered OK is done, whatever its
type, and one that goes past the end of a block is refused whole. The fault is in the server
and every S7 client meets it, so FUXA is left as it is. Version 4.4.1 and the development
branch of December 2026 have the same file, so the patch stays with an update. Another version
of the file fails the image build.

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
  `plc-cellar` reports a fermenter that's empty and ready for wort.
- It holds the batch with an alarm on a phase timeout, an unanswered command, or a lost PLC
  link. Time without power doesn't count against a phase: an outage of 5 minutes moves its
  limit by 5 minutes. A phase that has stood without power for 2 hours, in one outage or in
  several, is held with the same alarm and a reason of its own.
- **At the knockout it selects the reserved fermenter at `plc-cellar`** (`CEL.KO.XC01.SEL`, its
  one write to that PLC), and starts the phase when the vessel's inlet is open. It writes the
  selection again whenever it's gone while the wort runs, and clears it after the phase or an
  Abort.
- An inlet that doesn't open in ten minutes raises the alarm of a fermenter that isn't there,
  and the view says that it's the inlet. If the vessel is lost in the middle of a knockout (an
  entry, the CIP line), the operator selects another one that's empty and ready, and the engine
  goes on with it.
- The panel's second counter takes back requests whose brews haven't started
  (`withdraw-batch`, [Events by hand](../exercises/events.md)).

[Brew a batch](../tour/brew.md) is the operator's side.

### Writes, checked

**Every tag that an operator may write was checked in Docker.** A FUXA 1.3.6 server with the
generated projects wrote each one, over S7, OPC UA, Modbus, and BACnet, and another client read
it back at the PLC or at the BACnet module. On the packaging views, in a browser, Reset, Start,
Stop, Hold, Unhold, the mode, and the speed reached the simulated line.

Some values change after they arrive, as meant: the program clears a command that it has
taken, limits a setpoint to its range, and writes a fermenter's setpoints itself while that
fermenter's profile is on. FUXA cuts a Modbus value to a whole register, so a setpoint can
arrive 0.01 low (2.55 vol as 2.54).

**A Modbus write waits for the poll** (`socketReuse: ReuseSerial` on the device). FUXA
otherwise sends it while the poll waits for a reply, and OpenPLC's Modbus server loses one of
two requests that arrive together: in Docker, 8 of 1,448 writes weren't stored, and none of
1,468 with the setting. It has a cost. After the link to a PLC was cut for a minute or two,
FUXA showed fresh values 15 to 49 s after its return, and 1 to 23 s without the setting.

### Not built yet

A daily production report (the TTB record), and the PackTags/OEE publisher over MQTT. For the
second one, the historian's Telegraf already subscribes to the topics under
`cherrymountain/frontrange/` (at a site of [the fleet](../multisite/index.md), the site's own
name is the second level). Nothing publishes there yet, so the PackTags panel is empty.

## Field devices

Every remote I/O, power device, and BAS controller is [ot-sim](../background/ot-sim.md),
rebuilt on Ubuntu noble. A device's I/O module is a HELICS federate
([Simulation](simulation.md)), and its protocol modules serve what the simulation publishes. One
small variant puts another program in the place of `rio-cellar`'s, to compare the two
([The ferrofire variant](ferrofire.md)).

| Kind | Devices | Serves |
|---|---|---|
| Remote I/O | `rio-brewhouse`, `rio-cellar`, `rio-packaging`, `rio-utilities`, `glycol-chiller` | Modbus TCP to its PLC |
| Power devices | `relay-main`, `pv-inverter`, `bess-pcs`, `gen-ats` | Modbus TCP to `plc-power` and `rtu-der` |
| DER gateway | `rtu-der` | DNP3 outstation to the utility, Modbus client to the power devices |
| BAS controllers | `bas-rtu-taproom`, `bas-coldroom`, `bas-vent` | BACnet/IP, from a module this range adds to ot-sim |

Things that will save you an afternoon:

- **The range patches ot-sim to publish every value on every step.** Upstream sends an
  unchanged value only every 60th step. Without the patch, a write that the simulation refused
  read back as accepted for about 50 seconds. The patched module also sends no value that
  hasn't come yet. (HELICS reads true and -1e49 for a value that nobody publishes, which would
  be every CO₂ tier and the horn at `bas-vent` while a federation runs without the building
  federate.)
- **A restarted I/O module can't rejoin the federation.** So the CPU module of a device starts
  the member process of `cm-federation`, which starts the I/O module in each new federation
  ([Operations](operations.md#the-federation-forms-again-by-itself)).
- **The register numbers are plantgen's.** The `ot-sim` app counts the points of a device in
  the order of the scenario's keys, which phenix hands it in alphabetical order. plantgen
  counts in the order of `plant.yaml`, and the PLCs poll by its numbers. So the
  `cherrymountain` app puts plantgen's number on every Modbus register and DNP3 point. Without
  that, a PLC would read the gravity of a fermenter as its pressure.
- **`rtu-der` has only the utility's points.** The `ot-sim` app gives a gateway every register
  of the devices behind it, and the `cherrymountain` app takes out the ones that aren't in
  plantgen's `dnp3/rtu-der.json` ([Power](power.md#the-utility-der-link)). If a point of that
  file is missing, the start fails.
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
- Grafana has one starter dashboard: fermentation temperatures, apparent extract, and, where
  the plant has packaging, PackTags. The energy, demand cost, and glycol panels aren't built.

**`ews`** is an Ubuntu desktop with the OpenPLC Editor, a browser, Wireshark, `mbpoll`, BAC0,
pymodbus, and the asyncua command-line tools, plus xrdp for vendor sessions.
[Engineering workstation](../tour/ews.md) shows the tools in use.

## Addressing conventions

Three components, three ways to count. **This is where off-by-one errors live.**

| Component | Convention |
|---|---|
| ot-sim | Literal register numbers: coils from 1, discrete inputs from 10001, input registers from 30001, holding registers from 40001. The first input register is read with FC4 at 30001. The number is plantgen's, which the `cherrymountain` app puts into the config |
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

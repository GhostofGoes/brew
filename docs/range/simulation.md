---
description: The HELICS co-simulation behind the range - the seven federates, the physical models, the compressed clock, the event API, and the ground truth.
tags:
  - role:range-builder
  - role:developer
  - component:cm-sim
  - component:helics
  - component:opendss
  - component:ot-sim
  - zone:mgmt
  - protocol:http
---

# Simulation

Everything the PLCs read is made up by a simulation. It's the part of the range that makes the
plant behave like a plant: the mash converts, the beer ferments, the battery shaves the peak,
the cellar fills with CO₂ when a valve is left open. It runs as a set of
[HELICS](../background/helics.md) federates on the out-of-band MGMT network, well away from the
plant's own VLANs.

## The architecture

```mermaid
flowchart TB
  subgraph MGMT["MGMT plane (simulation, white cell)"]
    BRK["sim-ctl: HELICS broker,<br/>weather, event API,<br/>ground-truth Grafana"]
    PROC["sim-process: brewhouse,<br/>cellar, utilities, packaging"]
    PWR["sim-power: OpenDSS"]
    BLD["sim-building: RC models"]
  end
  subgraph FIELD["Field devices (ot-sim io federates)"]
    RIO["rio-* / glycol-chiller"]
    PDEV["relay-main, inverters,<br/>generator"]
    BDEV["bas-* (BACnet)"]
  end
  BRK --- PROC & PWR & BLD
  PROC <--> RIO
  PWR <--> PDEV
  BLD <--> BDEV
  PROC -- "load kW" --> PWR
  PWR -- "bus energized" --> PROC
  PROC -- "cellar CO₂" --> BLD
  BRK -- weather --> PROC & PWR & BLD
  RIO -- Modbus --> PLCS["OpenPLC (field devices)"]
```

Each field device's ot-sim `io` module (in the `ferrofire` variant, the device itself) is a HELICS
federate: it subscribes to the values
it exposes over its protocol, and it forwards the writes it receives (operator and PLC commands)
to the federate that owns them. So a PLC writes Modbus to a RIO, the RIO hands the write to the
simulation, the simulation moves the plant, and the PLC reads the result back. That loop carries
a one-step (1 second) latency by design.

## The seven federates

| Federate | Host | Models |
|---|---|---|
| `weather` | sim-ctl | Denver weather (from an EPW file or synthetic), the event API, and the KPIs |
| `brewhouse` | sim-process | Mash, lauter, boil, whirlpool, knockout |
| `cellar` | sim-process | Fermentation kinetics, spunding, CO₂ venting, the bright tanks |
| `utilities` | sim-process | Glycol, steam, air, CO₂ supply, RO water, wastewater, CIP |
| `packaging` | sim-process | The PackML bottling and keg lines |
| `power` | sim-power | The OpenDSS electrical model, the tariff, the battery, and the generator |
| `building` | sim-building | The RC room models and the BAS logic |

HELICS has no wildcard subscriptions, so plantgen enumerates every key from `plant.yaml`. The
federates run in HELICS real-time mode with a one-second tolerance, which means **a late or lost
federate holds nobody up:** HELICS grants each time request within the tolerance, and the others
go on with its last values. That's what keeps the range running when one device dies, and it's
also why the health API has a `degraded` state ([Operations](operations.md)).

The models are one Python package, `sim/cherrymountain_sim`, built on SimPy and
OpenDSSDirect.py. The [Python reference](../reference/api/index.md) has its API, and
[Model equations](../reference/models.md) has the math (the mash kinetics, the boiling-point
elevation, the Tinseth bitterness, the OpenDSS one-line). Every model is checked against hand
calculations and published values in the tests.

## The clock

The brewhouse, packaging, building, and power run in **real time**. A double-brew day takes
about 11.5 hours of wall time, and no setting shortens it.

**Fermentation is compressed**, 48× by default, so a simulated day takes 30 minutes and a full
primary fermentation shows in about 2.5 to 3 hours. The compression follows one rule that keeps
it from distorting the rest of the plant:

- The kinetic state (sugar, ethanol, biomass, diacetyl) advances 48× faster.
- **The fluxes it exports run at the real-world rate.** The CO₂ release, the fermentation heat,
  and the loads are published at the real rate for the tank's current state, not the compressed
  rate. Without this, a compressed CO₂ release would be about 48× too high, and fermentation
  heat would swamp the chiller.
- Tank thermal and fluid dynamics, PLC control, and alarm delays all run in wall time.

A fermenter waiting for the second brew of a brew day runs at 1× until it's full, so the first
brew isn't finished beer by the time the second arrives.

The plant starts mid-production, so every phase is visible within the first two hours: one
fermenter clean and empty (so its knockout inlet can open for the day's brew), one on day 2,
one dry-hopping, one cold crashing, one bright tank carbonating, and one on line to the
filler. The clock starts on a summer Wednesday at 04:30, ahead of the 05:00 brew.
`clock.start` and `clock.speedup` in `plant.yaml` change it
([regenerate afterward](../development/regenerate.md)). The on-peak window (16:00 to 21:00 in
summer) arrives after about 11.5 hours of wall time. To see the battery shave a peak sooner,
set `clock.start` to 14:30 (`2026-07-15T14:30:00-06:00`).

**The wort goes into the fermenter whose knockout inlet is open.** The batch engine selects
it, and `plc-cellar` opens it. With every inlet shut, the knockout pump moves nothing, and the
wort stays in the kettle.

## The event API

The weather federate on `sim-ctl` serves a small HTTP API on `127.0.0.1:8081`, reached through
the autotunnel. It's how the white cell drives the plant and reads ground truth. `ci` has no
event API.

| Path | What it does |
|---|---|
| `GET /api/v1/health` | `ok`, `starting`, `stalled`, or `degraded`, with the silent federates named |
| `POST /api/v1/events` | Injects an event ([Events by hand](../exercises/events.md)) |
| `GET /api/v1/events` | Lists the injected events |
| `GET /api/v1/kpis` | Batches, bottles, kegs, energy, demand, and compliance figures |
| `GET /api/v1/state` | Every value of the plant, as cm-viz reads it |

The API accepts an event while the federation isn't running yet and applies it when it starts.
It answers 400 for an event the plant can't use, and 503 when the federate that owns the event
has gone silent ([the replies](../exercises/events.md#what-the-api-answers)).

**A KPI that no federate of the plant publishes is `null`, not 0.** That's the energy, the
demand, and the generator hours at a site without on-site power, and the packaging figures at
one without a packaging line. `full` and `lite` have every federate, and
[two sites of the fleet](#at-a-site-of-the-fleet) don't.

## Ground truth

Every federate writes its true state every 10 seconds to an in-experiment OpenSearch node on
`sim-ctl`, in indexes named `cherrymountain-truth-<federate>-<date>`. Each document carries the
wall clock and the simulated time, so it lines up with Malcolm and Wazuh.

- It holds the values the federate published, sensor noise included, and the noise-free model
  state.
- **Each scenario event has its own documents:** one when the API accepts it (`accepted`), and
  one when the owning federate changes the model (`applied`) or can't use it (`dropped`). An
  event that was accepted with no second document didn't reach its federate.
- Grafana on `sim-ctl` shows the white-cell view ([The white cell](../tour/white-cell.md)).

Ground truth is deliberately separate from the blue team's Malcolm view, so an exercise can
compare what happened with what was observed. The ground truth uses the range's own fermentation
curves, because no public fermentation time-series dataset exists.

## At a site of the fleet

Each site of [the multi-site fleet](../multisite/index.md) has a simulation of its own, with a
federate for each part that the site has. Colorado Springs has no `power` federate, and Fort
Collins, the brewpub, has neither `power` nor `packaging`. In place of what a missing federate
would publish, the others take a constant: the `default` in `plant.yaml`, or the site's
`input_defaults` in `topology/plant/sites.yaml`. So without `power`, the buses are always
energized, and at the brewpub the taps draw the same flow of beer day and night
([The four sites](../multisite/sites.md#what-each-site-has)).

**The brewpub's serving tank starts almost empty on purpose** (`initial_state` in `sites.yaml`).
If it started 70% full, as in `full`, the taps would pour for two days before the cellar crew
could free a fermenter. In an offline run, an extra double batch on the first morning waited 43
hours for one. From 12%, it doesn't wait. But if the range starts on a Sunday or a Monday, an
extra batch on the first or second day still delays Wednesday's brews.
[The archive](../archive/simulation-validation.md) has the runs behind these numbers.

## What's been tested, and what hasn't

The simulation has run for real in a lot of ways: every model against hand calculations, a full
24-hour run under a real HELICS broker, 7-day load runs for a July and a January week, and the
whole control path (the compiled PLCs and the FUXA batch engine) through a double-brew day. The
table of results is in the archive.

**What it hasn't done is run on a phenix host, as ot-sim devices inside VMs, with real network
in between.** That's the first boot, and it's where [Risks](risks.md) lives.

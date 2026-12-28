---
description: What the range is, the plant it simulates, the honest state of what has and hasn't booted, and a map to every design page.
tags:
  - role:range-builder
  - role:developer
---

# The range

This section is the design: what the brewery is, how its control system is built, how the
network is cut up, and how it all runs under phenix. It's written for someone who'll change
the range, judge it, or defend it, not just run it. If you only want to run it, you want
[Get started](../get-started/index.md).

The exhaustive version, with every number and every citation, is the original design document,
kept whole at `legacy/DESIGN.md` in the repository. These pages rewrite it, and the parts they
cut are in [the archive](../archive/index.md). Where a comment in the code says "DESIGN.md §12.3", the
[design-section map](../development/design-map.md) tells you which page that is now.

## What it is

CherryMountain Brewery is a notional production brewery and taproom on Colorado's Front
Range: a 15-barrel brewhouse, four 30-barrel fermenters, and about 2,500 barrels a year. The range simulates its whole control system: the brewhouse, the cellar, the packaging
line, the utilities, the building, and the electrical service, with real PLC programs, real OT
protocols, a real SCADA front end, and a real blue-team stack. It runs on
[phenix](../background/phenix.md), which runs on [minimega](../background/minimega.md).

It exists to train and to test: operators on the plant, red teams on the attack surface, blue
teams on the detections, and tool builders on a plant that behaves like a plant.

## The plant

```mermaid
flowchart TB
  SILO[Grain silo] --> MILL[Mill] --> MLT[Mash tun]
  RO[RO water] --> HLT[Hot liquor] --> MLT
  MLT -- runoff --> KETTLE[Kettle] -- knockout --> HX[Heat exchanger] --> FV[Fermenters<br/>FV-101..104]
  GLY[Glycol] -.-> FV
  FV -- transfer --> BBT[Bright tanks<br/>BBT-201/202]
  CO2[CO₂] -.-> BBT
  BBT --> BOT[Bottling line] --> WH[Cold room]
  BBT --> KEGL[Keg filler] --> WH
```

It follows the ISA-88 model: the brewhouse and cellar are batch, the two packaging lines follow
PackML, and utilities, facilities, and electrical sit outside batch control.
[Process design](process.md) walks each area.

The recipe it brews is "Fire of the Phenix," a notional West Coast IPA. The plant brews on Mondays
and Wednesdays, packages on weekdays, and ferments around the clock, 48 times faster than real
time.

## The honest state

**Nothing has booted on a real phenix host yet.** Every number in these pages that depends on a
running range is marked, and the gaps are collected in [Risks and open questions](risks.md).
Much of the plant and the control logic has run for real outside a VM: the simulation, the PLC
programs through the compiler, the batch engine, the BACnet and DNP3 modules, the Malcolm
pipeline against a stand-in mirror. [Known limits](../known-limits.md) has the short version
for someone about to run it.

## One site, and the fleet

These pages describe one site, the Front Range brewery, in the variants `full`, `lite`,
`ci`, and `ferrofire`. A multi-site variant is in progress: four breweries and a head office, joined by a VPN
over a mock internet. Each site is a version of this plant, with parts left out or networks
moved, so most of what's here holds there too. **The files of its sites and its WAN exist, and
no site has started yet.** [The multi-site fleet](../multisite/index.md) says what's there.

## The pages

| Page | What it covers |
|---|---|
| [Goals and non-goals](goals.md) | What it's for, what it leaves out, and where those things would attach |
| [Process design](process.md) | The plant: every area, its equipment, and its control strategy |
| [Electrical and energy](power.md) | The one-line, the loads, the PV, battery, and generator, and the demand control |
| [Building automation](building.md) | The BAS: the taproom, the cold room, and the ventilation controller |
| [CO₂ life safety](co2-life-safety.md) | The gas detection, the purge fans, and the two shutoff relays |
| [Confined-space entry](confined-space.md) | The vessel entry lockout that a control system can enforce |
| [Simulation](simulation.md) | HELICS, the federates, the models, and the event API |
| [Network](network.md) | The Purdue zones, the VLAN and IP plan, the conduit matrix, and the protocols |
| [Control system](control.md) | OpenPLC, FUXA, the ot-sim field devices, and the addressing conventions |
| [The ferrofire variant](ferrofire.md) | `ci` with another program in its field device, and what differs |
| [Vendor remote access](vendor-access.md) | The WireGuard-to-Guacamole-to-EWS path, and its controls |
| [Monitoring](monitoring.md) | What Malcolm and Wazuh see, the detections, and retention |
| [phenix integration](phenix.md) | The topology layout, the apps, the variants, SoH, and SCORCH |
| [The 3D view](cm-viz.md) | The white cell's view of ground truth, and why it's fenced in |
| [Operations](operations.md) | Host fit, the boot-time budget, what a restart resets, and how the simulation fails |
| [PLC secure coding](plc-security.md) | How the PLC programs measure against the Top 20 Secure PLC Coding Practices |
| [Risks and open questions](risks.md) | Everything unverified, and the known weak spots |
| [Standards and regulations](standards.md) | The codes a real brewery answers to, and what the range does with each |
| [Licensing](licensing.md) | The license of everything installed, and what was left out for its license |

The features that aren't merged have their own pages under
[What's not merged yet](../development/unmerged/index.md).

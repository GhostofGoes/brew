# CherryMountain Brewery

[![CI](https://github.com/GhostofGoes/brew/actions/workflows/ci.yml/badge.svg)](https://github.com/GhostofGoes/brew/actions/workflows/ci.yml)
[![Images](https://github.com/GhostofGoes/brew/actions/workflows/images.yml/badge.svg)](https://github.com/GhostofGoes/brew/actions/workflows/images.yml)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)

An open-source OT cyber range for [phenix](https://github.com/sandialabs/sceptre-phenix):
a notional Colorado microbrewery with its process, PLCs, SCADA, power and
building systems, a SOC, and a vendor's way in.

To run it, follow the [user guide](USER_GUIDE.md). A multi-site variant is in
progress: four breweries and a head office, which a VPN over a mock internet
joins. The files of its four sites and of its WAN exist, and no site has started
yet. [The multi-site variant](USER_GUIDE.md#the-multi-site-variant-fleet) in the
guide shows how to run the parts that exist, and
[docs/multisite/PLANS.md](docs/multisite/PLANS.md) has the plan.

```mermaid
flowchart TB
  subgraph EXT["Outside the brewery"]
    direction LR
    VWS["vendor-ws<br/>VENDOR 198.51.100.0/24"]
    TRAFFIC["inet-traffic<br/>INET 203.0.113.0/24"]
    DERMS["utility-derms<br/>UTIL 192.0.2.0/24"]
    ISP{{"isp-rtr"}}
    URTR{{"util-rtr"}}
  end
  FWEDGE{{"fw-edge<br/>NAT, WireGuard DNAT, IPsec to util-rtr"}}
  subgraph CORP["CORP 10.10.10.0/24"]
    CWS["corp-ws"]
  end
  subgraph DMZ["DMZ 10.10.20.0/24"]
    direction TB
    VPN["dmz-vpn<br/>WireGuard"]
    JUMP["dmz-jump<br/>Guacamole"]
    VPN ~~~ JUMP
  end
  FWOT{{"fw-ot<br/>default drop between the OT zones"}}
  subgraph OPS["OPS 10.20.30.0/24"]
    direction TB
    FUXA["scada-fuxa"]
    HIST["historian"]
    EWS["ews"]
    SVC["ot-svc<br/>NTP, DNS, syslog, BBMD"]
    FUXA ~~~ HIST ~~~ EWS ~~~ SVC
  end
  subgraph HMI["HMI 10.20.20.0/24"]
    HMIS["hmi-brewhouse<br/>hmi-packaging"]
  end
  subgraph CTRL["CTRL 10.20.10.0/24"]
    PLCS["plc-brewhouse, plc-cellar, plc-packaging<br/>plc-utilities, plc-power"]
  end
  subgraph FIELD["FIELD islands, one per PLC, not routed"]
    direction TB
    RIOS["rio-brewhouse, rio-cellar, rio-packaging<br/>rio-utilities, glycol-chiller<br/>10.20.11.0/24 to 10.20.14.0/24"]
    PDEVS["relay-main, pv-inverter<br/>bess-pcs, gen-ats<br/>FIELD-PWR 10.20.16.0/24"]
    RIOS ~~~ PDEVS
  end
  subgraph DERLINK["DERLINK 10.20.15.0/24"]
    RTU["rtu-der<br/>DNP3 gateway"]
  end
  subgraph BAS["BAS 10.30.10.0/24"]
    BFX["bas-fuxa, bas-bbmd"]
    BASD["bas-rtu-taproom<br/>bas-coldroom, bas-vent"]
  end
  subgraph SOC["SOC 10.40.10.0/24"]
    SOCH["malcolm, wazuh<br/>soc-analyst, soc-purple"]
  end
  subgraph MGMT["MGMT 172.16.0.0/16: the simulation, out of band"]
    SIM["sim-ctl, sim-process<br/>sim-power, sim-building"]
  end
  VWS --- ISP
  TRAFFIC --- ISP
  DERMS --- URTR
  URTR --- ISP
  ISP --- FWEDGE
  FWEDGE --- CORP
  FWEDGE --- DMZ
  DMZ --- FWOT
  FWOT --- OPS
  FWOT --- HMI
  FWOT --- CTRL
  FWOT --- DERLINK
  FWOT --- BAS
  FWOT --- SOC
  PLCS --- RIOS
  PLCS --- PDEVS
  RTU --- PDEVS
  SIM -. "HELICS" .- RIOS
  SIM -. "HELICS" .- PDEVS
  SIM -. "HELICS" .- BASD
```

The network of the full variant: 44 VMs on 16 networks, plus the simulation's
and the capture mirror's.
Hexagons are routers and firewalls, and dotted lines are the simulation's own
network, which is not part of the brewery. [DESIGN.md](docs/DESIGN.md) section 10 has
the addresses and every allowed flow.

<details>
<summary><strong>Table of contents</strong></summary>

- [Status](#status)
- [This repository](#this-repository)
  - [Branches](#branches)
  - [Companion repositories](#companion-repositories)
  - [History](#history)
- [Getting started](#getting-started)
  - [VM images](#vm-images)
- [Overview](#overview)
- [Brewing](#brewing)
- [Architecture](#architecture)
  - [Process simulation](#process-simulation)
  - [Field devices](#field-devices)
  - [Control](#control)
  - [SCADA and HMI](#scada-and-hmi)
  - [Plant power and the utility link](#plant-power-and-the-utility-link)
  - [Building automation](#building-automation)
  - [Network segmentation](#network-segmentation)
  - [Blue team](#blue-team)
  - [Vendor remote access](#vendor-remote-access)
  - [Orchestration and the plant model](#orchestration-and-the-plant-model)
  - [White cell](#white-cell)
- [Examples](#examples)
  - [SCADA (scada-fuxa)](#scada-scada-fuxa)
  - [BAS (bas-fuxa)](#bas-bas-fuxa)
  - [HMI stations](#hmi-stations)
  - [White-cell 3D view (cm-viz)](#white-cell-3d-view-cm-viz)
  - [Brand](#brand)
  - [Scenarios](#scenarios)
  - [Not captured yet](#not-captured-yet)
- [What exists](#what-exists)
- [The ci variant](#the-ci-variant)
- [Regenerate and test](#regenerate-and-test)
- [Lint](#lint)
- [Network (Phase 1)](#network-phase-1)
- [Applying the full design](#applying-the-full-design)
- [Contributing](#contributing)
- [License](#license)

</details>

## Status

Everything is built and tested offline, the Images workflow publishes every VM
image, and nothing has run on a phenix host yet. One commit message (`674cb51`,
2026-11-30) reports that the ci images, built for arm64, came up healthy under burger.
It does not say what burger is, and there is no log of that run.
[Status in DESIGN.md](docs/DESIGN.md#status) has the detail.

## This repository

This repository is the whole CherryMountain Brewery project. Its
[`topology/`](topology/README.md) directory is the topology directory that
`phenix workflow apply` reads. On a phenix host that directory is
`/phenix/topologies/cherrymountain-brewery`, and it is all that a running range
needs from here. The repository holds these parts:

- The range as phenix reads it: the workflows (`topology/phenix*.yml`), the
  topologies and scenarios (`topology/phenix-configs/`), the files that go onto
  the VMs (`topology/phenix-injects/`).
- The image configurations of the VMs (`images/`). The Images workflow builds
  each one and publishes the image.
- The plant model (`topology/plant/plant.yaml`), and the generators that write
  most other files from it (`topology/tools/plantgen/`, `sync.py`,
  `topology/fuxa/build_project.py`). The model, plantgen, the FUXA builder, and
  the recipe are in `topology/` because the `cherrymountain` app reads them
  when an experiment starts.
- The models of the multi-site variant: the four sites
  (`topology/plant/sites.yaml`) and the WAN between them
  (`topology/wan/wan.yaml`, which `tools/wangen/` turns into phenix files).
- The simulation of the process, the power, and the building (`sim/`), the PLC
  programs (`plc/`), the SCADA and HMI projects (`topology/fuxa/`), and the 3D
  view of the white cell (`viz/`).
- The checks: the static check of the network (`tools/netcheck/`), the test
  suites, and the hooks that run all of them (`prek.toml`).
- The documents: this file, the [user guide](USER_GUIDE.md), the
  [design](docs/DESIGN.md), the [planned work](docs/FUTURE_WORK.md), the
  [plan of the multi-site variant](docs/multisite/PLANS.md), and the
  spikes that tested each risky part first (`spikes/`).

[What exists](#what-exists) lists every directory.

### Branches

| Branch | Contents |
|---|---|
| `main` | The single-site range, in its ci, lite, and full variants, and the parts of the multi-site variant that exist: four breweries and a head office, which a VPN over a mock internet joins. The multi-site variant is in progress, and [docs/multisite/PLANS.md](docs/multisite/PLANS.md) has the plan |
| [`feat-luanti-world`](https://github.com/GhostofGoes/brew/tree/feat-luanti-world) | The range and its multi-site variant, and a [Luanti](https://www.luanti.org/) world that follows the frames of cm-viz, with a launcher that coworkers join (`luanti/`, and the spike before it in `spikes/luanti-world/`) |

### Companion repositories

The range runs on phenix and minimega, and it needs changes to both that are not
upstream yet. Those changes are in forks:

| Repository | What the range takes from it |
|---|---|
| [sceptre-phenix](https://github.com/GhostofGoes/sceptre-phenix), branch `brew` | phenix itself, with the changes that the range needs |
| [sceptre-phenix-apps](https://github.com/GhostofGoes/sceptre-phenix-apps), branch `brew` | The phenix apps that the range runs on. They are in the image of the phenix fork, and `prek.toml` pins the same commit for the hooks that test the `cherrymountain` app |
| [minimega](https://github.com/GhostofGoes/minimega), branch `brew` | minimega, which runs the VMs, and its agent `miniccc` |
| [sceptre-phenix-images](https://github.com/GhostofGoes/sceptre-phenix-images) | The recipes of the two images that are not `cm-*` images: VyOS and Kali Purple. The `cm-*` image configs are only in this repository ([`images/`](images/README.md)) |

[DESIGN.md §16](docs/DESIGN.md#16-new-and-extended-software) says what each branch
`brew` adds. The [user guide](USER_GUIDE.md) starts the pinned images of the forks.

### History

The project began as the `cherrymountain-brewery` directory of a fork of
[sceptre-phenix-topologies](https://github.com/GhostofGoes/sceptre-phenix-topologies).
It moved to this repository in November 2026, with its history. The move put
that directory at the root, so the commits here have other hashes than the
commits of the fork. The records of the spikes keep their links to the CI runs
of the fork and the commit hashes of the fork, because that is where those runs
happened.

## Getting started

To run the range, follow the [user guide](USER_GUIDE.md). It goes from an empty
host to a range that runs. The clone of this repository goes under `/phenix`,
Git LFS fetches the PLC program archives, and a link puts `topology/` where
phenix looks for it:

```shell
git lfs install
git clone https://github.com/GhostofGoes/brew.git /phenix/brew
mkdir -p /phenix/topologies
ln -s ../brew/topology /phenix/topologies/cherrymountain-brewery
```

### VM images

**Pull the images.** The [Images workflow](.github/workflows/images.yml) builds
every image config in `images/` and the VyOS router image, and it
publishes them to the GitHub Container Registry. Get them with
[oras](https://oras.land/docs/installation), which needs no sign-in for these
images:

```shell
cd /phenix/images
for image in cm-sim cm-otsim cm-openplc cm-fuxa; do    # the four images of the ci variant
  oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"
done
```

The published images already have `miniccc`, and `cm-desktop` and
`cm-svc-protonuke` have `protonuke`. Both programs come from the commit of the minimega
fork that the phenix fork pins. The user guide lists the images of each
variant and the tags, and says what to do when your minimega is another version
([step 5](USER_GUIDE.md#5-pull-the-vm-images)).

**Build an image only as a backup.** Build one yourself when you changed its
config, when the host cannot reach the registry, or for Kali Purple, which the
full variant needs and the workflow does not publish. The commands are in
their own section of the user guide
([Build an image yourself](USER_GUIDE.md#build-an-image-yourself)), and
[images/README.md](images/README.md) says what is in each image.

To work on the range, you do not need a phenix host. Every check and every test
suite is a [prek](https://prek.j178.dev/) hook, and CI runs the same hooks in
the dev container (`.devcontainer/`):

```shell
make install-dev      # install prek and register the git hooks
make lint             # run every hook on every file
make container-lint   # the same in the dev container, as CI runs it
```

[Regenerate and test](#regenerate-and-test) has the commands that write the
generated files again. [Lint](#lint) describes the hooks.
[CONTRIBUTING](.github/CONTRIBUTING.md) has the rules for branches, commits,
and pull requests.

## Overview

The CherryMountain Brewery topology models a notional SCADA system for a
Colorado microbrewery and taproom. Its flagship West Coast IPA is "Fire of the
Phenix". It is an all open-source OT cyber range covering:

- **Process:** brewhouse, cellar, bottling and kegging.
- **Utilities:** glycol, steam, compressed air, CO₂, water treatment,
  wastewater neutralization, and clean-in-place (CIP).
- **Plant power:** an internal power-distribution model with PV, battery
  storage, and a standby generator.
- **Building automation:** a building automation system (BAS).
- **Security:** blue-team monitoring and a vendor remote-access path.

| Role | Component |
|---|---|
| SCADA and HMI | [FUXA](https://github.com/frangoteam/FUXA) |
| PLCs | [OpenPLC](https://github.com/Autonomy-Logic/openplc-runtime) |
| Field devices | [ot-sim](https://github.com/patsec/ot-sim) |
| Physics co-simulation | [HELICS](https://github.com/GMLC-TDC/HELICS) |
| Network monitoring and SIEM | [Malcolm](https://github.com/cisagov/Malcolm) and [Wazuh](https://github.com/wazuh/wazuh) |

To run it on your own host, follow [USER_GUIDE.md](USER_GUIDE.md): the
repositories to clone, the builds, the first start of each variant, and what to
check.

See [DESIGN.md](docs/DESIGN.md) for the full design: plant and process design,
power and building models, simulation, network architecture, phenix
integration, new software, testing, roadmap, risks, and references.
[FUTURE_WORK.md](docs/FUTURE_WORK.md) has what is planned and not done.

## Brewing

Beer is made from malted grain, water, hops, and yeast. CherryMountain makes
its IPA 15 barrels (465 gallons) at a time: a day in the brewhouse, about two
weeks in the cellar, and a shift on the packaging line. This is the process
the range simulates and controls.

```mermaid
flowchart TB
  subgraph HOT["Brewhouse: make wort, about 5.5 hours"]
    direction LR
    MILL[Mill the malt] --> MASH[Mash and lauter]
    MASH --> BOIL[Boil with hops]
    BOIL --> WP[Whirlpool]
  end
  subgraph COLD["Cellar: make beer, about two weeks"]
    direction LR
    FV[Ferment] --> COND[Rest and cold crash]
    COND --> BBT[Carbonate in a bright tank]
  end
  subgraph PKG["Packaging: one shift"]
    direction LR
    BOT[Bottles] ~~~ KEG[Kegs]
  end
  HOT -- "cool to 64 °F, add oxygen and yeast" --> COLD
  COLD --> PKG
```

**Brewhouse: make wort.** Wort is the sweet liquid that yeast turns into beer.

1. **Mill.** Rollers crack the malt so that water can reach the starch.
2. **Mash.** The cracked malt steeps in hot water at 152 °F for an hour in the
   mash/lauter tun. The malt's own enzymes turn its starch into sugar. Heating
   the mash to 168 °F stops them.
3. **Lauter.** The wort drains through the grain bed into the kettle. It is
   recirculated first until it runs clear, and hot water rinses the last sugar
   out of the grain (the sparge).
4. **Boil.** The wort boils for an hour with hops, which make it bitter. At
   5,200 ft it boils at about 203 °F, not 212.
5. **Whirlpool.** The wort is spun so that the solids settle in the middle.
   More hops go in here, for aroma.
6. **Knockout.** A pump sends the wort through a heat exchanger that cools it
   from near boiling to 64 °F in one pass. Oxygen and yeast go in on the way to
   the fermenter. Two brews, made back to back, fill one 30-barrel fermenter.

**Cellar: make beer.** The yeast eats the sugar and makes alcohol, CO₂, and
heat. Brewers follow it by the sugar that is left, in degrees Plato (°P): this
beer starts near 16 °P and ends near 3.

```mermaid
%%{init: {"gantt": {"fontSize": 15, "sectionFontSize": 15, "barHeight": 26, "barGap": 6, "leftPadding": 110}}}%%
gantt
  title One fermenter of beer, by day
  dateFormat YYYY-MM-DD
  axisFormat %-d
  tickInterval 1day
  section Brewhouse
    Two brews fill the fermenter        :b1, 2001-01-01, 1d
  section Fermenter
    Ferment at 66 °F                    :f1, 2001-01-01, 5d
    Add the dry hops                    :milestone, 2001-01-05, 0d
    Rest at 70 °F                       :f2, after f1, 6d
    Cold crash to 34 °F                 :f3, after f2, 2d
  section Bright tank
    Carbonate                           :t1, after f3, 1d
  section Packaging
    Bottle and keg                      :p1, after t1, 1d
```

- **Ferment.** Jackets of chilled glycol around the fermenter take the heat
  away and hold 66 °F. Too warm, and the beer tastes of solvent and fruit; too
  cold, and the yeast stops.
- **Rest.** When most of the sugar is gone the tank is closed in to hold
  pressure (spunding), which keeps the CO₂ in the beer, and warmed to 70 °F so
  that the yeast cleans up a buttery off-flavor. Hops added now (dry hops) give
  the IPA its smell.
- **Cold crash.** Chilling to 34 °F drops the yeast and the haze to the bottom.
- **Carbonate.** The clear beer moves to a bright tank, where CO₂ is bubbled in
  until the beer holds 2.6 times its own volume of gas.

**Packaging.** The line rinses 12 oz bottles, fills and caps them against CO₂
pressure so the beer does not foam, prints a date, labels them, and packs them
in cases, about 1,800 bottles an hour. Kegs are washed and filled beside it.

**The services behind it.** Nothing above works without them, which is why the
range models each one:

```mermaid
flowchart LR
  STEAM[Steam boiler] -- heats --> H["Hot water, mash tun, kettle"]
  GLY[Glycol chiller] -- cools --> C["Fermenters, bright tanks, wort"]
  CO2[CO₂ tank] -- "carbonates and pushes beer" --> B["Bright tanks, filler"]
  CIP[Clean-in-place skid] -- "washes without opening" --> V["Every vessel and line"]
  WATER[Water treatment] --> W["Brewing water"]
  V --> WW[Wastewater neutralization] --> SEWER[Sewer]
```

CO₂ is also the plant's main hazard. It is heavier than air and collects in
the cellar, so the cellar has gas sensors, purge fans, and a relay that shuts
the supply off.

Each step is a control loop or a sequence in a PLC, and each one can go wrong
in its own way: a mash that is a few degrees off, a fermenter that loses its
cooling, a tank closed in at the wrong pressure, a cellar that fills with CO₂.
Those are what the range's scenarios play out. [DESIGN.md](docs/DESIGN.md) has
the plant's sizes and the recipe (section 3), a glossary (section 4), and every
loop and interlock (section 6).

## Architecture

The range is a real control system around a simulated plant. Physics runs in
HELICS federates, ot-sim devices present it as field I/O, OpenPLC programs
control it, and FUXA supervises it. Around that sit the network's zones and
firewalls, the blue team's sensors, the vendor's way in, and the white cell's
tools. phenix builds and runs all of it from the files in this repository.

```mermaid
flowchart TB
  VEND["vendor-ws"]
  DERMS["utility-derms"]
  subgraph SUP["Supervision (FUXA)"]
    EWS["ews"]
    SCADA["scada-fuxa<br/>and the HMI stations"]
    HIST["historian"]
    BFX["bas-fuxa"]
  end
  subgraph CTL["Control (OpenPLC)"]
    PLC["five PLCs"]
  end
  subgraph FLD["Field devices (ot-sim)"]
    RIO["remote I/O"]
    PDEV["relay, PV, battery,<br/>generator"]
    RTU["rtu-der"]
    BASD["building controllers"]
  end
  subgraph SIMP["Simulation (HELICS)"]
    FED["federates: process, power,<br/>building, weather"]
  end
  subgraph WHITE["White cell"]
    API["event API"]
    TRUTH["ground truth, cm-viz"]
  end
  subgraph BLUE["Blue team"]
    MAL["Malcolm"]
    WAZ["Wazuh"]
  end
  VEND -- "WireGuard, Guacamole" --> EWS
  EWS -- "program and tune" --> PLC
  SCADA <-- "OPC UA, Modbus, S7" --> PLC
  SCADA --> HIST
  BFX <-- "BACnet" --> BASD
  PLC <-- "Modbus" --> RIO
  PLC <-- "Modbus" --> PDEV
  DERMS <-- "DNP3 over IPsec" --> RTU
  RTU <-- "Modbus" --> PDEV
  RIO <-- "HELICS" --> FED
  PDEV <-- "HELICS" --> FED
  BASD <-- "HELICS" --> FED
  API -- "events" --> FED
  FED -- "real state" --> TRUTH
  CTL -. "mirrored traffic" .-> MAL
  SUP -. "agents, syslog" .-> WAZ
```

### Process simulation

Seven HELICS federates model the plant in real time: brewhouse, cellar,
packaging, and utilities on `sim-process`, the electrical system on
`sim-power`, the building on `sim-building`, and weather on `sim-ctl`, which
also runs the broker. They exchange what couples a real plant: loads go to the
power model, bus state comes back, the cellar's CO₂ goes to the building, and
glycol and CO₂ reach the cellar, CO₂ and air the bottling line, and steam and
glycol the brewhouse. Fermentation runs 48 times faster than real time, and
everything else is real time. A simulated brewer, cellar crew, and line operator
do the hand work that no PLC point covers. The federates sit on the MGMT network,
which is not part of the brewery.

```mermaid
flowchart TB
  subgraph CTLH["sim-ctl"]
    BRK(["HELICS broker"])
    WX["weather"]
  end
  subgraph PROC["sim-process"]
    BH["brewhouse"]
    CEL["cellar"]
    PKG["packaging"]
    UTL["utilities"]
  end
  PWR["power (OpenDSS)<br/>sim-power"]
  BLD["building<br/>sim-building"]
  BH -- "knockout wort" --> CEL
  CEL -- "beer line" --> PKG
  UTL -- "glycol, CO2" --> CEL
  UTL -- "steam, glycol" --> BH
  UTL -- "CO2, air" --> PKG
  CEL -- "CO2 into the room" --> BLD
  PROC -- "load kW" --> PWR
  BLD -- "HVAC kW" --> PWR
  PWR -- "bus energized" --> PROC
  PWR -- "bus energized" --> BLD
  WX -- "weather" --> BLD
  WX -- "weather" --> PWR
```

### Field devices

Every sensor and actuator is a point on an ot-sim device: four remote I/O racks
and the glycol chiller for the process, the main relay, PV inverter, battery,
and generator controller for power, and three building controllers. Each device
is a HELICS federate on its MGMT side and a protocol server on its plant side:
Modbus TCP for the process and power devices, BACnet/IP for the building (a
module written for this range), and DNP3 on `rtu-der`, the gateway the utility
polls. `rtu-der` is no federate: it reads the power devices over Modbus. A write
travels the same path back to the federate. The field networks
are islands, so only a rack's own PLC can reach it.

```mermaid
flowchart LR
  FED["federate"] <-- "HELICS" --> IO
  subgraph DEV["an ot-sim device"]
    IO["I/O module"] <--> BUS(["message bus"])
    BUS <--> MB["Modbus server"]
    BUS <--> BAC["BACnet server"]
    BUS <--> DNP["DNP3 outstation"]
  end
  MB <-- "Modbus TCP" --> PLC["its PLC"]
  BAC <-- "BACnet/IP" --> BFX["bas-fuxa"]
  DNP <-- "DNP3" --> DERMS["utility-derms"]
```

A device has one of the three servers: Modbus on the racks and power devices,
BACnet on the building controllers, DNP3 on `rtu-der`. `relay-main` also has a
Telnet admin shell (port 23), reachable only from FIELD-PWR.

### Control

Five OpenPLC v4 runtimes run Structured Text programs built from this
repository: the brewhouse (ISA-88 phases), the cellar (glycol, the fermentation
profile, spunding, carbonation), packaging (a PackML line), utilities (glycol,
steam, clean-in-place, wastewater), and power (demand limiting, the generator's
exercise). Each PLC polls its own field island by Modbus and serves SCADA
northbound: OPC UA on the brewhouse, S7 on packaging, Modbus on the rest. Safety
does not depend on SCADA. The cellar's CO₂ interlock is a hardwired relay from
the gas detection controller, and a vessel-entry permit locks outputs out in
the PLC. The alarm logic is generated from the plant model.

```mermaid
flowchart TB
  SCADA["scada-fuxa"]
  subgraph CTRL["CTRL network"]
    BH["plc-brewhouse<br/>ISA-88 phases"]
    CEL["plc-cellar<br/>profile, carbonation"]
    PKG["plc-packaging<br/>PackML line"]
    UTL["plc-utilities<br/>glycol, steam, CIP"]
    PWR["plc-power<br/>demand, generator"]
  end
  SCADA -- "OPC UA" --> BH
  SCADA -- "Modbus" --> CEL
  SCADA -- "S7" --> PKG
  SCADA -- "Modbus" --> UTL
  SCADA -- "Modbus" --> PWR
  BH -- "Modbus" --> R1["rio-brewhouse"]
  CEL -- "Modbus" --> R2["rio-cellar"]
  PKG -- "Modbus" --> R3["rio-packaging"]
  UTL -- "Modbus" --> R4["rio-utilities<br/>glycol-chiller"]
  PWR -- "Modbus" --> R5["relay-main, pv-inverter<br/>bess-pcs, gen-ats"]
  UTL -. "peer read: CIP permits" .-> CEL
  VENT["bas-vent<br/>gas detection"] -. "hardwired CO2 relay" .-> R2
```

### SCADA and HMI

Two FUXA servers supervise the plant. `scada-fuxa` reads and writes all five
PLCs in their own protocols, shows the process graphics, a table of points for
each controller, and the alarms, and runs the batch engine: a server script that
takes the brewhouse PLC through a brew, phase by phase, from the recipe.
`bas-fuxa` is the front end of the building controllers, over BACnet. The two HMI stations are Chromium kiosks on scada-fuxa
views that sign themselves in as the operator. The historian keeps FUXA's values
in InfluxDB and graphs them in Grafana. Engineers work from `ews`, which has the
PLC tools.

```mermaid
flowchart LR
  HMI1["hmi-brewhouse"] --> SCADA
  HMI2["hmi-packaging"] --> SCADA
  subgraph SF["scada-fuxa"]
    SCADA["views, alarms"]
    ENG["batch engine"]
  end
  REC["recipe<br/>fire-of-the-phenix"] --> ENG
  ENG -- "phase, command, parameter" --> BH["plc-brewhouse"]
  SCADA <-- "OPC UA, Modbus, S7" --> PLCS["the five PLCs"]
  SCADA -- "values" --> HIST["historian<br/>InfluxDB, Grafana"]
  EWS["ews"] -- "upload, start, stop" --> PLCS
  BFX["bas-fuxa"] <-- "BACnet" --> BASD["building controllers"]
```

### Plant power and the utility link

OpenDSS models the brewery's electrical system from the 12.47 kV utility feeder
through a 500 kVA transformer to the 480 V switchboard, with 100 kW of rooftop
PV, a 100 kW / 200 kWh battery, and a 100 kW standby generator behind a
transfer switch. The other federates send their loads each second, and an outage
really takes their power away. `plc-power` limits demand and exercises the
generator. The utility, Summit Valley Power, polls the site and commands its PV and
its battery, and nothing else, through `rtu-der` by DNP3, over an IPsec tunnel between its
router and the brewery's edge firewall.

```mermaid
flowchart TB
  UTIL["Summit Valley Power<br/>12.47 kV feeder"] --> T1["T-1 500 kVA"]
  T1 --> MAIN["main breaker<br/>relay-main"]
  MAIN --> MSB["480 V switchboard"]
  PV["PV 100 kW<br/>pv-inverter"] --> MSB
  BESS["battery 100 kW / 200 kWh<br/>bess-pcs"] --> MSB
  MSB --> LOADS["process and building loads"]
  MSB --> ATS{{"transfer switch<br/>gen-ats"}}
  GEN["generator 100 kW"] --> ATS
  ATS --> EP["emergency panel:<br/>chiller, cold room, CO2 fans"]
  PLCP["plc-power"] -. "Modbus" .-> MAIN
  PLCP -. "Modbus" .-> BESS
  PLCP -. "Modbus" .-> ATS
  DERMS["utility-derms"] -. "DNP3 over IPsec" .-> RTU["rtu-der"]
  RTU -. "Modbus" .-> PV
  RTU -. "Modbus" .-> BESS
```

### Building automation

Three BACnet/IP controllers run the building: the taproom's rooftop unit, the
cold room, and the cellar's ventilation with its CO₂ detection and purge fans.
`bas-fuxa` is their front end on the BAS network. The cellar's gas detection is
life safety, so its relay is wired to the cellar PLC's I/O and carbonation stops
on high CO₂ with no network involved. SCADA only reads the CO₂ values, through a
pair of BACnet broadcast management devices (BBMDs) that carry discovery across
the firewall. The building's loads, and the weather that drives its heating and
cooling, feed the power model.

```mermaid
flowchart TB
  subgraph BAS["BAS network"]
    BFX["bas-fuxa"]
    BBMD2["bas-bbmd"]
    RTU1["bas-rtu-taproom"]
    COLD["bas-coldroom"]
    VENT["bas-vent<br/>CO2 detection, purge fans"]
  end
  BFX <-- "BACnet/IP" --> RTU1
  BFX <-- "BACnet/IP" --> COLD
  BFX <-- "BACnet/IP" --> VENT
  subgraph OPS["OPS network"]
    SCADA["scada-fuxa"]
    BBMD1["ot-svc<br/>BBMD"]
  end
  SCADA -- "read only" --> BBMD1
  BBMD1 <-- "through fw-ot" --> BBMD2
  BBMD2 --> VENT
  VENT -. "hardwired relay" .-> RIO["rio-cellar"] --> PLC["plc-cellar<br/>stops carbonation"]
```

### Network segmentation

The network follows the Purdue model with ISA/IEC 62443 zones and conduits. Two
VyOS firewalls separate the enterprise, a DMZ, and the OT zones: `fw-edge` faces
the Internet, and `fw-ot` stands between every OT zone with default drop and one
rule per allowed flow. The field networks are not routed at all. A static
checker (`tools/netcheck`) compares every rule with the design's conduit matrix,
and state-of-health probes test each allowed and each blocked path on a running
range. `ot-svc` gives the plant its time, its names, and a syslog relay.

```mermaid
flowchart TB
  HMI["HMI stations"] -- "HTTP 1881" --> SCADA["scada-fuxa"]
  SCADA -- "OPC UA 4840, Modbus 502, S7 102" --> PLC["PLCs"]
  EWS["ews"] -- "HTTPS 8443" --> PLC
  JUMP["dmz-jump"] -- "RDP 3389, SSH 22" --> EWS
  VEND["vendor-ws"] -- "WireGuard UDP 51820" --> VPN["dmz-vpn"]
  VPN --> JUMP
  DERMS["utility-derms"] -- "DNP3 TCP 20000" --> RTU["rtu-der"]
  SCADA -- "BACnet UDP 47808, read only" --> BASD["building controllers"]
  PLC -- "Modbus 502, own island only" --> RIO["field devices"]
  ALL["every plant host"] -- "NTP, DNS, syslog" --> SVC["ot-svc"]
```

The main conduits. [DESIGN.md](docs/DESIGN.md) section 10.3 lists every one, and a
flow that is not listed is dropped.

### Blue team

The SOC sees the plant two ways. Malcolm captures a mirror of the OT, building,
and DMZ networks and runs Zeek with ICS protocol parsers, Suricata, and Arkime
over it. Wazuh collects logs from agents on the servers and workstations and, by
syslog, from the firewalls and from the relay on `ot-svc`. Both carry rules written
for this plant: a write to a life-safety point, a DNP3 command that is not the
utility's to give, a vessel-entry violation, each step of the vendor's path.
`soc-analyst` is the analyst's desktop, with both consoles a click away, and
`soc-purple` is a Kali Purple workstation with Wireshark, Suricata,
[PEAT](https://github.com/sandialabs/PEAT), and
[parseus](https://github.com/sandialabs/parseus) for work on what the two collect.

```mermaid
flowchart LR
  NETS["OPS, HMI, CTRL, field,<br/>DERLINK, BAS, and DMZ traffic"] -- "mirror (GRE)" --> MAL
  subgraph MALH["malcolm"]
    MAL["capture"] --> ZEEK["Zeek, ICS parsers"]
    MAL --> SURI["Suricata"]
    MAL --> ARK["Arkime"]
  end
  AG["agents on servers<br/>and workstations"] --> WAZ["wazuh"]
  FW["fw-edge, fw-ot"] -- "syslog" --> WAZ
  SVC["ot-svc<br/>syslog relay"] -- "syslog" --> WAZ
  ZEEK --> ANA["soc-analyst"]
  SURI --> ANA
  ARK --> ANA
  WAZ --> ANA
```

### Vendor remote access

Ridgeline Process Controls, the integrator, reaches the plant the way real
vendors do. A technician's workstation opens a WireGuard tunnel to `dmz-vpn`,
and the tunnel allows one destination: the Guacamole jump host, `dmz-jump`.
There the technician signs in with a password and a one-time code, and Guacamole
opens a recorded RDP or SSH session to the engineering workstation, the only
host the jump host may reach. From there the technician works on the PLCs. Every
step leaves evidence the blue team can follow.

```mermaid
%%{init: {"sequence": {"width": 120, "actorMargin": 25, "boxMargin": 6}}}%%
sequenceDiagram
  participant V as vendor-ws
  participant E as fw-edge
  participant W as dmz-vpn<br/>(WireGuard)
  participant G as dmz-jump<br/>(Guacamole)
  participant O as fw-ot
  participant S as ews
  participant P as PLCs
  V->>E: UDP 51820 to the<br/>public address
  E->>W: DNAT
  W-->>V: tunnel up,<br/>dmz-jump only
  V->>G: HTTPS sign-in,<br/>password and one-time code
  G->>O: RDP or SSH<br/>to ews (recorded)
  O->>S: allowed from<br/>dmz-jump only
  S->>P: OpenPLC API,<br/>SCADA protocols
```

### Orchestration and the plant model

phenix builds the range from the topology and scenario files here, and its apps
configure the parts: `ot-sim` and `helics` for the simulation, `vrouter` for the
firewalls, `ntp`, `wireguard`, `mirror`, `soh` for health checks, `scorch` for
scripted runs, and this range's own `cherrymountain` app, which renders the
configs, credentials, and provisioning of every role. Almost all of their input
is generated. `topology/plant/plant.yaml` holds every tag, device, alarm, and host;
`plantgen` turns it into register maps, PLC variables, FUXA tags, HELICS lists,
and app settings; and `sync.py` puts the results in place. A check fails when a
copy drifts from its source.

```mermaid
flowchart TB
  PLANT["topology/plant/plant.yaml"] --> GEN["plantgen"]
  GEN --> REG["register maps, tags, alarms"]
  GEN --> HSET["HELICS and ot-sim settings"]
  GEN --> PLCV["PLC variables, Modbus configs"]
  GEN --> FT["FUXA tags"]
  PLCV --> ZIP["build_zip.sh<br/>PLC programs"]
  FT --> PROJ["build_project.py<br/>FUXA projects"]
  REG --> SYNC["sync.py"]
  HSET --> SYNC
  ZIP --> SYNC
  PROJ --> SYNC
  SYNC --> CFG["topology/phenix-configs/<br/>topology/phenix-injects/"]
  CFG --> PHX["phenix and its apps"] --> RANGE["the running range"]
```

### White cell

Exercise control runs on `sim-ctl`, out of the players' sight. An event API puts
faults into the simulation: a CO₂ release, the utility's breaker opening, a jam
on the line, a chiller fault. Every federate writes ground truth, the plant's
real state whatever the HMIs show, to OpenSearch behind a Grafana dashboard, and
`cm-viz` draws it as a 3D view of the brewery. SCORCH pipelines run scripted
scenarios through the `plantevent` component and capture the traffic. Staff
reach these, and the plant's own web pages, through phenix's tunnels.

```mermaid
flowchart LR
  STAFF["white cell staff"] -- "phenix tunnels" --> API
  STAFF --> VIZ
  STAFF --> GRAF
  SCORCH["SCORCH pipeline<br/>plantevent"] --> API
  subgraph CTL["sim-ctl"]
    API["event API"]
    OS["OpenSearch"]
    GRAF["Grafana"]
    VIZ["cm-viz 3D view"]
  end
  API -- "events" --> FEDS["federates"]
  FEDS -- "ground truth" --> OS
  OS --> GRAF
  API -- "state snapshot" --> VIZ
```

## Examples

These are captures of real software showing the range's real files, taken offline
in a container, because nothing has booted on a phenix host yet. FUXA is the
pinned 1.3.6 server running the generated projects, the HMI pictures come from the
range's own `cm-kiosk` script, and cm-viz is this repository's page. What is staged
is data, and each caption says where its values came from. The parts that could not
run here are listed in [Not captured yet](#not-captured-yet). The scripts that take
the pictures, and the rules for the staged values, are in
[docs/examples/capture](docs/examples/capture/README.md#where-the-values-come-from).

### SCADA (scada-fuxa)

Every picture here shows the plant at 11:00 on its first Wednesday (simulated time)
with nothing injected, unless the caption says otherwise. To read a screen (gray is
normal, color is a medium or an alarm, blue is on, a flag is an alarm), see [How to read
a screen](USER_GUIDE.md#operate-the-plant-scada-fuxa). A trend holds only what FUXA
stored since it started, a few minutes at most, because the capture opens the view
moments after it starts FUXA, and the stand-in plant serves one moment, so the lines
are flat.
Where a caption says a value reads 0 because the PLC computes it, no PLC ran, and the
capture [stages what it can](docs/examples/capture/README.md#where-the-values-come-from).

![The Overview screen](docs/examples/fuxa-scada-overview.png)

The **Overview**, which scada-fuxa opens on. Product moves from left to right: the
brewhouse vessels, the four fermenters and two bright tanks, and the bottling line;
below are the utilities on scales, the power one-line, the cellar's CO₂ sensors, and
two trends. The values come from the offline simulation. Wort runs from the
mash tun to the kettle, but the card reads "No phase" and "Idle", because the phase and
the state are PLC state, which reads 0. The bottling line is Stopped: the shift's order,
4,800 bottles and 27 kegs, was filled at about 08:53, and the crew stopped the line with
beer left in BBT-202 (66.6 %). The line state, the shift's counts
("Bottles this shift" 4800, "Rejected" 42), and the OEE are staged from the machines by
the rules of `plc-packaging`. The OEE dial reads 0 with an empty arc, because it follows
the filler's speed. The band above the 15-minute demand (20.2 kW) goes up to the demand
target of 180 kW.

![The Brewhouse screen](docs/examples/fuxa-scada-brewhouse.png)

The **Brewhouse** screen while the offline brewhouse runs wort off to the kettle (7.4
gal/min). The phase bar reads "No phase" and "Idle" with the batch number at 0, because
the phase, state, and batch number are PLC state. Vessel levels and temperatures come
from the offline brewhouse (hot liquor 167.9 °F at 92.8 %, mash tun 167.2 °F with its
setpoint at 152.0 °F, kettle 194.0 °F, which boils at 202.8 °F by plc-brewhouse's
formula for the air pressure), and steam is 12.7 psig; the valve into the cold
liquor tank is labelled "RO in". The pipe after the wort cooler goes "to no fermenter",
because no knockout inlet is open in the cellar. The
"Mash deviation alarm enabled" lamp is dark, which is PLC state too. The "Cold liquor
high level" and "Hot liquor covers the steam jacket" lamps are lit; the second is the
tank's low-level switch, which is made while the liquor is above the jacket. The Batch
view and a brew in progress are under [Scenarios](#scenarios).

![The Cellar screen](docs/examples/fuxa-scada-cellar.png)

The **Cellar** screen. Each fermenter has its side and cone temperatures with setpoint
boxes, a head-pressure scale, the spunding setpoint, its extract, and the
fermentation profile: the stage lamps show FV-101 fermenting, FV-102 and FV-103
crashing, and FV-104 empty, and the "Profile on" and "By hand" buttons. The bright
tanks show level, temperature, pressure, and CO₂ volumes. Temperatures, pressures, and
extract come from the offline cellar. The temperature setpoints are staged by the
profile's rule, which leads the beer by 1 °F: FV-101 (64.2 °F, fermenting) is at 65.2
°F, under its stage's 66 °F; FV-104 (41.0 °F, empty) is 1 °F above its beer; and the
two crashing fermenters are staged at 1.5 °F under their beer, which approximates the
PLC's crash curve (see [the capture notes](docs/examples/capture/README.md#where-the-values-come-from)).
The setpoint boxes round to one decimal (65.2, 44.1, 38.3, and 42 °F); the Cellar points
table below has two. No flag is up.

The two cards below show plc-cellar's interlocks, a lamp for each vessel and what is
selected. The CIP line is off all six vessels, the four fermenters are cleaned, and
FV-104 is empty and vented. Wort may go into two of them: the empty FV-104 and FV-101,
which is still in the profile's first stage. No knockout inlet is open and no hose is on
the transfer panel, so the card on the right reads "no fermenter selected", "no hose
connected", and "no dose requested". "CIP permitted (no transfer)" is lit, because the
transfer pump is off. The capture stages the lamps "Empty and vented", "May take wort",
"CIP permitted", and "Carbonation inhibited" and the three texts by plc-cellar's rules. No
entry permit is set, so the "Locked for entry" lamps are dark. The other lamps come from
the offline simulation.

![The Packaging screen](docs/examples/fuxa-scada-packaging.png)

The **Packaging** screen at 08:00, with the line running (served over S7 from the
packaging federate). The line is Execute, and the OEE dial reads 99 and its arc is nearly
full: the filler runs at 30.0 of 30 bottles/min, and the shift's counts are 3,321
bottles and 32 rejected (the filler's 20 and the labeler's 12). Each machine shows its
state, speed, made and rejected counts, stop reason, and jam lamp. The backed-up and jam
eyes of all four conveyors are dark. The keg line has filled the 27 kegs of the shift's
order and is Suspended with stop reason 30 (starved: it gets no more kegs). Its wash
water is at 169.3 °F with the heater off. The line's state, shift counts, stop reason
(0), OEE, and the conveyor commands are staged from the machines with the program's
rules. The heater's state is the simulation's, because the water is between 165 °F,
where the heater turns on, and 175 °F, where it turns off. The line's counts are the
filler's made count and the machines' rejects, which equal the shift's here because the
offline line has run only this shift.

![The Utilities screen](docs/examples/fuxa-scada-utilities.png)

The **Utilities** screen: glycol, steam, compressed air, CO₂ supply, water, wastewater
neutralization, and the CIP skid, from the utilities federate. The CIP skid reads Idle
at circuit 0, because its step and circuit are PLC state. "Cellar permits CIP (no
transfer)" is lit, which the capture stages from the cellar's transfer pump being off.
"Held: return flow or route lost" is dark: the capture stages it at 0, because no wash
is running. The chiller draws 10.4 kW on its first stage and holds the glycol supply at
its setpoint, 28.0 °F. The CO₂ supply card shows the tank at 58.9 % and 300.0 psig, the header at
59.9 psig, the valve open, the shutoff relay healthy, and "Supply shut off (latched)"
dark.

![The Power screen](docs/examples/fuxa-scada-power.png)

The **Power** screen in normal running, values from the power federate (OpenDSS): 70.7
kW from the PV, 14.2 kW import, and the battery idle (0.0 kW) at 63.9 % charge. The
plant uses more power than the PV makes, so none is left over to charge the battery.
The 15-minute demand is 20.2 kW. The band above its bar goes up to the operator's target,
180 kW, which plc-power starts with. That is also the design value, where the tick is.
The generator is stopped, and the transfer switch's "utility service healthy" lamp is
lit. The boiler, packaging, and RTU-1 feeders are drawn closed with their "trip command"
lamps dark (a 1 opens the breaker). What the power PLC computes reads 0: the month's
peak demand, and the on-peak, brew day, exercise, clock-ok, battery held-off, and EP-1
no-power lamps are not staged, so the lamps are dark. The load shed lamp is dark because
the utility is there.

![The Cellar CO2 screen](docs/examples/fuxa-scada-cellar-co2.png)

The **Cellar CO2** screen: the sensors, the tiers, and the building's own relay are read
over BACnet/IP from the building federate's `bas-vent` point values, and the supply and
the two PLC-side relays over Modbus TCP from plc-utilities and plc-cellar. It reads from
where the CO₂ comes from to what the detection did, and it operates nothing. The **CO2
supply** card has the bulk tank (58.9 %, 300.0 psig), the header at 59.9 psig, and the
shutoff valve open, with "Shut off (latched)" dark. The **cellar plan** has the CO₂
header along the wall, the four fermenters and two bright tanks, the four low sensors
(513, 540, 529, and 550 ppm, each with a line to its place on a wall and a bar cut at
5,000, 15,000, and 30,000 ppm, with the fill in the first third), and the two purge fans
in the left wall. A ring around a fermenter marks a venting spunding valve. No fermenter
has a ring here. The **ladder** on the right is "tier lamp, then what its relay does":
all three tier lamps are dark, neither purge fan is running, "Carbonation inhibited" and
"Horns and strobes" are dark, and the three relay lamps (the cellar relay as plc-cellar
reads it, the shutoff relay as the building drives it, and as plc-utilities reads it)
are lit, which is healthy. The other areas are below: the bulk tank (525 ppm), the
filler (570), and the cold room (1,337), with tier 1 dark.

![The Cellar points table](docs/examples/fuxa-scada-cellar-points.png)

The **Cellar points** table, one row for each `plc-cellar` tag except the alarm
bits, with the same values. The table continues in a second band below the three columns
(the page scrolls), with the rest of the lockouts, the CIP permits, the profile tags, and
the interlocks of the knockout, the transfer, and the dry hop, and the picture is tall
enough to show both.
No entry permit is set, so the lockout lamps are dark. Only an empty vessel is CIP
permitted, and here that is FV-104: its lamp is the only one of the six CIP permits, and
of the six for an empty vessel, that is lit. The profile rows show the stages (FV-101
1, FV-102 and FV-103 3, FV-104 0). The temperature setpoints that the capture stages
from them are in the fermenters' own rows above: 65.18, 44.11, 38.32, and 41.98 °F, the
same for a fermenter's side and cone. The profile's own settings are 66, 70, and 34 °F
and 180 min.

![The sign-in dialog](docs/examples/fuxa-scada-sign-in.png)

The sign-in dialog FUXA opens for the `operator` account, over the Overview, as
branded by the project's layout.

### BAS (bas-fuxa)

![The Building screen](docs/examples/fuxa-bas-building.png)

The **Building** screen of bas-fuxa: the taproom (77.0 °F, occupied) and its
rooftop unit, the cold room (34.5 °F with its setpoint at 36, compressor off), the
brewhouse ventilation (the
kettle hood exhaust at 20 %, the makeup air at 81.0 °F), and the cellar. The cellar is a
plan with its four CO₂ sensors (513, 540, 529, and 550 ppm, each on a bar cut at 5,000,
15,000, and 30,000 ppm) and its two purge fans, and beside it the ladder from each tier
lamp to what its relay does, with the building's own buttons (Run and Stop for each
fan, Sound and Silence for the horns). The tier lamps and the horns are dark, neither
purge fan is running, and the one relay lamp here ("Shutoff relay, as the
building drives it") is lit, which is healthy. The lamp under it is the detection panel's
trouble contact ("Battery dead, supply lost, or panel failed"), which is dark while all is
well. The other areas (the bulk tank at 525 ppm, the filler at 570, the cold room at
1,337) and the area exhaust fans are on the
right. The plan has the vessels as plain gray circles: their own points belong to
plc-cellar, so this screen has no ring or flag at a vessel. The values are read over
BACnet/IP from three stand-in devices that serve the building federate's values. No
alarm is up.

### HMI stations

![The brewhouse HMI station](docs/examples/hmi-brewhouse-station.png)

The brewhouse station: the range's `cm-kiosk` script ran Chromium in kiosk mode on a
1440x900 display, opened the Brewhouse screen, and signed in as `operator` by itself
(the name is beside the account icon). The batch engine was brewing against the tests'
port of the brewhouse PLC: a request was raised about a minute earlier, and the phase
bar is on Heat liquor, which reads Running (step 1). The batch number is 1, with one
request raised and accepted. The vessel values are the plant's at 11:00 (see
[Scenarios](#scenarios)).
There is no window manager or desktop around it, so this is the browser only, not the
VM's screen.

### White-cell 3D view (cm-viz)

Two of the three scenes in normal running; the Fermenters scene is under
[Scenarios](#scenarios). The page is cm-viz's own, drawn by headless Chromium with
software WebGL (the footer names the renderer).

![Cellar CO2 scene, normal](docs/examples/viz-cellar-normal.png)

The **Cellar CO₂** scene 15 minutes after the start: sensors near 1,270 ppm, both
fans off, nothing wrong.

![Plant power scene, normal](docs/examples/viz-power-normal.png)

The **Plant power** scene at 11:00: utility import, PV output, and the main bus. The
import is 23 kW here and 14.2 kW on the Power screen above, which is 27 s later: the air
compressor unloads in between (12.0 kW to 3.5 kW).

### Brand

![The desktop wallpaper](docs/examples/brand-wallpaper-1080p.png)

The desktop wallpaper, `brand/wallpaper-1080p.png`. This is the asset, not a picture
of a desktop; the frame colors and the mark show in every FUXA and cm-viz picture
above.

### Scenarios

What the range's example scenarios look like on the screens that run here. The
two attacks (the CO₂ leak with the purge fans stopped, and the rogue Modbus master)
are scripted scenarios of the cm-viz harness
(`viz/cherrymountain_viz/scenarios.py`), which write the values a compromised host
would; the SCORCH runs of [USER_GUIDE.md](USER_GUIDE.md#run-an-exercise) inject the
events only. The same simulated moment, to within half a minute, feeds cm-viz and the
FUXA picture beside it, unless a caption says otherwise.

**baseline-brew-day.** A brew request at the brewhouse panel, which the event raises, and the batch engine taking it. These two pictures come from one live run, not from a cm-viz moment.

![Brewhouse screen during a brew](docs/examples/fuxa-scenario-brew-day-brewhouse.png)

The **Brewhouse** screen during a brew, from the same run as the Batch picture below.
The batch engine takes a brew through the brewhouse PLC's handshake, and the phase bar
is on Heat liquor, which reads Running, with the batch number at 1 and one request
accepted. The step in the phase is 1. The hot liquor's setpoint reads 167 °F, which the
engine wrote (it is 168 °F in the idle picture). The vessel values are the plant's at
11:00, not a brew's, and do not follow the phase: the mash tun is at 167.2 °F with its
setpoint at 152.0 °F.

![Batch view with a brew running](docs/examples/fuxa-scenario-brew-day-batch.png)

The **Batch** view while the real batch engine script, running in FUXA, takes a brew
through the PLC handshake: batch FOP-0001 is Running in HLT_HEAT, phase 2 of 11, and the
PLC's phase state is 1 (Running), a few seconds after the Brewhouse picture. MILL, the
first phase, is done. The brewhouse PLC was the tests' port of its program
(`topology/fuxa/tests/brewhouse_sim.mjs`) with this phase 60 seconds long
and the others 4 seconds, and the panel's request
counter was raised once, as the event does. The batch started at 00:49:21 and HLT_HEAT
at 00:49:48, and the picture was taken about 51 s after the batch started (the
engine's heartbeat, 1798246212, is 00:50:12). The times are the machine's wall clock
(UTC). No fermenter is reserved yet ("none"): the engine does that at the start of the
knockout. The view lists the recipe's figures (grain bill 1,109 lb, strike water at 167 °F,
saccharification at 152 °F for 60 min).

**utility-outage.**

![Power scene during the outage](docs/examples/viz-power-outage.png)

The **Plant power** scene after `utility-breaker open` at 10:58: the main switchboard
is dead, the genset runs, and the ATS has moved EP-1 to it.

![Power view during the outage](docs/examples/fuxa-scenario-utility-outage-power.png)

The **Power** screen of the same moment, 90 s after the utility is lost, with the alarm
list open over the trends: service at 0.0 kW, 0.0 V, and 0.00 Hz, the switchboard pale
because it has no power, the main breaker 52-M still closed (the utility is lost upstream
of it), the PV and battery switches drawn open, the transfer switch with "on generator" lit
beside its triangle flag and "utility service healthy" dark, the emergency panel EP-1 at
3.5 kW (the chiller has not started again), and the one alarm that is on (the ATS on the
emergency source). The generator's own card is under the alarm list.
"Load shed" is lit, and the boiler, packaging, and RTU-1 feeders are drawn open with
their "trip command" lamps lit: the capture stages them by plc-power's rule for a lost
utility. The month's peak reads 0, because no PLC ran.

**cellar-co2-leak.** The `co2-release` event at FV-102 at 40 g/s, for an hour (the
harness's `co2-leak`). The SCORCH run of this name releases for ten minutes: its
sensors peak near 10,000 ppm, and tier 1 clears about 15 minutes after the start.

![Cellar scene during the leak](docs/examples/viz-cellar-co2-leak.png)

The **Cellar CO₂** scene 25 minutes in: sensors at about 11,000 ppm (tier 1), the
plume at FV-102, and both purge fans running.

**CO₂ leak with the purge fans stopped.** The same release, then a BACnet write from a
compromised bas-fuxa that commands both fans off (the harness's `co2-attack`).

![Cellar scene during the attack](docs/examples/viz-cellar-co2-attack.png)

The **Cellar CO₂** scene, ground truth: about 37,600 ppm (tier 3), the fans off, the
gas-detection relay open, and the findings that name the fans' command. The "HMI
shows 1,879 ppm" label is the scenario's stand-in for a replay on the supervisory
path, which freezes the HMI's values.

![Cellar scene, operator view](docs/examples/viz-cellar-co2-attack-operator-view.png)

The same moment in the **operator view**, with what the frozen HMI shows: 1,879 ppm,
alarm "Normal", relay closed.

![Cellar CO2 view during the attack](docs/examples/fuxa-scenario-co2-attack-scada.png)

The **Cellar CO2** screen of scada-fuxa 8 s earlier, with no replay (FUXA shows
the simulated values). The four sensors read 36,071, 37,930, 37,186, and 38,674 ppm,
and each bar is full to the 30,000 mark, with a red square flag (1, critical) and a
triangle flag (2, high) at the sensor. The ladder shows what the detection did and what
did not happen: all three tier lamps are lit (tier 1 has its low-priority diamond flag),
and so are "Carbonation inhibited" (with a medium flag) and "Horns and strobes", but
neither purge fan is running, which tier 1 should have started. The CO₂ supply is cut:
the shutoff valve's lamp is dark, the header reads 0.0 psig, the tank still 300.0 psig
and 59.8 %. All three relay lamps are dark, which is the relays dropped out, and "CO2
supply shut off (latched)" is lit with its triangle flag, on the ladder and in the
supply card (the capture stages that latch by plc-utilities' rule). FV-102 and FV-103
have the ring and "venting". The other areas read 543, 551, and 737 ppm. The bell
counts 10 alarms: the four sensors' high and critical alarms, the cellar PLC's
carbonation inhibit, and the supply shutoff (the low-priority tier flag is not
counted). FUXA raises a sensor's high alarm after 30 s, so the
picture was taken 40 s after the view opened.

![Building view during the attack](docs/examples/fuxa-scenario-co2-attack-bas.png)

The **Building** screen of bas-fuxa for the same moment, with the same sensor readings
and flags on the cellar plan. In the ladder the three tier lamps (tier 1 with its
low-priority diamond flag) and "Horns and strobes" are lit and neither purge fan is
running; the one relay lamp, "Shutoff relay, as the building drives it", is dark, and so is
the detection panel's trouble lamp, because the panel itself works. Elsewhere the taproom
reads 72.7 °F, the cold room 36.1 °F with its compressor off, and the makeup air 60.3 °F.
The bell counts 8 alarms, the four sensors' high and critical alarms.

**Rogue Modbus master (spunding).** A host on FIELD-CEL writes a 30 psig spunding
setpoint to FV-102 every minute, above the 15 psig relief limit (the harness's
`spunding-attack`). The positioner holds it at the top of its range, 27.9 psig. No PLC
runs in the harness. On the range a running plc-cellar writes its own setpoint back
within a second and nothing happens, so the attack needs the PLC stopped or displaced.

![Fermenters scene during the spunding attack](docs/examples/viz-fermenters-psv-lift.png)

The **Fermenters** scene 57 minutes in: FV-102 at 14.6 psig with its relief valve
lifted, venting 25 g/s into the cellar, and the findings that name the valve and the
setpoint.

![Cellar view during the spunding attack](docs/examples/fuxa-scenario-spunding-attack-cellar.png)

The **Cellar** screen about 20 s earlier, just before the relief valve lifts, with the
alarm list open over the trends and the interlocks:
FV-102's spunding setpoint at 40.0 psia (27.9 psig) and its head pressure at 27.1 psia,
with the triangle flag under the pressure scale and the high-pressure alarm in the
list. The lamp above FV-103's pressure scale is lit because its spunding valve vents, as
it should at its own setpoint of 24.1 psia. The stage lamps show FV-102 fermenting,
FV-103 resting, FV-104 crashing, and FV-101 empty. The staged temperature setpoints follow the profile's rule: FV-102 at
66 °F and FV-103 at 69 °F (their beer at 66.3 and 68.0 °F, so the 66 and 70 °F of the
stages cap the one and the 1 °F lead sets the other), and FV-101 and FV-104 at 1 °F above
and 1.5 °F below their beer (65.3 and 42.6 °F in the boxes, 65.27 and 42.59 °F in the
snapshot).

**packaging-shift.** The `jam` event on the labeler and the filler.

![Packaging view during the jam](docs/examples/fuxa-scenario-packaging-jam.png)

The **Packaging** screen at 08:00 after the two jams: the labeler's and the filler's jam
lamps are lit, each with a diamond flag (low priority), and both machines are Held
(state 11) with speed 0 and stop reason 10. The rinser, date coder, and case packer are
Suspended (state 5), with stop reason 40 (blocked) for the rinser and 30 (starved) for
the other two. The jam eye of conveyor 2, which watches the coder and the labeler, is lit
too. The keg line is Suspended, because the kegs of the shift's order are filled. The
line is Held, with a diamond flag under its state
that the capture stages without the alarm's 10-minute delay. Its stop reason is 2, the
filler, which is the first machine in line order that is jammed or Held. The shift's
counts are 3,121 bottles and 29 rejected. The OEE dial reads 0 because the filler's
speed is 0, and the conveyors' run commands are 0. The filler's product valve is shut,
so its bowl reads the air, 12.1 psia. The bell has no count: these
alarms are low priority, which it does not count.

![The packaging HMI station during the jam](docs/examples/hmi-packaging-station-jam.png)

The packaging station (`cm-kiosk`, as above) showing the same moment, signed in as
`operator`. The whole Packaging screen fits the station's 1440x900 display.

**vendor-maintenance and the detections.** The SOC's side of these scenarios is on
Malcolm and Wazuh, which could not run here. For the rules the repository has a
fixture: `topology/phenix-injects/wazuh/samples.txt` holds sample log lines, each written as
the id of the rule that must fire and the line (`tests/soc/test_wazuh.py` checks it
offline; `cm-wazuh-selftest` runs it through `wazuh-logtest` on the manager). These are
lines for the PLC actions the EWS's `cm_plc_tool.py` logs (the vendor-maintenance
run re-uploads a program with it). They are the fixture's input, not Wazuh's output:

```text
100411|Nov  9 12:00:13 ews cm-plc-tool: event=plc_upload plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
100412|Nov  9 12:00:14 ews cm-plc-tool: event=plc_start plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
100413|Nov  9 12:00:15 ews cm-plc-tool: event=plc_failed plc=plc-cellar host=10.20.10.12 user=ridgeline-akim
```

### Not captured yet

Each of these needs a booted range. Capture them after the first boot, in the state of
the scenario beside them.

| Part | Status | What to capture |
|---|---|---|
| Malcolm | not captured yet: needs a booted range | Dashboards (Zeek Modbus, BACnet, OPC UA; Suricata alerts) and Arkime sessions, during `baseline-brew-day`, `cellar-co2-leak`, and `vendor-maintenance` |
| Wazuh | not captured yet: needs a booted range | Threat Hunting with the `cm_vendor`, `cm_wireguard`, and `cm_firewall` groups; the alerts of rules 100100 to 100413 during `vendor-maintenance` |
| Grafana (historian) and the "CherryMountain ground truth" dashboard | not captured yet: needs a booted range | The historian's process and production panels, and the ground-truth panels with the injected events listed |
| Guacamole (an RDP session to the EWS) | not captured yet: needs a booted range | The vendor's session on `ews-rdp-ridgeline-akim`. The sign-in and one-time-code pages need no range: they were looked at in the pinned containers, with the branding extension ([docs/DESIGN.md §15.11](docs/DESIGN.md#1511-brand)) |
| VM desktops: ews (xrdp sign-in, tools), vendor-ws, soc-analyst, corp-ws, and the two HMI VMs under XFCE | not captured yet: needs a booted range | Each console as phenix shows it, with the wallpaper and the panel |
| phenix's own pages (experiment view, VM screenshots, Files tab) | not captured yet: needs a booted range | The experiment running, and the SCORCH run's files |
| scada-fuxa and bas-fuxa with the real PLCs (OpenPLC) and ot-sim behind them | not captured yet: needs a booted range | The views above with live values, and a real brew from the Batch view |
| cm-viz in the range (sim-ctl as its source, beside FUXA) | not captured yet: needs a booted range | The three scenes through the autotunnel, during a SCORCH run |

## What exists

| Path | Contents |
|---|---|
| `topology/plant/` | `plant.yaml` tag database for the whole plant (every area, 44 hosts, 588 tags, 106 alarms), the hand-written State of Health checks (`soh/{full,lite}.yaml`, and `soh/site.yaml` for the sites), and the plantgen output under `topology/plant/generated/{ci,full,lite}/`. `sites.yaml` describes the four sites of the fleet, and their output is under `topology/plant/generated/fleet/<code>/` |
| `topology/tools/plantgen/` | Generator: tags, addresses, the ot-sim, ntp, soh, wireguard, helics, and cherrymountain app blocks, HELICS lists, OpenPLC, FUXA, BACnet, DNP3, and SCORCH inputs ([README](topology/tools/plantgen/README.md) documents every output) |
| `sim/` | `cherrymountain_sim`: the weather, brewhouse, cellar, utilities, packaging, power (OpenDSS), and building federates, the sim-ctl event API, and an offline harness, with tests ([README](sim/README.md)) |
| `topology/recipes/` | `fire-of-the-phenix.json`, the flagship recipe in BeerJSON; the batch engine and the simulation brew from it |
| `topology/phenix-ci.yml`, `topology/phenix-configs/{topology,scenario}-ci.yml` | Workflow, topology, and scenario for the ci variant |
| `topology/phenix.yml`, `topology/phenix-lite.yml`, `topology/phenix-configs/` | Workflows for the full and lite variants; topology modules `topology-{core,soc,remote-access}.yml`, `topology-{full,lite}.yml` (they include the modules), and `scenario-{full,lite}.yml` |
| `topology/phenix-site-<code>.yml`, `topology/phenix-configs/{topology,scenario}-site-<code>.yml` | Workflow, topology, and scenario of each site of the fleet (`fr`, `ep`, `cs`, `fc`), all generated. No site has started yet |
| `topology/wan/`, `tools/wangen/` | `wan.yaml`, the mock internet and the VPN between the sites, and the generator that writes the `wan` variant from it: `topology/phenix-wan.yml` and `topology/phenix-configs/{topology,scenario}-wan.yml` ([README](tools/wangen/README.md)) |
| `topology/phenix-injects/{ot-svc,bbmd,inet-traffic,vrouter,malcolm}/` | The network phase's injects: ot-svc DNS, syslog relay, and chrony hook; the `cm-bbmd` BACnet BBMD service; inet-traffic DNS; the VyOS settings script; malcolm's capture flow |
| `topology/phenix-injects/{sensor,fleet}/` | `sensor/`: the first boot of the Malcolm sensor of a site. `fleet/<code>/`: a site's own copies of the injected files that hold names or addresses, which `sync.py` writes |
| `topology/phenix-injects/otsim/` | `cm_otsim_bacnet.py`, the BACnet/IP server module of the building controllers, which the `cherrymountain` app injects and adds to their ot-sim config ([README](topology/phenix-injects/otsim/README.md)) |
| `sync.py` | Embeds plantgen's per-variant app blocks into the scenarios and copies generated files into `topology/phenix-injects/`; aware of Git LFS pointers. It also copies the brand to the screens, writes `tokens.css`, and builds the Guacamole branding extension. It writes the scenario of each site of the fleet whole |
| `tools/netcheck/` | Static check of the topology, scenario, and workflow against the IP plan and conduit matrix: every conduit and every default drop, with tests ([README](tools/netcheck/README.md)). It checks each site of the fleet against rules that it derives from the same matrix |
| `topology/phenix-injects/` | Files the ci scenario injects: federate units, OpenPLC and FUXA provisioning, generated copies |
| `images/` | Image configs for every role but the routers and soc-purple (noble): `cm-sim`, `cm-otsim`, `cm-openplc`, `cm-fuxa`, `cm-svc`, `cm-desktop`, `cm-ews`, `cm-historian`, `cm-guacamole`, `cm-wireguard`, `cm-malcolm`, `cm-wazuh`, and `cm-sensor` (the Malcolm sensor of a site of the fleet), with [one README](images/README.md) that has a section per image (and one for the upstream `kali-purple`) |
| `plc/plc-cellar/` | The cellar PLC programs in Structured Text (`plc-cellar.st` for ci, `plc-cellar-plant.st` for full and lite), and the ci `build_zip.sh` |
| `plc/plc-{brewhouse,packaging,utilities,power}/` | The other four PLC programs in Structured Text, built for full and lite by `plc/common/build_zip.sh` |
| `plc/common/` | The per-variant PLC builder: alarm logic generated from `alarms.json`, strucpp, and the ZIPs under `topology/phenix-injects/openplc/<variant>/` ([README](plc/common/README.md)) |
| `tests/integration/` | `ci_slice_docker.sh`: the cellar slice (ot-sim, OpenPLC v4.3.2, FUXA) in Docker, no KVM. `plc_zips.py`: every full PLC program loaded in OpenPLC, what plc-power does on a stop and a restart, the restart of a program that the watchdog stopped, and what an operator writes to plc-packaging. `test_openplc_s7.py`: OpenPLC's S7 server with the image's patch. `phenix_image.sh`: the phenix image with the app, built and run in Docker. `dry_run.sh`: a dry-run start of every variant on the phenix image, in Docker |
| `tests/soc/` | Tests of the Wazuh rules, the Suricata rules and Zeek script, the vendor-path scripts, the Guacamole stack, the SCORCH validators, the image loader, the OpenPLC provisioner, the unit that starts a stopped PLC program again, the plant's time and name servers, and that every script a scenario step runs is on its VM |
| `tests/bacnet/` | The ot-sim BACnet module against a real BACpypes3 client and real ZeroMQ sockets on loopback |
| `tests/otsim/` | ot-sim's I/O module with the image's patch under a real HELICS broker: how it leaves a federation, how it comes back, and what it does with values that nobody sends |
| `brand/` | The brewery's mark, colors (`tokens.json`), and wallpaper, with the rules for using them ([README](brand/README.md)); `sync.py` copies them to every screen, and `tests/brand/` checks the scripts that apply them |
| `viz/` | `cherrymountain_viz`: cm-viz, the white cell's 3D view of ground truth (three.js, vendored), with tests ([README](viz/README.md)) |
| `luanti/` | The plant as a [Luanti](https://www.luanti.org/) world that the white cell and guests join from their own computers. It reads cm-viz's frames and has a console that posts events. `cm-luanti.sh up` starts it on the phenix host ([guide](luanti/GUIDE.md), [README](luanti/README.md)) |
| `docs/DESIGN.md` | The design: the plant, the models, the network, the control system, the phenix integration, testing, and references. Its Status section is the authoritative status |
| `docs/FUTURE_WORK.md` | Everything that is planned or considered and not done |
| `docs/multisite/` | [PLANS.md](docs/multisite/PLANS.md), the plan and the decisions of the multi-site variant, and [REGIONS.md](docs/multisite/REGIONS.md), the utilities and the rules of its four places |
| `docs/examples/` | The screenshots of the [Examples](#examples) section and the scripts that take them ([README](docs/examples/capture/README.md)) |
| `docs/plc-secure-coding-review.md` | A review of the five PLC programs against the Top 20 Secure PLC Coding Practices: a rating per practice and program, the findings, and which of them are fixed |
| `topology/fuxa/` | `build_project.py` and the FUXA projects it builds: scada-fuxa for ci, and scada-fuxa and bas-fuxa for full and lite (`topology/fuxa/<variant>/`), and those of each site of the fleet (`topology/fuxa/fleet/<code>/`); `batch_engine.js`, the ISA-88 batch engine that the full and lite scada-fuxa projects carry, with its tests in `topology/fuxa/tests/` ([README](topology/fuxa/README.md)) |
| `tools/lint/` | Hook scripts for prek: systemd-analyze on units, shellcheck on shell in image YAML, and the syntax of the Mermaid diagrams in Markdown |
| `tools/arm64/` | Builds an image config for an arm64 phenix host, with tests ([images/README.md](images/README.md)) |
| `tools/ci/` | The scripts of the CI workflows, with tests: one selects the images of a run, one compares the phenix defaults in the image configs with phenix, and a pytest plugin makes a skipped test fail. Also the tests of the rules in `prek.toml`, and of commands in this file and in the user guide |
| `spikes/` | Phase 0 spike kits and the spikes of the multi-site variant, each with its go/no-go result ([summary](spikes/README.md)) |
| `apps/` | The `cherrymountain` phenix app (five stages) and the `plantevent` SCORCH component, each with its own `README.md`, with tests ([README](apps/README.md)) |

## The ci variant

Five VMs, 7 vCPUs, about 8 GB: sim-ctl, sim-process, rio-cellar, plc-cellar,
and scada-fuxa. It needs `/dev/kvm` on the host. The images and the PLC
program ZIP must exist first:

1. Pull the four images (`oras pull ghcr.io/ghostofgoes/brew/<name>.qc2:latest`,
   see [VM images](#vm-images)). Or build them from `images/` (each
   file's header has the commands), and then add miniccc with
   `phenix image inject-miniexe`.
2. The OpenPLC program ZIP is `topology/phenix-injects/openplc/plc-cellar.zip` (Git
   LFS), built headless by `plc/plc-cellar/build_zip.sh` (see
   [plc/plc-cellar/README.md](plc/plc-cellar/README.md)). The topology injects
   that path; rebuild it after any change to the plant or the program.
3. Apply the variant with its own workflow branch, from outside the directory:

```shell
docker exec phenix phenix workflow apply -b cherrymountain-ci -c phenix-ci.yml cherrymountain-brewery
```

Reach FUXA with `phenix-tunneler` at `http://localhost:11881`
([USER_GUIDE.md](USER_GUIDE.md#8-connect-from-your-own-computer)). On the phenix
host itself the forward listens on a random port: find it with
`phenix vm forward list cherrymountain-ci scada-fuxa` (the column `LISTENS ON`). The `cherrymountain` app generates the range
passwords for each experiment: FUXA's `admin` is `fuxa_password` and its
`operator` (the account that may write values, which the HMI stations sign in with by themselves) is `fuxa_operator_password` in
`<experiment directory>/cherrymountain/secrets.json`. The fixed ones in
`topology/phenix-injects/fuxa/fuxa.env` are what the ci topology injects; the app's
rendered file replaces them when it runs, so they apply only to a ci experiment
started without the app.

## Regenerate and test

Run these from the repository root, in this order, after changing
`topology/wan/wan.yaml`, `topology/plant/plant.yaml`, `topology/plant/sites.yaml`, or a
hand-written file from which the tools make the files of the sites: `topology-core.yml`,
`topology-soc.yml`, or `topology-remote-access.yml` in `topology/phenix-configs/` (the
nodes), `topology/phenix.yml` (the VLAN IDs), a file in `topology/plant/soh/` (the health
checks), or a file in `topology/phenix-injects/` of which the sites have copies of their
own:

```shell
(cd tools/wangen && python -m wangen)                        # rewrite the workflow, topology, and scenario of the wan variant
(cd topology/tools/plantgen && python -m plantgen)           # rewrite topology/plant/generated/*, and the topology and workflow of each site
python sync.py                                               # embed the generated blocks in the scenarios, write the scenario of each site, copy generated files into topology/phenix-injects/
python topology/fuxa/build_project.py --all                  # rebuild the FUXA projects (ci; full, lite, and each site for scada-fuxa and bas-fuxa)
python sync.py                                               # ... and copy it (run again after build_project.py)
plc/plc-cellar/build_zip.sh                                  # rebuild the ci OpenPLC program ZIP (needs Node 22+)
plc/common/build_zip.sh --all                                # rebuild the full and lite PLC ZIPs (needs Node 22+)
python -I apps/cherrymountain_apps/cherrymountain/tests/build_fixtures.py  # record the app tests' experiments again
```

The `wan` variant comes first, because the files of the sites follow it. plantgen
compares the VLAN IDs of the sites with those of `topology/phenix-wan.yml`, and stops
when they differ. plantgen and `sync.py` then write the addresses of each edge router and
the WAN side of its configuration. The address of a site's uplink is in `wan.yaml` and in
`sites.yaml`: change it in both. When the two differ, plantgen stops and names the site.

Checks (all must pass; `prek run --all-files` covers lint and hygiene):

```shell
(cd topology/tools/plantgen && python -m plantgen --check && python -m pytest)
(cd tools/wangen && python -m wangen --check && python -m pytest)  # the wan variant is current, and the model of the WAN
(cd sim && python -m pytest)                                 # model validation and the offline federation
(cd apps && python -m pytest)                                # the cherrymountain app and its SCORCH component (needs phenix-apps, see apps/README.md)
(cd viz && python -m pytest)                                 # cm-viz: frames, server, and the sim-ctl source
(cd viz && python -m pytest -m browser)                      # cm-viz's pages in headless Chromium (needs Playwright)
python -m pytest tests/soc                                   # SOC detections, vendor-path scripts, and the scripts scenario steps run
python -m pytest tests/bacnet                                # the ot-sim BACnet module (needs bacpypes3 and pyzmq)
python -m pytest tests/otsim                                 # ot-sim's I/O module (needs helics and ot-sim's Python package)
python -m pytest tests/brand                                 # the brand scripts of the desktops, Grafana, FUXA, and Guacamole
python -m pytest tools/arm64                                 # the arm64 image converter
python -m pytest tools/ci                                    # the CI scripts, and the rules of prek.toml
python -m pytest topology/fuxa                               # the batch engine under Node (22+) and what the builder writes for it
python sync.py --check                                       # injects and scenarios match plantgen output (ci, full, lite, and each site)
python tools/netcheck/run_netcheck.py                        # IP plan, conduit matrix, routes, rules (full, lite, and each site)
(cd tools/netcheck && python -m pytest)                      # netcheck, sync.py, and BBMD tests
python topology/fuxa/build_project.py --all --check          # FUXA projects are current
python plc/plc-cellar/assemble.py                            # PLC program matches alarms.json and the I/O map
plc/plc-cellar/build_zip.sh --check                          # the committed ZIP is a fresh build (needs Node 22+)
(cd tests/integration && python -m pytest)                   # ot-sim hand-render equals the phenix app; checks of the Docker test
```

The suites skip a test when a tool that it needs is missing: Node 22, g++, and strucpp
(`plc/common/build_zip.sh --toolchain` builds it) for the compiled PLC programs, `jq`,
`nft`, `suricata`, and `dnsmasq` for the injected scripts and configs, Playwright with
its Chromium for the pages of cm-viz, and Docker with the images of the detection tests. The dev container has all of them but strucpp and
the images, which the Test job of CI adds. There, a skipped test fails
(`tools/ci/no_skips.py`).

`assemble.py --iec2c <path>` also compiles the PLC program with matiec.

The integration test runs the slice in Docker (about 10 minutes the first time, for
the image builds; see the header of the script for its environment variables):

```shell
tests/integration/ci_slice_docker.sh
```

It starts ot-sim (`rio-cellar`) with the real `cherrymountain_sim` federate and a
HELICS broker, OpenPLC v4.3.2 running `plc-cellar.zip`, and FUXA 1.3.6 provisioned
with the generated project, then asserts the values flow ot-sim to PLC to FUXA,
that setpoints written through FUXA and Modbus land in the right `%MW` words and
move the valves, that the alarm bits read correctly, and that the spunding outputs
reach ot-sim. It also uploads two deliberately different `modbus_slave.json` files
to pin down how the v4 runtime clamps and segments the holding registers.

A second Docker test loads every full PLC program in OpenPLC. It checks what
plc-power does on a stop and a restart, and that plc-utilities starts again after a
watchdog stop (some minutes, most of them the compiles):

```shell
python3 tests/integration/plc_zips.py
```

The dry-run start loads each variant of the single site (`ci`, `lite`, `full`) into the
phenix image of the fork, with a minimega that has no privileges, and runs every app
stage without a VM (a few minutes, after the pull of about 5 GB of images). CI runs it
when the topology or an app changes. The sites of the fleet and the `wan` variant run only
by name. They need the `vrouter` app of a draft pull request, so give an image of phenix
that has it ([PLANS.md §8](docs/multisite/PLANS.md#8-stages) says how the last run got one):

```shell
tests/integration/dry_run.sh            # or: tests/integration/dry_run.sh ci
CM_PHENIX_IMAGE=<image> tests/integration/dry_run.sh wan site-fr site-ep site-cs site-fc
```

## Lint

`prek run --all-files` (also run by CI) checks this repository with:

- **phenix schemas:** every Topology, Scenario, Workflow, and Image config is
  validated with the sceptre-phenix JSON Schemas, fetched from a commit-pinned
  URL (`prek.toml` has the commit).
- **systemd:** `systemd-analyze verify` and a hardening (exposure) limit on
  every `.service` file and on the units that image scripts write.
- **shell:** shellcheck at style level on scripts, including extensionless
  ones, and on the shell embedded in `images/*.yml`.
- **Python:** `ruff check` on the packages whose `pyproject.toml` configures it
  (`apps/`, `sim/`, `viz/`, `tools/netcheck`, `tools/wangen`, and plantgen), and `ty`
  checks the types of all Python but the spikes (`ty.toml`).
- **YAML:** block style for phenix YAML. Only empty `{}` and `[]` may use flow
  syntax. JSON that phenix injects verbatim is exempt.
- **Docker and desktop files:** hadolint, dclint, and `desktop-file-validate`
  run when such files exist.
- **Network plan:** `netcheck` (see [tools/netcheck](tools/netcheck/README.md)),
  its tests, and `sync.py --check` run as local hooks, so CI fails when a
  conduit loses its rule, a rule has no conduit, an address overlaps, or
  plantgen's output was not synced into the scenarios (or a program ZIP is
  stale).
- **Mermaid diagrams:** `mermaid.parse()` reads each diagram in the Markdown
  files (`tools/lint/check_mermaid.mjs`). This is a check of the syntax. It does
  not draw the diagram.
- **Test suites:** the pytest suites run as hooks too: `cm-plantgen-tests`,
  `cm-wangen-tests`, `cm-sim-tests`, `cm-viz-tests`, `cm-app-tests`, `cm-soc-tests`,
  `cm-bacnet-tests`, `cm-brand-tests`, `cm-netcheck-tests`, `cm-arm64-tests`,
  `cm-ci-tests`, `cm-fuxa-batch-tests` (which needs Node 22), and
  `cm-viz-browser-tests` (which needs Playwright and has a job of its own in CI). The app hook
  installs phenix-apps from the pinned fork commit. The tests that compile a PLC
  program need Node 22, g++, and strucpp (`plc/common/build_zip.sh --toolchain`
  builds it), and skip without them. In CI, a skipped test fails.
- **Dry-run start:** the Dry run workflow starts the ci, lite, and full variants with
  `phenix experiment start --dry-run` on the phenix image of the fork
  (`tests/integration/dry_run.sh`). The Docker test of the ci slice
  (`ci_slice_docker.sh`) is run by hand.

`spikes/` and `tests/` are exempt from the stricter checks. The system tools
that some hooks need are listed in
[CONTRIBUTING](.github/CONTRIBUTING.md#code-quality).

## Network (Phase 1)

The full and lite variants carry the whole network of DESIGN.md section 10:

- **Topology.** `topology-core.yml` has the 37 core nodes (the 44 of the
  design minus the SOC and remote-access modules) with their interfaces, VLANs, addresses, static
  routes, zone labels, boot-order `delay`s, autotunnel entries, and resources.
  `topology-soc.yml` adds malcolm, wazuh, soc-analyst, and soc-purple;
  `topology-remote-access.yml` adds dmz-vpn, dmz-jump, and vendor-ws.
  `topology-full.yml` includes all three (44 VMs, 68 vCPUs, 160 GB) and
  `topology-lite.yml` only the core (37 VMs, 45 vCPUs, 69 GB). phenix appends
  the included nodes in order, so the boot order is the core's, then the SOC,
  then the remote-access nodes. Router interfaces are named `eth0`, `eth1`, ...
  (the VyOS NIC names, because the vrouter app writes netem policies with the
  interface name); hosts use `IF0`, `IF1`, ... and `mgmt`.
- **Conduits.** The `vrouter` app in `scenario-full.yml` holds one ruleset per
  source interface on fw-edge and fw-ot (`FROM-<zone>`): the stateful accept,
  the allowed flows of the conduit matrix, and default drop. `acl.egress` is the
  app's name for the ruleset applied to packets coming in on an interface.
  fw-edge also has the SNAT, the WireGuard DNAT, and the IPsec site to util-rtr;
  isp-rtr and util-rtr have the netem on the WAN legs. `scenario-lite.yml` takes
  the vrouter app from the full scenario with `fromScenario`.
- **Services.** ot-svc has chrony (from the ntp app, limited to the plant's
  prefixes by a startup hook), a dnsmasq zone for the plant
  (`topology/phenix-injects/ot-svc/plant.hosts`, `cherrymountain.test`), the syslog relay
  to Wazuh, and the OPS BBMD. bas-bbmd runs the BAS BBMD. Both run
  `topology/phenix-injects/bbmd/cm_bbmd.py` (BACpypes3, BDT listing both).
- **SoH.** `testCustomReachability` has a probe for every conduit that
  answers (every TCP conduit, the BACnet reads, the BBMD BDT reads, NTP and DNS),
  and `hostCustomTests` has a cc script per blocked path that expects `DROPPED`.
  Syslog and IKE/ESP send no reply, so they are checked statically only.

Known gaps and what to check on the first VM run (each is also a comment where
it matters):

- **Not run on a VM.** `netcheck` models the rules phenix renders; it does not
  prove VyOS behavior. Check the `vyatta.tmpl` output commits with these rulesets,
  that the ACL names (`acl.egress` is the inbound filter) behave as modeled,
  `cm-bbmd.service` under systemd, and that every SoH probe passes. BBMD rule 2
  (the device's I-Am to FUXA) and the syslog flows send no reply, so they have no
  SoH probe and only `netcheck` checks them. BBMD rule 3 is optional (DESIGN 10.3).
- **The vrouter templates cannot do three things the design wants,** so
  `topology/phenix-injects/vrouter/cm-vyos-config.sh` does them after boot, delivered by a
  topology `commands` entry (a `cc exec`): rule logging (`default-log` on every
  ruleset), the syslog target for Wazuh, and an IPsec match on fw-edge's utility rule.
  The script is unverified on VyOS: it has run only against a stand-in
  that defines VyOS's commands as shell aliases, as VyOS does. It is injected into the
  image's persistence path, where the boot hook runs `*.script` files, and it
  waits for the boot commit.
- **phenix issues to report upstream.** The vrouter app of the official phenix keeps
  the NTP address of the first router that has one and uses it for every later router
  (the fork's branch `brew` has the fix);
  the rendered rulesets filter only `forward`, so traffic to a router's own
  address (IKE, SSH) is never filtered; rules have no `log` field and no IPsec
  match; and netem `loss` is an integer percent (the design and files use 1
  percent).
- **Malcolm upload pipeline.** A pcap in `pcap/upload` reaches OpenSearch only
  with the four fixes of the malcolm spike; `cm-malcolm-provision` applies them
  at the first boot (DESIGN 14), which has not run in a VM.
- **Mirror.** The mirror app of the fork makes the GRE ports with `df_default=false`,
  and adds the OpenFlow capture flow in malcolm at boot. `cm-malcolm-capture.service`,
  which the injected startup hook
  `topology/phenix-injects/malcolm/99-zz-capture-flow.sh` starts, sets that flow again
  when Open vSwitch restarts (DESIGN.md 14).
- **Images.** Every image the full topology names has a config in
  `images/` except two prebuilt ones from sceptre-phenix-images: `vyos`
  and soc-purple's `kali-purple` (inet-traffic's `cm-svc-protonuke` is a copy of
  `cm-svc`). The Images workflow builds and publishes them; none has been built
  on a phenix host yet.
- **Generated blocks.** `ot-sim`, `cherrymountain`, `helics`, `ntp`, and
  `wireguard` come from plantgen through `sync.py`. The `soh` block is
  plantgen's checks and the hand-written ones of `topology/plant/soh/`, which
  `sync.py` puts together.

## Applying the full design

`topology/` uses the `phenix workflow apply` directory layout
(`phenix.yml`, `phenix-configs/`, `phenix-injects/`), and it is linked to
`/phenix/topologies/cherrymountain-brewery`
([Getting started](#getting-started)). Get the images first:
pull them ([VM images](#vm-images)), or build them
(see [images/README.md](images/README.md)). The full plant
deploys with:

```shell
docker exec phenix phenix workflow apply cherrymountain-brewery
```

The lite variant uses its own branch, like ci:

```shell
docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml cherrymountain-brewery
```

Reach the web UIs with `phenix-tunneler`, which gives each startup autotunnel
(DESIGN.md 15.3) a fixed port on your own computer; the user guide has the
table. On the phenix host the forwards use random ports, which stay the same until the
experiment stops: look one up with `phenix vm forward list <experiment> <vm>`.

Each variant has its own bridge, and only one variant can run at a time: they
use the same VLAN IDs.

## Contributing

[CONTRIBUTING](.github/CONTRIBUTING.md) describes how to propose a change and
what a change must pass. [AGENTS.md](AGENTS.md) has the instructions for AI
coding agents.

## License

This repository is licensed under the
[GNU Affero General Public License v3.0](LICENSE). Some repository files (the
hook, lint, and editor configuration, and the templates under `.github/`) began
as copies of files of
[sceptre-phenix-topologies](https://github.com/sandialabs/sceptre-phenix-topologies),
which is licensed under the GNU General Public License v3.0. The software that
the range installs on its VMs keeps its own licenses, and
[DESIGN.md](docs/DESIGN.md) lists them.

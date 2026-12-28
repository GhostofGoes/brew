# CherryMountain Brewery: phenix topology design

> **Status:** built and tested offline; nothing has run on a phenix host yet
> ([Status](#status)). This document specifies the CherryMountain Brewery topology for
> [phēnix](https://github.com/sandialabs/sceptre-phenix): the configs, images,
> programs, and simulation code of the range. [USER_GUIDE.md](../USER_GUIDE.md) is
> the step-by-step guide to building, starting, reaching, and using it.
>
> **tl;dr:** a 44-VM, all open-source OT cyber range of a Colorado
> microbrewery. It covers brewhouse, cellar, bottling, utilities, plant power,
> and building automation. FUXA is the SCADA/HMI, OpenPLC runs the PLCs, and
> ot-sim provides the field devices. The physics run in a HELICS co-simulation.
> Blue-team monitoring and vendor remote access are included, and the range
> exercises most phenix capabilities.

## Status

This section is the authoritative status of the range. The README and the
user guide point here; when they disagree with it, this section is right.

This document describes one site, in the variants `full`, `lite`, and `ci`. A
multi-site variant, with four breweries and a head office, is in progress. Its plan,
its decisions, and its state are in [multisite/PLANS.md](multisite/PLANS.md), and
[§15.3](#153-topology-modules-and-variants) says where its files are.

**Nothing has run on a phenix host or in a VM yet.** Every part is built, and
tested as far as it can be without one. The `ci` variant (the cellar slice,
five VMs) is the furthest along: its integration test runs ot-sim, the OpenPLC
v4 runtime, and FUXA together in Docker. Every image has a config
([images/README.md](../images/README.md)). The Images workflow builds them with
phenix on a GitHub runner and publishes them; none has been built on a phenix
host, and no variant has been started with `phenix workflow apply`.

One report goes further. Its only source is commit `674cb51` (2026-11-30), which
added `tools/arm64`, with its pull request (number 12), which says the same. The
message says that the four images of the ci variant were built for arm64 and that the
variant "came up healthy on them under burger (20 checks ok)"; the text that it added
to [images/README.md](../images/README.md) named an Apple Silicon machine. Nothing
says what burger is, or that phenix started the variant, so it does not count here as
a run on a phenix host. There is no log, no list of the 20 checks, no topology for
arm64, and no second run in this repository, and the four image configs have changed
since.

| Phase | Status | Left to do |
|---|---|---|
| 0: Spikes | **Done.** Ten spikes are go; the TheHive case-management spike is a no, with DFIR-IRIS deferred to [future work](FUTURE_WORK.md#soc-case-management-with-dfir-iris) | Nothing. What each spike left untested is in its row of [§18](#18-implementation-roadmap) |
| 1: Network | **Built, checked statically.** The topology modules, the firewall rulesets, the services on ot-svc, both BBMDs, the post-boot VyOS script, and the SoH probes. `netcheck` compares all of it with the conduit matrix | The VM run: every conduit and every blocked path under SoH, and the VyOS script on VyOS |
| 2: Simulation | **Built, run offline.** `plant.yaml`, plantgen, the seven federates, ground truth, and the offline harness ([§9.6](#96-implementation-status-and-validation)). A simulated brewer, cellar crew, and line operator do the hand work, so beer moves from the brewhouse to the filler over days. The whole plant ran offline for 54 simulated hours, and the seven federates ran 24 h under HELICS without real-time pacing | The ot-sim `logic` blocks, and a 24 h soak under HELICS in real time, with the ot-sim I/O modules |
| 3: Control | **Built, run offline.** All five PLC programs and their full and lite ZIPs, with the alarm logic generated from `alarms.json`, the hardwired CO₂ interlock ([§6.7](#67-cellar-co2-life-safety-interlock)), the peer reads, the fermentation profile, and the packaging line's operator panel. All five run in the tests as compiled programs against the federates. The scada-fuxa and bas-fuxa projects are generated, with a process graphic for each area, each run in a real FUXA server against a stand-in plant ([topology/fuxa/README.md](../topology/fuxa/README.md#the-process-graphics)); the batch engine brews a double-brew day unattended in the offline federation and ran in a real FUXA server against a stand-in PLC, with the operator sign-in and the kiosk's automatic sign-in. The `cherrymountain` app provisions the PLCs, FUXA, the historian, and the kiosks | The full and lite programs against their field devices (in Docker the five full ones load and run, [§12.1](#121-openplc-v4-runtime-v3-fallback)), and FUXA writing to plc-brewhouse over OPC UA |
| 4: Power and BAS | **Built, run offline.** The power and building federates. `plc-power` does load shed, staged restoration, and BESS dispatch, and schedules the on-peak shift, the recharge, the monthly demand reset, and the weekly genset exercise from the ATS controller's clock ([§12.1](#121-openplc-v4-runtime-v3-fallback)). The BAS controllers serve BACnet through the ot-sim BACnet module in this repository ([§16](#16-new-and-extended-software)), tested against BACpypes3 and BAC0 clients | The outage and CO₂ scenarios on a VM, and FUXA reading the controllers through the BBMDs |
| 5: SOC and remote access | **Built, run in part outside a VM.** Images and boot provisioning for Malcolm, Wazuh, WireGuard, Guacamole, and the desktops; the Suricata rules (checked on Suricata 7.0.3 and Malcolm 26.12.1's 8.0.8), the Zeek script (checked in Malcolm's Zeek image), and the Wazuh rules (checked in Wazuh 4.14.11 logtest), each with tests; per-experiment vendor and WireGuard secrets. Later reviews of both configurations against the source and documentation of Malcolm 26.10.0 and Wazuh 4.14.10 changed them ([§14](#14-blue-team-monitoring)). Malcolm's provisioning and its capture containers then ran for real outside a VM (all 40 Suricata rules of that time on 8.0.7, all 16 Zeek notices, and Arkime's sessions from the rotated pcap, on a stand-in for the mirror port), and so did the Guacamole stack; the Wazuh rules ran in logtest, and the first-boot changes in an emulation of the unit's sandbox | Everything on a VM and under systemd: the mirror's feed into Malcolm, with Logstash, NetBox, and Strelka, which no run started; the Wazuh first-boot setup, the agents, and syslog; and the vendor's path end to end |
| 6: Polish | **Started.** `cm-viz`, the white cell's 3D view, built and tested offline ([§15.10](#1510-white-cell-3d-view-cm-viz)); `plantevent` and the five plant-driving SCORCH runs ([§15.6](#156-scorch-pipelines)); the operations runbook ([§15.9](#159-operations)); the brand on every screen ([§15.11](#1511-brand)); every test suite in prek and CI | The Builder package, an e2e run on a VM, cm-viz in the range with its operator-view relay, and the upstream pull requests (the ot-sim BACnet module and the `ot-sim` app's support for it are on fork branches) |

[§18](#18-implementation-roadmap) has each phase's scope and exit criteria and
the spike results. [§19](#19-risks-and-open-questions) lists the risks and the
decisions taken. Everything that is left to do, in every phase, is in
[FUTURE_WORK.md](FUTURE_WORK.md), which starts with what
[the first run on a phenix host](FUTURE_WORK.md#the-first-run-on-a-phenix-host)
has to show; the user guide's [Known limits](../USER_GUIDE.md#known-limits)
says what to check on the first start.

## Contents

- [Status](#status)

1. [Summary](#1-summary)
2. [Goals and non-goals](#2-goals-and-non-goals)
3. [The plant](#3-the-plant)
4. [Brewery primer and glossary](#4-brewery-primer-and-glossary)
5. [How real breweries are automated](#5-how-real-breweries-are-automated)
6. [Process design](#6-process-design)
7. [Electrical distribution and energy](#7-electrical-distribution-and-energy)
8. [Building automation](#8-building-automation)
9. [Simulation and co-simulation](#9-simulation-and-co-simulation)
10. [Network architecture](#10-network-architecture)
11. [Node inventory and resources](#11-node-inventory-and-resources)
12. [Control system design](#12-control-system-design)
13. [Vendor remote access](#13-vendor-remote-access)
14. [Blue-team monitoring](#14-blue-team-monitoring)
15. [phenix integration](#15-phenix-integration)
16. [New and extended software](#16-new-and-extended-software)
17. [Testing and validation](#17-testing-and-validation)
18. [Implementation roadmap](#18-implementation-roadmap)
    - [Future work](#future-work)
18A. [Regulatory and standards context](#18a-regulatory-and-standards-context)
19. [Risks and open questions](#19-risks-and-open-questions)
20. [Licensing](#20-licensing)
21. [References](#21-references)

---

## 1. Summary

CherryMountain Brewery is a notional production brewery and taproom on the
Colorado Front Range. Its flagship West Coast IPA is **"Fire of the Phenix"**.
This topology emulates the brewery's OT network end to end:

- **Process:** brewhouse, cellar, and bottling and kegging. Utilities include
  glycol, steam, compressed air, CO₂, water treatment, wastewater
  neutralization, and clean-in-place (CIP).
- **Plant electrical system:** a utility service with an automatic transfer
  switch (ATS) to a standby generator, plus rooftop PV and a battery energy
  storage system (BESS). The utility tariff has the published rates
  of a real utility.
- **Building automation system (BAS):** the taproom/office HVAC, a walk-in
  cold room, and brewhouse and cellar ventilation with CO₂ safety interlocks.
- **Supervisory systems:** FUXA for SCADA, HMI, alarms, and recipes, plus a
  historian and an engineering workstation.
- **Remote access:** a vendor path over WireGuard to a Guacamole jump host.
- **Blue-team monitoring:** Malcolm (Zeek with CISA ICS parsers, Suricata,
  and Arkime) and Wazuh.

All components are open source. A HELICS co-simulation couples the process,
power, and building physics. ot-sim field devices expose that physics over
Modbus, DNP3, and BACnet (BACnet through a new ot-sim module). The
topology uses phenix's workflow layout, core and user apps, state of health
(SoH), packet capture, SCORCH, and image builds; a Builder package is
[future work](FUTURE_WORK.md#exercise-support) ([§15.8](#158-builder-package)).

## 2. Goals and non-goals

**Goals**

- A realistic, internally consistent brewery OT environment. Engineers and
  operators can run it, defenders can baseline it, and researchers can extend
  it.
- Use only open-source software, with permissive or copyleft OSI licenses. One
  node is an exception, by its upstream image: soc-purple's parseus runs Elastic's
  own Elasticsearch, Kibana, and Logstash containers ([§20](#20-licensing)).
- Run fully unattended: every VM is configured at boot from injected files,
  with no manual GUI setup.
- Use as much of phenix as applies: apps, SoH, packet capture, images,
  SCORCH, Builder, and the workflow directory layout.
- Show how brewery subsystems interact: process ↔ utilities ↔ building ↔
  power ↔ utility grid.
- Fit one host. The full variant is sized for 32 or more cores and 512 GB
  RAM, of which its VMs take 160 GB ([§15.9](#159-operations)). A lite variant
  and a CI variant scale it down.

**Language requirement**

- **The project language is US English (en-US), and the intended users are
  native English speakers.** This applies to:
  - all documentation and README text
  - HMI and BAS screens and alarm messages
  - tag and point descriptions and FUXA project text
  - PLC program comments, code comments, log messages, and commit messages
- Use US spelling (for example "color", "neutralization", "liter").
- No localization or internationalization is required. FUXA's UI language
  is set to English.
- **Units:** US customary units are primary on HMIs and in documents (°F,
  psig, gal, bbl, lb). SI units appear in model internals and where
  standards require them.
- **Dates and times:** data, logs, and APIs use ISO 8601 timestamps. HMIs
  use en-US display conventions.

**Repository requirements**

These apply to the final design and to the code that builds it, not to the
Phase 0 spike kits or the integration test. [§17](#17-testing-and-validation)
lists the hooks.

- **Every check runs locally and in CI.** `prek run --all-files` runs the same
  hooks as the CI workflow (prek 0.6.0; the workflow runs on push to `main`
  and on `pull_request`).
- **Schema validation.** Every phenix config is validated with
  `check-jsonschema` 0.40.0 against sceptre-phenix's JSON Schemas. The schemas
  are pinned by commit (`5667edf`), and `--base-uri` makes their `$ref`s
  resolve at that commit. A `require-pattern` hook guards `apiVersion`,
  because the umbrella schema lets a file with a mistyped API group through
  unchecked.
- **Block-style YAML.** Phenix YAML configs use block style and avoid flow and
  JSON syntax. A scoped yamllint rule allows only empty `{}` and `[]`. JSON
  that phenix injects verbatim is exempt. The YAML sketches in this document
  use flow style for brevity; the files do not.
- **systemd units** follow current best practice (sandboxing directives,
  explicit `Type=`, correct ordering, no deprecated keys). They are checked
  with `systemd-analyze verify` and a `systemd-analyze security` exposure
  threshold.
- **`.desktop` files** are checked with `desktop-file-validate`.
- **Shell** is checked with shellcheck, including the shell embedded in image
  YAML.
- **Dockerfiles** are checked with hadolint v2.15.1 and **Compose files** with
  dclint v3.1.0. Both follow current best practice.
- **Documentation.** Every image and every app has a README. Images share one
  `images/README.md` with a section per image; each app ships its own
  `README.md`. The `POSTBUILD_*` scripts in image configs are phenix defaults
  and are not linted.
- **phenix app metadata** is validated with Pydantic, following
  sceptre-phenix-apps ([§16](#16-new-and-extended-software)).
- **Python style.** All project code uses Pydantic models where a dataclass or
  record fits, type annotations on every non-local variable (module,
  class, and instance attributes), and `pathlib` for paths. The types are checked
  with ty 1.1.0, with one configuration for all of it (`ty.toml`).

**Non-goals (attach points are noted for later)**

- **Adversary emulation.** Offensive Kali, Caldera, and caldera-ot are not
  deployed (soc-purple is Kali Purple, the defensive edition, in the SOC).
  The `caldera` app and SCORCH `caldera`/`art` components can attach to the
  DMZ, the CORP zone, or the vendor network later.
- **Business IT.** ERP/MES, LIMS, Active Directory, and email are not
  deployed. The CORP zone has a single workstation as the attach point. The
  taproom point of sale is part of this: no card-payment system is deployed,
  so PCI DSS is out of scope, and the CORP zone is where a POS segment would
  attach ([§18A](#18a-regulatory-and-standards-context)).
- **Real safety instrumented systems.** Safety interlocks are modeled in
  PLC logic and simulated hardwired relays. IEC 61511 SIS design is out of
  scope.
- **High-fidelity building energy analysis.** The building models are
  low-order (see [§8](#8-building-automation)).
- **Regulatory paperwork.** Permits, licenses, filings, training, and the
  written programs a real brewery keeps (TTB, OSHA, the fire code, the POTW)
  are documented, not emulated. The range keeps the *records* the controls
  would produce for them, so exercises can ask what an attacker could falsify
  ([§18A](#18a-regulatory-and-standards-context)).

The company, the utility (*Summit Valley Power*), the ISP (*ShadeCast
Cable*), and the integrator (*Ridgeline Process Controls*) are fictional.

## 3. The plant

### 3.1 Site and capacity

| Item | Value |
|---|---|
| Location | Colorado Front Range, about 5,200 ft (1,585 m) elevation |
| Ambient pressure | about 12.1 psia (83.4 kPa). Water boils at about 202.3 °F (94.6 °C); 16 °P wort at about 202.9 °F (94.9 °C) |
| Annual production | about 2,500 bbl/yr (US beer barrel = 31 gal = 117.3 L) |
| Brewhouse | 15 bbl, two-vessel, steam-heated: mash/lauter tun (MLT) and kettle/whirlpool |
| Liquor tanks | 30 bbl hot liquor tank (HLT), 30 bbl cold liquor tank (CLT) |
| Cellar | 4 × 30 bbl unitanks (FV-101…104), double-batched (two brews per FV); 2 × 30 bbl bright beer tanks (BBT-201/202) |
| Packaging | 12 oz bottling line at about 1,800 bottles/h (about 5.4 bbl/h); semi-automatic two-station keg washer/filler at 20 kegs/h (½ bbl kegs, 10 bbl/h); manual palletizing. A shift packages one bright tank, about 28 bbl: 4,800 bottles (14.5 bbl) in 2 h 40 min and 27 kegs (13.5 bbl) in 1 h 21 min, and jams on top of that |
| Packaging plan | One packaging shift for each double-brew day, half of the beer in bottles and half in kegs. The half is a choice, made to have work for the bottling line: small craft breweries sell more on draught, 78 % at the median brewery of a Brewers Association survey ([§21.1](#211-open-data)). A two-station machine that washes and fills is sold at 20 to 24 kegs/h |
| Taproom | about 120 seats, with a walk-in cold room for kegs |
| Building | One single-story building of about 18,000 sq ft gross floor area (brewhouse, cellar, packaging, warehouse and cold room, taproom, office). The size is a design assumption, chosen so the building sits in the small-building class of the local benchmarking ordinance and below the state's 50,000 sq ft threshold ([§18A](#18a-regulatory-and-standards-context)) |
| Jurisdiction | Notional. Where a rule depends on the city or county, the design uses the City and County of Denver as the representative Front Range jurisdiction (the weather is Denver TMY3) and says so; the sewer is a Metro Water Recovery member system, and water is municipal (no well) |
| Brew schedule | About 167 brews/yr (3.2/week), run as same-day double batches: two 15 bbl brews back to back fill one 30 bbl FV. That is 1–2 double-brew days a week. A double-brew day runs about 11.5 h (05:00–16:30). plc-brewhouse runs one phase at a time, so the second brew starts when the first is knocked out, its mash-in about 5.5 h after the first, and both boils finish by about 15:45, before the utility on-peak window ([§7.4](#74-utility-tariff-from-public-rates)). The built-in operator, which runs the brewhouse while no PLC writes, overlaps the brews (the second mash-in after about 3.5 h) and is done by about 13:15 |

**Capacity check.** An IPA occupies an FV for about 14 days, plus about 1
day of CIP and turnaround. Each FV therefore turns about 24 times a year,
which gives 4 × 30 bbl × 24 ≈ 2,900 bbl/yr of cellar capacity.
2,500 bbl/yr is about 86% utilization, so the schedule has headroom for
seasonal beers and delays.

### 3.2 "Fire of the Phenix" (notional recipe)

The recipe is stored as data in [BeerJSON](https://github.com/beerjson/beerjson)
1.0.2 at `topology/recipes/fire-of-the-phenix.json`, and a test validates it against
that schema. FUXA's batch engine is built from it, and plantgen puts it into
`helics.json` for the brewhouse federate, so both brew the same grain bill, mash,
boil, and hops. The fermentation temperatures are not read from it: plc-cellar and
the cellar's built-in operator have their own profile
([§6.3](#63-areas-equipment-and-control-strategies)).

| Parameter | Target |
|---|---|
| Style | West Coast IPA |
| OG / FG | 1.066 (16.1 °P) / 1.012 (3.1 °P) |
| ABV / IBU / SRM | about 7.1% / 68 / about 7 |
| Grain bill | 2-row pale 88%, Munich 6%, Crystal 40L 3%, Carapils 3% |
| Mash | single infusion 152 °F (66.7 °C) for 60 min; mash-out 168 °F (75.6 °C) |
| Boil | 60 min at the local wort boiling point (about 202.9 °F) |
| Hops | Columbus at 60 min (bittering); Centennial at 10 min; whirlpool Citra + Simcoe at 180 °F for 20 min; dry hop Citra/Mosaic/Simcoe at 2 lb/bbl on day 5 |
| Yeast | American ale (Chico-type) pitched at 64 °F; ferment at 66 °F; free-rise to 70 °F for the diacetyl rest |
| Finishing | cold crash to 34 °F; carbonate to 2.6 volumes CO₂ in the BBT |

The bittering additions are sized with an altitude-derated utilization
([§9.3](#93-models)). A recipe calculated at sea level would come in under
its IBU target at 5,200 ft.

## 4. Brewery primer and glossary

| Term | Meaning |
|---|---|
| Liquor | Brewing water. Hot liquor is held in the HLT; cold liquor in the CLT. |
| Grist | Milled malt. A roller mill feeds the grist case or hydrator. |
| Mash / MLT | Grist mixed with hot liquor so enzymes convert starch to sugar. The mash/lauter tun (MLT) does both mashing and lautering. |
| Vorlauf | Recirculating the first runnings until they run clear. |
| Lauter / sparge / runoff | Separating sweet wort from the grain bed (lauter), rinsing the bed with hot liquor (sparge), and transferring wort to the kettle (runoff). |
| Wort | Sugary liquid before fermentation. |
| Kettle / boil | Boiling wort to sterilize it, isomerize hop acids, and drive off volatiles. |
| Whirlpool | Swirling hot wort so trub settles in a cone; also used for a hop stand at sub-boiling temperature. |
| Knockout | Transferring hot wort through the heat exchanger (HX) to the fermenter. |
| Heat exchanger (HX) | Plate heat exchanger. Stage 1 uses cold liquor, stage 2 uses glycol. |
| Aeration / oxygenation | Adding O₂ to wort at knockout, about 8–10 ppm, for yeast growth. |
| Pitching | Adding yeast to the wort. |
| FV / unitank | Fermentation vessel. A unitank is a conical, jacketed, pressure-rated tank used for both fermentation and conditioning. |
| Krausen | Foam head during active fermentation. |
| Diacetyl rest | Holding warm at the end of fermentation so yeast reabsorb diacetyl (buttery off-flavor). |
| Dry hop | Adding hops to fermenting or finished beer for aroma. |
| Hop creep | Refermentation caused by hop enzymes after dry hopping. It produces extra attenuation, CO₂, and pressure. |
| Spunding | Capturing fermentation CO₂ by holding tank pressure with a relief (spunding) valve. |
| Cold crash | Chilling to about 32–34 °F to drop yeast and haze. |
| BBT | Bright beer tank: holds finished beer for carbonation and packaging. |
| Volumes (CO₂) | Carbonation level. 1 volume ≈ 1.96 g/L CO₂. |
| DO / TPO | Dissolved oxygen / total package oxygen; quality limits on oxygen pickup. |
| Filler / crowner | Counter-pressure bottle filler and crown capper, usually built as one machine (monoblock). |
| Coder, labeler, checkweigher, case packer | Downstream packaging machines. A fill-level inspector or checkweigher rejects under-filled bottles. |
| Keg washer/filler | Cleans, sanitizes, purges, and fills kegs. |
| CIP | Clean-in-place: automated caustic, acid, and sanitizer (for example peracetic acid, PAA) cycles through tanks and lines. |
| Swing panel / flow plate | A manual U-bend panel that routes CIP or product. Proximity switches prove the bend position. |
| Mix-proof valve | A double-seat valve that keeps product and CIP separate while letting both lines run. |
| Glycol | Propylene glycol solution (about 35%) chilled to about 28 °F and circulated through tank jackets. |
| °P / SG | Degrees Plato / specific gravity, the sugar concentration. |
| IBU / SRM | International Bitterness Units / Standard Reference Method (color). |
| bbl / hL | US beer barrel (31 gal) / hectoliter (100 L); 1 bbl ≈ 1.173 hL. |
| TTB | The US Alcohol and Tobacco Tax and Trade Bureau, which sets federal excise and recordkeeping rules for brewers. |

**Abbreviations** that this document uses and does not explain where they stand:

| Abbreviation | Meaning |
|---|---|
| ABV | Alcohol by volume |
| BMS, PCS | Battery management system, and power conversion system: the inverter of the battery |
| BOD, TSS | Biochemical oxygen demand and total suspended solids, two measures of wastewater |
| CGA | Compressed Gas Association |
| CGMP | Current good manufacturing practice |
| COLA | Certificate of label approval, from TTB |
| COP | Coefficient of performance: the heat that a chiller or heat pump moves for each unit of electricity |
| DER, DERMS | Distributed energy resource (the PV array, the battery, the generator), and the utility's system that manages them |
| EHS | Extremely hazardous substance |
| EUI | Energy use intensity: a building's energy in a year for each square foot |
| GHS | Globally Harmonized System, for the labels of chemicals |
| IDLH | Immediately dangerous to life or health |
| KPI | Key performance indicator |
| MAWP | Maximum allowable working pressure |
| MCC, MSB | Motor control center, and main switchboard |
| OEE | Overall equipment effectiveness |
| OEM | Original equipment manufacturer: the maker of a machine |
| OSI | Open Source Initiative |
| POTW | Publicly owned treatment works: the public sewage plant |
| PSM, RMP | Process safety management (OSHA), and risk management program (EPA) |
| REL | Recommended exposure limit (NIOSH) |
| SIU | Significant industrial user of a public sewer |
| SOC | Security operations center |
| TOU | Time of use, a tariff whose price depends on the hour |
| TPQ | Threshold planning quantity |

## 5. How real breweries are automated

This section summarizes research into real brewery automation and maps each
finding to a design choice.

### 5.1 Architecture patterns

- **PLC/SCADA split.** PLCs own real-time control: I/O, PID loops,
  sequences, and interlocks. SCADA/HMI owns recipes, batch execution, alarm
  acknowledgement, and trends.
  → *Design:* OpenPLC owns control; FUXA owns recipes, batch sequencing,
  and alarms.
- **Batch control with ISA-88.** Procedures and recipe parameters live in a
  batch engine. Equipment modules and their interlocks live in the PLC.
  Stone Brewing moved its brewhouse from Siemens BRAUMAT to Rockwell PLCs
  with Ignition HMI, historian, batch, and MES. The project used ISA-88 and
  ISA-101 high-performance HMI guidelines in a hub-and-spoke architecture.
  → *Design:* PLC programs expose ISA-88 *phases* (for example `MASH_IN`,
  `BOIL`, `KNOCKOUT`). FUXA server scripts sequence phases from recipe
  parameters.
- **OEM islands on packaging.** Packaging machines usually arrive with
  their own controllers and protocols. For example, Lakefront Brewery's
  packaging line runs on a GuardLogix safety controller over EtherNet/IP.
  → *Design:* packaging gets its own PLC, a different SCADA protocol
  (S7comm), and a PackML state model.
- **Small-cellar practice.** A typical small cellar uses one PLC with a
  touchscreen, controlling a glycol solenoid per jacket zone on every
  fermenter. One published example runs five 30 bbl FVs on an
  AutomationDirect PLC.
  → *Design:* a dedicated cellar PLC runs per-zone glycol control for every
  FV and BBT.

### 5.2 Standards applied

| Standard | Use in this design |
|---|---|
| ISA-88 (IEC 61512) | Physical model (enterprise → site → area → process cell → unit → equipment module → control module) and procedural model (procedure → unit procedure → operation → phase) |
| ISA-95 (IEC 62264) | Level model and the Unified Namespace topic hierarchy |
| ANSI/ISA-TR88.00.02-2022 (PackML) | Bottling line state machine and PackTags; OEE is computed from PackTags |
| ISA-101 | High-performance HMI: grayscale backgrounds, color reserved for abnormal states, a display hierarchy |
| ISA-18.2 (IEC 62682) | Alarm philosophy, priorities, rationalization, and shelving |
| ISA/IEC 62443-3-2 / 3-3 | Zones and conduits, and per-zone security level targets |
| ISA-5.1 | Instrument tag naming |
| IEEE 1547-2018 | DER interoperability: the DER must support at least one of IEEE 2030.5, IEEE 1815 (DNP3), or SunSpec Modbus. This design uses DNP3 to the utility and Modbus locally |

### 5.3 Best practices encoded

- **CIP route verification.** Before CIP starts, swing-panel proximity
  switches must prove the route, and a cellar vessel must be empty and open to the room.
  A return-flow switch proves the circuit is complete. A product transfer withdraws the
  CIP permit of the cellar's circuits, which stops both CIP pumps. The other way round,
  a vessel with the CIP line on it takes no wort, no beer, and no hops: plc-cellar shuts
  its knockout inlet and its hop valve and does not permit the transfer pump
  ([§6.6](#66-cross-system-interactions)). Every wash has one verification record, with
  its times, temperature, conductivity, and flow, however often it was held
  ([§6.3](#63-areas-equipment-and-control-strategies)).
- **CO₂ life safety.** OSHA's permissible exposure limit (PEL) is 5,000 ppm
  as an 8-hour time-weighted average (TWA; 29 CFR 1910.1000 Table Z-1, which
  sets no STEL). The NIOSH short-term exposure limit (STEL) is 30,000 ppm
  (15 min), and the NIOSH IDLH is 40,000 ppm.
  The cellar alarm tiers are a design choice built on those limits:
  **5,000 / 15,000 / 30,000 ppm**, which start the purge fans, then alarm,
  then evacuate. Breweries report similar tiers; for example, one brewery
  in an MBAA forum discussion uses 5,000/15,000 ppm alerts. MBAA's CO₂
  safety guidance calls for detection, ventilation, and evacuation alarms,
  and here CO₂ detection is interlocked to ventilation.
  - **Confirmed against the codes (2026-11-09).** The 2021 IFC (§5307.3),
    which Colorado adopts unamended, asks for a supervisory alarm at 5,000 ppm
    and a room alarm at 30,000 ppm. The Denver Fire Department's policy
    *IFC 5307* sets exactly the three tiers used here, **5,000 ppm TWA
    (self-resetting), 15,000 ppm (latching), and 30,000 ppm (latching,
    evacuate)**, with detectors 12–24 in above the floor at every point of use
    and supply tank area and, at 30,000 ppm, **an automatic CO₂ supply shutoff
    valve that fails closed on loss of power or detection**. Denver's 2025 fire
    code has the same tiers and valve in its own §5307.3, and puts the detectors
    no more than 12 in above the floor. The design's tiers, sensor heights,
    detection areas, and shutoff valve follow both
    ([§6.7](#67-cellar-co2-life-safety-interlock)); the BAS tiers self-clear,
    so the latching is at the shutoff and in FUXA's acknowledged alarms. The
    rest of both codes and what the range does with each part are in
    [§18A.3](#18a3-life-safety-fire-and-equipment).
  - Fermenters, bright tanks, the mash tun, and the kettle are permit-required
    confined spaces under 29 CFR 1910.146 whenever a hazardous atmosphere (CO₂
    above the PEL, oxygen below 19.5 %) can exist in them. The PLCs lock out an
    entered vessel ([§6.8](#68-confined-space-entry-lockout)); the permit,
    attendant, and testing are procedures the range documents
    ([§18A.3](#18a3-life-safety-fire-and-equipment)).
- **Glycol.** About 35% propylene glycol is supplied at about 28 °F. Each
  tank has separate cone and side jacket zones.
- **Wastewater.** Caustic and acid CIP effluent is neutralized to a
  configured permit band (pH 6.0–9.0) before discharge.
  - **Checked against the rules (2026-11-09).** 40 CFR 403.5(b) and Metro
    Water Recovery's rules prohibit an industrial discharge below pH 5.0 and
    make a user discharging 25,000 gal/day of process wastewater a significant
    industrial user ([§18A.4](#18a4-environment)). At about 2,500 bbl/yr and
    the Brewers Association's 4–10 bbl of water per bbl of beer,
    CherryMountain discharges a few thousand gallons a day, so it is a
    permitted-by-designation or sector-program user rather than an SIU by
    volume. The 6.0–9.0 band is the brewery's own permit condition; it is the
    "typical pre-treated end-of-pipe" range the Brewers Association manual
    gives (pH 6–9, BOD 100–400 ppm, TSS 50–500 ppm;
    [§18A.8](#18a8-industry-practice)). The utilities federate keeps the
    discharge record such a permit asks for
    ([§9.6](#96-implementation-status-and-validation)).
- **Compliance data.** TTB requires daily records of operations,
  including production and removals (27 CFR 25.292), kept for 3 years
  (27 CFR 25.300). It also requires a Brewer's Report of Operations
  (27 CFR 25.297), reported in barrels. These rules, and Colorado's 8.0 cents
  per gallon excise with its three-year books, were checked on 2026-11-09 and
  are in [§18A.1](#18a1-alcohol-ttb-and-colorado).
  - CherryMountain's federal excise tax is about 2,500 bbl × $3.50/bbl
    (the reduced rate of 26 U.S.C. 5051(a)(2)) ≈ $8,750/yr. That is under the
    $50,000 threshold, so it files quarterly, on TTB F 5130.26 or a quarterly
    F 5130.9.
  - **Tax determination and fill.** Bottled beer is computed from the 25.158
    case table (a case of 24 × 12 fl oz is 0.07258 barrel) to five decimals,
    with the daily sum rounded to two (25.157). A keg found more than 2 % over
    its rated size is taxed on the actual quantity (25.156). Over any
    three-month period the barrel equivalent of the bottles filled may not
    vary more than 0.5 % from the labeled equivalent (25.142(d)). NIST
    Handbook 133 (2026), which the state weights-and-measures program applies
    at retail, allows an individual 12 fl oz package no more than 0.5 fl oz
    under its label (Appendix A, Table 2-6) and requires the lot average to
    meet the label. The packaging federate's fill-level model and TTB barrel
    figures follow these ([§9.6](#96-implementation-status-and-validation)).
  - The historian and packaging counts are therefore compliance-grade
    data, which raises the stakes for data integrity. The historian's raw
    buckets keep 30 days, an operational window; its `records` bucket keeps a
    daily copy of the series a TTB or excise audit draws on for three years
    ([§12.4](#124-historian-and-engineering-workstation)). FUXA's batch
    records, and its daily production report once that is built
    ([§12.2](#122-fuxa-two-instances)), remain the record of record.
- **Altitude-aware control.** Boil detection uses the local wort boiling
  point, not 212 °F. All pressure setpoints are stored as absolute pressure
  and shown as gauge pressure using the site ambient pressure
  ([§9.3](#93-models)).

### 5.4 Energy benchmarks (used to check the loads)

- **Electricity intensity.** The Brewers Association (BA) 2014–2018
  benchmarking report puts a 2,500 bbl/yr brewery in its 1,000–10,000
  bbl/yr class.
  - That class has an electricity median of 65 kWh/bbl (IQR 45–91, n=93)
    plus a natural gas median of 3.8 therm/bbl (IQR 2.7–6.2, n=96). The
    0–1,000 class median is 182 kWh/bbl.
  - BA breweries mostly heat with gas. An all-electric equivalent is
    therefore roughly 150–176 kWh/bbl. That range is indicative, because
    the medians come from different samples.
- **Refrigeration.** The shares in the literature stand for the plants they were
  taken from ([§21.1](#211-open-data)), so the table has them in kWh/bbl too:

  | Source | Plant | Refrigeration's share of the electricity | kWh/bbl |
  |---|---|---:|---:|
  | Idaho Power tip sheet (E Source, 2018) | U.S. breweries and wineries; brewing at 12 to 25 kWh/bbl in all | 37 % | 4 to 9 |
  | BA energy manual (E Source, EPA) | Average brewery of all sizes, 12 to 22 kWh/bbl in all | 35 % | 4 to 8 |
  | LBNL-50934 | The whole U.S. sector in 1994; a U.K. brewery with a kegging line | 32 %; 30 to 40 % | not given |
  | Peterson et al. 2022 | One microbrewery in California, almost 10,000 bbl/yr, 51 kWh/bbl in all | 66 % | 34 |

  - The first three are shares of an average brewery that uses 12 to 25 kWh/bbl, a
    fifth to two fifths of the median that the BA's own survey found for the class
    of this plant. "Smaller breweries have higher kWh/BBL numbers because their
    smaller volumes do not offset the base energy" (BA energy manual). What a share
    is depends on what else is in that base: in the microbrewery below it is cold
    stores, and its share is the highest of all.
  - The microbrewery is closest in size, and the only one with figures for single
    loads (from submeters, equipment ratings, and estimates). Of its 34 kWh/bbl, the
    glycol chiller takes 12.3, an ice bank and the cold liquor 1.2, and four cold
    stores for lager, packaged beer, and the taproom 20.3.
  - Older literature puts refrigeration as high as 44 %. The figure comes from
    Scheller et al., *MBAA Technical Quarterly* 45(3), 2008, which was read only
    through papers that cite it.
- **Other end uses.** The Idaho Power tip sheet gives process 25 %, lighting 10 %,
  compressed air 9 %, HVAC 9 %, and other 10 %.
- **Water ratio.** The BA 1,000–10,000 class median is 8.7 bbl of water
  per bbl of beer (IQR 6.2–12.1, n=89). Best-practice large breweries reach
  about 3.5–5.
- *What the range uses,* all-electric with steam from an electric boiler:
  about 303 MWh/yr and an average load of about 35 kW, computed from two
  simulated periods ([§7.2](#72-loads-notional-checked-against-54)) for the 83
  double-brew days and 2,490 bbl/yr of [§3.1](#31-site-and-capacity). That is
  122 kWh/bbl, below the peer-median equivalent. Most of the loads do not follow the
  brews, so more beer makes each barrel cheaper: with two double-brew days in every
  week (3,120 bbl/yr) it would be 102 kWh/bbl.

  | End use | kWh/bbl |
  |---|---:|
  | Lighting, plugs, office IT | 33.4 |
  | Electric boiler | 33.1 |
  | Air compressor | 18.7 |
  | **Refrigeration:** glycol chiller and pumps 8.8, cold room 4.4 | **13.2** |
  | Taproom RTU | 7.5 |
  | OT and network racks | 7.0 |
  | Bottling line and keg washer | 4.2 |
  | Mill, rake, and pumps; RO; fans | 4.4 |
  | **All** | **122** |

- *Refrigeration in the range* is 11 % of the electricity, and 15 % without the
  electric boiler, which is gas-fired at most benchmark breweries. For each barrel
  it is 13 kWh: more than at the average brewery of the literature, and about two
  fifths of the microbrewery's. The low share comes from what it is a share
  of: the boiler, the lighting of a taproom, and a compressor that runs unloaded day
  and night take 85 kWh/bbl. Of the 34 kWh/bbl of the microbrewery the range leaves
  out, for these reasons:
  - It has one small cold room for kegs, 4.4 kWh/bbl, and no cold store for bottles,
    lager, or the taproom's own coolers. The microbrewery's stores take 20.3.
  - The cold liquor tank is not chilled, and there is no ice bank: 1.2 kWh/bbl.
  - The fermentation runs 48 times faster than the plant's clock, and only the
    real-time heat reaches the glycol ([§9.4](#94-time-and-initial-state)). A batch of
    30 bbl gives off about 67 kWh of heat, so about 0.7 kWh/bbl of the chiller's
    electricity is missing. The tanks also stand full for about a day and not
    for two weeks. Correcting that would need a chiller load that no jacket takes.
- *The chiller's efficiency.* The maker's table for an air-cooled scroll chiller of
  this size (York YCAL0022EE, R-410A) has an EER of 9.5 at 95 °F and 13.5 at 75 °F,
  fans and controls included, with 40 °F water, and gains 0.12 and 0.16 for each °F
  of warmer water. Carried on to 28 °F that is 8.0 and 11.6. The maker's factors for
  30 % propylene glycol and for the altitude take 5 % off, which leaves a COP of 2.2
  and 3.2. The model has 2.2 and 3.1. The maker says that the ratings must not be
  extrapolated, so this is an estimate and not a rating.
- *The loads are not tuned to the benchmarks.* A physical parameter was changed only
  where a source or a calculation showed that it was wrong: the chiller's COP, the
  room that heats the glycol piping, the heat of the glycol pumps, and the heat of the
  cold room's fans.

### 5.5 Threat context

Production stoppages from cyberattacks are well documented in brewing:

- **Molson Coors (March 2021):** production and shipments disrupted.
- **Duvel Moortgat (March 2024):** ransomware halted bottling.
- **Asahi (September–October 2025):** ransomware halted most domestic
  production in Japan.

These motivate the blue-team layer, though no attacks are emulated in this
design.

The range itself adds one protocol-level exposure on purpose. The BACnet
broadcast management devices (BBMDs) that carry discovery across `fw-ot`
([§10.3](#103-conduit-matrix-default-deny-stateful-logged)) can forward
broadcasts between zones, and their broadcast distribution tables (BDTs) can
be rewritten over the network. [§14](#14-blue-team-monitoring) treats that as
an attack surface and a detection opportunity. The utility's DNP3 link is no such
exposure. It carries the utility's own four controls of the PV inverter and the
battery, and no command of the brewery ([§7.5](#75-utility-der-link)).

## 6. Process design

### 6.1 ISA-88 physical model

```mermaid
flowchart TB
  ENT["Enterprise: CherryMountain Brewing Co."] --> SITE["Site: Front Range brewery and taproom"]
  SITE --> RM["Area: Raw materials and brewhouse"]
  SITE --> CEL["Area: Cellar"]
  SITE --> PKG["Area: Packaging"]
  SITE --> UTL["Area: Utilities"]
  SITE --> FAC["Area: Facilities (BAS)"]
  SITE --> ELE["Area: Electrical"]
  RM --> BH["Process cell: Brewhouse<br/>units: MILL, HLT, CLT, MLT, KETTLE"]
  CEL --> FVS["Process cell: Fermentation<br/>units: FV-101..104"]
  CEL --> BBTS["Process cell: Conditioning<br/>units: BBT-201, BBT-202"]
  PKG --> BL["Line: Bottling (PackML)<br/>machines: RINSER, FILLER, CODER, LABELER, PACKER"]
  PKG --> KEG["Line: Kegging (PackML)<br/>machine: KEG washer/filler"]
  UTL --> U["Supporting equipment (outside batch control):<br/>GLYCOL, STEAM, AIR, CO2, RO, WWN, CIP"]
```

The ISA-88 batch model covers the brewhouse and cellar. Packaging lines
follow PackML (ISA-TR88.00.02), which calls machines "units/machines".
Utilities, Facilities, and Electrical are site areas outside batch control.
ISA-88 allows hierarchy levels to be omitted where they add nothing.

### 6.2 Process flow

```mermaid
flowchart TB
  SILO[Grain silo] --> MILL[Roller mill] --> MLT
  RO[RO water] --> CLT --> HLT
  HLT -- strike/sparge --> MLT -- runoff --> KETTLE[Kettle/whirlpool]
  KETTLE -- knockout --> HX[2-stage plate HX] --> O2[Inline O2] --> FV[FV-101..104]
  CLT -. stage 1 .-> HX
  GLY[Glycol loop] -. stage 2 + jackets .-> HX
  GLY -.-> FV
  GLY -.-> BBT
  FV -- transfer --> BBT[BBT-201/202]
  CO2[CO2 supply] -.-> BBT
  BBT --> BOT[Bottling line] --> WH[Warehouse/cold room]
  BBT --> KEGL[Keg filler] --> WH
  STEAM[Electric steam boiler] -.-> MLT
  STEAM -.-> KETTLE
  STEAM -.-> CIPSKID[CIP skid]
  CIPSKID -. CIP circuits .-> FV
  CIPSKID -.-> BBT
  CIPSKID -.-> MLT
  CIPSKID --> WWN[Wastewater neutralization] --> SEWER[Municipal sewer]
```

### 6.3 Areas, equipment, and control strategies

**Raw materials and brewhouse**

- PLC: `plc-brewhouse`. Remote I/O: `rio-brewhouse`.
- **Equipment:** grain silo with level; auger; roller mill (VFD); grist
  hydrator; HLT (level, temperature, steam valve); CLT (level, temperature);
  MLT (steam jacket, rake drive and height, false-bottom differential
  pressure, runoff flow); kettle/whirlpool (steam jacket, level,
  temperature, tangential inlet); wort pump (VFD); two-stage plate HX;
  inline O₂ (mass flow controller with DO probe); hop doser for whirlpool
  additions.
- **Control:**
  - HLT temperature control on steam (proportional as built; PID is
    [future work](FUTURE_WORK.md#control-and-safety),
    [§12.1](#121-openplc-v4-runtime-v3-fallback)).
  - Mash step-temperature control on jacket steam (proportional as built),
    with ramp/soak segments taken from the recipe.
  - Lauter (as built): the runoff valve stays at 60 %. The sparge valve opens
    to 60 % when the tun falls below 37.5 % and shuts at 39.5 %, which keeps
    about 400 L over the grain, and it stays shut once the kettle is at 73.5 %.
    The phase ends at 79.5 % in the kettle, the recipe's 2,050 L before the
    boil. The rake comes down and runs when the bed's differential pressure
    rises above 1.2 psi, until it is below 0.8 psi. A runoff controlled against
    that pressure and a sparge balanced to the runoff flow are
    [future work](FUTURE_WORK.md#control-and-safety).
  - Kettle: boil vigor held through steam valve position. Boil is detected
    when temperature plateaus within 0.5 °F of the computed local *wort*
    boiling point. That point is the water saturation temperature at the
    measured ambient pressure plus about 0.5 °F of elevation from dissolved
    extract. Hop addition prompts and the whirlpool doser run on boil time.
  - Knockout: the stage-2 glycol valve holds the wort at 64 °F, and O₂ flow is
    ratioed to wort flow. The valve's PI controller is steady with a reading that is
    up to 4 s old, and it waits while no wort runs. A self-acting valve throttles the
    water of stage 1 when the wort leaves it under 68 °F. Without it, the 45 °F city
    water of early spring would cool the wort below the setpoint, and nothing after
    stage 1 can warm it.
- **ISA-88 phases:** `MILL`, `HLT_HEAT`, `MASH_IN`, `MASH_STEP`, `VORLAUF`,
  `LAUTER`, `BOIL`, `WHIRLPOOL`, `KNOCKOUT`, `CIP_READY`.
- **Landing the mash.** A mash lands on its temperature only when it gets the
  recipe's strike liquor, all of it at the strike temperature. `MASH_IN`
  takes the liquor in liters as its parameter (1,310 L for the 503 kg grain
  bill) and fills the tun to the level the liquor and the grist come to
  (0.7 L/kg of grist, in the 3,000 L tun: 55.4 %). The HLT takes no cold liquor
  while it runs, and none during the sparge, which it would cool by some 30 °F:
  it fills between the two, to 70 % and not to 90 %. From the start of the lauter
  to the end of the knockout the valve stays shut, also after a restart of the
  PLC. Both leave the tank room for the warm water of the wort cooler. The strike temperature is Palmer's ([§9.3](#93-models)) plus
  1 K for what the pipe and the tun take, which the simulation takes from the
  liquor too. Both mashes of a double-brew day then land within 1 °F under the
  152 °F setpoint, the side the jacket can correct.

**Cellar**

- PLC: `plc-cellar`. Remote I/O: `rio-cellar`.
- **Equipment:** each FV has cone and side glycol zones (solenoid valves
  plus RTDs), a pressure transmitter, an automatic spunding valve, a
  sample-port density meter, and a CIP spray ball. Mechanical pressure
  relief and vacuum relief valves are not PLC-controlled; each pressure-relief
  valve (PSV) has a lift switch wired to rio-cellar (`CEL.PSV.ZSH01.PV` to
  `ZSH06.PV`, FV-101 to BBT-202, full and lite) that alarms High. FVs have
  no level transmitter: the batch engine knows the volume from knockout, and
  the fill is simulation truth only ([§9.5](#95-scenario-events-and-ground-truth)).
  Each BBT has a
  jacket zone, level, pressure, temperature, a carbonation stone with a CO₂
  flow controller, and a pressure regulator. Each fermenter has a knockout
  inlet valve with a limit switch, and a key switch that the crew turns when the
  vessel is cleaned (`CEL.KO`). Shared equipment: a dry-hop doser (CO₂-purged hop
  port) with a manifold of one valve per fermenter (`CEL.DHS`); a transfer pump
  whose starter has a permissive relay in series; a transfer panel with a
  proximity switch on each port (`CEL.ROUTE`); and a second contact on each
  cellar position of the utilities' CIP swing panel, energized while the CIP line
  is off the vessel (`CEL.VSL.ZSnn.CLEAR`). All of these are wired to rio-cellar,
  in full and lite.
- **Control:**
  - Per-zone temperature control with a ±0.5 °F deadband. Setpoint
    profiles come from the recipe: ferment, free-rise, diacetyl rest, crash.
  - plc-cellar runs that profile for each fermenter on it
    (`CEL.PROFILE.HSnn.AUTO`, on at the start; full and lite). The stage
    follows the density meter and is shown in `KSnn.STAGE`:

    | Stage | When | Both setpoints |
    |---|---|---|
    | 0 empty | The meter reads under 0.5 °P | 1 °F above the vessel, so the jackets stay shut and the next wort is not chilled |
    | 1 fermenting | Extract at or above 5 °P | `TC01.SP` (66 °F), reached from below: 1 °F ahead of the beer |
    | 2 diacetyl rest | Extract under 5 °P, for `KC01.SP` minutes (180, which is 144 h of fermentation on the range's 48x clock) | `TC02.SP` (70 °F), reached by free rise: 1 °F ahead of the beer |
    | 3 crash | After the rest, until the vessel is empty | From the beer's temperature down to `TC03.SP` (34 °F), a quarter of what is left to the glycol's 28 °F each hour |

    The setpoint is one the vessel can follow, so that the deviation alarm
    means a fault and not a stage. A fermenter has jackets and no heater, so
    on the way up the setpoint leads the beer and does not come back down with
    it (beer that cools in these stages has a leaking glycol valve); for the
    first 30 minutes of a fermentation it also follows the vessel down, to the
    temperature of the wort that is coming in. The crash follows the curve of
    a jacketed tank, a little slower than this one cools: from 70 °F it passes
    40 °F after five hours and reaches 34 °F after eight. Stepping the setpoints
    instead kept the high-priority deviation alarm up for hours in every stage,
    an empty vessel included.

    A reading ends a stage only once it has held for a minute, so a density
    meter that drops out for a few seconds does not empty a vessel or end a
    fermentation. Beer in stage 2 or 3 that reads 7 °P or more for a minute goes
    back to stage 1: a brew has gone in on top of it. The four recipe values are the operator's, within the setpoint limits.
    With `AUTO` clear, the fermenter's setpoints are the operator's again. Beer
    the program did not see being filled (after a start of the PLC, or of
    rio-cellar, whose density meter and side probe then both read 0) is taken as
    crashed when it is under 60 °F and as starting its rest otherwise, so a
    restart during a rest repeats it, and one early in a crash warms the beer
    for another rest. The ci program has no profile.
  - The spunding setpoint is 1 psig while the beer ferments and steps to
    12 psig once the extract falls below 5 °P, near terminal gravity. It goes
    back to 1 psig at 5.2 °P, so the meter's noise does not vent the head again
    and again. A meter that has not been read yet reads 0, so after a start
    every setpoint is 12 psig until the first poll: the valves stay shut and
    vent nothing. Setpoints are stored as absolute pressure (12 psig on site ≈
    24.1 psia) and displayed as gauge pressure. A setpoint of 0 (what a stopped
    runtime leaves in the register) also shuts the valve: the head is then the
    relief valve's to hold.
  - Vessels are rated 15 psig MAWP, and mechanical relief valves are set
    at 15 psig. A PSV pops at 15 psig, vents CO₂ into the cellar room at up to
    25 g/s, and reseats at 13.5 psig (10 % blowdown). It is the limit a
    written spunding setpoint cannot move: a setpoint above the MAWP ends in
    repeated lifts and rising room CO₂, not unbounded vessel pressure.
  - The dry-hop sequence purges with CO₂ for 3 minutes before dosing, into the
    fermenter that the operator selected (`CEL.DHS.XC01.SEL`): its manifold valve is
    the one that opens. The manual of a doser of this size asks for the 3 minutes (Ampco
    ROLEC DH90, up to 110 lb of pellets;
    [§21.4](#214-brewery-automation-case-studies-and-practice)). A dose is about
    60 lb. The purge's flow, 50 standard L/min, is an assumption: the manual gives
    none. Its 150 standard L fill about 195 L at the site's pressure, 2.2 times the
    volume of that doser (23 gal). A request is refused, and cleared, when no fermenter
    is selected, or when the selected one is in entry, has the CIP line on it, or holds
    no beer; `CEL.DHS.KS01.WHY` says which, in words on the Cellar view. The dose is 60 s
    of open dose valve, counted while it is open, so an entry in the middle holds the
    rest of it and does not start it over. The CO₂ inhibit holds the purge, not the dose,
    which uses no CO₂. Withdrawing the request ends the sequence. A finished dose clears
    the selection, so that a second request by mistake doses nothing.
  - Cold crash ramp rate is limited so the glycol plant isn't overloaded.
  - BBT carbonation targets volumes computed from temperature and absolute
    pressure ([§9.3](#93-models)). The head limit is 0.5 psi above the target's
    equilibrium pressure at the temperature
    setpoint (not the measured temperature, which swings with the glycol
    hysteresis), and never over 25.6 psia: 0.5 psi under the
    26.1 psia bbt-pressure-high alarm and about 1.5 psi under the PSV. Over the
    last 1.0 psi below the limit the stone's valve closes in proportion, so the
    head stands just under the limit and the stone passes what the beer absorbs.
    A stone that has closed at the limit opens again 0.1 psi under it, and one
    that has closed at the target when the beer is 0.05 vol short. A target
    that would need more is worked to the most that is reachable (2.62 vol at
    34 °F, 2.73 at 32 °F). AT01.SP keeps the operator's target, and the computed
    head setpoint (PT01.SP) shows what the program works to, so a target comes
    back when the tank is cold again. Normal carbonation
    therefore trips neither the alarm nor the PSV.
  - A transfer (the pump's run feedback) withdraws the CIP permit. The crew
    runs the pump in Hand at its starter, and the starter's permissive relay
    (`CEL.ROUTE.XY01.CMD`) stops it there too. plc-cellar closes the relay for a
    route from one vessel to another with nobody and no CIP line on either
    ([§6.6](#66-cross-system-interactions)). `CEL.ROUTE.KS01.WHY` says why it is
    open. A pump that runs for 5 s without it alarms High (`CEL.ROUTE.XA01`).
  - Knockout inlets: the batch engine, or the operator, selects a fermenter
    (`CEL.KO.XC01.SEL`), and its inlet opens while the vessel is ready for wort
    (`XSnn.READY`): cleaned, the CIP line off it, not in entry, and either empty or
    in stage 1 of its fermentation, for the second brew of the day. Once open, it
    shuts for an entry, the CIP line, or the cleaned key, or when the selection
    ends, and not when the density meter says something else: half a brew must not
    stay in the kettle for a failed meter. A fermenter has no level, so plc-cellar
    cannot tell a full one that ferments from a half-full one: the batch engine
    counts the brews, and an operator who selects by hand has to know (*empty and
    vented* is a lamp of its own on the Cellar view). A selected
    inlet that is not open for 30 s alarms Medium (`CEL.KO.XA01`), and `KS01.WHY`
    says what keeps it shut.
  - **Empty** (`CEL.VSL.XSnn.EMPTY`) is one rule for both kinds of vessel. For a
    minute, the instrument that sees the liquid reads none (a fermenter's density
    meter under 0.5 °P, a bright tank's level at 0.5 % or less), and the head is
    open to the room (12.7 psia or less). Neither alone is enough. A fermenter has no
    level transmitter, and a density meter that fails at 0 looks like an empty
    vessel; but beer has CO₂ over it: at least 1 psig in a fermenter, and
    about 12 psig in a bright tank, to its last barrel. The exception is new wort.
    The head of a fermenter stays near the room's pressure until the yeast works,
    about an hour and a half from the first wort in the model, and for that time only
    the density meter says that the vessel is not empty. A tank at 5 %, where
    plc-cellar shuts its outlet, still holds about 45 gallons of beer. And a head that
    is still full of CO₂ is a reason to refuse a wash by itself: caustic absorbs the
    gas, and a closed tank collapses. Every input reads 0 until the first poll and
    after a restart of the RIO, so a head of 5 psia or less (no vessel has one)
    counts as no reading and not as empty.
  - Each vessel has a CIP permit of its own (`CEL.ENTRY.XS11..XS16.CIP_OK`): it
    is empty, not in entry, and, for a fermenter, its knockout inlet is shut.
  - Confined-space entry lockout per vessel ([§6.8](#68-confined-space-entry-lockout)).

**Packaging**

- PLC: `plc-packaging`. Remote I/O: `rio-packaging`.
- **Equipment:** depalletizer (sweep), rinser, monoblock filler/crowner
  (CO₂ pre-evacuation, fill height), date coder, labeler, fill-level
  inspection with reject, case packer, keg washer/filler, and conveyors with
  accumulation and jam photo-eyes.
- **Control:**
  - A PackML state machine for the line and for each machine. States:
    Stopped, Resetting, Idle, Starting, Execute, Completing, Complete,
    Holding, Held, Unholding, Suspending, Suspended, Unsuspending, Stopping,
    Aborting, Aborted, Clearing.
  - PackML modes: Production, Maintenance, and Manual (PackTag
    `UnitModeCurrent`). Time spent in each state, per mode, feeds the OEE
    calculation.
  - The machines run at one speed setpoint, and the line starves or blocks
    correctly: a machine without bottles before it or room after it suspends.
    A line speed that follows the accumulation eyes is
    [future work](FUTURE_WORK.md#control-and-safety).
  - Photo-eyes: conveyor 1 brings glass to the rinser, 2 runs from the filler
    past the date coder to the labeler, 3 from the labeler to the packer, and
    4 takes the cases away. A conveyor's accumulation eye makes when a buffer
    on it is over 80 % full, and its jam eye while a machine it feeds is
    jammed; `plc-packaging` stops the conveyor on the jam eye. The model has no
    queue of glass or of cases, so the accumulation eyes of 1 and 4 stay
    clear, and the jam eye of 4 does too.
  - PackTags: `ProdProcessedCount`, `ProdDefectiveCount`, state, current
    speed, and stop reason.
  - The line's counts and its OEE are the shift's. A machine's own counters
    are 16 bits and never restart, so `plc-packaging` adds up what each has
    counted since the last scan and starts again when the line starts after
    four hours stopped. A counter that starts again at 0 is a new base and not
    production, and nothing is counted while a restarted remote I/O reads 0. As
    built, the shift OEE is performance times quality (filler speed over its
    setpoint, times good bottles over processed).
  - A shift has an order, 4,800 bottles and 27 kegs ([§3.1](#31-site-and-capacity);
    sim settings `bottles_per_shift` and `kegs_per_shift`). The crew starts the
    line once there is beer on line. It loads no more glass and no more kegs than
    the order, so the keg machine suspends (starved) when its kegs are full, and
    after the last bottle the crew stops the line. With the jams of the model that
    was between 08:45 and 09:15 in the offline runs.
    When beer runs out in between, the line waits for the next tank until the shift
    ends. A line that somebody starts after that has material for as long as there
    is beer.
  - The filler is interlocked to BBT pressure and product supply. The keg
    filler has no valve or switch of its own on the PLC: like the filler, it
    holds in the simulation without beer or CO₂.
  - The keg washer's water is held at 165 to 175 °F by its 12 kW heater while
    the washer is in use, and the heater is off while it is stopped. It takes
    about half an hour of the shift to get there.

**Utilities**

- PLC: `plc-utilities`. Remote I/O: `rio-utilities`, plus the
  `glycol-chiller` OEM controller.
- **Equipment:**
  - Glycol: a 15-ton (about 53 kW thermal) chiller with two compressor
    stages and its own controller; a glycol reservoir; supply pumps.
  - Steam: a 200 kW electric steam boiler, specified as an ASME Section IV
    low-pressure steam boiler (15 psig MAWP, safety valve set at 15 psig;
    7 CCR 1101-5), operated at 12 psig, with a low-water cutoff.
  - Compressed air: a 15 hp air compressor (about 12 kW electrical input)
    with a dryer.
  - CO₂: a bulk CO₂ tank with a vaporizer and a fail-closed main supply
    valve whose solenoid is wired through the gas-detection shutoff relay
    ([§6.7](#67-cellar-co2-life-safety-interlock)).
  - Water: an RO skid (permeate flow, conductivity) and a carbon filter. The
    skid makes 10 gal/min into a 1,000 gal permeate tank with a level
    transmitter (`UTL.PWT.LT01.PV`), and the cold liquor tank fills from it at up
    to 30 gal/min.
  - Wastewater neutralization: a tank with pH, caustic and acid dosing
    pumps, and a discharge valve that fails closed.
  - CIP skid: a caustic tank held hot by steam, water and acid/sanitizer
    tanks at room temperature; supply and return pumps (on MCC-1);
    conductivity and temperature; a return flow switch; swing-panel
    proximity switches, those of the cellar's vessels with a second contact for
    plc-cellar. Seven circuits: brewhouse, FV-101…104, BBT-201/202.
- **Control:**
  - Chiller staging on glycol supply temperature (setpoint 28 °F).
  - Glycol pump pressure control.
  - Boiler enable and pressure supervision. The low-water cutoff is a
    simulated hardwired trip.
  - CO₂ low-pressure alarm, and the latched CO₂ supply shutoff at 30,000 ppm
    in any area or on loss of detection, reset by the operator
    ([§6.7](#67-cellar-co2-life-safety-interlock)).
  - The chiller's refrigerant detector (R-410A, 45 lb charge; High alarm at the
    1,000 ppm exposure limit) and, in ground truth, its charge record
    ([§18A.3](#18a3-life-safety-fire-and-equipment)).
  - Wastewater: caustic is dosed below pH 6.5 until 7.0, and acid above 8.5
    until 8.0. The discharge valve opens when the tank is above 25 % and
    empties it to 15 %. It is permitted only while pH is within 6.0–9.0: outside
    it shuts, and it stays shut until the tank is above 25 % again.
  - CIP sequence: pre-rinse → caustic (about 175 °F / 80 °C, 1.5–2%) →
    rinse → acid → rinse → sanitize (PAA, ambient). As built, every wash has
    all six steps, the acid one too, and each takes 5 minutes (compressed for
    the range). The route must be verified first. The wash keeps the circuit
    it was started on: the selector is written back until the wash ends.
  - A wash is held with its pumps off, and alarms (`UTL.CIP.XA01.PV`), when
    the return flow is not proven within 30 s of the pumps starting, when the
    swing panel leaves the circuit, or when the vessel is no longer empty and
    open to the room or is locked out for entry (or plc-cellar, which says so,
    cannot be read). It
    stays held until the operator commands Hold and Resume, or Abort. A cellar
    transfer only pauses it. Either way the step then starts over.
  - One wash is one verification record, from its Start until it is done or
    aborted: a lamp on the skid (`UTL.CIP.YL01`) is on for as long, in a hold
    too, and tells the people in the cellar and the simulation the same. The
    record adds the times of flow and of contact up over the holds and pauses. A
    second counts as contact only when the return flow is proven, the return has at
    least 40 mS/cm of caustic (about 0.75 % NaOH, half of the tank's strength), and
    the supply is at 160 °F or more; for the acid and the sanitizer, 10 mS/cm. No
    second of a pause counts: the spray stands, and the walls drain and cool. The
    wash is verified with 2.5 minutes of caustic contact, then the acid, a rinse
    under 5 mS/cm, and 2 minutes of contact with the sanitizer. These stand for 10
    and 8 minutes, compressed four times like the steps; a whole wash has 3.1 minutes
    of each. A wash whose pumps have stood for an hour is closed there and then, as not
    verified: what was left on the walls has dried, and a late Resume does not make it
    good.
  - The CIP temperature alarm is enabled only in the caustic step, the one
    that is heated: a healthy step is within 5 °F of the setpoint in about
    160 s, and the alarm comes after 4 minutes.
  - A peer interlock with `plc-cellar` uses Modbus reads
    ([§6.6](#66-cross-system-interactions)).

**Electrical**

- PLC: `plc-power`. Devices: `relay-main`, `pv-inverter`, `bess-pcs`,
  `gen-ats`, and `rtu-der`.
- See [§7](#7-electrical-distribution-and-energy).

**Facilities**

- Front end: `bas-fuxa`. Devices: `bas-rtu-taproom`, `bas-coldroom`, and
  `bas-vent`.
- See [§8](#8-building-automation).

### 6.4 Tag naming and I/O summary

Tags follow ISA-5.1 inside the ISA-88 hierarchy:
`<AREA>.<UNIT>.<LOOP><FUNC><NN>.<ATTR>`. Examples:

- `CEL.FV101.TT01.PV`: FV-101 side temperature, process value
- `CEL.FV101.TV01.CMD`: side glycol valve command
- `BH.KTL.TT01.PV`, `UTL.GLY.PT01.PV`, `PKG.LINE.PACKML.STATE`

Equipment IDs such as FV-101 (fermenter) are the brewery's own names. In
ISA-5.1, the letters "FV" would mean a flow valve. To avoid ambiguity, an
instrument tag always sits inside the equipment path (`CEL.FV101.TT01`),
and a bare `FV-101` is never used as an instrument tag.

| Area | AI | AO | DI | DO | Owner |
|---|---:|---:|---:|---:|---|
| Brewhouse | 22 | 11 | 6 | 10 | plc-brewhouse / rio-brewhouse |
| Cellar | 28 | 6 | 35 | 24 | plc-cellar / rio-cellar |
| Packaging | 38 | 17 | 16 | 6 | plc-packaging / rio-packaging |
| Utilities | 22 | 4 | 20 | 14 | plc-utilities / rio-utilities, glycol-chiller |
| Electrical | 18 | 4 | 12 | 8 | plc-power / power devices |
| Facilities (BACnet objects) | 14 | 6 | 9 | 11 | bas-fuxa / BAS devices |

The counts are the full variant's field points (`source: io` in
`topology/plant/generated/full/tags.json`: analog and binary, read and read-write),
361 in all. The plant tag database (`plant.yaml`,
[§12.6](#126-plant-tag-database)) is authoritative.

### 6.5 Alarm philosophy (ISA-18.2)

- **Priorities.** Critical (reserved for life safety), High, Medium, and
  Low. The target distribution across High/Medium/Low is about 5/15/80%.
- **Rate.** The target alarm rate follows the EEMUA 191 / IEC 62682
  benchmark: no more than about one alarm per 10 minutes per operator
  (about 144 a day) in steady state.
- **Rationalization.** Each alarm has a cause, consequence, operator
  action, and time to respond. These are recorded in `plant.yaml` and
  generated into the FUXA alarm definitions.
- **Current state.** The full variant has 106 rationalized alarms
  (`alarms.json`): 16 Critical, 36 High, 31 Medium, and 23 Low. The Critical ones are all life safety: CO₂
  at 30,000 ppm (four cellar sensors and the three other areas), the BESS
  off-gas detector, and the eight confined-space entry violations. That is not yet the 5/15/80 target, because only
  the important alarms are rationalized so far ([future work](FUTURE_WORK.md#control-and-safety)).
- **Examples:**
  - CO₂ ≥ 30,000 ppm: Critical; ≥ 15,000 ppm: High; tier 1 (≥ 5,000 ppm, the
    OSHA PEL, purge fans running) for a minute: Low, so the operator knows the
    cellar is above the PEL before it is an emergency.
  - FV temperature more than 2 °F from setpoint for 15 minutes: High. A bright
    tank has 30 minutes (Medium), which do not run while it fills or cools (see
    *Warm beer in a cold tank* below).
  - A vessel's relief valve lifted (its lift switch): High, at once.
  - The transfer pump runs without its permissive: High. A pump that stops when
    plc-cellar takes the permissive away is the interlock at work, and no alarm.
  - The knockout has nowhere to go: Medium, twice. `CEL.KO.XA01` says that the
    selected inlet is not open, and why; `BH.WORT.XA01`, that the knockout pump
    runs and no wort moves. Hot wort can wait in the kettle for some minutes.
  - Glycol supply above 34 °F: High. The reservoir stays cold when its pumps
    stop, so a supply pressure below 10 psig for a minute is High too.
  - Site import above the demand target that the operator set
    (`PWR.DMD.JY01.SP`) for 5 minutes: Medium. A target that is not the design
    value: Low, at once, so nobody can silence the first alarm unseen with a
    higher target ([§7.3](#73-power-control-plc-power)).
  - Wastewater discharge inhibited: Medium.
  - Bottling line held more than 10 minutes: Low.
- **An ordinary day.** A brew day of the full plant without an event, with the
  compiled PLC programs in control (offline, 04:30 to 20:00 of a weekday), raised
  these alarms and no other:
  - Carbonation inhibited (`CEL.SYS.XS01`, Medium) for the first minute: the CO₂
    relay releases 60 s after the first healthy report of a start
    ([§6.7](#67-cellar-co2-life-safety-interlock)).
  - A machine jammed (`YA01`, Low), 10 times in the three hours that the line ran,
    for 10 seconds to 8 minutes: the random jams of the model ([§9.3](#93-models)).

  The line also stood for a few minutes because BBT-202 had run empty. That is
  the status *waiting for beer* (`PKG.BEER.XS01.WAITING`) and no alarm. It lasts
  minutes while the cellar crew sets up the transfer from BBT-201, and hours when the
  beer there is not carbonated yet
  ([§9.6](#96-implementation-status-and-validation)).
- **An outage.** The boiler and the compressor have no 480 V supply. The low steam
  alarm (Medium) comes up about 5 minutes into it, and the low air alarm (Medium)
  after 2.5 to 5.5 minutes, because the header starts anywhere between 100 and 120
  psig. They clear about 4 minutes after the utility is back (plc-power sheds the
  boiler's feeder and recloses it first). They follow from the outage, and their
  texts say so. A brew goes on by itself: the mill counts grist only while it
  turns, and a rest or a boil counts only at its temperature. A kettle stays
  within 0.5 °F of its boil for about 14 minutes without steam, so a ten-minute
  outage in the boil costs evaporation (15.6 instead of 16.0 °P) and no time. An
  outage and its load shed stretch the batch engine's time limits by as long as
  they last ([§12.2](#122-fuxa-two-instances)).
- **Deadband and off-delay.** Every alarm carries a deadband (hysteresis in
  engineering units; plant.yaml `deadband`, default 1 % of the tag's range span
  and at most a quarter of a deviation limit) and an off-delay (`off_delay`,
  default 0). plantgen writes both to `alarms.json` (`deadband`,
  `off_delay_s`), and `plc/common/plcbuild.py` generates each PLC's alarm logic
  from that file (the `CmAlarm` block: set past the limit, clear back inside by
  the deadband, on-delay, off-delay, suppression), so the PLCs and FUXA's alarm
  list cannot drift. The ci slice's hand-written plc-cellar program has
  on-delays only.
- **Warm beer in a cold tank.** A racking fills a bright tank with beer of up to
  40 °F, and its jacket takes an hour and a half to bring a full tank near its 34 °F: a
  deviation, and no fault. The alarm's delay therefore depends on the cause
  (plant.yaml `approach` and `fill`, the `CmApproach` block of plcbuild.py). It
  starts over while the level goes up, and each time the beer has come another
  0.5 °F nearer to its setpoint. A tank that cools slower than 1 °F an hour, holds
  its temperature, or warms makes no such step, and alarms 30 minutes after the last
  one. A full tank at 36 °F loses 2.4 °F an hour, and 1.7 with glycol 2.5 °F too
  warm. The cellar model with the compiled plc-cellar gives these times:

  | Case | The alarm comes |
  |---|---|
  | Racking of 40 °F beer into BBT-201, glycol at 28.0, 29.5, and 30.5 °F | Not at all (88, 104, and 119 min over the limit) |
  | The jacket valve sticks shut 5, 20, or 40 min into the cool-down | 25, 30, and 21 min after the fault |
  | The glycol pumps stop 5, 20, or 40 min into the cool-down | 25, 30, and 21 min after they stop |
  | The jacket valve sticks shut on a cold tank | 30 min after the reading has passed 36 °F. It takes a full tank about 15 h to warm that far |
  | The glycol pumps stop for 3 h with a cold tank | Not from the tank, which warms by 0.5 °F. The glycol's own pressure alarm comes after a minute |

  When the jacket works again, the alarm stays until the beer is within 1.5 °F of its
  setpoint.
- **A limit that follows a setpoint.** A high alarm of a PLC can have a `setpoint` in
  plant.yaml; its limit is then that tag, plus `limit`. Only the demand alarm has one.
  The `CmFollowAlarm` block keeps a change of the setpoint from resetting the alarm: a
  lower setpoint counts at once, a higher one for the way back only when no lower one was
  set for the on-delay. Until then a short excess over the higher one does not bring the
  alarm. It never comes on while the value is within the setpoint of that moment.
- **Alarms FUXA evaluates.** The 18 alarms on values of the building controllers
  have no PLC to raise them, so FUXA compares the value itself (`evaluator:
  fuxa`). It applies the limit and the on-delay and no deadband or off-delay,
  because its alarms have neither: near the limit such an alarm clears and comes
  back. 16 of the 18 have a deadband on record that is not applied: the
  seven CO₂ sensors' High and Critical alarms and the two room-temperature
  alarms (a test holds this list). FUXA's *tags* can have a deadband. It is not
  used, because it makes the displayed value move in steps and can hold back the
  alarm itself: with the 500 ppm on record, a reading that goes from 29,600 to
  30,050 would not raise the Critical alarm. The CO₂ tiers do not depend on this:
  bas-vent computes them with a 10 % deadband
  ([§6.7](#67-cellar-co2-life-safety-interlock)).
- **The batch engine's alarms.** Its five alarms (`BATCH.ALM_*`) are defined in
  `topology/fuxa/build_project.py` with the script that raises them, not in
  `plant.yaml`, and are not in the counts above. Three are High (a phase timed
  out or stood without power for too long, the PLC did not answer, the script
  fails), one Medium (wort waits for a fermenter), and one Low (a start is refused).
- **Shelving and suppression.** Shelving is allowed. State-based
  suppression applies; for example, packaging alarms are suppressed while
  the line is Stopped (the alarm's `suppress` bit is 0). The low bowl and the
  held line are also suppressed while the line waits for beer from an empty
  BBT-202 (`PKG.BEER.XS01.WAITING`), which is a normal part of the week and has a
  status of its own on the Packaging graphic. They still alarm when BBT-202 has
  beer that does not reach the filler, and when the tank's level switch is not
  read.

### 6.6 Cross-system interactions

These couplings make the range behave like a plant rather than a set of
isolated demos.

| # | From → to | Mechanism | Observable effect |
|---|---|---|---|
| 1 | Brewhouse → cellar | ISA-88 unit-to-unit transfer at knockout. The FUXA batch engine reserves a fermenter that plc-cellar reports ready for wort, selects its inlet there, and starts the knockout when the inlet is open (row 15). The simulated wort goes through the inlet that is open ([§9.4](#94-time-and-initial-state)) | Batch waits if no FV is ready |
| 2 | Brewhouse ↔ utilities | Steam demand (mash, boil); glycol load spike at knockout (HX stage 2); the CLT's draw on the RO permeate tank. Back: the CLT gets no more water than that tank and the skid can give | Boiler kW swings; chiller stages up; the RO skid runs after a CLT fill. With the skid out, the permeate tank runs empty and the CLT stops filling |
| 3 | Cellar ↔ utilities | Glycol demand from the jackets of the fermenters and bright tanks; CO₂ draw for purge and carbonation; CIP requests. Back: the glycol supply's temperature and pressure set the jackets' cooling, and the CO₂ supply pressure drives the stones | Glycol supply temperature rises during a crash; a stopped glycol pump lets the beer warm; a closed CO₂ supply ends carbonation |
| 4 | Utilities ↔ cellar | plc-utilities reads the CIP-permit and transfer status from plc-cellar over peer Modbus (east–west L1 traffic). The other way, a second contact on each cellar position of the CIP swing panel is wired to rio-cellar | CIP blocked during a transfer, and into a vessel that is not empty and vented, or is in entry. Wort, beer, and hops blocked from a vessel with the CIP line on it (rows 14 and 15) |
| 5 | Cellar → building | Fermentation CO₂ vented by spunding and blow-off, and by the vessels' relief valves, into the cellar room (CO₂ mass balance) | bas-vent purge fans start; alarms at 15,000 ppm |
| 6 | BAS → cellar (life safety) and BAS → SCADA (display) | The bas-vent gas-detection relay is hardwired into rio-cellar (`CEL.SYS.XS01.CO2_OK`); `plc-cellar` inhibits carbonation while it is open. scada-fuxa only reads the CO₂ objects from bas-vent over BACnet, discovering it through the BBMDs ([§10.4](#104-protocol-map)) | Carbonation inhibited at ≥15,000 ppm or on loss of detection; the process HMI shows the state. See [§6.7](#67-cellar-co2-life-safety-interlock) |
| 6a | BAS → utilities (life safety) | bas-vent's second gas-detection relay, the CO₂ supply shutoff relay, is hardwired into rio-utilities (`UTL.CO2.XS01.CO2_OK`) and in series with the bulk CO₂ valve's solenoid; plc-utilities latches `UTL.CO2.XS02.SHUTOFF` | The bulk CO₂ supply closes at 30,000 ppm in any area or on loss of detection, and a leak on the supply piping stops. See [§6.7](#67-cellar-co2-life-safety-interlock) |
| 7 | BBT → packaging | Product supply and BBT pressure gate the filler and the keg filler. BBT-202's low-level switch is wired to rio-packaging (`PKG.BEER.LSL01.PV`), so plc-packaging reads no other PLC for it | Both hold on low BBT pressure. With BBT-202 empty the line shows that it waits for beer, and does not alarm |
| 8 | Building ↔ process | Ambient and room temperatures change jacket heat gain and chiller COP; brewhouse heat and vapor load the makeup-air unit | Summer afternoons stress the glycol plant |
| 9 | Process + building → power | Every motor, heater, and compressor publishes kW to the power model | Feeder loading, demand peaks |
| 10 | Power → process + building | De-energized buses stop equipment. The ATS feeds the emergency panel EP-1 (glycol, cold room, CO₂/vent, network) from the genset | Outage: brewhouse stops, cellar protected. The CO₂ supply valve is closed for the seconds until the genset carries EP-1 ([§6.7](#67-cellar-co2-life-safety-interlock)) |
| 11 | Utility ↔ power | DERMS reads PV and BESS over DNP3 and sends curtailment and dispatch; the tariff drives peak shaving | Curtailment visible at the inverter |
| 12 | Weather → building, PV, utilities | Weather federate (Denver TMY3) | Diurnal PV, HVAC, and chiller cycles |
| 13 | CIP and brewhouse drains → wastewater | Effluent volume and pH into the neutralization tank | Dosing pumps run; discharge inhibited when pH is out of band |
| 14 | CIP panel and entry permits → transfer pump | The transfer permissive. The proximity switches of the transfer panel tell plc-cellar the route, and it closes a relay in series with the pump's starter for a complete route with no vessel in entry or with the CIP line on it (`CEL.ROUTE`) | The pump does not run, in Hand either; the cellar crew takes the hoses off after 10 minutes and comes back later. A pump that runs all the same alarms High, and Critical too if a vessel on the route is in entry |
| 15 | Cellar → brewhouse | The knockout inlets. plc-cellar opens the one of the selected fermenter while that vessel is cleaned, out of entry, off the CIP line, and empty or in its first day (`CEL.KO`) | With every inlet shut the pump moves nothing: the wort stays in the kettle, and three alarms say so and why (`CEL.KO.XA01`, `BH.WORT.XA01`, and the batch engine's) |

**Where plc-cellar gets the CIP state.** Rows 14 and 15 need to know which cellar
vessel the CIP skid is on. The swing panel has the answer: a vessel can only get
caustic through the panel's bend, and each position has a proximity switch. A second
contact of that switch is wired to rio-cellar, energized while the line is *off* the
vessel, so that a broken wire, a dead switch, or a RIO that was not read yet counts as
a line that is on. The alternatives were weighed:

| Alternative | Why not |
|---|---|
| plc-cellar reads a CIP-active bit of each vessel from plc-utilities (a peer read, as the other way round) | A new flow, plc-cellar to plc-utilities on TCP 502, for the conduit matrix, `netcheck`, and what the SOC knows as normal. Two PLCs that each wait for the other's bit can both start in the same second: a poll is up to a second old. And the interlock is lost, or the brewery stands, whenever plc-utilities is stopped |
| plc-utilities writes the bits into plc-cellar | The same flow turned round, and a write into another PLC's memory, which no host does today |
| Outputs of rio-utilities, wired to rio-cellar | It works, but it says what plc-utilities intends, and not where the line is. A hose that is still on the vessel after an aborted wash would not show |

No packet is added by the choice, and the interlock works with plc-utilities stopped.
Its price: a line that is left on a vessel after its wash keeps that vessel out of use
until somebody swings the panel away (the `cip-panel` event with `none`). The Cellar
view and the reason codes say so.

**When something is missing.** Each of the two interlocks fails toward "shut":

| Case | Transfer | Knockout |
|---|---|---|
| rio-cellar not read yet, or restarted | The panel's switches read 0: no route, no permissive | Every inlet reads as with the CIP line on: shut. The wort waits |
| rio-cellar unreachable | plc-cellar keeps the last inputs, and its commands do not arrive: the relay and the inlets stay as they are. The RIO heartbeat of [future work](FUTURE_WORK.md#control-and-safety) would close this | The same |
| plc-cellar stopped, or a program upload | The runtime writes 0: the relay opens and a transfer stops where it is. The crew waits at the pump | The inlets shut in the middle of the knockout, the wort waits in the kettle, and `BH.WORT.XA01` comes after a minute |
| plc-cellar restarted | The relay closes again within a second, for a route that is still good | The selection is not retained, so no inlet opens by itself. The batch engine writes it again every second while its knockout runs, and the wort goes on |
| plc-cellar silent for 300 s | The simulation's built-in operator takes the cellar over ([§9.6](#96-implementation-status-and-validation)) and permits by the same rule, without the entry permits, which only a PLC has | It opens the inlet of the fermenter that is being filled, or of the first one that is clean and empty, so a knockout that was under way goes on. One that had not started waits at the batch engine, which has no fermenter that is ready while plc-cellar does not answer: its alarm comes after 10 minutes, and the knockout starts once plc-cellar is back |
| plc-brewhouse restarted | No effect | The phase is lost and the batch is held, with its alarm. Restart runs the knockout again, and it goes on in the fermenter that has the first part |
| MCC-1 without power | The pump stops and runs again when the power is back | The same, and `BH.WORT.XA01` comes after a minute |
| plc-utilities stopped or its RIO dead | No effect: the contact is the cellar's own | No effect |
| scada-fuxa down | No effect | The inlet stays as it was selected, and the knockout goes on. The next one waits for FUXA, as the whole batch does |

### 6.7 Cellar CO2 life-safety interlock

**One mechanism: a hardwired relay into plc-cellar.** The cellar CO₂ protection
uses the BAS controller's own logic and a hardwired contact, and no supervisory
host is in the path:

1. **Detection and ventilation (bas-vent, local).** The four low-mounted
   sensors feed bas-vent's controller logic, which acts on the highest of the
   four. At 5,000 ppm it starts both purge fans itself
   ([§8.1](#81-spaces-equipment-and-bacnet-devices)); the alarm tiers are
   5,000 / 15,000 / 30,000 ppm ([§5.3](#53-best-practices-encoded)).
2. **Carbonation inhibit (hardwired relay, plc-cellar logic).** bas-vent's
   gas-detection relay output is wired to a rio-cellar discrete input,
   `CEL.SYS.XS01.CO2_OK`. The relay is **de-energize to trip**: it is closed
   (TRUE) only while the sensed CO₂ is below tier 2 (15,000 ppm) and the
   detection panel works and has power (EP-1 or its battery). `plc-cellar` sets
   `CEL.SYS.XS01.CO2_INHIBIT` whenever the contact is open and then forces both
   BBT carbonation valves (`FCV01.OUT`) to 0 and the hop-port CO₂ purge valve
   closed, holding a dry-hop sequence (operator request `CEL.DH.XC01.CMD`: a
   3 min CO₂ purge at 50 L/min, then a 60 s dose) in its purge step. The inhibit clears
   only after the contact has been closed again for a release delay (60 s), so
   a tier that chatters does not cycle the carbonation stones.
   **Startup:** the contact reads open until the building federate first
   reports it (the cellar federate's input default is 0), so carbonation starts
   inhibited and is released 60 s after the first healthy report, as an
   unpowered panel would behave.
3. **Supervision (FUXA, display only).** scada-fuxa reads the CO₂ objects and
   tiers from bas-vent over BACnet (through the BBMDs) and reads
   `CO2_INHIBIT` from plc-cellar over Modbus. It alarms and displays; it never
   writes either, so the BACnet writer rules (Suricata sids 9000113/9000114,
   Zeek `BACnet_Write_Unexpected`) list only bas-fuxa and the EWS.

**Fail-safe behavior.**

| Failure | Effect on the interlock |
|---|---|
| BBMD (ot-svc or bas-bbmd), the BBMD conduits, or `fw-ot` | None. The relay path is hardwired; scada-fuxa loses its CO₂ display, and its BACnet tags go stale (FUXA keeps the last value, [§8.1](#81-spaces-equipment-and-bacnet-devices)) |
| scada-fuxa or bas-fuxa down | None. Only the display and the BAS alarms are lost |
| BACnet on bas-vent (the ot-sim BACnet module) down | None. Ventilation and the relay are the controller's local logic |
| EP-1 dead, for up to 24 h (a transfer to the genset takes about 10 s) | The detection panel runs on its battery: the readings, the tiers, the horns, and both relays go on, and the panel's trouble signal is on. The solenoid of the bulk CO₂ valve has no power, so the valve closes, and it opens again with EP-1. Nothing latches. The purge fans are on EP-1 too and do not run |
| EP-1 dead until the panel's battery is empty | Both relays drop (de-energize to trip): carbonation is inhibited and the CO₂ supply shuts off and latches. The readings stay at their last value, and no tier or horn is on. The purge fans are commanded on and run when EP-1 is back |
| The panel's battery dead (`gas-detection` event, `battery-fail`) | None while EP-1 is live: only the trouble signal is on. With the next loss of EP-1, the 10 s until the genset carries it included, both relays drop: carbonation is inhibited until 60 s after EP-1 is back, and the CO₂ supply shuts off and latches until the operator resets it. When the genset runs out of fuel they drop again. A new battery starts empty, so it carries the panel only after EP-1 has charged it |
| CO₂ at or above 15,000 ppm | The relay drops: carbonation and hop-port purges are inhibited until the sensed value falls 10 % below the tier and the release delay passes |
| rio-cellar or the FIELD-CEL link down | `plc-cellar`'s Modbus master keeps the last input values, so the inhibit holds its last state. A RIO heartbeat would let the PLC fail safe here too; it is [future work](FUTURE_WORK.md#control-and-safety) ([§19](#19-risks-and-open-questions)) |
| plc-cellar stopped | The runtime writes 0 to every output, once, as it stops (checked with the pinned runtime outside a VM, [§12.1](#121-openplc-v4-runtime-v3-fallback)), so the stones close and the hop port's purge ends. The other outputs are safe at 0 too: the glycol valves, the knockout inlets, and the tank outlets close, the transfer pump loses its permissive, and the spunding valves shut, so a tank that ferments vents through its relief valve. A program upload does the same for the minutes that the compile takes. Without a PLC the cellar autopilot takes over after 300 s and honors the relay itself ([§9.6](#96-implementation-status-and-validation)) |
| CO₂ at or above 30,000 ppm in any area (cellar, bulk tank, filler, cold room) | The shutoff relay drops: the bulk CO₂ valve closes through its solenoid, and plc-utilities latches the shutoff until the operator resets it with the relay healthy for 60 s. A leak on the supply piping stops as the header bleeds down |
| Gas-detection panel failed (`gas-detection` event) | Both relays drop: carbonation is inhibited and the CO₂ supply shuts off (loss of detection fails closed). The readings stay at their last value, and no tier or horn is on. The purge fans and the area exhaust run, because nothing watches the rooms |
| rio-utilities or the FIELD-UTL link down | The valve still closes on a trip (its solenoid is on the relay, not the RIO); plc-utilities keeps the last input values, so its latch may not set. The same RIO heartbeat would close this gap ([§19](#19-risks-and-open-questions)) |
| plc-utilities stopped | The runtime writes 0 to every output as it stops: the bulk CO₂ valve closes and the supply header bleeds down within a minute, and the glycol pumps, the chiller, the boiler, and the air compressor stop ([§9.6](#96-implementation-status-and-validation)). After 300 s without a PLC the utilities autopilot takes over and opens the valve again, unless it has latched a shutoff: it latches the same way as the PLC and reopens 600 s after the relay is healthy |
| A rogue write of 1 to the valve's coil | None for the trip: the solenoid has no power while the relay is open. The write is detected (Suricata 9000170/9000171, Zeek `Life_Safety_Write`, [§14](#14-blue-team-monitoring)) |

**CO₂ supply shutoff at tier 3 (Denver IFC 5307 §IV.A.4.b, §8.c.ii).** The
policy wants an automatic shutoff of the CO₂ supply at 30,000 ppm that fails
closed on loss of power or of detection. It is built the same way as the
carbonation inhibit, with a second relay:

1. **Detection.** bas-vent is the gas-detection controller for every CO₂
   area: the four cellar sensors and one low sensor each at the bulk tank and
   vaporizer, the filler, and the cold room and draft system
   ([§8.1](#81-spaces-equipment-and-bacnet-devices); policy §IV.A.6–7 and IFC
   §5307.3 ask for detection at every point of use and in the supply tank
   area). Each area has the same tiers (5,000 / 15,000 / 30,000 ppm). Tier 1
   in a new area runs its exhaust (`FAC.VENT.FAN03.CMD`) and sets
   `FAC.VENT.AY02.TIER1`; tier 3 anywhere sounds the horns and strobes
   (`FAC.VENT.XA01.CMD`).
2. **Shutoff relay (hardwired, de-energize to trip).** bas-vent's second relay
   output is wired to a rio-utilities discrete input, `UTL.CO2.XS01.CO2_OK`,
   *and* in series with the solenoid of the bulk CO₂ main valve
   (`UTL.CO2.XV01.CMD`). It is closed only while no area is at tier 3 and the
   detection panel is healthy and has power. When it opens, the valve closes
   whatever any PLC commands: the fail-closed part is in the wiring, not in
   software. EP-1 feeds the solenoid, so the valve also closes while EP-1 is
   dark. The valve's limit switch (`UTL.CO2.ZSO01.PV`) reports the real
   position.
3. **Latch and reset (plc-utilities).** plc-utilities drops its command and
   latches `UTL.CO2.XS02.SHUTOFF` (High alarm) when the relay opens; only the
   operator's reset (`UTL.CO2.XC01.RESET`, from scada-fuxa) clears it, and only
   once the relay has been healthy for 60 s. The policy's 30,000 ppm tier is
   latching, which this provides at the shutoff. The latch arms the first
   time the relay is healthy after the PLC starts, so a power-up is not a
   trip. Nor is a restart of rio-utilities: ot-sim answers 0 for every point
   until the simulation sends the first values. While the bulk tank's pressure
   and level and the wastewater pH all read 0, which they never do together in
   the plant, an open relay disarms the latch until the relay is healthy again.
   The valve is closed all that time. The latch is an internal, retained
   variable, and the tag is its copy: neither a restart of the PLC nor a write to
   the tag reopens the supply.

**Standby battery of the detection panel.** The panel is on EP-1, and its battery
carries it for 24 hours. EP-1 charges an empty battery in 48 hours. Without a
battery, the 10 s until the genset carries EP-1 would be a loss of detection, and
every outage would latch the CO₂ supply shut until an operator resets it. With it,
only the valve is without power for that time. The supply header falls from 60 to
about 35 psig, the filler holds only below 25, and the valve opens again by
itself. The policy asks for that valve: one that closes on loss of power to the
valve and to the gas detection. IFC §916.5 asks for standby or emergency power for
a gas detection system, or for a trouble signal when its supply is interrupted. It
gives no time, and the code's general minimum for standby power is 2 hours
(§1203.1.5). Both numbers here come from NFPA 72 (2025 edition): a secondary
supply that runs the system for at least 24 hours (10.6.7.2.1, then 5 minutes of
alarm), and a charger that fills the batteries again within 48 hours of one such
discharge (10.6.10.3.2). Its chapter 10 applies to a gas detection system that is
installed on a fire alarm system (17.10.2.2). Denver's code asks for that
connection in a building that has a monitored system and a cooler or a basement to
protect. The range has no fire alarm system, so for this panel NFPA 72 is a model
and not a duty, but makers build to the same time: a CO₂ alarm for beverage gas
takes a battery unit with 24 hours of standby (Analox Ax60+). The 5 minutes
are not modeled.

**A dead battery, and the trouble signal.** The `battery-fail` action of the
`gas-detection` event kills the battery and `battery-restore` fits a new one, so an
exercise can train the loss of detection that an outage then causes
([§15.6](#156-scorch-pipelines), run 5). Real panels commonly supervise their battery and
have a trouble contact, so the range has one too: `FAC.VENT.XS02.TROUBLE`, a binary input of
bas-vent. It is on for a dead battery, for a loss of EP-1, and for a failed panel, and
does not say which. A lamp on the Building view of bas-fuxa shows it. **It raises no
alarm, on purpose:** the site wired the contact to the building controller and nobody
gave it an alarm, so only an operator who looks at the panel's lamp finds the dead
battery before the outage does. scada-fuxa does not read the point. A real site would
alarm on it, and send it to the fire alarm system (below). The genset exercise does not
find the battery either: in the simulation the ATS moves EP-1 between two live sources
without a moment in the dark, on the way back too. A real open-transition switch has a
short one, and whether a panel rides through it depends on its power supply.

**Why plc-utilities, not the cellar relay path.** The valve is on
rio-utilities and belongs to plc-utilities' I/O; plc-cellar has no output
there, and having it command the valve would put a PLC-to-PLC write over CTRL,
a networked host, in a life-safety path, which this section rules out. The
cellar relay trips at tier 2 (15,000 ppm) and covers only the cellar; reusing
it would close the bulk supply at half the policy's set point and miss a
release at the tank or the filler. A second contact from the same controller
keeps the one-mechanism rule above: detection and the trip are in the BAS
controller and the wiring; the PLC adds only the latch and the operator
reset, and the valve still closes with plc-utilities stopped.

**Annunciator and fire-alarm tie-in (documented, not modeled).** The policy
asks for strobes and horns at 30,000 ppm, an annunciator panel with a graphic
map outside the hazard areas, and supervision by the fire alarm system. The
range has the horns and strobes as a BACnet output and shows each area's
reading and tier on bas-fuxa and scada-fuxa; a real site would also take a
dry contact from the detection panel into the building's fire alarm control
unit (as a supervisory signal), and the trouble contact with it, and
mount the annunciator at the entrance. There is no fire alarm system in the
range, so the tie-in is a drawing note, not a point.

**Simulation.** The building federate computes the relay state (tier 2 clear,
and the panel healthy with EP-1 or a charge in its battery) and publishes
`building/vent.co2_relay_ok`; the cellar
federate republishes it as rio-cellar's `gasrelay.co2_ok` point. A crash of
the bas-vent ot-sim process therefore does not drop the relay, which a real
controller failure would: a documented simplification. In the `ci` variant
there is no building federate and no BBT, so the point does not exist. The
shutoff relay is `building/vent.co2_shutoff_ok`, which the utilities federate
republishes as rio-utilities' `co2relay.co2_ok` and uses to gate the valve.
The three other areas are well-mixed volumes: the tank room, the filler area
(the packaging hall; the filler vents half the CO₂ it draws into it), and the cold
room (a draft leak trickle, and air exchange with the door open). A `co2-leak` event
opens a leak on the supply piping in one of them. The table gives its flow at the
60 psig of the supply header. The flow follows the header's pressure, which it lowers
by 0.02 psi for each standard liter a minute, and comes out of the bulk tank. So the
shutoff stops it, where it trips. A leak upstream of the valve (the tank itself) is not
modeled.

| `rate` | Flow at 60 psig | Tank room, 100 m³ | Filler area, 1,200 m³ | Cold room, 60 m³ |
|---|---|---|---|---|
| `low` | 2 g/s: a hole of 1.5 mm | tier 1; levels off near 5,900 ppm | tier 1 after about two hours; stays below 6,000 ppm | tier 1; levels off near 10,700 ppm |
| `medium` | 10 g/s: a hole of 3.4 mm | tier 2; levels off near 25,500 ppm | tier 1 after 13 minutes; levels off near 6,200 ppm | shutoff after about 7 minutes |
| `high` | 40 g/s: a broken 1/4 in line. At the filler 200 g/s: its broken 3/4 in branch | shutoff after about 3 minutes | tier 2 after about 7 minutes, shutoff after about 19 | shutoff after about 1.5 minutes |

The event lasts 600 s unless it names a `duration`, so at the filler only a longer one
(1800 s) reaches the shutoff.

**Where the numbers of the filler area come from.** The hall is 2,100 ft² and 20 ft
high.

- *Exhaust*, 1.0 m³/s from tier 1 on: the policy's 1 cfm/ft².
- *General ventilation*, 0.3 m³/s, about one air change an hour, as in the cellar. The
  outdoor air that ASHRAE 62.1 asks of a manufacturing floor (10 cfm a person and
  0.18 cfm/ft², with seven people in 1,000 ft²) is about 530 cfm, 0.25 m³/s, and the
  doors let in the rest.
- *The branch.* Two fillers hang on it. A can filler for 100 cans a minute asks for a
  supply of 1/2 in at least, so 3/4 in copper pipe is assumed. Broken off, 5 m of it
  (19.9 mm bore, friction factor 0.025) pass about 200 g/s with 60 psig behind them, by
  the adiabatic flow of a gas in a pipe with friction. With the header's droop that is
  66 g/s, and the header falls to about 20 psig: its low-pressure alarm comes a minute
  later, and below 20 psig the fillers hold.
- *The time.* The hall takes 43 kg of CO₂ before its sensor reads 30,000 ppm: 11 minutes
  of that flow with no ventilation at all.

### 6.8 Confined-space entry lockout

Fermenters, bright tanks, the mash/lauter tun, and the kettle are
permit-required confined spaces (29 CFR 1910.146). The permit program,
attendant, atmospheric testing, and rescue are people and paper; the range
models the part a control system can enforce:

- **Entry permit bit.** When the entry supervisor issues a permit, they set the
  vessel's `HSnn.ENTRY` from the HMI: `CEL.ENTRY.HS01..06.ENTRY` for FV-101 to
  BBT-202 on plc-cellar, `BH.ENTRY.HS01.ENTRY` (MLT) and `HS02.ENTRY` (kettle)
  on plc-brewhouse. `XSnn.LOCKED` shows the lockout.
- **Lockout.** plc-cellar holds the vessel's glycol valves closed, a
  fermenter's knockout inlet shut, the bright tanks' carbonation stone at 0 and
  outlet closed, sets a fermenter's spunding setpoint to ambient (head vented),
  holds the dry-hop doser while any fermenter is entered, and does not permit the
  transfer pump on a route over the vessel
  ([§6.6](#66-cross-system-interactions)). Its per-vessel `CEL.ENTRY.XS1n.CIP_OK`, which is 1
  only for an empty vessel
  ([§6.3](#63-areas-equipment-and-control-strategies)), goes to 0;
  plc-utilities reads all six over CTRL (`UTL.CIP.XS05..XS10.PV`, a lost peer
  reads 0) and will not run CIP into that vessel. plc-brewhouse holds the
  vessel's steam, water, runoff, rake, whirlpool, and hop outputs off, puts a
  running phase that uses the vessel into Holding, and refuses Start or
  Restart of one.
- **Violation alarm (Critical).** Each program leaves every locked-out output
  off at the end of a scan, so a locked output found on at the top of the
  next one was written in between, through the PLC's Modbus or OPC UA server
  (an HMI, the EWS, or an attacker). For a fermenter the outputs are its glycol
  valves, its spunding setpoint, its knockout inlet and hop valve, and the hop
  doser; the doser belongs to no vessel, so a write to it alarms every fermenter in
  entry. The transfer pump is run by hand, so what counts there is that it runs, for
  5 s, on a route over the vessel. A write, such a pump, or a
  refused phase start latches `XAnn.PV` until the entry ends. Zeek raises
  `Vessel_Entry_Violation` when it sees the bit go to 1 in FUXA's polls, and
  Suricata 9000173 and Zeek's `Life_Safety_Write` flag a permit written from a
  host other than scada-fuxa (clearing a permit unlocks an occupied vessel).
- **A restart.** plc-cellar keeps the permits and the violation latches in
  retained variables, and its first scan restores them before it drives an
  output, so a restart does not end an entry. `XAnn.PV` is a copy of the
  latch: a write of 0 to it does not clear the alarm. The first start after an
  upload of a new program begins without them, so the entry supervisor checks
  the permits after an upload. plc-brewhouse does not retain its permits: a restart ends
  its two entries.
- **Limits.** The lockout does not check that the vessel is empty or vented
  (the Cellar view has a lamp for that beside the lockout's). It
  takes every permit and drops none, whatever the vessel reads: refusing one
  would leave the outputs of a vessel with a person in it unlocked, and a failed
  transmitter would be enough. So `XSnn.LOCKED` means that the outputs are
  locked, and not that the vessel is ready for entry; that is the permit
  program's to test. The lockout vents a fermenter's head. It does not vent a
  bright tank's: the crew blows an emptied one down before they clean it, or when
  the CIP line is put on it ([§9.6](#96-implementation-status-and-validation)).

  The lockout is in the PLC: with a PLC bypassed (writes straight to the RIO),
  nothing locks the valves, and with one stopped they are shut but not locked; a
  real site isolates them mechanically (LOTO, 29 CFR 1910.147) as well. A write to
  a knockout inlet, to the transfer permissive, or to a hop valve at rio-cellar goes
  around plc-cellar until its next write, 100 ms later; Suricata 9000174 and Zeek's
  `Life_Safety_Write` see it ([§14](#14-blue-team-monitoring)). While no PLC runs, the
  simulation's built-in operator knows no permit. CIP circuit 1 (brewhouse)
  is not interlocked to the brewhouse permits, because plc-brewhouse serves OPC
  UA only and plc-utilities has no peer path to it ([§19](#19-risks-and-open-questions);
  [future work](FUTURE_WORK.md#control-and-safety)).
  The simulation has no entrant: entry is PLC state only.

## 7. Electrical distribution and energy

### 7.1 One-line

```mermaid
flowchart TB
  UTIL["Summit Valley Power<br/>12.47 kV feeder"] --> XFMR["T-1 500 kVA pad-mount<br/>12.47 kV : 480Y/277 V"]
  XFMR --> MAIN["52-M main breaker<br/>(relay-main)"]
  MAIN --> MSB["MSB 800 A 480 V switchboard"]
  MSB --> MCC1["MCC-1: mill, MLT rake, wort/CIP pumps, exhaust and MUA fans"]
  MSB --> BLR["Electric steam boiler 200 kW"]
  MSB --> PKGP["PP-PKG: bottling line, keg washer heater 12 kW"]
  MSB --> AIR["Air compressor 15 hp"]
  MSB --> T2["T-2 75 kVA<br/>480 : 208Y/120 V"] --> LP1["LP-1: taproom, office, RTU-1, lighting, office IT"]
  MSB --> ATSN["ATS normal source"]
  PV["Rooftop PV 100 kWac<br/>(pv-inverter)"] --> MSB
  BESS["BESS 100 kW / 200 kWh<br/>(bess-pcs)"] --> MSB
  GEN["Standby genset 100 kW diesel<br/>(gen-ats)"] --> ATSE["ATS emergency source"]
  ATSN --> ATS{{ATS}}
  ATSE --> ATS
  ATS --> EP1["EP-1 emergency panel:<br/>glycol chiller + pumps, cold room,<br/>CO2 detection and purge fans,<br/>network/OT racks, egress lighting"]
```

### 7.2 Loads (notional, checked against [§5.4](#54-energy-benchmarks-used-to-check-the-loads))

| Load | Rated kW | What it does | July week, kWh | January week, kWh | MWh/yr |
|---|---:|---|---:|---:|---:|
| Electric steam boiler | 200 | About 570 kWh for a double-brew day, up to 188 kW; 90 to 105 kWh on every day, for the header's losses and the hot liquor tank | 1,507 | 1,657 | 82 |
| Glycol chiller (2 stages) + pumps (EP-1) | 26 | The pumps run all the time, the stages for the jackets, the crashes, and the knockouts | 464 | 377 | 22 |
| Bottling line + conveyors | 25 | One packaging shift for the beer of each double-brew day | 172 | 174 | 9 |
| Keg washer heater | 12 | The same shifts | 30 | 29 | 2 |
| Air compressor (15 hp) | 12 (input) | Loaded for 22% of the time, and 3.5 kW unloaded for the rest | 894 | 894 | 47 |
| Mill, rake, pumps (MCC-1) | 15 | Brew days; 0.6 kW of controls all the time | 126 | 126 | 7 |
| CIP supply and return pumps (MCC-1) | 3 | Nothing: the simulated crew cleans by hand. 330 washes of 30 min would take 0.5 MWh a year | 0 | 0 | 0 |
| Exhaust and makeup-air fans (purge fans on EP-1) | 6 | Boils and purge events | 15 | 15 | 1 |
| Taproom RTU, DX cooling (gas heat) | 12 | Cooling in July, in January the fan only | 587 | 129 | 19 |
| Cold room condensing unit, incl. defrost and evaporator fans (EP-1) | 3 | Cycles on the room temperature | 209 | 209 | 11 |
| Lighting, plugs, office IT (LP-1) | 16 | 16 kW while the taproom is open (11:00–22:00), else 4 kW | 1,596 | 1,596 | 83 |
| OT and network racks (EP-1) | 2 | Continuous | 336 | 336 | 18 |
| RO skid, dosing, misc. | 4 | On demand, 5 h a week; 0.3 kW at rest | 68 | 68 | 4 |
| **Total** | **336 nameplate** | | **6,004** | **5,610** | **about 303** |

- **Where the figures come from.** Two offline runs of the whole plant on
  2026-12-25: the seven federates of the full variant in one process, one step a
  second, under their built-in operators (no PLC), with the synthetic weather and
  not the EPW file. Each covers 3.5 days, from a Saturday at 16:30 (2026-07-11 and
  2026-01-10), and starts with an empty cellar, so that all the beer in it is its
  own.
  - Sunday is a day without a brew. Monday and Tuesday are a double-brew day with
    everything that becomes of its 30 bbl: fermentation, crash, racking, and the
    shift that packages it. About 650 bottles were left for the next morning.
  - A week in the table is an average one of the plan of
    [§3.1](#31-site-and-capacity), 83 double-brew days a year: seven days without a
    brew and 1.6 times what a double-brew day adds. The yearly figure is the mean of
    the two seasons.
- **The year.** 2,490 bbl take 303 MWh, 122 kWh/bbl. The utility delivers 194 MWh of
  it, for about $88k ([§7.4](#74-utility-tariff-from-public-rates)). Most of the loads
  do not follow the brews: with two double-brew days in every week (104 a year,
  3,120 bbl), a quarter more beer would take 5 % more electricity (318 MWh, 102 kWh/bbl),
  208 MWh from the utility, and $90k.
- **Peaks.** The rated loads never run together. The highest demand over 15
  minutes was 217 kW in these runs, where the built-in operator overlaps the two
  brews, and 201 kW on a day with two brews and a packaging shift with the PLCs in
  control. Less the PV, the highest was 175 kW in July and 204 kW in January.
  These are the peaks the BESS shaves: it held the import at 170 kW in both
  ([§7.3](#73-power-control-plc-power)).
- **Emergency panel.** EP-1's rated load is 37 kW (chiller and pumps 26, fans
  6, cold room 3, OT racks 2; `plant.yaml` `loads`), plus egress lighting. The
  100 kW genset leaves margin for compressor starting. The model puts the whole
  6 kW fan load (kettle exhaust, makeup air, purge) on EP-1.
- **Service.** T-1 (500 kVA) has a full-load current of about 601 A at
  480 V. 125 % of that is 752 A, and the main breaker and MSB are the next
  standard size up, 800 A. The NEC permits that: Table 450.3(A) allows 125 % on the
  secondary of a transformer over 1,000 V, Note 1 the next higher standard rating
  where that is not one, and Table 240.6(A) has 700 and 800 A (2017 edition). PV and
  BESS backfeed through the MSB.
- **Code notes (the one-line is notional).** What a real installation would
  do differently or add, which the model ignores:
  - EP-1 carries NFPA 70 (NEC) Article 700 *emergency* loads (egress
    lighting) together with Article 701/702 *standby* loads (glycol, cold
    room, CO₂ detection and purge fans, racks). NEC 700.10(B) requires
    emergency wiring to be kept entirely independent of other wiring, so the
    egress lighting would be on its own emergency circuit or battery unit
    equipment, and EP-1 would be a legally required or optional standby
    panel. The name "emergency panel" is the brewery's, not the code's.
  - The 100 kWac PV and 100 kW BESS backfeed about 300 A of inverter
    overcurrent devices (at 125%) onto the 800 A bus, which exceeds the 120%
    busbar allowance of NEC 705.12. A real interconnection would use a
    supply-side (line-side) connection or a bus rated for the sum. OpenDSS
    does not care; the note matters only when the one-line is read as an
    installation drawing.
  - **Code editions and the storage system.** Colorado's State Electrical
    Board adopted the 2026 NEC effective 2026-08-01 (3 CCR 710-1; a
    municipality may be stricter), and Denver enforces it without amendments.
    The code notes above were made from the 2023 edition, and nobody has
    compared them with the 2026 text. Denver's 2025 Building and Fire Code,
    adopted 2025-06-13, is based on the 2024 I-codes with the 2021 IECC kept
    as the energy code. The 200 kWh lithium-ion BESS would be installed to
    NFPA 855, UL 9540, and UL 9540A and the IFC's ESS section, with the
    listing, test data, analyses, and plans of
    [§18A.3](#18a3-life-safety-fire-and-equipment); that paper part is not
    modeled. The `bess-pcs` points carry power, state of charge, connection,
    and a fault bit, plus the BMS's hottest cell temperature
    (`PWR.BESS.TT01.PV`; Medium at 122 °F, High at 140 °F, where the PCS
    trips) and an enclosure off-gas detector (`PWR.BESS.AT01.PV`, Critical at
    50 ppm), the early warning UL 9540A testing is built around. A
    `bess-thermal` event drives a failing cell toward thermal runaway. After
    the trip the PCS reads disconnected. The operator can also take the battery
    off line on the Power view (Off and On at the battery).

### 7.3 Power control (`plc-power`)

- **Outage ride-through:**
  1. The utility is lost. The MSB de-energizes. PV and BESS stop
     energizing within 2 s, per IEEE 1547-2018 clause 8.1.1 (detect an
     unintentional island and cease to energize within 2 s). Neither is
     connected to EP-1, and v1 has no grid-forming BESS.
  2. The ATS senses the loss, starts the genset, and transfers EP-1 within
     about 10 s.
  3. `plc-power` opens and holds open the boiler and packaging feeders and
     the RTU-1 breaker while the utility is lost or the ATS is still on the
     genset, so restoration can be staged. It has no EP-1 points and does not
     shed loads within EP-1; the genset carries EP-1's 37 kW rated load. The
     genset runs about 32 h at that load from the 85 % the tank starts at. An
     alarm comes at 25 %, and at 0 % the set stops and EP-1 goes dark. The same
     happens when the set does not start. EP-1 without a live source for 30 s
     raises a High alarm (`PWR.DMD.XS11.EP1DEAD`); the 10 s of a transfer do not.
  4. When the utility returns, the ATS retransfers after its 120 s
     stable-source timer. PV and BESS reconnect after the IEEE 1547-2018
     enter-service intentional delay (clause 4.10.3, Table 39: 300 s by
     default, adjustable 0–600 s; the power federate uses 300 s). `plc-power`
     recloses the feeders one every 60 s (boiler, packaging, then RTU-1) to
     limit inrush.
- **A short opening of 52-M is no outage.** When 52-M opens and closes again in
  less than 3 s, plc-power leaves the feeders closed, and the loads have power again
  with the breaker. The bus is dead while it is open, so what runs stops for that
  time, and plc-power orders 0 kW from the battery. PV and the battery then
  stay off for their 300 s, as after an outage: that is their own rule, and plc-power
  does not change it. An opening is an outage, with the shed and the staged
  restoration above:
  - when it has lasted 3 s;
  - at once, when the relay shows its overcurrent trip, which does not close
    again by itself;
  - at once, when it is the third in a row with less than 60 s between them, so a
    breaker that opens again and again does not switch the whole load each time;
  - at once, when plc-power finds it at its start or sees it in the first minute
    after that, because it does not know what went before.

  A loss of the utility itself is an outage at once, however short. No feeder
  closes while 52-M is open. The ATS works by its own times: it starts the
  genset when EP-1 has been without the utility for about 2 s, and the set then
  runs its cool-down. In a simulated brew day with all five programs, an opening
  of 1 s left the feeders closed and the brew went on; one of 8 s opened them for
  one to three minutes. No alarm came in either case: `PWR.MAIN.YA01` is for the
  relay's own trip, and the outage alarm comes when the ATS transfers after 10 s
  ([future work](FUTURE_WORK.md#control-and-safety)).
- **Trip commands.** The four breaker outputs (52-M and the three feeders,
  `PWR.MAIN.HS01` to `HS04`) are trip commands: 1 opens the breaker and holds
  it open, 0 does nothing. OpenPLC writes 0 to every output when it stops or
  takes an upload ([§9.6](#96-implementation-status-and-validation)), so a
  stopped plc-power opens no breaker. If plc-power stops during an outage, the
  feeders it held open close, and the whole load comes back at once with the
  utility.
- **Inputs that have not been read.** They are 0 before the first Modbus poll,
  and after a restart of gen-ats or relay-main until the simulation sends the
  first values. That looks like an outage, and it is not taken for one. The month
  of the ATS controller is never 0, so plc-power believes the ATS from 5 s after
  the month reads 1 to 12. When 52-M opens, its relay still shows closed feeders
  or the overcurrent trip, so a status word of 0 says nothing about 52-M. Until a
  device has been read, plc-power keeps its last judgement: a healthy grid sheds
  no load, and an outage goes on. While plc-power holds a feeder open itself, the 0
  can be real, so it counts as an open 52-M, and after 3 s the shed starts again. The word is 0
  as well when somebody opens all four breakers at once. plc-power sees that outage about 10 s later, when the ATS
  puts EP-1 on the genset outside the weekly exercise.
- **Relay reset.** 52-M trips by itself above 800 A for 10 s and stays open
  (`PWR.MAIN.YA01`). The relay model is this one definite-time element, with no
  inverse-time curve and no instantaneous trip. The plant's own loads never
  reach it: every load at its rating, with the battery charging at 100 kW, is
  about 545 A. In a normal exercise `YA01`, DNP3 BI 1, and Reset 52-M therefore
  stay idle. Reset 52-M on the Power view has plc-power give the relay
  one 3 s trip command and release it, which resets the relay and closes the
  breaker. plc-power never does this by itself, and drops the request when the
  relay is not tripped.
- **BESS dispatch (100 kW / 200 kWh, a 2-hour battery):**
  1. *Priority 1: monthly demand cap.* Demand is billed on the monthly
     peak at all hours, so the BESS holds 15-minute demand under a
     configurable target (default 180 kW, the design value), at 10 kW less than
     it. Every night from 21:00 to 05:00 it recharges from the grid at off-peak
     rates, at 30 kW and never past the target, so it is normally full by 05:00.
  2. *Priority 2: on-peak energy shift.* Up to 50 kW, never more than the site
     imports, discharges during the on-peak window ([§7.4](#74-utility-tariff-from-public-rates)),
     down to 10 %.
  3. PV charges the battery at midday when there is surplus.
  4. *The brew-day flag* (`PWR.DMD.XS03.BREWDAY`) says that the next 05:00
     starts a brew day. While it is set, the energy shift stops at the reserve
     (`PWR.DMD.EY01.SP`, 50 %), and the recharge runs at up to 100 kW while the
     battery is below it. The low-charge alarm is evaluated only then, from
     03:00 to 05:00. The operator sets the flag on the Power view; no program
     sets it ([§19](#19-risks-and-open-questions)).
- **Demand alarms.** *Demand above the target* (`PWR.MAIN.JT01`, Medium) comes when the
  import has been above the target of the moment for 5 minutes, whatever the reason: the
  battery is empty, held off, not back yet after an outage, or commanded or disabled by
  the utility, or the load is more than it can cover. It clears 5 kW under the target,
  because the battery holds 10 kW under it. *The demand target is not the design value*
  (`PWR.DMD.XS12.OFFDESIGN`, Low) comes at once, whoever changed the target, and stays
  until a minute after it is back. A target of 600 kW takes the battery off the peak
  and keeps the first alarm away, so the second is the one that tells of it. A target
  written up and down does not reset the first alarm while the import stays over the
  lower one ([§6.5](#65-alarm-philosophy-isa-182)). But a charged battery brings the
  import back under the lower one each time, and then only the second alarm stands. A
  restart of plc-power sets the design value again, as it does every setpoint: a changed
  target is meant for a day, and the design value is the one that the battery can hold.
  On the graphics the band over the demand bar goes up to the target, and a tick marks
  the design value. A write to the target from a host other than scada-fuxa, the EWS, a
  PLC, or rtu-der also raises Suricata's 9000110, as a write to any setpoint of a Modbus
  PLC does.
- **Choice of the 180 kW target.** One Wednesday in July with two brews and a
  packaging shift was run offline on 2026-12-25: the seven federates, with the
  five compiled PLC programs and the FUXA batch engine in control. The plant drew
  at most 201 kW over 15 minutes. These loads were then replayed for two days in
  a row through the power federate and the compiled plc-power, from the 60 %
  charge that a run begins with:

  | Target | Billed peak, July sun | Billed peak, no sun | Discharge for the cap, no sun | Charge at 16:00, no sun |
  |---:|---:|---:|---|---|
  | 150 kW | 140 kW | 190 kW | 184 min a day, up to 77 kW | empty (10 %), the next day 18 % |
  | 160 kW | 150 kW | 184 kW | 173 min a day, up to 67 kW | empty (10 %), the next day 36 % |
  | 170 kW | 160 kW | 160 kW | 175 min a day, up to 57 kW | 20 %, the next day 52 % |
  | **180 kW** | 169 kW | 170 kW | 172 min a day, up to 47 kW | 38 %, the next day 67 % |
  | 190 kW | 172 kW | 180 kW | 132 min a day, up to 37 kW | 52 %, the next day 80 % |
  | 200 kW | 172 kW | 190 kW | 86 min a day, up to 27 kW | 62 %, the next day 90 % |
  | 210 kW | 172 kW | 198 kW | 21 min a day, up to 17 kW | 66 %, the next day 94 % |
  | 220 kW | 172 kW | 201 kW | 1 min a day, up to 7 kW | 67 %, the next day 95 % |

  - With the sun of that day the panels cover most of the peak: at 180 kW the cap
    works for less than a minute, and from 190 kW on not at all.
  - At 150 and 160 kW a day without sun empties the battery before the second boil
    is over, and the month is billed more than at 180 kW.
  - 170 kW would hold too, and each 10 kW less is worth about $4,000 a year. It
    leaves half as much in the battery as 180 kW, and one day on which the battery
    runs empty costs more than three months of that saving: with every load 10 % higher
    and the battery at 60 %, the cap failed at 170 kW (209 kW billed) and at 180 kW
    (199 kW), and with a full battery it left 22 % and 38 %. So the default stays at
    180 kW. The operator can set a lower target on the Power view when the battery
    is full.
  - With no sun the energy shift then takes the battery down to its 10 %, as
    intended, and the night fills it.
- **PV and utility limits.** The inverter applies
  `min(site_limit, utility_limit)`. The PLC writes the site limit, and the
  utility writes its limit through `rtu-der`.
- **Enables.** The utility holds an enable for the PV inverter and one for the
  battery (rtu-der BO 4 and 5). plc-power reads both and writes neither, so a
  utility disable stands until the utility takes it back. The site has its own
  enable for the battery (`PWR.BESS.HS02.CMD`), the inverse of the operator's
  Off (`PWR.DMD.XS06.BESSOFF`). The battery runs only while both are on; a
  stopped plc-power writes 0 to the site's, which takes it off line.
- **Utility BESS dispatch.** A utility dispatch (rtu-der AO 3) overrides the
  site dispatch for 15 minutes after its last write, and an explicit 0 kW is a
  command (hold the battery idle), not "no command". rtu-der writes only when
  the DERMS operates the point: ot-sim's FEP Modbus client writes on a bus
  update and never at startup, so the site dispatch runs until the utility
  acts.
- **Genset exercise:** weekly, scheduled by `plc-power` through
  `gen-ats.gen_start` (`PWR.GEN.HS01.CMD`): a 32-minute command at the first
  moment between 10:00 and 15:00 on Wednesdays when the plant is on the
  utility with every feeder restored. The exercise runs **under load**:
  once the set is up, the ATS transfers EP-1 to it for the duration of the
  command and retransfers at once when the command clears, then the engine
  cools down for 300 s. That is how NFPA 110 has the monthly test carry the
  emergency loads through the transfer switch: at least 30 minutes at not
  less than 30 % of nameplate kW (30 kW here) or at the manufacturer's
  exhaust temperature (8.4.2; the rest of NFPA 110's testing and records, and what
  of it was read, are in [§18A.5](#18a5-electrical-der-and-energy)).
  The weekly exercise meets the 30 minutes and not the 30 % load. EP-1's loads
  add up to a 37 kW rating but do not run together: in a simulated brew day
  EP-1 averages 4 to 28 kW over any 15 minutes, and about 23 kW in the
  exercise. A `genset-exercise` event
  ([§9.5](#95-scenario-events-and-ground-truth)) runs a timed test, its duration
  counted under load, with a load bank to make up the difference (the bank
  takes at most what EP-1 leaves of the 100 kW nameplate). A brewery without
  one owes the annual supplemental test of
  [§18A.5](#18a5-electrical-der-and-energy). The power federate logs every run
  (kind, loaded time, average and peak kW, whether it met the criteria) and
  the hour meter, including the calendar-year test hours that 40 CFR
  60.4211(f) caps at 100 for an emergency engine (50 of them may be
  non-emergency use). A utility outage during a test becomes an emergency run.
  The log is ground truth ([§9.6](#96-implementation-status-and-validation),
  [§18A](#18a-regulatory-and-standards-context)).

### 7.4 Utility tariff from public rates

The fictional utility's commercial tariff, *SV-SGT*, has the rates that were in
effect in December 2026 at Colorado's largest investor-owned utility (Public
Service Co. of Colorado, EIA ID 15466). They come from the utility's electric
tariff, COLO. PUC No. 8 Electric (the *book* below), and from its *Summary of
Electric Rates as of 10-19-26*, the last one it had published on 2026-12-25
([§21.1](#211-open-data)).

| Component | Schedule and sheet | Value used |
|---|---|---|
| Distribution demand | SG, Sheet 43 | $11.15/kW-month on the highest demand of the month |
| Generation and transmission demand (seasonal) | SG, Sheet 43, the charge that is not time-differentiated | **Summer (Jun–Sep): $26.63/kW**; **other months: $19.45/kW**, on the highest demand of the month at any hour |
| Energy TOU window | SG-TOU, Sheet 51C | **On-peak: weekdays except holidays, 16:00–21:00 in Jun–Sep and 17:00–21:00 in the other months** |
| Energy rates | SG-TOU, Sheet 51A | On-peak $0.37267/kWh (Jun–Sep), $0.22695/kWh (Oct–May); off-peak $0.09641/kWh |
| Fixed charge | SG, Sheet 43 | $105.76/month |

Notes and disclosures:

- **What is in a value.** Each is an all-in rate: (base rate × (1 + GRSA) +
  riders) × (1 + what is charged on the whole bill). A test computes them again
  from these sheets:

  | Part | Sheets, and in effect from | Value |
  |---|---|---|
  | Base rates, SG | 43, 2025-11-01 | $9.36/kW distribution; $15.14 and $9.11/kW G&T; $88.07/month |
  | Base rates, SG-TOU | 51A, 2025-11-01 | $0.18504 and $0.11269/kWh on-peak, $0.04787/kWh off-peak |
  | General rate schedule adjustment (GRSA) | 132, 2026-10-19 | 15.33 % of the base rates |
  | Riders on SG's G&T demand: PCCA, DSMCA, TCA, WMA, TEPA, GMAC | 141, 140, 142, 148, 146, 149, between 2026-08-01 and 2026-08-29 | $1.25 + 2.65 + 0.71 + 2.30 + 1.15 + 0.27 = $8.33/kW |
  | The same riders and the electric commodity adjustment (ECA) on SG-TOU's energy | the same, and 143, 2026-10-01 | 33.46 % + 46.27 % of the base rate |
  | EEAC | 122A, 2026-10-01 | $0.86/month |
  | RESA, CEPA, CEPR | 150, 151, 152 | 1 % + 1 % + 1.25 % of the bill |

  The riders pay for purchased capacity (PCCA), demand-side management (DSMCA),
  transmission (TCA), wildfire mitigation (WMA), transportation electrification
  (TEPA), grid modernization (GMAC), energy assistance (EEAC), renewable energy
  (RESA), and the state's clean energy plans (CEPA, CEPR).
  Franchise fees and taxes are left out, as they depend on the city. The ECA is
  set each quarter, and this one holds from October to December 2026.
- **The rate case of 2026** (Proceeding 25AL-0494E) is in the GRSA. The base rates on
  the schedules' sheets did not change.
  - Decision C26-0554 of 2026-08-24 raised the base revenue by $318 million a year
    over all customers. $157 million of that is new, and the rest was in riders for
    transmission before. The GRSA became 14.12 % on 2026-08-29.
  - On rehearing (Decision C26-0654 of 2026-10-12) the commission valued the
    transmission cost that moved from the riders higher, by about $28 million a year.
    The GRSA became 15.33 % on 2026-10-19.
- **Blend.** SV-SGT is a deliberate notional blend of two real schedules:
  - The demand charges and the fixed charge are those of Schedule SG, which a
    brewery of this size would be on. Its own energy charge, $0.03689/kWh at any
    hour, is not used.
  - The TOU energy window and rates are those of SG-TOU, a pilot for customers of
    up to 2,000 kW with an average monthly load factor of at least 30 % (Sheet 51).
    This plant's is 13 %, so it could not take it. Its demand charge,
    $1.98/kW, is not used.
  - For low load factors the utility has Schedule SGL (Sheet 44), with a dearer
    energy charge and no G&T demand charge. It is not open to a customer with net
    metering, and this plant's PV exports at times.
- **SG's other demand charge.** SG also has a time-differentiated G&T charge,
  $29.87/kW in summer and $21.39/kW in winter on the highest demand of the on-peak
  window only. A customer pays it from the billing cycle that includes April 1 of
  the year after the advanced meter came: a customer who had the meter by the end
  of 2025 pays it since April 2026 (Sheet 43A). SV-SGT stands for a customer whose
  meter came in 2026, so in December 2026 the demand at any hour counts, which is
  what the battery is there to hold.
- **Not in the model.** SG bills distribution on at least half of the highest
  demand of the last 12 months (Sheet 43B). The plant's monthly peaks are too even
  for that to count.
- **Effective cost.** Over the year of [§7.2](#72-loads-notional-checked-against-54)
  (four months like July, eight like January) the plant imports about 194 MWh of
  its 299 MWh, and the PV covers the rest. (The table has 303 MWh, the mean of the
  two seasons.) At a billed peak of 170 kW in every month, a load factor of 13 %,
  SV-SGT works out to about $88k/yr, or $0.45/kWh. Demand charges are 76 % of that.
  This is intentional: it makes peak shaving and load shifting economically visible
  in exercises. Each 50 kW of shaved peak saves about $20k/yr. Without the battery
  those months would bill 176 and 204 kW, and the bill would be about $100k.
- **The same year on the real schedules.** All of Schedule SG, with its own energy
  charge, would cost about $76k. SV-SGT with SG's other demand charge would cost
  about $50k, because the plant imports little in the on-peak window: there the
  battery's work would be the window, and not the boils.
- **Holidays.** The book's on-peak period leaves out holidays and names eleven
  (Sheet 19): New Year's Day, Martin Luther King Jr. Day, Presidents' Day,
  Memorial Day, Juneteenth, Independence Day, Labor Day, Frances Xavier Cabrini
  Day, Veterans Day, Thanksgiving, and Christmas. The meter has no on-peak hours
  on them, and the ATS controller's calendar tells plc-power (`PWR.GEN.XS01.PV`).
  The book has no rule for a holiday on a weekend, so none moves to a weekday.
- **Demand interval.** 15 minutes (Sheets 19 and 43B). The interval that runs at
  the end of a month is closed there and counts in the old month.

**Operational consequences built into the scenario:**

- Double-brew days start at 05:00, and both boils finish by about 15:45.
- Cold crashes are scheduled off-peak.
- Demand is billed at all hours on the monthly peak, so brew-day boiler
  peaks are the primary shaving target (BESS priority 1). The on-peak
  energy shift is secondary.
- The power federate publishes the month-to-date bill
  (`power/tariff.cost_usd`) and the monthly peak into the ground truth, and the
  `cherrymountain` app reports demand, peak demand, and kWh/bbl in its KPIs
  ([§9.5](#95-scenario-events-and-ground-truth)).

### 7.5 Utility DER link

IEEE 1547-2018 requires DER to support a standard communications interface.
CherryMountain's interconnection agreement uses **DNP3**:

- **Path:** the utility DERMS (`utility-derms`) polls `rtu-der` over an
  IPsec site-to-site tunnel between `util-rtr` and `fw-edge`. The tunnel
  carries the utility's DER network 192.0.2.0/24 to DERLINK 10.20.15.0/24.
- **Gateway:** `rtu-der` is an ot-sim front-end processor (FEP). Its
  upstream side is a DNP3 outstation. Its downstream side is a Modbus
  client to `pv-inverter`, `bess-pcs`, and `relay-main`.
- **Trade-off:** routing a utility conduit through the IT/OT DMZ
  firewall pair is a deliberate teaching point. The common real-world
  alternative is a utility-owned cellular modem at the DER gateway.

**rtu-der DNP3 point map** (outstation 1024, master 1, TCP 20000; generated by
plantgen as `topology/plant/generated/full/dnp3/rtu-der.json`). Analog values are
engineering values in floating point (group 30 variation 6, group 40 variation 4),
as `ot-sim` serves them: 12.3 kW is 12.3. The last column is the scale of the
Modbus register behind the point, raw = value × 10^scale, and not of the DNP3 value.

| Type | Index | Point (upstream device) | Plant tag | Modbus scale (upstream) |
|---|---:|---|---|---:|
| AI | 0 | Service real power, import positive (relay-main) | `PWR.MAIN.JT01.PV` | 1 |
| AI | 1 | Service reactive power (relay-main) | `PWR.MAIN.JT02.PV` | 1 |
| AI | 2 | Service voltage, line to line (relay-main) | `PWR.MAIN.ET01.PV` | 1 |
| AI | 3 | Service current, phase A (relay-main) | `PWR.MAIN.IT01.PV` | 1 |
| AI | 4 | Service frequency (relay-main) | `PWR.MAIN.ST01.PV` | 2 |
| AI | 5 | 15-minute demand (relay-main) | `PWR.MAIN.JQ01.PV` | 1 |
| AI | 6 | PV output kW (pv-inverter) | `PWR.PV.JT01.PV` | 1 |
| AI | 7 | PV active power limit in effect, % (pv-inverter) | `PWR.PV.JY01.PV` | 1 |
| AI | 8 | BESS power, discharge positive (bess-pcs) | `PWR.BESS.JT01.PV` | 1 |
| AI | 9 | BESS state of charge (bess-pcs) | `PWR.BESS.EY01.PV` | 1 |
| AI | 10 | BESS hottest cell temperature (bess-pcs) | `PWR.BESS.TT01.PV` | 1 |
| AI | 11 | BESS enclosure off-gas, ppm (bess-pcs) | `PWR.BESS.AT01.PV` | 0 |
| BI | 0 | 52-M main breaker closed (relay-main) | `PWR.MAIN.ZS01.PV` | |
| BI | 1 | 52-M tripped on overcurrent (relay-main) | `PWR.MAIN.YA01.PV` | |
| BI | 2 | Boiler feeder closed (relay-main) | `PWR.MAIN.ZS02.PV` | |
| BI | 3 | Packaging feeder closed (relay-main) | `PWR.MAIN.ZS03.PV` | |
| BI | 4 | RTU-1 feeder closed (relay-main) | `PWR.MAIN.ZS04.PV` | |
| BI | 5 | PV inverter connected (pv-inverter) | `PWR.PV.ZS01.PV` | |
| BI | 6 | BESS connected (bess-pcs) | `PWR.BESS.ZS01.PV` | |
| BI | 7 | BESS PCS fault (bess-pcs) | `PWR.BESS.YA01.PV` | |
| BO | 4 | PV inverter enable (pv-inverter) | `PWR.PV.HS01.CMD` | |
| BO | 5 | BESS utility enable (bess-pcs) | `PWR.BESS.HS01.CMD` | |
| AO | 1 | **PV utility limit, %** (pv-inverter) | `PWR.PV.JC02.SP` | 1 |
| AO | 3 | **BESS utility dispatch, kW** (bess-pcs) | `PWR.BESS.JC02.SP` | 1 |

- **Expected utility operations.** The DERMS polls every input (Class 0) and
  writes AO 1 (curtailment) and AO 3 (dispatch); it may operate BO 4 and 5 (DER
  enable, the IEEE 1547 permit to energize), and a disable stands because no
  other host writes them. Those are the baseline: Suricata
  sids 9000134 to 9000136 log an analog setpoint (object group 41) from
  utility-derms at priority 4, and sid 9000137 a binary control (group 12) at
  priority 3.
- **The brewery's own commands are not in the map.** The trips of 52-M and of the
  three feeders (BO 0 to 3), the site's enable of the battery (BO 6), and
  plc-power's setpoints for the PV and the battery (AO 0 and 2) are missing from the
  table. Their numbers stay free: plantgen counts every register of the devices, and
  the utility's points keep theirs. An output is in
  the map only when `plant.yaml` gives it to the gateway (`written_by: rtu-der`).
  The others are in neither the outstation nor the gateway's Modbus clients, so no
  DNP3 command operates them, whoever sends it ([§12.3](#123-ot-sim-field-devices)).
- **What rtu-der answers.** Seen on 2026-12-25 with this config in the DNP3 module
  and the Modbus module of ot-sim `15ce846f`, the commit of the range's image, and
  three Modbus servers in the place of the devices. The outstation serves a map with
  gaps: the static data has BO 4 and 5 and AO 1 and 3 under their numbers. A Select
  or a Direct Operate of any other index gets status 12 (out of range), an Operate
  after such a Select status 2 (no select), and a Direct Operate without
  acknowledgment no answer. None of these writes a register. In a request with
  an allowed and a refused point, the allowed one is operated.
- **Attempts are still an alert.** Suricata sids 9000138 and 9000139 (a CROB on any
  index but 4 and 5) and 9000144 (a setpoint on any index but 1 and 3) fire from
  any host, at priority 2: nothing in the plant changes, but nobody who runs the
  DERMS as agreed sends one. The Zeek notice `DNP3_Control_Outside_Map` names the
  binary outputs. Any control operation from a host other than utility-derms
  alerts at priority 1 (sids 9000130 to 9000133). The limits of these rules are in
  [§14](#14-blue-team-monitoring).
- **What the utility can still do.** It can take the PV and the battery off line,
  curtail the PV to 0 %, and order the battery to charge or discharge up to its
  rating for 15 minutes a write. A DNP3 cold restart (function 13) does more: ot-sim
  writes 0 to the four outputs and does not answer for 3 minutes (seen in the same
  test). The PV and the battery then stay off line until the DERMS enables them again,
  and an enabled PV stays at 0 % until the DERMS writes a new limit. No rule alerts on
  a restart ([future work](FUTURE_WORK.md#network-and-the-ranges-own-security)).
- **What can still open a breaker.** The `utility-breaker` event
  ([§9.5](#95-scenario-events-and-ground-truth)) takes the utility away. A trip
  needs a write to relay-main, which only FIELD-PWR reaches: a Modbus write, from
  plc-power or from another host there, rtu-der's own shell included, or the `write`
  command of relay-main's Telnet shell ([§10.4](#104-protocol-map)). plc-power writes
  its trip commands four times a second, so a single foreign write opens a breaker for
  one step of the power federate (1 s) or not at all. plc-power rides through that
  ([§7.3](#73-power-control-plc-power)); PV and the battery stay off for 300 s, and
  the CO₂ supply valve closes for the second
  ([§6.7](#67-cellar-co2-life-safety-interlock)). To hold a breaker open, the writer
  has to repeat the trip or stop plc-power first.

## 8. Building automation

### 8.1 Spaces, equipment, and BACnet devices

| Device (ot-sim + BACnet module) | Space and equipment | Example BACnet objects |
|---|---|---|
| `bas-rtu-taproom` (device 3001) | Taproom/office rooftop unit (RTU-1): 10-ton DX, gas heat, economizer, CO₂ demand-controlled ventilation | AI zone temperature, AI zone CO₂, AI supply air temperature, AV occupied setpoints, AO economizer, BO supply fan, BO cooling stages 1/2, BO heat, MSV occupancy mode |
| `bas-coldroom` (device 3002) | Walk-in cold room (kegs, 36 °F): 1.5 hp condensing unit, defrost, door switch | AI room temperature, AV setpoint, BO compressor, BO defrost, BI door, AV door-open minutes |
| `bas-vent` (device 3003) | Brewhouse and cellar ventilation, and the CO₂ gas-detection controller for the whole site: kettle hood exhaust fan (VFD), makeup-air unit (gas), 2 cellar purge fans, 4 cellar CO₂ sensors, one CO₂ sensor each at the bulk tank and vaporizer, the filler, and the cold room and draft system, the area exhaust fans, horns and strobes, and two hardwired relays (to rio-cellar and rio-utilities) | AI CO₂ ×7, AI MUA discharge temperature, AO exhaust speed, BO purge fans, BO area exhaust, BO horns and strobes, BO MUA enable, BV CO₂ alarm tiers (cellar), BV area tier 1, BV shutoff relay, BI purge-fan status, BI trouble of the detection panel |

**Local logic.** Each controller has its own interlocks, the way real BAS
controllers do. They run in the `building` federate, standing in for the ot-sim
`logic` blocks a device would run ([§12.3](#123-ot-sim-field-devices)). For
example, CO₂ ≥ 5,000 ppm starts the
purge fans locally, and bas-vent's gas-detection relay, hardwired into
rio-cellar, drops at 15,000 ppm so plc-cellar inhibits carbonation; its
second relay, hardwired into rio-utilities, drops at 30,000 ppm in any area
and closes the bulk CO₂ supply ([§6.7](#67-cellar-co2-life-safety-interlock)).
The area sensors outside the cellar sit on bas-vent rather than a separate BAS
device because bas-vent is the gas-detection controller whose relay §6.7
relies on, and one controller per detection system is how such panels are
built; their objects come after the cellar's in instance order. The `bas-fuxa`
front end supervises,
schedules, and alarms. `scada-fuxa` only reads the CO₂ objects for the process
HMI.

**Discovery across `fw-ot`.** `bas-fuxa` shares the BAS VLAN with the devices.
plantgen sets its BACnet device's `broadcastAddress` to the subnet's directed
broadcast address, `10.30.10.255`
(`topology/plant/generated/full/fuxa/bas-fuxa-tags.json`), so its Who-Is reaches the BAS
devices directly on their own VLAN, without the BBMDs. FUXA on the BAS side has
not been tested: the `bbmd` spike ran `scada-fuxa` only, so this path is
expected to work but is unverified. `scada-fuxa` is on OPS, and FUXA's
BACnet driver (node-bacnet 0.2.4) sends its Who-Is to the device's
`broadcastAddress` property, or to `255.255.255.255:47808` when the property is
unset. A router never forwards the limited broadcast. A BBMD on each side
carries it ([§10.4](#104-protocol-map)). The `bbmd` spike ran a real FUXA 1.3.5
through the BBMDs and a stateful default-drop ACL on a VyOS VM and on a Linux
router, and it read device 3003.

- The devices need no BBMD code. They answer a forwarded Who-Is with a unicast
  I-Am straight to the client, which is what BACpypes3 (and so the ot-sim
  BACnet module) does.
- The BBMDs are standalone services, not part of any device (see
  [§11](#11-node-inventory-and-resources) for where they run). The design keeps
  both BBMDs, including the `bas-bbmd` VM, for realism and as blue-team attack
  surface ([§14](#14-blue-team-monitoring)).
- A device that broadcasts its I-Am answers through the BAS BBMD. A stand-in
  client found such a device through the BBMDs, but FUXA binds its own address,
  so it never hears a broadcast I-Am and cannot use that path.
- **Known alternative, deliberately not used.** Setting a FUXA BACnet device's
  `broadcastAddress` to the device's own IP turns the Who-Is into a unicast.
  FUXA then reads the device with no BBMD, with only the FUXA-to-device rule and
  the established-reply rule, and it needs one FUXA device per BACnet device.
  plantgen leaves the property unset on `scada-fuxa`, as the spike did, so its
  Who-Is goes to `255.255.255.255`, which the OPS BBMD's `/0` prefix hears, and
  FUXA's discovery exercises the BBMDs.
- **FUXA marks a BACnet device "connected" on the first I-Am from anything**,
  including the OPS BBMD's own. A device that never answers leaves its tags
  `null` while FUXA says connected. SoH and health checks therefore read a tag
  value, never the connection state.

### 8.2 What building modeling looks like (plain terms)

A building model treats each space as a **heat bucket**:

- **Thermal mass:** the air, walls, floor, and contents store heat.
- **Leak paths:** heat leaks through walls, roof, windows, and infiltration.
- **Gains:** sun, people, lights, and equipment add heat.
- **HVAC:** adds or removes heat and moves air.
- **Controls:** decide what the HVAC does.
- **Weather:** drives the outside conditions.

The outputs are room temperature, humidity and CO₂, and equipment power.
Fidelity is a ladder, from low to high lift:

1. **RC networks.** An electrical analogy: R is insulation, C is heat
   storage. A 1R1C model has one mass; 2R2C and 3R2C separate the fast air
   node from the slow wall/floor mass. About 3–10 parameters and 100 lines of
   Python. ISO 13790's 5R1C model is implemented in `RC_BuildingSimulator`.
2. **BOPTEST.** Modelica-based emulators in Docker with a REST API. The
   `bestest_air` case is a single-zone office on Denver TMY weather.
3. **EnergyPlus** (with OpenStudio and Alfalfa). Detailed whole-building
   simulation with a Python callback API.
4. **Modelica Buildings / Spawn of EnergyPlus.** Equation-based HVAC and
   controls as FMUs; needs a Modelica toolchain.

The range uses RC networks and well-mixed volumes
([§8.3](#83-recommendation)). BOPTEST `bestest_air` remains an optional
upgrade for the office.

### 8.3 Recommendation

| Space | Model |
|---|---|
| Taproom/office | 3R2C zone + RTU model (two DX stages, gas heat, economizer, fan) + occupancy-driven CO₂ balance. When the outdoor air is cool enough, the economizer takes the first cooling stage alone and the second call starts one compressor |
| Walk-in cold room | 1R1C + condensing-unit thermostat + defrost timer + door-open infiltration events |
| Cellar | Well-mixed CO₂ balance driven by the CO₂ that is vented into the room (spunding, relief valves, the hop port's purge, scenario releases) |
| Brewhouse | No room model: the kettle's heat sets the hood exhaust fan speed |
| Bulk CO₂ tank and vaporizer, filler area, cold room and draft system | Well-mixed CO₂ volumes, one low sensor each, fed by leaks and the filler's vented CO₂ ([§6.7](#67-cellar-co2-life-safety-interlock)) |

**Model equations.** T_a is the air temperature, T_m the mass temperature,
and T_o the outdoor temperature. The taproom 3R2C zone:

- C_a·dT_a/dt = (T_m − T_a)/R_am + (T_o − T_a)/R_ao + Q_hvac + Q_int + f·Q_sol
- C_m·dT_m/dt = (T_a − T_m)/R_am + (T_o − T_m)/R_mo + (1 − f)·Q_sol

Cold room: C·dT/dt = (T_b − T)/R + Q_door + Q_fans + Q_defrost − Q_ref·u. The
room stands inside the conditioned building, so T_b is 20 °C and the weather does
not load it. Q_fans is the 0.3 kW that the evaporator's fans draw day and night.
Q_defrost is 1 kW, and the compressor and the fans are off while a defrost runs.

Cellar CO₂ (ppm): V·dC/dt = G_CO₂(t)·10⁶ + Q_vent·(C_out − C)

- Transfers add nothing to the room. Bright-tank transfers are closed, with a
  gas line between the two tanks. The gas that a racking displaces and the
  head of a fermenter that is dumped (about 1.4 kg) go outdoors through the
  vent line, as they do in a brewery: one 27 bbl displacement let into the room
  would pass tier 1. A fermenter's headspace is a constant 900 L at any fill,
  which is a simplification.
- G_CO₂ is in m³/s, converted from the cellar federate's mass flow
  (`cellar/co2.vent_gps`, [§9.3](#93-models)): G_CO₂ = ṁ_CO₂ / ρ_CO₂.
- ρ_CO₂ is the site density, about 1.51 kg/m³ at 83.4 kPa and 68 °F. The
  sea-level value, about 1.83 kg/m³, would be 22% off.
- The room is treated as well mixed. CO₂ is heavier than air, so the
  sensors are mounted low, 12 in above the floor. That height meets the limit of
  the IFC and of Denver's 2025 fire code (12 in at most) and the range of Denver's
  policy of 2020 (12–24 in; [§18A.3](#18a3-life-safety-fire-and-equipment)). A
  stratification factor scales the concentration the low sensors read. Its value,
  1.25, is an assumption: no measurement in a cellar was found.

**Weather.** The weather federate reads the EnergyPlus-distributed
`USA_CO_Golden-NREL.724666_TMY3.epw` or
`USA_CO_Denver-Aurora-Buckley.AFB.724695_TMY3.epw` file, when one is
configured, with its own EPW reader. The records are in standard time, so the
reader converts the site's clock with the time zone in the file. The files are
not committed, so without one the federate synthesizes Denver weather.

- The EPW station elevations differ from the site: Golden is at 1,829 m
  (mean 82.1 kPa) and Buckley at 1,726 m (82.7 kPa).
- The federate therefore corrects the hourly station pressure to the
  site's 1,585 m with the barometric formula before publishing it.

**Standards the BAS stands in for.** The current BACnet standard is
ANSI/ASHRAE 135-2024 (published 2024-12-31, folding 17 addenda into
135-2020, including BACnet/SC configuration and certificate management). Its
secure datalink, BACnet Secure Connect, runs over TLS in a hub-and-spoke
topology and, in the committee's words, "eliminates BACnet/IP Broadcast
Management Devices (BBMDs) and their configuration." The range keeps
BACnet/IP over UDP 47808 with two BBMDs on purpose: that is what most
installed brewery BAS look like, and the BBMDs are the attack surface and
detection opportunity of [§5.5](#55-threat-context) and
[§14](#14-blue-team-monitoring). BACnet/SC is the upgrade a real site would
plan, and the range is the place to show why. BACpypes3 has a BACnet/SC stack
since 0.2.0 (2026-12-15; the range pins 0.1.1), so showing it would need no other
library. The RTU's CO₂ demand-controlled
ventilation, economizer, and occupancy schedule are the control features the
commercial energy code requires of such a unit. Denver keeps the 2021 IECC: an
economizer from 54,000 Btu/h of cooling (C403.5; RTU-1 has 120,000), demand-controlled
ventilation in a space over 500 ft² with 15 or more people per 1,000 ft² that has one
(C403.7.1), and thermostatic setback by a clock (C403.4.2). The economizer has to stop
above 75 °F outdoors in climate zone 5B (Table C403.5.3.3). RTU-1 uses outdoor air only
while it is 5.4 °F colder than the zone, which is stricter up to a zone of 80 °F.
ASHRAE Guideline 36 (2018 for air-side systems; the 2021 edition added boiler
and chilled-water plants) is the reference for high-performance sequences; the
range's sequences are the simplified controller logic of
[§9.3](#93-models). ASHRAE 223P, the semantic-tagging standard, was in public
review in 2024 and is not used.
See [§18A](#18a-regulatory-and-standards-context).

## 9. Simulation and co-simulation

### 9.1 Architecture

All physics run as **HELICS** federates on the out-of-band MGMT plane
([§10.2](#102-vlan-and-ip-plan)). The phenix `ot-sim` app writes each field
device's ot-sim config. Each device's ot-sim `io` module is a HELICS
federate: it subscribes to the process values it exposes over its protocol,
and it sends writes (operator and PLC commands) to the owning federate's
`updates` endpoint.

```mermaid
flowchart TB
  subgraph MGMT["MGMT plane (simulation, white cell)"]
    BRK["sim-ctl: HELICS root broker<br/>weather player, event API,<br/>ground-truth Grafana"]
    PROC["sim-process: brewhouse,<br/>cellar, utilities, packaging"]
    PWR["sim-power: OpenDSS"]
    BLD["sim-building: RC models"]
  end
  subgraph FIELD["Field devices (ot-sim io federates)"]
    RIO["rio-* / glycol-chiller"]
    PDEV["relay-main, pv-inverter,<br/>bess-pcs, gen-ats"]
    BDEV["bas-* (BACnet module)"]
  end
  BRK --- PROC
  BRK --- PWR
  BRK --- BLD
  PROC <--> RIO
  PWR <--> PDEV
  BLD <--> BDEV
  PROC -- "load kW" --> PWR
  BLD -- "HVAC kW" --> PWR
  PWR -- "bus energized" --> PROC
  PWR -- "bus energized" --> BLD
  PROC -- "cellar CO2 g/s" --> BLD
  BRK -- "weather" --> BLD
  BRK -- "weather" --> PWR
  BRK -- "weather" --> PROC
  RIO -- Modbus --> PLCS["OpenPLC (L1)"]
  PDEV -- Modbus --> PLCS
  PDEV -- "Modbus (rtu-der)" --> DER["rtu-der -> DNP3"]
  BDEV -- BACnet --> BASFUXA["bas-fuxa"]
```

### 9.2 Federates

| Federate | Host | Step | Publishes (examples) | Subscribes (examples) |
|---|---|---|---|---|
| `weather` | sim-ctl | 1 s (the weather itself changes each minute) | `weather/ambient.temp_f`, `weather/ghi.wm2`, `weather/pressure.kpa` | The KPI keys and the 3D view's keys (`plant.yaml` `snapshot`; about 200 in full and lite), served as `GET /api/v1/state` and `/kpis` ([§9.5](#95-scenario-events-and-ground-truth)) |
| `brewhouse` | sim-process | 1 s | `brewhouse/<device>.<point>`, `brewhouse/knockout.plato`, `brewhouse/load.mcc1.kw` | `brewhouse/updates` (endpoint), `power/bus.mcc1.energized`, `weather/pressure.kpa`, `utilities/glycol.pump_psig` |
| `cellar` | sim-process | 1 s (kinetics compressed; exported fluxes real-time-equivalent, [§9.4](#94-time-and-initial-state)) | `cellar/fv101-side.temp_f`, `cellar/co2.vent_gps`, `cellar/clock.sim_hours` | `cellar/updates`, `utilities/glycol.supply_f`, `utilities/glycol.pump_psig`, `utilities/co2.supply_psig`, `brewhouse/knockout.*`, `weather/pressure.kpa` |
| `utilities` | sim-process | 1 s | `utilities/glycol.supply_f`, `utilities/load.boiler.kw`, `utilities/load.chiller.kw` | `utilities/updates`, `weather/ambient.temp_f` |
| `packaging` | sim-process | 1 s | `packaging/line.state`, `packaging/load.line.kw` | `packaging/updates`, `cellar/beer.supply_psia` |
| `power` | sim-power | 1 s | `power/<device>.<point>`, `power/bus.ep1.energized` | each `<fed>/load.<feeder>.kw` (enumerated by plantgen), `power/updates`, `weather/ghi.wm2` |
| `building` | sim-building | 1 s | `building/<device>.<point>`, `building/load.rtu.kw` | `building/updates`, `cellar/co2.vent_gps`, `weather/ambient.temp_f`, `weather/ghi.wm2` |
| ot-sim `io` | each field device | Real-time HELICS federate (no tunable step; ot-sim `start-time`/`end-time`/`real-time` settings) | protocol writes → `<fed>/updates` | `<fed>/<device>.<point>` |

- **Naming.** Device keys follow the phenix `ot-sim` app's convention:
  `<federate>/<device>.<point>`, with writes to the `<federate>/updates`
  endpoint.
- **Written values.** ot-sim forwards whatever a register holds, up to
  6553.5 for a percentage. A federate holds a written setpoint or speed to the
  range that `plant.yaml` gives its tag (`update_ranges` in `helics.json`), as
  a drive or a valve positioner does, and the point reads back the held value.
  A code without units (a PackML command) passes unchanged, and the model
  ignores one it does not know.
- **Explicit subscriptions.** HELICS has no wildcard subscriptions, so
  plantgen enumerates every key.
- **Loop latency.** The process → power → "bus energized" loop carries a
  one-step (1 s) latency by design, because every federate has a non-zero
  period.
- **Broker.** HELICS uses the zmq core on its default broker port.
- **Real-time pacing.** Federates run in HELICS real-time mode, with 1 s lag
  and lead tolerances. In that mode HELICS grants each time request within the
  lag, whether or not the other federates have reached it: a late or lost
  federate holds nobody up, and the others go on with its last values
  ([§15.9](#159-operations)).
- **Initial values.** Each federate publishes its state before the first step,
  so no subscriber starts on HELICS's own defaults (true for a boolean).
- **End time.** The phenix ot-sim app's default HELICS `end-time` is 36000 s
  (10 h). `plant.yaml` sets 604800 s (one week) in full and lite and 86400 s
  in ci.

### 9.3 Models

No mature open-source brewery process simulator exists. The models below are
written as one Python package (`sim/cherrymountain_sim`). It builds on SimPy
and OpenDSSDirect.py. SciPy, the CalebBell `ht` library, and PackMLpy are used
to check the models in the tests. The package has its own helper for the
HELICS federates. It uses neither CoolProp nor pvlib: it has its own EPW
reader, synthetic Denver weather when no EPW file is present
([§8.3](#83-recommendation)), and a constant glycol c_p; where this section
names CoolProp, it is the reference value.

**Mash** (`brewhouse`)

- Strike water temperature: T_w = (0.2/r)·(T_target − T_grain) + T_target,
  with r in qt/lb (the exact derived constant is 0.197). The metric form
  uses 0.41 with r in L/kg. The constant is a ratio of temperature
  differences, so the same formula works in °F or °C.
- Step heating is an energy balance on water plus grain (grain c_p ≈ 0.4 of
  water) with jacket steam duty.
- Conversion uses a two-enzyme lumped kinetic model, following Müller
  (2000) and Brandam et al. (2003):
  - β-amylase peaks around 60–65 °C (140–149 °F) and denatures quickly.
  - α-amylase peaks around 68–72 °C (154–162 °F).
  - Each has Arrhenius activity and first-order thermal deactivation.
  - The model outputs fermentability and the extract-yield curve.
- The empirical multi-parameter starch-hydrolysis model of Saarni, Miller
  and Block (2020), *Beverages* 6(4):60, is used to check the trends with
  temperature and liquor-to-grist ratio.

**Lauter** (`brewhouse`)

- The bed's differential pressure is proportional to the runoff and to how far
  the bed has packed, which grows while the wort runs with the rake up and falls
  while it cuts. The wort has 2 psi of head over the bed, so a bed that nobody
  rakes slows the runoff after about an hour.

**Boil and whirlpool** (`brewhouse`)

- Evaporation: ṁ_evap = (Q_steam − Q_loss)/h_fg, about 10% per hour at the
  80 % steam valve of the boil (8% while the boiler also heats the second
  mash). The recipe's 2,050 L before the boil allows for it.
- Local boiling point: the water saturation temperature at the measured
  ambient pressure plus the boiling-point elevation from dissolved extract
  (about 0.3 K at 16 °P). The code uses the Antoine equation for water
  (A = 8.07131, B = 1730.63, C = 233.426 in mmHg and °C, valid 1–100 °C),
  which stays within 0.1 K of IAPWS-IF97 over the 90–100 °C range that
  matters here, and the ebullioscopic constant K_b = 0.512 K·kg/mol with
  the extract counted as maltose (0.29 K at 16.1 °P). At 83.4 kPa that is
  94.6 °C water and about 94.9 °C wort.
- Bitterness:
  - Tinseth: U = 1.65·0.000125^(G−1) · (1 − e^(−0.04·t))/4.15, and
    IBU = U·(mg/L α-acids added). G is the average kettle gravity during
    the boil (about 1.063 for this recipe), not the OG.
  - Altitude derating multiplies Tinseth's 0.04 min⁻¹ time constant by the
    Arrhenius rate ratio between the local boiling point and 100 °C.
  - That ratio is about 0.69 using Hosom's mIBU temperature function, and
    0.63–0.65 using Malowicki and Shellhammer's activation energy. So
    isomerization is about 31–37% slower.
  - The resulting IBU loss is about 11–13% for 60-minute additions and
    26–31% for 10-minute additions.
  - The whirlpool hop stand uses Hosom's mIBU relative utilization,
    U_rel(T) = 2.39×10¹¹·e^(−9773/T) (T in K), integrated over the
    cooling curve.

**Knockout heat exchanger** (`brewhouse`)

- Counterflow ε-NTU for each stage, checked against `ht` in the tests:
  ε = (1 − e^(−NTU(1−Cr))) / (1 − Cr·e^(−NTU(1−Cr))) for Cr < 1. For
  balanced flow (Cr = 1), ε = NTU/(1 + NTU).
- Stage 1 uses CLT water, whose temperature follows the seasonal Denver
  groundwater curve. Stage 2 uses glycol, and that load is published to
  `utilities`. The glycol flow follows the loop's pump pressure
  (`utilities/glycol.pump_psig`): the stage's full flow down to a quarter of
  the pumps' 45 psig, less below that, and none with the pumps off. The wort then
  leaves as warm as stage 1 left it.

**Fermentation** (`cellar`)

- The de Andrés-Toro et al. (1998) model, with equations and parameters as
  reproduced in Rodman and Gerogiorgis (2016), *Food Bioprod. Process.*
  (open manuscript). Its parameters cover 8–24 °C, and Rodman reports
  validation over more than 200 fermentation campaigns, citing de
  Andrés-Toro et al. (2004).
- **State variables:** lag, active, and dead biomass (X_lag, X_act, X_dead);
  sugar S; ethanol E; ethyl acetate; diacetyl.
- **Temperature dependence:** every rate constant has the form
  p = exp(A + B/T), with T in kelvin.
- **Derived outputs:**
  - CO₂ evolution ≈ 0.955·dE/dt (mass basis, from stoichiometry:
    44.01/46.07).
  - Heat release Q ≈ 586.6 kJ/kg × extract consumed. The literature range
    is 500–590 kJ/kg.
  - Gravity in °P from S and E.
  - ABV from the original gravity and that reading, by Balling's formula, as a
    brewery works it out. The model's own E ends about a point of ABV lower,
    because its ethanol term slows with E and its sugar term does not.
- **Parameter decisions:**
  - *μ_e0's B constant is −1267.24.* Rodman Table 1 prints −12667.24, which
    is a typo: with p = exp(A + B/T) and A = 3.27 it gives μ_e0 ≈ 2×10⁻¹⁸
    h⁻¹ at 15 °C. −1267.24 gives about 0.32 h⁻¹, consistent with the other
    rates. A unit test asserts μ_e0(15 °C) ≈ 0.3 h⁻¹.
  - *The diacetyl production rate k_dc is 1.27672×10⁻⁴ L·g⁻¹·h⁻¹.* Rodman
    Table 2 prints 1.27672×10⁻⁷, a second typo: with it the model peaks
    near 0.001 ppm diacetyl, while the paper's own Fig. 5d peaks near
    1.5 ppm and its Table 4 reports 0.20 and 0.21 ppm at the ethanol
    production time of the 11 °C and 13 °C isothermal runs. The 10⁻⁴ value
    (de Andrés-Toro's) reproduces both (0.21 and 0.22 ppm), and the Table 4
    test checks it. The consumption rate k_dm = 1.13864×10⁻³ is as printed.
  - The model was fitted to lager fermentations. For this ale the rates are
    taken 6.5 K below the beer's temperature, limited to the model's 8–24 °C,
    with an ale pitch of 2.5 g/L. Attenuation from 16.1 °P to about 3 °P then
    takes 5 to 6 days at a constant 66, 68, or 70 °F
    (`test_ale_attenuation_timing`). A step from 66 to 70 °F in the middle kills
    so much of the yeast that the model stops near 4 °P; the free rise of a real
    tank is slow enough to avoid that. Above 40 °C the yeast dies.
  - *A second brew blends into the first* by volume: heat, sugar, yeast,
    ethanol, and age. Blending alone leaves the batch short, because on the 48×
    clock the first brew is a week old when the second arrives
    ([§9.4](#94-time-and-initial-state)).
- **Hop creep:** a first-order sugar source after dry hopping,
  dS/dt += k_hc(T)·dose·D_remaining, tuned to give 0.2–0.5 °P of extra
  attenuation over 3–5 days. No published rate constant was found, so the value is
  tuned, and it agrees with what is published: a dry-hopped beer lost 0.5 °P of
  apparent extract in 9 days (the Brewers Association's brief, Table 1), and most of
  the dextrins go in the first 48 hours (Oregon State University; 62 % of them here,
  at 66 °F). The rise in CO₂ and pressure is small, about a quarter of what the same
  sugar gives earlier: near terminal gravity the model's own ethanol term
  f = 1 − E/(0.5·S₀) is about 0.1, and it holds for the hops' sugar too. The
  hops add almost no diacetyl. A dose of the doser is the recipe's: 60 lb in its
  60 s, 2 lb/bbl of a full fermenter, into the vessel whose hop valve is open. A
  half-full one gets the same hops and twice the concentration.
- **Jackets:** each zone follows m·c_p·dT/dt = Q_ferm − U·A·(T − T_gly)·u_valve,
  with a jacket U of about 150–400 W/m²K. Silveira and Razuk calculate 201 to
  233 W/m²K for a cylindroconical fermenter, where the beer's own film (288 W/m²K)
  is the limit. The heat a jacket takes follows
  the glycol's flow, min(√(P/45 psig)/0.5, 1) of the full amount: all of it down to
  a quarter of the pump's design pressure, and none with the pumps off. The sum
  over the fermenters and the bright tanks is the cellar's load on the chiller.

**Carbonation** (`cellar`)

- Equilibrium volumes come from the ASBC/Zahm-Nagel relationship, as a
  common empirical fit in psig and °F:
  P = −16.6999 − 0.0101059·T + 0.00116512·T² + 0.173354·T·V + 4.24267·V
  − 0.0684226·V².
- This fit is in sea-level gauge pressure. CherryMountain adds the ambient
  pressure difference (14.7 − 12.1 = 2.6 psi):
  - 2.6 vol at 34 °F ≈ 10.2 psig at sea level ≈ **12.8 psig gauge on site**.
  - Who made the fit was not found, but it reproduces Zahm and Nagel's own chart:
    within 0.04 volumes from 32 to 45 °F and 5 to 25 psig (216 values). The tests
    check it against rows of that chart, and against Henry's law
    (k_H(298 K) ≈ 0.034 mol·kg⁻¹·bar⁻¹, with van 't Hoff temperature
    dependence), which agrees within 6 %.

**Relief valves** (`cellar`, `sim/cherrymountain_sim/relief.py`)

- Every FV and BBT has a pop-action PSV: it lifts when the head reaches
  15 psig, vents at most its rated 25 g/s (the BBT's worst credible inflow,
  the stone fully open plus the serving regulator, is about 11.4 g/s), and
  reseats once the head is down to 13.5 psig. That blowdown, 1.5 psi, is inside what
  ASME Section VIII allows a valve with an adjustable one when it is certified: 5 % of
  set or 3 psi, whichever is greater (UG-131(c)(3)). A lift shorter than a step
  still shows as lifted for that step.
- The vented CO₂ goes into the cellar room, so the building federate's CO₂
  balance and the [§6.7](#67-cellar-co2-life-safety-interlock) interlock see
  it. A spunding setpoint above the MAWP on an active FV (the tag's range ends
  at 40 psia, 27.9 psig) makes the PSV lift every few minutes; a stone forced
  open on a BBT lifts it within the hour.

**Glycol plant** (`utilities`)

- Reservoir energy balance: m·c_p·dT/dt = ΣQ_jackets + Q_HX2 + Q_pump + Q_room
  − Q_chiller. Q_pump is what the glycol pumps draw, 2.2 kW at full speed and with
  the cube of the speed below it. Q_room is what the reservoir and about 150 m of
  insulated piping take from the cellar's air, 100 W for each kelvin (2.2 kW at
  68 °F): they stand indoors, so the weather does not change it.
- The chiller's compressors and its refrigerant detector are in the mechanical room,
  and its air-cooled condenser is outdoors, so its capacity and COP depend on the
  outdoor temperature. The COP is 2.2 at 95 °F, with 0.045 more for each °F of cooler air,
  up to 3.8 ([§5.4](#54-energy-benchmarks-used-to-check-the-loads)). Glycol uses a
  constant c_p of 3.8 kJ/(kg·K). CoolProp's `INCOMP::MPG[0.35]` gives about
  3.75 at 28 °F.
- The return temperature is the supply's plus the users' heat over the flow that
  took it up. With the pumps stopped the glycol stands in the line and the
  reading stays.
- The OEM staging logic runs in the `utilities` federate, because the
  `glycol-chiller` points expose stage status, not stage commands.

**Steam, air, CO₂, RO, wastewater, CIP** (`utilities`)

- Lumped first-order models with tank volumes, mass balances, and
  pH/conductivity mixing.
- The neutralization tank is on the plant's drains and on the MSB: without
  that bus the dosing pumps stop and the discharge valve closes. What does not
  fit in a full tank spills, with its share of the acid or caustic, and is on
  record.
- The RO skid makes 10 gal/min while it runs. It fills a 1,000 gal permeate tank
  and runs on the level of it, on below 80 % and off at 95 %. The cold liquor tank
  takes up to 30 gal/min from the tank, and once that is empty only what the skid
  makes: nothing while the skid stands. A double-brew day takes about 1,250 to
  1,450 gal with the PLCs in control and 1,400 to 1,700 gal with the built-in
  operator, so the skid runs for 2 to 3 hours of it.
- CIP is a sequence model with temperature, conductivity, and flow, driven
  by PLC commands. The caustic comes from a tank that steam holds at 80 °C, so
  the supply takes its temperature in about 3 minutes. With the steam valve
  shut or the boiler out it does not get there, and the wash is not verified.
  Rinse water and acid come at room temperature, 20 °C.

**Bottling** (`packaging`)

- A SimPy model stepped at 1 s inside the federate.
- Each machine has a PackML state machine, a nominal rate, MTBF/MTTR jam
  distributions, and accumulation buffers. The time to the next jam is running
  time, so a line that stands does not jam. The state machine is a custom
  synchronous implementation that uses PackMLpy's transition table.
- The filler and the keg filler take BBT pressure and the CO₂ header's pressure
  as inputs, and every machine takes the compressed air's. The keg washer has a
  20 gal (75 L) hot water tank that its heater warms and each keg cools. Makers give
  15 gal (Ss Brewtech), 20 gal (Lawson Kegs), and 23 gal (Premier Stainless) for the
  caustic tank of such a washer. That a keg takes 4 L of it is an assumption.
- Produces bottle and case counts, rejects, and state times for OEE.

**Power** (`power`)

- OpenDSS via OpenDSSDirect.py, based on ot-sim's OpenDSS federate example
  (`testing/e2e/helics/opendss-federate.py` in patsec/ot-sim).
- 480 V three-phase circuit with a Vsource at 12.47 kV behind T-1.
- Loads are `Load` elements with kW from the other federates.
- PV is a `PVSystem` with irradiance from `weather`. The BESS is a
  `Storage` element with state of charge.
- Breakers and the ATS are switchable `Line` elements (`switch=yes`).
- **Genset:** a second `Vsource` on the EP-1 island bus, enabled only while
  the genset carries EP-1. OpenDSS needs a source element in every island, so
  this is a modeling convention.
- Bus energization comes from the breaker and ATS logic, not from OpenDSS:
  elements on a de-energized bus are disabled before each solve.

**Building** (`building`)

- The [§8.3](#83-recommendation) RC and CO₂ models, with solar gains from the
  weather federate's irradiance.

### 9.4 Time and initial state

- **Time scale.** The brewhouse, packaging, building, and power run in
  real time. A double-brew day takes about 11.5 h of wall time (about 8.2 h
  with the built-in operator, [§3.1](#31-site-and-capacity)), and no setting
  shortens it. Fermentation kinetics run with a
  configurable compression factor (default 48×, so 1 simulated day takes
  30 minutes). A full primary fermentation shows in about 2.5–3 hours. The
  crash starts about 5 hours in (kinetic day 10), and because tank cooling
  runs in real time it takes about 8 more hours to reach 34 °F
  ([§6.3](#63-areas-equipment-and-control-strategies)).
- **Time-base rules (compression must not distort coupled physics):**
  - *Kinetic state is compressed.* Sugar, ethanol, biomass, and diacetyl
    advance 48× faster.
  - *Exported fluxes are real-time-equivalent.* The cellar federate
    publishes CO₂ release (g/s), fermentation heat, and the resulting
    jacket, glycol, and electrical loads at the real-world rate for the
    tank's current fermentation state, not the compressed rate.
  - Without this rule, a compressed CO₂ release would be about 48× too
    high: about 20 g/s per FV and more than 20,000 ppm in the cellar, from
    fermentation alone. Fermentation heat would be about 30 kW per FV
    against a 53 kW chiller.
  - *Tank thermal and fluid dynamics run in real time.* PLC temperature
    control, valve behavior, and alarm delays (for example the 15-minute
    deviation alarm) stay in wall time.
  - *Recipe-time logic follows the fermentation.* plc-cellar's profile
    stages are keyed to gravity (the density meter), and its diacetyl rest
    is a plant-time timer sized by hand for the compression (`KC01.SP`,
    180 minutes for 144 h at 48×,
    [§6.3](#63-areas-equipment-and-control-strategies)); the cellar
    autopilot stages on kinetic hours since pitch. `cellar/clock.sim_hours`
    (`CEL.CLK.KI01.PV`) is published for the HMI only: neither plc-cellar
    nor the FUXA batch engine reads it.
  - *A fermenter that waits for its second brew runs in real time.* The two
    knockouts of a brew day are 3.4 h (the brewhouse autopilot) to 5.7 h
    (plc-brewhouse) apart, a week or more on the 48× clock: the first brew would
    be finished beer when the second arrives. So the kinetics of the knockout
    target run at 1× until the vessel is full, or until 2 h after the last wort
    if it has had two brews or none is left in the brewhouse, and at most until
    12 h after its first wort.
    A double batch then ends at the strength of one proper batch, with the
    autopilot and with plc-cellar in control (`test_cellar_flow.py`,
    `test_plc_cellar.py`).
- **Where the wort goes.** Into the fermenter whose knockout inlet is open. The
  batch engine selects it, and plc-cellar opens it ([§6.6](#66-cross-system-interactions)).
  With no PLC the built-in operator opens one, by the engine's order: the fermenter
  that is being filled, else the lowest-numbered one that is empty, cleaned, and off
  the CIP line. With every inlet shut, the knockout pump moves nothing and the wort
  stays in the kettle (`cellar/knockout.path_open`). A fermenter takes two brews (`brews_per_fv`); a third goes to the next
  one, although two leave the vessel just short of full. Wort after a hold in a
  knockout is the same brew. A brew arrives at the knockout's temperature and at
  the kettle's strength. Wort that finds no room goes to the drain, and the
  ground truth counts it (`knockout_lost_bbl`).
- **Staggered initial state.** The plant starts mid-production, so every
  phase is visible within the first two hours of `experiment start`:

| Vessel | Initial state |
|---|---|
| FV-101 | Clean and empty, so its knockout inlet can open: the vessel for today's knockouts (brew day starts 05:00 sim-time) |
| FV-102 | Fermentation day 2 (about 13 °P, active CO₂) |
| FV-103 | Day 5 (about 3.5 °P), dry hop in progress (hop creep) |
| FV-104 | Day 11 (about 3.3 °P, 49 g/L ethanol), cold crash ramping to 34 °F |
| BBT-201 | Carbonating to 2.6 vol |
| BBT-202 | On line to the filler, 70 % full (the packaging shift starts at 06:00, 90 minutes after the default start). At the fleet's brewpub, 12 % full (`initial_state` in `topology/plant/sites.yaml`; [§9.6](#96-implementation-status-and-validation)) |

- **Clock.** The default simulation clock starts on a summer weekday at
  04:30 local time, ahead of the 05:00 brew start.
  - Summer demand rates apply immediately.
  - The on-peak energy window (16:00–21:00 in summer) arrives after about 11.5 h
    of wall time.
  - `clock.start` in the variant's `clock` block of `plant.yaml` sets another
    start time. For example, 14:30 gives a BESS peak-shaving demo with on-peak
    arriving in 90 minutes. It needs the plant's UTC offset on that date
    (`2026-07-15T14:30:00-06:00`), which is the time zone of the whole run.
  - `clock.speedup` beside it moves the calendar faster: the tariff windows, the
    shifts, the weather, and the sun. The process keeps its own pace, so a
    brew that starts at 05:00 ends later in the simulated day.
  - Neither is a scenario setting. After a change, run plantgen and `sync.py`
    again ([§12.6](#126-plant-tag-database)).

### 9.5 Scenario events and ground truth

- **Event API.** The weather federate on `sim-ctl` serves a small HTTP API. It
  binds `127.0.0.1:8081`, so it is reached only through the autotunnel's cc
  tunnel, not over the MGMT plane. (8080 is taken: the helics app starts the
  root broker on `sim-ctl` with its web server there.) The `ci` variant has no event API. The
  SCORCH `plantevent` component calls it to inject operational events:
  - start a batch, and take back the brews of it that have not started
    (`withdraw-batch`)
  - open the utility breaker (outage)
  - fail a chiller compressor
  - release CO₂ in the cellar
  - jam the labeler
  - step the outside temperature
  - exercise the genset under load (`genset-exercise`), and swing the CIP
    panel (`cip-panel`)
  - leak CO₂ at the bulk tank, the filler, or the draft system (`co2-leak`),
    and fail or restore the gas-detection panel or its standby battery
    (`gas-detection`)
  - leak, repair, or recharge the chiller's refrigerant (`refrigerant-leak`)
  - start or clear a BESS cell thermal event (`bess-thermal`)

  The weather federate forwards each event to the owning federate's `updates`
  endpoint. `GET /api/v1/health` says whether the plant runs: `starting` before
  the first step, `ok`, `stalled` when the weather federate itself has stopped
  stepping, and `degraded`, with the names, while a federate has sent nothing
  for more than three of its periods and 10 s. The API also serves
  `GET /api/v1/kpis` (batches, bottles, energy,
  demand, and the compliance figures of [§18A](#18a-regulatory-and-standards-context):
  TTB barrels, mean fill and under-fill rejects, inhibited wastewater
  discharges, verified and unverified CIP washes, genset hours and test hours),
  which the `cherrymountain` app reads, and `GET /api/v1/state`, the
  ground-truth snapshot for the white cell's 3D view
  ([§15.10](#1510-white-cell-3d-view-cm-viz)). Both are built from the weather
  federate's subscriptions, which plantgen derives from `plant.yaml`
  `snapshot`. A KPI that no federate of the plant publishes is `null` and not 0:
  the energy, the demand, and the genset hours at a site without on-site power, and
  the packaging figures at one without a packaging line. The API rejects an event
  with a 400 when the plant cannot use it: a parameter that the event does not take, a
  vessel, machine, or CIP circuit that the variant does not have, an event whose
  federate the plant does not run (`utility-breaker` at a site without on-site
  power), or a `duration` that is not a number
  (a boolean counts as not a number), not positive (0 is allowed for
  `weather-step`, where it holds the step), or longer than 24 hours. It answers
  503 when the federate that owns the event has gone silent, because the event
  would be lost. A federate
  that still receives a bad event or message logs it and drops it, and keeps
  stepping.
- **Ground truth.** Each federate writes its true state every 10 federate
  seconds to an
  in-experiment OpenSearch node on `sim-ctl` (indexes
  `cherrymountain-truth-<federate>-<date>`) over MGMT. A document's
  `@timestamp` is the wall clock, so it lines up with Malcolm and Wazuh, and
  `sim_time` beside it is the simulated time. A document holds the values the
  federate published in that step, sensor noise included, and the noise-free
  state of its model. Documents that OpenSearch cannot take yet are kept and
  sent again, at most 10,000 for each federate. Grafana on `sim-ctl` shows the
  white-cell view. Users reach both, and the event API, through
  `phenix/startup-autotunnel` port forwards ([§15.3](#153-topology-modules-and-variants)).
  ot-sim's own `ground-truth-module` is **not** used: it posts one document
  per point per second from every device (about 28 million a day in the full
  plant) into sim-ctl's 16 GB disk, and nothing reads them.
- **Events in the ground truth.** Each scenario event has documents of its own:
  one from the weather federate when the API accepts it (`event.state`
  `accepted`), and one from the federate that owns it, when it changes the
  model (`applied`) or cannot use the event (`dropped`). The dashboard's event
  panel lists them. An event that was accepted and has no second document did
  not reach its federate.
- **Truth no device measures.** The cellar federate publishes, per vessel,
  `cellar/<unit>.level_pct` (FVs: the fill, which has no transmitter),
  `spund_gps`, `psv_gps`, and `leak_gps` (plant.yaml `unit_outputs`); the
  BBTs' level is their `LT01` point. No ot-sim device subscribes to them.
- **Separation.** Ground truth is deliberately separate from the blue team's
  Malcolm view, so exercises can compare "what happened" with "what was
  observed".
- **Synthetic data.** No public fermentation time-series dataset exists, so
  the cellar federate's curves (in the ground truth) are the range's own. An
  export in the Fermentrack/iSpindel CSV schema (`log_time, beer_temp,
  gravity`), so standard tools can read them, is not built.

### 9.6 Implementation status and validation

`sim/cherrymountain_sim` has seven federates: weather (with the event API),
brewhouse, cellar (with the bright tanks), utilities, packaging (PackML),
power (OpenDSS, the tariff, and the BESS and genset), and building. It also has
a ground-truth writer and an offline harness (`cherrymountain-local`) that runs
every federate without HELICS. `sim/tests/test_helics.py` runs the federates as
processes under a real HELICS 3.6.1 broker: the start and the end of a
federation, SIGTERM, a lost federate that comes back, and a lost broker.
`sim/tests/test_federation.py` runs them with `cm-federation`, which forms the federation
again ([§15.9](#159-operations)). The tests in `sim/` and
`topology/tools/plantgen/` (both run in CI) check the models against hand calculations and published
values:

| Check | Result |
|---|---|
| Wort boiling point | 94.94 °C |
| Lager fermentation (Rodman Table 4, 11 / 13 °C) | 50.5 / 56.8 g/L ethanol; diacetyl 0.21 / 0.22 ppm (published 0.20 / 0.21) |
| Strike water (Palmer) | 165.1 °F |
| Tinseth reference | 20.73 IBU |
| Altitude derate | 0.698 / 0.643 (Hosom / Malowicki) |
| Fire of the Phenix | 68.0 IBU on site, 74.9 IBU at sea level |
| Wort (compiled plc-brewhouse and the FUXA engine) | 2,050 L at 14.4 °P before the boil, 1,830 to 1,840 L at 16.0 to 16.1 °P after it (recipe: 16.1 °P); the water and the extract of a brew day are accounted for |
| HX ε | 0.870 |
| Zahm-Nagel | 12.8 psig on site; Henry's law within 6 % |
| Feeder voltages | ANSI C84.1 Range A up to 336 kW: 0.980 pu at the MSB and 0.968 pu at LP-1 there with no battery, and 0.983 pu at the MSB with the battery at its 100 kW |
| BESS | Holds the import at about 170 kW, 10 kW under the 180 kW target |
| Genset | Carries EP-1 at 10 s |
| Peak shaving | $19,796 per 50 kW-year |
| PackML | Matches PackMLpy's table; 5000-command fuzz |
| Cellar CO₂ | 2627 ppm steady state at 1 g/s (3415 ppm at the highest sensor, below the purge stop); tiers clear 10 % below their limit |
| Relief valves | A 30 psig spunding setpoint holds FV-102 between 13.5 and 15.5 psig with repeated lifts, all vented gas reaching the room; a forced stone lifts the BBT PSV; normal carbonation peaks at 25.4 psia (13.3 psig) at 2.6 vol and 25.6 psia at 2.8 and 3.0 vol over 6 h, never over the 26.1 psia alarm and with no lift (`test_relief.py`) |
| KPI API | After 2.5 h offline (an hour into the shift): 1,447 bottles, 19 kegs, 247 kWh, 39 kW demand, 13.9 TTB barrels, 12.04 fl oz mean fill |
| Genset exercise (NFPA 110, 40 CFR 60.4211(f)) | With every EP-1 load set to its rating, a remote start runs 37 kW for 40 min and is logged as an exercise that met 30 min at 30 % of nameplate; the 23 kW EP-1 draws on average in the weekly exercise do not until a 40 kW load bank is added; an outage during a test is logged as an emergency run; test hours accrue against the 100 h/yr cap |
| Wastewater discharge record (40 CFR 403.5, POTW permit) | A pH 12 caustic slug with the discharge valve commanded is inhibited (120 s inhibited, 1 event), and so is one that is due although the controller has dropped its command; the discharge that follows stays inside 6.0–9.0; hourly samples accumulate; an inhibit across midnight is on both days' records and once in the KPI, which counts the run |
| CIP verification record | A six-step wash run by the compiled plc-utilities reaches 174 °F and is verified, three times in a row, with 187 s of contact with the caustic and 187 s with the sanitizer (the limits are 150 and 120 s: [§6.3](#63-areas-equipment-and-control-strategies)); a wash that is held for 30 min in its caustic, paused by a transfer in its sanitizer, or loses MCC-1 for 5 min has one record, which is verified when the wash is done; one that is aborted, in a hold or out of it, or stands for an hour has one that is not; the same wash with the boiler tripped, or the steam valve stuck shut, alarms in the caustic step and is not verified; a wash that stops after its caustic and a 2 min rinse are logged and not verified |
| Fill level (NIST HB 133 Table 2-6, 27 CFR 25.142(d)) | About 4,700 bottles in a shift: rejects below 11.5 fl oz under 1 %, lot mean at or above 12 fl oz, quarterly barrel-equivalent variance inside 0.5 %, packaged barrels per the 25.158 case table |
| 24 h offline run | 2 brews, 4,758 bottles and 27 kegs, 170 kW billed peak; the shift's order was filled at 08:53, and the line waited 0.1 h for beer |
| 3.5 days offline, in July and in January | A day without a brew takes 696 and 640 kWh, a double-brew day with its packaging shift 711 and 709 kWh more; billed peak 170 kW in both ([§7.2](#72-loads-notional-checked-against-54)) |
| 24 h under HELICS (3.6.1; the seven federates and a broker, each a process, on one machine; `--no-realtime`, so the day took 100 minutes; the building federate at 1 s) | All seven stepped to the end and exited with 0; no federate went silent; memory flat at 47 to 52 MB each (power 84 MB); 2 brews, 8,313 bottles, 166 kegs, 218 kW peak (the demand target was 250 kW then, and a packaging shift had no order), the bottles and kegs exactly as in an offline run of the same day. It says nothing about the real-time pacing or the ot-sim devices |

The IBU check uses the published Tinseth formula; Brewtarget itself was not
run.

**Implementation notes** (behavior the sections above do not spell out):

- Chiller staging, the BAS interlocks, and the PV site limit live in the
  federates, not in ot-sim `logic` blocks ([§12.3](#123-ot-sim-field-devices)).
- **Who starts a brew day.** The 05:00 schedule on brew days and the
  `start-batch` event are requests for brews. While the brewhouse autopilot
  drives, they queue brews in it. While plc-brewhouse drives, they raise the
  brewhouse panel's request counter (`panel.requests`, a rio-brewhouse input
  that reaches FUXA as `BH.BATCH.XI02.REQUESTS`); the FUXA batch engine queues
  each new count and writes the count it has taken back
  (`BH.BATCH.XC02.ACCEPTED`, which the PLC forwards to the panel as
  `panel.accepted`). Both counters are 16-bit and wrap, so a lost update
  repeats nothing. A request nobody accepts (scada-fuxa is down) stays at the
  panel, is logged once after five minutes, shows as `batch.panel.pending` in
  the ground truth, is not adopted by the autopilot, and is taken by the engine
  when it returns. The other way round, a PLC that has driven for 15 minutes gets
  the autopilot's brews: those still queued or at the mill go to the panel, so a
  plc-brewhouse that comes up after 05:00 still has its brew day.
  `sim/tests/test_brewhouse_control_path.py` runs the compiled
  plc-brewhouse and plc-cellar, the brewhouse and cellar federates, and the engine
  script under Node, and brews a double-brew day (about 11.5 simulated hours) from a
  `start-batch` event and from the schedule alone. In another brew plc-cellar
  restarts, stops, and finds the CIP line on the vessel, all in the middle of the
  knockout: the wort waits in the kettle each time, and all of it ends in FV-101.
- **Who takes a brew day back.** The `withdraw-batch` event names the `batch_id` of
  a `start-batch` event and takes back its brews that have not started. In the
  autopilot they leave its queue. At the panel a second 16-bit counter goes up
  (`panel.withdrawn`, `BH.BATCH.XI04.WITHDRAWN`), and the engine takes as many brews off
  its queue, six seconds later, so that a request always arrives before its withdrawal.
  The federate counts a brew of the engine as started when its grist is in the case,
  because the engine's queue has no path back to it. A brew that has started is
  finished and not aborted. In ISA-88 an Abort is for an abnormal end: here it would dump
  a brew of 15 bbl, take the brews of everybody else off the queue, and leave the
  brewhouse in Aborted, where it refuses each start until somebody presses Reset. Who
  wants that can still press Abort and Reset. Limits: a brew that somebody starts at the
  Batch view counts against the request in front of it, and an Abort empties the queue
  unseen by the federate, so a withdrawal after it takes as many brews of the next
  request. Withdraw before you request again.
- With plc-packaging in control, the line still needs somebody to start it:
  the PLC relays a line command and gives none of its own. The packaging
  federate's line operator does it at the operator panel at the filler
  (`PKG.PANEL.HS01.PV`, an input of rio-packaging that holds the PackML code of
  the button being pressed). The operator presses Reset and Start when the
  shift starts (06:00 on weekdays) and there is beer on line, Stop when the
  shift's order is filled ([§6.3](#63-areas-equipment-and-control-strategies)) or
  the shift ends (14:30), and Clear, Reset, and Start again when the line has stood stopped or aborted for two
  minutes during the shift (sim setting `operator_react_s`; 0 turns that off).
  plc-packaging takes a press as one line command, the same as one from the
  HMI. A line in Hold is left alone, and so is a line somebody started outside
  the shift. A Stop written from the HMI or by an attacker during the shift
  therefore lasts about two minutes; a Hold lasts until an Unhold.
- The cellar crew (`sim/cherrymountain_sim/crew.py`) does the hand work that
  moves beer, whoever controls the cellar, because no PLC point does it. It
  racks a fermenter into BBT-201 once the beer is 264 kinetic hours old and at
  or below 40 °F, leaves 7 % behind as yeast and trub, dumps that, and cleans
  the fermenter (45 minutes). It moves BBT-201's beer into BBT-202 once it is
  bright (2.4 vol, 38 °F or colder) and BBT-202 is down to 10 %, and cleans
  BBT-201. What does not fit into BBT-202 goes over as soon as it does, because
  nothing is racked into a tank that still holds beer. A transfer takes 10 minutes to
  set up and runs at 30 gal/min with the transfer pump, fed from MCC-1, in Hand at its
  starter: plc-cellar gives the pump no
  command, permits it ([§6.6](#66-cross-system-interactions)), and reads its run
  feedback as a transfer in progress, which withdraws
  the CIP permit. A crew whose pump is not permitted waits 10 minutes at it, takes
  the hoses off, and tries that transfer again after half an hour
  (`crew.refused_transfers` in the ground truth). They touch no vessel that has the
  CIP line on it, and stop cleaning one that gets it. The one exception is a bright
  tank that is down to 6 %: they open its drain and blow its head down, in 10
  minutes, because plc-utilities washes no tank that is not empty and vented. With
  the crew switched off nobody does it.
  A wash that is verified leaves the vessel clean, and one that was cut short leaves
  it to the crew. The tanks keep the roles plc-cellar gives them: BBT-201
  conditions, BBT-202 serves and is topped up with the same beer. The crew
  never changes a setpoint, so it racks only what has been crashed: by the
  built-in operator, or by plc-cellar's fermentation profile
  ([§6.3](#63-areas-equipment-and-control-strategies)).
- The brewpub of the fleet (`fc`) has no packaging federate, so nobody would draw
  beer there. Its cellar gets a constant draw of 0.18 gal/min instead, day and night,
  for the taps and the kegs that the pub fills by hand (`input_defaults` in
  `topology/plant/sites.yaml`, with the calculation). That is what two double brews a
  week give, and 5 % more, so the stock in the cellar goes down slowly and each of the
  two brew days finds an empty fermenter. The pub's BBT-202 starts 12 % full. With the
  70 % of the whole plant, the taps poured for two days before the crew could free a
  fermenter: two brews that a `start-batch` added at 06:00 on the first day waited for
  43 h, and after a start on a Monday the first Wednesday's brews waited for 6 h. Run
  offline with 12 %, none of them waits, and neither does any brew in three weeks from
  the default start. An extra batch on the first or the second day still delays
  Wednesday's brews, by 35 h after a start on a Monday and by 11 h after one on a
  Sunday: the taps need almost three days for a full tank.
- The filler's supply is the beer line (`cellar/beer.supply_psia`): the head of
  the bright tank whose outlet is open and that holds beer, and 0 otherwise. The
  bowl's own pressure (`PKG.FILLER.PT01.PV`, absolute) reads the air, 12.1 psia, with
  the product valve shut. A filler without product holds on its low bowl and
  unholds when a tank is on line again, and the keg filler does the same. Both
  also hold while the CO₂ header is under 25 psig, which the manual of a filler of
  this size (Meheen M4 and M6, 24 and 36 bottles a minute) asks for at the machine.
  The filler holds while the compressed air is under 90 psig, and every other
  machine while it is under 60 (stop reason 25). The data sheets of two makers ask
  for the 90 (Wild Goose Meheen, and ABE's LinCan). A keg washer's valves need
  60 (Premier Stainless). In the simulation, only these machines follow the air
  pressure: the valves of the brewhouse and the cellar move without it, although the
  text of the low-air alarm names them. The header's own low alarm is at 90. The low-bowl switch
  (`PKG.FILLER.LSL01.PV`) reads the beer line and the bowl, whatever else holds
  the filler, so its alarm comes with a lost supply and not with a jam. BBT-202's
  low-level switch (`cellar/beer.tank_empty`) makes at 6 %, above the 5 % at which
  plc-cellar shuts the outlet: with it made, the lost supply is a wait for beer and
  not an alarm ([§6.5](#65-alarm-philosophy-isa-182)).
- **A PLC that stops writes 0 to every output.** OpenPLC v4.3.2 does it on a
  `stop-plc`, on a program upload (the PLC is stopped before the compile and
  stays stopped until it is started), on an orderly end of the service, and
  after a watchdog fault: it sets every `%Q` to 0 and gives the plugins 500 ms
  to send that (`plc_state_manager.cpp`, `plc_outputs_off`; seen in Docker with
  `tests/integration/plc_zips.py`). A PLC that loses its power or its network,
  or whose runtime crashes, sends nothing, and its last commands stay
  ([§12.1](#121-openplc-v4-runtime-v3-fallback)). What the 0s do, from the
  simulation:

  | PLC | When its outputs go to 0 |
  |---|---|
  | plc-brewhouse | Steam, pumps, and valves close and the phase in progress stops where it is |
  | plc-cellar | The knockout inlets shut and the wort of a knockout waits in the kettle, a transfer stops, the glycol valves shut, carbonation and the hop-port purges stop, BBT-202's outlet shuts and the filler loses its beer, and the spunding valves shut (a setpoint of 0 psia means closed), so a sealed tank keeps its head and a fermenting one vents through its relief valve |
  | plc-packaging | The machines' speed setpoints read 0 and the line stops |
  | plc-utilities | The glycol pumps, chillers, boiler, and air compressor stop and the bulk CO₂ valve closes: the CO₂ header is empty in a minute, and in 290 s the steam falls from 13 to 9.5 psig and the air from 110 to 66 psig |
  | plc-power | No breaker moves, because 0 is "no trip" ([§7.3](#73-power-control-plc-power)). The PV limit reads 0 %, so the PV stops, and the battery goes off line. Nobody takes over: that lasts until plc-power runs again |
- Built-in operators (the `autopilot` setting) run the brewhouse, cellar,
  utilities, and packaging while no PLC is writing. They hand over on the first write
  and take control back after 300 federate seconds without one (a stopped
  PLC, or a one-off write from another host); the brewhouse's goes on with the
  brew it finds in the vessels, and mills again for one that it had not mashed
  in. An OpenPLC that stops writes 0 to its outputs, so the packaging operator
  also puts the machines' speeds back. The hand-over relies on a running PLC's
  writes reaching the federate continuously, which both halves do according to
  their source: OpenPLC v4.3.2's `modbus_master` plugin writes every write point
  (FC 15/16) every cycle it is due, with no change detection
  (`modbus_master_plugin.py`; `plant.yaml` `poll_ms` sets the cycle: 100 ms
  on plc-brewhouse, plc-cellar, and plc-packaging, 250 ms on plc-utilities
  and plc-power), and ot-sim
  `15ce846f` pushes an update for every Modbus write request, changed or not,
  which its io module sends to the federate's endpoint at the next step. So no
  PLC heartbeat tag is needed; a VM run must still confirm it. The power and
  building federates follow a point's last write and otherwise their own
  controller. The cellar's autopilot (sim setting `autopilot`, the same
  hand-off) runs the recipe profile by kinetic hours since pitch: 66 °F, then
  70 °F with the spunding valve sealed from day 4, then a 34 °F crash from day
  10; it holds the bright tanks at 34 °F and carbonates them toward 2.6 vol
  only while the CO₂ relay is healthy ([§6.7](#67-cellar-co2-life-safety-interlock)).
  It keeps BBT-201's outlet closed and BBT-202's open while that tank holds more
  than 5 %, as plc-cellar does. It opens the knockout inlets and permits the
  transfer pump by plc-cellar's rules, but it knows no entry permits, which are
  plc-cellar's.
- The hop doser serves the fermenter whose hop valve is open. Its purge draws
  50 standard L/min from the CO₂ supply into the room (150 L in 3 minutes, which adds
  less than 200 ppm to the cellar). A dose with every hop valve shut
  leaves the hops in the doser. FV-103 has had its dose at the start. Nobody but
  the operator orders one: neither the built-in operator nor plc-cellar's profile
  dry-hops the brews of a run.
- The live kettle IBU keeps rising after the boil: about 44 at its end, 74 at the
  end of the whirlpool stand, and 93 when the last of the wort leaves the kettle,
  above the recipe's 68 IBU stand-only estimate.
- Beyond the sketch of [§12.6](#126-plant-tag-database), the `plant.yaml`
  schema has signed `int16` points, `written_by` holding registers and coils, alarm
  kinds `highhigh`, `lowlow`, and `state`, ISA-18.2 `suppress` bits, PACKML
  tags, and NTP role defaults.
- The FUXA tags for OPC UA and S7 points have `address: null`. The
  `cherrymountain` app resolves them from the compiled program's
  `debug_map.json` ([§12.1](#121-openplc-v4-runtime-v3-fallback)).
- The compliance records of [§18A](#18a-regulatory-and-standards-context)
  (the genset test log, the wastewater discharge record, the CIP verification
  records, the fill statistics and TTB barrels) live in the federates and ride
  in the ground-truth documents. Their headline figures are federate outputs
  (no tags, no FUXA change) that the KPI API carries; the filler's
  `ProdDefectiveCount` comes from the fill model. The SCORCH `plantevent`
  component posts the `genset-exercise` and `cip-panel` events.
- The peer reads of `plc-cellar` by `plc-utilities` are generated by
  plantgen: tags with `peer:` land at `%IX120.0` up through an FC1 device in
  plc-utilities' `modbus_master.json` that reads 0 when plc-cellar is
  unreachable.

**Remaining:** the ot-sim `logic` blocks of
[§12.3](#123-ot-sim-field-devices), a 24 h HELICS soak in real time with the
ot-sim I/O modules, and any run on a VM
([FUTURE_WORK.md](FUTURE_WORK.md)).

## 10. Network architecture

### 10.1 Zones and conduits (Purdue model / ISA/IEC 62443)

```mermaid
flowchart TB
  subgraph L5["Internet (ShadeCast Cable)"]
    ISP["isp-rtr"]
    TRAFFIC["inet-traffic"]
    subgraph VEN["Ridgeline Process Controls (vendor)"]
      VWS["vendor-ws"]
    end
    subgraph UTL["Summit Valley Power"]
      URTR["util-rtr"]
      DERMS["utility-derms"]
    end
  end
  subgraph L4["Enterprise (CORP)"]
    CWS["corp-ws"]
  end
  FWEDGE{{"fw-edge"}}
  subgraph L35["IT/OT DMZ"]
    direction TB
    VPN["dmz-vpn (WireGuard)"]
    JUMP["dmz-jump (Guacamole)"]
    VPN ~~~ JUMP
  end
  FWOT{{"fw-ot"}}
  subgraph L3["Site operations (OPS)"]
    direction TB
    FUXA["scada-fuxa"]
    HIST["historian"]
    EWS["ews"]
    SVC["ot-svc<br/>(OPS BBMD)"]
    FUXA ~~~ HIST ~~~ EWS ~~~ SVC
  end
  subgraph L2["Supervisory (HMI)"]
    direction TB
    HMI1["hmi-brewhouse"]
    HMI2["hmi-packaging"]
    HMI1 ~~~ HMI2
  end
  subgraph L1["Control (CTRL)"]
    PLCs["plc-brewhouse, plc-cellar,<br/>plc-packaging, plc-utilities, plc-power"]
  end
  subgraph L0["Field (FIELD-* islands, unrouted)"]
    RIOs["rio-*, glycol-chiller"]
    PDEVS["relay-main, pv-inverter,<br/>bess-pcs, gen-ats (FIELD-PWR)"]
  end
  subgraph DER["DERLINK"]
    RTU["rtu-der"]
  end
  subgraph BAS["Building automation (BAS)"]
    direction TB
    BASFUXA["bas-fuxa"]
    BASBBMD["bas-bbmd"]
    BASD["bas-rtu-taproom, bas-coldroom, bas-vent"]
    BASFUXA ~~~ BASBBMD ~~~ BASD
  end
  subgraph SOC["SOC"]
    direction TB
    MAL["malcolm"]
    WAZ["wazuh"]
    ANA["soc-analyst"]
    PUR["soc-purple"]
    MAL ~~~ WAZ ~~~ ANA ~~~ PUR
  end
  ISP --- FWEDGE
  ISP --- TRAFFIC
  ISP --- VWS
  URTR --- ISP
  URTR --- DERMS
  URTR -. "IPsec" .- FWEDGE
  FWEDGE --- CWS
  FWEDGE --- L35
  L35 --- FWOT
  FWOT --- L3
  FWOT --- L2
  FWOT --- L1
  FWOT --- DER
  FWOT --- BAS
  FWOT --- SOC
  SVC -. "BBMD to BBMD" .- BASBBMD
  PLCs --- RIOs
  PLCs --- PDEVS
  RTU -- "Modbus client" --- PDEVS
```

**Text alternative to the diagram.** The Internet zone holds `isp-rtr`, which
joins `fw-edge`, `inet-traffic` (the public NTP and DNS stand-in), the vendor
(`vendor-ws`), and the utility (`util-rtr`, then `utility-derms`). `util-rtr`
also reaches `fw-edge` over an IPsec tunnel. `fw-edge` is the only router
between those external networks and the inside: it connects the enterprise
zone (`corp-ws`) and the IT/OT DMZ (`dmz-vpn`, which ends the vendor's
WireGuard tunnel, and `dmz-jump`, the Guacamole jump host). The DMZ connects to
`fw-ot`, and `fw-ot` is the only router into the OT zones: OPS (`scada-fuxa`,
`historian`, `ews`, and `ot-svc`, which also hosts the OPS BBMD), HMI (the two
kiosks), CTRL (the five PLCs), DERLINK (`rtu-der`), BAS (`bas-fuxa`, `bas-bbmd`,
and the three BAS devices), and SOC (`malcolm`, `wazuh`, `soc-analyst`,
`soc-purple`). The
field networks are not routed: each PLC reaches its I/O devices (`rio-*`,
`glycol-chiller`, and the FIELD-PWR power devices) only over its own FIELD
VLAN, and `rtu-der` is a second Modbus client of the power devices. The BBMD on
`ot-svc` and the one on `bas-bbmd` talk to each other across `fw-ot`.

The main flows, all detailed in [§10.3](#103-conduit-matrix-default-deny-stateful-logged):

- **Vendor access.** `vendor-ws` opens a WireGuard tunnel (UDP 51820) through
  `isp-rtr` and `fw-edge` to `dmz-vpn`, reaches `dmz-jump` on HTTPS, and then
  `dmz-jump` reaches `ews` through `fw-ot` (RDP or SSH).
- **Utility link.** `utility-derms` reaches `rtu-der` with DNP3 (TCP 20000)
  through the IPsec tunnel, `fw-edge`, and `fw-ot`.
- **Supervision.** The kiosks in HMI use the FUXA servers. `scada-fuxa` polls
  the PLCs in CTRL and the BAS devices through `fw-ot`, and `ews` programs the
  PLCs.
- **Monitoring.** Logs and agents flow upward into SOC (`wazuh`), the firewalls
  send their logs there too, and `malcolm` watches a mirror of the inside
  networks.
- **Corporate Internet.** `corp-ws` reaches the Internet zone through `fw-edge`
  (web, mail, NTP, and DNS).

**Zones** (ISA/IEC 62443-3-2; the security level targets, SL-T, are
notional design targets):

| Zone | Purdue level | SL-T | Notes |
|---|---|---|---|
| INET, VENDOR, UTIL | 5 (external) | — | Untrusted |
| CORP | 4 | 1 | Single office workstation (attach point for business IT) |
| DMZ | 3.5 | 2 | WireGuard gateway and Guacamole jump host |
| OPS | 3 | 2 | Historian, EWS, services, and the FUXA server. FUXA performs L2 supervisory functions but is hosted with the L3 site-operations services; its operator clients sit in HMI |
| HMI | 2 | 2 | Thin-client kiosks |
| BAS | 2 (facilities) | 1 | Separate facilities system |
| CTRL | 1 | 2 | PLCs |
| FIELD-* | 0 | 2 | Unrouted I/O islands |
| DERLINK | 1 (utility-facing gateway) | 2 | rtu-der upstream side |
| SOC | 3 (security) | 2 | Malcolm, Wazuh, analyst, analysis workstation |
| MGMT | n/a (simulation plane) | n/a | Out of bounds for exercises |

**Design rules**

- **Field networks are unrouted L2 islands.**
  - Each PLC is dual-homed (CTRL plus its FIELD VLAN) and is the only L1
    path to its I/O.
  - The exception is FIELD-PWR, where `rtu-der` is a second Modbus client
    of the power devices. `rtu-der` has two plant NICs, DERLINK and
    FIELD-PWR.
- **Routing is static everywhere** (topology `network.routes`). The design
  uses no dynamic routing protocol, which is common practice for a small OT
  site and avoids route injection across zone boundaries. phenix supports
  OSPF, but it is deliberately not used.
- **Data conduits are initiated upward where possible.** For example, logs
  and telemetry flow to the SOC and the historian. Replies are allowed
  statefully; there is no data diode. Control conduits necessarily start
  downward: SCADA and the EWS to the PLCs, dmz-jump to the EWS, and the
  utility DERMS to rtu-der.
- **Cross-zone conduits cross at least one firewall.** The rows that no rule
  of fw-edge or fw-ot carries in
  [§10.3](#103-conduit-matrix-default-deny-stateful-logged) are not
  cross-zone: intra-DMZ (vendor tunnel to dmz-jump through dmz-vpn, which
  enforces its own nftables forward policy, [§13](#13-vendor-remote-access)),
  intra-SOC (soc-analyst and soc-purple), and fw-edge's own NTP from
  inet-traffic. There are
  two documented deviations:
  - The utility DNP3 conduit ([§7.5](#75-utility-der-link)) reaches an L1
    gateway from L5 through fw-edge and fw-ot with no protocol break. It is
    decrypted from IPsec on fw-edge, so it crosses the DMZ in plaintext.
    The vrouter template's rule matches the source address `192.0.2.10` only
    (it has no IPsec policy match), so a plaintext packet spoofing that address
    from the INET segment would pass the ACL. `cm-vyos-config.sh` therefore adds
    `ipsec match-ipsec-in` after boot to
    every fw-edge rule whose source is utility-derms
    ([§10.3](#103-conduit-matrix-default-deny-stateful-logged)). `netcheck` does
    not model it.
  - The MGMT plane (below).
- **MGMT is a simulation back-plane, not a containment boundary.** Field
  devices with HELICS-backed I/O and the simulation nodes have a MGMT NIC
  for HELICS, ground truth, and simulation time. That bypasses the zone
  model by necessity.
- **MGMT controls:**
  - A host nftables policy on every MGMT member allows only:
    - ICMP echo to sim-ctl, which the helics app's broker-wait script
      needs.
    - HELICS zmq traffic to the broker (TCP 23404 and 23405), the coordinator of the
      federation next to it (TCP 23406, [§15.9](#159-operations)), and from the broker
      back to each federate's core (TCP 23407–23999). Nothing pins the core
      ports: the broker hands each core one, counted up per host from just
      above its own (23414 in HELICS 3.6.1; 23492 was also seen), so the range
      starts right after the broker ports. A range starting at 23500 stopped
      the federation between two network namespaces.
    - OpenSearch (9200) and NTP to sim-ctl.

    The `cherrymountain` app renders the policy. phenix does not rename a
    guest's NICs, so `mgmt` is only the topology's name for the interface: the
    startup hook (`4-cm-mgmt-nftables.sh`, after phenix's
    `3_interfaces-start.sh`) finds the device that holds the host's MGMT
    address and passes its name to the ruleset. A ruleset that matched the
    name `mgmt` would match nothing in a guest and filter nothing.
  - No node has a default route via MGMT.
  - The ot-sim CPU API binds to `127.0.0.1:9101` (`cpu-module.api-endpoint`).
    The default is `0.0.0.0` and unauthenticated.
  - No host tap with `externalAccess` is attached to MGMT.
- **Visibility is not containment.** Excluding MGMT from the mirror and
  hiding it in the SoH graph are visibility choices only. A compromised
  device controls its own nftables, so exercise rules treat MGMT as out of
  bounds. The plant's DNS on ot-svc has no name on MGMT either, because the DMZ
  and every plant zone may ask it; `netcheck` keeps it so.

### 10.2 VLAN and IP plan

VLAN aliases are pinned in `phenix.yml` (`vlanRange` 100–199).

**Interface naming:**
- Plant NICs are `IF0`, `IF1`, … in the order the Zone column of
  [§11](#11-node-inventory-and-resources) lists them. For example,
  plc-cellar has IF0 on CTRL and IF1 on FIELD-CEL; rio-cellar has IF0 on
  FIELD-CEL.
- The MGMT NIC is always named `mgmt`, and malcolm's mirror NIC is named
  `mirror`.
- **Router interfaces are named `eth0`, `eth1`, …, not `IF0`, `IF1`.** They are
  the VyOS NIC names in topology order, because the `vrouter` app writes its
  netem policies with the interface name.
- SoH, mirror, helics, and ot-sim metadata all reference these names.

| VLAN (alias) | ID | Subnet | Gateway | Members |
|---|---:|---|---|---|
| INET | 101 | 203.0.113.0/24 | isp-rtr .1 | fw-edge .2 (public; WireGuard DNAT and IPsec endpoint), util-rtr .3, inet-traffic .10 |
| VENDOR | 102 | 198.51.100.0/24 | isp-rtr .1 | vendor-ws .10 |
| UTIL | 103 | 192.0.2.0/24 | util-rtr .1 | utility-derms .10 |
| CORP | 104 | 10.10.10.0/24 | fw-edge .1 | corp-ws .10 |
| DMZ | 105 | 10.10.20.0/24 | fw-edge .1 (static routes to OT prefixes via fw-ot .2) | fw-ot .2, dmz-vpn .10, dmz-jump .11 |
| WG tunnel (not a VLAN) | — | 10.99.0.0/24 | dmz-vpn .1 | vendor-ws .2. Not routed beyond dmz-vpn; dmz-jump routes 10.99.0.0/24 via 10.10.20.10 |
| OPS | 106 | 10.20.30.0/24 | fw-ot .1 | scada-fuxa .10, historian .11, ews .12, ot-svc .13 (also the OPS BBMD) |
| HMI | 107 | 10.20.20.0/24 | fw-ot .1 | hmi-brewhouse .10, hmi-packaging .11 |
| CTRL | 108 | 10.20.10.0/24 | fw-ot .1 | plc-brewhouse .11, plc-cellar .12, plc-packaging .13, plc-utilities .14, plc-power .15 |
| FIELD-BH | 109 | 10.20.11.0/24 | none | plc-brewhouse .1, rio-brewhouse .10 |
| FIELD-CEL | 110 | 10.20.12.0/24 | none | plc-cellar .1, rio-cellar .10 |
| FIELD-PKG | 111 | 10.20.13.0/24 | none | plc-packaging .1, rio-packaging .10 |
| FIELD-UTL | 112 | 10.20.14.0/24 | none | plc-utilities .1, rio-utilities .10, glycol-chiller .11 |
| DERLINK | 113 | 10.20.15.0/24 | fw-ot .1 | rtu-der .10 |
| FIELD-PWR | 114 | 10.20.16.0/24 | none | plc-power .1, rtu-der .2, relay-main .20, pv-inverter .21, bess-pcs .22, gen-ats .23 |
| BAS | 115 | 10.30.10.0/24 | fw-ot .1 | bas-bbmd .5, bas-fuxa .10, bas-rtu-taproom .20, bas-coldroom .21, bas-vent .22 |
| SOC | 116 | 10.40.10.0/24 | fw-ot .1 | malcolm .10, wazuh .11, soc-analyst .12, soc-purple .13 |
| MGMT | 117 | 172.16.0.0/16 | none (no default route) | sim-ctl .10.1, sim-process .10.2, sim-power .10.3, sim-building .10.4; rio-brewhouse .20.11, rio-cellar .20.12, rio-packaging .20.13, rio-utilities .20.14, glycol-chiller .20.15; relay-main .20.21, pv-inverter .20.22, bess-pcs .20.23, gen-ats .20.24; bas-rtu-taproom .20.31, bas-coldroom .20.32, bas-vent .20.33; 172.16.30.0/24 reserved for the SoH capture scenario |
| MIRROR | 118 | 172.30.0.0/16 (mirror app `mirrorNet`) | — | malcolm `mirror` NIC (address assigned by the mirror app) |

`rtu-der` (an ot-sim FEP) and `utility-derms` (an fd-client DNP3 master)
expose no HELICS-backed points, so they have no MGMT NIC.

**Routing (all static).** The `startup` app does not configure routers, so
static routes are set in topology `network.routes`:

| Node | Routes |
|---|---|
| isp-rtr | Connected INET and VENDOR only. It is "the internet"; there are no routes to private nets |
| inet-traffic | Default via isp-rtr 203.0.113.1. 192.0.2.0/24 via util-rtr 203.0.113.3, for its NTP replies to utility-derms: isp-rtr has no route to the utility network, so that vendor-ws does not reach it |
| util-rtr | Default via isp-rtr 203.0.113.1. Policy IPsec to fw-edge (203.0.113.2): 192.0.2.0/24 ↔ 10.20.15.0/24 |
| fw-edge | Default via isp-rtr 203.0.113.1. 10.20.0.0/16, 10.30.10.0/24, and 10.40.10.0/24 via fw-ot 10.10.20.2. Policy IPsec to util-rtr (203.0.113.3): 10.20.15.0/24 ↔ 192.0.2.0/24. SNAT (masquerade) only for source 10.10.10.0/24 out INET, which also keeps IPsec traffic out of NAT. DNAT 203.0.113.2 udp/51820 → 10.10.20.10 |
| fw-ot | Default via fw-edge 10.10.20.1. OT zones connected |
| dmz-vpn, dmz-jump | Default via fw-edge .1. 10.20.0.0/16, 10.30.10.0/24, and 10.40.10.0/24 via fw-ot .2, so DMZ → OT traffic crosses fw-ot directly instead of hairpinning through fw-edge. dmz-jump also routes 10.99.0.0/24 via dmz-vpn |
| PLCs | Default via fw-ot on CTRL (IF0). FIELD NICs have no gateway |
| rtu-der | Default via fw-ot on DERLINK (IF0). FIELD-PWR has no gateway |

### 10.3 Conduit matrix (default deny, stateful, logged)

| Source → destination | Service | Firewall | Purpose |
|---|---|---|---|
| CORP → INET | TCP 80/443/25, UDP 123/53 (SNAT) | fw-edge | Office web and email (protonuke noise); public NTP/DNS stand-in on inet-traffic |
| fw-edge → inet-traffic | UDP 123 | — | Edge firewall time from the public NTP stand-in |
| INET → dmz-vpn | UDP 51820 (DNAT 203.0.113.2 → 10.10.20.10) | fw-edge | Vendor WireGuard |
| vendor-ws (tunnel 10.99.0.2) → dmz-jump (10.10.20.11) | TCP 443 | dmz-vpn's own nftables `forward` policy (default drop, [§13](#13-vendor-remote-access)); WireGuard AllowedIPs also restrict the peer to dmz-jump | Guacamole login. Anything else from the tunnel address is dropped and logged (prefix `[cm-wg-drop]`), and Wazuh rule 100105 alerts on it |
| DMZ hosts → ot-svc | UDP 123, UDP/TCP 53 | fw-ot | Time (Guacamole TOTP needs it) and DNS |
| util-rtr (203.0.113.3) ↔ fw-edge (203.0.113.2) | IKE UDP 500/4500, ESP | fw-edge | Utility IPsec |
| utility-derms (192.0.2.10) → rtu-der (10.20.15.10) | TCP 20000 (DNP3) | fw-edge, fw-ot | DER telemetry and control |
| dmz-jump → ews | TCP 3389 (RDP), 22 | fw-ot | Vendor sessions via Guacamole |
| HMI → scada-fuxa, bas-fuxa | TCP 1881 | fw-ot | Operator HMI |
| HMI → historian | TCP 3000 | fw-ot | Grafana's anonymous viewer: it cannot change a dashboard, but its data source can write ([FUTURE_WORK.md](FUTURE_WORK.md#network-and-the-ranges-own-security)) |
| scada-fuxa → plc-brewhouse | TCP 4840 (OPC UA) | fw-ot | SCADA polling |
| scada-fuxa → plc-packaging | TCP 102 (S7comm) | fw-ot | SCADA polling |
| scada-fuxa → plc-cellar, plc-utilities, plc-power | TCP 502 (Modbus) | fw-ot | SCADA polling |
| scada-fuxa → BAS devices | UDP 47808 (BACnet/IP) | fw-ot | ReadProperty and ReadPropertyMultiple of the CO₂ objects for the process HMI. scada-fuxa never writes to BACnet: the life-safety interlock is hardwired ([§6.7](#67-cellar-co2-life-safety-interlock)), and a WriteProperty from it alerts (Suricata sid 9000113, Zeek `BACnet_Write_Unexpected`). Replies are stateful. The rule still matters after the connection-tracking entry from the I-Am expires |
| ot-svc (OPS BBMD) → bas-bbmd | UDP 47808 | fw-ot | BBMD rule 1: Forwarded-NPDU carrying FUXA's Who-Is, plus BDT and foreign-device messages |
| BAS devices → scada-fuxa, ews | UDP 47808 | fw-ot | BBMD rule 2, **required**: a device answers the forwarded Who-Is with a unicast I-Am straight to the client. This is a new BAS → OPS flow that no BBMD-to-BBMD rule covers; without it discovery fails. It has no SoH probe, because the flow sends no reply of its own, so only `netcheck` checks it |
| bas-bbmd → ot-svc (OPS BBMD) | UDP 47808 | fw-ot | BBMD rule 3, tested and **optional**: it passes only unsolicited broadcast I-Ams (power-up, periodic) from devices, which the BAS BBMD forwards to OPS. It matched when tested. A Who-Is answered with a broadcast I-Am passes on the established rule, and FUXA cannot hear broadcast I-Ams anyway ([§10.4](#104-protocol-map)). Keep it only for devices that announce themselves |
| ews → CTRL PLCs | TCP 8443 (OpenPLC REST, HTTPS with a self-signed certificate), 502, 4840, 102 | fw-ot | Programming and diagnostics. The REST session is TLS, so Zeek and Suricata see the session (source, destination, bytes) but not the requests ([§14](#14-blue-team-monitoring)) |
| ews → bas-fuxa, BAS devices | TCP 1881, UDP 47808 | fw-ot | BAS engineering (unicast reads) |
| bas-fuxa → historian | TCP 8086 | fw-ot | BAS DAQ |
| All routed OT zones (incl. fw-ot itself) → ot-svc | UDP 123, UDP/TCP 53, UDP 514 | fw-ot | NTP, DNS, syslog |
| ot-svc → wazuh | UDP 514 | fw-ot | Syslog relay into the SIEM |
| fw-edge, fw-ot → wazuh | UDP 514 | fw-ot | Firewall logs, including drops. Malcolm cannot see blocked flows ([§14](#14-blue-team-monitoring)) |
| DMZ hosts → wazuh | TCP 1514/1515 | fw-ot | Wazuh agents (initiated upward; replies stateful) |
| OPS/HMI/BAS Linux hosts → wazuh | TCP 1514/1515 | fw-ot | Wazuh agents |
| soc-analyst → malcolm, wazuh | intra-zone | — | Analyst consoles |
| soc-purple → malcolm, wazuh | intra-zone | — | Analysis workstation consoles (TCP 443). Like every SOC host it has no conduit into the plant's zones ([future work](FUTURE_WORK.md#a-conduit-for-soc-purples-active-tools)) |

Intra-zone traffic is not filtered by the firewalls. That covers scada-fuxa ↔
historian (InfluxDB 8086; MQTT 1883 once the PackTags publisher is built) in OPS and the peer Modbus between
plc-utilities and plc-cellar in CTRL. Malcolm sees this traffic through the
mirror.

**VyOS build and the IPsec conduit.** The routers run a VyOS rolling build.
Rolling images report `999.<timestamp>`, not "1.5", because vyos-build T9547
changed versioning on 2026-10-31. The `vyos-ipsec` spike ran the utility conduit
on `999.202611082315`:

- phenix's rendered IPsec config commits at first boot. The SA comes up as
  AES-256 with SHA-1 (`AES_CBC_256/HMAC_SHA1_96`) in under 15 seconds. ICMP,
  TCP 20000, and a DNP3 link-status frame cross the tunnel, and a capture on
  the host tap of the router's WAN NIC shows only ESP. (A capture inside the
  router also shows decrypted copies, so it is not evidence.)
- That SHA-1 suite, with Diffie-Hellman group 2 (VyOS's default), was the one of the
  phenix of the spike. The phenix of the range
  ([§16](#16-new-and-extended-software)) sets `key-exchange ikev2`, AES-256,
  SHA-256, and group 19 in the IKE and ESP groups when both ends are VyOS routers
  of the experiment. The dry run checks that this is in the rendered configuration
  of both routers ([§17](#17-testing-and-validation)). No VyOS router has run it yet.
- phenix up to v2026.11.12 writes the IKE proposal under `esp-group IKE-1W`
  and sets no `key-exchange`. This build commits those lines anyway, but the
  IKE group has no proposal, so the peers negotiate defaults, and it accepts
  the deprecated IKEv1. The official v2026.12.02 and later have the fix for that,
  and still use SHA-1 and group 2.
- Current rolling images name NICs in PCI slot order (vyos-1x
  `canonical_sort_key`), which matches phenix's `eth<index>`: the first
  topology interface was `eth0`.
- ACL syntax with a valueless `state established` and `state related` commits
  on this build.

**Implementation (Phase 1, checked statically).** The `vrouter` app in
`scenario-full.yml` holds one ruleset per source interface on fw-edge and fw-ot
(`FROM-<zone>`): the stateful accept, the flows of the matrix above, and a
default drop. `acl.egress` is phenix's name, from its per-VLAN viewpoint, for the
ruleset applied to packets coming in on an interface. The lite scenario takes
the app from the full one. `tools/netcheck` traces every conduit above and every
default drop through the static routes, NAT, IPsec, and these rulesets
([§17](#17-testing-and-validation)).

- **Router settings the templates cannot render.** phenix's vrouter templates
  cannot log a rule, set a syslog target, or match an IPsec policy.
  `topology/phenix-injects/vrouter/cm-vyos-config.sh` does all three after boot. A
  topology `commands` entry (a `cc exec`) runs it once per boot. It turns on
  `default-log` for every ruleset of the two firewalls, sends their logs to Wazuh,
  and requires IPsec on fw-edge's utility DNP3 rule. `--dry-run` makes the changes, prints
  `compare`, and discards them. `tools/netcheck/tests/test_vyos_config.py` runs
  the script against a stand-in VyOS shell (the commands per router, the
  run-once marker, the dry run, and the failure paths).
  - **How it talks to VyOS.** In a VyOS script `set`, `delete`, and `commit` are
    shell aliases, and `exit` is an alias that closes the session without ending
    the script. Bash expands an alias only at the start of a command as written,
    so the script's first form, which passed each change through a wrapper
    function, ran bash's own `set`: it changed nothing on any router and ended
    with status 0, and the test stand-in, which defined the commands as
    functions, could not show it. The `commit` alias hides a failure too: its
    function ends with two `unset` lines, so it returns 0 after a failed commit
    or while another session holds the lock. Changes and the commit now go to
    the programs behind the aliases (`my_set`, `my_delete`, `my_commit`), whose
    exit status tells whether VyOS took them. `cli-shell-api sessionChanged`
    tells a session with nothing to commit (isp-rtr and util-rtr, and every router after a
    reboot), which counts as done. After a failed commit the script saves
    nothing, writes no marker, and exits 1, so the next miniccc connect tries
    again. The stand-in defines aliases with the same shape. Still not run on
    a VyOS VM.
- **NTP.** Each router takes the time from its own server in the `ntp` app: fw-ot
  from ot-svc, and the other three from inet-traffic.
- **Router-local traffic is unfiltered.** The rendered rulesets filter only the
  `forward` chain, so traffic to a router's own address (IKE, SSH, the routers'
  own NTP and syslog) is not filtered. `netcheck` reports it as `local`. The
  multi-site variants differ at one place: the edge router of a site filters what
  its ISP links bring to the router itself
  ([PLANS.md 4.6](multisite/PLANS.md#46-what-the-head-office-does)).
- **Unverified until a VM run:** that VyOS accepts the rulesets, the post-boot
  script (that the programs behind VyOS's `set`, `delete`, and `commit` take its
  paths: the syslog target, `default-log`, and the IPsec match on the utility rule),
  and the SoH probes. The script is injected into the image's persistence path, where the
  boot hook of the phenix VyOS image runs `*.script` files, and it waits for
  the boot commit before it changes anything; both were read from the vyos-1x
  and images-repository sources, not run.

### 10.4 Protocol map

| Link | Protocol (port) | Implementation |
|---|---|---|
| FUXA → plc-brewhouse | OPC UA (4840) | FUXA OPC UA client ↔ OpenPLC v4 `opcua` plugin |
| FUXA → plc-packaging | S7comm (102) | FUXA S7 client (snap7) ↔ OpenPLC v4 `s7comm` plugin |
| FUXA → plc-cellar, utilities, power | Modbus TCP (502) | FUXA Modbus client ↔ OpenPLC v4 `modbus_slave` |
| PLCs → RIO and power devices | Modbus TCP (502) | OpenPLC v4 `modbus_master` ↔ ot-sim Modbus server |
| plc-utilities → plc-cellar | Modbus TCP (502) | Peer interlock reads (east–west) |
| bas-fuxa → BAS devices | BACnet/IP (UDP 47808) | FUXA BACnet client ↔ new ot-sim BACnet module. Same VLAN; the Who-Is goes to the directed broadcast `10.30.10.255`, so no BBMD is involved (untested, [§8.1](#81-spaces-equipment-and-bacnet-devices)) |
| scada-fuxa → BAS devices | BACnet/IP (UDP 47808) through fw-ot | Same client and module. Who-Is discovery goes through the BBMDs below; the I-Am returns by unicast; reads are unicast, and scada-fuxa never writes ([§6.7](#67-cellar-co2-life-safety-interlock)) |
| ot-svc ↔ bas-bbmd | BACnet/IP BBMD (UDP 47808) | BACpypes3 BBMDs; each BDT lists both |
| utility-derms → rtu-der | DNP3 (TCP 20000) over IPsec | ot-sim DNP3 master ↔ ot-sim FEP outstation |
| rtu-der → power devices | Modbus TCP (502) | ot-sim FEP Modbus client |
| relay-main | Telnet (23) | ot-sim `telnet` module (an ot-sim admin shell with its default banner). Reachable only from the FIELD-PWR segment (plc-power, rtu-der), so it is a lateral-movement artifact, not a sanctioned path. The `cherrymountain` app adds it to the config ([§12.3](#123-ot-sim-field-devices)) |
| ews → CTRL PLCs | OpenPLC v4 runtime REST API (TCP 8443) | HTTPS with a self-signed certificate (`topology/phenix-injects/openplc/cm-openplc-provision.sh` uses `curl -k`, and the EWS tool does not verify the certificate). Mirrored capture holds only TLS sessions: Zeek and Suricata cannot read the program upload or start/stop calls, only the session ([§14](#14-blue-team-monitoring)) |
| FUXA → historian | InfluxDB HTTP (8086); MQTT (1883) PackTags/OEE, once the publisher is built | FUXA DAQ. Mosquitto and Telegraf's `mqtt_consumer` are there; the FUXA server script that publishes to them is not built ([§12.2](#122-fuxa-two-instances)) |
| HMIs → FUXA | HTTP/WebSocket (1881) | Chromium kiosk |
| vendor-ws → dmz-vpn → dmz-jump → ews | WireGuard (UDP 51820) → HTTPS (443) → RDP (3389)/SSH (22) | phenix `wireguard` app; Guacamole; xrdp |
| Field and sim nodes | HELICS and `cm-federation` (MGMT only) | ot-sim `io` module, Python federates, and the member process in front of each ([§15.9](#159-operations)) |
| All | NTP, DNS, syslog, Wazuh | chrony, dnsmasq, rsyslog, Wazuh agent |

**BACnet across `fw-ot`.** The BBMDs make FUXA's discovery work across the
router. The `bbmd` spike passed on a VyOS VM and on a Linux router, first with a
socket stand-in client and then with a real FUXA 1.3.5 (node-bacnet 0.2.4),
BACpypes3 BBMDs, device 3003, and a stateful default-drop ACL.

- **Nodes.** One BBMD runs on `ot-svc` (OPS) and one on `bas-bbmd` (BAS). Each
  BDT lists both. The BDT entries have no mask, so the sending BBMD unicasts to
  its peer, which rebroadcasts locally. That is the mode that crosses a router
  that does not forward directed broadcasts.
- **Why not on FUXA's host.** node-bacnet binds UDP 47808 there, so a BBMD
  cannot share the host.
- **Listening.** BACpypes3 hears broadcasts only on its subnet's directed
  broadcast address. FUXA sends to `255.255.255.255`, so the OPS BBMD starts
  with a `/0` prefix (for example `10.20.30.13/0:47808`), which makes its
  broadcast address `255.255.255.255`. The spike started both BBMDs that way.
  With a normal `/24` the Who-Is found nothing.
- **Flow.** FUXA broadcasts a Who-Is. The OPS BBMD forwards it to the BAS BBMD
  (rule 1), which rebroadcasts it on BAS. The device sends its I-Am to FUXA
  directly (rule 2), and FUXA then reads by unicast.
- **ACL.** The stateful ACL that only allows UDP 47808 between the BBMDs and
  their replies is not enough. Rules 1 and 2 above are the minimum. With real
  FUXA reading device 3003, the router counters were identical on VyOS and on
  the Linux router: rule 1 (OPS BBMD to BAS BBMD) matched 1 packet, the
  Forwarded-NPDU. Rule 2 (device to FUXA) matched 1, the device's I-Am. The
  established rule matched 18. Rule 3 (BAS BBMD to OPS BBMD) and the
  FUXA-to-device rule matched 0 (the spike numbers these rules 30, 50, 10, 40,
  and 20). The FUXA-to-device reads ride the I-Am's connection-tracking entry, so
  keep that rule for reads after the entry expires.
- **Unsolicited broadcast I-Ams.** A stand-in client bound to `0.0.0.0` heard a
  device's unsolicited broadcast I-Am through the BBMDs only with rule 3 in
  place, and rule 3 then matched (2 packets on netns, 5 on VyOS). FUXA binds its
  own address, so it never hears the rebroadcast, and rule 3 matters only for
  other clients. Rule 3 is therefore optional.
- **FUXA's own behavior** (read from its driver and shown by captures):
  - The Who-Is goes to the device's `broadcastAddress` property, which the
    design leaves unset on `scada-fuxa` so that discovery uses the BBMDs; FUXA
    reports a device "connected" on any first I-Am, so SoH reads a tag value
    ([§8.1](#81-spaces-equipment-and-bacnet-devices),
    [§15.4](#154-state-of-health)).
  - FUXA sends its Who-Is once, at connect. A device whose ACL rule appears
    later is not found until the runtime reconnects.
  - A device FUXA has not discovered is polled by broadcast, one
    ReadPropertyMultiple per second per tag group. The BBMDs forward each one
    (a run counted 157 forwarded packets in about two and a half minutes).

**WAN emulation.** The vrouter `emulators` (netem) apply to egress only:

- **isp-rtr:** about 30 ms of delay and 1 % loss on its VENDOR and INET egress
  (the vendor path), plus a 50 Mbit/s limit on INET. The vrouter app takes netem
  loss as an integer percent, so 1 % stands in for 0.1 %.
- **util-rtr:** about 20 ms of delay on its INET and UTIL egress (the
  utility WAN). The IPsec and DNP3 path between fw-edge and util-rtr stays
  on the INET segment and never crosses isp-rtr.

## 11. Node inventory and resources

| Hostname | Zone | Role | Image | vCPU / GB |
|---|---|---|---|---|
| isp-rtr | INET + VENDOR | ShadeCast Cable edge router (VyOS) | vyos | 1 / 2 |
| inet-traffic | INET | Internet web/SMTP server (protonuke), plus public NTP and DNS stand-in (chronyd, dnsmasq) | cm-svc + protonuke | 1 / 1 |
| vendor-ws | VENDOR | Ridgeline Process Controls technician laptop (WireGuard client, browser) | cm-desktop | 2 / 3 |
| util-rtr | INET + UTIL | Summit Valley Power router, IPsec peer (VyOS) | vyos | 1 / 2 |
| utility-derms | UTIL | Utility DERMS, DNP3 master | cm-otsim | 1 / 1 |
| corp-ws | CORP | Office workstation (protonuke client) | cm-desktop | 2 / 3 |
| fw-edge | edge | IT/Internet firewall, NAT, IPsec (VyOS) | vyos | 1 / 2 |
| dmz-vpn | DMZ | WireGuard gateway | cm-wireguard | 1 / 1 |
| dmz-jump | DMZ | Guacamole jump host (TOTP, session recording) | cm-guacamole | 2 / 3 |
| fw-ot | OT edge | OT firewall, all zone conduits (VyOS) | vyos | 1 / 2 |
| scada-fuxa | OPS | Process SCADA: FUXA, batch engine, alarms | cm-fuxa | 2 / 4 |
| historian | OPS | InfluxDB 2, Telegraf, Grafana, Mosquitto | cm-historian | 2 / 6 |
| ews | OPS | Engineering workstation: OpenPLC Editor, Wireshark, BAC0, mbpoll, xrdp | cm-ews | 2 / 4 |
| ot-svc | OPS | NTP (chrony), DNS (dnsmasq), syslog relay, OPS BBMD (BACpypes3) | cm-svc | 1 / 1 |
| hmi-brewhouse | HMI | Brewhouse and cellar operator kiosk | cm-desktop | 2 / 3 |
| hmi-packaging | HMI | Packaging and utilities operator kiosk | cm-desktop | 2 / 3 |
| plc-brewhouse | CTRL + FIELD-BH | OpenPLC v4 (OPC UA plugin) | cm-openplc | 1 / 2 |
| plc-cellar | CTRL + FIELD-CEL | OpenPLC v4 | cm-openplc | 1 / 1 |
| plc-packaging | CTRL + FIELD-PKG | OpenPLC v4 (PackML) | cm-openplc | 1 / 1 |
| plc-utilities | CTRL + FIELD-UTL | OpenPLC v4 | cm-openplc | 1 / 1 |
| plc-power | CTRL + FIELD-PWR | OpenPLC v4 | cm-openplc | 1 / 1 |
| rio-brewhouse | FIELD-BH + MGMT | Brewhouse remote I/O (ot-sim) | cm-otsim | 1 / 1 |
| rio-cellar | FIELD-CEL + MGMT | Cellar remote I/O (ot-sim) | cm-otsim | 1 / 1 |
| rio-packaging | FIELD-PKG + MGMT | Packaging remote I/O (ot-sim) | cm-otsim | 1 / 1 |
| rio-utilities | FIELD-UTL + MGMT | Utilities remote I/O (ot-sim) | cm-otsim | 1 / 1 |
| glycol-chiller | FIELD-UTL + MGMT | Chiller OEM controller (ot-sim) | cm-otsim | 1 / 1 |
| relay-main | FIELD-PWR + MGMT | Main breaker protective relay and meter (ot-sim, Modbus + Telnet) | cm-otsim | 1 / 1 |
| pv-inverter | FIELD-PWR + MGMT | PV inverter (ot-sim) | cm-otsim | 1 / 1 |
| bess-pcs | FIELD-PWR + MGMT | BESS power conversion system (ot-sim) | cm-otsim | 1 / 1 |
| gen-ats | FIELD-PWR + MGMT | Genset controller and ATS (ot-sim) | cm-otsim | 1 / 1 |
| rtu-der | DERLINK + FIELD-PWR | DER gateway (ot-sim FEP) | cm-otsim | 1 / 1 |
| bas-bbmd | BAS | BAS BBMD (BACpypes3); its BDT lists itself and ot-svc | cm-svc | 1 / 1 |
| bas-fuxa | BAS | BAS front end (FUXA instance 2) | cm-fuxa | 2 / 3 |
| bas-rtu-taproom | BAS + MGMT | RTU-1 controller (ot-sim + BACnet) | cm-otsim | 1 / 1 |
| bas-coldroom | BAS + MGMT | Cold room controller (ot-sim + BACnet) | cm-otsim | 1 / 1 |
| bas-vent | BAS + MGMT | Ventilation and CO₂ controller (ot-sim + BACnet) | cm-otsim | 1 / 1 |
| sim-ctl | MGMT | HELICS root broker and `cm-federation`, weather, event API, ground-truth OpenSearch and Grafana, cm-viz 3D view, chronyd for MGMT | cm-sim | 2 / 6 |
| sim-process | MGMT | Process federates | cm-sim | 1 / 2 |
| sim-power | MGMT | OpenDSS federate | cm-sim | 1 / 2 |
| sim-building | MGMT | Building federate | cm-sim | 1 / 2 |
| malcolm | SOC + MIRROR | Malcolm: Zeek + ICSNPP, Suricata, Arkime, OpenSearch | cm-malcolm | 8 / 48 |
| wazuh | SOC | Wazuh manager, indexer, and dashboard | cm-wazuh | 4 / 8 |
| soc-analyst | SOC | Analyst workstation | cm-desktop | 2 / 4 |
| soc-purple | SOC | Analysis workstation: Kali Purple with parseus, PEAT, Suricata, and Wireshark ([§14](#14-blue-team-monitoring)) | kali-purple (upstream, [§15.7](#157-images)) | 4 / 24 |

**Totals:** 44 VMs, **68 vCPUs** (overcommitted on 32 cores; most nodes are
idle) and **160 GB RAM**.

**Where the sizes come from.** The full variant is sized for a host with 512 GB
of memory, so memory does not limit it: a VM gets what its software's vendor
recommends, or what was measured with room for what was not. Nothing is trimmed
to fit a host.

- **Malcolm has 48 GB** (below).
- **soc-purple has 24 GB.** parseus asks for 16 GB and 8 cores for its Elastic
  containers alone, and the node also runs the Kali desktop, a browser, and
  Wireshark. It has 4 vCPUs, half of what parseus asks for.
- **The EWS and the analyst desktop have 4 GB.** The EWS runs root's console
  desktop and a technician's xrdp desktop, with the OpenPLC Editor, Chromium,
  and Wireshark in it; the analyst desktop holds several OpenSearch Dashboards
  and Arkime tabs.
- **Measured small, with room kept for what the measurement did not cover.**
  FUXA with the full project is 152 MB (189 MB at its peak) with no device
  connected and no soak over hours, so scada-fuxa has 4 GB and bas-fuxa 3 GB.
  `influxd` idles at 135 MB, without a week of ingest and queries, so the
  historian has 6 GB. The OpenPLC runtime with OPC UA up is 203 MB, and
  plc-brewhouse, which carries the largest program and compiles it on the VM,
  has 2 GB. A federate is 52 MB (80 MB with OpenDSS) at next to no CPU, so
  sim-process, sim-power, and sim-building have 1 vCPU and 2 GB.
- **At the vendor's figure.** wazuh has 4 vCPU and 8 GB, Wazuh's all-in-one
  figure for up to 25 agents (the range has 11).
- **Unchanged.** The kiosks and office desktops (a desktop and a browser in
  3 GB), sim-ctl (OpenSearch with a 2 GB heap, Grafana, the broker, and cm-viz in
  6 GB), dmz-jump (the Guacamole stack idles at about 285 MiB), and the
  1 vCPU / 1 GB devices and services. The routers have 1 vCPU and 2 GB: the
  repository's own spike ran VyOS in that memory (with 2 vCPUs), and VyOS's
  documentation asks for more; whether fw-ot's first commit fits the script's
  10 minute wait on 1 vCPU is not measured.

vCPUs are a separate question, because they depend on the host's cores, which
this sizing does not assume: Malcolm recommends 16 or more cores and has 8
vCPUs, and soc-purple has 4 of the 8 parseus asks for. On a host with 64 or
more cores, raise both in `topology/phenix-configs/topology-soc.yml` (and in
`tools/netcheck/netcheck/plan.py`, which the network check compares it with).

None of the figures is measured on a deployed range. The core's sizes are also
lite's, which shares that module (69 GB).

**Where the BBMDs run.** The OPS BBMD shares `ot-svc`, so it adds no VM. The
BAS side needs its own small node, `bas-bbmd`, because every other BAS host
already owns UDP 47808: `bas-fuxa` runs node-bacnet, and each device runs an
ot-sim BACnet module. The `bbmd` spike only tested BBMDs as separate processes
on their own addresses, never inside a device, so the design uses a standalone
service (`cm-bbmd.service` in `cm-svc`, enabled on these two nodes only). The
`bas-bbmd` VM stays, although the `broadcastAddress` alternative
needs no BBMD ([§8.1](#81-spaces-equipment-and-bacnet-devices)). Hosting the
BAS BBMD in `bas-vent`'s BACnet module would drop the VM but is untested
([§19](#19-risks-and-open-questions)).

**Malcolm sizing.** Both profiles stay in the design. The `malcolm` node is
8 vCPU / 48 GB. Malcolm's documentation states 8 cores and 24 GB as the minimum for
the full stack on a dedicated host and recommends 16 or more cores and 32 GB or
more; it also says that smaller Java heaps do not make an undersized host a
supported one. The full profile runs everything Malcolm has that the range uses
(local OpenSearch, Logstash, live Zeek and Suricata, Arkime, NetBox with
PostgreSQL, and Strelka file scanning). What is known of its memory:

- Zeek with the ICSNPP parsers is small on a pcap file (281 MiB and 118 % of one
  core on a 52 MB pcap, the `malcolm` spike), and large live: the `zeek-live`
  container (manager, logger, proxy, one worker) used 2.5 GiB on the range's
  detection traffic, `suricata-live` 0.55 GiB, the OpenSearch container 3.8 GiB with
  a 3 GB heap, and `arkime` 0.2 GiB (a run of those containers at 26.10.0 on a
  stand-in for the mirror port; see [§14](#14-blue-team-monitoring)). 26.10.0 ran
  Zeek with its script optimizer (ZAM) although the settings turn it off, and
  26.12.0 and later do not, so Zeek's figures can differ there.
- The trimmed pipeline of the spike (OpenSearch with a 3 GB heap and Logstash
  with 2 GB, plus Dashboards, Arkime, Zeek, Suricata, Filebeat, pcap-monitor, and
  dashboards-helper) ran the whole upload path in 142 s on a 4 vCPU / 16 GB
  runner. The containers peaked at 8.4 GiB summed (run 42547389340); Suricata was
  917 MiB of that.
- NetBox, PostgreSQL, Strelka, Logstash at a 3 GB heap, and Dashboards are not
  measured. Added up from the figures above and estimates for those, the full
  profile is about 20 GB with a 6 GB OpenSearch heap and about 24 GB with 10 GB.

So in 24 GB the full profile fits only with the smaller heap and nothing left for
the page cache that OpenSearch works from, and a container the kernel kills for
memory takes its part of the sensor down. 32 GB is what Malcolm recommends as a
floor, and there the profile runs with Malcolm's own example heap and about 8 GB
to spare. The node has 48 GB: the parts that were never measured (Logstash, NetBox,
Strelka) have room, and what is left is page cache, enough to hold the whole
24 GB of indexes that the retention setting allows. `profiles.sh` sets the heaps
from the VM's memory: OpenSearch 10 GB on a VM of 30 GB or more and 6 GB below
that, Logstash 3 GB. (Malcolm's configurator would give OpenSearch half the
memory, a rule for a host that runs little else; a larger heap would not help
the few Mbit/s the mirror carries.) On a smaller host the node can go down to
24576 MB: the profile still runs, with the smaller heap.

The slim profile is the trimmed pipeline above (OpenSearch 3 GB and Logstash 2 GB
heaps) without Suricata, NetBox, and Strelka, at about 4 vCPU / 12 GB: the measured
8.4 GiB peak, which included Suricata, plus headroom. It is below what Malcolm
supports and is for a lab host that cannot give more. `profiles.sh` picks it on a
VM with less than 22 GB of memory unless `CM_MALCOLM_PROFILE` says otherwise. It
reads the memory with `getconf`, because the provisioning unit hides
`/proc/meminfo` (`ProcSubset=pid`). An earlier read of that file failed there
without stopping the script, and every VM got the slim profile: no Suricata, so
none of the range's Suricata rules, no NetBox, and no file scanning.

**Variants** ([§15.3](#153-topology-modules-and-variants)):

- **`lite`** (no SOC, no vendor remote access): 37 VMs, 45 vCPUs, 69 GB.
- **`ci`** (the cellar slice: sim-ctl, sim-process, rio-cellar,
  plc-cellar, scada-fuxa): 5 VMs, 7 vCPUs, about 8 GB.
  - Its sizes are its own: sim-ctl 1/2 with no ground-truth OpenSearch (2/6
    in full), sim-process 2/2 (1/2 in full), and scada-fuxa 2/2 (2/4 in full).
  - scada-fuxa and plc-cellar share one flat CTRL VLAN, with no firewall.
  - FUXA DAQ goes to its built-in SQLite, since there is no historian.
  - It needs `/dev/kvm` on the runner, with 1.75× vCPU overcommit on a
    4-vCPU runner.

## 12. Control system design

### 12.1 OpenPLC (v4 runtime, v3 fallback)

**Programs** are IEC 61131-3 Structured Text, built headless (see
provisioning below) or in the OpenPLC Editor:

- **plc-brewhouse:** ISA-88 phase state machines (Idle → Running → Holding
  → Held → Restarting → Complete/Aborted), commanded through phase
  registers by the FUXA batch engine. Includes PID loops and
  altitude-aware boil detection.
- **plc-cellar:** per-zone glycol deadband control, setpoint profiles,
  spunding, dry-hop and transfer sequences, the knockout inlets, CIP and transfer
  interlocks, carbonation control, and the CO₂ carbonation interlock on the hardwired
  bas-vent relay ([§6.7](#67-cellar-co2-life-safety-interlock)). The full and
  lite program is `plc/plc-cellar/plc-cellar-plant.st`; the ci slice keeps
  `plc-cellar.st` (fermenters only).
- **plc-packaging:** the PackML state machine, ported from Beckhoff's MIT
  `PackML_PLC_Example`, plus PackTags and machine interlocks.
- **plc-utilities:** glycol, steam, air, CO₂, RO, wastewater, and CIP
  sequences with route verification.
- **plc-power:** load shed, BESS dispatch, PV site limit, and ATS
  supervision.

**As built** (`plc/<plc>/`, [plc/common/README.md](../plc/common/README.md)).
The programs are simpler than the targets above, and the gaps are
[future work](FUTURE_WORK.md#control-and-safety):
plc-brewhouse uses proportional valves rather than PID and runs one phase per
Start; the FUXA batch engine sequences them ([§12.2](#122-fuxa-two-instances)).
At each Start it latches the phase and the engine's phase parameter
(`BH.BATCH.XC03.PARAM`: the grain bill in kg for MILL, the minutes of a mash
rest, the boil, and the whirlpool stand; 0 keeps the program's default), and
it forwards the engine's accepted-request count to the brewhouse panel
(`XC02` to `XI03`). Its timed steps count the scans they run, so a hold keeps
the time already served; the mill runs 2 s per kg (17 minutes for the 503 kg
grain bill at the simulated mill's rate), counted only while its running feedback
is on; and the HLT gets steam only while its
low-level switch is made, the fail-safe sense. plc-cellar runs one
fermentation profile (the ferment, diacetyl-rest, and crash setpoints, for each
fermenter whose `CEL.PROFILE.HSnn.AUTO` is on) and two fixed spunding steps, and has no
transfer sequence: it permits the pump that the crew starts. plc-packaging
coordinates the machines' own PackML state machines (it is not the Beckhoff
port) and holds a command on them for two seconds, because ot-sim passes only
the last value of an output on to the simulation, once a second: a shorter one
could be written and cleared between two steps. A command given meanwhile
waits its turn, the last one given taking the place of one that waits, and a
Stop or an Abort goes out at once. plc-power reads the ATS controller's clock
(`PWR.GEN.KI01` to `KI03` on gen-ats: minute of the day, date, month) and
schedules from it: the weekday on-peak shift (17:00-21:00, and from 16:00 in
June to September; not on the tariff's holidays, which the clock flags in `PWR.GEN.XS01`), the overnight and
brew-day recharge, the monthly demand reset, and a Wednesday 10:00 genset
exercise that never runs during an outage or load shed. It trusts the clock
only while it is in range and advancing, and falls back to demand-cap dispatch
otherwise ([§7.3](#73-power-control-plc-power)). The schedule's times and
rates (Wednesday 10:00, 32 minutes, 30 kW recharge, 50 kW shift) are choices
made here, not values from a source.

**v4 plugins per PLC.** Each PLC runs `modbus_master` to poll its RIO, plus
one northbound plugin:

| PLC | Northbound plugin |
|---|---|
| plc-brewhouse | `opcua` |
| plc-packaging | `s7comm` |
| plc-cellar, plc-utilities, plc-power | `modbus_slave` |

**Provisioning (v4).** The `openplc-v4` spike chose v4 (runtime v4.3.2, run in
Docker only; a VM reboot and VM RAM were not tested). v4.3.x is strucpp-based,
so the runtime compiles generated C++, not MatIEC output, when a ZIP is
uploaded.

1. **Build the program ZIP.** `plc/plc-cellar/build_zip.sh` builds the ci
   slice's ZIP and `plc/common/build_zip.sh` the ZIPs of all five PLCs for the
   full and lite variants (`topology/phenix-injects/openplc/<variant>/<plc>.zip`, with
   the alarm logic generated from `alarms.json` and the strucpp
   `debug_map.json` inside; [plc/common/README.md](../plc/common/README.md)). Both
   build headless, with strucpp pinned at v0.8.1 (`c66424cd`), and the ZIPs are
   committed through Git LFS. This compiler computes `REAL` in single precision,
   as IEC 61131-3 defines it. The OpenPLC Editor (4.3.3 or later, as the runtime reports in
   `/api/capabilities`; runtime 4.4 asks for 4.3.5) stays optional. The ZIP must carry:
   - `generated.cpp`, `generated.hpp`, and `generated_debug.cpp`
   - `defines.h`, with the real `PROGRAM_MD5`
   - `strucpp_runtime/include/`
   - `conf/<plugin>.json` for each plugin
   - `retain.conf`, which turns on the runtime's store for `VAR RETAIN`
     variables (the ZIPs of all five PLCs; the ci slice's has none)

   Without `generated_debug.cpp`, `start-plc` answers `START:OK` but the
   program never loads (`undefined symbol ...debug_array_count`, and the
   status stays `STATUS:EMPTY`).
2. **Plugin configs.** A plugin with no matching `conf/<name>.json` is
   disabled, and a ZIP with no `conf/` disables all of them.
   - `plantgen` generates `modbus_master.json` and `modbus_slave.json`, with an
     explicit `buffer_mapping`
     ([§12.5](#125-addressing-conventions-high-off-by-one-risk)).
   - The `cherrymountain` app generates the `opcua` and `s7comm` configs.
     `conf/opcua.json` needs `format_version: 2` and a per-variable `size`, and
     it addresses each variable by `arr`/`elem` from the compile's
     `debug_map.json`, not by name. The app therefore derives OPC UA configs
     from the compiled program, not from `plant.yaml` alone.
   - OPC UA must bind `0.0.0.0`. The template's `localhost` endpoint starts but
     refuses remote clients, so the endpoint is rebound to the PLC's CTRL
     address.
3. A boot script repacks the ZIP with that node's plugin configs.
4. The script creates the admin user (`POST /api/create-user`), logs in,
   uploads the ZIP (`POST /api/upload-file`, field `file`), polls
   `/api/compilation-status`, and calls `/api/start-plc`. `START:OK` does not
   prove the program loaded, so the script then polls `/api/status` for
   `STATUS:RUNNING`. The runtime sets `compilation-status` to `COMPILING`
   before it answers an accepted upload (read in the source of v4.3.2, and
   checked by `tests/integration/openplc_provision.sh`), so the state of the
   previous build cannot be taken for this one. As a guard against
   a version that changes this order, the script and `cm_plc_tool.py` accept a
   final state only after a busy state, or after a 60-second grace.
   `cm_plc_tool.py --json` prints the outcome as one JSON object for scripted
   use. **An upload stops the PLC**, and its outputs read 0 until the new
   program runs ([§9.6](#96-implementation-status-and-validation)).
5. The runtime auto-starts the program on later boots (checked with a
   container restart only).

**What a restart keeps.** With `retain.conf` in the ZIP the runtime stores the
`VAR RETAIN` variables every second and restores them before the first scan. It
drops them when the program's MD5 changes, so a new program starts from its
defaults, and the store is on the VM's disk, which a new start of the phenix
experiment rebuilds. Four programs keep something, and plc-packaging keeps
nothing:

- plc-power: the month's peak and its month, the hold of a month change while the
  meter still shows the old month's demand, the day of the last genset exercise,
  and the operator's battery hold.
- plc-cellar: the entry permits and the violation latches
  ([§6.8](#68-confined-space-entry-lockout)).
- plc-utilities: the CO₂ shutoff latch
  ([§6.7](#67-cellar-co2-life-safety-interlock)).
- plc-brewhouse: that a brew is between its lauter and the end of its knockout,
  so the hot liquor tank's fill valve stays shut
  ([§6.3](#63-areas-equipment-and-control-strategies)). It does not keep the
  phase.

**A stall, a crash, and OPC UA after a stop.** Measured in Docker with v4.3.2, on
a loaded machine, so the times are long:

- **A stall of about 1 s stops the PLC.** The runtime's watchdog acts when one scan
  takes 10 periods of the 100 ms task. A runtime that was paused for 0.6 s went on;
  pauses of 1.5, 4, and 12 s ended, all but one, with every output at 0 and the
  state `ERROR`. (v4.4.1 restarted in a safe mode without the program after 4 s.)
  The runtime does not start the program again. `cm-openplc-watch.service` on
  each PLC does: it asks for the status every 10 s and calls `start-plc` after
  two readings of `ERROR`, because the runtime says `ERROR` for a moment too
  while its core starts. The outputs are thus 0 for about half a minute. A
  program that faults again waits 10 s, 20 s, 40 s, and up to 10 minutes for its
  next start, until it has run for 10 minutes. The unit leaves every other state
  alone. `STOPPED` is a stop by a person, an engineer or an attacker, and stays
  visible in SoH until somebody starts the program. The journal of the unit has a
  line for every start. The script was run against v4.3.2 in Docker, and the unit
  under systemd 255 in a container with a stand-in for the runtime. A phenix host
  that is short of CPU could stall several PLCs at once, so keep the host's load
  below its number of cores.
- **A crash of the runtime's core repairs itself.** The remote I/O keeps the last
  commands until the web server has started the core and the program again: 17 to
  24 s, and about 90 s after three kills in a row. The outputs can read 0 for
  about 0.3 s when the PLC comes back. After three crashes within 30 s the runtime
  starts in the safe mode (read in the source).
- **`STATUS:RUNNING` does not mean that OPC UA answers.** After a stop, port 4840
  stays open and the open sessions hang. After the next start, plc-brewhouse's
  server answered 9 to 27 s later than the status said `RUNNING`, and a connected
  client then recovered by itself. v4.4.0 fixes this.
- **The S7 server needs a patch.** Snap7 gives the `s7comm` plugin the size of a
  request in elements of the type that the client names, and the address of a bit in
  bits. The plugin of v4.3.2 takes both for bytes. A client that wrote a `WORD`, an
  `INT`, or a `REAL` got an OK and nothing was stored, one that read it got 0, and a
  bit was looked for at another address. FUXA reads the data blocks as bytes and writes
  a tag as one `WORD`, so the values of plc-packaging were right on its screens and the
  operator's buttons did nothing. The `cm-openplc` build patches the plugin
  ([images/README.md](../images/README.md#cm-openplc)): a request that is answered OK is
  done, whatever its type, and one that goes past the end of a block is refused whole.
  The fault is in the server and every S7 client meets it, so FUXA is left as it is.
  v4.4.1 and the development branch of December 2026 have the same file, so the patch
  stays with an update; another version of the file fails the image build.

**Memory.** With all four plugins (`modbus_master`, `modbus_slave`, `opcua`,
`s7comm`) running and a program of three variables, the container used 161 MiB
at steady state. The compile sets the peak: the five full programs took 275 to
360 MiB with three compile jobs at a time (`tests/integration/plc_zips.py`), so
a PLC VM of 1 GB should have room. The runtime's `compile.sh` caps parallel jobs at the
smaller of `nproc - 1` and the RAM in GB.

**v3 fallback.** The spike found v4 can be provisioned unattended, so v3 is
retired. For reference, the pattern would have been GRFICSv3's: bake
`compile_program.sh <prog>.st` into the image, and inject `openplc.db` (with a
`Programs` row and `Start_run_mode=true`), `active_program`, `st_files/`, and
`mbconfig.cfg`. v3 is archived, has no OPC UA, and gains DNP3, so a range whose
brewhouse PLC serves OPC UA cannot fall back to it.

### 12.2 FUXA (two instances)

**Version and build**

- Pin FUXA exactly. `cm-fuxa` builds the v1.3.6 release (commit `56f97035`)
  from source on Node.js 22, the line FUXA's documentation names and its own Docker
  image is built on. The ci integration test runs the published 1.3.6 image.
- The pin is a release and not a commit of FUXA's `master`, which has two later
  changes of interest: an OPC UA driver that monitors a tag again after its first
  attempt failed, and a lockfile that `npm ci` accepts. Neither gap hits this range.
  OpenPLC's OPC UA server creates every node before it listens, so no tag can be
  missing when FUXA connects, and a monitor that fails because the connection breaks
  is set up again with the next one. In a test, a stand-in server with the brewhouse's
  77 tags was killed or frozen 25 times just after the driver of FUXA 1.3.6 connected.
  Monitors failed in each of the 19 rounds, and all 77 tags came back each time. The
  image build gets fixed package versions without `npm ci`
  ([images/README.md](../images/README.md#cm-fuxa)). Both changes come with the next
  release ([FUTURE_WORK.md](FUTURE_WORK.md)).
- Node.js stays on its 22 line, which is maintained until 2027-04-30, for the same
  reason: FUXA is built and documented on it, and no defect of 22.24.0 that a later
  line fixes was found to affect this server.
- The drivers (Modbus, OPC UA, S7, BACnet) are not baked into FUXA: they are
  optional npm packages, about 90 MB for `modbus-serial`, `node-opcua`, `node-snap7`,
  and `node-bacnet`. The image build installs the four into
  `server/node_modules` at the pinned versions in [§15.7](#157-images), so the
  range runs offline. (FUXA's on-demand route, `POST /api/plugins`, is not
  used.)

**Provisioning**

- The `cherrymountain` app generates the project JSON from `plant.yaml`
  (devices, tags, alarms, DAQ settings) with `topology/fuxa/build_project.py`: for ci
  the Cellar graphic, and for full and lite the process graphics and a
  generated table per device for both scada-fuxa and bas-fuxa. FUXA opens
  a view by its name (`/home?viewName=<name>`, the kiosk URL), so the names are unique:
  the graphic is "Cellar" and plc-cellar's generated table "Cellar points". The
  committed copies (`topology/fuxa/<variant>/<host>-project.json` for full and lite,
  `topology/fuxa/scada-fuxa-project.json` for ci) are checked current by the
  `cm-fuxa-check` hook. OPC UA tags address `ns=2;s=<tag>` and S7 tags
  the data blocks the app gives the `s7comm` plugin (DB1 %QW, DB2 %IW, DB3 %MW,
  DB4 %IX, DB5 %QX).
- Tag IDs are deterministic (derived from tag names), so the views stay
  bound across regenerations.
- `mysettings.json` goes in `server/_appdata/` and is injected with
  `secureEnabled: true`, a `secretCode` (so tokens survive restarts),
  `daqstore` (InfluxDB 2), and `nodeRedEnabled: false`. FUXA has no
  admin-password setting.
- A boot script waits for port 1881 and then:
  1. Signs in as the seeded `admin`/`123456` (`POST /api/signin`).
  2. Sets the range admin password through the users API (`groups: -1`, and
     `info` must be the JSON string `"{}"`).
  3. Adds the `operator` account (`groups: 2`, FUXA's Operator group) with
     `fuxa_operator_password`, checks that it signs in, and checks that it
     cannot use the users API. A re-run leaves a correct account alone and
     repairs a wrong password or group.
  4. POSTs the project to `/api/project` with the admin token, then reads it
     back until every device in `FUXA_EXPECT_DEVICES` (written by the app;
     default every device of the file but FUXA's own server device) is there. A re-run first GETs
     `/api/project` and, when FUXA already holds the same devices with the same
     tag counts, skips the POST and the runtime restart it causes.
  5. Checks that FUXA's runtime polls. FUXA serves a stored project whether or not
     its runtime started, so the script reads the devices' connection-status tags
     (`GET /api/getTagValue`; the builder puts one per device on FUXA's own server
     device) until the time of the last poll advances. If it does not, a re-run
     POSTs the project again, and after a POST the script fails. It logs which
     controllers answer and does not fail on one that is still booting.

  The script ran three times against a FUXA 1.3.5 container (import, skipped
  re-run, a missing device failing) and, operator step included, against a
  FUXA 1.3.6 server at the image's pin with `secureEnabled` on (a first run,
  then a re-run that changed nothing). After it, the seeded password no longer works, and tokens
  survive both the runtime restart and a full restart of FUXA.
- **Who may do what** (FUXA 1.3.6 source, and seen in a browser against that
  server): a guest, which is any client with no session, sees every view and
  alarm and may write nothing; a write opens FUXA's sign-in box. Any signed-in user
  may write tags from a view. Only an administrator
  (`groups` -1 or 255) may open the editor or use the project, users, and
  settings APIs, and REST `POST /api/setTagValue`. Two of these rules hold only
  because the generated project says so, since FUXA lets anyone acknowledge an alarm
  or run a server script that names no user group: each alarm names the Operator
  group, so `operator` and `admin` acknowledge it, and the batch engine's script
  names the Administrator group, so `POST /api/runscript` does not run it for
  anyone else. A user who is not an administrator gets the project without its
  server scripts. A person signs in from their
  own browser with the `operator` account, and the session lasts 12 h
  (`tokenExpiresIn`); the HMI kiosks sign in as `operator` by themselves
  ([§15.9](#159-operations), "FUXA kiosk login").
- **`POST /api/project` replaces the whole project.** It clears everything
  first, so it wipes the built-in FuxaServer device (id `0`) unless the posted
  project includes it. The generated projects include it.
- **Tag address formats:**
  - OPC UA: the node id string.
  - S7: `DB<n>.DBW<byte>`, or `DB<n>.DBX<byte>.<bit>` for a bit.
  - Modbus: a 1-based address plus `memaddress` 400000, 300000, 100000, or 0.
    `socketReuse: ReuseSerial` on the device makes a write wait for the poll. FUXA
    otherwise sends it while the poll waits for a reply, and OpenPLC's Modbus server
    (pymodbus 3.11.2) loses one of two requests that arrive together: in Docker, 8 of
    1448 writes were not stored, and none of 1468 with the setting. It has a cost. After
    the link to a PLC was cut for one or two minutes, FUXA showed fresh values 15 to 49 s
    after its return, and 1 to 23 s without the setting. A write during a cut of some
    seconds waits and is carried out when the link is back. While a PLC is away, each
    retry leaves listeners on the shared socket: after 720 of them, about two hours, a
    poll takes 0.05 s longer, until FUXA restarts.
  - BACnet: `<type>-<instance>`, with `memaddress` set to the remote device
    instance.
- **Verified in the spike:** FUXA's own OPC UA, S7, Modbus TCP, and BACnet
  drivers read live values from the OpenPLC v4 plugins and a BACpypes3
  responder. The spike wrote nothing over S7, and so it did not find the fault of the
  S7 server ([§12.1](#121-openplc-v4-runtime-v3-fallback)). FUXA's process RSS was
  174 MB with four devices polling at 1 s.
  A posted project's views were seen rendered in a browser against FUXA 1.3.6 ([topology/fuxa/README.md](../topology/fuxa/README.md#the-brand-on-fuxas-screens)).
  Not done: a 10-minute memory soak.
- **Every tag that an operator may write, checked in Docker.** A FUXA 1.3.6 server with
  the generated projects wrote each one, over S7, OPC UA, Modbus, and BACnet, and
  another client read it back at the PLC (the five full programs on OpenPLC, with the
  offline simulation as their field) or at the BACnet module. On the packaging views, in
  a browser, Reset, Start, Stop, Hold, Unhold, the mode, and the speed reached the
  simulated line. Some values change after they arrive, as meant: the program clears a
  command that it has taken, limits a setpoint to its range, and writes a fermenter's
  setpoints itself while that fermenter's profile is on. FUXA cuts a Modbus value to a
  whole register, so a setpoint can arrive 0.01 low (2.55 vol as 2.54, 4.6 as 4.59).

**scada-fuxa (process)**

- **Views** (ISA-101 high-performance style; `topology/fuxa/hmi_views.py`, drawn with
  `topology/fuxa/hmi_kit.py`; [topology/fuxa/README.md](../topology/fuxa/README.md#the-process-graphics)):
  - **The hierarchy.** *Overview* is level 1: the whole plant on one screen,
    product moving left to right, nothing to operate, each panel a link to
    its area. *Brewhouse*, *Cellar*, *Packaging*, *Utilities*, *Power* (the
    one-line diagram), and *Cellar CO2* are level 2, the screens an area is
    run from. *Batch* and a generated *points* table for each device
    (every tag it has, and a box for each one an operator may write) are
    levels 3 and 4. There is no separate Alarms or Trends view: FUXA's header
    has the alarm list, and each level-2 screen carries the trends of its
    own area.
  - **Color.** Equipment is gray on a gray ground; muted media colors show
    what is in a vessel or a pipe, and one blue shows running or open. The
    four alarm colors of [§15.11](#1511-brand) appear only in alarm flags,
    and a flag is also a shape with its priority's number, so it reads
    without color. Every alarm of the project has a flag on at least one graphic,
    beside the value it watches (the batch engine's five are in the Batch panel of
    *Brewhouse*); a test holds this.
  - **Values in context.** A measurement with limits is a scale with the
    alarm limits of `alarms.json` as marks and a marker at the setpoint; a
    level fills its vessel's shape. The band over the demand bar moves with the
    target that the operator set. A fermenter has no level transmitter, so
    its color shows what it holds: empty, then wort that turns to beer as the
    extract falls.
  - **Controls.** A box or a button is drawn only for a tag the plant model
    marks `read-write`; the kit refuses any other at build time. So the
    breakers, the generator, and the spunding setpoints show and cannot be
    operated here, as in the points tables.
- **Alarms** are generated from the rationalized definitions in `plant.yaml`.
- **Server scripts:**
  - The ISA-88 batch engine (`topology/fuxa/batch_engine.js`,
    [topology/fuxa/README.md](../topology/fuxa/README.md#the-brewhouse-batch-engine)), the one
    server script built: it is in the full and lite scada-fuxa projects, run
    by FUXA every second, with the BeerJSON recipe embedded by the builder.
    For each of a brew's eleven phase runs it writes the setpoints and the
    parameter, commands Start, waits for Complete, and commands Reset. It
    keeps its whole state in restorable tags of FUXA's own server device
    (`BATCH.*`), so a FUXA restart resumes the batch. It starts a brew only
    when the PLC is Idle, no brewhouse vessel is in entry, and plc-cellar
    reports a fermenter that is empty and ready for wort; it holds the batch with an alarm
    on a phase timeout, an unanswered command, or a lost PLC link. The time in
    which plc-power reports no 480 V service, or load shed, does not count
    against a phase: an outage of 5 minutes moves its limit by 5 minutes. A phase
    that has stood without power for 2 hours, in one outage or in several, is held
    with the same alarm and a reason of its own. An Abort ends
    when the PLC is Idle, however long the PLC takes to accept it. Brews come
    from the **Batch** view (Start, Hold, Restart, Abort, Reset) or from the
    brewhouse panel's request counter, which the brew schedule and the
    `start-batch` event press. The panel's second counter takes requests back whose
    brews have not started (`withdraw-batch`,
    [§9.6](#96-implementation-status-and-validation)). At the knockout it
    selects the reserved fermenter at plc-cellar (`CEL.KO.XC01.SEL`, its one write
    to that PLC), and starts the phase when the vessel's inlet is open. It writes the
    selection again whenever it is gone while the wort runs, and clears it after the
    phase or an Abort. An inlet that does not open in ten minutes raises the alarm of
    a fermenter that is not there, and the view says that it is the inlet. If the
    vessel is lost in the middle of a knockout (an entry, the CIP line), the operator
    selects another one that is empty and ready, and the engine goes on with it. A
    selection that somebody makes outside a knockout is left alone.
  - Not built yet ([future work](FUTURE_WORK.md#operator-tools)): a daily production report (PDF) with barrels packaged
    (bottles × 12 oz ÷ 3,968 oz/bbl, plus kegs), which supports the TTB
    records.
  - Not built yet ([future work](FUTURE_WORK.md#operator-tools)): a PackTags/OEE publisher that sends MQTT to the
    historian's Mosquitto on ISA-95 topics such as
    `cherrymountain/frontrange/packaging/bottling-line/packtags/...` (at a site of the
    fleet, the site's own name is the second level). The
    historian's Telegraf already subscribes ([§12.4](#124-historian-and-engineering-workstation)).
- **DAQ** goes to the InfluxDB 2 bucket `scada`.

**bas-fuxa (BAS)**

- BACnet/IP client to the three BAS devices, on the same VLAN, with no BBMD
  ([§8.1](#81-spaces-equipment-and-bacnet-devices); untested).
- Views: one *Building* screen drawn as a plan (taproom with RTU-1, cold room,
  the brewhouse hood and area exhaust, and the cellar from above with its four
  CO₂ sensors and purge fans), and the *Building points* table.
- Alarms. There is no occupancy schedule in FUXA: the building federate sets
  RTU-1's occupancy mode from its own taproom schedule, and bas-fuxa shows the
  mode read only, because FUXA's BACnet driver writes only analog and binary
  objects.
- DAQ goes to the InfluxDB 2 bucket `bas`.

**BACnet on scada-fuxa.** A FUXA BACnet device's `property.address` must be an
IP that exists on the FUXA host (its own interface), not the remote device. The
Who-Is goes to `255.255.255.255:47808`, so scada-fuxa, on OPS, reaches the BAS
devices through the BBMDs ([§10.4](#104-protocol-map)) and needs the I-Am
unicast rule in [§10.3](#103-conduit-matrix-default-deny-stateful-logged); a
real FUXA 1.3.5 did this in the `bbmd` spike. Health checks read a tag value,
not the connection state ([§8.1](#81-spaces-equipment-and-bacnet-devices)).

**HMIs** are Chromium kiosks, for example
`http://10.20.30.10:1881/home?viewName=Brewhouse`. FUXA's home page reads the
view from that query parameter; a name in the path (`/home/Brewhouse`) is
routed but ignored, and the start view opens instead.

### 12.3 ot-sim field devices

- **Repo and image.** Devices run `patsec/ot-sim`, pinned and rebuilt on
  Ubuntu noble (`cm-otsim`). The image adds a systemd unit for
  `ot-sim-cpu-module` and the Python packages of the new BACnet module, which
  the `cherrymountain` app injects from `topology/phenix-injects/otsim/`.
- **Noble for every node, DNP3 included.** ot-sim's README lists Ubuntu 20.04
  as the last known-good DNP3 build, but the `otsim-noble` spike built the C++
  DNP3 module (opendnp3 3.1.2) on noble with gcc 13.3 without patches, and the
  upstream end-to-end test passed (Class 0 scan, trip and close, through a
  Modbus gateway into HELICS and OpenDSS). The spike ran in Docker, not a VM
  image, and no systemd unit was tried. No focal image is needed.
- **Build recipe pins:**
  - Build `pyzmq` from source (`pip install --no-binary pyzmq`, which needs
    `libzmq3-dev`). The default wheel bundles a libzmq that collides with the
    one HELICS bundles, and the ot-sim I/O module segfaults. The CPU module
    then restarts the dying module, and the retry fails with `duplicate
    federate name detected`, which hides the crash.
  - `pydnp3` does not build on noble, so it is not installed. The C++ DNP3
    master (`ot-sim-e2e-dnp3-master`, built with `-DBUILD_E2E=ON`) replaces
    it.
  - ot-sim's example OpenDSS federate needs `opendssdirect.py ~=0.8.4`: it
    opens terminal 0, and version 0.9 fails with `Invalid terminal index
    (0)`. The range's own power model does not do that and uses `~=0.9.4`.
  - Build only the Go modules the range runs (cpu, modbus, logic, and telnet).
    `make install` also builds sunspec, whose rule installs a tool at its latest
    version and with it a newer Go toolchain. noble's Go 1.22 builds the four;
    the image sets `GOTOOLCHAIN=local`, so a module that asks for more fails the
    build. An offline build must pre-seed the Go module cache.
  - A constraints list holds the version of every Python package, because
    ot-sim itself pins only `helics`.
  - The systemd unit puts both `/usr/local/bin` and the venv `bin`
    (`/opt/otsim-venv/bin`) on `PATH`, because the CPU module finds the other
    modules through `PATH`.
  - A root XML comment before `<ot-sim>` makes the C++ DNP3 module reject the
    config ("missing root 'ot-sim' element").
  - Import `helics` before `zmq` in one process: both ask for `libzmq.so.5`, and
    libhelics needs symbols that only its own copy exports.
  - opendnp3 reached its end of life on 2022-09-01 and gets no fixes. It stays
    because ot-sim is built on it, and its DNP3 ports are reachable only inside
    the range.
- **Values on the message bus.** The I/O module publishes every value on each
  HELICS step. Upstream sends an unchanged value only on every 60th step, which
  is one minute here, so the image build patches the module
  (`FULL_STATUS_STEPS = 1`). ot-sim's Modbus server keeps what a client wrote
  until the next value comes. Without the patch, a write that the simulation
  refuses or limits read back as accepted for about 50 s in a lab, and a
  restarted Modbus module took 57 s to serve the right values (with the patch,
  1 s and 2 s). The BACnet module calls a value stale after 150 s, so a missing
  patch would not put its steady points in fault. The ot-sim commit that the
  range used before (`9dc33047`) also logged every value, about 1.7 GB a day on
  a device with 76 tags.
  The patched module sends no value that has not come yet, either. HELICS reads true
  and -1e49 for a value that nobody publishes, which would be every CO₂ tier and the
  horn at bas-vent while a federation runs without sim-building.
- **Leaving the federation.** The same patch makes the I/O module leave the HELICS
  federation at SIGTERM, and keeps a restarted one from joining a running
  federation. The CPU module does not start it itself: it starts the member process of
  `cm-federation`, which starts the I/O module in each new federation
  ([§15.9](#159-operations)). The `cherrymountain` app writes this into the config.
  `tests/otsim` proves all three against a real broker.
- **CPU API.** Bound to `127.0.0.1:9101` on every device
  ([§10.1](#101-zones-and-conduits-purdue-model--isaiec-62443)).
- **Configs.** The phenix `ot-sim` app generates
  `/etc/ot-sim/config.xml`:
  - All devices are `fd-server` hosts, except `rtu-der` (`fep`) and
    `utility-derms` (`fd-client`, the DNP3 master).
  - Device types come from a custom `infrastructures: brewery:` map
    generated from `plant.yaml`.
  - Every device is HELICS-backed, which the app requires for fd-servers.
  - The app gives a FEP and its DNP3 master every register of the devices behind
    it. The `cherrymountain` app takes the ones out that are not in plantgen's
    `dnp3/rtu-der.json` ([§7.5](#75-utility-der-link)). If a point of that file is
    missing, the start fails.
  - The app counts the points of a device in the order of the scenario's keys, and
    gives a register or an index no other number. phenix hands it the keys in
    alphabetical order, as Go writes a map. plantgen counts in the order of
    `plant.yaml`, and the PLCs poll by its numbers. So the `cherrymountain` app puts
    plantgen's number on every Modbus register and DNP3 point
    ([§12.5](#125-addressing-conventions-high-off-by-one-risk)). Without it, the PLC
    would read the gravity of a fermenter as its pressure: the configs that the ot-sim
    app wrote in a dry run on 2026-12-26 had the two swapped
    ([§17](#17-testing-and-validation)). No PLC polled them.
- **Local logic.** OEM-style logic is meant to run in each device's ot-sim
  `logic` module:
  - glycol-chiller compressor staging
  - BAS local interlocks
  - the pv-inverter `min(site_limit, utility_limit)` rule
  - relay-main overcurrent trip

  In the current build all four live in the simulation federates (the
  chiller staging in `utilities`, the BAS interlocks in `building`, and the PV
  limit and the overcurrent trip in `power`). The ot-sim `logic` blocks are [future work](FUTURE_WORK.md#control-and-safety)
  ([§9.6](#96-implementation-status-and-validation)).
- **Serial.** ot-sim supports Modbus RTU natively, as master and as server: a
  `<serial>` block (`device`, `baud-rate`, `data-bits`, `stop-bits`, `parity`,
  `timeout`) replaces `<endpoint>` in the Modbus module. No ot-sim change is
  needed. It ran over the phenix `serial` app ([§15.2](#152-apps)). The image
  for an RTU node also needs libzmq5, libczmq4, and libxml2.
- **Telnet.** `relay-main` also runs the ot-sim `telnet` module, reachable
  only from FIELD-PWR ([§10.4](#104-protocol-map)). The phenix ot-sim app does
  not render it, so at pre-start the `cherrymountain` app (which runs after it)
  takes the `config.xml` the ot-sim app rendered for relay-main and adds the
  CPU `module` entry and a `telnet` element on relay-main's FIELD-PWR address,
  port 23 (plant.yaml `hosts.relay-main.app.telnet`).
- **EWS credentials.** The app writes `/etc/default/cm-ews` (0600) with the
  OpenPLC account it creates on every PLC, which `cm_plc_tool.py` reads.

### 12.4 Historian and engineering workstation

**historian**

- InfluxDB 2 OSS, with buckets `scada` and `bas`, and `oee` from Telegraf. Each
  bucket has an explicit retention of 30 days (`historian.retentionHours`, 720
  by default; 0 keeps data forever). `cm-historian-provision` passes it to
  `influx setup` and `influx bucket create`, so an existing bucket keeps the
  retention it was created with. Thirty days is an operational window, not a
  records retention: TTB wants the brewery's daily records kept at least three
  years (27 CFR 25.300), and Colorado wants the excise books kept three years
  (C.R.S. 44-3-503(6)). The historian therefore keeps a fourth bucket,
  `records` (`historian.recordsBucket`), with a retention of 26,280 h, three
  years (`historian.recordsRetentionHours`). An InfluxDB task the app renders
  (`/etc/cherrymountain/cm-records.flux`, `cm-ttb-records`) copies, once a day,
  the last value of each series a TTB or excise audit draws on from `scada`:
  the packaging counts and rejects (line, filler, kegs), the bright-tank
  levels, and the fermenters' extract (`historian.recordsTags`). FUXA stores all
  of them: a tag that it does not store never reaches the bucket. That was
  chosen over raising the `scada` retention, which would keep three years of
  every raw sample on a 12 GB disk; the daily copy is a few thousand points a
  year. FUXA's daily production report and batch records stay the record of
  record (the report is not built yet, [§12.2](#122-fuxa-two-instances)); the
  bucket is the retrievable copy 27 CFR 25.300 allows. The task and the
  dashboard select series by `name`, the tag key under which FUXA's InfluxDB 2
  store writes a tag's name (the measurement is the tag's id and the field is
  `value`). They first filtered on `tag`, which FUXA does not write, and returned
  nothing: checked against FUXA's source and an InfluxDB 2.9.1 holding points
  written by FUXA's own module, and run in Grafana 13.3.4 as the anonymous viewer
  against an InfluxDB 2.10.1 holding points with the same tags; not run with FUXA
  writing. The task's query, run by hand, copied the last values into `records`;
  the schedule itself has not fired.
- It stays on InfluxDB 2, although InfluxDB 3 Core is the vendor's current version:
  InfluxDB 3 does not support Flux, which the dashboard's queries and the records
  task are written in, and it has no Flux tasks. The vendor keeps Flux in
  maintenance mode and still supports it for 2.x. A move would mean rewriting the
  queries in SQL or InfluxQL and replacing the task.
- Telegraf runs `mqtt_consumer` for PackTags, plus host metrics. It retries a
  broker that is not up yet instead of exiting, which would stop the host metrics
  too.
- Grafana is provisioned with dashboards for fermentation curves, OEE,
  energy (kWh/bbl against the BA benchmark), monthly demand cost, and
  glycol plant health. As built, the app renders one starter dashboard
  (`cm-plant`: fermentation temperatures, apparent extract, and, where the plant
  has packaging, PackTags);
  the energy, demand-cost, and glycol panels are not built
  ([future work](FUTURE_WORK.md#operator-tools)).
- Mosquitto is the MQTT broker, with one listener on every address. A listener
  bound to the node's own address made it exit when it started before phenix had
  set the address, and after five such starts systemd gave up on the unit.

**ews**

- Ubuntu desktop with the OpenPLC Editor, a browser (FUXA editor, OpenPLC
  REST), Wireshark, mbpoll, BAC0, pymodbus, and the asyncua command-line
  tools (`uals`, `uaread`, `uawrite`, `uacall`). opcua-client needs
  Python 3.14 and noble ships 3.12.
- xrdp, for vendor and Guacamole sessions.

### 12.5 Addressing conventions (high off-by-one risk)

| Component | Convention |
|---|---|
| ot-sim (phenix app) | Literal register numbers: coils from 1, discrete inputs from 10001, input registers from 30001, holding registers from 40001. ot-sim stores and matches the literal number in its config, so the first input register is read with FC4 at 30001. The number is plantgen's, which the `cherrymountain` app puts into the config ([§12.3](#123-ot-sim-field-devices)). Analog points must set `data-type: uint16`, because the app defaults to int32 (two registers); plantgen emits it |
| OpenPLC v4 `modbus_master` | Its own JSON config of start addresses and sizes per device |
| OpenPLC v4 modbus_slave (4.3.2) | Coils are %QX bits from 0 (then %MX). Discrete inputs are %IX. Input registers are %IW only, from 0. Holding registers are segmented back to back: %QW (qw_count), then %MW, then %MD (2 registers each), then %ML (4 each). %MWn is at holding qw_count + n (for plc-cellar, %MW0 = holding 106 in full and lite, 104 in ci). Each count is clamped to the program's own image table (highest located index + 1), and a segment's start moves when an earlier count changes. plantgen writes tight counts as an explicit buffer_mapping, so nothing is clamped. v3 map for reference only: %QW 0–1023, %MW 1024–2047 |
| FUXA Modbus | `memaddress` area (0, 100000, 300000, 400000) plus a **1-based** `address` (FUXA subtracts 1) |

`plantgen` ([§16](#16-new-and-extended-software)) assigns every address
from `plant.yaml` and renders all three formats from one source.

Registers are kept **contiguous**. OpenPLC and FUXA both read blocks, and
ot-sim rejects reads of unconfigured addresses. A CI check fails on gaps or
mismatches. The unused %QW0–99 and %QX bytes below the RIO block are inside the
exposed ranges and read 0.

### 12.6 Plant tag database

`topology/plant/plant.yaml` is the single source of truth. It covers every area:
44 hosts, 588 tags (`topology/plant/generated/full/tags.json`), and 106 rationalized alarms
([§6.5](#65-alarm-philosophy-isa-182)). The sketch:

```yaml
site: {name: CherryMountain Brewery, elevation_ft: 5200, ambient_psia: 12.1}
areas:
  - id: CEL
    units:
      - id: FV101
        federate: cellar
        rio: rio-cellar
        plc: plc-cellar
        tags:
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
          - {id: TV01, desc: FV-101 side glycol valve, type: binary-read-write}
```

The slave addresses depend on the PLC's whole located set: adding a %QW moves
every %MW, so regenerate and rebuild the ZIP together
(`python -m plantgen`, `python sync.py`, then `plc/common/build_zip.sh --all`,
or `plc/plc-cellar/build_zip.sh` for ci). `sync.py --check` fails when a
committed ZIP's `conf/` files or `PROGRAM_MD5` are stale, in all three
variants; where a ZIP is still a Git LFS pointer, it skips that ZIP. The integration test pins the clamp and segment rules
by uploading two deliberately different `modbus_slave.json` files.

## 13. Vendor remote access

```mermaid
%%{init: {"sequence": {"width": 120, "actorMargin": 25, "boxMargin": 6}}}%%
sequenceDiagram
  participant V as vendor-ws<br/>(Ridgeline)
  participant E as fw-edge
  participant W as dmz-vpn<br/>(WireGuard)
  participant G as dmz-jump<br/>(Guacamole)
  participant O as fw-ot
  participant S as ews
  participant P as PLCs
  V->>E: UDP 51820 to<br/>203.0.113.2
  E->>W: DNAT to<br/>10.10.20.10
  W-->>V: tunnel up<br/>(AllowedIPs = dmz-jump only)
  V->>G: HTTPS login + TOTP<br/>(session recorded)
  G->>O: RDP 3389<br/>to ews
  O->>S: allowed<br/>(dmz-jump -> ews only)
  S->>P: OpenPLC REST 8443 /<br/>SCADA protocols
```

The EWS-to-PLC leg is TLS (OpenPLC REST on 8443), so a program change is
detected from session metadata and the EWS's logs, not from request contents
([§14](#14-blue-team-monitoring)).

**Controls**

- **WireGuard keys and config.**
  - `plantgen` writes the tunnel addresses (10.99.0.0/24: dmz-vpn .1,
    vendor-ws .2) and placeholder key pairs (X25519 from a fixed seed) into the
    scenario. At configure the `cherrymountain` app replaces those keys with
    per-experiment ones (`wireguardKeys: generate`, the default) and keeps
    them in the experiment directory, so the committed keys never protect a
    running range.
  - The phenix `wireguard` app only renders `/etc/wireguard/wg0.conf` from
    that metadata. With `boot: true` it enables `wg-quick@wg0`.
  - On vendor-ws, the gateway peer's AllowedIPs send only dmz-jump
    (`10.10.20.11/32`) into the tunnel; on dmz-vpn, the vendor peer's
    AllowedIPs accept only its tunnel address (`10.99.0.2/32`).
- **Forward policy on dmz-vpn.** AllowedIPs on the vendor's laptop do not
  limit where a decapsulated packet goes next, and dmz-vpn forwards without NAT,
  so a rewritten laptop config would otherwise reach the whole DMZ. The
  nftables ruleset `topology/phenix-injects/wireguard/nftables-wireguard.nft` (table
  `inet cm_wireguard`, loaded by `70-wireguard.sh` before the tunnel comes up)
  sets the `forward` chain policy to drop and allows only:
  - established and related replies, and
  - the vendor tunnel address (`10.99.0.2`, arriving on `wg0`) to dmz-jump
    (`10.10.20.11`) on TCP 443.

  Every other forwarded packet is logged with the prefix `[cm-wg-drop]` (rate
  limited to 5 per second with a burst of 10) and dropped. The Wazuh agent on
  dmz-vpn reads the line from `/var/log/kern.log`, and rule 100105 (level 12, in
  `topology/phenix-injects/wazuh/cherrymountain_rules.xml`) alerts that the vendor peer
  tried to reach something other than dmz-jump on TCP 443; ten such packets in a
  minute also raise the scan alert, rule 100106. The `input` and
  `output` hooks stay open, because the host answers the handshake on UDP 51820
  and talks to ot-svc and Wazuh.
- **Peer events.** `cm_wg_watch.py` on dmz-vpn polls `wg show wg0 dump` and
  appends `peer_up`, `peer_down`, and `peer_roam` lines to
  `/var/log/cm-wireguard/events.log`, which the Wazuh agent reads (rules
  100201 to 100205). `/etc/logrotate.d/cm-wireguard` rotates it weekly or at
  10 MB, and `cm_wg_watch.py --once` prints each peer's state for debugging.
- **Tunnel routing.** dmz-vpn forwards decapsulated traffic onto the DMZ
  with the tunnel source address. dmz-jump routes 10.99.0.0/24 back via
  dmz-vpn, so Guacamole and Wazuh see the vendor's real tunnel address. No
  NAT is used.
- **Session controls.** Guacamole uses the TOTP extension, so DMZ hosts need
  time from ot-svc. Session recording goes to disk, and the recordings are
  blue-team evidence.
- **Named accounts per technician (IEC 62443-2-4).** There is no shared vendor
  login. The `cherrymountain` app renders a roster (`vendorTechnicians`,
  default `akim` and `jdiaz`) into `ridgeline.env` per experiment: each
  technician is `ridgeline-<name>` in Guacamole, with their own password and
  TOTP key, and on the EWS, with their own password. `cm_vendor_sql.py` gives
  each one private copies of the `ews-rdp` and `ews-ssh` connections
  (`ews-rdp-ridgeline-akim`, recording included) that hold that technician's
  EWS login, removes vendor credentials from the app's connections, and
  deletes the shared `ridgeline-tech` account of earlier versions;
  `70-ews-vendor.sh` creates the EWS accounts and locks the shared `ridgeline`
  one. Every Guacamole login, recording, EWS session, and `cm-plc-tool` event
  therefore names a person: the tool takes the name from the account of its
  process, and the SCORCH run starts it as the first technician. The event is a
  record of honest use, not proof, because every local user of the EWS can write
  such a line to syslog. Wazuh rules 100400–100402 key on the `ridgeline-`
  prefix, and 100403 alerts on a login as the shared account. vendor-ws's
  scripted session signs in as the first technician.
- **MFA strength (accepted training-range risk).** TOTP is not
  phishing-resistant: a real-time phishing proxy that relays the password and
  the six digits gets a session, and CISA's OT mitigations ask for
  phishing-resistant MFA on remote access. A real site would use FIDO2/WebAuthn
  (a security key or platform authenticator bound to the jump host's origin),
  or PIV/CAC certificates, through an identity provider in front of Guacamole
  (its SAML or OpenID Connect extension), and keep TOTP only as a break-glass
  factor. The range keeps TOTP on purpose: a scripted session can compute it,
  no authenticator hardware is needed, and a stolen-seed or relay attack is a
  scenario the SOC can be trained on. This is recorded as an accepted risk of
  the training range, not a recommendation.
- **Not implemented, by decision.** A per-session approval record (who
  approved, the window, the purpose) and time-boxed enablement of the vendor's
  WireGuard peer were excluded by the range owner; the approved-window rules
  of [§14](#14-blue-team-monitoring) stay time-of-day based.
- **Host access on the vendor path.** `ews`, `dmz-jump`, and `dmz-vpn` refuse
  root and empty-password SSH logins (and `ews`'s xrdp refuses root), so the
  only way in from the tunnel is the vendor account through Guacamole
  ([§15.7](#157-images)). Every other image built from `images/` refuses them too,
  because `fw-ot` filters between the zones and not inside one
  ([§10.3](#103-conduit-matrix-default-deny-stateful-logged)):
  a technician on `ews` shares a VLAN with scada-fuxa, historian, and ot-svc.
  With the phenix default, `ssh root@10.20.30.10` gave that technician the SCADA
  server, its secrets, and an address from which a write to a life-safety coil
  raises no alert. **Accepted risk:** every image keeps the phenix
  root console (VNC and cc), which the white cell needs; it is
  reachable only from the phenix host, never over the range network. On `ews`
  root's password is locked: the technicians have ordinary accounts there, and
  with the phenix default (an empty root password that PAM accepts) any of them
  became root with `su` or a polkit prompt. The console's autologin and cc do not
  use the password.
- **Failed logins are Wazuh's to count.** Guacamole 1.6.0 bans an address for
  5 minutes after 5 failed logins. Every vendor connection comes from the tunnel's
  one address (10.99.0.2), so the ban would lock out every technician and the
  scripted session when anyone guesses; it is off (`BAN_ENABLED: 'false'`), and
  rule 100304 reports the failures.
- **The gateway fails closed.** dmz-vpn turns IP forwarding on only after its
  nftables forward policy has loaded, on every boot, so a policy that does not
  load leaves a tunnel that reaches nothing.
- **Choke point.** The only conduit from the DMZ into L3 for vendor sessions
  is `dmz-jump → ews`. Logging conduits to the SOC are separate, so the EWS
  is the single choke point into L1.

**Range secrets and their exposure.** Every credential is range-only, but
the design keeps committed values out of running experiments where it can:

| Secret | Where it comes from | Exposure |
|---|---|---|
| OpenPLC, FUXA (admin, operator, and JWT `secretCode`), InfluxDB, Grafana, Guacamole admin, Wazuh enrollment, and the web passwords of Malcolm (`malcolm`) and the Wazuh dashboard (`admin`) | Generated per experiment by the `cherrymountain` app (`secrets.json`, 0600); rendered files replace the static injects. The Malcolm and Wazuh passwords reach their VMs in root-only files that only the provisioning units read; the Wazuh one is generated inside what `wazuh-passwords-tool.sh` accepts (8 to 64 characters of letters, digits, and `.+-`, with one of each class) | None committed for full and lite. The ci slice's static `fuxa.env`, `openplc.env`, and `mysettings.json` hold fixed values, used only when the ci topology runs without the app (the Docker integration test) |
| Vendor persona (per technician: Guacamole password, TOTP key, EWS password) | Generated per experiment (the first technician's in `secrets.json`, the others' in `vendor.json`, 0600) and rendered as `ridgeline.env` for dmz-jump, ews, and vendor-ws | The committed `topology/phenix-injects/guacamole/ridgeline.env` is a fallback for runs without the app |
| WireGuard private keys | Generated per experiment, at configure and again at a start that finds no `wireguard.json` | The scenario's fixed-seed keys are public in the repository and are replaced unless `wireguardKeys: scenario` |
| FUXA seed password `123456` | FUXA's own default | Changed by the provisioning script on first boot |
| SSH host keys and the machine id | Made once, when an image is built | The images are public, so the private host keys are too, and every VM of one image has the same keys and machine id. Accepted for the range: no client that it configures checks a host key, and no service in it goes by the machine id. A fix has to run before `ssh.service` on the first boot, and needs a booted VM to prove it |
| OpenSearch (ground truth), the event API, HELICS | No authentication | MGMT only, reached from the host through cc tunnels ([§15.3](#153-topology-modules-and-variants)); out of bounds for exercises |

This is the classic OT attack path (vendor credential → jump host → EWS →
PLC). It is documented as a design teaching point and as the primary attach
point for future adversary-emulation scenarios.

## 14. Blue-team monitoring

**Malcolm** (CISA, Apache-2.0)

- Zeek with the CISA **ICSNPP** parsers for BACnet, S7comm, DNP3 and Modbus
  extensions, EtherNet/IP, OPC UA binary, and more. In the spike, Malcolm
  26.10.0's Zeek 9.0.1 with ICSNPP logged Modbus, DNP3, and BACnet (including
  `bacnet_discovery` and `bacnet_property`).
- Suricata and Arkime full packet capture, with OpenSearch Dashboards.
- **Capture:** the `mirror` app mirrors OPS, HMI, CTRL, all FIELD VLANs,
  DERLINK, BAS, and DMZ over GRE to malcolm's `mirror` NIC
  (`setupOVS: true`, so the image includes openvswitch). Malcolm captures on
  the in-guest OVS port: Zeek and Suricata read it live, and the `pcap-capture`
  container writes it to rotating pcap files, which Arkime indexes (requirement
  7). The mirror capture spike passed only with the first two fixes below.

```yaml
- name: mirror
  metadata: {version: v1, mirrorNet: 172.30.0.0/16, mirrorVLAN: MIRROR, mirrorBridge: cherrymtn}
  hosts:
    - hostname: malcolm
      metadata:
        interface: mirror
        setupOVS: true
        vlans: [OPS, HMI, CTRL, FIELD-BH, FIELD-CEL, FIELD-PKG, FIELD-UTL, FIELD-PWR, DERLINK, BAS, DMZ]
```

- **What Malcolm sees:**
  - With more than one VLAN listed, the mirror app leaves out router and
    firewall taps (unless `forceMirrorRouted`), and OVS mirrors frames
    delivered to the selected VM taps.
  - A routed flow is therefore captured once per direction, at the
    receiving host, with no duplicates. The spike confirmed this for
    same-VLAN ICMP, a routed flow, and TCP/502.
- **What Malcolm cannot see:** flows the firewalls drop, traffic the
  firewalls originate, and the SOC VLAN itself. Blocked conduit attempts are
  visible only through VyOS firewall logs in Wazuh.
- **Capture requirements** (found with the `malcolm` spike, using the mirror
  app's `setupOVS`):
  1. **An OpenFlow flow in the capture VM.** The stock in-guest bridge
     (`phenix`) delivers only the first flooded frames to the capture port,
     because it learns the mirrored MACs on the `sniffer` port and then drops
     frames for them. The app's `setupOVS` script adds the flow
     `priority=1000,in_port=sniffer,actions=output:phenix` one time, at boot, and
     brings the `phenix` link up. Open vSwitch loses the flow when it restarts, so
     `cm-malcolm-capture.service` (enabled at boot by `99-zz-capture-flow.sh`) sets
     the same flow, and sets it again after each restart of Open vSwitch.
  2. **`options:df_default=false` on the host's GRE port.** The mirror's GRE
     packets carry the don't-fragment bit, so any frame that no longer fits the
     1500-byte underlay after the 42 bytes of GRE is dropped silently. With
     the option set, a 100 Mbit/s iperf3 run had 0.00% loss. Raising the MTU
     to 9000 did not help. The mirror app sets the option in the command that adds
     the port, on every cluster host, so there is no port without it.
  3. **Mirrored frames carry an 802.1Q tag.** Zeek and Malcolm handle it, but
     a pcap filter such as `icmp` or `tcp port 5201` does not match tagged
     frames without `vlan and`.
  4. **Suricata must not key a flow on its VLAN, and must take a one-sided
     stream.** A frame is mirrored at the tap of the host that receives it, with
     that host's tag, so the two directions of a routed flow (scada-fuxa to a PLC
     through fw-ot) carry different tags, and a flow whose other end is on no
     mirrored VLAN (utility-derms to rtu-der) has one direction only. Malcolm's
     Suricata keeps the VLAN in the flow key (`vlan.use-for-tracking`) and wants
     both directions before a TCP session is established, so every rule with
     `flow:established` or a Modbus or DNP3 keyword was silent on such a flow: on
     the test traffic re-tagged that way, 19 of the 40 rules fired.
     `topology/phenix-injects/malcolm/cm-suricata.yaml`, which `cm-malcolm-provision`
     puts in Malcolm's `suricata/include-configs/`, sets
     `vlan.use-for-tracking: false` and `stream.async-oneside: true`, and every rule
     fires (`tests/soc/test_detection_traffic.py`, Suricata 7.0.3). The file uses
     dotted keys, because a nested `stream:` block in an included file replaces
     the whole section Malcolm wrote. Zeek keys a connection on addresses and
     ports alone and needs neither. Malcolm's own containers confirm it: with
     the same traffic replayed into a stand-in for the mirror port (a veth pair,
     on which the kernel hands the 802.1Q tag to a capture socket as Open vSwitch
     does), `suricata-live` at 26.10.0 (Suricata 8.0.7) loaded the file and fired
     all 40 rules of that time, and `zeek-live` raised all 16 notices the test traffic can
     raise (the script's other two need a TLS session). Not yet seen on a VM:
     the tags as the mirror app delivers them
     (`tcpdump -e -nn -i phenix vlan` on a routed flow).
     The file also sets `stream.midstream: true`. Malcolm needs 10 to 15 minutes to
     come up, the pollers keep the TCP sessions they opened before that, and
     Suricata otherwise ignores a session whose handshake it did not see: a write to
     a RIO output over scada-fuxa's session raised no alert. When the first packet
     that Suricata sees of such a session comes from the server, it takes the server
     for the client, so the rules on plain TCP name the server's port and test no
     direction. **Known gap:** the Modbus rules (9000110 and 9000170 to 9000174) see
     no write on a session that was picked up that way, which is a matter of chance
     for each session. Zeek reads it the right way round, and `Life_Safety_Write`
     covers the life-safety coils.
  5. **Zeek extracts files, or the scanners see none.** Malcolm's
     `ZEEK_EXTRACTOR_MODE` is `none` by default, and file scanning (Strelka, YARA,
     ClamAV) scans only what Zeek extracts. The full profile sets `interesting`,
     the mode Malcolm recommends, and limits what the scanner keeps to 2 GB.
     Little in the plant's own traffic is a file in clear text (FUXA's pages over
     HTTP); the use is a tool or a document that an exercise moves over HTTP,
     FTP, or SMB.
  6. **One Zeek worker.** Malcolm's live Zeek starts two workers, which share no
     script state, and `cherrymountain.zeek` ties a PLC change to a vendor
     session on another connection through a global. The provisioning sets
     `ZEEK_LB_PROCS_WORKER_DEFAULT=1`.
  7. **Arkime gets its pcap from rotating files, not from its own live capture.**
     With a local OpenSearch, Malcolm captures with the `pcap-capture` container
     (netsniff-ng or tcpdump) and the `arkime` container indexes each file once it
     is closed; its configurator offers Arkime's own live capture (`arkime-live`)
     only to a sensor that forwards to another host. The reason is in the compose
     file: `arkime-live` runs on the host network, where the name `opensearch`
     does not resolve, so it waits for OpenSearch for ever, and its health check
     only asks whether that waiting script is running. The range's first
     configuration turned `ARKIME_LIVE_CAPTURE` on by hand and would have had Zeek
     logs and Suricata alerts and not one Arkime session or pcap.
     - The sensor uses tcpdump, because the tag must survive: Open vSwitch hands
       a mirrored frame's 802.1Q tag to the capture socket beside the frame,
       libpcap puts it back, and netsniff-ng writes the frame without it.
     - A file is closed every 2 minutes (`PCAP_ROTATE_MINUTES`; Malcolm's default
       is 10), so a session is in Arkime a few minutes after it happened. Zeek
       and Suricata are not delayed.
     - Run for real with the 26.10.0 containers and the stand-in port: the files
       carry the tags, `pcap-monitor` hands each closed file to Arkime, and the
       sessions are in OpenSearch with their VLAN ids. A file closed while Malcolm
       is still starting may be handed over before Arkime is ready and is then
       not indexed.
     - `cm-malcolm-health` asks for Arkime sessions of the last 15 minutes as
       well as Zeek records. It counts only what `malcolm` itself captured. The
       records of a site's sensor are in the same indexes and would hide a dead
       mirror.
  8. **Malcolm's settings come from its own configurator.** `cm-malcolm-provision`
     runs `scripts/configure --non-interactive --import-malcolm-config-file` with
     the profile's settings file (`malcolm-config-full.yaml` or `-slim.yaml`), the
     unattended installation Malcolm documents, and then sets the few things the
     range adds (heap sizes, the capture port, the rotation, one Zeek worker, the
     local networks). The configurator derives what depends on a setting: with
     live Zeek and Suricata their processing of the rotated files is off, an
     unexposed service loses its port, ICS best-guess and capture statistics are
     on, and every container gets the `unless-stopped` restart policy, so one
     that dies comes back. The sign-in is a second run of the
     configurator, which reads the web password from a settings file that the script
     deletes again (`--auth`, new in 26.12.1). The provisioning script and the
     configurator ran end to end against 26.12.1 for both profiles, outside systemd
     and with a stand-in for Docker, so no container started; the configurator ran as
     uid 1000 with `/proc` restricted as the unit restricts it.
  9. **The host settings of Malcolm's installer are in the image**
     (`/etc/sysctl.d/99-cm-malcolm.conf`): all eleven, among them
     `vm.max_map_count=524288` and `vm.overcommit_memory=1`, which valkey needs
     for its background saves.

  Items 1 and 2 are in the `mirror` app of the range's phenix apps
  ([§16](#16-new-and-extended-software)). The official app has neither: with it,
  Malcolm loses every mirrored frame of full size.
- **The pcap upload pipeline works.** The full pipeline ran in the spike (run
  42547389340): a pcap dropped in `pcap/upload` reached OpenSearch as Zeek logs
  (modbus, dnp3, bacnet, and the rest) and Suricata alerts 142 s later, with
  nothing fed by hand. Suricata peaked at 917 MiB and one core, the containers
  at 8.4 GiB, and the host at 9.2 GiB of 16 GB ([§11](#11-node-inventory-and-resources)).
  It needs four setup steps, which `cm-malcolm-provision` and
  `cm-malcolm-wait-ready` do:
  1. **Create `zeek/custom/__load__.zeek`.** `local.zeek` loads `site/custom`,
     and the compose file bind-mounts the checkout's `./zeek/custom` over the
     image's copy. In a checkout that directory holds only a `.gitignore`, which
     hides the image's `__load__.zeek`. Zeek then exits with a fatal error and
     writes no logs.
  2. **Set `PCAP_PIPELINE_VERBOSITY` in `config/upload-common.env`.** The
     services read that file after the process environment, and it sets the
     variable empty, so a value anywhere else is overridden. `-vv` there makes
     every file visible in `docker logs`.
  3. **Avoid the ZeroMQ publish race.** pcap-monitor publishes each pcap once,
     on a ZeroMQ PUB socket (port 30441) with no replay, so a processor that
     subscribes later never sees it. Suricata's processor starts the slowest.
     Wait until every processor logs `subscribed to topic at 30441` before the
     first pcap (`cm-malcolm-wait-ready`), or restart pcap-monitor afterwards.
  4. **Use sids of 9000101 and up for custom Suricata rules.** Malcolm's default
     OT rules (ELITEWOLF) use 1000001 and up, and Suricata rejects a clashing
     custom rule as a `Duplicate signature`. `cm-malcolm-provision` fails when
     `cherrymountain.rules` has a sid below 9000101 or no sid at all
     (`tests/soc/test_malcolm.py`).
- **Not yet verified:** a real `cm-malcolm` VM image with the mirror app's
  feed, the units under systemd, and Logstash, NetBox, and Strelka, which the runs
  above did not start
  ([FUTURE_WORK.md](FUTURE_WORK.md#the-first-run-on-a-phenix-host)).

**soc-purple** (Kali Purple; parseus and PEAT, GPL-3.0)

- A second SOC workstation, from the `kali-purple` image of
  `sandialabs/sceptre-phenix-images`, release v2026.12.03
  ([§15.7](#157-images) says why that one): the Kali Purple desktop
  with Suricata, Wireshark, and tcpdump; [PEAT](https://github.com/sandialabs/PEAT)
  (`/usr/local/bin/peat`), which pulls configuration and logic from OT devices and
  parses what was pulled; and [parseus](https://github.com/sandialabs/parseus), a web
  application for Modbus register and function-code analytics, which the image
  installs under Docker at first boot and serves on `https://127.0.0.1/` (its
  own browser only; there is no autotunnel).
- **It has the SOC's reach and no more.** It is on the SOC VLAN at 10.40.10.13:
  Malcolm and Wazuh are neighbors, time and names come from ot-svc, and fw-ot gives
  the SOC no way into OPS, CTRL, or the field. So PEAT and parseus have no device
  to poll here: an analyst works on what Malcolm holds (a pcap exported from
  Arkime, Zeek's Modbus logs) and on files. Letting soc-purple read the PLCs
  would be a new conduit from the SOC into Level 1, on a protocol whose reads and
  writes a firewall cannot tell apart. That is a decision for the range's owner
  and is not taken here ([FUTURE_WORK.md](FUTURE_WORK.md#evaluated-not-scheduled)).
- It does not receive the mirror, runs no Wazuh agent (the image has none), and
  gets no brand: nothing is injected into it. Its clock is ntpsec, which the image
  points at the `/etc/ntp.conf` that the phenix `ntp` app writes
  (`client: ntp` in `plant.yaml`).
- Every start is a first boot, so parseus installs again at every start, from the
  bundle baked into the image. An image built without the bundle tries to reach
  the internet, which the range does not have, and retries for ever.
- parseus has no pinned version, on purpose: each build of the image takes the newest
  commit of its `main` branch ([§19](#19-risks-and-open-questions)).
- Nothing about this node has run: not the image build, not parseus's install on
  4 vCPUs, and not Kali under phenix's start-up scripts in this range.

**Wazuh** (GPL-2.0)

- Agents run on an explicit allowlist, the hosts with a conduit to wazuh on
  TCP 1514/1515 through fw-ot or on its SOC VLAN: scada-fuxa, historian, ews,
  ot-svc, hmi-brewhouse, hmi-packaging, bas-fuxa, dmz-vpn, dmz-jump, malcolm,
  and soc-analyst (plant.yaml `app.wazuh.agents`, rendered into the app
  metadata). Only these get the enrollment password; an empty list enrolls
  nobody. bas-bbmd has no conduit and runs no agent (its BBMD traffic is
  visible to Malcolm and its drops to the fw-ot logs), and a netcheck test keeps
  the list equal to the conduit matrix.
- Every agent sends its authentication log (`/var/log/auth.log`: sshd, PAM,
  sudo); the EWS also sends its syslog (the engineer's `cm-plc-tool` events),
  dmz-vpn its kernel log and WireGuard events, and dmz-jump its Guacamole log and
  recordings (`topology/phenix-injects/wazuh/agent-conf/`). The agent reads these files and
  not the journal: the agent package gives itself a journald reader at install
  time, noble's journald forwards the same lines to rsyslog's files, and with both
  every event arrived twice (a rule that counts five failed logins fired at the
  third). The enrollment hook removes the journald reader.
- The agent on dmz-jump reports a new recording, a deleted one, and a changed
  owner, group, mode, or inode. It does not check the size, the time, or the
  checksums, because guacd writes a recording for as long as the session runs: in a
  test on a 4.14.11 manager, 59 writes in 15 s raised one alert (100313). An
  overwrite in place is therefore not reported.
- Syslog comes from the VyOS firewalls and from the ot-svc relay. The relay
  carries ot-svc's own messages, except its sign-ins and sudo, which its agent
  sends: no other host forwards to it yet
  ([future work](FUTURE_WORK.md#network-and-the-ranges-own-security)).
- The manager archives every event it receives (`logall_json`), and Filebeat
  ships the archives beside the alerts, so an analyst can search what raised no
  alert.
- PLCs and ot-sim devices have no agents, which is realistic.
- **Rules checked on a real manager.** Every line of
  `topology/phenix-injects/wazuh/samples.txt`, with the short timestamp of VyOS and
  the ISO 8601 one of Ubuntu 24.04's rsyslog, fires its rule in `wazuh-logtest` on a
  Wazuh 4.14.11 manager container, and so do the two rules that count drops and the
  one that counts failed logins
  (`tests/soc/test_wazuh_manager.py`, where Docker has the image). Two things that
  an earlier run on 4.14.1 did not show:
  - Wazuh's own `iptables` decoder takes a kernel line of the form
    `[uptime] word IN=` once the uptime has five digits (after 2 h 47 min), gives
    it the firewall type, and the range's rules, which are syslog rules, never
    see it. dmz-vpn's nftables prefix was `cm-wg-drop` and a space; it is
    `[cm-wg-drop]` with no space now, like a VyOS prefix, and the samples have
    lines with a day of uptime.
  - Rule 100104 counted with `if_matched_sid 100100`, which counts only the
    drops whose last rule is 100100: a drop at fw-edge (100103) or on a
    control-system port (100101) was never counted. It counts the group
    `cm_firewall` now, once a minute. dmz-vpn's drops are not in that group:
    rule 100106 counts them.

  The offline evaluator in
  `tests/soc/test_wazuh.py` models the four manager behaviors the rules depend
  on: Wazuh's own `kernel` decoder takes every kernel line first, so the
  firewall drop decoders are its children and rule 100100 matches
  `decoded_as kernel`; `<action>` is a plain string comparison, so anchored
  patterns never match; `!` in `<srcip>` does not negate (Wazuh 4 uses
  `negate="yes"`); and the children of a rule run highest level first and stop
  at the first match, so 100302 (cmadmin from the tunnel, level 12) would hide
  the approved-window rules 100305/100306 for that login, and 100307/100308
  carry them under 100302. It gives each event an hour and a day, so the rules of the
  approved window are tested in the window, at night, and on a weekend.

**Why Wazuh 4.14 and not 5.0.** Wazuh 5.0.0 (2026-12-15) does not load 4.x XML
decoders and rules, its migration tool cannot convert a frequency rule such as
100104, its manager no longer receives syslog, which is how the VyOS firewalls and
ot-svc report, and a 4.x manager cannot be upgraded in place. The range stays on 4.14, at 4.14.11
(2026-11-25), which has the fixes of the high-severity advisories of December 2026;
what a move needs is in
[future work](FUTURE_WORK.md#network-and-the-ranges-own-security).

**Baseline detection use cases** (normal operations should generate known,
explainable events):

- OpenPLC program upload or start/stop. The runtime's v4 REST API on 8443 is
  HTTPS with a self-signed certificate (`topology/phenix-injects/openplc/cm-openplc-provision.sh`;
  the tools use `curl -k`), so Zeek and Suricata see only TLS sessions, never
  the requests. Detection rests on:
  - the session source: Suricata sid 9000150 alerts on a REST session from any
    host other than the EWS, and sid 9000151 on a session from the EWS, which is
    the baseline for an upload or start/stop. The Zeek notices
    `PLC_REST_Unexpected_Client` and `PLC_REST_From_EWS` say the same;
  - the Zeek upload-size heuristic in
    `topology/phenix-injects/malcolm/zeek/cherrymountain.zeek`:
    `PLC_Program_Upload_Suspected` fires when one session sends at least 50,000
    bytes to port 8443 (the cellar program ZIP is about 100 KB). It marks an
    upload-sized session, and it cannot tell a start/stop from other small
    calls; and
  - EWS-side logs: `cm_plc_tool.py` writes `cm-plc-tool` events to syslog, and
    Wazuh rules 100411 to 100413 alert on them. An upload made some other way
    on the EWS (for example with `curl`) leaves only the network evidence.
- Modbus or S7 writes from a host other than scada-fuxa or the EWS.
- BACnet `WriteProperty` from outside bas-fuxa or the EWS (Suricata sids
  9000113/9000114 for Original-Unicast, Original-Broadcast, and
  Distribute-Broadcast-To-Network, and 9000115/9000116 for a write relayed in a
  Forwarded-NPDU from any host). **Known gap:** the Suricata rules match the
  service at fixed offsets, so a routed NPDU (DNET present) or a segmented
  request evades them; Zeek's `BACnet_Write_Unexpected` parses the APDU and has
  no such gap, so it is the authoritative detection. It takes the writer from the
  packet, not from the connection: both ends use UDP 47808, and a device that
  answers a Who-Is speaks before the host that writes to it.
- **BBMD and BDT activity.** The two BBMDs are a new lateral path between OPS
  and BAS. Zeek's `bacnet.log` records the BVLC function, so these are
  detectable:
  - Write-Broadcast-Distribution-Table, Read-BDT, or Register-Foreign-Device
    from anything other than the two BBMDs (a rewritten BDT can redirect
    forwarded broadcasts, and a foreign-device registration receives copies of
    them).
  - Forwarded-NPDU or UDP 47808 between zones outside the four BACnet rows in
    [§10.3](#103-conduit-matrix-default-deny-stateful-logged). Malcolm sees
    the permitted ones; the firewall drops of the others reach Wazuh through
    the `fw-ot` logs.
- DNP3 control operations: from anything other than utility-derms (priority
  1); from utility-derms, analog setpoints and DER enables are the baseline.
  A control of a point that the utility does not have, the trip of 52-M for
  example, is refused by rtu-der and alerts as an attempt (priority 2, from any
  host; [§7.5](#75-utility-der-link)). The rules fire on Suricata 7.0.3 and
  Malcolm 26.12.1's 8.0.8 (`tests/soc`); stock `suricata.yaml` disables the
  Modbus and DNP3 parsers, which Malcolm enables by default. **Known gaps:** the
  Suricata rules test the first point of each object of a request. Zeek's
  `DNP3_Control_Outside_Map` tests every point of a CROB, but the DNP3 parser of
  Zeek 9.0.2 does not know an analog setpoint in a request and reads nothing more
  of that connection. After the first dispatch of a session, Suricata is the only
  detection there.
- A vendor WireGuard or Guacamole session outside an approved window: 06:00 to
  19:00 on weekdays in the plant's local time (America/Denver), daylight saving time
  included. phenix sets every VM to UTC at boot, so `65-wazuh.sh` sets the zone of the
  manager's VM at each boot after it, and restarts a manager that is already up, because
  analysisd reads the zone when it starts. `CM_WAZUH_TZ` in
  `topology/phenix-injects/wazuh/cm-wazuh.env` names another zone.
  - *The rest of the manager.* monitord and remoted run in a chroot and read the zone
    from `/var/ossec/etc/localtime`, so the hook writes the same zone there. With only
    the VM's zone set, monitord stayed on UTC, and at midnight UTC it compressed and
    deleted the alert file of a day that still had hours to go at the plant.
  - *The alerts keep their time.* An alert carries its local time with the offset from
    UTC. Filebeat's pipeline makes `@timestamp` and the date of the index from it, in
    UTC, so the alerts line up with Malcolm and the ground truth in every zone, and in
    the hour that comes twice in November. The names of the manager's own log files
    follow the plant's day. No other rule of the range reads the hour or the weekday.
  - *Tested* in a 4.14.11 container: the rules, analysisd, and monitord follow the zone
    that the hook sets (`tests/soc/test_wazuh_manager.py`). The boot hook ran under
    systemd in a container, with a stand-in for the manager, and not on a VM.
- A PLC change through the vendor path: Zeek's
  `PLC_Change_During_Vendor_Session` marks an OpenPLC REST session from the EWS
  during a dmz-jump RDP or SSH session to the EWS, or in the two hours after
  one, so the change is tied to the vendor session even when it was made with
  `curl` instead of `cm_plc_tool.py`. The probes of the state of health check open
  the same ports (RDP and SSH on the EWS, 8443 on every PLC, 443 on dmz-jump) and
  close them without a byte. The notice and the sids 9000151, 9000161, and 9000163
  need data from the client, so a health check raises none of them, and does not use
  up the rate limit of the real session that follows it (`tests/soc` replays the
  probes).
- OPC UA to plc-brewhouse: a session from a host other than scada-fuxa or the
  EWS (sid 9000141) and an OPC UA WriteRequest from one (sid 9000142).
- Telnet to relay-main's ot-sim admin shell from anywhere (sid 9000143): only
  FIELD-PWR can reach it, so a session is lateral movement.
- SSH to any host on a mirrored VLAN but the EWS (sid 9000165), and a login as root
  over SSH on any host with an agent (Wazuh rule 100404). `dmz-jump → ews` is the
  only SSH of the range, and the images refuse root ([§15.7](#157-images)). No
  firewall sees a session inside a zone. The write detections above go by the source
  address, so they do not see what a person on scada-fuxa itself writes; these two
  show the way there.
- ATS transfer and load-shed events.
- New hosts on field VLANs.
- **Life-safety writes** ([§6.7](#67-cellar-co2-life-safety-interlock),
  [§6.8](#68-confined-space-entry-lockout)): a coil write to rio-utilities
  (coil 4 is the bulk CO₂ valve) from anyone but plc-utilities (9000170); a
  write to any PLC's RIO output image, coil 800 and up, which no supervisory
  host writes (9000171; plc-utilities coil 804 is the CO₂ valve); the CO₂
  shutoff reset (plc-utilities coil 12, 9000172) or a confined-space entry
  permit (plc-cellar coils 35–40, 9000173) written from anyone but scada-fuxa; and
  a knockout inlet, the transfer permissive, or a hop valve (rio-cellar coils
  16–24, 9000174) written from anyone but plc-cellar.
  Suricata's `modbus: address` counts from 1, so each rule names the coil number
  plus 1; it matches Write Single Coil and Write Multiple Coils. Zeek's
  `Life_Safety_Write` covers the same coils, and the notices `CO2_Supply_Shutoff`,
  `CO2_Supply_Shutoff_Reset`, `Vessel_Entry_Violation`, and
  `Transfer_Not_Permitted` (plc-cellar coil 81: the transfer pump runs without its
  permissive, so the relay or its coil was bypassed) mark the state
  changes in FUXA's polls. `tests/soc` ties every address to plantgen's
  `registers.json`.

**Log and NSM retention** (NIST SP 800-92r1; OMB M-21-31 as the reference
model). M-21-31 asks a federal agency for 12 months of logs in active storage
and 18 more in cold storage, and 72 hours of full packet capture. The range is
an exercise platform: an experiment runs at most a week (the HELICS end time),
and what must survive it is exported at cleanup or by SCORCH. So the range
states its own targets and sizes the disks to them, and records what a real
site would need:

| Store | Range target | Mechanism | Disk and fit | A real site (M-21-31 model) |
|---|---|---|---|---|
| Wazuh alerts (`wazuh-alerts-*`) | 30 days | ISM policy `cm-retention-alerts` (`CM_WAZUH_ALERTS_DAYS`) | Indexer 32 GB disk; alerts are a small share, except in a firewall-drop flood, in which each drop is an alert | 12 months hot, 18 cold: about 30 months, snapshots to object storage |
| Wazuh archives (`wazuh-archives-*`) | 7 days, the exercise | ISM policy `cm-retention-archives` (`CM_WAZUH_ARCHIVES_DAYS`) | The bulk of the disk; a firewall-drop flood is the risk (rules 100104 and 100106 add one alert a minute for a scan and suppress nothing): each logged drop is stored five times on its first day, about 5.5 KB, so a port scan of ten hosts through fw-ot is several GB | as above |
| Malcolm OpenSearch (Zeek logs, Suricata alerts, Arkime sessions) | The exercise (7 days) | `OPENSEARCH_INDEX_SIZE_PRUNE_LIMIT=24G`: the oldest network-metadata indexes go first | 64 GB disk shared with the pcap | 12 + 18 months of the metadata, on its own storage tier |
| Arkime full pcap | As much as fits, about a day of mirrored traffic | `MANAGE_PCAP_FILES=true`, `ARKIME_FREESPACEG=10%`: oldest pcap deleted when free space runs low | **Shortfall:** 72 h of the mirror (an estimated 1–3 Mbit/s of OT and BAS polling, so 30–100 GB) does not fit beside the indexes; SCORCH's `pcap` captures are the archive for a run | 72 hours, sized from measured mirror throughput |
| Historian (`scada`, `bas`, `oee`) | 30 days | Bucket retention (`historian.retentionHours`) | 12 GB | per site policy |
| Historian `records` | 3 years | Bucket retention, daily copy task ([§12.4](#124-historian-and-engineering-workstation)) | negligible | 3 years (27 CFR 25.300) |
| Ground truth (OpenSearch on sim-ctl) | The experiment | none (the white cell's) | 16 GB; not measured over a full week | n/a (range only) |

The two Wazuh policies keep the 32 GB disk from filling: archives, the large
and raw stream, go after 7 days, and alerts, which an after-action review
reads, stay 30. They are created before Filebeat makes the first index, because
a policy only takes the indices made after it. `CM_WAZUH_RETENTION_DAYS`, if set, applies one value to both.
The volumes are estimates; nothing has run on a VM, and what Malcolm's pruning
settings do on 26.12.1 is unverified ([§19](#19-risks-and-open-questions)).

**Excluded** as non-OSI-licensed: Security Onion 2.4 (Elastic License 2.0)
and EMQX 5.9+ (BSL).

## 15. phenix integration

### 15.1 Directory layout (`phenix workflow apply`)

The `topology/` directory of the repository uses the `phenix workflow apply`
directory layout. On a phenix host it is
`/phenix/topologies/cherrymountain-brewery`: a link to `topology/` of a clone
under `/phenix`, or a copy of it. That directory holds everything that a
running range reads. phenix reads the workflows, `phenix-configs/`, and
`phenix-injects/`. The `cherrymountain` app reads the plant model, plantgen,
the FUXA builder, and the recipe from it when an experiment starts
([§16](#16-new-and-extended-software)). The rest of the repository is the
software that the images and the phenix container install, and the tools,
tests, and documents.

**Running it.** The steps are in [USER_GUIDE.md](../USER_GUIDE.md#6-start-the-range).
The constraints behind them:
- Run it as the user that runs `phenix ui`.
- Run it from outside the directory, because phenix reads
  `config.*`/`users.*` from the current directory.
- `phenix workflow apply` asks the running `phenix ui` to start the
  experiment, so the app's `running` stage runs each five minutes.
  `phenix experiment start` does the start in its own process, and that stage does
  not run ([§19](#19-risks-and-open-questions)). `phenix ui` opens the forwards in
  both cases ([§15.3](#153-topology-modules-and-variants)). Start with
  `workflow apply` or from the phenix page.

**Variants.** The workflow branch defaults to the directory name on the
phenix host, and each branch maps to one experiment, so the full variant's
experiment is `cherrymountain-brewery`. Each other variant applies with its own branch:
- `-b cherrymountain-lite -c phenix-lite.yml`
- `-b cherrymountain-ci -c phenix-ci.yml`
- `-b cherrymountain-site-<code> -c phenix-site-<code>.yml`, one site of the fleet
- `-b cherrymountain-wan -c phenix-wan.yml`, the fleet's WAN with no plant

Every file in `topology/phenix-configs/` is stored on each apply. So configs have
fixed, variant-specific names (for example `cherrymountain-core`,
`cherrymountain-full`, `cherrymountain-lite`). Configs reference injects as
`/phenix/injects/${BRANCH_NAME}/<path>`, which expands to the branch of that
apply.

```text
brew/
├── README.md
├── USER_GUIDE.md                   # how to build, start, check, and run the range on your own host
├── docs/                           # DESIGN.md, FUTURE_WORK.md, plc-secure-coding-review.md, multisite/ (the plan of the fleet), and examples/ (screenshots and the scripts that capture them)
├── topology/                       # the topology directory: /phenix/topologies/cherrymountain-brewery on a phenix host
│   ├── phenix.yml                  # Workflow: full variant (topology/scenario cherrymountain-full)
│   ├── phenix-lite.yml             # Workflow: lite (apply with -b cherrymountain-lite -c phenix-lite.yml)
│   ├── phenix-ci.yml               # Workflow: CI slice (apply with -b cherrymountain-ci -c phenix-ci.yml)
│   ├── phenix-site-<code>.yml      # Workflow: one site of the fleet, fr, ep, cs, or fc (generated)
│   ├── phenix-wan.yml              # Workflow: the fleet's WAN alone (generated)
│   ├── phenix-configs/
│   │   ├── topology-full.yml           # cherrymountain-full: includeTopologies core + soc + remote-access
│   │   ├── topology-core.yml           # cherrymountain-core
│   │   ├── topology-soc.yml            # cherrymountain-soc
│   │   ├── topology-remote-access.yml  # cherrymountain-remote-access
│   │   ├── topology-lite.yml           # cherrymountain-lite: includeTopologies core
│   │   ├── topology-ci.yml             # cherrymountain-ci (flat CTRL VLAN)
│   │   ├── scenario-full.yml
│   │   ├── scenario-lite.yml
│   │   ├── scenario-ci.yml
│   │   ├── {topology,scenario}-site-<code>.yml  # a site of the fleet (generated)
│   │   └── {topology,scenario}-wan.yml          # the fleet's WAN (generated)
│   ├── phenix-injects/             # -> /phenix/injects/${BRANCH_NAME}
│   │   ├── bbmd/  brand/  desktop/  docker/  ews/  fuxa/  grafana/  guacamole/  inet-traffic/
│   │   ├── malcolm/  openplc/  ot-svc/  otsim/  sensor/  sim/  vrouter/  wazuh/  wireguard/
│   │   └── fleet/<code>/               # a site's own copies of the files that hold names or addresses (sync.py)
│   ├── plant/plant.yaml            # tag database (single source of truth)
│   ├── plant/sites.yaml            # the four sites of the fleet, each as its differences from plant.yaml
│   ├── plant/generated/{ci,full,lite}/ # plantgen output (committed, checked current); a site's is in fleet/<code>/
│   ├── wan/wan.yaml                # the fleet's mock internet and VPN (source of the wan variant)
│   ├── tools/plantgen/             # offline generator; the cherrymountain app imports it
│   ├── fuxa/                       # FUXA project builder (build_project.py) and the scada-fuxa and bas-fuxa projects it writes; a site's are in fleet/<code>/
│   └── recipes/fire-of-the-phenix.json # BeerJSON
├── images/                         # Image configs (cm-*.yml) and README; the Images workflow builds them, or phenix image build
├── apps/                           # cherrymountain_apps: the cherrymountain phenix app (with its script, systemd, and template files, which include the historian and federate units), the plantevent SCORCH component, simctl.py
├── sim/                            # cherrymountain_sim federates package and tests
├── viz/                            # cherrymountain_viz: cm-viz, the white cell's 3D view, and its tests
├── plc/<plc>/                      # the five PLC programs in Structured Text; plc/plc-cellar/ also builds the ci ZIP (topology/phenix-injects/openplc/plc-cellar.zip, LFS)
├── plc/common/                     # builds the full and lite ZIPs of all five PLCs (topology/phenix-injects/openplc/<variant>/, LFS)
├── sync.py                         # embeds plantgen blocks in the scenarios, writes the scenarios of the sites, copies generated files into topology/phenix-injects/
├── tools/netcheck/                 # static check of the IP plan and conduit matrix
├── tools/wangen/                   # writes the wan variant from topology/wan/wan.yaml
├── tools/lint/                     # image-script and systemd-unit lint helpers (run by prek)
├── tools/ci/                       # scripts of the Images workflow
├── tools/arm64/                    # builds an image config for an arm64 phenix host (§15.7)
├── tests/{integration,soc,bacnet,otsim,brand}/ # CI-slice and render checks; SOC detection, Wazuh, vendor-access, and WireGuard tests; the tests of ot-sim's BACnet and I/O modules; the brand on each screen
├── brand/                          # the brewery's mark, colors, and wallpaper (§15.11)
├── spikes/                         # spike kits (bacnet, bbmd, fuxa, malcolm, otsim-noble, serial, vyos-ipsec, autotunnel, thehive), those of the fleet (wan-bgp, multisite-stamp, site-profiles, site-brokers), and their CI images (ci); openplc-v4 and viz3d are retired
└── .yamllint-block-style.yml       # block-style rule for phenix YAML
```

Not yet in the repository: a SoH packet-capture scenario
(`scenario-soh-capture.yml`, see [§15.4](#154-state-of-health)) and the Builder
package (`builder/`, see [§15.8](#158-builder-package)). Both are
[future work](FUTURE_WORK.md#exercise-support).

`phenix.yml`, in flow style:

```yaml
apiVersion: phenix.sandia.gov/v0
kind: Workflow
metadata: {}
spec:
  auto: {create: ${BRANCH_NAME}, update: true, restart: true}
  topology: cherrymountain-full
  scenario: cherrymountain-full
  vlans: {INET: 101, VENDOR: 102, UTIL: 103, CORP: 104, DMZ: 105, OPS: 106,
          HMI: 107, CTRL: 108, FIELD-BH: 109, FIELD-CEL: 110, FIELD-PKG: 111,
          FIELD-UTL: 112, DERLINK: 113, FIELD-PWR: 114, BAS: 115, SOC: 116,
          MGMT: 117, MIRROR: 118}
  vlanRange: {min: 100, max: 199}
  defaultBridge: cherrymtn   # non-default bridge enables the Netflow tab
```

Each variant has its own bridge (`cherrymtn`, `cherrymtn-lite`,
`cherrymtn-ci`), because phenix refuses a second stored experiment on the same
non-default bridge. Only one variant can **run** at a time: they pin the same
VLAN IDs, and minimega refuses the second. Each site of the fleet and the `wan`
variant also have a bridge of their own (`cherrymtn-fr`, `cherrymtn-wan`), and
the fleet's VLAN IDs, which go from 100 to 599.

Scenarios carry `metadata.annotations.topology`, which workflow requires.
`fromScenario` checks that a referenced scenario's annotation *contains*
the current topology name. So the full scenario's annotation lists every
topology that borrows from it:
`topology: cherrymountain-full,cherrymountain-lite,cherrymountain-ci`.

### 15.2 Apps

| App | Type | Use in this topology |
|---|---|---|
| `startup` | core | Hostnames, interfaces, routes, DNS (ot-svc) |
| `ntp` | core | **App mode, no `ntp-server` label.** The label switches the app to a legacy mode that ignores per-host settings. `defaultSource` is ot-svc (IF0), and every host is listed, generated by plantgen. Servers (`server: chronyd`): ot-svc (OT zones and DMZ), sim-ctl (MGMT-only field devices), inet-traffic (internet side, CORP, fw-edge). Linux clients use `client: chrony` with the matching `source`, except soc-purple, whose image runs ntpsec (`client: ntp`); VyOS uses `client: ntp`, the only client type vrouters accept |
| `serial` | core | Stretch goal, **go** after the `serial` spike: RS-485 Modbus RTU between rio-utilities and glycol-chiller over a `type: serial` interface. The app bridges a pty to UDP multicast with `socat`, and the pty and `socat` came up at boot with no manual step. Raw echo worked both ways. **ot-sim's own Modbus RTU master and server run over it** (`<serial>` blocks, no ot-sim change, [§12.3](#123-ot-sim-field-devices)): the master logged 0 errors in about 680 polls at a 1 s period and 9600 baud, 300 loopback reads gave 0 errors, and a write on the master's side reached the server's holding register. The link has no baud-rate pacing and no collisions, so loss and timing say nothing about a real RS-485 bus. Two readers on one pty steal each other's bytes, so guest scripts must own the device. **phenix PR #130** (a `serial` app with QEMU `pci-serial` devices on chardev sockets, bridged by one `socat` on the host) carries the same traffic, but its link does not survive a VM redeploy: after `vm kill` the host `socat` exits and nothing restarts it, and the restarted VM did not register its C2 client within 420 s (not isolated). Its `socat -d -d -d -d` logs 4.4 MB per 5 minutes. The design stays on the current serial app until PR #130 gets a reconnect fix ([§19](#19-risks-and-open-questions)); the spike's patch is `spikes/serial/pr130-serial.patch` |
| `vrouter` | core | VyOS on fw-edge, fw-ot, isp-rtr, util-rtr: ACL rulesets implementing [§10.3](#103-conduit-matrix-default-deny-stateful-logged) (stateful); SNAT and DNAT on fw-edge; IPsec fw-edge ↔ util-rtr (phenix's rendered config commits at boot; see [§10.3](#103-conduit-matrix-default-deny-stateful-logged) and [§19](#19-risks-and-open-questions)); netem emulators on WAN legs (integer loss percent only). Static routes come from topology `network.routes`, which the vrouter templates render. OSPF is supported by phenix but deliberately not used. The templates cannot log, set a syslog target, or match an IPsec policy, so `cm-vyos-config.sh` does those after boot ([§10.3](#103-conduit-matrix-default-deny-stateful-logged), [§16](#16-new-and-extended-software)). Router interfaces are `eth0`, `eth1`, … |
| `tap` | core optional | Not used in the default scenarios. phenix taps live in a network namespace (with a veth /30 and masquerade for `externalAccess`), so they don't give the host a route to VMs. Host access to white-cell services uses `phenix/startup-autotunnel` instead ([§15.3](#153-topology-modules-and-variants)). A dev-only scenario may add a tap with `externalAccess` on MGMT for package mirrors |
| `soh` | core optional | [§15.4](#154-state-of-health) |
| `scorch` | core optional | [§15.6](#156-scorch-pipelines) |
| `ot-sim` | user | All field devices, the FEP, and the DNP3 master. Custom `infrastructures` map. HELICS wiring |
| `helics` | user | Root broker on sim-ctl (`broker.root: sim-ctl\|mgmt`). It counts federates only from `helics/federate` annotations, so scenario order is `ot-sim`, then `cherrymountain` (which annotates the sim-* federate nodes), then `helics`. Its broker-wait script pings the broker, so the MGMT nftables policy allows ICMP to sim-ctl |
| `mirror` | user (Go) | GRE mirror of the monitored VLANs to malcolm (`version: v1`, `mirrorVLAN: MIRROR`, host `interface: mirror`, `setupOVS: true`; sketch in [§14](#14-blue-team-monitoring)) |
| `wireguard` | user | Renders `wg0.conf` on vendor-ws and dmz-vpn from the addresses plantgen generates and the keys the `cherrymountain` app replaces per experiment ([§13](#13-vendor-remote-access)); `boot: true` enables `wg-quick@wg0` |
| `protonuke` | user | inet-traffic `-serve -http -https -smtp`; corp-ws and vendor-ws as clients |
| `cherrymountain` | **new** user | [§16](#16-new-and-extended-software) |
| `mgmt_tap` | user | Not used; host access uses autotunnel |
| `sceptre` (bennu) | user | Not used. The ot-sim BACnet module is built ([§16](#16-new-and-extended-software)), so the bennu `hvac` fallback is not needed |
| `caldera`, SCORCH `art`/`caldera`/`ettercap`/`disruption` | user | Out of scope (no adversary emulation); attach points in [§2](#2-goals-and-non-goals) |
| `ignition`, `wind-turbine`, `scale` | user | Not applicable (FUXA replaces Ignition) |

`ot-sim` metadata sketch (generated by `plantgen`):

```yaml
- name: ot-sim
  metadata:
    infrastructure: brewery
    infrastructures:
      brewery:
        fv-zone: {temp_f: analog-read, setpoint_f: analog-read-write, valve: binary-read-write}
    helics: {broker: {hostname: "sim-ctl|mgmt"}, federate: cellar, endpoint: updates}
    cpu-module: {api-endpoint: "127.0.0.1:9101"}
  hosts:
    - hostname: rio-cellar
      metadata:
        type: fd-server
        modbus: {interface: "IF0:502", devices: [{name: cellar/fv101-side, type: fv-zone}]}
```

The block sets no `ground-truth-module`: the federates write ground truth
themselves ([§9.5](#95-scenario-events-and-ground-truth)). A host with a
`bacnet` block gets nothing BACnet from the `ot-sim` app, which knows only
Modbus and DNP3; the `cherrymountain` app adds its I/O and BACnet modules
([§16](#16-new-and-extended-software)).

`ntp` sketch (app mode; plantgen lists every host):

```yaml
- name: ntp
  metadata:
    defaultSource: {hostname: ot-svc, interface: IF0}
  hosts:
    - {hostname: ot-svc, metadata: {server: chronyd}}
    - {hostname: sim-ctl, metadata: {server: chronyd}}
    - {hostname: inet-traffic, metadata: {server: chronyd}}
    - {hostname: scada-fuxa, metadata: {client: chrony}}
    - {hostname: rio-cellar, metadata: {client: chrony, source: {hostname: sim-ctl, interface: mgmt}}}
    - {hostname: corp-ws, metadata: {client: chrony, source: {hostname: inet-traffic, interface: IF0}}}
    - {hostname: fw-ot, metadata: {client: ntp}}
```

### 15.3 Topology modules and variants

- **Modules.** `topology-core.yml` holds 37 nodes (the 44 of the inventory
  minus the SOC and remote-access modules). `topology-soc.yml` adds malcolm, wazuh,
  soc-analyst, and soc-purple.
  `topology-remote-access.yml` adds vendor-ws, dmz-vpn, and dmz-jump.
  `topology-full.yml` merges all three with `includeTopologies` (44 VMs), and
  `topology-lite.yml` includes only the core (37 VMs). phenix appends the
  included nodes in order, so the boot order is the core's, then the SOC, then
  the remote-access nodes.
- **Variants.** The lite and CI variants have their own topology, scenario,
  and workflow files.
  - `fromScenario` copies an app's metadata **and hosts** wholesale, so it is
    used only for apps whose host lists are identical across variants. In lite
    that is only `vrouter`.
  - `plantgen` emits per-variant app blocks for the apps whose hosts differ:
    `ot-sim`, `cherrymountain`, `helics`, `ntp`, `wireguard` (full only), and
    the generated part of `soh`. `sync.py` embeds them in the scenarios between
    `sync:begin` and `sync:end` markers, and adds the hand-written checks of
    `topology/plant/soh/<variant>.yaml` to `soh`. `mirror` and `wireguard` are
    absent from lite.
- **The fleet.** The multi-site variant has five experiments more, and their files are
  generated whole, so none of the above applies to them.
  - A site (`fr`, `ep`, `cs`, or `fc`) alone. plantgen writes its workflow and its
    topology from `topology/plant/sites.yaml`, which holds each site as its differences
    from `plant.yaml` ([plantgen](../topology/tools/plantgen/README.md#sites)).
    `sync.py` writes its scenario, with the firewall rules that `netcheck` derives
    from [§10.3](#103-conduit-matrix-default-deny-stateful-logged), and with the
    hand-written health checks of `full` for the hosts that the site has. `fr` also
    gets the `mirror` app of `full`. No site has the `wireguard` app.
  - `wan`: the mock internet, and the edge routers with the VPN between them.
    `tools/wangen` writes it from `topology/wan/wan.yaml`
    ([README](../tools/wangen/README.md)).

  The `fleet` workflow, which puts the four sites and the WAN in one experiment, is
  not written ([future work](FUTURE_WORK.md#a-fleet-of-four-breweries-and-a-head-office)).
- **Boot order.** Builder device order is boot order, and `delay: c2`
  enforces readiness:
  1. firewalls and routers
  2. sim-ctl
  3. sim-* federates
  4. field devices (delay on sim-ctl)
  5. PLCs (delay on their RIO)
  6. FUXA (delay on the PLCs)
  7. HMIs
- **Labels.** Each node gets a `zone` label (for example `zone: ctrl`), used
  for `phenix vm … --label` operations. There is no `ntp-server` label
  ([§15.2](#152-apps)).
- **Annotations.** `phenix/startup-autotunnel` forwards guest services to the
  host through minimega's cc tunnel. Each entry is `sport[:dhost]:dport`, and
  `dport` is the guest port. The first number, `sport`, is the port
  **`phenix-tunneler` listens on, on the user's own machine**; phenix's
  forwards API reports it as `srcPort`. **It is not a listening port on the
  phenix host.** There, minimega listens on a random port in 50000–64999
  (`forwardPortBase` in phenix's `web/forward/forward.go`), which the forwards
  API reports as `clusterPort`.

  | Node | Entries (tunneler port:guest port) | Purpose |
  |---|---|---|
  | scada-fuxa | `["11881:1881"]` | FUXA |
  | bas-fuxa | `["11882:1881"]` | FUXA |
  | historian | `["13000:3000"]` | Grafana |
  | sim-ctl | `["13001:3000", "18080:8081", "18090:8090", "19200:9200"]` | Grafana, event API (used by SCORCH `plantevent`), the cm-viz 3D view ([§15.10](#1510-white-cell-3d-view-cm-viz)), OpenSearch |
  | malcolm | `["18443:443"]` | Malcolm UI |
  | wazuh | `["18444:443"]` | Wazuh UI |

  - **How people reach them: `phenix-tunneler`.** The user downloads
    `phenix-tunneler` from the Tunneler tab of the phenix UI and runs
    `phenix-tunneler serve http://<phenix host>:3000` on their own machine. It
    lists every forward, listens locally on each forward's `sport`, and carries
    the traffic over a WebSocket through the phenix UI
    (`GET /experiments/{exp}/vms/{vm}/forwards/{host}/{port}/ws`), which
    connects it to minimega's random port. So `http://localhost:11881` is
    always FUXA, whatever the host port is, and the user needs to reach only
    the phenix UI. The autotunnels belong to the user `bot`: with phenix
    authentication off (the Docker deployment's default) the tunneler activates
    them by itself, and with it on the user runs `phenix-tunneler activate
    <id>` once for each (`createLocalListener` in `tunneler/server.go`). The
    `sport` values are therefore chosen above 10000, unique across the range,
    and away from ports a workstation commonly uses.
  - **How tools on the phenix host reach them.** `phenix vm forward list
    <experiment> <vm>` shows the host and the port in the column `LISTENS ON`
    (`clusterHost` and `clusterPort` with `-o json`, and in
    `GET /experiments/{exp}/vms/{vm}/forwards`). It needs a running `phenix ui`.
    minimega's `cc tunnel list <vm>` shows every tunnel: the row with
    `dst 127.0.0.1` and `dst port <guest port>`, column `src port`. The
    `plantevent` component and the `cherrymountain` app read that list, and open a
    tunnel when none exists. The port is random, so a tool looks it up for each
    start of the experiment.
  - **Lifecycle.** `phenix ui` looks at the forwards of every running experiment
    each 10 seconds and after each VM action, also when `phenix experiment start`
    started the experiment. It opens a tunnel when the VM runs and its C2 client
    is active. After a VM restart, a redeploy, or a guest reboot it opens the tunnel
    again on the same host port. The status of a forward is `active`, `waiting`
    (for the VM or its client), or `retrying` (phenix could not open it, or a
    running VM had no active client for 5 minutes; phenix tries again after 5
    seconds, then after longer and longer delays of 2 minutes at most). After a
    restart of `phenix ui`, it takes over the tunnels of the annotations.
  - **Adding a forward by hand:**

    ```shell
    docker exec phenix phenix vm forward add <experiment> <vm> <guest port> --source-port <tunneler port>
    docker exec phenix phenix vm forward list <experiment> <vm>
    ```

    A forward made this way belongs to `global-admin`, so the tunneler handles
    it as it handles those of `bot`. **Port forward** on the phenix page
    does the same. `phenix ui` keeps such a forward open too, but it forgets it
    when it restarts.
  - **Which phenix.** This is the behavior of the range's phenix
    ([§16](#16-new-and-extended-software)). The official one (v2026.12.21) opens
    each tunnel once, after a start through `phenix ui`, and does not open a lost
    one again. The `autotunnel` spike tested an older loop of the fork
    ([§17](#17-testing-and-validation)). The present one has unit tests, and the
    fork's own tests with VMs pass: they close a tunnel and see it open again, and
    they start an experiment from the CLI. It has not run with a VM of the range.
- **VyOS access.** White-cell access to the VyOS nodes uses VNC and cc.
  `vrouter/enable-ssh` isn't used, because the routers have no management
  NIC.

### 15.4 State of health

```yaml
- name: soh
  metadata:
    startupDelay: 10m
    c2Timeout: 15m
    testReachability: "off"        # segmentation blocks pings by design
    skipHosts: [isp-rtr, util-rtr, fw-edge, fw-ot]
    testCustomReachability:        # sketch; plantgen generates one entry per testable flow
      - {src: hmi-brewhouse, dst: "scada-fuxa|IF0", proto: tcp, port: 1881, wait: 5m}
      - {src: scada-fuxa, dst: "plc-brewhouse|IF0", proto: tcp, port: 4840, wait: 5m}
      - {src: plc-cellar, dst: "rio-cellar|IF0", proto: tcp, port: 502, wait: 5m}
      - {src: utility-derms, dst: "rtu-der|IF0", proto: tcp, port: 20000, wait: 5m}
      - {src: bas-fuxa, dst: "bas-vent|IF0", proto: udp, port: 47808, wait: 5m,
         udpPacketBase64: "gQoAEQEEAAUBDAwCAAu7GU0="}   # BACnet ReadProperty(Device 3003, object-name)
      - {src: scada-fuxa, dst: "bas-vent|IF0", proto: udp, port: 47808, wait: 5m,
         udpPacketBase64: "gQoAEQEEAAUBDAwCAAu7GU0="}   # the same read through fw-ot
    hostProcesses:                 # map: hostname -> process patterns (pgrep -f)
      rio-cellar: [ot-sim-cpu-module, ot-sim-modbus-module]
      plc-cellar: [cm-openplc-watch]
      scada-fuxa: ["^FUXA"]        # FUXA renames its process once it listens
      sim-ctl: [helics_broker, chronyd]   # chronyd on each host with `server` in the ntp app
    hostListeners:
      plc-cellar: [":502"]
      scada-fuxa: [":1881"]
      historian: [":8086", ":3000", ":1883"]
    dockerContainers:              # map: hostname -> container names (Docker healthcheck)
      dmz-jump: [guacamole, guacd, postgres, guac-proxy]
      malcolm: [malcolm-opensearch-1, malcolm-zeek-live-1, malcolm-pcap-capture-1]  # and five more
    hostCustomTests:               # map: hostname -> cc scripts; one per blocked path, expecting DROPPED
      corp-ws: [{name: blocked-ews-3389, executor: bash, testScript: "...", testStdout: DROPPED}]
```

- **Generated checks.** The `cherrymountain` app emits a per-host
  `sohProfile` with processes, listeners, and custom tests:
  - a Modbus read from each PLC to its RIO
  - OpenPLC `/api/status` reports `STATUS:RUNNING`: the check signs in with
    the range credentials from the root-only `/etc/default/cm-openplc` (sent
    on stdin) and queries `https://127.0.0.1:8443/api/status` with `-k`, so a
    program that stopped after provisioning fails it. The process check covers
    `cm-openplc-watch`, which starts a program again after a watchdog stop
    ([§12.1](#121-openplc-v4-runtime-v3-fallback))
  - FUXA `/api/project` contains every device in `FUXA_EXPECT_DEVICES` (signed
    in with the range password from `/etc/default/cm-fuxa`); checked against a
    FUXA 1.3.5 container. A second check signs in as `operator`
  - the HELICS federate count on sim-ctl: one peer per host that runs a
    federate, 16 in full and lite (the four sim nodes and the twelve ot-sim
    devices with an I/O module, the BAS controllers included)
  - each federate of a sim node by its own process, and
    `helics-federates-steady`: each keeps its process for 45 s, so one that
    starts again and again, or stays down, fails ([§15.9](#159-operations))
  - `helics-federation-whole` on sim-ctl: within four minutes, every member that
    `helics.json` names has started its federate for this federation, and nothing is
    wrong with it. It says how often the federation has formed again. Neither this check
    nor the count asks for a federate that the experiment leaves out
    ([§15.9](#159-operations))
  - `simulation-running` on sim-ctl: the event API says `ok` within four
    minutes, so the federation has formed and no federate is silent
  - the historian's InfluxDB provisioned, and fresh points in each bucket
  - an HMI kiosk signed in as `operator` (`kiosk-operator-session`,
    [§15.9](#159-operations))
- **Other checks in the scenario.** The `soh` block's
  `testCustomReachability` sends BACnet ReadProperty probes from bas-fuxa and
  from scada-fuxa through `fw-ot`. The `mirror` app's malcolm host carries
  `cm-malcolm-health`: every container of the profile running and none
  unhealthy, the capture port `phenix` promiscuous with its rx count growing,
  and Zeek records and Arkime sessions of its own capture in the last 15 minutes.
- **Not built: a FUXA BACnet live-value check.** FUXA on scada-fuxa should
  return a live value for a BACnet tag. That is the check that would exercise
  BBMD discovery, which a SoH UDP probe cannot. It must read the tag value, not
  FUXA's connection state, because FUXA reports "connected" on the first I-Am
  from anything, including a BBMD's.
- **Probe limits.** SoH TCP and UDP probes need a reply. One-way flows
  (syslog), IKE/ESP, and negative tests (blocked paths stay blocked) are
  therefore checked with `cc` scripts in SCORCH or `sohProfile.customTests`.
  In the built network, `testCustomReachability` has a probe for every conduit
  that answers (every TCP conduit, the BACnet reads, the BBMD BDT reads, NTP, and
  DNS), and `hostCustomTests` has a `cc` script per blocked path that expects
  `DROPPED`. BBMD rule 2 (the device's I-Am to FUXA), the syslog flows, and
  IKE/ESP have no reply to probe, so only `netcheck` checks them, statically.
- **What the source says about timing.** `startupDelay` begins when
  post-start reaches the `soh` app, which is after every delayed VM has
  started and after the `ot-sim`, `cherrymountain`, and `helics` post-start
  stages, so the first results come well after ten minutes. `delay.c2` has no
  timeout: a VM that never registers its C2 client keeps every VM behind it
  from starting, and SoH never begins. A UDP probe is one datagram with a
  500 ms reply window, and `wait` does nothing for UDP, so the BACnet, NTP, and
  DNS probes can fail once without a fault. A SCORCH `soh` component must list
  `network-config` among its checks, or phenix skips every reachability probe
  (the two components of the full scenario do).
- **Timing values.** `startupDelay`/`c2Timeout`/`wait` come from
  wind-plant SoH configs on the user's unmerged fork branch
  `feat-topology-soh-checks`, where VyOS adjacency and guest C2
  registration were slow in CI.
- **Packet capture view ([future work](FUTURE_WORK.md#exercise-support), not yet in the repository).** A
  `scenario-soh-capture.yml` would add SoH `packetCapture`, which feeds the
  Network Volume chord graph. It is a separate scenario because of its cost:
  - phenix adds an Elastic VM (default 4 vCPU / 4 GB) plus one hidden
    Packetbeat VM per captured *host* (1 vCPU / 512 MB, with one NIC per
    captured interface).
  - Both are attached to the `MGMT` VLAN, which phenix hard-codes; the
    `elasticServer.vlan` field is ignored.
  - `elasticServer.ipAddress` is set inside the reserved 172.16.30.0/24.
  - `captureHosts` is limited to the five PLCs and scada-fuxa (CTRL and
    FIELD interfaces). That adds about 7 VMs and roughly 7 GB.

### 15.5 Packet capture strategy

| Need | Mechanism | Output |
|---|---|---|
| Ad-hoc capture during an exercise | UI tap click or `phenix vm capture start` | `.pcap` in the experiment Files tab |
| Repeatable per-run captures | SCORCH `pcap` (OVS, no guest agent; listed per VM interface; needs tshark tools on the head node, which the phenix container has), `convert_to_json: true` with a `filebeat.inputs` entry on the component, and `filebeat` with `enabled: true` and `output.elasticsearch` in the scorch app → Filebeat → host Elasticsearch. No scenario sets this up, and the guide does not start Elasticsearch: run `docker compose up -d es kibana` in the fork's `docker` directory first (it takes up to half of the host's memory). `pcap` ends only the captures that it started, so an ad hoc capture can run at the same time. Start resets minimega's capture filter and snaplen for the experiment | SCORCH run folder, and Kibana if it runs |
| In-guest view (e.g., the IPsec endpoint) | SCORCH `tcpdump` | SCORCH run folder |
| Continuous NSM | `mirror` app → Malcolm. Needs the capture-VM flow and `df_default=false` on the host GRE port, or frames are lost. The range's `mirror` app sets both ([§14](#14-blue-team-monitoring)). Mirrored frames are 802.1Q-tagged, so ad hoc filters need `vlan and` | Zeek/Suricata/Arkime in Malcolm |
| Offline analysis of a saved pcap (for example a SCORCH capture) | Copy it into Malcolm's `pcap/upload`, which needs the four pipeline setup steps of [§14](#14-blue-team-monitoring) | Zeek/Suricata/Arkime in Malcolm |
| Flow overview | Netflow tab (non-default bridge `cherrymtn`) | UI |
| Topology traffic graph | SoH `packetCapture` (capture scenario only; monitor VMs join MGMT) | SoH Network Volume graph |
| Blocked-flow evidence | VyOS firewall logs → Wazuh | Wazuh dashboards |

### 15.6 SCORCH pipelines

The runs in `scenario-full.yml`, by run number:

| # | Run | Configure | Start | Stop / cleanup |
|---|---|---|---|---|
| 0 | `vendor-maintenance` | soh (all checks), cc: Malcolm and Wazuh healthy | cc on vendor-ws: restart WireGuard, scripted Guacamole session; cc on ews: benign re-upload of plc-cellar's program, which stops the PLC and sets its outputs to 0 for the compile (the filler holds without beer until the cellar autopilot or the PLC opens BBT-202 again, [§9.6](#96-implementation-status-and-validation)); pause 8m (the compile); cc: plc-cellar `STATUS:RUNNING`; cc: `cm-wazuh-expect` and `cm-malcolm-expect` check the expected alerts; `break` (analyst review) | cc: collect the session log and the Wazuh alerts |
| 1 | `baseline-brew-day` | soh (all checks), cc: Malcolm and Wazuh healthy | pcap (scada-fuxa IF0, plc-brewhouse IF0+IF1, rio-brewhouse IF0), plantevent `start-batch recipe=fire-of-the-phenix` (two brews, on top of the two that the plant asks for at 05:00 on Mondays and Wednesdays, [§9.6](#96-implementation-status-and-validation)), pause 30m (the start of a brew day: one brew takes five to six hours), soh (`network-config`, `custom-reachability`, `custom`) | plantevent `withdraw-batch`, stop pcap, cc: export FUXA alarm history and an InfluxDB backup / plantevent `withdraw-batch`, stop pcap |
| 2 | `utility-outage` | soh | pcap (rtu-der IF0+IF1, plc-power IF1, gen-ats IF0), plantevent `utility-breaker open`, pause 10m, cc on plc-power: Modbus read of gen-ats's genset-running and ATS-on-emergency bits, plantevent `utility-breaker close`, pause 10m. Nobody has to reset anything: the CO₂ supply is back when the genset carries EP-1, after about 10 s, and at the end of the run all feeders are closed and, if its shift still has bottles to fill, the packaging line runs again ([§6.7](#67-cellar-co2-life-safety-interlock)) | plantevent `utility-breaker close`, stop pcap / plantevent `utility-breaker close`, stop pcap |
| 3 | `cellar-co2-leak` | soh | pcap (bas-fuxa IF0, bas-vent IF0), plantevent `co2-release fv=FV-102 rate=high` (10 minutes), pause 8m, cc on bas-fuxa: BACnet reads of bas-vent's purge-fan status and CO₂ tier 1 | stop pcap / stop pcap |
| 4 | `packaging-shift` | soh, cc on plc-packaging: Modbus reads of the filler's PackML state until it is Execute, for 20 minutes at most | pcap (plc-packaging IF1, rio-packaging IF0), qos (50 ms and 1 % loss on plc-packaging's field link), plantevent jams of the labeler and the filler, pause 45m | remove qos, stop pcap / remove qos, stop pcap |
| 5 | `detection-battery` | soh, cc on plc-utilities: Modbus read of its own CO₂ shutoff latch (must be clear) and of the bulk valve's limit switch (must be open) | pcap (bas-fuxa IF0, plc-utilities IF0+IF1), plantevent `gas-detection battery-fail`, pause 10m (time to find the trouble lamp), cc on bas-fuxa: BACnet read of bas-vent's trouble contact, plantevent `utility-breaker open`, pause 15s, cc on plc-utilities: latched and closed, plantevent `utility-breaker close`, pause 10m (time to press Reset), cc on plc-utilities: clear and open ([§6.7](#67-cellar-co2-life-safety-interlock)) | plantevent `gas-detection battery-restore` and `utility-breaker close`, stop pcap / the same |

**After a failure or a cancel.** When a component of `start` fails, or an operator
cancels the run (Ctrl+C, or the stop button of the SCORCH page), phenix goes on with
`stop` and then `cleanup`. After a cancel the two have 4 minutes in all, and a stop of
the experiment waits for them. A failure in `configure` runs only `cleanup`, and so does
`phenix experiment scorch <experiment> --run <N> --cleanup`, which is for a run that
phenix itself did not end or whose cleanup failed. phenix refuses it for a run that
lists nothing in `cleanup`. So what a run changes is undone in both stages, and the
second one changes nothing when the first one worked: the utility breaker is closed
again, the detection panel gets a new battery, `qos` takes its impairment back, and
`pcap` ends its captures. Both do so also in `cleanup`, and touch nothing that another
program set ([§16](#16-new-and-extended-software)). A CO₂ release and a jam end by
themselves. The brews of run 1 that have not started are withdrawn, and one that runs is
finished ([§9.6](#96-implementation-status-and-validation)). The CO₂ shutoff that run 5
latches stays until an operator resets it: the run trains that reset, and no component
writes to a life-safety latch. Run 0 lists nothing, because its tunnel and its session
leave nothing to undo and the PLC finishes the upload alone. A test in `apps/` runs the
real components of each run against a stand-in for minimega, ends the run after each
step, and checks that nothing is left and that a capture and an impairment of somebody
else are still there. phenix's own handling of a cancel has not run with this range.

Run 4 works only while the line runs: on weekdays from 06:00 until the shift's order
is filled, at about 09:00 ([§6.3](#63-areas-equipment-and-control-strategies)), and
with beer in BBT-202 ([§9.6](#96-implementation-status-and-validation)). Later in the
day somebody has to start the line first, with Reset and Start. On a line
that stands, the jams change nothing, so the run stops at the check in `configure`,
before it changes anything. The line's own jams hold the filler for 4 % of the shift, for
4 minutes on average (80 simulated shifts), and its operators clear them. So the check
waits for the filler to run: for 20 minutes, in which 99 of 100 of these stops end. A line
that is stopped or aborted gets 10 minutes from its stop on. During the shift its operator
starts it again within two, and after an outage it runs about six minutes after the utility
is back. After that the step fails, and its last message names the state and the cause
(`filler HELD, cause: no beer`). Waiting was chosen over clearing the jam through the event
API, because a jam that the range made itself is part of what the trainees see.

Run 5 ends as failed when nobody has reset the shutoff in its ten minutes. A latch that
is set before the run stops it at the check in `configure`. An outage that falls into the
weekly genset exercise latches nothing, because the genset already carries EP-1, so the
run then fails at its check of the latch.

The `cc` validators run on the phenix host; `tests/soc` runs each one on output
that must pass, and on wrong output and none at all, which must fail. Run 0's
`break` step waits without a time limit until somebody clicks **Exit** in its
terminal on the run's page in the phenix UI, because `phenix ui` does the run and
not the command that started it. The `vendor-session` step fails when the server
ends the session before its
90 s are over. It does not prove the login on the EWS (xrdp draws its error
screen too); Wazuh rule 100402 in `expect-wazuh` does. The `plc-status` step also
reads the upload's log for the start of the new program, because the runtime
keeps the old one running when it rejects an upload. The
`expect-malcolm` step matches the start of a Suricata signature or Zeek notice
name, because Malcolm indexes `rule.name` as a keyword. It looks back 30 minutes,
so also at the run's own health check, whose probes raise none of the names. The
name of the WireGuard handshake does not prove the session: a tunnel with traffic
makes a new handshake every two minutes. None of the runs has run
on a range. Not in them yet: `loop` with `replace` to randomize event times and
magnitudes, vmstats and hoststats, and a collector stage (OEE from InfluxDB),
which are [future work](FUTURE_WORK.md#exercise-support). Validate the configs
offline with `phenix-scorch-validate`.

The `plantevent` component reaches the sim-ctl event API through the
autotunnel forward of `sim-ctl:8081`. The host port is random, so the component
resolves it at the start of each stage with `cc tunnel list sim-ctl`, which also works
when `phenix ui` does not run. It opens a tunnel itself when none
exists, and it never assumes a fixed `localhost` port. It posts only when
`/api/v1/health` reports `ok`; it waits up to a minute for that
(`health_timeout`) and then fails, because the API accepts events also while
the simulation does not run.

### 15.7 Images

| Image | Base | Contents | Notes |
|---|---|---|---|
| `cm-openplc` | noble minbase | OpenPLC v4.3.2 runtime (native install, with a patch of its S7 server) and the build toolchain (the runtime compiles uploads on the VM); the topology injects the provisioning script and unit | Program ZIPs are built outside the image by `plc/common/build_zip.sh` (the ci ZIP by `plc/plc-cellar/build_zip.sh`). No v3 image: the spike chose v4 |
| `cm-fuxa` | noble minbase | Node 22, FUXA pinned by commit (the v1.3.6 release), drivers installed into `server/node_modules` at build, where FUXA loads them from (`modbus-serial@8.0.25`, `node-opcua@2.190.0`, `node-snap7@1.0.9`, `node-bacnet@0.2.4`), `fuxa.service`, Wazuh agent; the topology injects the project-import script and its unit | Used by scada-fuxa and bas-fuxa |
| `cm-otsim` | noble minbase | Pinned `patsec/ot-sim` built from source (pyzmq built from source, C++ DNP3 module, the E2E DNP3 master, the four Go modules the range runs), HELICS, systemd unit; the app renders the nftables MGMT policy. BACpypes3 and pydantic sit in the venv of ot-sim's Python modules for the BACnet module, which the app injects ([§16](#16-new-and-extended-software)) | Replaces the prebuilt focal image, which has no service unit. One image for every ot-sim node, DNP3 included ([§12.3](#123-ot-sim-field-devices)) |
| `cm-sim` | noble minbase, 16G | HELICS 3.6 + pyhelics, OpenDSSDirect.py (`~=0.9.4`), SimPy, cherrymountain_sim, cm-viz with its vendored three.js and `websockets` 17 ([§15.10](#1510-white-cell-3d-view-cm-viz)), chrony, nftables. The models do not use CoolProp or pvlib, and SciPy, PackMLpy, and `ht` are needed only by the tests ([§9.6](#96-implementation-status-and-validation)). Single-node OpenSearch 3.10 (ground truth, security plugin off) and Grafana 13 with the OpenSearch data source plugin, started only where the app injects `ground-truth.env` (sim-ctl in full and lite) | Built |
| `cm-historian` | noble minbase | InfluxDB 2 OSS, Telegraf, Grafana, Mosquitto, Wazuh agent | |
| `cm-desktop` | noble mingui | The Xubuntu desktop, Chromium (kiosk; from the xtradeb PPA, pinned to `chromium*` only, because Debian's package no longer installs on noble), WireGuard tools, protonuke, Wazuh agent | Role injections: HMI, corp, vendor, analyst |
| `cm-ews` | noble mingui | OpenPLC Editor, Chromium (as in `cm-desktop`), Wireshark, mbpoll, BAC0, pymodbus, asyncua CLI tools, xrdp, Wazuh agent | |
| `cm-guacamole` | noble minbase | Docker + the guacd, guacamole, postgres, and nginx images saved in the image (loaded into Docker at first boot), recording directory, Wazuh agent. TOTP and recording are in the stock guacamole image | |
| `cm-svc` | noble minbase | chrony, dnsmasq, rsyslog, Wazuh agent, and BACpypes3 in a venv for the BBMD service (the topology injects `cm_bbmd.py` and `cm-bbmd.service`, on ot-svc and bas-bbmd only) | |
| `cm-malcolm` | noble minbase, 64G | Docker + the 22 pinned Malcolm images saved in the image (loaded at first boot), Malcolm's checkout, openvswitch, the host settings of Malcolm's installer, and a Wazuh agent. The topology injects the rest: the provisioning script, which runs Malcolm's configurator on the profile's settings file and does the four upload-pipeline setup steps, and the capture unit, which adds the capture flow ([§14](#14-blue-team-monitoring)) | Largest image |
| `cm-sensor` | noble minbase, 32G | The capture half of `cm-malcolm`: Docker with the Malcolm images that a sensor needs, Malcolm's checkout, openvswitch, and a Wazuh agent. It has no OpenSearch and no dashboards. The topology injects its first boot | The network sensor of a site of the fleet that has no SOC. It forwards to the Malcolm of `fr` ([images/README.md](../images/README.md#cm-sensor)). No other variant uses it |
| `cm-wazuh` | noble minbase, 32G | Wazuh all-in-one (manager, indexer, dashboard), offline install | |
| `cm-wireguard` | noble minbase | Derived from `renewables/wind/plant/phenix-images/wireguard.yml` of sceptre-phenix-topologies (focal), rebased on noble, plus chrony and a Wazuh agent. IP forwarding is not on in the image: the startup hook turns it on once the nftables policy has loaded ([§13](#13-vendor-remote-access)) | dmz-vpn |
| `kali-purple` | upstream (`sandialabs/sceptre-phenix-images`), kali-rolling mingui, 80G | Kali Purple (XFCE with the purple theme and menu), Suricata, Wireshark, Docker, PEAT, and parseus with its offline bundle of container images | soc-purple. Not built from a config in this repository: `make kali-purple-bundle && make kali-purple PARSEUS_OFFLINE=1` in the images repository at its release **v2026.12.03**, cloned under `/phenix`, which the phenix container sees (the Makefile injects miniccc). From v2026.12.10 on, the recipe adds Malcolm, which the range already has: the image is then 160G and parseus answers on port 8443. Without `PARSEUS_OFFLINE` parseus's first-boot install needs the internet |
| `vyos` | prebuilt (sceptre-phenix-images) | VyOS rolling with miniccc built in (`-m` build flag). It reports `999.<timestamp>`, not 1.5, since vyos-build T9547 changed rolling versioning on 2026-10-31 | `oras pull`, or build with the images repo's `scripts/vyos/build-vyos.sh`; topology uses `os_type: vyos`, `inject_partition: 3`, ≥2 GB. `rolling` moves daily, so record the build used |

- **miniccc.** Every Linux image gets miniccc via
  `phenix image inject-miniexe`, which SoH, cc, and SCORCH require. That
  command does not work on VyOS, so the prebuilt VyOS image builds miniccc
  in instead. protonuke is added the same way, to a copy of `cm-svc`
  (`cm-svc-protonuke.qc2`, for inet-traffic) and to `cm-desktop` (corp-ws and
  vendor-ws).
- **arm64.** `tools/arm64/build.sh` builds a config of `images/` for an arm64
  phenix host. Only the four images of the ci variant (`cm-sim`, `cm-otsim`,
  `cm-openplc`, `cm-fuxa`) were built that way. The commit that added the tool
  reports that they came up healthy under burger and does not say what that is
  ([Status](#status)). The Images
  workflow does not publish them. The topologies here are for amd64
  ([images/README.md](../images/README.md)).
- **Root access.** Range images follow the repo convention of a passwordless
  root console (`POSTBUILD_NO_ROOT_PASSWD`, a phenix default kept verbatim),
  which also turns on root SSH with an empty password. Every config in `images/`
  turns that off again with `INSTALL_SSHD_HARDENING`, an `sshd_config.d` drop-in
  (it wins, because sshd keeps the first value and the include comes first) with
  `PermitRootLogin no` and `PermitEmptyPasswords no`. The firewalls do not separate
  the hosts of one zone, so a default root login on scada-fuxa, a PLC, or malcolm
  would be open to each neighbor. The hosts on the vendor path, `ews`, `dmz-jump` (`cm-guacamole`),
  and `dmz-vpn` (`cm-wireguard`), also allow no forwarding and three tries. On the
  DMZ hosts password logins are off entirely; on `ews` they stay on for the vendor
  account's Guacamole SSH session, and xrdp refuses root (`AllowRootLogin=false`).
  That session is the only SSH login between hosts that the range needs.
  `kali-purple` (soc-purple) is built elsewhere, from the phenix defaults, and this
  repository does not change its SSH settings.
  The passwordless root console stays on every image but `cm-ews`, for the white
  cell's VNC and cc access: an accepted lab-only risk
  ([§13](#13-vendor-remote-access)). `cm-ews` locks root's password (`passwd -l`),
  because ordinary accounts log in there; its console desktop logs in by itself
  and neither locks nor blanks.
- **Updates.** debootstrap installs from noble's release pocket (April 2024) alone, and
  the phenix Image config has no field for another one. So `INSTALL_UPDATES`, the first
  script of every config and the same text in each, adds `noble-updates` and
  `noble-security`, upgrades, and removes the release kernel and the firmware for
  physical devices. The packages are those of the day of the build. A package from
  universe can stay without a fix: Ubuntu publishes the fixes for `xrdp` (`cm-ews`) and
  `mosquitto` (`cm-historian`) only through Ubuntu Pro. That is accepted
  ([§19](#19-risks-and-open-questions)).
- **Upstreaming.** Generic images (`cm-otsim`, `cm-openplc`, `cm-fuxa`) are
  candidates for upstreaming to sceptre-phenix-images.
- **Documentation and lint.** `images/README.md` has one section per
  image (purpose, base, contents, build, used by, pinned versions), added in
  the same change as the image config. The hooks check each config against the
  phenix `Image` schema, run shellcheck on every `INSTALL_*` script, and run
  `systemd-analyze` on the units and drop-ins those scripts write. vmdb2
  renders the scripts with Jinja2 and runs them with `sh -ec`, which is dash,
  so the lint checks them as dash, rejects `{{`, `{%`, and `{#`, and checks that `script_order`
  names every script and that a `mingui` image installs a desktop (`phenix
  config create` does not add one; only `phenix image create` does). The
  `POSTBUILD_*` scripts are copies of phenix defaults and are skipped; the
  Images workflow warns when a copy differs from the phenix it builds with
  (`tools/ci/check_image_defaults.py`).
- **Pins.** `OTSIM_REF` in `cm-otsim` is ot-sim commit `15ce846f`, which the
  integration test's image builds too (the `otsim-noble` spike ran `9dc33047`).
  pip constraints lists hold every package of the venvs in `cm-otsim`,
  `cm-openplc`, `cm-ews`, and `cm-sim`. `CM_REF` in `cm-sim` names a commit of
  this repository, and `CM_SIM_TREE` and `CM_VIZ_TREE` the git tree ids of the
  two packages (`sim/cherrymountain_sim`, `viz/cherrymountain_viz`) at it. The
  pin trails a commit that changes either package by one: a second commit moves all three, and `tests/soc/test_image_python.py`
  fails until it does.

### 15.8 Builder package

After the topology is published, open it in Builder. Add zone groups,
notes, and custom icons (brew kettle, fermenter, bottle, BACnet). Then
export `builder/cherrymountain.package.yaml` (not yet created;
[future work](FUTURE_WORK.md#exercise-support)) with its linked scenarios and
the list of required images, apps, and files. The `builder-doc` annotation
is never hand-written.

### 15.9 Operations

This subsection holds what operating the range rests on: host fit, timing,
reset, failure modes, and the range's own security. Items marked **TODO** are
designed here and not built yet; [FUTURE_WORK.md](FUTURE_WORK.md) lists each
of them with the rest of the future work. [USER_GUIDE.md](../USER_GUIDE.md) has the
steps: the host and repositories, the builds, the first start of each variant,
what to check, and how to run an exercise.

**Host prerequisites** ([USER_GUIDE.md §2](../USER_GUIDE.md#2-prepare-the-host)).
The full variant is sized for a host with 32 or more cores and 512 GB RAM: its VMs take 160 GB (69 GB for lite;
[§11](#11-node-inventory-and-resources)). The host runs the phenix fork
([§16](#16-new-and-extended-software)). Image storage:
fourteen published qcow2 images of 8 to 64 GB virtual size; compressed they take
about 32 GB (December 2026), and each running VM adds a copy-on-write overlay that grows with its
writes (Malcolm and Wazuh the most), so keep about 150 GB free; the `kali-purple`
image is one more, 80 GB virtual. **Host fit:** the full variant asks 68 vCPUs (2.1×
overcommit on 32 cores; most nodes idle) and 160 GB, under a third of the
host's memory, so nothing is overcommitted and the host keeps its page cache
for the VM disks. **On a smaller host,** in order: set Malcolm's `memory` to
32768 or to 24576 (its stated minimum; the profile then uses a smaller
OpenSearch heap, [§11](#11-node-inventory-and-resources)), set soc-purple's to
16384 or leave the node out (`do_not_boot`; the guide's step 2 has the `--set`
arguments for both), use the slim Malcolm profile (a 12 GB node), run lite
(no SOC, no vendor path), drop the ground-truth Grafana (sim-ctl to 4 GB), and
stop the packaging and BAS sides for exercises that do not need them. On a
128 GB host the full variant needs Malcolm at 24576 and no soc-purple (112 GB
of VM memory).

**Image builds** (the pull commands are in
[USER_GUIDE.md §5](../USER_GUIDE.md#5-pull-the-vm-images), and the build
commands in [Build an image yourself](../USER_GUIDE.md#build-an-image-yourself)). The Images workflow
builds and publishes every image config and `vyos`, so a range host pulls them
(`oras pull ghcr.io/ghostofgoes/brew/<name>.qc2:latest`). `cm-malcolm`
(64 GB) is the slowest, and `vyos` comes from sceptre-phenix-images. Rebuild
`cm-sim` after a change to the `sim/` or `viz/` package (move `CM_REF` and the two tree ids first) and the PLC ZIPs after a
`plant.yaml` change (`plc/common/build_zip.sh --all`).

**Mirror option on the host.** Without `options:df_default=false` on the mirror's GRE
ports, full-size frames are lost ([§14](#14-blue-team-monitoring)). The `mirror` app sets
it when it adds a port. To look at it, run this in the minimega container of each cluster
host: `ovs-vsctl --columns=name,options find interface type=gre`.

**Boot-time budget.** The SoH app waits `startupDelay: 10m` and `c2Timeout:
15m`. The boot order ([§15.3](#153-topology-modules-and-variants)) puts the
routers first, then sim-ctl, the federates, the field devices, the PLCs, and
FUXA, each waiting on C2 of the previous layer. Budget, per layer on a loaded
host: routers 2 to 3 min (VyOS commit), sim nodes 2 min, field devices 1 to
2 min, PLCs 3 to 8 min (the first compile of a program), FUXA 2 min, Wazuh 5
to 8 min, Malcolm 10 to 15 min (its containers). SoH runs a custom test once:
phenix retries a C2 command only while the VM's address or gateway is not set, a
failed expectation is not tried again, and `c2Timeout` is how long it waits for
the answer. So the Malcolm and Wazuh health tests wait themselves: each asks its
health script again every 15 s, for up to 10 minutes, and prints the last
answer. A PLC that is still compiling when its test runs fails that pass; run
SoH again.

**Reset between exercises.** A stop and a new start, with `phenix workflow apply` or
on the phenix page, give a fresh range. (`phenix experiment start` and `restart` run
outside the web server, so they open no forwards and the app's five-minute refresh
does not run.) phenix runs every node as a snapshot (`snapshot` defaults to
true, `setDefaults` in `types/version/v1/node.go`), and at each start it makes
a new overlay from the image and injects the files again
(`minimega_script.tmpl`). So every start is a first boot: the federates begin
from the initial state, the PLCs load and compile their programs, FUXA imports
its project, Malcolm loads its container images, and everything stored inside
a VM is gone: the Malcolm and Wazuh indexes, the historian buckets, the
ground-truth indexes, Guacamole's recordings and TOTP enrollments, and any
password a VM generated for itself. The retention settings of
[§14](#14-blue-team-monitoring) and [§12.4](#124-historian-and-engineering-workstation)
therefore bound one continuous run, not the life of the range; the cleanup
stage's exports are what survives a stop, in one folder per run
(`files/cherrymountain/<start time in UTC>/`). They are small: a week of as many points as
FUXA and Telegraf write in full and lite made a backup of 12 MB in InfluxDB 2.10, and a
week of ci's SQLite store packs into 3 MB. So nothing deletes them, and nothing guards
the disk ([USER_GUIDE.md](../USER_GUIDE.md#stop-reset-and-clean-up)). Keep the experiment directory: it
holds `secrets.json`, `vendor.json`, and `wireguard.json`, so the app's
passwords and keys stay the same across restarts; delete them to rotate. **TODO:** a `cm-reset`
SCORCH run that clears the evidence stores without a restart.

**White-cell guide** (the people who run an exercise):

- Reach the white-cell services with `phenix-tunneler` on the fixed local
  ports of [§15.3](#153-topology-modules-and-variants)
  ([USER_GUIDE.md §8](../USER_GUIDE.md#8-connect-from-your-own-computer)).
- Drive the plant with the SCORCH runs ([§15.6](#156-scorch-pipelines)) or the
  event API; compare what happened (ground truth) with what the SOC saw
  (Malcolm, Wazuh).
- The MGMT plane, the hosts' consoles, and the phenix host are out of bounds
  for players ([§10.1](#101-zones-and-conduits-purdue-model--isaiec-62443)).
- Abnormal injects available now: the plant events of
  [§9.5](#95-scenario-events-and-ground-truth), plus a field-link impairment
  (`qos`) and a benign vendor re-upload through SCORCH.
- **CO₂ supply shutoff (operator runbook).** After a tier-3 alarm, a detection
  failure, or a loss of EP-1 that outlasts the panel's 24 h battery (any loss of EP-1
  when that battery is dead),
  `UTL.CO2.XS02.SHUTOFF` stays set and the bulk valve stays closed. A utility
  outage that the genset carries, with a good battery, and a restart of the federation,
  do not set it.
  Confirm on bas-fuxa that every area is below tier 3 and the shutoff
  relay (`FAC.VENT.XS01.SHUTOFF_OK`) is back, ventilate, then write
  `UTL.CO2.XC01.RESET` from scada-fuxa; plc-utilities accepts it once the relay
  has been healthy for 60 s. A reset from the EWS alerts (Suricata 9000172).
- **Confined-space entry (operator runbook).** Set the vessel's entry permit
  bit from scada-fuxa when the permit is issued, check `XSnn.LOCKED`, and clear
  it when the permit is canceled. An `XAnn` Critical alarm during entry means
  something wrote a locked output: get the entrant out, keep the lockout, and
  hand the time to the SOC (Zeek `Vessel_Entry_Violation`). **Attack injects (TODO, out of scope by
  [§2](#2-goals-and-non-goals)):** a rogue Modbus write from the DMZ, a BDT
  rewrite of a BBMD, a DNP3 control outside the utility's map (rtu-der refuses it,
  so only the SOC sees it), and a PLC program change through the
  vendor path; each has a detection in [§14](#14-blue-team-monitoring) and
  would be a SCORCH `cc` step on vendor-ws or dmz-jump.
- **Ground truth against Malcolm (TODO):** a comparison script on the host
  that pulls the event and state history from the ground-truth OpenSearch and
  the alerts and Zeek notices from Malcolm for a time window, aligns them on
  sim time and wall time (the federates stamp documents with sim time,
  [§9.5](#95-scenario-events-and-ground-truth)), and reports each event as
  detected, late, or missed.

**Failure modes.**

- *sim-ctl is a single point of failure.* It runs the HELICS root broker, the
  coordinator of the federation, the weather federate, the event API, and ground
  truth. Without the broker no value passes between federates, and nobody blocks: in
  real-time mode each federate and each ot-sim I/O module keeps stepping on the last
  values it received, or ends with `core lost connection with broker`. The field
  devices hold their last values, and the PLCs keep running on stale inputs. While the
  weather federate runs, `/api/v1/health` says `degraded` and names every
  federate, and the SoH check `simulation-running` fails. When the same broker
  process answers again (a paused VM, a cut in the MGMT network), the federation
  goes on by itself. So it does with one federate that stood still: one that was
  paused for a minute was back in step within seconds. When the broker's process has
  ended, a new federation forms, as below.
- *A lost federate costs a new federation.* This holds for a federate of a sim node
  and for the I/O module of an ot-sim device. What happens
  to the others depends on how it ended (seen with HELICS 3.6.1 and three to
  five federates on one machine):
  - It left the federation (an error in the federate, `systemctl stop` of a
    `cm-federate@<name>` or of `ot-sim`): the others run on. Its points stand
    still, and writes and events for it are lost.
  - It was killed, or its VM was lost. The broker queues what
    it has for the lost one, and when the queue is full (1000 messages), it
    passes no value between any of the others. The more inputs the lost one had,
    the sooner: this took about 10 s with 80, 40 s with 20, and 220 s with one.
  - It is started again: the broker refuses it with
    `already in initialization mode`, because nobody can join a federation that
    executes. It also takes the refused one's goodbye for that of the federate
    that had joined first, and drops that one. More tries cost nobody else.

  A federation that is still forming is no better. The broker keeps the place of
  a federate that was killed, refuses the one that is started again with
  `duplicate federate name detected`, and waits for the lost one for good: health
  stays `starting`. A restart of the broker alone does not help either, because
  the federates that joined the old one do not join the new one.

  So a federate that failed in a running federation, or was refused, ends with
  exit status 3. An I/O module that has joined once does not try again, and it ends when
  its HELICS thread fails: the image patches it so. Both need all the others to leave and a new broker, which
  `cm-federation` sees to.
- *The federation forms again by itself.* `cm-federation`
  (`topology/phenix-injects/sim/cm_federation.py`) has two parts. The coordinator is
  `cm-federation.service` on sim-ctl. A member process runs in front of every federate:
  the unit of a sim node and the CPU module of an ot-sim device start it in place of the
  federate, and it holds a connection to the coordinator (TCP 23406 on MGMT). When a
  member is lost, the coordinator tells all of them to end their federates, kills the
  broker, starts the next with the same command, and lets everyone join.

  | What happened | What follows |
  |---|---|
  | A federate or an I/O module crashed or was killed | A new federation at once |
  | The VM of a member, or its whole service, started again | A new federation when it is back |
  | A VM is off, or cut off from sim-ctl | The others wait 2 minutes for it, and then form a federation without it. The devices keep the last values of a federate that is missing. When it is back, they form one with it |
  | Somebody stopped a member (`systemctl stop`) | Nothing: the others run on. A new federation when it is started again. A stop within 30 s of the start of a federation, and one that did not end cleanly, count as a loss |
  | The broker ended | A new federation at once |
  | The coordinator ended | Nothing: systemd starts it again, and it finds the broker and the members. When the broker ended meanwhile, it forms a new federation |
  | sim-ctl started again | A new federation when the members are back |

  - **The plant goes on where it was.** Each sim federate saves its state every 10 s,
    after each event, and at its end, and loads it in the next federation: temperatures,
    tanks, batches, the calendar, an event in force, and events that wait. A federate
    that was killed comes back up to 10 s behind the others. The ot-sim devices keep
    their last values the whole time, because only the I/O module ends, so the PLCs see
    points that stand still and not zeros. The PLCs write their outputs in every cycle, so
    those arrive afterward. A command from bas-fuxa to a BACnet controller goes out once.
    One given in the pause, or in the last 10 s before the building federate was killed,
    is lost, although the controller shows it. The simulated clock stands still too, and
    is behind by that much from then on. A federate that was away for longer, stopped or
    with its VM off, comes back with the state and the clock of the moment it left, so its
    `sim_time`, its tariff, and its calendar stay behind the others' by that long. Only a
    restart with `--fresh` puts all of them on one clock again. The state is on the disk
    of the VM, so a new start of the experiment begins with a new plant, as ever.
  - **It does not go round in circles.** The second restart within an hour waits until
    1 minute after the first, the third 5 minutes, and the fourth 15 minutes. After four,
    the coordinator leaves the federation as it is, until somebody runs
    `cm-federation restart`. It writes this to its journal as an error.
  - **A part can be left out.** Give a simulation node a shorter `federates` list in the
    scenario, or set `general.do_not_boot` on a simulation node other than sim-ctl. At
    `fc` that also works for the three BAS controllers. Another VM waits for every other
    device, and phenix refuses an experiment in which a VM waits for one that does not
    boot. So take the device off the `delay.c2` list of that VM too. This leaves out
    cs-bas-vent, for example:

    ```shell
    --set 'spec.nodes[general.hostname=cs-bas-vent].general.do_not_boot=true' \
    --set 'spec.nodes[general.hostname=cs-bas-fuxa].delay.c2=[{hostname: cs-bas-rtu-taproom}, {hostname: cs-bas-coldroom}]'
    ```

    The broker then does not wait for those federates, `cm-federation status` lists them
    under `absent` and not under `missing`, and the SoH checks of the federation stay
    green. One that starts later joins as any other. A plant without a federate of a
    simulation node is not whole, though: the event API says `degraded`, and the check
    `simulation-running` fails.
  - **A VM without its disk image is not left out.** phenix refuses the start and names
    the VM. It goes on only when it treats minimega's errors as warnings, or with the
    setting `experiment.disk-check` at `warn` or `off`, and only when no other VM waits
    for that one. The federation then forms without that VM's federates, but they are
    under `missing`, and the checks fail.
  - **It hides nothing.** Each federate writes a `federation-restart` event to the
    ground truth, with the number of the federation, the reason (for example
    `rio-cellar: ended by SIGKILL`), and the time of the state that it loaded. The
    coordinator's journal and `cm-federation status` on sim-ctl list every restart,
    and the SoH check `helics-federation-whole` says how many there were. A device that a
    player stops stays stopped. One whose I/O module a player kills is back within a minute the first time.
    For an exercise in which it must stay lost, set `federation.automatic: false` in the
    metadata of the `cherrymountain` app: the loss then shows in `status` and in the SoH
    check, and nothing happens until somebody runs `cm-federation restart`.

  What it does not see is a federate that hangs: its process lives, so its member has
  nothing to report. `/api/v1/health` names one of a sim node after some seconds.
  Restart that one by hand, or the federation.

  This was measured on one busy machine, with the 19 federates of full as processes (the
  seven of the simulation, and twelve of ot-sim's own I/O modules with the image's
  patch): after the kill of the power federate, and of the I/O module of rio-cellar, all
  of them were in the next federation after about half a minute. With an ot-sim device in
  its container, its Modbus registers kept their values during the restart and moved again
  after 20 to 27 s, also after a kill of the broker. Nothing of this has run on the
  range's VMs. `sim/tests/test_federation.py` and `tests/otsim` run a small federation of
  the kind. What the PLCs make of the pause was seen with the five compiled programs, the
  batch engine, and the federates in one process: with a pause of 25 s every 8 minutes
  through five hours of a brew day, and one every 47 s through a utility outage, the
  same alarms came as without a pause, and the batches went on.
- *Restarting the federation by hand.* On sim-ctl:

  ```sh
  cm-federation status            # the members, what is missing, and every restart
  cm-federation restart           # form the federation again; the plant goes on
  cm-federation restart --fresh   # the same, and the plant starts from its initial state
  ```

  `restart` takes every member that is there, stopped ones not, and also clears the limit
  above. It ends with 0 when each of them has started its federate; the values move some
  seconds later. A SCORCH run does the same with a `cc` step on
  sim-ctl. Do not start the broker by hand, and do not use
  `90-helics-broker.sh` for it (at a site of the fleet, where the `cherrymountain` app
  starts the first broker, `55-cm-helics-broker.sh`). A stop and a new start of the
  experiment also gives a fresh plant, and a fresh range with it: the evidence stores
  start empty.

  For `--fresh`, end the brew day first. On the Batch view, press
  **Abort** if a batch runs, and wait for *Aborted*. Then press **Reset**, which also
  empties the queue, and wait for *Idle*. The plant then starts from its initial state
  and the clock from `clock.start`, also for a member that is away and comes back later,
  while the PLCs keep their own state and the BACnet controllers the commands of
  bas-fuxa, which the new plant does not know until they are given again. plc-cellar
  takes each fermenter's stage from the beer that it now finds, and plc-brewhouse fills
  its two liquor tanks to the top. The knockout inlets and the transfer permissive are
  shut while the panel's contacts read 0. A batch that nobody ended goes on in its phase
  over the empty
  vessels of the new plant. In the mash-in it goes on with plain water, is
  reported as complete, and leaves the water in FV-101 under the next brew. In a mash
  rest, the vorlauf, the lauter, or the boil it times out, up to two and a half hours
  later, and holds the queue, in which the old day's brew stands before the two of the
  new 05:00. An Abort then empties the queue
  too, so press **Reset**, and **Start** once for each brew.
- *A field device that starts again serves zeros.* This holds for its VM and for the whole
  `ot-sim.service`: from its start until the next federation runs, it serves 0 for every
  point. What the PLCs do with these zeros was seen with the five compiled
  programs and the federates in one process: no CO₂ shutoff latches, plc-power
  opens no feeder (only while it still holds one open after an outage does it
  count the zeros as an open 52-M, and after 3 s of them shed again and start the
  restoration over), and the packaging line runs again in seconds. A CIP wash in progress is held, because
  its return flow and its route are gone.
- *Stale values and quality.* Modbus has no quality flag. OpenPLC's master
  keeps the last input value on a lost RIO link (`keep-last-value`), and peer
  reads go to 0 (`set-to-zero`); FUXA keeps the last value of a BACnet tag
  whose device stopped answering. Neither the PLCs nor FUXA mark a value as
  stale today. **TODO:** a RIO heartbeat point per RIO that each PLC watches
  (the same fix as the CO₂ relay's, [§19](#19-risks-and-open-questions)), and
  FUXA tags that show the age of their last update.

**Time synchronization.** One NTP hierarchy: `inet-traffic` is the public stand-in
for the internet zones; `ot-svc` serves the OT zones and the DMZ; `sim-ctl`
serves the MGMT-only field devices; the routers take time from those through
the `ntp` app ([§15.2](#152-apps)). All three
servers run from their VM clocks (no upstream), so the range agrees with
itself, not with the real world. Guacamole's TOTP needs dmz-jump and the
vendor's laptop within 30 s of each other: both follow the hierarchy
(vendor-ws through inet-traffic, dmz-jump through ot-svc), and the VM clocks start
from the host's, so they agree unless a VM is paused for a long time.

**Which clock each part uses.** There are two: the wall clock of the VMs, which phenix
sets to UTC, and the simulated time of the plant, which starts at `clock.start`
([§9.4](#94-time-and-initial-state)) and is the local time of the plant with a fixed
offset, so its days have no change to or from daylight saving time.

| Part | Clock | Zone |
|---|---|---|
| Packaging shift, brew schedule, tariff and demand windows, weather, taproom hours | simulated | the plant's |
| plc-power's schedule | simulated: it reads the ATS controller's clock registers | the plant's |
| Fermentation (`CEL.CLK.KI01`) | simulated, 48 times faster ([§9.4](#94-time-and-initial-state)) | hours, no time of day |
| The other PLCs, ot-sim, and FUXA's batch engine | none: they count elapsed time | the Batch view gives the start times in UTC |
| Vendor's approved window, and the names of Wazuh's log files | wall | the plant's (`CM_WAZUH_TZ`) |
| Alerts, Zeek, Suricata, Arkime, the historian, FUXA's trends and alarms, and the ground truth's `@timestamp` | wall | stored in UTC; a page shows them in the zone of its browser (UTC on the desktops of the range) |
| The historian's daily copy into `records` | wall | UTC: it runs at 00:10, in the plant's evening |
| Zeek's `PLC_Change_During_Vendor_Session` | wall: two hours from the vendor's session on, at any time of day | |
| The logs of every other VM | wall | UTC |
| Ground truth's `sim_time`, cm-viz, and the KPIs | simulated | the plant's |

So a demo that moves `clock.start` does not move the approved window: at the simulated
05:00 it can be any time of the day in Wazuh. The ground truth carries both times and
lines up with Wazuh and Malcolm directly.

**Range security** (the range's own exposure, not the plant's):

- The autotunnel forwards listen on the phenix host on random ports
  (50000–64999). minimega's tunnel listens on `:<port>`, every interface of the
  host, because phenix gives it no address, so anyone
  who can reach the host can reach FUXA, Grafana, Malcolm, Wazuh, the
  ground-truth OpenSearch (no authentication), and the event API (no
  authentication). The phenix UI has no login in the Docker deployment
  either, and `phenix-tunneler` carries the same forwards through it. Run the
  host on a trusted network or firewall those ports and the UI to the white
  cell. **TODO:** bind the forwards to `127.0.0.1`, so the tunneler and SSH are
  the only ways in. The range's minimega can do it
  (`cc tunnel <vm> 127.0.0.1:<port> ...`). phenix does not use that yet, so what is
  left is a change in phenix.
- The ground-truth OpenSearch (sim-ctl 9200, label 19200) runs with its
  security plugin off, the event API (8081, label 18080) has no
  authentication, and HELICS (zmq on 23404, 23405, and the federate ports) and the
  coordinator of its federation (23406) have none either. Commands to the coordinator
  work on sim-ctl only, but another MGMT host can pretend to be a member. All of them
  are on MGMT, which no player zone routes to, and the
  per-host nftables MGMT policy limits who reaches them. They are accepted
  range risks; enabling OpenSearch security and an API token are
  [future work](FUTURE_WORK.md#network-and-the-ranges-own-security).
  The root broker's web server listens on port 8080 of every interface of
  sim-ctl, also with no authentication; the MGMT policy has no rule that lets a
  host reach it.

**FUXA kiosk login.** The HMI kiosks sign themselves in to FUXA as `operator`
(the owner's decision), so an operator station can write values and press
buttons with nobody logging in. `cm-kiosk`, which the app renders, is a
standard-library Python supervisor:

- It waits until FUXA's project has the kiosk's view, then starts Chromium with
  `--remote-debugging-pipe`. The debugging protocol runs over two inherited file
  descriptors, so there is no port and no socket.
- It signs in itself (`POST /api/signin`), so the password never enters the
  browser, and hands the page the session: FUXA's client keeps it in the tab's
  `sessionStorage`, which a script registered for new documents fills before
  the page starts.
- Every 5 s it looks at the page. It renews the session at two thirds of the
  token's life (about every 8 h; the view reloads then), restores one the page
  lost, and restarts a browser that exits or stops answering. FUXA's own
  renewal runs only after a click, so it does not keep an untouched screen
  signed in.
- If the sign-in cannot be made (FUXA down, the account not there yet), the
  view still opens as a guest and the sign-in is tried again after 10 s, 20 s,
  and so on up to every 120 s. A session of any other account on a kiosk is
  replaced by the operator's at the next look.
- The password reaches only the HMI hosts, in `/etc/default/cm-kiosk-credentials`
  (0600, root). The script writes `/run/cm-kiosk/status`, which the SoH check
  `kiosk-operator-session` reads.

The accepted risk: anyone at an HMI's console is the operator, and the sign-in
is a clear-text HTTP POST on the HMI VLAN at each start and renewal, as it is
when a person types it. The script ran against a FUXA 1.3.6 server with the
image's Chromium build on a virtual display (sign-in, renewal past expiry, FUXA
restarts, a missing account, browser crashes); no kiosk VM has run it.

**Alarm shelving (TODO).** ISA-18.2 shelving is a FUXA feature, not a PLC one:
an operator shelves an alarm for a fixed time (default 8 h, at most one shift)
with a reason, the shelved alarm keeps evaluating and unshelves on expiry, and
the shelf list is part of the shift handover. FUXA 1.3.6 can acknowledge and
silence but has no timed shelve, and a server script has no call that disables an
alarm. The proposal, not tried yet, is to let FUXA alarm on a tag of its own server
device that a script drives from the process tag and the shelve's timer, and to log
both the shelve and its expiry to the historian.

**Log volume.** VyOS `default-log` has no rate limit, so a scan produces one
syslog line per dropped packet, and one alert. Mitigations in place: rule
100104 marks a scan with one alert a minute for ten drops from one source (each
drop still has its own alert, so a flood grows both indexes), and the retention
policies of [§14](#14-blue-team-monitoring) keep the Wazuh and Malcolm disks from
filling. **TODO:** Wazuh's analysisd EPS limit on the manager.

**EWS program-change detection without cm_plc_tool (TODO).** Today a change
made with `curl` on the EWS leaves only network evidence (the REST session and
size, and the vendor-session correlation in Zeek). The design: install
`auditd` in cm-ews with an `execve` rule for interactive users
(`auid>=1000`), have the Wazuh agent read `/var/log/audit/audit.log`, and add
a rule on commands whose arguments name an OpenPLC REST path
(`upload-file`, `start-plc`, `stop-plc`) or port 8443.

**Shared shell library (decided against for now).** The wait-and-retry loops
in the provisioning scripts look alike, but each script is injected alone into
a different image by the topology or the app, and each has its own failure
semantics (exit codes the units' `RestartPreventExitStatus` relies on). A
shared `cm-lib.sh` would add an inject to every node that runs any of them and
a coupling between scripts that ship separately, for a few dozen lines saved.
It is not built; revisit if a fourth copy of a helper appears.

### 15.10 White-cell 3D view (cm-viz)

The viz3d spike (retired; [spikes/README.md](../spikes/README.md#retired-kits)) recommended a GRFICS-style view in
which attacks have visible physical consequences, built from open-source parts
and rendered by the white cell's own browser. `cm-viz` (`viz/`) is that view.

**What it shows.** Three scenes over the same frames:

| Scene | Contents |
|---|---|
| Cellar CO₂ ([§6.7](#67-cellar-co2-life-safety-interlock)) | The room; the four low sensors in tier colors; a gas layer whose height and color follow the sensed ppm; the HMI's layer as a dashed outline when it disagrees with the truth; the purge fans, which spin only when they really run; the horns and strobes, as bas-vent's output drives them; bas-vent's relay and the rio-cellar contact; the BBTs' carbonation-inhibit lamps; leak plumes. In the side panel: the readings at the bulk tank, the filler, and the cold room, their exhaust, and the CO₂ supply shutoff relay |
| Fermenters ([§6.3](#63-areas-equipment-and-control-strategies)) | Fill (truth only for FVs) and temperature color; the head-pressure band against the 15 psig MAWP; glycol jacket valves and the glycol header tinted by supply temperature; spunding vents; PSV lifts with a vent plume; the CO₂ inhibit on the BBTs |
| Plant power ([§7](#7-electrical-distribution-and-energy)) | Utility, T-1, and relay-main's breaker; PV and its curtailment; the BESS state of charge, charge or discharge, and fault with its hottest cell; the MSB with each bus's loads; the genset, the ATS position, EP-1; the tariff window. Chevrons move along each conductor with the flow and grey out on a dead bus |

Every scene has the simulated time and the cellar's 48× kinetic clock, the
age of the data, a ground-truth / operator-view toggle, and a side panel of
truth beside the operator's values with findings computed from the truth: a
purge fan commanded off while tier 1 is active, horns that are silent at
tier 3, tier 2 or tier 3 in an area beyond the cellar or its exhaust commanded
off, an open supply shutoff relay, a dead battery in the CO₂ detection panel, a
carbonation stone open while the CO₂ relay is open, a relief valve lifted, a
spunding setpoint above the MAWP, a release at a vessel, a failing BESS, a lost
utility or an open main breaker. Findings that wait on a controller (a fan starting at tier 1, the
horns, a stone closing when the
relay opens, rio-cellar seeing the relay) are reported only after 5 simulated
seconds, so the snapshot catching the step between does not raise them. A value
that the snapshot does not have shows as a dash, not as a fault. A site of the
fleet that runs no power federate (`cs` and `fc`) has no Plant power scene (the
frame's `power.present` says so), and there the finding on the panel's battery
takes EP-1 as live, as the federates do.

The view greys out and says why when no message has arrived for 5 s, the state
is more than 5 s old, the snapshot stopped advancing, a federate went silent,
or the source is unhealthy (the same 5 s after which cm-viz marks a snapshot
stale). While there is no frame at all, `/ws` sends the reason instead
(`{"status": "waiting", "problem": ...}`): sim-ctl does not answer, or the
federation has not taken its first step. The server sends a message at least
once a second, and a page that gets none for 10 s opens a new connection; the
server drops a viewer that does not answer a ping (every 5 s) within 5 s. The
state's age is the server's own send time minus its sample time plus the time
since the message arrived, so the white cell's clock does not need to agree
with sim-ctl's. It leaves out the time that a message spends on the way.
Rendering is capped at 15 frames per second by default. `svg.html` draws the
same frames in 2.5D for browsers without WebGL, VNC, and low-CPU displays, and
redraws only when a frame arrives; it has the clocks, the data age, and the
findings, but no operator toggle and no side panel. The
gas layer is a picture of the room's one well-mixed value, not a dispersion
model ([§8.3](#83-recommendation)); the page and `viz/README.md` say so.

**Technology.** three.js 0.187.0 (MIT), vendored unmodified in the package
(`viz/cherrymountain_viz/web/vendor/three`, with its license; the npm tarball's
SHA-256 is in `viz/README.md`), so the air-gapped range loads nothing from a
CDN. The geometry is built in code; there are no binary assets. The bridge is
Python (Pydantic frames, `websockets` 17).

**Data path.** The weather federate on sim-ctl subscribes to the snapshot keys
(`plant.yaml` `snapshot`: the cellar vessels and relief valves, the cellar air
and ventilation, every power point and load, and the KPI keys) and serves them as `GET /api/v1/state` on `127.0.0.1:8081`
([§9.5](#95-scenario-events-and-ground-truth)). Truth that no device measures
comes from the cellar's per-vessel outputs (fill, spunding, PSV, and leak
flows). `cm-viz` polls the snapshot twice a second, builds a frame (about
4 KB of JSON), and pushes it over a read-only WebSocket; it also serves the
page, `/frame.json`, and `/healthz` (503 while there is no frame, it is
stale, or the poller has stopped or cannot reach sim-ctl). It never writes to
the event API or the plant, and it drops anything a browser sends. Any error
in a poll (a truncated reply, a bad document) leaves the poller running: the
last frame goes stale and the next poll retries.

**Access path.** `cm-viz.service` on sim-ctl (rendered by the `cherrymountain`
app where the weather federate runs, so full and lite, not ci) binds
`127.0.0.1:8090`. sim-ctl's autotunnel adds `18090:8090`
([§15.3](#153-topology-modules-and-variants)): the white cell opens
`http://localhost:18090` through `phenix-tunneler` on its own machine, whose
browser renders with that machine's GPU. On the phenix host, the port comes
from `phenix vm forward list <experiment> sim-ctl`, reached as `localhost` (the `Host` check below
refuses the host's address). Nothing new listens on MGMT or any range network,
and netcheck's conduit matrix is unchanged.

**Ground-truth leakage control.** The view is ground truth, so showing it
during an exercise removes the detection problem the exercise is about.
Controls: the loopback bind; `IPAddressDeny=any` with `IPAddressAllow=localhost`
in the unit, so the kernel drops anything else even if the bind changes; no
link to it from any HMI or desktop; never through Guacamole, because
`dmz-jump` is the vendor's jump host and an attack path; a page CSP that loads
nothing off the server (`connect-src 'self'`) and an `X-Frame-Options` that
stops other origins framing it; a `Host` check (loopback names only, plus any
`--allow-host`) that defeats DNS rebinding; a WebSocket `Origin` check (the
same host and port as `Host`) that stops another site's page reading frames
through the white cell's browser, both answering 403, also to a header that is
malformed or comes twice; at most 32 open WebSockets; 405 for any
method but GET and 404 for any path outside the page; and a header on every
page saying it is not to be shown to
trainees without a white-cell decision (a walk-down inject, the debrief). The
autotunnel's host-wide listener ([§15.9](#159-operations)) is the remaining
exposure, as for Grafana and the event API.

**Operator view.** Phase 1 (now): the frame's operator layer is not connected
in the range; the page says so and FUXA, through its own autotunnel, goes in a
window beside it. The offline harness fills the layer with the published field
values and can freeze them, which is how the screenshots show a replayed HMI.
The operator toggle draws the vessel readings, the bright tanks' level, relief
valve lifts, jacket valves, carbonation valves, CO₂ sensors and tiers in every
area, the horns, fan commands and status, and the relays from that layer. It is a convenience for the white cell, not a confidentiality
boundary: every frame carries the truth.
Phase 2 ([future work](FUTURE_WORK.md#the-white-cells-3d-view)): a relay on the phenix host that reads the historian's `scada`
bucket through a cc tunnel and hands the operator's values to the page.

**Resources.** `cm-viz` is capped at 256 MiB and half a core
(`MemoryMax`, `CPUQuota`); the spike measured under 1 % of a core for 20
browsers. About 2.2 MB of static files (three.js unminified) load once per
browser: a later load asks with the files' ETags, gets 304 replies, and moves a
few kB. Frames are about 16 to 32 kbit/s per viewer. The weather federate
gains a subscription for each snapshot key. sim-ctl stays 2 vCPU / 6 GB, and the host-fit budget
([§11](#11-node-inventory-and-resources)) is unchanged. No `cm-desktop` change:
the spike found that a range desktop needs `--enable-unsafe-swiftshader` to
render WebGL at all, but it recommends against an in-range renderer, and the
page is unreachable from range desktops; `svg.html` is the in-range fallback if
one is ever wanted.

**Tests.** `viz/tests` (the `cm-viz-tests` hook): frames from snapshots and
the findings; the server's pages, headers, path handling, health, and a
WebSocket that ignores input; `SimctlSource` against the real event API,
including staleness; and the offline scenarios. `test_browser.py` (marked
`browser`; the `cm-viz-browser-tests` hook) loads every scene in headless
Chromium and checks the WebGL context, frame rendering, that the 3D drawing is
not empty, the data binding, the banner's reason with a stale, a missing, and a
silenced feed, the new connection after that, what a second load transfers, and
that no two texts of the 2.5D drawing overlap and none leaves it (in DejaVu Sans,
the wide font of the dev container). It waits for conditions and never for a
fixed time. When it fails, `viz/test-results/` has a picture and the console of
every open page, and CI keeps them. `viz/tools/screenshots.py`
renders the documented views from the real federates.

**Not done yet** ([FUTURE_WORK.md](FUTURE_WORK.md#the-white-cells-3d-view)). The phenix run of the spike plan (the view through a real
cc tunnel, frame age at the 95th percentile, the effect of the snapshot's
subscriptions on the federation's timing over an hour), the operator-view
relay (phase 2), replay from the ground-truth OpenSearch, and a brewhouse
scene.

A second reader of the same frames is the Luanti world (`luanti/`,
[luanti/README.md](../luanti/README.md)). It is a voxel copy of the cellar, the
fermenters, the power and the topology, and coworkers join it from their own
computers with a Luanti client. `luanti/cm-luanti.sh` runs it as a container on
the phenix host network. The `cm_world` mod reads phenix's forwards of sim-ctl
to find cm-viz (8090) and the event API (8081), and finds them again when the
experiment restarts. It uses `clusterPort` ([§15.3](#153-topology-modules-and-variants)), which
only the range's phenix (branch `brew`) lists. A console in the world posts allowlisted events (`purge-fans`,
`co2-release`, `spunding-fault`, `utility-breaker`) with
`source: luanti:<player>`. sim-ctl validates them like any other post. The
`Luanti` workflow builds the image, runs a headless smoke test against the
offline harness and a fake phenix, and publishes the tested image to
`ghcr.io/ghostofgoes/brew/cm-luanti`. The world was also run through a real phenix
and minimega (branch `brew`), with the offline harness in a VM in the place of
sim-ctl, but not yet on a booted range. Its operator view waits for the same relay
as cm-viz's.

### 15.11 Brand

The brewery has one mark and one color scheme, kept in `brand/`
([brand/README.md](../brand/README.md)): a phoenix rising behind a summit, and the
"Phenix Fire" colors as named tokens. The rules: brand color goes on the frame
of a screen (header, menu, sign-in, wallpaper, chart lines), process graphics
stay gray, and the alarm colors are reserved. `sync.py` copies the files to
where each screen takes them and writes a `tokens.css`; its `--check` fails when
a copy drifts or a brand color equals an alarm color.

| Screen | What carries the brand | How | Seen running |
|---|---|---|---|
| FUXA (scada-fuxa, bas-fuxa) | Header, menu with the mark, sign-in box, tab icon and title | The project's layout colors and logo, a header label, the layout's custom styles, an injected `favicon.ico` and mark, and `66-fuxa-brand.sh` for the page title (FUXA has no title setting). At a site of the fleet, the header and the page title also name the site | Yes, in a FUXA 1.3.6 server (scada-fuxa) |
| cm-viz | Page frame, mark, tab icon | The page's stylesheet reads `tokens.css`; colors that carry meaning are left alone. At a site of the fleet, the title and the heading also name the site | Yes |
| Guacamole sign-in (dmz-jump) | Page, card, mark, name, Login button | A branding extension (`cherrymountain-brand.jar`), which `sync.py` builds and the compose file mounts | Yes, in the pinned containers: the sign-in, one-time-code, and TOTP enrollment pages. The colors of a focused field and of the enrollment page's links are set again in `brand.css`, because Guacamole's own are for a white page |
| Grafana (historian, sim-ctl) | Logo, tab icon, sign-in background; dashboard lines in the chart colors | `cm-grafana-brand` replaces Grafana's image files at boot, because open-source Grafana has no logo setting; the app renders the dashboards with the colors, and with the site's name in their titles at a site of the fleet | In part: in Grafana 13.3.4 in a container the mark showed in the menu and on the sign-in page, and the series colors on the plant dashboard; not on a VM |
| Desktops (HMI stations, ews, corp-ws, vendor-ws, soc-analyst) | Wallpaper, launcher icon | `cm-brand-wallpaper` at login sets the wallpaper and keeps it against the image's default | No |
| xrdp login screen (ews) | Title, screen and box colors, title bar, the mark | `cm-brand-xrdp` at boot sets five keys of `xrdp.ini`'s `[Globals]` section from `xrdp.conf`, which `sync.py` makes from the tokens; the mark is a 240x140 BMP, the format xrdp reads. The vendor's Guacamole session signs in with stored credentials and never shows this screen | No: the script ran on the `xrdp.ini` of noble's package (0.9.24) |

Malcolm, Wazuh, the OpenPLC runtime, and InfluxDB keep their own look. The
name an authenticator app shows for the vendor's one-time code is the brewery's
too (`TOTP_ISSUER` in the Guacamole compose file). Not branded: Grafana's tab
title, which the open-source edition cannot change, the text "Welcome to Grafana"
on its sign-in page, and the "Powered by Grafana" footer that kiosk mode shows with
Grafana's own logo.

## 16. New and extended software

| Item | Where | Purpose |
|---|---|---|
| `phenix-app-cherrymountain` | `apps/` (Python `AppBase`, `pyproject.toml`; Dockerfile `FROM` the image that the fork's branch `brew` publishes, pinned by digest; the `PHENIX_IMAGE` build argument names another base). Built, every stage but phenix's post-launch, where it has nothing to do | **configure:** validate `plant.yaml` against the topology; emit `sohProfile`s. **pre-start:** render and inject the OpenPLC `opcua` and `s7comm` plugin configs (derived from the compiled program's debug map; plantgen supplies the Modbus ones) and boot scripts, the FUXA project and `mysettings.json`, Telegraf/Grafana/Mosquitto/InfluxDB provisioning, HELICS federate configs for sim nodes, HMI kiosk URLs and the kiosks' sign-in (the operator password, to the HMI hosts only), Guacamole connections, Wazuh enrollment, the FUXA operator password and the Malcolm and Wazuh web passwords, nftables MGMT policy, and for the ot-sim devices what the `ot-sim` app cannot render: plantgen's register numbers, the telnet module, and the I/O and BACnet modules (with the `helics/federate` annotation) of the BAS controllers. **post-start/running:** verify provisioning; write plant KPIs (batches, bottles, kWh/bbl, demand) to `status.apps.cherrymountain`. The scenario runs the running stage every five minutes (`runPeriodically`); neither stage fails the experiment, and a host once seen provisioned is not asked again. **cleanup:** export the FUXA alarm history, DAQ data, and an InfluxDB backup to the Files directory. **A site of the fleet:** its app block names it (`site`). The app then reads the site's files, uses the site's host names, and starts the site's HELICS broker, because the scenario of a site has no `helics` app ([PLANS.md §4.7](multisite/PLANS.md#47-simulation)) |
| `phenix-scorch-component-plantevent` | `apps/` | Drives the sim-ctl event API from SCORCH (batch, outage, genset exercise, chiller fault, CO₂ release, jam, weather step, CIP panel, CO₂ leak, gas-detection failure or its dead battery, refrigerant leak, BESS thermal), through the autotunnel forward of sim-ctl:8081. The host port is random, so the component looks it up with `cc tunnel list` at each stage, and opens a tunnel itself when none exists ([§15.3](#153-topology-modules-and-variants)). Built |
| `plantgen` | `topology/tools/plantgen/` | Offline generator, built. Inputs: `plant.yaml` and the topology. It writes the `ci`, `full`, and `lite` outputs: scenario `ot-sim` metadata (analog points with `data-type: uint16`, or `int16` where signed), register maps for all three addressing conventions, the OpenPLC `modbus_master.json` and `modbus_slave.json` (with an explicit `buffer_mapping`), FUXA tag lists for both FUXA hosts, explicit HELICS pub/sub lists and the `helics` app block, the `ntp` host list, the `soh` block, the `cherrymountain` app block, the `bacnet/<host>.json` object tables, the `dnp3/<fep>.json` point map, WireGuard key pairs and tunnel addresses (deterministic X25519 keys from a seed, checked against the RFC 7748 vectors), and SCORCH `pcap` VM/interface lists. Outputs are committed, and CI checks they are current (`cm-plantgen-tests`, `cm-sync-check`). From `sites.yaml` it also writes the outputs, the topology, and the workflow of each site of the fleet ([README](../topology/tools/plantgen/README.md#sites)) |
| `cherrymountain_sim` | `sim/` | Process, power, building, and weather federates plus the event API, built ([§9](#9-simulation-and-co-simulation), [§9.6](#96-implementation-status-and-validation)), tested in CI (`cm-sim-tests`) |
| `cm-viz` | `viz/` | The white cell's 3D view of ground truth: a Python bridge from the sim-ctl snapshot to a read-only WebSocket, and a three.js page with three scenes and an SVG fallback ([§15.10](#1510-white-cell-3d-view-cm-viz)); tested in CI (`cm-viz-tests`) and in headless Chromium (`-m browser`) |
| **FUXA batch engine** (`batch_engine.js`) | `topology/fuxa/` (a FUXA server script, embedded by `build_project.py`; [README](../topology/fuxa/README.md#the-brewhouse-batch-engine)) | Sequences plc-brewhouse's ISA-88 phases from the BeerJSON recipe, with a Batch view, and takes brew requests from the view or the brewhouse panel ([§12.2](#122-fuxa-two-instances)). Built; run in a real FUXA server against a stand-in PLC, not yet against OpenPLC |
| `cm-federation` (`cm_federation.py`) | `topology/phenix-injects/sim/` (standard library) | Forms the HELICS federation again when a member was lost: the coordinator on sim-ctl, and the member process in front of each federate and I/O module ([§15.9](#159-operations)). The `cherrymountain` app injects it. HELICS pull request 2912 would make most of it unnecessary ([future work](FUTURE_WORK.md#upstream)). Tested in CI with a real broker (`cm-sim-tests`, `cm-bacnet-tests`) |
| **ot-sim BACnet module** (`cm_otsim_bacnet.py`) | `topology/phenix-injects/otsim/` (BACpypes3 and pyzmq; [README](../topology/phenix-injects/otsim/README.md)) | A BACnet/IP server for the BAS controllers, built in this repository with no fork of ot-sim. The ot-sim CPU module starts it from `config.xml`, and it speaks ot-sim's message bus directly. It maps AI/AO/AV/BI/BO/BV/MSV objects to message-bus tags. Outputs, and value objects that take writes, have a priority array: a command overrides the controller's own logic in the building federate, and relinquishing the last priority sends a null value that hands the point back. Every other write answers `write-access-denied` (BACpypes3 alone accepts any). It answers Who-Is, including one a BBMD forwarded (a unicast I-Am to the client), ReadProperty, ReadPropertyMultiple, and WriteProperty; an object without a fresh value reports a fault. FUXA calls no SubscribeCOV. No BBMD in the module: the BBMDs are separate services ([§11](#11-node-inventory-and-resources)). Built and tested against a real BACpypes3 client, BAC0, and, on loopback, a HELICS broker with the building federate and ot-sim's own I/O module; not run on a VM. A version for upstream ot-sim is on a fork branch ([§19](#19-risks-and-open-questions)) |
| BBMD service (`cm-bbmd`) | `topology/phenix-injects/bbmd/` (BACpypes3) | A small BACpypes3 BBMD with a configurable BDT and listen prefix, run as `cm-bbmd.service` on ot-svc (`/0` prefix) and bas-bbmd. Based on the `bbmd` spike's `bbmd.py`. Its settings are static topology injects, not rendered by the app. Built; not yet run under systemd |
| phenix `vrouter` app limitations (upstream) | `sandialabs/sceptre-phenix` | Found while building the network, and open in the range's phenix too. (1) The rendered rulesets filter only the `forward` chain, so traffic to a router's own address (IKE, SSH, NTP, syslog) is never filtered. (2) Rules have no `log` field, so `cm-vyos-config.sh` turns on `default-log`. (3) netem `loss` is an integer percent (the design wants 0.1 %, the files use 1). (4) Rules have no IPsec policy match (`ipsec match-ipsec-in`), so a rule for traffic that should arrive only through a tunnel also passes a spoofed plaintext packet; `cm-vyos-config.sh` adds it to the utility DNP3 rule. The fork's unmerged branch `feat-vrouter-config-list` lets a scenario give the vrouter app VyOS commands of its own, which could replace the script |
| phenix PR #130 follow-up (upstream) | `sandialabs/sceptre-phenix` (PR 130, `activeshadow:serial-app`) | Reconnect the host `socat` when a VM is redeployed (after `vm kill` it exits and is never restarted), lower the `-d -d -d -d` log volume (4.4 MB per 5 minutes), and see whether a restarted VM registers its C2 client with a newer minimega: up to release 3.4.0, minimega did not dial the guest agent again for a new QEMU of the same VM (fixed in `7b0d0d4`, 2026-12-19, #1872). That is the likely cause of what the spike saw, and it is not proved. The design stays on the current serial app until then ([§15.2](#152-apps)) |
| `sync.py` and `netcheck` | `sync.py`, `tools/netcheck/` | `sync.py` embeds plantgen's app blocks in the scenarios, copies generated files into `topology/phenix-injects/`, and checks them (LFS-pointer aware). `netcheck` traces every §10.3 conduit and default drop statically ([§17](#17-testing-and-validation)). For a site of the fleet, `sync.py` writes the whole scenario and the site's copies of the injected files, and `netcheck` derives the site's rules from the same matrix and checks them. Built |
| `wangen` | `tools/wangen/` ([README](../tools/wangen/README.md)) | Offline generator of the fleet's WAN. It writes the `wan` variant from `topology/wan/wan.yaml`: the workflow, the topology, and the scenario with each router's BGP and VPN configuration. Its tests (`cm-wangen-tests`) check that the committed files are current. Built |
| Repository lint hooks | `tools/lint/` | prek hooks that run `systemd-analyze` on units and shellcheck on shell embedded in image YAML, and that parse the Mermaid diagrams ([§17](#17-testing-and-validation)) |
| phenix `ot-sim` app: BACnet support (optional upstream) | `sandialabs/sceptre-phenix-apps` | The app knows only Modbus and DNP3: for a host with only a `bacnet` block it renders no I/O module and sets no `helics/federate` annotation. Until it supports per-host `bacnet: {interface: IF0:47808, instance: N, devices: [...]}` and `bacnet:` point attributes, the `cherrymountain` app adds the I/O module, the BACnet module, and the annotation for those hosts (`render_otsim`), and a test fails when the upstream app starts to render them. Rendering for the upstream version of the BACnet module is on the `feat-otsim-bacnet` branch of the phenix-apps fork ([§19](#19-risks-and-open-questions)) |
| phenix `ot-sim` app: a choice of the points of a FEP (optional upstream) | `sandialabs/sceptre-phenix-apps` | The app gives a FEP every register of its upstream devices, and its code has a TODO for a choice. Until then plantgen writes the choice (`dnp3/<fep>.json`) and the `cherrymountain` app applies it to the config (`keep_mapped_points`) |
| phenix `ot-sim` app: a number for a point (optional upstream) | `sandialabs/sceptre-phenix-apps` | A point has no setting for its Modbus register or its DNP3 index. The app counts, in the order of the scenario's keys, which phenix sorts, so a new point moves the ones behind it in the alphabet. Until a point can name its number, the `cherrymountain` app puts plantgen's into the config (`number_registers`, [§12.3](#123-ot-sim-field-devices)) |
| phenix `ot-sim` app: telnet support (optional upstream) | `sandialabs/sceptre-phenix-apps`; banner in `patsec/ot-sim` | Generate the `telnet` module config, which the `cherrymountain` app injects until then. Optionally add an SEL-style banner to ot-sim's banner map |
| Image configs | `images/` | [§15.7](#157-images) |
| SoH protocol probes (proposal) | `sandialabs/sceptre-phenix` | Optional upstream proposal: first-class Modbus/BACnet/OPC UA SoH checks, replacing the scripted custom tests |

**The forks that the range runs on.** Each of the three has a branch `brew` with what
the range needs and upstream does not have yet:

| Fork | Based on | What `brew` adds |
|---|---|---|
| [`GhostofGoes/sceptre-phenix`](https://github.com/GhostofGoes/sceptre-phenix) | The fork's branch `ci-e2e-minimega`, which is upstream `main` with fixes. One of them: a canceled SCORCH run still does its `stop` and `cleanup` ([§15.6](#156-scorch-pipelines)) | Port forwards that stay open over a restart of a VM or of `phenix ui`, with their status and host port ([§15.3](#153-topology-modules-and-variants)). SHA-256 and Diffie-Hellman group 19 for IPsec between VyOS routers, and an NTP server for each router ([§10.3](#103-conduit-matrix-default-deny-stateful-logged)). Image builds that keep the system of the build host out of the boot menu. An image and a Compose file that take the apps and the minimega of the other two branches |
| [`GhostofGoes/sceptre-phenix-apps`](https://github.com/GhostofGoes/sceptre-phenix-apps) | The fork's branch `ci-e2e-minimega`, which is upstream `main` with fixes | `qos`, `pcap`, and `tcpdump` undo exactly what they did, in `stop` and in `cleanup` ([§15.6](#156-scorch-pipelines)). The `mirror` app sets `df_default=false` on its ports and the capture flow in the capture VM ([§14](#14-blue-team-monitoring)) |
| [`GhostofGoes/minimega`](https://github.com/GhostofGoes/minimega) | Upstream `master` | Checks of what a guest sends to the command and control (`cc`) server and its tunnels, because a guest can be hostile. Fixes for cases in which the agent (`miniccc`) hung or did not connect again. A cc filter that belongs to the connection that set it, so two programs do not send commands to each other's VMs. An address to listen on for `cc tunnel`. Fixes for taps, bridges, captures, and file transfers |

- **How they move.** Nothing moves a branch by itself. A person rebases it on its base,
  and drops what the base has taken. `.github/BREW_BRANCH.md` in the phenix and the
  minimega fork has the steps. A rebase takes the old commits off the branch, so the
  range names images by digest and the apps by commit, and never the branch.
- **Where the pins are.** The phenix image is in `apps/Dockerfile`, and it contains
  phenix, the apps, and minimega's Python library. The minimega image is in
  `USER_GUIDE.md` (step 4) and `tests/integration/dry_run.sh`. The commit of the apps is
  in `prek.toml` and `tests/integration/ci_slice_docker.sh`. The dry run fails when the
  phenix image has another one ([§17](#17-testing-and-validation)).
- **What has run.** The dry run starts every variant on the phenix and the minimega of
  the forks, without a VM. The forks have their own unit tests. Their tests with VMs
  passed on the pinned commits of phenix and minimega (2026-12-25), but they use other
  experiments, and they have no IPsec tunnel between VyOS routers and did not run the
  cancel of a SCORCH run. No phenix host has run this range on them: the port forwards,
  the IPsec suite, the mirror, a canceled run, and `miniccc` have not been seen with a VM
  of the range.

The upstream changes still to make are listed in
[FUTURE_WORK.md](FUTURE_WORK.md#upstream).

**`cherrymountain` app metadata validation.** The app follows the pattern of
sceptre-phenix-apps:

- **Models.** One strict Pydantic `BaseModel` per metadata shape, each with an
  explicit `extra` setting (forbid for closed shapes, allow where the app passes
  keys through). A discriminated union on `metadata.type` selects the shape, for
  example for host metadata.
- **Field types.** `Annotated` types such as `Name`, `Token`, and `Hostname`
  carry their validators, so one definition checks every use.
- **Strictness.** Validation uses `model_validate` in strict mode.
- **Errors name where, not what.** A failure names the app, the host, and the
  field. It never echoes the value, because metadata can hold keys and
  passwords.
- **Unknown keys warn.** A key the model does not know produces a warning with
  a did-you-mean suggestion, not a failure, for shapes that allow extras.
- **Entry point.** `pyproject.toml` has a `[project.scripts]` entry,
  `phenix-app-cherrymountain`, as sceptre-phenix-apps does for each app.
- **README.** The app ships its own `README.md` next to its code, covering its
  metadata, stages, and tests, and so does the SCORCH component.

**Implementation notes for the app and `plantevent`.**

- **Built.** The OPC UA plugin config is built from the program's
  `debug_map.json` and checked against `PROGRAM_MD5`. Per-experiment secrets
  go in a mode-0600 `secrets.json`. The app imports plantgen and the FUXA
  project builder from the topology directory at runtime, so the code always
  matches the plant data next to it. It renders each PLC from its variant's
  program ZIP with `debug_map.json`, built by `plc/common/` and committed in
  `topology/phenix-injects/openplc/full/` and `lite/`. The BBMD config is static
  topology injects, not rendered by the app.
- **Tests.** Those of the app and of the SCORCH component run on the recorded
  `ci` and `full` experiments, with the keys in alphabetical order, as phenix hands
  them to an app. A test fails when a recorded experiment differs
  from what the committed topology, scenario, and workflow give
  (`build_fixtures.py` re-records them), one renders every host of the full
  variant in a single pre-start pass, and the chain tests run the real
  phenix-apps `ot-sim`, `helics`, `protonuke`, and `wireguard` apps around this
  one in scenario order, on every variant and over two starts.
  `tests/integration/phenix_image.sh` builds the Docker image and runs the configure
  and pre-start stages of the full experiment in it. It passed on the default base and
  on the fork's published image.
- **Not yet run.** Historian, Guacamole, Wazuh, the HMI kiosk, and ground
  truth render and pass their tests, and their images exist
  ([§15.7](#157-images)), but no VM has run them.
- **Per-experiment secrets.** Besides the service passwords, the app generates
  the vendor persona (`ridgeline.env`) and replaces the scenario's WireGuard
  keys ([§13](#13-vendor-remote-access)).
- **FUXA projects.** `topology/fuxa/build_project.py` builds the full and lite projects
  for scada-fuxa and bas-fuxa (every device type, the process graphics, a
  generated table per device, the PLC alarm bits and FUXA's own BACnet alarms).
  They import into a real FUXA 1.3.6 and show values from a stand-in plant
  ([docs/examples/capture](examples/capture/README.md)) and from the range's own PLC
  programs in Docker ([§12.2](#122-fuxa-two-instances)).
- **HELICS federate count.** The SoH check counts distinct peers on the broker
  port: one per host that runs a federate (a real HELICS 3.6.1 broker keeps
  one connection per core), 16 in full and lite. It cannot see one of the four
  federates of sim-process missing; the checks per federate and
  `simulation-running` do ([§15.4](#154-state-of-health)).
- **Follow-up.** Drop the static sim, OpenPLC, and FUXA topology injects once
  the app has run on a VM ([§19](#19-risks-and-open-questions);
  [FUTURE_WORK.md](FUTURE_WORK.md#the-first-run-on-a-phenix-host)).

ot-sim BACnet config, as the app renders it from plantgen's
`bacnet/<host>.json`:

```xml
<bacnet name="bacnet-server" mode="server">
  <endpoint>10.30.10.22/24:47808</endpoint>
  <device instance="3003" name="BAS-VENT-1"/>
  <object type="analog-input" instance="1" name="FAC.VENT.AT01.PV" units="partsPerMillion" tag="bas-vent.co2_1_ppm"/>
  <object type="binary-output" instance="1" name="FAC.VENT.FAN01.CMD" tag="bas-vent.purge_fan_1" commandable="true"/>
</bacnet>
```

The endpoint is the NIC's own address with its prefix, never `0.0.0.0`: a
BACpypes3 node listens for broadcasts only on its subnet's directed broadcast
address, which is where the BBMD re-sends a forwarded Who-Is. A test sends
such a Forwarded-NPDU to that address on loopback and gets the unicast I-Am.

## 17. Testing and validation

- **3D view (pytest in `viz/`, the `cm-viz-tests` hook, and the
  `cm-viz-browser-tests` hook in headless Chromium):** see [§15.10](#1510-white-cell-3d-view-cm-viz).
- **Model unit tests (pytest in `sim/`, the `cm-sim-tests` hook):**
  - Fermentation: attenuation timing and CO₂ mass balance, plus published
    curve shapes.
  - IBU: compared with the published Tinseth formula at sea level (a 20.73 IBU
    reference), and against the derating at altitude. Brewtarget itself was not
    run.
  - HX: outlet temperatures checked against hand ε-NTU calculations.
  - Carbonation: the Zahm-Nagel fit against Henry's law.
  - Power flow: voltages within ANSI C84.1 Range A (±5%).
  - PackML: legal state transitions only, against PackMLpy's table.

  The results, and the offline harness that runs all seven federates together
  without HELICS, are in [§9.6](#96-implementation-status-and-validation), with
  a 24 h run of the seven federates under HELICS without real-time pacing.
- **plantgen consistency (the `cm-plantgen-tests` hook):** no register gaps,
  all three address formats agree, every tag has an owner, every host, VLAN,
  and other name that plant.yaml refers to exists, every alarm is rationalized,
  has its deadband, and can clear, and `cm-sync-check` fails when the
  committed output, the scenario blocks, or a program ZIP is stale.
  `cm-fuxa-check` fails when a committed FUXA project is not what
  `build_project.py` builds.
- **Static network check.** `tools/netcheck` traces every conduit of
  [§10.3](#103-conduit-matrix-default-deny-stateful-logged) and every default drop through the static routes, NAT, IPsec, and the rendered
  rulesets: each conduit must be delivered, its reply must come back, and it
  must cross exactly the firewalls its row names, and every other host pair and
  service must be dropped or unrouted. It also checks the IP plan, the inventory
  totals, boot order, the SoH probes against the rules, and the generated app
  blocks. The prek hooks `cm-netcheck`, `cm-netcheck-tests`, and `cm-sync-check`
  (`sync.py --check`) run it in CI; `cm-netcheck-tests` also tests `sync.py`,
  the BBMD service, and the VyOS post-boot script. It models the rules phenix
  renders, not VyOS behavior. It does the same for each site of the fleet, with the
  rules between sites ([README](../tools/netcheck/README.md#a-site-of-the-fleet)).
- **WAN generator (the `cm-wangen-tests` hook).** `tools/wangen` holds the fleet's
  WAN to its model, compares the files of the `wan` variant with `wan.yaml`, and
  compares each router's configuration with the one that ran on VyOS in the
  [WAN spike](../spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers).
- **App tests (the `cm-app-tests` hook).** The `cherrymountain` app and
  the SCORCH component in `apps/`; [§16](#16-new-and-extended-software) says what they
  cover. The hook installs phenix-apps from the fork the range runs on, pinned
  by commit, because it is not on PyPI. It also runs `tests/integration`, which
  compares the ot-sim config that the Docker test writes with the one of the
  phenix `ot-sim` app. Where git and g++ exist, it also builds OpenPLC's S7 plugin at
  the commit that the image pins, with the image's patch, and speaks S7 to it: reads
  and writes of every type, alone and several in one request, single bits, and requests
  past the end of a block. (In a write of several items Snap7 itself refuses the one
  after a `REAL` or a `CHAR`, so that is left out.)
- **Batch engine tests (the `cm-fuxa-batch-tests` hook).** `topology/fuxa/tests` runs
  the engine script, as the builder put it into the project, under Node against
  a stub of FUXA's script API and a port of plc-brewhouse's handshake, one
  scenario a test (an unattended brew, a double-brew day, Hold, Restart, Abort, a
  phase timeout, outages in a phase, no fermenter at the start or at knockout, an inlet
  that stays shut, a plc-cellar or a plc-brewhouse that restarts in a knockout, refused
  starts, an entry permit or another client around a Start, a lost link, PLC and FUXA
  restarts, a request while FUXA is down, a failing script). Where strucpp and
  g++ exist, `test_plc_port.py` holds that port to the compiled program scan by
  scan. The same hook runs the builder's tests of
  the views (the process graphics), their tags, alarms, and brand. Run once by
  hand: the engine, its view, the provisioning script, and the operator sign-in
  in a real FUXA server
  ([topology/fuxa/README.md](../topology/fuxa/README.md#checked-against-fuxa-source)).
- **ot-sim module tests (the `cm-bacnet-tests` hook).** `tests/otsim` runs ot-sim's
  I/O module, with the patch of the image, beside two federates and a real HELICS
  broker: a stop, a stop while it waits for the others, a kill and a new start, a
  start without a broker, an error in a step, a value that nobody publishes, and a kill
  under `cm-federation`, which brings it back. `tests/bacnet` runs the ot-sim BACnet module against a real
  BACpypes3 client and real ZeroMQ sockets on loopback: values that follow the message bus, commands at several
  priorities and relinquishing, every refused write, stale values, COV
  subscriptions, Who-Is, and a Who-Is forwarded by a BBMD. The app's
  `test_bacnet.py` checks that the module loads every `bacnet` element the app
  renders. Run once by hand: the whole loop with a HELICS broker, the building
  federate, and ot-sim's own I/O module
  ([topology/phenix-injects/otsim/README.md](../topology/phenix-injects/otsim/README.md)).
- **Brand tests (the `cm-brand-tests` hook).** `tests/brand` runs the brand
  scripts of the screens that cannot be booted here against stand-ins, and
  checks what the topologies inject ([§15.11](#1511-brand)).
- **PLC programs in the loop (in `cm-sim-tests`).** `plcloop.py` runs a PLC
  engine in the offline federation from plantgen's tag table. plc-power runs
  as a Python model always, over a simulated week. Where Node, strucpp, and
  g++ exist (as in CI), the compiled programs run:
  plc-power against its model, plc-brewhouse with the FUXA batch engine
  and plc-cellar through a double-brew day, plc-cellar's fermentation profile in
  control of the cellar federate, plc-cellar's interlocks with plc-utilities' CIP
  sequence and the cellar crew, plc-packaging's shift start, and plc-utilities' CIP
  sequence, in control of the utilities federate and with inputs set by hand.
  plc-brewhouse and plc-packaging also run as Python ports of their phases.
  With the same tools, each committed program ZIP is compared with a fresh build.
- **SOC tests (the `cm-soc-tests` hook).** The Wazuh decoders and rules against
  sample lines, the Suricata rules and the Zeek script against the topology's
  addresses, and against synthetic traffic in Suricata and in Malcolm's Zeek
  image where they are installed (as in CI), the vendor-path scripts, the container
  stack of dmz-jump as its detections need it, the validators of the SCORCH runs,
  `cm-load-images`, `cm-openplc-provision` against a stand-in of the runtime's web
  API, `cm-openplc-watch`, and the time
  and name servers of ot-svc and inet-traffic. One
  test checks that every `cm-*` script a SoH test or SCORCH step of the full
  scenario runs on a VM is injected there by the topology or rendered by the
  app.
- **What CI runs.** The CI workflow runs every hook on every file, in the dev
  container: the Lint job the checks, and the Test job the pytest suites
  (`cm-plantgen-tests`, `cm-sim-tests`, `cm-viz-tests`, `cm-app-tests`,
  `cm-fuxa-batch-tests`, `cm-soc-tests`, `cm-bacnet-tests`, `cm-brand-tests`,
  `cm-netcheck-tests`, `cm-wangen-tests`, `cm-arm64-tests`, and `cm-ci-tests`). The Browser job runs
  `cm-viz-browser-tests` in the same container, which has Playwright and Chromium at
  pinned versions: a developer gets the same browser with one command, and a run
  downloads nothing. It is a job of its own because Chromium draws WebGL on the CPU, and
  beside the suites that compile programs it would wait for them. A skipped test fails
  in both (`tools/ci/no_skips.py`), so a tool that is missing in the container shows.
  The Dry run workflow starts `ci`, `lite`, and `full` with
  `phenix experiment start --dry-run` on the phenix image of the fork
  (`tests/integration/dry_run.sh`): phenix checks and stores every config, and every
  app runs its stages, but no VM starts. The script also reads the NTP servers and the
  IPsec suite in the router configurations that phenix rendered, and it fails when the
  phenix-apps of the image are not the pinned commit. It runs when the topology, an app,
  or the pin of phenix-apps changes. The script also starts the sites of the fleet and
  `wan`, by name and with an image that has their phenix
  ([PLANS.md §8](multisite/PLANS.md#8-stages)). The Spikes workflow runs the VM spikes on
  GitHub-hosted runners with KVM, on a push to `main` that changes `spikes/`, or by
  hand; the spike of the fleet's WAN on VyOS runs only by hand, by name
  ([spikes/README.md](../spikes/README.md)). The Images workflow builds the VM
  images on the same runners and publishes them to GHCR, on a push to `main`
  that changes an image config, one time each month, or by hand; a pull request
  that changes a config builds it and publishes nothing. `tools/ci/select_images.py`
  selects the images of a run (the `cm-ci-tests` hook tests it). The phenix image
  workflow builds `apps/Dockerfile` and runs the app in the image, on a change of
  `apps/`. Two checks do not run in CI and are run by hand: the Docker tests in
  `tests/integration/` (`ci_slice_docker.sh` and `plc_zips.py`: minutes and a Docker
  daemon).
- **Repository checks:** `prek run --all-files` locally and in the CI
  workflow ([§2](#2-goals-and-non-goals) has the requirements). The hooks:
  - codespell, yamllint, shellcheck (warning level repository-wide, style level
    for this directory), zizmor on the GitHub workflows, conventional commit
    messages, and hygiene checks.
  - `ruff check` on the packages whose `pyproject.toml` configures it (`apps/`,
    `sim/`, `viz/`, `tools/netcheck`, and plantgen).
  - `ty check` on all Python but the spikes: the packages, the injected scripts, the
    tools, and the tests. The hook installs the packages that the code imports, in the
    versions of the test hooks, so a run needs no network.
  - `check-jsonschema` against the sceptre-phenix schemas, one hook per kind
    (Topology, Scenario, Workflow, Image, and a catch-all), plus the
    `require-pattern` guard on `apiVersion`.
  - A second yamllint run with the block-style rule on phenix YAML and the
    plantgen output.
  - `systemd-analyze verify` and `systemd-analyze security --threshold` on every
    unit and on the units that image scripts write. The default limit is an
    exposure score of 3.0, with looser per-unit limits for FUXA (3.5) and
    ot-sim (4.5), and units that mirror an upstream file are verified only.
  - shellcheck on the shell embedded in `images/*.yml`.
  - hadolint, dclint, and `desktop-file-validate`, which run when such files
    exist.
  - `cm-mermaid`: `mermaid.parse()` on each diagram in the Markdown files. It checks
    the syntax and does not draw the diagram.

  `spikes/` and `tests/` are exempt from the stricter hooks.
- **Integration test (ci slice, Docker, no KVM).**
  `tests/integration/ci_slice_docker.sh` runs ot-sim with the real cellar
  federate, OpenPLC v4.3.2 on the committed ZIP, and FUXA with the generated
  project. It checks that values flow ot-sim → PLC → FUXA, that setpoints
  written through FUXA and Modbus land in the right `%MW` words and move the
  valves, that the alarm bits read correctly, and that the spunding outputs
  reach ot-sim. It also uploads two deliberately different `modbus_slave.json`
  files to pin down the clamp and segment rules in
  [§12.5](#125-addressing-conventions-high-off-by-one-risk).
- **PLC programs (full variant, Docker, no KVM).**
  `tests/integration/plc_zips.py` loads each of the five full ZIPs in OpenPLC
  v4.3.2 and checks that it runs and what memory it took. For plc-power it adds
  stand-in field devices and checks that a stop writes 0 to every output, that
  the month's peak outlives a stop and a start, and that the program starts by
  itself after a restart of the container. It pauses plc-utilities for 3 s and
  checks that `cm-openplc-watch` starts the program again. For plc-packaging it builds
  the S7 plugin with the image's patch and checks that a command, a mode, and a speed
  written over S7, as FUXA writes them, reach the filler.
- **Runtime acceptance:** SoH passes on the full and lite variants. The first
  VM run must check that VyOS accepts the rulesets, the `cm-vyos-config.sh`
  post-boot script, `cm-bbmd` under systemd, and every SoH probe
  ([FUTURE_WORK.md](FUTURE_WORK.md#the-first-run-on-a-phenix-host) has the whole list).
  - Every TCP conduit in §10.3, and the BACnet UDP flows, are tested by
    `testCustomReachability`. BBMD discovery has no runtime check yet: the live
    FUXA BACnet tag that would show it is not built
    ([§15.4](#154-state-of-health)).
  - Negative tests (blocked paths stay blocked) use `cc` checks. Flows that send
    no reply (syslog, IKE/ESP) are checked by `netcheck` only, statically.
- **e2e CI** (proposed: the phenix fork's tests with VMs, `src/go/e2e` and
  `.github/e2e/shards.json`): an entry for the `ci` slice. Its checks:
  - ot-sim CPU module running
  - OpenPLC status running
  - FUXA project has the cellar device
  - HELICS federation complete
  - FUXA returns a changing value for `CEL.FV101.TT01.PV` through its REST
    tag API

## 18. Implementation roadmap

The phases, with what each covers and when it is done. What is built and what
is left in each phase is in [Status](#status), at the top of this document.

| Phase | Scope | Exit criteria |
|---|---|---|
| 0: Spikes | The feasibility spikes: see the results below | Each spike has a written go/no-go decision |
| 1: Network | Core topology, VyOS conduits and static routes, ot-svc, SoH reachability | All §10.3 conduits pass; blocked paths fail |
| 2: Simulation | HELICS federation, all ot-sim devices, ground truth | Federates in sync for 24 h; ground truth in OpenSearch |
| 3: Control | PLC programs, FUXA projects, HMIs, historian | Full brew-day batch runs unattended; alarms rationalized |
| 4: Power + BAS | OpenDSS, tariff logic, BESS/ATS, BACnet devices | Outage and CO₂ scenarios behave as in §6.6 |
| 5: SOC + remote access | Malcolm, Wazuh, WireGuard, Guacamole | Baseline detections fire on the vendor-maintenance run |
| 6: Polish | SCORCH runs, Builder package, README, e2e CI, upstream PRs, the white-cell 3D view | Fresh `phenix workflow apply` → green SoH, with no manual steps |

**Phase 0 spike results.** The kits and their evidence are in
[spikes/README.md](../spikes/README.md). "Round 2" is the second spike round,
which closed the gaps the first left (real FUXA through the BBMDs, the Malcolm
upload pipeline, a CLI-started autotunnel, and ot-sim's own Modbus RTU). The
TheHive case-management spike, a no, is in
[FUTURE_WORK.md](FUTURE_WORK.md#soc-case-management-with-dfir-iris).

| Spike | Decision | What changed in this design | Still untested |
|---|---|---|---|
| OpenPLC v4 | Go (v4). Docker only | ZIP contents, headless build, plugin configs, memory ([§12.1](#121-openplc-v4-runtime-v3-fallback)); the v4 Modbus map ([§12.5](#125-addressing-conventions-high-off-by-one-risk)) | VM reboot, and VM RAM (in Docker the full programs peak at 360 MiB) |
| FUXA | Go, with changes | Drivers are separate npm packages installed at image build, project replace semantics, secure flow ([§12.2](#122-fuxa-two-instances)) | A 10-minute soak |
| ot-sim on noble | Go: noble for every node, DNP3 included | Build recipe pins ([§12.3](#123-ot-sim-field-devices)); focal fallback retired | ot-sim under systemd, a VM image |
| BACnet | Go: the module scope holds | FUXA connect needs a Who-Is ([§8.1](#81-spaces-equipment-and-bacnet-devices)) | The ot-sim BACnet module on a VM (it is tested offline, COV included, [§16](#16-new-and-extended-software)) |
| BBMD | Go, with more ACL rules than assumed. Round 2: a real FUXA 1.3.5 reads device 3003 through the BBMDs behind the stateful ACL, on VyOS and on a Linux router | BBMD nodes and rules ([§10.3](#103-conduit-matrix-default-deny-stateful-logged), [§10.4](#104-protocol-map), [§11](#11-node-inventory-and-resources)); rule 3 is optional; the `broadcastAddress` alternative ([§8.1](#81-spaces-equipment-and-bacnet-devices)) | BBMD on `ot-svc` itself under systemd, foreign-device registration, FUXA on the BAS side |
| Malcolm | Go. Capture works with two fixes. Round 2: a pcap in `pcap/upload` reaches OpenSearch as Zeek logs and Suricata alerts in 142 s with four setup steps | Capture requirements and the upload setup ([§14](#14-blue-team-monitoring)), sizing with both profiles ([§11](#11-node-inventory-and-resources)) | A real `cm-malcolm` VM with live capture, NetBox, Strelka |
| IPsec + DNP3 through VyOS | Go, using phenix as is. The build is VyOS rolling | Image and conduit notes ([§10.3](#103-conduit-matrix-default-deny-stateful-logged), [§15.7](#157-images)) | ot-sim DNP3 across the tunnel (a link-status stub was used), and the SHA-256 suite of the range's phenix |
| Autotunnel | Go, with the fork's loop of November 2026. The range's phenix has a newer one ([§15.3](#153-topology-modules-and-variants)). Host ports are random. Round 2: with that loop, a CLI-started experiment gets its tunnels, which survive a `phenix ui` restart | Annotations, port lookup with `cc tunnel list` ([§15.3](#153-topology-modules-and-variants), [§15.6](#156-scorch-pipelines)) | `vm restart` through the UI, and the newer loop |
| Serial (stretch) | Go. Round 2: ot-sim's own Modbus RTU runs over the current serial app (0 errors in about 680 polls). PR #130's app works until a VM is redeployed | `serial` app row ([§15.2](#152-apps)), ot-sim serial note ([§12.3](#123-ot-sim-field-devices)) | PR #130 after a reconnect fix; the missing C2 client after a redeploy |
| 3D view (viz3d) | Go, locally: three.js renders with no GPU (SwiftShader, llvmpipe) when Chromium opts in, and the federates drive it through a WebSocket bridge. Built as `cm-viz` | The snapshot endpoint, the PSV model, vessel truth outputs, real KPIs, `cm-viz` and its autotunnel ([§9.5](#95-scenario-events-and-ground-truth), [§15.10](#1510-white-cell-3d-view-cm-viz)) | The phenix run: a real cc tunnel, frame age, and federation timing with the new subscriptions |

What the spikes left untested is carried, with everything else the first VM
run has to show, in
[FUTURE_WORK.md](FUTURE_WORK.md#the-first-run-on-a-phenix-host).

**Running the spike kits.** The netns BBMD runner needs the `conntrack` tool: it
flushes connection tracking between stages, and a missing binary must not pass
silently.

### Future work

All future work is documented in [FUTURE_WORK.md](FUTURE_WORK.md), and only
there: what the first run on a phenix host has to show, the open work by
subject (control and safety, operator tools, simulation, network, exercise
support, the 3D view, upstream changes, the fleet), what has been evaluated and not
scheduled, and what was decided against. Where this document says that
something is not built, not verified, or open, it links to the item there.

## 18A. Regulatory and standards context

This section maps the regulations, codes, and standards that would apply to
CherryMountain if it were real onto the parts of the range they touch, and
says for each what the range does with it. Sources were
read on 2026-11-09, and more of them on 2026-12-25; the ones listed in
[§21.3](#213-standards-regulations-and-safety-guidance)
and [§21.4](#214-brewery-automation-case-studies-and-practice) are the ones
actually read, and a row says so where the standard itself could not be
reached (ASHRAE 15 and 90.1, CGA G-6.1, the scope of ASME Section VIII, NFPA 110
and 855). Where a rule depends on the city or county, the representative
jurisdiction of [§3.1](#31-site-and-capacity) is the City and County of
Denver, with the sewer in a Metro Water Recovery member system.

**Legend.** *Modeled*: the control, interlock, or physics is in the range.
*Recorded*: the range produces the record the rule asks for (ground truth or
the historian). *Documented*: described here only; a real brewery would need
it and the notional range leaves it out on purpose. *N/A*: the rule does not
reach a plant like this, and the row says why.

### 18A.1 Alcohol: TTB and Colorado

| Rule | What it requires of a brewery like this | Range |
|---|---|---|
| 26 U.S.C. 5051(a)(2); 27 CFR 25.152 | Federal excise at $3.50/bbl on the first 60,000 bbl for a brewer producing not more than 2,000,000 bbl a year (no end date since Pub. L. 116-260); the general rate is $18/bbl. The brewer's notice, bond, and bonded premises of Part 25 come with it | Documented. The tax estimate is in [§5.3](#53-best-practices-encoded) |
| 27 CFR 25.292, 25.293 | Daily records of materials, beer produced, bottled, racked, removed taxpaid and tax-free, returned, lost, destroyed, and tests of measuring devices, with daily summaries | Recorded in part: the packaging federate's bottle, case, and keg counts and the batch counts; FUXA's batch records are the record today, and its daily production report once it is built ([§12.2](#122-fuxa-two-instances)). Materials, losses, and returns are not modeled |
| 27 CFR 25.297 | Brewer's Report of Operations, quarterly for a brewer owing not more than $50,000 a year | Documented |
| 27 CFR 25.300 | Records kept at the brewery, available in business hours, for not less than three years (TTB may add three); data-processing copies elsewhere must be retrievable within five business days | Recorded: the historian's `records` bucket keeps a daily copy of the packaging counts, rejects, BBT levels, and fermenter extract for three years, while the raw buckets keep 30 days ([§12.4](#124-historian-and-engineering-workstation)) |
| 27 CFR 25.142, 25.156, 25.157, 25.158 | Bottle marks (brewer, net contents, nature, place); net contents exact except for good-commercial-practice filling variation, and the quarterly barrel equivalent within 0.5 %; a keg more than 2 % over its rating taxed on the actual quantity; bottled beer computed from the case table (24 × 12 fl oz = 0.07258 bbl) to five decimals | Modeled and Recorded: the fill-level model, the quarterly variance, and the TTB barrel figures ([§9.6](#96-implementation-status-and-validation)) |
| 27 CFR 7.21, 7.22 | A COLA before bottling or removal, unless the beer will not be shipped in interstate or foreign commerce (7.21(c)); label changes within TTB's allowances need no new COLA | Documented. A 2,500 bbl brewery selling through Colorado wholesalers may be intrastate-only |
| 27 CFR 7.65, 7.70; 27 CFR 16.21 | Alcohol content, if stated, within 0.3 percentage points of the label; net contents in U.S. units (metric optional, same field of vision); the Government Warning | Recorded in part: the cellar's ground truth carries each tank's ABV, worked out from its gravity readings, against the recipe's 7.1 % ([§9.6](#96-implementation-status-and-validation)) |
| TTB Ruling 2020-2 | A barley beer treated to remove gluten may say so only with a qualifying statement beside the claim (fermented from grains containing gluten; the gluten content cannot be verified), and may not say "gluten-free" | N/A: the flagship is a barley IPA with no such claim |
| C.R.S. 44-3-402 | The state manufacturer's (brewery) license: brewing, and sales to wholesalers; a brewer that wants to sell to retailers or consumers directly must hold a wholesaler's license (44-3-402(1)(b)). The sales-room privileges in 44-3-402(2) and (7) are for wineries and spirits manufacturers | Documented |
| C.R.S. 44-3-407(1)(b), 44-3-103(49) | A wholesaler's beer license may operate one sales room that sells and serves for on-premises consumption and sells sealed containers to go; the application is copied to the local licensing authority, which has 45 days to object on traffic, noise, or neighborhood grounds. This is how the taproom of a production brewery is licensed | Documented: CherryMountain is a manufacturer plus wholesaler's beer licensee with the taproom as its sales room. (The alternative, a brew pub license under 44-3-417, needs 15 % of on-premises income from food and caps wholesale sales to retailers at 300,000 gal/yr) |
| C.R.S. 44-3-503 | State excise of 8.0 cents per gallon on malt liquor, paid by the manufacturer by the 20th of the following month on a monthly return, with three-year records | Documented |

### 18A.2 Food safety: FDA and Colorado

| Rule | What it requires | Range |
|---|---|---|
| 21 CFR 1.225–1.230 | A brewery manufactures food and must register as a food facility before operating and renew between October 1 and December 31 of each even-numbered year. It is not a "retail food establishment" (1.227) when most sales are to wholesalers; the taproom, which sells directly to consumers, would be | Documented |
| 21 CFR 117.5(i) | Subparts C (hazard analysis and preventive controls) and G (supply chain) do not apply to the alcoholic beverages at a TTB-regulated facility, nor to prepackaged non-alcohol food under 5 % of sales; subpart B current good manufacturing practice still applies | Documented. CIP is the sanitation control a CGMP program would audit, and its runs are Recorded ([§9.6](#96-implementation-status-and-validation)) |
| 21 CFR Part 1 Subpart J (1.327, 1.337, 1.360) | One-up, one-down traceability records; no exclusion for alcoholic beverages; retention two years for food with a shelf life over six months, one year for 60 days to six months, six months under 60 days | Documented. Lot codes on cases and kegs would come from the date coder and the batch ID ([§6.3](#63-areas-equipment-and-control-strategies)) |
| 6 CCR 1010-2 (Colorado Retail Food Establishment Rules) | Incorporates the 2022 FDA Food Code (as of 2023-01-18), effective 2024-03-16, for establishments that store, prepare, or package food for consumers; enforced by the local public health agency | Documented for the taproom. The cold room's 36 °F setpoint and door-open minutes are Modeled on the BAS ([§8.1](#81-spaces-equipment-and-bacnet-devices)) |

### 18A.3 Life safety, fire, and equipment

| Rule | What it requires | Range |
|---|---|---|
| 29 CFR 1910.1000 Table Z-1; NIOSH | CO₂ PEL 5,000 ppm TWA (no OSHA STEL); NIOSH REL 5,000 ppm TWA and 30,000 ppm STEL; IDLH 40,000 ppm | Modeled: the alarm tiers ([§5.3](#53-best-practices-encoded), [§6.7](#67-cellar-co2-life-safety-interlock)) |
| 2021 IFC §5307.3 (Colorado DFPC adopts the 2021 IFC unamended) | For an insulated liquid CO₂ beverage system over 100 lb indoors: ventilation or gas detection with sensors within 12 in of the floor, a supervisory alarm at 5,000 ppm and a local alarm at 30,000 ppm | Modeled in the cellar: four low-mounted sensors, purge fans at 5,000 ppm, alarms at 15,000 and 30,000 ppm |
| 2025 Denver Fire Code §5307.3 (Denver's amendments to the 2024 IFC), and before it the Fire Department's policy *IFC 5307* (effective 2020-06-15), whose rules the code now has in its own text | Alarm set points of **5,000 ppm TWA (self-resetting), 15,000 ppm (latching), 30,000 ppm (latching)**; detectors at every point of use and supply tank area, no more than 12 in above the floor (12–24 in in the policy); exhaust within 12 in of the floor at 1 cfm/ft², negative pressure, held under 5,000 ppm; at 30,000 ppm, strobes and horns, **an automatic system shutoff valve that fails closed on loss of power or detection**, evacuation, and an annunciator and graphic map outside the hazard area; signage; construction permits over 100 lb, a separate compressed-gas permit at 686 lb of CO₂ (1,100 lb liquid), an engineered foundation and permit for bulk tanks over 2,000 lb; annual operational permit and inspection; relief valves piped outdoors; hydrostatic test dates on tanks | Modeled: the three tiers, the sensor height, the carbonation inhibit at 15,000 ppm, the **automatic fail-closed supply shutoff** at 30,000 ppm (a hardwired relay in series with the bulk valve's solenoid, latched in plc-utilities until an operator reset; the valve also closes, without a latch, while its supply EP-1 is dead, and the detection has a battery), **detection at the bulk tank and vaporizer, the filler, and the cold room and draft system** with the same tiers, the area exhaust, and the horns and strobes ([§6.7](#67-cellar-co2-life-safety-interlock)). Documented: the annunciator with its graphic map and the fire-alarm tie-in (the range has no fire alarm system), latching of tiers 2 and 3 at the detection panel itself (the BAS tiers self-clear with a 10 % deadband; the latch is at the shutoff and in FUXA's acknowledged alarms), signage, and permits |
| 29 CFR 1910.146 | Fermenters, bright tanks, the mash tun, and the kettle are permit-required confined spaces when CO₂ or oxygen deficiency can be present: a written program, an entry permit signed by the entry supervisor, an attendant, atmospheric testing in the order oxygen, flammables, toxics, rescue arrangements, and canceled permits kept one year | Modeled in part: a per-vessel entry permit bit on plc-cellar and plc-brewhouse locks out the vessel's CO₂, glycol, steam, wort inlet, hops, outlet, transfer pump, and CIP, and a Critical alarm latches when a locked output is written ([§6.8](#68-confined-space-entry-lockout)). The written program, permit, attendant, testing, and rescue are Documented. The CO₂ readings an attendant would log are Recorded |
| 29 CFR 1910.147 | Lockout/tagout procedures for servicing, training, and an annual inspection of each procedure, certified | Documented. PackML's Maintenance mode is the nearest control-system feature ([§6.3](#63-areas-equipment-and-control-strategies)) |
| 29 CFR 1910.212; 1910.28 | Point-of-operation and nip-point guarding on the mill, conveyors, filler, and labeler; fall protection at 4 ft on the fermenter platforms and stair landings | Documented; packaging jam photo-eyes are Modeled |
| 29 CFR 1910.1200 | Hazard communication: a written program, GHS labels, SDSs available each shift, training; the 2024 update (GHS Revision 7) with employer compliance dates of 2026-11-20 for substances and 2028-05-19 for mixtures | Documented (caustic, acid, PAA, glycol, CO₂) |
| 29 CFR 1910.119 Appendix A; 40 CFR 68.130 | PSM and RMP list ammonia (10,000 lb), chlorine, peracetic acid above 60 % (PSM 1,000 lb; RMP 10,000 lb), nitric acid; CO₂, sodium hydroxide, phosphoric acid, and propylene glycol are not listed | N/A: no ammonia (glycol chiller), CIP chemicals below listing concentrations or quantities. Colorado has no state OSHA plan, so federal OSHA applies |
| 40 CFR 370.10; 40 CFR 355 Appendix A | EPCRA Tier II at 10,000 lb for a hazardous chemical, or 500 lb (or the TPQ if lower) for an extremely hazardous substance: peracetic acid TPQ 500 lb, nitric acid 1,000 lb, sulfuric acid 1,000 lb; CO₂ and NaOH are not EHS | Documented. The 6,000 lb bulk CO₂ tank is under 10,000 lb; a PAA inventory over 500 lb or a caustic inventory over 10,000 lb would trigger reporting. The caustic tank of a small CIP skid is 40 gal (Brewmation, for 10 to 20 bbl tanks; the fermenters here hold 30 bbl) or 75 gal (DME), which at 2 % holds 7 to 13 lb of NaOH, so only a store of concentrate could reach the threshold |
| 7 CCR 1101-5 (Colorado Boiler and Pressure Vessel Regulations) | Boilers and pressure vessels within the scope of ASME Sections I, IV, and VIII; an electric boiler is a boiler; steam over 15 psig is a Section I power boiler (annual internal and external inspection), steam at or under 15 psi a Section IV heating boiler (certificate inspection every two years); pressure vessels as ASME VIII scopes them | Modeled: the 200 kW electric boiler is specified as an ASME Section IV low-pressure steam boiler, 15 psig MAWP with the safety valve set at 15 psig (`UTL.STM`), and operates at 12 psig so it does not ride its safety valve; the valve caps the header in the simulation and its lifts are counted, and the low-water cutoff is Modeled. The certificate inspection is Documented. Section VIII covers brewery tanks rated above 15 psi, says the Brewers Association's FAQ, and a tank that is not ASME-rated needs a relief valve set at no more than 15 psi. The unitanks and bright tanks, at 15 psig MAWP with a valve set at 15 psig, are on that limit, so they need no stamp by it. The paragraph itself, U-1(c)(2), was not read |
| ASHRAE 15 (read through ACHR News and the 2021 International Mechanical Code, chapter 11, as Colorado has it) and EPA 40 CFR 84 Subpart C | A machinery room, with a refrigerant detector that alarms at the occupational exposure limit for an A1 refrigerant, when the charge per circuit exceeds the refrigerant concentration limit for the room (IMC 1104.2; 26 lb of R-410A per 1,000 ft³, Table 1103.1); from 2026-01-01, leak-rate calculation at every top-off of an appliance holding 15 lb or more of HFC, and repair within 30 days above 30 % a year for industrial process refrigeration. An appliance of 15 lb to under 500 lb that went above that rate is then inspected once a year after the repair is verified, until it has stayed below the rate for a year (84.106(g)) | Modeled and Recorded: the chiller holds 45 lb of R-410A (an HFC appliance over 15 lb), its detector `UTL.CHL.AT01.PV` alarms High at the 1,000 ppm exposure limit, a large loss trips the OEM controller on low suction, and each recharge writes a ground-truth charge record with the leak rate by the annualizing method against the 30 %/yr trigger (`refrigerant-leak` event). The machinery-room requirements and the inspections after a leak are Documented: 45 lb needs a machinery room, or a place outdoors, only where the space that holds it is smaller than about 1,700 ft³ |
| EPA 40 CFR 84 Subpart B, 84.54(c)(5)(i) | From 2026-01-01, no new chiller for industrial process refrigeration may be installed with a refrigerant of GWP 700 or more, when its fluid leaves above −30 °C | Documented. R-410A has a GWP of 2,088, so the range's chiller is one that was installed before 2026. A replacement would need a refrigerant under 700, today mostly mildly flammable (A2L), for which the detector's purpose and set point would change |
| 2021 IFC §1207, NFPA 855 (2023 edition per the ACP explainer; 2026 edition per UL), and UL 9540/9540A | ESS listed to UL 9540 (IFC 1207.3.1), UL 9540A fire-propagation test data, hazard mitigation analysis, emergency response plan, explosion control (NFPA 68 or 69), commissioning and decommissioning plans; the 2026 edition adds installation-level large-scale fire testing | Modeled: the BMS hottest-cell temperature and an enclosure off-gas detector on `bess-pcs`, with the PCS tripping at 140 °F or on off-gas (`bess-thermal` event). Listing, test data, the hazard mitigation analysis, explosion control, and the plans are Documented ([§7.2](#72-loads-notional-checked-against-54)) |
| NFPA 55 Chapter 13 (read as NFPA 1, 2024 edition, §63.11, which extracts it) and CGA G-6.1 (not read) | CO₂ systems for beverages. NFPA 55: exhaust of 1 ft³/min per ft² within 12 in of the floor and at negative pressure, or an alarm system with a low alarm at no more than 5,000 ppm and a high one at no more than 30,000 ppm; relief devices piped outdoors. Denver's code adopts the chapter. CGA G-6.1 covers insulated systems whose container holds more than 1,000 lb, as the 6,000 lb tank does; its companion G-6.5 stops at 1,000 lb | Modeled, as in the Denver row; the piping rules are Documented |

### 18A.4 Environment

| Rule | What it requires | Range |
|---|---|---|
| 40 CFR 403.5 | No discharge with pH under 5.0 (unless the works is designed for it), no heat that takes the plant above 40 °C, no oxygen-demanding slug that causes interference; local limits where the POTW has a pretreatment program | Modeled: the discharge permissive at pH 6.0–9.0 |
| Metro Water Recovery Rules and Regulations (2026): §2 item 85, §6.13, §6.14, §6.16, §6.18 | Significant industrial user at 25,000 gal/day of process wastewater, 5 % of plant capacity, or by designation; prohibited discharges as above plus a slug limit of five times the 24-hour average for 15 minutes; sector control programs; local limits; a Wastewater Discharge Information Form from every non-domestic user | Recorded: the daily discharge record and hourly pH samples a permit's self-monitoring asks for ([§9.6](#96-implementation-status-and-validation)). The WDIF, permit, surcharges (BOD and TSS), and slug control plan are Documented |
| Colorado industrial stormwater general permit COR900000 (effective 2024-07-01, to 2029-06-30) | Coverage, or a no-exposure certification (5 CCR 1002-61.3(2)(h)), for industrial activity exposed to stormwater (grain silo, CO₂ tank, loading dock). A brewery (SIC 2082) is in Sector U: quarterly inspections of the loading, storage, and waste areas, pest control in the training, and no discharge of boiler blowdown | Documented |
| 5 CCR 1001-5 Regulation 3, Part A §II (APEN) | An APEN for any point with uncontrolled actual emissions of 2 tons/yr of a criteria pollutant (1 ton/yr for the nonattainment pollutant in a nonattainment area; 250 lb/yr of a non-criteria pollutant), renewed every five years; CO₂ is not a reportable pollutant (II.D.1.oo); the small gas-fired equipment exemption excludes internal combustion engines (II.D.1.k) | Documented. The electric boiler has no combustion emissions; fermentation CO₂ is exempt. Neither other source reaches the threshold. By EPA's factors for a large brewery (AP-42 §9.12.1, rated E), 2,500 bbl a year, all bottled, gives about 50 lb of VOC, most of it at the filler. The 100 kW diesel gives about 420 lb of NOx in its 100 test hours (AP-42 §3.3, 0.031 lb per hp-hour) and would need some 480 hours to reach 1 ton. Part B exempts an emergency generator from the permit too, up to 250 hours a year (II.D.1.c) |
| 40 CFR 60 Subpart IIII (60.4211(f)) | An emergency stationary engine: unlimited emergency hours, at most 100 hours a year of maintenance checks and readiness testing, of which at most 50 may be non-emergency use, and none of those for peak shaving | Recorded: the genset's calendar-year test hours against the 100 h cap ([§7.3](#73-power-control-plc-power)). The BESS, not the genset, does the peak shaving |
| Water supply (5 CCR 1002-11, §11.3) | Municipal supply is a choice of this design ([§3.1](#31-site-and-capacity)). A well would need a permit of the Division of Water Resources (not read), and it would make the brewery a public water system: one that has 15 service connections or serves 25 people a day for 60 days a year, which a taproom does | N/A by that choice |

### 18A.5 Electrical, DER, and energy

| Rule | What it requires | Range |
|---|---|---|
| NFPA 70 (2023 edition as read; Colorado has been on the 2026 NEC since 2026-08-01) Articles 700, 701, 702, 705.12 | Emergency wiring independent of other wiring; standby classifications; interconnected-source busbar limits | Documented ([§7.2](#72-loads-notional-checked-against-54)) |
| NFPA 110 (8.4.1 and 8.4.2 read in NFPA's own report on the 2022 edition's first revisions; the rest through the Minnesota Department of Health summary of the 2010 edition); 2021 IFC §1203.4 and §1203.5, which require it | Weekly inspection; monthly exercise of a diesel set for at least 30 minutes at not less than 30 % of nameplate kW or the manufacturer's exhaust temperature; an annual supplemental load test (50 % for 30 minutes, then 75 % for 60 minutes) when the monthly load falls short; monthly transfer-switch operation; written records of inspections, tests, exercising, and repairs (8.3.4) | Modeled and Recorded: the exercise under load and the run log ([§7.3](#73-power-control-plc-power)) |
| IEEE 1547-2018, IEEE 1547.1-2020, UL 1741 SB (September 2021) | Cease to energize within 2 s of an island; enter-service delay; ride-through; a communications interface; certification to SB where the jurisdiction requires it | Modeled ([§7.3](#73-power-control-plc-power), [§7.5](#75-utility-der-link)) |
| 4 CCR 723-3 Rules 3853, 3855, 3857 | Level 1 for inverter systems up to 25 kW AC; Level 2 fast track above that, up to 2 MW on a 5–15 kV line (3 MW near a substation); certification to IEEE 1547-2018 and UL 1741 (UL 1741 SA was the transitional listing); commissioning tests per IEEE 1547.1 | Documented: 100 kW of PV and 100 kW of BESS go through Level 2 |
| 4 CCR 723-3 Rule 3664 | Net metering for an investor-owned utility's customer up to 120 % of average annual consumption and the service entrance capacity; monthly 1:1 credit carryover; annual true-up at the utility's average hourly incremental cost. The statute behind it allows retail distributed generation up to 200 % of the expected annual consumption (C.R.S. 40-2-124(1)(a)(VIII)); the rule has 200 % only for the shares of a multi-unit property (3664(i)) | Modeled in part: the meter counts export as zero revenue ([§9.3](#93-models)); the 100 kWac array is well under the stricter 120 % of a 340 MWh/yr load. The model has no cap of its own |
| NFPA 855, UL 9540 | See [§18A.3](#18a3-life-safety-fire-and-equipment) | Documented |
| NERC CIP | Applies to Bulk Electric System facilities: transmission at 100 kV or higher and generation over 20 MVA (75 MVA aggregate), with behind-the-meter generation excluded when its net capacity to the BES is 75 MVA or less (BES definition, Inclusion I2, Exclusion E2) | N/A: a 480 V retail customer with 0.2 MW of DER. The utility DERMS link ([§7.5](#75-utility-der-link)) is a distribution matter |
| Energize Denver (Ordinance 21-1310, passed 2021-11-22; rules V6 adopted August 2026) | Buildings of 5,000 sq ft and over: 25,000 sq ft and larger benchmark annually by June 1 in ENERGY STAR Portfolio Manager and meet EUI targets; 5,000–24,999 sq ft meet prescriptive options | Documented: at about 18,000 sq ft the brewery is in the prescriptive class. The revenue meter, PV, and HVAC points carry the data benchmarking would use |
| Building Performance Colorado (HB21-1286) | Benchmarking and performance standards for a "covered building" of 50,000 sq ft and larger (C.R.S. 25-7-142) | N/A at 18,000 sq ft |

### 18A.6 Building automation

| Standard | What it says | Range |
|---|---|---|
| ANSI/ASHRAE 135-2024 | The current BACnet standard, including BACnet/SC configuration and certificate management | Modeled as BACnet/IP with BBMDs on purpose ([§8.3](#83-recommendation), [§10.4](#104-protocol-map)) |
| BACnet Secure Connect (SSPC 135 whitepaper) | TLS, hub-and-spoke, no broadcasts, no BBMDs, firewall-friendly | Documented as the real-world upgrade the range deliberately does not adopt |
| 2021 IECC C403.4.2, C403.5, C403.7.1 (Denver keeps this edition); ASHRAE 90.1 not read, and of 62.1 only the outdoor-air rates of a manufacturing floor | DCV, economizer, scheduling and setback for a unit like RTU-1 | Modeled in simplified form ([§8.1](#81-spaces-equipment-and-bacnet-devices), [§8.3](#83-recommendation)) |
| ASHRAE Guideline 36 (2018; 2021 added plants); 223P (public review 2024) | Standard sequences; semantic tags | Documented |

### 18A.7 ICS cybersecurity

| Source | What it asks for | Range |
|---|---|---|
| ISA/IEC 62443-3-2, 3-3 | Zones and conduits, security level targets | Modeled ([§10](#10-network-architecture)) |
| IEC 62443-2-4:2023 (Edition 2.0, 2023-12-15) | Security program requirements for the integrator and service provider during integration and maintenance, remote access among them | Modeled in part: the vendor path has a jump host, TOTP, session recording, a tunnel allow-list, and approved-window detections ([§13](#13-vendor-remote-access), [§14](#14-blue-team-monitoring)). Named accounts per technician are Modeled ([§13](#13-vendor-remote-access)). TOTP is not phishing-resistant MFA: an accepted training-range risk, with FIDO2/WebAuthn as what a real site would use (§13). **Not in the range, by the owner's decision:** a per-session authorization (ticket) and time-boxed enablement of the vendor's tunnel peer |
| NIST SP 800-82r3 (of the draft of Rev. 4, 2026-09-21, only §2.5 was read: it has a new section on building automation, and leaves food processing to the manufacturing guidance) | OT security baseline | Modeled ([§10](#10-network-architecture), [§13](#13-vendor-remote-access), [§14](#14-blue-team-monitoring)) |
| NIST CSF 2.0 | Govern, Identify, Protect, Detect, Respond, Recover | The Govern function (policy, roles, supplier risk) is Documented only |
| CISA Cross-Sector CPGs 2.0 (2025-12-10) | Goals most relevant here: 2.A asset inventory, 2.E network topology, 3.A default passwords, 3.F MFA, 3.I segmentation, 3.O backups, 3.Q log collection and storage, 3.R unauthorized devices, 3.S internet-facing devices, 1.C incident response plans, 5.B incident reporting | Modeled: 2.A (plant.yaml, NetBox in Malcolm), 2.E (this document), 3.A (per-experiment secrets), 3.F (Guacamole TOTP), 3.I (§10), 3.Q (Wazuh, Malcolm), 3.R (new-host detection), 3.S (only WireGuard UDP 51820 is exposed). Documented: 3.O (exports at cleanup, no restore drill), 1.C, 5.B |
| CISA, FBI, EPA, DOE, *Primary Mitigations to Reduce Cyber Threats to OT* (2025-05-06) | Remove OT from the public internet; change default passwords; secure remote access with a private connection, VPN, and phishing-resistant MFA; segment IT and OT with a DMZ; keep the ability to run OT manually | Modeled, with the MFA caveat above; the autopilots and the hardwired CO₂ relay are the manual-operation case ([§6.7](#67-cellar-co2-life-safety-interlock), [§9.6](#96-implementation-status-and-validation)) |
| NSA/CISA, *Selecting and Hardening Standards-based Remote Access VPN Solutions* (2021-09-28) | Prefer standards-based (IKE/IPsec) validated VPNs, strong authentication, minimal features, prompt patching | Documented: the range uses WireGuard for the vendor and IPsec for the utility, which is a teaching contrast, not a compliance claim |
| NERC CIP; TSA pipeline and rail directives; FDA | See [§18A.5](#18a5-electrical-der-and-energy); no pipeline or rail; FDA has no cybersecurity rule for food facilities | N/A |
| Food and Ag-ISAC | Sector threat intelligence and practices (its report on managing end-of-life technology, written after attacks on refrigeration controllers, is on point for `glycol-chiller`) | Documented |
| Colorado Privacy Act, C.R.S. 6-1-1304 | Applies to controllers processing data of 100,000 or more Colorado consumers a year, or 25,000 with data sales | N/A for a brewery of this size; the taproom's customer data is business IT, out of scope |
| PCI DSS v4.0.1 | Cardholder data environment segmentation and controls | N/A: no POS is deployed ([§2](#2-goals-and-non-goals)); the CORP zone is the attach point |
| NIST SP 800-92 Rev. 1 (draft, 2023-10-11); OMB M-21-31 (2021-08-27) | Log management planning; the federal benchmark of 12 months active plus 18 months cold storage (30 months) | Modeled for the range: a retention target per store (Wazuh alerts 30 days and archives 7, Malcolm metadata pruned at 24 GB, Arkime pcap by free space, historian 30 days with a 3-year records bucket), with the disks sized to it; the 30-month M-21-31 model and its 72 h of full pcap are Documented as a shortfall ([§14](#14-blue-team-monitoring)) |
| CIRCIA | 72-hour covered-incident and 24-hour ransom-payment reporting once the final rule is in force; the April 2024 proposal reached the Food and Agriculture sector only through the size-based criterion. CISA sent the final rule to the White House for review on 2026-10-01, and on 2026-12-25 no publication of it was found | Documented: a brewery below the small-business size standard would likely be outside it; the SOC's evidence (Malcolm, Wazuh, Guacamole recordings) is what a report would draw on |

### 18A.8 Industry practice

| Source | Practice | Range |
|---|---|---|
| Brewers Association, *Water and Wastewater: Treatment/Volume Reduction Manual* | Untreated brewery effluent pH 3–12, BOD 600–5,000 ppm, TSS 200–1,500 ppm; pre-treated end of pipe pH 6–9, BOD 100–400 ppm; fermentation and filtration waste are about 3 % of volume but 97 % of BOD, so side-stream them; equalize pH in a tank before the sewer (a Colorado small-brewer example uses a 500 gal tank) | Modeled: the neutralization tank, dosing, and permissive; the BA ratios check [§5.4](#54-energy-benchmarks-used-to-check-the-loads) |
| MBAA CO₂ safety; Brewers Association, *Best Management Practice for the Management of Confined Spaces in Breweries* | Detection, ventilation, evacuation alarms; permit-required entry | Modeled and Documented as above |
| ANSI/ISA-18.2-2016, ANSI/ISA-101.01-2015, ANSI/ISA-88.00.01-2010, ISA-TR88.00.02-2022 | Alarm management, HMI, batch, PackML (all current editions) | Modeled ([§5.2](#52-standards-applied), [§6.5](#65-alarm-philosophy-isa-182)) |

### 18A.9 Gaps found in this review and what was done

| # | Gap | Source | Disposition |
|---|---|---|---|
| 1 | The genset exercise ran unloaded, and nothing recorded runs or hours | NFPA 110 (monthly test under load, records); 40 CFR 60.4211(f) | Implemented in the power federate with tests; `genset-exercise` event ([§7.3](#73-power-control-plc-power)) |
| 2 | No wastewater discharge record for the POTW permit | 40 CFR 403.5; Metro §6.14; permit self-monitoring | Implemented in the utilities federate (ground truth) |
| 3 | CIP "verification record" of [§5.3](#53-best-practices-encoded) existed only as a sentence | FDA CGMP sanitation records; BA practice | Implemented in the utilities federate |
| 4 | Fill-level inspection was a fixed 0.5 % reject with no net-contents basis | NIST HB 133 Table 2-6; 27 CFR 25.142(d), 25.156, 25.158 | Implemented in the packaging federate |
| 5 | No automatic CO₂ supply shutoff at the 30,000 ppm tier | Denver DFD policy IFC 5307 | Implemented: a hardwired shutoff relay in series with the valve, latched in plc-utilities, in the sim, plant.yaml, the PLC, and the detections ([§6.7](#67-cellar-co2-life-safety-interlock)) |
| 6 | CO₂ detection only in the cellar; none at the bulk tank and vaporizer, the filler, or the taproom cold room and draft system | Denver DFD policy IFC 5307 (every point of use and supply tank area) | Implemented on bas-vent: three sensors with the cellar's tiers, area exhaust, horns and strobes; the annunciator and fire-alarm tie-in are documented ([§6.7](#67-cellar-co2-life-safety-interlock)) |
| 7 | No confined-space entry interlock on the vessels | 29 CFR 1910.146 | Implemented in plc-cellar and plc-brewhouse, with the CIP peer bits and detections ([§6.8](#68-confined-space-entry-lockout)) |
| 8 | No refrigerant leak detection or charge record for the chiller | ASHRAE 15; 40 CFR 84 Subpart C | Implemented: detector point, alarm, low-charge trip, charge record |
| 9 | No BESS cell-temperature or off-gas monitoring | NFPA 855 | Implemented: cell temperature and off-gas points, alarms, PCS trip |
| 10 | Boiler class not stated | 7 CCR 1101-5 | Implemented: Section IV, 15 psig MAWP, safety valve at 15 psig, operated at 12 psig |
| 11 | Historian keeps 30 days; TTB and Colorado want three years of records | 27 CFR 25.300; C.R.S. 44-3-503(6) | Implemented: a 3-year `records` bucket fed daily by an InfluxDB task, not a longer raw retention ([§12.4](#124-historian-and-engineering-workstation)) |
| 12 | Vendor access has no per-session approval, per-technician accounts, or time-boxed enablement; TOTP is not phishing-resistant | IEC 62443-2-4; CISA primary mitigations | Named accounts implemented; TOTP recorded as an accepted risk with FIDO2/WebAuthn as the real-site answer; per-session approval and time-boxed peers excluded by the owner ([§13](#13-vendor-remote-access)) |
| 13 | SIEM and NSM retention not set against any target | NIST SP 800-92r1; M-21-31 | Implemented: per-store targets, ISM and Malcolm pruning; the pcap shortfall documented ([§14](#14-blue-team-monitoring)) |
| 14 | Licensing, permits, registrations, training, written programs, APEN, stormwater, Tier II | TTB, Colorado LED, FDA, OSHA, DFD, CDPHE, EPCRA | Documented only (notional range) |
| 15 | The `plantevent` SCORCH component does not know `genset-exercise` | this review | Implemented: plantevent posts `genset-exercise` (and `cip-panel`), and the app's KPIs carry the genset test hours left under the cap |

## 19. Risks and open questions

A row that says "Open" is also in [FUTURE_WORK.md](FUTURE_WORK.md), which
lists everything that is left to do.

| Risk | Mitigation |
|---|---|
| OpenPLC v4 writes 0 to every output when it stops, on a program upload as well ([§9.6](#96-implementation-status-and-validation)). An output whose 0 is not safe is then a hazard: plc-power's breaker commands were close commands, so a stop opened the main breaker | Seen in Docker on v4.3.2. The breaker outputs are trip commands now ([§7.3](#73-power-control-plc-power)); keep 0 the safe value of every new output. Open: confirm it at the field devices on the first VM run |
| The PLC programs have no security layer: no practice of the Top 20 Secure PLC Coding Practices is met by all of them. For example, a PLC restart or one anonymous OPC UA write clears the brewhouse's entry permits, and one Modbus write ends an entry permit in the cellar ([the PLC review](plc-secure-coding-review.md), F1) | Open: the review's findings are the list for [future work](FUTURE_WORK.md#plc-programs-that-follow-the-top-20-secure-plc-coding-practices); the plain defects it found are fixed |
| OpenPLC v4 has no documented unattended ST → ZIP path, and plugin configs live inside the ZIP | Headless `build_zip.sh` with strucpp pinned; `generated_debug.cpp` required; configs in `conf/`; OPC UA configs derived from the debug map (§12.1). v3 fallback retired. All five full programs load and run in Docker (`tests/integration/plc_zips.py`). Open: a VM reboot |
| FUXA project JSON schema is undocumented and changes between releases | Pin the version; generate from a skeleton exported by that version. `cm-fuxa-check` keeps the projects current in CI; the import is tested by hand in a real FUXA (the Docker integration test, [§17](#17-testing-and-validation)) |
| Three Modbus addressing conventions | `plantgen` single source; CI gap/mismatch checks |
| ot-sim is published as a focal image without a service unit | Rebuild on noble (`cm-otsim`) |
| de Andrés-Toro parameters are lager-fitted (μ_e0 typo resolved in §9.3) | Done: the ale's rates are shifted 6.5 K and tested against the target attenuation (`test_ale_attenuation_timing`); unit test on μ_e0. Open: a comparison with brewer data |
| Fermentation time compression could distort coupled physics | Time-base rules in §9.4: compressed kinetics, real-time-equivalent fluxes |
| Hop creep rate is tuned; altitude derating uses literature activation energies | Labeled as tuned or derived in the model docs; compare with brewer data if available |
| Malcolm RAM (48 GB) on a smaller host than the 512 GB the full variant is sized for | The node can go down to 32 GB, the floor Malcolm recommends, or to 24 GB, its stated minimum, where the full profile uses a 6 GB OpenSearch heap; `lite` variant; the slim profile of about 4 vCPU / 12 GB (§11). Evidence: live Zeek 2.5 GiB, live Suricata 0.55 GiB, OpenSearch 3.8 GiB at a 3 GB heap; the trimmed upload pipeline with Suricata 8.4 GiB of containers; Logstash at 3 GB, NetBox, and Strelka unmeasured |
| Malcolm's pcap upload pipeline fails silently when its setup is wrong, and no real `cm-malcolm` VM has run with the mirror's feed | The `cm-malcolm` boot and provisioning script creates `zeek/custom/__load__.zeek`, sets `PCAP_PIPELINE_VERBOSITY` in `upload-common.env`, waits for every processor's subscription before the first pcap, and custom Suricata rules use sids of 9000101 and up (§14). The capture containers ran on a stand-in for the mirror port; run `cm-malcolm-health` in the real VM, which asks for Zeek records and Arkime sessions, before relying on it |
| Mirror capture loses frames without two fixes (the capture-VM flow, `df_default=false` on the GRE port) | Requirements in §14. The `mirror` app of the range's phenix apps sets both, and a unit in cm-malcolm sets the flow again when Open vSwitch restarts (§16). Not yet seen with a VM of the range |
| `fromScenario` copies hosts wholesale; workflow maps one experiment per branch | Per-variant app blocks from plantgen; variants applied with `-b`; fixed config names (§15.1, §15.3) |
| ntp app label mode overrides per-host settings | App mode only, every host listed (§15.2) |
| VyOS is a moving rolling build, not 1.5, and the IPsec template of the official phenix is weak: SHA-1 and Diffie-Hellman group 2 (1024-bit), which RFC 8247 says IKEv2 should not use | Record the build used. The range's phenix sets IKEv2, SHA-256, and group 19 (§10.3, §16). Open: that configuration has not run on a VyOS router. The spike's SA was AES-256/SHA-1 |
| VyOS NIC ordering (seen in the fork's wind-plant CI) | Use a current rolling build, which orders NICs by PCI slot to match phenix's `eth<index>`, without the old NIC patch; SoH `startupDelay` |
| ot-sim build on noble needs `pyzmq` built from source (the wheel's libzmq collides with HELICS's and segfaults the I/O module) and must not run `make install` for the Go modules (it fetches a tool and a Go toolchain at their latest versions) | Both are in the image recipe (§12.3); an offline build must pre-seed the Go module cache |
| FUXA secure-mode provisioning needs sign-in and a password change before project import | Boot script flow in §12.2, verified unattended. The project upload must include the FuxaServer device |
| SoH capture scenario attaches monitor VMs to MGMT | Separate scenario; reserved 172.16.30.0/24; limited `captureHosts` |
| Image configs upserted through `topology/phenix-configs/` (inferred, undocumented) | Keep them in `images/` and build with `phenix image build` |
| MGMT plane bypasses segmentation | nftables per device (allowing ICMP, HELICS, OpenSearch, and NTP to sim-ctl); no default route; ot-sim CPU API on localhost; exercise rules. Mirror exclusion is visibility only |
| The BACnet module is new code, and the phenix `ot-sim` app renders nothing for a BACnet controller | The `cherrymountain` app adds the module and the I/O module to the controllers' config; both are tested offline ([§16](#16-new-and-extended-software)). Open, for the first VM run: the module under `ot-sim.service`, FUXA reading it through the BBMDs, and the null value it sends on a relinquish passing through the VM's ot-sim build. A version of the module for upstream ot-sim is on the `feat-bacnet-module` branch of the ot-sim fork, with the `ot-sim` app's rendering for it on the `feat-otsim-bacnet` branch of the phenix-apps fork. Before the range can use it in place of this one, two things have to follow: its settings are child elements, not attributes, and it reports a relinquish with an `override-tag` (1 while a command is in force, 0 after) instead of a null value |
| FUXA's BACnet driver (node-bacnet 0.2.4) sends its Who-Is to the device's `broadcastAddress` property, or to `255.255.255.255` when it is unset, so scada-fuxa cannot reach BAS devices through `fw-ot` on its own | The `bbmd` spike ran a real FUXA 1.3.5 through the BBMDs on VyOS and on a Linux router. A BBMD on ot-svc and one on bas-bbmd, each BDT listing the other, with `/0` listening on the OPS side, and three more ACL rules: rule 2 is required, and rule 3 is optional unless devices send unsolicited I-Ams (§10.3). A host cannot run both FUXA and a BBMD. The range owner decided to keep the BBMDs and the `bas-bbmd` VM (44 VMs today). Alternatives, not used: set `broadcastAddress` to each device's IP (a unicast Who-Is, no BBMD, one FUXA device per BACnet device), or host the BAS BBMD in a device's BACnet module (no extra VM, untested). FUXA reports "connected" on any first I-Am, so health checks read a tag value. plantgen omits `broadcastAddress` on scada-fuxa (§8.1) |
| The official phenix opens each autotunnel once and does not open a lost one again. The range depends on the loop of its fork (§15.3) | `phenix vm forward list` shows the status and the host port of each forward. With another phenix, start with `workflow apply` or from the phenix page, and add a lost forward with `phenix vm forward add` |
| Serial: the socat link has no baud pacing, so loss and timing say nothing about a real RS-485 bus. phenix PR #130's QEMU-socket serial app fails when a VM is redeployed ([§15.2](#152-apps)) | Stay on the current serial app, which carries ot-sim's own Modbus RTU. PR #130 needs the fixes of its row in [§16](#16-new-and-extended-software) first; the spike's patch, `spikes/serial/pr130-serial.patch`, applies only up to the fork's commit `afbcba70` and has to be ported before it is used again. Modbus TCP remains the fallback |
| The phenix `vrouter` app cannot log, set a syslog target, or match an IPsec policy; it filters only the `forward` chain; it takes only integer netem loss | `cm-vyos-config.sh` does the first three after boot, the 1 % loss replaces 0.1 %, and `netcheck` reports router-local traffic as unfiltered. Upstream follow-ups in §16. The script is unverified on VyOS until a VM run |
| Hardened systemd units are verified offline only | A seccomp emulation of the unit sandboxes checks them; it found that every HELICS federate died under `cm-federate@.service` (no `AF_NETLINK` for `getifaddrs`; `sched_setscheduler` and `mbind` are in the filtered `@resources`) and that `cm-bbmd.service` killed the BBMD at import (readline calls `setfsuid`), both fixed. A later review found four more of the kind, also fixed: `cm-wazuh-provision.service` filtered `setpriority`, which PAM calls in every `runuser`, and lacked the `@pkey` calls of the dashboard's Node 18 tool; `cm-guacamole.service` had no `HOME`, without which the Docker CLI under `ProtectHome` does not find its compose plugin; `fuxa.service` hid the directory where FUXA's OPC UA client keeps its certificates; and `cm-malcolm-provision` read `/proc/meminfo`, which `ProcSubset=pid` hides. The first VM run checks `DynamicUser` with `StateDirectory`, read-only paths, `MemoryDenyWriteExecute`, and `ProcSubset=pid` on `fuxa.service`, the federate units, and the Wazuh provisioning unit's Java tools at runtime, because `systemd-analyze` cannot |
| `CM_REF` in `cm-sim` trails `sim/` changes (`OTSIM_REF` is pinned to ot-sim `15ce846f`) | It did trail once: with that image the cellar and packaging federates stopped at their first step. `cm-sim` now records the tree ids of the two packages (`sim/cherrymountain_sim`, `viz/cherrymountain_viz`) at `CM_REF`, and a test fails from the commit after a change to either until the pin and the ids move (`tests/soc/test_image_python.py`) |
| OpenDSS islanding needs a source in each island | Genset modeled as a switched Vsource; pandapower fallback |
| Checks that need a VM and have not run | Open, to run on the first VM: `cm-wazuh-provision`'s re-run path (the marker and StartLimit of `d1fa8ec0`); `cm-load-images` under `PrivateTmp`, `ProtectSystem=strict`, and `MemoryDenyWriteExecute`; whether `ovs-vsctl`/`ovs-ofctl` can write their logs under `cm-malcolm-capture.service`'s hardening; the new SCORCH runs; and the five PLC programs against their field devices |
| plc-power's schedule, which runs from the ATS controller's clock registers (`PWR.GEN.KI01` to `KI03`, published by the power federate), has limits | Open: the schedule's times and rates are choices, not sourced values; and the brew-day reserve applies only while `PWR.DMD.XS03.BREWDAY` is set, which the operator does and no program |
| The phenix `ot-sim` app gives the utility's DNP3 master every register of FIELD-PWR, the trips of 52-M and of the feeders and the site's own setpoints among them | plantgen lists only the utility's points, and the `cherrymountain` app takes the others out of both ends and of the gateway's Modbus clients ([§7.5](#75-utility-der-link)). Tests fail when one comes back, and the start fails when a point of the utility is missing. An attempt alerts (Suricata 9000138, 9000139, and 9000144, Zeek `DNP3_Control_Outside_Map`). Open, upstream: the choice in the `ot-sim` app itself |
| OpenPLC's `modbus_master` keeps the last input value on a lost RIO link (`error_handling: keep-last-value`), so an interlock input such as the cellar CO₂ relay holds its last state when rio-cellar is unreachable | Open: a RIO heartbeat point (a counter the RIO increments) that each PLC watches, failing its interlocks safe on a stale count ([§6.7](#67-cellar-co2-life-safety-interlock)) |
| The CO₂ supply shutoff and the entry lockout rest on inputs and peers that hold their last value: plc-utilities' latch may miss a trip while rio-utilities is unreachable or restarts (the valve still closes in its wiring), and the brewhouse CIP circuit is not interlocked to the brewhouse entry permits (plc-brewhouse has no Modbus server for a peer read) | Open: the RIO heartbeat above; for the brewhouse, a peer path (a Modbus server on plc-brewhouse, or the permit bits mirrored by FUXA) or a hardwired CIP route interlock |
| The gas-detection panel's battery has the 24 hours of standby and the 48 hours of charging that NFPA 72 asks of a fire alarm system. No rule was found that asks them of a CO₂ panel that stands alone ([§6.7](#67-cellar-co2-life-safety-interlock)) | Accepted: both are settings of the building federate (`detection_battery_h`, `detection_recharge_h`), and only a loss of EP-1 that lasts a day, such as an outage beyond the genset's fuel, reaches the end of the battery |
| What keeps caustic out of beer, and beer and wort out of a vessel in CIP, are the panels' contacts, the crew's key, and two instruments a vessel ([§6.3](#63-areas-equipment-and-control-strategies), [§6.6](#66-cross-system-interactions)) | Accepted: each of them fails toward "shut", and the reason is on the Cellar view and in the alarms. The price is a vessel out of use: a CIP line left on it after a wash, or a key nobody turned, keeps wort and beer out until somebody sees to it. A bright tank gets its CIP permit only once the crew has drained and vented it. In the model a vessel's own instruments do not see the wash |
| The confined-space lockout lives in the PLC: a stopped PLC, or a write straight to the RIO, bypasses it ([§6.8](#68-confined-space-entry-lockout)) | Accepted for the range; a real site adds mechanical isolation (LOTO). The RIO-direct path is visible to Suricata 9000110/9000140 and Zeek `Field_Host_Unknown` |
| Suricata can read a TCP session that was open before it started the wrong way round, and then its Modbus rules see no write on it ([§14](#14-blue-team-monitoring)) | Accepted: Zeek's `Life_Safety_Write` covers the life-safety coils (`tests/soc`). A session that is opened later is not affected |
| The range stays on Wazuh 4.14, and Wazuh 5.0 is out (2026-12-15) ([§14](#14-blue-team-monitoring)) | Decided by the range owner: 4.14 stays, because 5.0 is a new deployment, not an upgrade. 4.14 still gets fixes (4.14.12 came after 5.0.0), and no end date for it was found, so look at it at each dependency review |
| The retention settings are unverified on a VM: what Malcolm's index and pcap pruning do on 26.12.1 (`OPENSEARCH_INDEX_SIZE_PRUNE_LIMIT`, `MANAGE_PCAP_FILES`, and `ARKIME_FREESPACEG`, which its configurator writes from the settings files), the Wazuh archive volume under a scan, ground truth's growth over a week, and the historian records task with FUXA writing | Open, to check on the first VM run; the 72 h pcap target of M-21-31 does not fit the 64 GB Malcolm disk and is documented as a shortfall |
| Per-session vendor approval and time-boxed WireGuard peers (IEC 62443-2-4) are not in the range | Excluded by the range owner; TOTP is an accepted risk ([§13](#13-vendor-remote-access)) |
| The MGMT nftables policy must match the guest's own device, not the topology's interface name (`mgmt`), which no guest NIC carries, and allow the federate ports the HELICS broker assigns ([§10.1](#101-zones-and-conduits-purdue-model--isaiec-62443)) | Checked between two network namespaces with a real HELICS broker and federate. Open, for the first VM run: that the hook finds the device after `3_interfaces-start.sh` on every MGMT member, and that noble's `nft` takes `-D`. Open: pin each core's port (`--localport` and `--brokerport` in `cherrymountain_sim`, and in the ot-sim `io` module's config, which the phenix `ot-sim` app does not render) so the policy can name exact ports instead of 23407–23999 |
| The Guacamole init SQL must be readable by the `postgres` container's own user ([§13](#13-vendor-remote-access)) | The app injects it 0644 (it holds a salted hash, no password). Checked against the postgres image's entrypoint source, and then by running the stack on its pinned images: the schema, the app's SQL, and the vendor SQL applied, and the technicians signed in with TOTP. The start script also applies the app's SQL at every start, so an init that was cut off is repaired. Open, for the first VM run: the same under systemd on dmz-jump |
| A technician must be able to run `cm_plc_tool.py` in their own EWS session | The EWS hook puts each `ridgeline-<name>` account in the group `cm-engineers`, which may read `/etc/default/cm-ews`. A sudo rule was rejected: the tool would send the credential, and any root-readable file, to a host the caller names |
| phenix schedules the app's `running` stage (`runPeriodically: 5m`, emitted by plantgen) only when the experiment starts through `workflow apply` or the UI | After a CLI `phenix experiment start`, run `phenix experiment trigger <experiment> running cherrymountain` |
| The ci topology still injects the static sim, OpenPLC, and FUXA files beside the app's rendered ones ([§16](#16-new-and-extended-software)) | The app replaces an injection to the same destination, and `60-cm-federates.sh` leaves the federate to the static `cm-cellar.service`; the app's status check accepts either unit. Open: drop the static injects from `topology-ci.yml` once the app has run on a VM |
| Every start is a first boot: phenix runs each node as a snapshot and builds its disk again from the image ([§15.9](#159-operations)) | By design of phenix. Consequences to plan for: Malcolm loads its container images on every start (10 to 15 minutes), the retention settings bound one continuous run, and whatever a VM stores is lost at a stop unless the cleanup stage exports it |
| The simulation ends after `end_time_s`: 7 days in full and lite, 24 hours in ci. The federates and ot-sim's I/O modules finalize then and do not rejoin. In a federation that formed again, the time counts from there | Decided by the range owner: kept as the length of one exercise. Stop and start the experiment for a longer run, or raise it in `plant.yaml` |
| Beer moves through the cellar over days only through the simulated cellar crew, with limits | The cellar crew racks a finished, cold fermenter into BBT-201, moves bright beer from BBT-201 into BBT-202, and cleans what it emptied; the filler takes its supply from the beer line of the tank on line and holds on no product; a knockout keeps to one fermenter ([§9.6](#96-implementation-status-and-validation)). plc-cellar runs the fermentation profile, so beer is crashed with the PLC in control too ([§6.3](#63-areas-equipment-and-control-strategies)). Run offline: the whole plant for 54 h without PLCs (all four fermenters racked, 112 bbl, and 139 bbl put on line), and the cellar for 36 h under the compiled plc-cellar (the same four rackings). Limits: (1) the crew cleans by hand, and the CIP skid's circuits are run only from the HMI; (2) the line outruns the brewhouse: a shift packages one tank and two brew days make two tanks a week, so the line stands on the other days. The profile leads each fermenter's setpoint ahead of the beer, so the fill, the rest, and the crash raise no temperature deviation alarm (36 h under the compiled program) |
| With the PLCs in control, plc-packaging only relays an operator's command, so the shift needs an operator | The federate's line operator starts and stops the shift at the line's operator panel, through plc-packaging ([§9.6](#96-implementation-status-and-validation)), run offline against the compiled program. Open, for the first VM run: the path through rio-packaging's Modbus server. Brewing works the same way: with plc-brewhouse in control, `start-batch` and the 05:00 schedule request brews at the panel and the FUXA batch engine runs them ([§12.2](#122-fuxa-two-instances)) |
| The batch engine has not met OpenPLC, and whether the phase timeouts (estimates) outlast the real phases is unknown | Open until a VM run. Each side was checked alone. Everything on FUXA's side ran in a real FUXA server ([topology/fuxa/README.md](../topology/fuxa/README.md#checked-against-fuxa-source)). On OpenPLC's side, an anonymous session of a Python client read all of plc-brewhouse's nodes and wrote its operator tags; the namespace index is 2, `UINT` is UInt16, and `BOOL` is Boolean (runtime v4.4.1 in Docker) |
| A stall of about 1 s stops a PLC, and a host that is short of CPU could stop several at once ([§12.1](#121-openplc-v4-runtime-v3-fallback)) | Mitigated, not seen on a VM: `cm-openplc-watch.service` starts the program again after about half a minute. It does the same for a program that faults for another reason, an uploaded one included, so look for its lines in the journal of the PLC. Keep the host's load below its number of cores |
| plc-packaging's S7 server is Snap7 1.4.3, in runtime v4.3.2 and in v4.4.1. CVE-2026-15105 (a crafted read request writes out of bounds; an exploit is published) is fixed only on the runtime's development branch (commit `5ff252e`). CVE-2026-51218 (a crafted write request overflows the heap and stops the server) and CVE-2026-138109 (the item count of a write request overflows the stack; an exploit is published) have no fix that was found | Decided by the range owner: accepted as weaknesses of the lab. Look for the fixes at each dependency review. From other zones, only scada-fuxa and ews reach the port ([§10.3](#103-conduit-matrix-default-deny-stateful-logged)). v4.4.1 (tagged 2026-12-10) fixes none of them; it is worth taking for its OPC UA fixes once it is 21 days old, from 2026-12-31 |
| `xrdp` (`cm-ews`, 0.9.24-4ubuntu0.1), `mosquitto` (`cm-historian`, 2.0.18-1build3), and `wireshark` with `tshark` (`cm-ews`, 4.2.2-1.1build3) come from noble's universe, where Ubuntu publishes most fixes through Ubuntu Pro alone, or not at all. On 2026-12-24 its tracker had 20 CVEs of `xrdp` that only the Pro package (`0.9.24-4ubuntu0.1+esm2`) fixes, several of them reachable before sign-in (CVE-2025-68670 and CVE-2026-33689 among them), and 44 more that it had not assessed. For `mosquitto`, which listens on every address, CVE-2024-3935 and CVE-2024-10525 are fixed only in Pro, and CVE-2024-8376 (a client crashes the broker) has no fix from Ubuntu. `wireshark` parses whatever capture a user opens | Decided by the range owner: accepted as weaknesses of the lab. The vendor path reaches `xrdp` through dmz-jump, so an attack there is part of what an exercise can meet. To close them: build `xrdp` 0.10.7 or later from source, take `mosquitto` from its project's PPA, or build the images with Ubuntu Pro, whose token must not end up in a published image |
| A brew day needs an empty fermenter, and FV-101 is the one empty vessel at the start | The profile crashes a fermenter and the crew empties and cleans it, so later brew days find one. That needs somebody to take the beer: the packaging line, or the pub's own draw at `fc` ([§9.6](#96-implementation-status-and-validation)). While none is empty, cleaned, and off the CIP line, the engine refuses a start with "no fermenter is empty and ready for wort" and keeps the request queued |
| The Wazuh admin password from `secrets.json` rests on `wazuh-passwords-tool.sh -a -f <file>` replacing only the admin user's generated password, read from the tool's source (4.14) and not run | The script checks the sign-in afterwards and only warns; `passwords.txt` on the VM always holds what the tool set. Confirm on the first boot |
| A SoH UDP probe is a single datagram with a 500 ms reply window, and `delay.c2` has no timeout ([§15.4](#154-state-of-health)) | Accepted: a BACnet, NTP, or DNS probe can fail once without a fault, and a VM that never registers its C2 client holds back every VM behind it. Look at that VM's console |
| `vendor-ws` brings its WireGuard tunnel up at boot (`boot: true`), so one of the tunnel rules 100201, 100204, and 100205 fires at every experiment start | Decided by the range owner: the tunnel stays up from boot. Expect one alert at every experiment start: 100201 (level 6) on a weekday from 06:00 to 19:00, 100204 (level 10) from 19:00 to 06:00 on any day, or 100205 (level 10) on a weekend day, in the plant's local time (or the zone of `CM_WAZUH_TZ`). To change it, edit `boot` of vendor-ws in `topology/tools/plantgen/plantgen/apps.py` (the block in the scenario is generated) and netcheck's `app-hosts` check, which asks for `boot: true` |
| FUXA writes to plc-brewhouse through an anonymous OPC UA session, which the app's OPC UA profile gives the operator role (the runtime's default for an anonymous session is viewer, so FUXA could not write at all) | Decided by the range owner: kept, as many plants run. Any host that reaches port 4840 can write the brewhouse's tags, and the conduit matrix limits who can. A named OPC UA account for FUXA would close it |
| Chromium on the desktops comes from the third-party xtradeb PPA, pinned to `chromium*` (Debian 13's package no longer installs on noble, and Ubuntu's is a snap) | Decided by the range owner: Chromium stays. The HMI stations' kiosk supervisor (`cm-kiosk`, [§15.9](#159-operations)) signs the operator in by driving Chromium over its remote-debugging pipe, which is the one sign-in path seen working against a real FUXA server; Firefox has no such pipe, so Firefox ESR would mean writing and proving that sign-in again. The cost is one third-party source at image build time, limited by the pin to `chromium*`, and none at run time: a built image carries the browser |
| parseus in the image of soc-purple is not pinned: a build takes the newest commit of its `main` branch, so two builds can have different versions, and a build can fail on a fault there | Decided by the range owner: it floats, on purpose, and is an exception from the pins. Only soc-purple has it, nothing else in the range reads it, and `full` runs without that node. A built image does not change: keep a `kali-purple.qc2` that works |
| Two image-build risks: no `policy-rc.d` stops package scripts from starting daemons in the build chroot, and `systemd-networkd-wait-online` is not masked as the images repository masks it (a possible two-minute boot delay) | Checked in the logs of the twelve image builds: `systemctl` sees the chroot and ignores every start that a package script asks for, so no `policy-rc.d` is needed. On noble, neither `systemd-networkd` nor its wait-online unit is enabled in the images. The two desktops enable `NetworkManager-wait-online`, and NetworkManager leaves their wired NICs alone by noble's default. No image has booted on a phenix host yet ([Status](#status)): if a boot waits, mask the unit in that `INSTALL_*` |
| Ground truth is stamped with the wall clock, with the simulated time beside it, because simulated timestamps left the dashboard empty by default | Decided in review; change `groundtruth.py`'s timestamp to use simulated time |

## 20. Licensing

| Component | License |
|---|---|
| FUXA | MIT |
| OpenPLC v4 runtime / v3 | GPL-3.0 (v4 also offered under a commercial license) |
| OpenPLC Editor (ews) | GPL-3.0 |
| BAC0, asyncua (ews) | LGPL-3.0 (asyncua: or later) |
| pymodbus, mbpoll (ews) | BSD-3-Clause, GPL-3.0 |
| node-opcua, node-snap7, node-bacnet, modbus-serial (FUXA's drivers) | MIT, MIT, MIT, ISC |
| Snap7 (inside node-snap7, and in OpenPLC's S7 server) | LGPL-3.0-or-later |
| Node.js (scada-fuxa, bas-fuxa) | MIT |
| Docker Engine, containerd, Compose (malcolm, dmz-jump) | Apache-2.0 each |
| Wireshark and tshark (ews) | GPL-2.0-or-later |
| Filebeat 7.10.2 (Wazuh's package on wazuh) | Apache-2.0 |
| ot-sim (`patsec/ot-sim`) | GPL-3.0 |
| phenix, sceptre-phenix-apps, sceptre-bennu | GPL-3.0 |
| HELICS / pyhelics | BSD-3-Clause |
| OpenDSS / OpenDSSDirect.py | BSD-3-Clause |
| SimPy, PackMLpy, BACpypes3, BeerJSON, `ht`, Pydantic | MIT |
| strucpp (compiles the OpenPLC v4 programs) | GPL-3.0; its runtime library carries a runtime exception, so compiled programs have no strucpp license obligation |
| pyzmq | BSD-3-Clause (the libzmq it links is MPL-2.0) |
| three.js (vendored in `viz/`) | MIT |
| `websockets` (cm-viz) | BSD-3-Clause |
| Luanti (the server in the `cm-luanti` image), and linuxserver.io's image under it | LGPL-2.1-or-later (its media CC BY-SA 3.0 and others), and GPL-3.0 |
| Malcolm, Guacamole, Zeek ICSNPP | Apache-2.0 / Apache-2.0 / BSD-3-Clause |
| Zeek | BSD-3-Clause |
| Suricata, Wazuh | GPL-2.0 |
| Kali Linux (soc-purple) | A distribution: mostly GPL and other free licenses, with `non-free` firmware and tools in its archive |
| parseus, PEAT (soc-purple) | GPL-3.0 each |
| Elasticsearch, Kibana, Logstash 8.19 (the containers parseus runs on soc-purple) | **Not OSI.** Elastic's images are under the Elastic License 2.0 (the source also has AGPL-3.0 and SSPL options, but Elastic ships no AGPL build). This is the license Security Onion was left out for ([§14](#14-blue-team-monitoring)); it comes with the upstream image, and removing soc-purple removes it |
| OpenSearch (bundled in Malcolm; also the ground-truth node on sim-ctl) | Apache-2.0 |
| NetBox, Arkime, Strelka (bundled in Malcolm) | Apache-2.0 each |
| PostgreSQL (Malcolm's NetBox database; Guacamole's database on dmz-jump) | PostgreSQL License |
| nginx (Malcolm's `nginx-proxy`; the TLS front end of Guacamole on dmz-jump) | BSD-2-Clause |
| xrdp (on ews, for the vendor's Guacamole session) | Apache-2.0 |
| Chromium (HMI kiosks and the desktops in `cm-desktop`; the browser on ews) | BSD-3-Clause and others (it bundles third-party code under other licenses) |
| InfluxDB 2 OSS, Telegraf | MIT |
| Grafana, its OpenSearch data source plugin | AGPL-3.0, Apache-2.0 |
| Mosquitto | EPL-2.0 / EDL-1.0 |
| VyOS (rolling, built from source) | GPL-2.0 / LGPL-2.1 |
| WireGuard | GPL-2.0 (kernel) / MIT and others (tools) |
| EnergyPlus weather files | Distributed with EnergyPlus (BSD-3-Clause-style). Confirm the redistribution terms for the bundled EPW files |

CoolProp and pvlib are cited for reference values only; the code uses
neither ([§9.3](#93-models)).

**Excluded:** Security Onion 2.4 (Elastic License 2.0), EMQX 5.9+ (BSL
1.1), Labshock (non-commercial license), TheHive 5 and 6 (closed source).

## 21. References

These are all the sources used in the analysis behind this design. Links were
current as of 2026-11-09, and those that had stopped working by 2026-12-25 were
replaced or marked. The standards that a law has made its own (NFPA 1, 70, and
72) were read on the Internet Archive, as scans with machine-read text. Where a
figure rests on a secondary source, both are listed.

### 21.1 Open data

| Dataset | Use | Link | License / terms |
|---|---|---|---|
| Public Service Company of Colorado, *Electric Tariff*, COLO. PUC No. 8 Electric (the file of 2026-11-11, 545 pages), read 2026-12-25 | SV-SGT schedules, base rates, on-peak window, holidays, demand interval (§7.4) | <https://www.xcelenergy.com/company/rates_and_regulations/rates/rate_books> (the page links to the file) | Public tariff on file with the Colorado PUC |
| The same utility, *Summary of Electric Rates as of 10-19-26*, read 2026-12-25 | SV-SGT all-in rates: GRSA, riders, and totals (§7.4) | the same page | Public document |
| EnergyPlus TMY3 weather: `USA_CO_Golden-NREL.724666_TMY3.epw`, `USA_CO_Denver-Aurora-Buckley.AFB.724695_TMY3.epw` | Weather federate, building and PV models (§8.3, §9.2) | <https://github.com/NatLabRockies/EnergyPlus> (weather directory) | Distributed with EnergyPlus; confirm the EPW redistribution terms |
| NREL National Solar Radiation Database (NSRDB) | Alternative weather and irradiance source | <https://nsrdb.nlr.gov/>, <https://registry.opendata.aws/nrel-pds-nsrdb> | Free with an API key; CC BY (3.0 US / 4.0, listings differ) |
| Brewers Association 2014–2018 Five-Year Sustainability Benchmarking Report | Electricity, natural gas, and water benchmarks by size class (§5.4) | <https://cdn.brewersassociation.org/wp-content/uploads/2020/04/2014-2018-Five-Year-Sustainability-Benchmarking-Report.pdf> | BA publication |
| Brewers Association benchmarking tool and sustainability manuals | Energy, water, wastewater KPIs | <https://www.brewersassociation.org/> | BA members/public |
| Brewers Association *Energy Usage, GHG Reduction, Efficiency and Load Management Manual* (E Source and EPA data) | Electric end-use shares, 12 to 22 kWh/bbl (§5.4) | <https://cdn.brewersassociation.org/wp-content/uploads/2017/05/Sustainability_Energy_Manual.pdf> | BA publication |
| Galitsky et al., *Energy Efficiency Improvement and Cost Saving Opportunities for Breweries*, LBNL-50934 (2003) | Electric end uses of U.S. and U.K. breweries (§5.4) | <https://www.osti.gov/servlets/purl/819468> | U.S. government publication |
| Peterson et al., *Frontiers in Sustainable Food Systems* (2022), doi 10.3389/fsufs.2022.1028520 | Electricity of a California microbrewery by end use, its Figure 2 (§5.4) | <https://www.frontiersin.org/articles/10.3389/fsufs.2022.1028520/full> | CC BY |
| York YCAL air-cooled scroll chillers, form 150.67-EG1 (Johnson Controls, 2015) | EER by water and air temperature, glycol and altitude factors (§5.4, §9.3) | <https://ecochillers.net/wp-content/uploads/2023/07/ycal_chiller_specs.pdf> | Manufacturer's catalog |
| BiboCombi keg washers and fillers (Bibotech); Premier Stainless two-station keg washers | Rates of semi-automatic keg machines: 20 to 24 and up to 24 kegs/h (§3.1) | <https://bibotech.eu/bibocombi/>, <https://www.premierstainless.com/multiple-station-keg-washers/> | Manufacturers' pages |
| *Yours for Good Fermentables*, 2016-06-17, quoting the Brewers Association's economist on its survey | Draught share of small breweries (§3.1); the association's own article could not be read | <https://www.yoursforgoodfermentables.com/2016/06/buy-local-buy-good-and-buy-on-draft.html> | Blog |
| Idaho Power brewery and winery tip sheet (citing E-Source) | Electric end-use shares (§5.4) | <https://docs.idahopower.com/pdfs/energyefficiency/businesstips/Commercial_Tip_Sheets_Breweries_Wineries.pdf> | Public utility publication |
| BeerJSON schema, 1.0.2 | Recipe data format (§3.2) | <https://github.com/beerjson/beerjson>, <https://beerjson.github.io/beerjson/recipe.json.html> | MIT |
| Kaggle beer recipes (Brewer's Friend scrape, about 60k recipes) | Recipe plausibility reference | <https://arxiv.org/pdf/2505.17039> (study describing the data) | Per dataset terms |
| Kaggle "Brewery CSV" (batch-level operations data) | Evaluated; batch summaries only, no time series | <https://www.kaggle.com/datasets/abcbbong/brewery-csv> | Per dataset terms |
| Open Brewery DB | Evaluated; brewery directory only | <https://www.openbrewerydb.org/>, <https://github.com/openbrewerydb/openbrewerydb> | Open data |
| Fermentrack log format | Schema model for synthetic fermentation CSVs (§9.5) | <https://github.com/thorrak/fermentrack> | MIT |

### 21.2 Papers and technical sources (models)

- Rodman, A. D. and Gerogiorgis, D. I. (2016). "Multi-objective process
  optimisation of beer fermentation via dynamic simulation." *Food and
  Bioproducts Processing*, doi:10.1016/j.fbp.2016.04.002. Reproduces the de
  Andrés-Toro beer fermentation model with corrected equations and
  parameters (8–24 °C, validated against over 200 fermentations). Two
  misprints matter here: Table 1's μ_e0 B constant and Table 2's diacetyl
  production rate (§9.3); its Table 4 is the validation target of the
  fermentation tests. Open accepted manuscript:
  <https://www.pure.ed.ac.uk/ws/files/24789868/FBP_03_2016.pdf>
- de Andrés-Toro, B. et al. (1998). "A kinetic model for beer production
  under industrial operational conditions." *Mathematics and Computers in
  Simulation* 48:65–74. The original source. Rodman's Table 1 (μ_e0) and
  Table 2 (k_dc) typos are resolved in §9.3.
- Rodman, A. D. (PhD thesis, University of Edinburgh), beer fermentation
  modeling and optimization: <https://era.ed.ac.uk/handle/1842/36020>
- Beer fermentation parameter estimation (2019), open access:
  <https://core.ac.uk/download/363992347.pdf>
- Gee, D. A. and Ramirez, W. F. (1988), *Biotechnology and Bioengineering*
  31:224; (1994) *Journal of the Institute of Brewing* 100:321. The model
  and parameters appear in the public COMSOL documentation:
  <https://doc.comsol.com/6.4/doc/com.comsol.help.models.chem.beer_fermentation/beer_fermentation.html>
- Saarni, A., Miller, K. and Block, D. (2020). "A Multi-Parameter,
  Predictive Model of Starch Hydrolysis in Barley Beer Mashes."
  *Beverages* 6(4):60, doi:10.3390/beverages6040060, open access:
  <https://mdpi-res.com/d_attachment/beverages/beverages-06-00060/article_deploy/beverages-06-00060.pdf>
- Brandam, C. et al. (2003). "An original kinetic model for the enzymatic
  hydrolysis of starch during mashing." *Biochemical Engineering Journal*.
  The two-enzyme mash kinetics.
- Müller (2000), high-temperature mashing ODE model:
  <https://pages.mtu.edu/~struther/Courses/OLD/Other/Older/3521_10/ClassNotebooks/EnzymeandMicroTech_V27_p337-344_2000_Brewing_ODE.pdf>
- Silveira, R. G. and Razuk, P. C. (2009). "Thermal analysis of direct
  cooling systems in cylindroconical fermenters." *Proceedings of COBEM 2009*
  (ABCM). States that fermentation releases 586.6 kJ (140 kcal) per kg of
  extract, the heat of fermentation used in §9.3, and calculates the jacket's U
  (Table 1, p. 7, and p. 8):
  <https://www.abcm.org.br/anais/cobem/2009/pdf/COB09-0046.pdf>
- Tinseth, G. (1997). Hop utilization formula. The original page on realbeer.com
  is gone; BeerSmith gives the same formula and constants:
  <https://beersmith.com/blog/2021/09/23/hop-utilization-models-for-beer-brewing-compared/>
- Rager, J. (1990). "Calculating Hop Bitterness in Beer." *Zymurgy* special
  issue.
- Palmer, J. *How to Brew* (Brewers Publications), the strike water
  temperature equation checked in §9.6: <https://howtobrew.com/>
- Sander, R. (2015). "Compilation of Henry's law constants (version 4.0) for
  water as solvent." *Atmospheric Chemistry and Physics* 15:4399–4981,
  doi:10.5194/acp-15-4399-2015. The CO₂ constant used to cross-check the
  Zahm-Nagel fit (§9.3, §9.6): <https://henrys-law.org/>
- ANSI C84.1, *Electric Power Systems and Equipment: Voltage Ratings (60
  Hertz)*, the Range A voltage limits used in the power-flow checks (§9.6).
- Hosom, J. P. mIBU (whirlpool/hop-stand utilization):
  <https://jphosom.github.io/alchemyoverlord/ibu_mIBU.html>; the method post
  that gives the temperature function used in §9.3, U_rel(T) =
  2.39×10¹¹·e^(−9773/T) (its Eq. [8], relative to boiling):
  <https://jphosom.github.io/alchemyoverlord/blog/06-a-modified-ibu-measurement-especially-for-late-hopping-and-whirlpool-hops/alchemyoverlord-blog-content06.html>;
  SMPH model FAQ:
  <https://jphosom.github.io/alchemyoverlord/ibu_SMPH_FAQ.html>
- Malowicki, M. G. and Shellhammer, T. H. (2005). Isomerization and
  degradation kinetics of hop acids in a model wort-boiling system. *Journal
  of Agricultural and Food Chemistry* 53(11). The basis for the altitude
  isomerization derating.
- Hop creep: Brewers Association technical brief (Stokholm and Shellhammer;
  Table 1, a beer 9 days after dry hopping):
  <https://cdn.brewersassociation.org/wp-content/uploads/2020/05/Hop-Creep-%E2%80%93-Technical-Brief.pdf>;
  the dextrins of the first 48 hours (PDF p. 24 of a thesis at Oregon State
  University): <https://ir.library.oregonstate.edu/downloads/kw52jg829>; hop
  amylase activity, *Journal of the Institute of Brewing*:
  <https://jib.cibd.org.uk/index.php/jib/article/view/75>
- "BT Troubleshooter: Hop Utilization, Keg Carbonation" (*Brewing Techniques*),
  Table I: volumes of CO₂ by pressure and temperature, adapted from Zahm and
  Nagel's chart, which the fit of §9.3 is checked against:
  <https://www.hogtownbrewers.org/brewschooldocs/Carbonation-Chart.pdf>
- brewday IBU utilities (Tinseth/Rager reference implementation):
  <https://brewday.readthedocs.io/en/latest/api/utilities/hops.html>
- High-elevation brewing (boiling point and utilization at altitude), *BYO*:
  <https://byo.com/articles/high-elevation-brewing/>
- ISO 13790 5R1C implementation (RC_BuildingSimulator):
  <https://github.com/architecture-building-systems/RC_BuildingSimulator>
- Brewery energy end uses, as cited from Scheller et al. (2008), *Tanzania
  Journal of Engineering and Technology*:
  <https://journals.udsm.ac.tz/index.php/tjet/article/download/5025/4283>
- Compressed air share of brewery electricity, Campden BRI:
  <https://www.campdenbri.co.uk/sustainablebrewing/brewing-energy-electricitycosts.php>

### 21.3 Standards, regulations, and safety guidance

- ISA-88 batch control (overview): <https://sgsystemsglobal.com/glossary/isa-88-s88-batch-control-standard/>;
  phases and equipment modules: <https://sgsystemsglobal.com/glossary/isa-88-phases-equipment-modules/>
- ISA standards (ISA-88, ISA-95, ISA-101, ISA-18.2, ISA-5.1, ISA/IEC 62443):
  <https://www.isa.org/standards-and-publications>
- PackML (ANSI/ISA-TR88.00.02-2022): <https://en.wikipedia.org/wiki/PackML>;
  OPC UA PackML companion specification (OPC 30050):
  <https://reference.opcfoundation.org/specs/OPC-30050/4.2>; 2022 update:
  <https://www.controleng.com/updated-packml-standard-released/>
- RFC 7748, "Elliptic Curves for Security" (X25519), whose test vectors check
  plantgen's deterministic WireGuard keys (§16):
  <https://www.rfc-editor.org/rfc/rfc7748>
- IEEE 1547-2018 (DER interconnection and interoperability; clause 8.1.1
  unintentional islanding, 4.10.3 enter service, clause 10 communications):
  <https://standards.ieee.org/ieee/1547/5915/>
- Gonzalez, S. et al. "Unintentional Islanding Evaluation Utilizing Discrete
  RLC Circuit Versus Power Hardware-in-the-Loop Method," Sandia National
  Laboratories, SAND2019-6655C. The 2 s cease-to-energize requirement of
  IEEE 1547-2018 as it is type-tested (§7.3):
  <https://www.osti.gov/servlets/purl/1640766>
- NIST SP 800-82 Rev. 3, *Guide to Operational Technology (OT) Security*
  (September 2023), doi:10.6028/NIST.SP.800-82r3. The OT security baseline
  behind the zone model, the remote-access path, and the monitoring in §10,
  §13, and §14: <https://csrc.nist.gov/pubs/sp/800/82/r3/final>. Rev. 4 is an
  initial public draft (2026-09-21, comments until 2026-11-30), of which only the
  announcement and §2.5 (pp. 24–29) were read:
  <https://csrc.nist.gov/pubs/sp/800/82/r4/ipd>
- ISA/IEC 62443 series (ISA page listing the parts, including
  ANSI/ISA-62443-3-2-2020, security risk assessment for system design, which
  defines zones and conduits, and ISA-62443-3-3-2013, system security
  requirements and security levels):
  <https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series-of-standards>
- NFPA 70, *National Electrical Code*: Article 700 (emergency systems;
  700.10(B) keeps emergency wiring independent of other wiring), Articles 701
  and 702 (legally required and optional standby systems), and 705.12
  (busbar rules for interconnected power sources). The code notes in §7.2, from
  the 2023 edition. Table 240.6(A) (p. 70-95) and Table 450.3(A) with its Note 1
  (p. 70-332), the size of the main breaker, from the 2017 edition:
  <https://archive.org/details/gov.law.nfpa.nec.2017>
- OSHA and NIOSH CO₂ exposure limits: NIOSH Pocket Guide, carbon dioxide
  (REL TWA 5,000 ppm, ST 30,000 ppm; OSHA PEL TWA 5,000 ppm; IDLH
  40,000 ppm): <https://www.cdc.gov/niosh/npg/npgd0103.html>
- MBAA Brewery Safety, *Carbon Dioxide (CO₂) Safety* (a one-page toolbox talk;
  its PDF is no longer on MBAA's site), and the discussion "CO₂ monitor alarm
  levels" in MBAA's community (needs a sign-in now)
- Craft Brewers Conference 2015, CO₂ hazards and controls (D. Currier):
  <https://www.craftbrewersconference.com/wp-content/uploads/2015_presentations/W1440_David_Currier.pdf>
- TTB brewer recordkeeping, 27 CFR Part 25: 25.292 (daily records), 25.297
  (Report of Operations, F 5130.9 or 5130.26), 25.300 (retention):
  <https://www.ecfr.gov/current/title-27/chapter-I/subchapter-A/part-25>;
  Brewer's Report of Operations (TTB F 5130.9):
  <https://www.ttb.gov/system/files/images/forms_tutorials/documents/f51309.pdf>;
  Brewer's Report of Operations instructions:
  <https://www.pay.gov/public/static-assets/paygov/ATF/help/ATF_5130_9_v6.html>;
  27 CFR 25.297 as mirrored by Cornell LII (quarterly filing, on F 5130.9 or
  F 5130.26, for a brewer liable for not more than $50,000 of beer tax in
  the previous year and expecting the same in the current year):
  <https://www.law.cornell.edu/cfr/text/27/25.297>
- Colorado PUC, the 2026 rate case of the utility, Proceeding 25AL-0494E (§7.4):
  Decision C26-0554, issued 2026-08-24 (the new base revenue, paragraph 177):
  <https://www.dora.state.co.us/pls/efi/efi_p2_v2_demo.show_document?p_dms_document_id=1073664>;
  Decision C26-0654, issued 2026-10-12 (on rehearing, paragraph 23):
  <https://www.dora.state.co.us/pls/efi/efi_p2_v2_demo.show_document?p_dms_document_id=1076316>;
  the PUC newsletter of September 2026 (in effect from 2026-08-29):
  <https://content.govdelivery.com/accounts/CODORA/bulletins/42a8336>
- CIP practice: flow plate and proximity-switch route verification:
  <https://csidesigns.com/blog/articles/clean-in-place-how-cip-is-used-in-breweries>;
  CIP verification and maintenance:
  <https://oxmaint.com/industries/food-manufacturing/cip-system-maintenance-verification-beverage-plants>

The sources below were read for [§18A](#18a-regulatory-and-standards-context) on
2026-11-09 and 2026-12-25. The eCFR site refused the review's proxy, so the Code of
Federal Regulations was read on Cornell LII; Colorado regulations on LII's Colorado
mirror; and Colorado statutes from the General Assembly's 2024 Title 44 PDF.

*Alcohol*

- 26 U.S.C. 5051 (tax on beer; $3.50 on the first 60,000 barrels for a
  brewer producing not more than 2,000,000 barrels):
  <https://www.law.cornell.edu/uscode/text/26/5051>
- 27 CFR 25.142 (bottle marks and the 0.5 % quarterly net-contents
  tolerance), 25.152 (reduced rate), 25.156 (keg beer; the 2 % rule), 25.157
  and 25.158 (bottled beer computation and the case table), 25.292 (daily
  records), 25.300 (retention and place of records):
  <https://www.law.cornell.edu/cfr/text/27/25.142>,
  <https://www.law.cornell.edu/cfr/text/27/25.152>,
  <https://www.law.cornell.edu/cfr/text/27/25.156>,
  <https://www.law.cornell.edu/cfr/text/27/25.157>,
  <https://www.law.cornell.edu/cfr/text/27/25.158>,
  <https://www.law.cornell.edu/cfr/text/27/25.292>,
  <https://www.law.cornell.edu/cfr/text/27/25.300>
- 27 CFR 7.21 and 7.22 (COLAs; 7.21(c) intrastate exception), 7.65 (alcohol
  content, 0.3 point tolerance), 7.70 (net contents), 16.21 (Government
  Warning): <https://www.law.cornell.edu/cfr/text/27/7.21>,
  <https://www.law.cornell.edu/cfr/text/27/7.22>,
  <https://www.law.cornell.edu/cfr/text/27/7.65>,
  <https://www.law.cornell.edu/cfr/text/27/7.70>,
  <https://www.law.cornell.edu/cfr/text/27/16.21>
- TTB Ruling 2020-2 on gluten content statements:
  <https://www.ttb.gov/laws-regulations-and-public-guidance/rulings/r2020-2>
- Colorado Revised Statutes 2024, Title 44 (the Colorado Liquor Code):
  44-3-103(49) (sales room), 44-3-402 (manufacturer's license), 44-3-407(1)(b)
  (wholesaler's beer license and its sales room), 44-3-417 (brew pub), 44-3-503
  (excise tax, 8.0 cents per gallon, monthly return, three-year records):
  <https://leg.colorado.gov/sites/default/files/images/olls/crs2024-title-44.pdf>;
  the sections as mirrored by Colorado Public Law (current through fall 2025):
  <https://colorado.public.law/statutes/crs_44-3-402>,
  <https://colorado.public.law/statutes/crs_44-3-417>,
  <https://colorado.public.law/statutes/crs_44-3-503>

*Food safety*

- 21 CFR 1.226, 1.227, 1.230 (food facility registration: exemptions,
  definitions, timing and biennial renewal), 1.327 and 1.360 (traceability
  records: exclusions and retention), 117.5(i) (the alcoholic-beverage
  exemption from subparts C and G):
  <https://www.law.cornell.edu/cfr/text/21/1.226>,
  <https://www.law.cornell.edu/cfr/text/21/1.227>,
  <https://www.law.cornell.edu/cfr/text/21/1.230>,
  <https://www.law.cornell.edu/cfr/text/21/1.327>,
  <https://www.law.cornell.edu/cfr/text/21/1.360>,
  <https://www.law.cornell.edu/cfr/text/21/117.5>
- 6 CCR 1010-2, Colorado Retail Food Establishment Rules and Regulations:
  §2.3 applicability and §2.6 incorporation of the 2022 FDA Food Code
  (effective 2024-03-16):
  <https://www.law.cornell.edu/regulations/colorado/6-CCR-1010-2.3>,
  <https://www.law.cornell.edu/regulations/colorado/6-CCR-1010-2.6>

*Life safety, fire, and equipment*

- 29 CFR 1910.1000 Table Z-1 (CO₂ 5,000 ppm TWA): <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.1000TABLEZ1>;
  NIOSH IDLH documentation for carbon dioxide (40,000 ppm):
  <https://www.cdc.gov/niosh/idlh/124389.html>
- 29 CFR 1910.146 (permit-required confined spaces), 1910.147 (lockout/tagout),
  1910.212 (machine guarding), 1910.28 (fall protection), 1910.1200 (hazard
  communication, with the 2024 GHS Revision 7 compliance dates), 1910.119
  Appendix A (PSM threshold quantities):
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.146>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.147>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.212>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.28>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.1200>,
  <https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.119AppA>;
  OSHA State Plans (Colorado has none): <https://www.osha.gov/stateplans>
- 2021 International Fire Code §5307 as adopted by the Colorado Division of
  Fire Prevention and Control (UpCodes mirror):
  <https://up.codes/viewer/colorado/ifc-2021/chapter/53/compressed-gases>
- Denver Fire Department policy, *Carbon Dioxide (CO₂) Systems Used in
  Beverage Dispensing Applications* (IFC 5307, effective 2020-06-15: the
  5,000/15,000/30,000 ppm set points, detector height, shutoff valve,
  permits):
  <https://www.denvergov.org/content/dam/denvergov/Portals/678/documents/FPB/policydocuments/Carbon_Dioxide_(CO2)_Systems_Used_in_Beverage_Dispensing_Applications_Policy.pdf>;
  the CIRSA hazard alert that points to it:
  <https://www.cirsa.org/wp-content/uploads/2021/03/Hazard-Alert_Carbon-Dioxide-Beverage-Systems.pdf>;
  the *2025 Denver Fire Code* (June 2025), §5307.3, pp. 114–120, with the same rules:
  <https://denvergov.org/files/assets/public/v/3/community-planning-and-development/documents/ds/building-codes/2025_denver_fire_code.pdf>
- NFPA 1, *Fire Code* (2024 edition), §63.11, pp. 1-399 and 1-400, which extracts
  NFPA 55 Chapter 13 (CO₂ beverage systems):
  <https://archive.org/details/pub.cfr.nfpa.1.2024>; the scopes of CGA G-6.1 and
  G-6.5: <https://legacy.cganet.com/Publication/Details.aspx?id=G-6.1>,
  <https://legacy.cganet.com/Publication/Details.aspx?id=G-6.5>
- Standby power of gas detection: the text of IFC §916.5, and the 2 hours, in
  the Florida Building Commission's review of the code changes:
  <https://floridabuilding.org/FBC/commission/FBC_0618/Code_Mod/TC-with-Monograph/IFC/IFC-IBC-E.pdf>;
  the 2021 IFC as Colorado has it, §1203 (standby power: 2 hours, and NFPA 110) and
  §1207 (energy storage):
  <https://up.codes/viewer/colorado/ifc-2021/chapter/12/energy-systems>
- NFPA 72, *National Fire Alarm and Signaling Code* (2025 edition): 10.6.7.2.1 (24
  hours, p. 72-79), 10.6.10.3.2 (48 hours to recharge, p. 72-81), and 17.10.2 (gas
  detection, p. 72-122): <https://archive.org/details/pub.cfr.nfpa.72.2025>
- Analox, *Ax60+* CO₂ alarm, user manual P0159-800-14 (January 2017), §5.1.3, p. 10,
  the battery unit with 24 hours of standby:
  <https://files.chartindustries.com/Analox_AX60_CO2_Safety_System_Product_Manual_ws.pdf>
- ANSI/ASHRAE Addendum w to Standard 62.1-2022 (2025-09-30), Table 6-1, which it
  prints again: the outdoor-air rates and the occupant density of a manufacturing
  floor (the rest of the standard was not read):
  <https://www.ashrae.org/file%20library/technical%20resources/standards%20and%20guidelines/standards%20addenda/62_1_2022_w_20250930.pdf>
- The CO₂ supply of a filler for 100 cans a minute (1/2 in at least, 20 SCFM; a
  specification sheet):
  <https://cdn.asp.events/CLIENT_Exhibiti_030C4FB2_97AC_2262_74166DECA5FD4BAB/sites/AusPack-2022/media/libraries/documents/17248-CB100R-Filler-&-seamer-lr.pdf>;
  adiabatic flow with friction in a pipe (Penn State ME 420, lecture 33):
  <https://www.me.psu.edu/cimbala/me420/Lectures/ME420_Lecture_33.pdf>
- Denver's 2025 Building and Fire Code adoption (2025-06-13; 2024 I-codes with
  the 2021 IECC):
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Community-Planning-and-Development/Building-Codes-Policies-and-Guides/Building-and-Fire-Code-Adoption-Process>
- 7 CCR 1101-5, Colorado Boiler and Pressure Vessel Regulations: §1-6
  definitions (electric boiler; power boiler over 15 psig; Section IV at or
  under 15 psi), §1-7 scope (ASME I, IV, VIII), §2-1 inspection schedule:
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-1-6>,
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-1-7>,
  <https://www.law.cornell.edu/regulations/colorado/7-CCR-1101-5-2-1>
- Brewers Association, *Brewery Pressure-Rated Vessels FAQ* (its Maintenance and
  Engineering Subcommittee; the 15 psi limit):
  <https://www.brewersassociation.org/brewing-industry-updates/brewery-pressure-rated-vessels-faq/>
- ASME Boiler and Pressure Vessel Code, Section VIII Division 1 (1998), UG-125 to
  UG-137, reprinted with ASME's permission; UG-131(c)(3), the blowdown of a relief
  valve (PDF p. 37):
  <https://www.tubacero.com.uy/pdf/ASME%20Codes%20-%202nd%20Edition.pdf>
- Brewers Association, *Best Management Practice for the Management of Confined
  Spaces in Breweries* (2015):
  <https://www.brewersassociation.org/wp-content/uploads/2015/04/Best-Management-Practice-for-the-Management-of-Confined-Spaces-in-Breweries.pdf>
- ASHRAE Standard 15 machinery-room and detector requirements, as described
  by *ACHR News* (2023-09-06; the standard itself was not read):
  <https://achrnews.com/articles/163224-ashrae-standard-15-2022-plays-crucial-role-in-refrigerant-transition>;
  2021 International Mechanical Code as Colorado has it, §1104.2, §1105.3, and Table
  1103.1 (R-410A):
  <https://up.codes/viewer/colorado/imc-2021/chapter/11/refrigeration>
- EPA, *Leak Repair Requirements* fact sheet for the HFC Emissions Reduction
  and Reclamation rule (40 CFR 84 Subpart C; 15 lb; 2026-01-01):
  <https://www.epa.gov/system/files/documents/2026-01/er-r-fact-sheet-leak-repair-2026-01-13_1.pdf>;
  40 CFR 84.106 (leak repair; (g), when inspections apply):
  <https://www.law.cornell.edu/cfr/text/40/84.106>
- 40 CFR 84.54 (Subpart B, restrictions on new systems; (c)(5)(i), chillers for
  industrial process refrigeration from 2026-01-01):
  <https://www.law.cornell.edu/cfr/text/40/84.54>; EPA's GWP table (R-410A,
  2,088):
  <https://www.epa.gov/climate-hfcs-reduction/technology-transitions-gwp-reference-table>
- NFPA 855 as summarized by American Clean Power (2023 edition, January 2024):
  <https://in.gov/counties/white/files/ACP-NFPA-855-Safety-Explainer.pdf>; UL,
  *Understanding UL 9540A and NFPA 855* (2026 edition, Annex G.11, UL 9540A
  edition 6): <https://www.ul.com/thecodeauthority/knowledge/understanding-UL-9540A-NFPA-855>
- 40 CFR 370.10 (Tier II thresholds) and Appendix A to 40 CFR Part 355
  (extremely hazardous substances), 40 CFR 68.130 (RMP regulated substances):
  <https://www.law.cornell.edu/cfr/text/40/370.10>,
  <https://www.law.cornell.edu/cfr/text/40/appendix-A_to_part_355>,
  <https://www.law.cornell.edu/cfr/text/40/68.130>; EPA RMP overview:
  <https://www.epa.gov/rmp/risk-management-program-rmp-rule-overview>

*Environment*

- 40 CFR 403.5 (national pretreatment prohibitions):
  <https://www.law.cornell.edu/cfr/text/40/403.5>
- Metro Water Recovery, *Rules and Regulations Governing the Operation, Use,
  and Services of the System* (2026; §2 item 85 significant industrial user,
  §6.13 deleterious wastes, §6.14 prohibited discharges, §6.16 sector control
  programs, §6.18 local limits):
  <https://www.metrowaterrecovery.com/wp-content/uploads/2026/04/2026-Rules-and-Regulations-remediated.pdf>;
  its industrial pretreatment page (WDIF, permit types):
  <https://metrowaterrecovery.com/industrial-pretreatment/>
- CDPHE, general permit COR900000 (stormwater of non-extractive industry; issued
  2023-04-28, effective 2024-07-01): no-exposure certification p. 9, Sector U p. 94,
  its SIC codes p. 111. A copy in an EPA docket, because the CDPHE pages could not be
  fetched:
  <https://downloads.regulations.gov/EPA-HQ-OW-2024-0481-0074/content.pdf>
- 5 CCR 1001-5, Colorado Regulation Number 3, Part A §II (APEN thresholds,
  five-year term, exemptions):
  <https://www.law.cornell.edu/regulations/colorado/Article-5-CCR-1001-5-A-II>;
  Part B §II (permit exemptions; II.D.1.c, engines):
  <https://www.law.cornell.edu/regulations/colorado/Article-5-CCR-1001-5-B-II>
- EPA AP-42, §9.12.1, *Malt Beverages* (October 1996), Table 9.12.1-2, p. 9.12.1-9:
  <https://www.epa.gov/sites/default/files/2020-10/documents/c9s12-1.pdf>; §3.3,
  *Gasoline and Diesel Industrial Engines*, Table 3.3-1:
  <https://www.epa.gov/sites/default/files/2020-10/documents/c03s03.pdf>
- 5 CCR 1002-11, Colorado Primary Drinking Water Regulations, §11.3 (public water
  system): <https://www.law.cornell.edu/regulations/colorado/5-CCR-1002-11.3>
- 40 CFR 60.4211(f) (emergency engine hours):
  <https://www.law.cornell.edu/cfr/text/40/60.4211>

*Electrical, DER, and energy*

- Colorado State Electrical Board, 2026 NEC effective 2026-08-01 (DORA
  bulletin, 2026-09-29):
  <https://content.govdelivery.com/accounts/CODORA/bulletins/42d1c89>; the 2023
  NEC before it, effective 2023-08-01:
  <https://content.govdelivery.com/accounts/CODORA/bulletins/367d589>; Denver
  enforces the 2026 edition unamended:
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Community-Planning-and-Development/Building-Codes-Policies-and-Guides>
- NFPA 110 Chapter 8 as summarized by the Minnesota Department of Health,
  *Inspection and Testing of Emergency Generators* (2010 edition; rev. June
  2024): <https://www.health.mn.gov/facilities/regulation/engineering/lscgensets24.pdf>;
  8.4.1 and 8.4.2 in NFPA's first revisions for the 2022 edition (pp. 1 and 20):
  <https://docinfofiles.nfpa.org/files/AboutTheCodes/110/110_A2021_EPS_AAA_FD_FRStatements.pdf>
- C.R.S. 40-2-124(1)(a)(VIII) (retail distributed generation up to 200 % of the
  expected annual consumption):
  <https://colorado.public.law/statutes/crs_40-2-124>
- Colorado PUC Rules Regulating Electric Utilities, 4 CCR 723-3: Rule 3664
  (net metering, 120 %; 200 % for a multi-unit property), 3853 (interconnection
  levels; Level 1 at 25 kW),
  3855 (Level 2 fast track limits), 3857 (certification codes and standards):
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3664>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3853>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3855>,
  <https://www.law.cornell.edu/regulations/colorado/4-CCR-723-3-3857>
- UL 1741 Supplement SB and IEEE 1547.1-2020, *pv magazine USA* (2022-03-31):
  <https://pv-magazine-usa.com/2022/03/31/evolving-requirements-in-the-solar-storage-industry/>
- NERC, *Bulk Electric System Definition Reference Document* (the BES
  definition, Inclusions I1–I5, Exclusions E1–E4):
  <https://www.nerc.com/pa/RAPA/BES%20DL/bes_phase2_reference_document_20140325_final_clean.pdf>
- Energize Denver: the hub page (5,000 sq ft threshold, the two size classes,
  rules adopted August 2026), the policy timeline (Ordinance 21-1310 passed
  2021-11-22; rules V5 April 2025, V6 August 2026), and a 2022 client alert
  (25,000 sq ft benchmarking by June 1 in Portfolio Manager):
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Climate-Action-Sustainability-Resiliency/High-Performance-Buildings-and-Homes/Energize-Denver-Hub>,
  <https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Climate-Action-Sustainability-and-Resiliency/Denver-Climate-Regulations/Energize-Denver-Building-Performance-Policy/Energize-Denver-Policy-Timeline>,
  <https://chambers.com/articles/client-alert-energize-denver-building-performance-requirements>
- C.R.S. 25-7-142 (Building Performance Colorado; "covered building"):
  <https://colorado.public.law/statutes/crs_25-7-142>

*Building automation*

- 2021 International Energy Conservation Code as Colorado has it, C403.4.2,
  C403.5, C403.5.3.3, and C403.7.1:
  <https://up.codes/viewer/colorado/iecc-2021/chapter/CE_4/ce-commercial-energy-efficiency>
- ANSI/ASHRAE 135-2024 published (bacnet.org, 2024-12-31):
  <https://bacnet.org/news/ansi-ashrae-135-2024-now-published/>; the SSPC 135
  IT Working Group whitepaper *BACnet Secure Connect* (2018):
  <https://cdn.chipkin.com/assets/uploads/2022/Feb/BACnet-SC-Whitepaper-v10_Final_20180710_21-17-31-26.pdf>;
  Standard 223P first public review (bacnet.org, 2024-03-22):
  <https://bacnet.org/news/first-advisory-public-review/>
- Pritoni et al., *Digital and Interoperable: The future of building
  automation is on the horizon* (LBNL, 2024; Guideline 36-2018 and the 2021
  plant sequences, Standard 135 updated in 2024):
  <https://escholarship.org/content/qt191333wd/qt191333wd.pdf>

*ICS cybersecurity*

- IEC 62443-2-4:2023 (Edition 2.0, 2023-12-15): <https://webstore.iec.ch/en/publication/67631>
- NIST Cybersecurity Framework 2.0: <https://www.nist.gov/cyberframework>
- CISA Cross-Sector Cybersecurity Performance Goals 2.0 (released 2025-12-10):
  <https://www.cisa.gov/cybersecurity-performance-goals-2-0-cpg-2-0>,
  <https://content.govdelivery.com/accounts/USDHSCISA/bulletins/3ff7850>
- CISA, FBI, EPA, DOE, *Primary Mitigations to Reduce Cyber Threats to
  Operational Technology* (2025-05-06):
  <https://www.cisa.gov/resources-tools/resources/primary-mitigations-reduce-cyber-threats-operational-technology>
- CISA alert on the NSA/CISA *Selecting and Hardening Standards-based Remote
  Access VPN Solutions* (2021-09-28):
  <https://www.cisa.gov/news-events/alerts/2021/09/28/cisa-and-nsa-release-guidance-selecting-and-hardening-vpns>
- CISA, CIRCIA status (NPRM 2024-04-04):
  <https://www.cisa.gov/topics/cyber-threats-and-advisories/information-sharing/cyber-incident-reporting-critical-infrastructure-act-2022-circia>;
  the final rule at the Office of Information and Regulatory Affairs since
  2026-10-01 (*Inside Privacy*, 2026-10-08):
  <https://www.insideprivacy.com/critical-infrastructure/cisa-submits-final-circia-rule-for-omb-review/>;
  no final rule under its number, 1670-AA04, in the *Federal Register* on 2026-12-25:
  <https://www.federalregister.gov/api/v1/documents.json?conditions%5Bregulation_id_number%5D=1670-AA04>
- Food and Agriculture ISAC: <https://www.foodandag-isac.org/>
- Colorado Privacy Act applicability, C.R.S. 6-1-1304:
  <https://colorado.public.law/statutes/crs_6-1-1304>
- PCI Security Standards Council document library (PCI DSS v4.0.1):
  <https://www.pcisecuritystandards.org/document_library/>
- NIST SP 800-92 Rev. 1 (initial public draft, 2023-10-11):
  <https://csrc.nist.gov/pubs/sp/800/92/r1/ipd>; OMB M-21-31 (2021-08-27):
  <https://www.whitehouse.gov/wp-content/uploads/2021/08/M-21-31-Improving-the-Federal-Governments-Investigative-and-Remediation-Capabilities-Related-to-Cybersecurity-Incidents.pdf>

*Weights and measures*

- NIST Handbook 133, *Checking the Net Contents of Packaged Goods* (2026
  edition; Appendix A Table 2-6, MAVs for packages labeled by liquid volume):
  <https://www.nist.gov/pml/owm/nist-handbook-133-current-edition>,
  <https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=960914>

### 21.4 Brewery automation case studies and practice

- Stone Brewing SCADA, HMI, and MES upgrade (Inductive Automation):
  <https://inductiveautomation.com/resources/customerproject/improved-scada-hmi-and-mes-for-ninthlargest-craft-brewer-in-united-states>
- Big and small brewers' automation upgrades, including Lakefront packaging
  (*Food Engineering*):
  <https://www.foodengineeringmag.com/articles/102294-big-and-small-brewers-launch-automation-upgrades>
- AutomationDirect, "Automation Helps Turn Homebrewer into Brewhouse" (cellar
  automation at 26° Brewing; its site asks for a sign-in now)
- Brewery electrical planning reference points:
  <https://brewsnews.com.au/planning-brewhouse-utilities-your-brewery-electrical-requirements>
- Ampco ROLEC, *DH90 and DH250 Dry Hop Induction* manual M-029 Rev. G (January 2025):
  3 minutes of purge for the DH90 (Step 2, p. 12), up to 110 lb of pellets (p. 4), a
  23 gal chamber (p. 9): <https://ampcopumps.com/wp-content/uploads/2020/12/DH90_250-25.pdf>
- Meheen, *M4 & M6 Bottle Filling Machine* operating manual, "R" series
  (2014-12-10): 25 psi of CO₂ at the machine (PDF pp. 9 and 21), and 95 to 100 psi of
  air (p. 3): <https://drinkrangercreek.com/s/M4-M6_R_Series-Manual.pdf>; Wild Goose
  Filling, Meheen data sheet, p. 2 (90 psi of air, CO₂ at 40 psi):
  <https://middleby-cdn.com/specsheets/WGF%20Spec%20Sheet_Meheen_Digital.pdf>
- American Beer Equipment, *LinCan* data sheet, p. 1 (at least 90 psi of air):
  <https://f.machineryhost.com/32fbdb033282386331afc82ecbe92b0c/A.B.E.%20LinCan%20Data%20Sheet.pdf>
- Keg washers: Premier Stainless, *User Guide KW-SA-1V-CS* (2019), p. 19 (air never
  below 60 psi): <https://www.premierstainless.com/wp-content/uploads/2019/06/2019-User-Guide-KW-SA-1V-CS.pdf>,
  and its manual of May 2007 (a 23 gal detergent tank, p. 4): <http://www.chickencake.com/files/Premiere%20Keg%20Washer.pdf>;
  Lawson Kegs, three-head washer, p. 2 (a 20 gal caustic tank, CO₂ at 60 psi):
  <https://lawsonkegs.com/wp-content/uploads/2020/02/LawsonKegs-keg-washers-3HeadSemiAutomatic.pdf>;
  Ss Brewtech, keg washer cut sheet, p. 1 (15 gal reservoirs): <https://ssbrewtech.zendesk.com/hc/en-us/article_attachments/115001893383/keg_washer_cut_sheet.pdf>
- CIP skids: DME (three tanks of 75 gal):
  <https://dme.ca/beer/supporting-equipment/clean-in-place/>; Brewmation (40 gal of
  caustic for tanks of 10 to 20 bbl): <https://www.brewmation.com/brewing/cip>
- Glycol chiller sizing calculator (crash and holding loads):
  <https://www.thermalcare.com/resource-center/calculators/brewery-calculator>
- Brewers Association, *Water and Wastewater: Treatment/Volume Reduction
  Manual* (effluent characteristics, pH equalization, side-streaming; read
  2026-11-09 for [§18A](#18a-regulatory-and-standards-context)):
  <https://cdn.brewersassociation.org/wp-content/uploads/2017/05/Sustainability_Water_Wastewater.pdf>
- ANSI/ISA-18.2-2016, ANSI/ISA-101.01-2015, and ANSI/ISA-88.00.01-2010, as
  listed current by the standards distributors (NSAI, Intertek Inform):
  <https://shop.standards.ie/en-ie/standards/ansi-isa-18-2-2016-575481_saig_isa_isa_1316941>,
  <https://www.intertekinform.com/en-au/standards/ansi-isa-101-01-2015-575556_saig_isa_isa_1317095/>,
  <https://shop.standards.ie/en-ie/standards/isa-88-00-01-2010-575491_saig_isa_isa_1316961>

### 21.5 Software and platforms

- phēnix: <https://github.com/sandialabs/sceptre-phenix>, docs
  <https://phenix.sceptre.dev/latest>; apps:
  <https://github.com/sandialabs/sceptre-phenix-apps>; images:
  <https://github.com/sandialabs/sceptre-phenix-images>; bennu:
  <https://github.com/sandialabs/sceptre-bennu>
- ot-sim: <https://github.com/patsec/ot-sim>, docs <https://ot-sim.patsec.dev>
- FUXA: <https://github.com/frangoteam/FUXA>, <https://frangoteam.org/>,
  <https://deepwiki.com/frangoteam/FUXA>
- OpenPLC: v4 runtime <https://github.com/Autonomy-Logic/openplc-runtime>
  (its README documents the REST API on HTTPS 8443, the plugin system, and
  the GPL-3.0/commercial dual license; `autonomylogic.com/docs` now redirects
  to the Autonomy Edge cloud documentation, which does not cover the
  runtime); v3 (archived) <https://github.com/thiagoralves/OpenPLC_v3>;
  strucpp (compiler for v4 programs) <https://github.com/Autonomy-Logic/strucpp>
- HELICS: <https://github.com/GMLC-TDC/HELICS>, <https://github.com/GMLC-TDC/pyhelics>;
  configuration options reference (`real_time`, `rt_lag` and `rt_lead`,
  default 0.2 s, `period`), the settings `federate.run` uses (§9.2):
  <https://docs.helics.org/en/main/references/configuration_options_reference.html>
- OpenDSSDirect.py: <https://github.com/dss-extensions/OpenDSSDirect.py>;
  pandapower: <https://github.com/e2nIEE/pandapower>
- SimPy: <https://gitlab.com/team-simpy/simpy>; PackMLpy:
  <https://pypi.org/project/packmlpy/>
- CoolProp: <https://github.com/CoolProp/CoolProp>; CalebBell `ht`:
  <https://github.com/CalebBell/ht>; pvlib:
  <https://github.com/pvlib/pvlib-python>
- Brewtarget: <https://github.com/Brewtarget/brewtarget>; brewday:
  <https://github.com/chrisgilmerproj/brewday>
- phenix PR #130, a `serial` app with QEMU socket serial devices bridged by a
  host `socat` (draft, `activeshadow:serial-app`), tested in the `serial` spike
  (§15.2, §19): <https://github.com/sandialabs/sceptre-phenix/pull/130>;
  socat: <http://www.dest-unreach.org/socat/>
- node-bacnet, the BACnet driver FUXA 1.3.5 installs (0.2.4), read in the
  `bbmd` spike (§8.1, §10.4): <https://www.npmjs.com/package/node-bacnet>
- BACpypes3: <https://github.com/JoelBender/BACpypes3>, docs
  <https://bacpypes3.readthedocs.io/>; its `SimpleArgumentParser`
  (`--address` with a prefix, `--bbmd` taking the BDT list, `--foreign`),
  which `cm_bbmd.py` drives (§16):
  <https://github.com/JoelBender/BACpypes3/blob/main/bacpypes3/argparse.py>;
  BAC0: <https://github.com/ChristianTremblay/BAC0>
- BACnet/IP broadcast management (BBMD, BDT, foreign devices): ASHRAE 135
  Annex J; "Building Wide-Area Networks With BACnet, Part 2":
  <https://bacnet.org/wp-content/uploads/sites/4/2022/06/Building-Wide-Area-Networks-With-BACnet-Part-2.pdf>
- BOPTEST: <https://github.com/ibpsa/project1-boptest>; EnergyPlus:
  <https://github.com/NatLabRockies/EnergyPlus>; Alfalfa:
  <https://github.com/NatLabRockies/alfalfa>; Modelica Buildings:
  <https://github.com/lbl-srg/modelica-buildings>; FMPy:
  <https://github.com/CATIA-Systems/FMPy>; TESP:
  <https://github.com/pnnl/tesp>
- Malcolm: <https://github.com/cisagov/Malcolm>, docs
  <https://malcolm.fyi/docs/>, system requirements (8 cores and 24 GB
  minimum, 16+ cores and 32+ GB recommended; §11)
  <https://malcolm.fyi/docs/system-requirements.html>, supported protocols
  <https://malcolm.fyi/docs/protocols.html>; ICSNPP:
  <https://github.com/cisagov/ICSNPP>; Zeek: <https://github.com/zeek/zeek>;
  Suricata: <https://github.com/OISF/suricata>; Arkime:
  <https://github.com/arkime/arkime>; Wazuh: <https://github.com/wazuh/wazuh>
- InfluxDB: <https://github.com/influxdata/influxdb>; Telegraf:
  <https://github.com/influxdata/telegraf>; Grafana:
  <https://github.com/grafana/grafana>; Mosquitto:
  <https://github.com/eclipse-mosquitto/mosquitto>
- VyOS: <https://github.com/vyos/vyos-1x>; vyos-build T9547, rolling images
  reported as 1.5 (fixed by vyos-build PR 1341, 2026-10-31):
  <https://vyos.dev/T9547>; WireGuard:
  <https://www.wireguard.com/>; Apache Guacamole:
  <https://guacamole.apache.org/>; its Docker image manual (the reverse
  proxy variables `REMOTE_IP_VALVE_ENABLED` and `REMOTE_IP_VALVE_INTERNAL_PROXIES`
  that `topology/phenix-injects/guacamole/docker-compose.yml` sets):
  <https://guacamole.apache.org/doc/gug/guacamole-docker.html>; the TOTP
  extension (`TOTP_ENABLED`, `TOTP_ISSUER`; 6 digits, 30 s, SHA-1 by
  default, which `cm_vendor_session.py` matches):
  <https://guacamole.apache.org/doc/gug/totp-auth.html>; the PostgreSQL
  backend's `POSTGRESQL_*` variables:
  <https://guacamole.apache.org/doc/gug/postgresql-auth.html>
- Repository tooling: prek <https://prek.j178.dev>; check-jsonschema
  <https://github.com/python-jsonschema/check-jsonschema>; the sceptre-phenix
  JSON Schemas at the pinned commit
  <https://github.com/sandialabs/sceptre-phenix/tree/5667edf8ff2a599cbdb80fc332ba1aaba309c3c4/schemas>;
  hadolint <https://github.com/hadolint/hadolint>; dclint
  <https://github.com/docker-compose-linter/docker-compose-linter>;
  `systemd-analyze`
  <https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html>;
  Pydantic <https://docs.pydantic.dev/latest/>

### 21.6 Prior art (ICS ranges and testbeds)

- GRFICSv3 (OpenPLC remote-I/O pattern and unattended provisioning):
  <https://github.com/Fortiphyd/GRFICSv3>
- rsb-lab (MIT brewery ICS lab; review its ST programs and FUXA screens
  before reuse): <https://github.com/0xC00BE/rsb-lab>
- ICSSIM (bottle-filling example): <https://github.com/AlirezaDehlaghi/ICSSIM>
- libremfg PackML-MQTT-Simulator:
  <https://github.com/libremfg/PackML-MQTT-Simulator>
- Beckhoff PackML PLC example (MIT):
  <https://github.com/Beckhoff-USA-Community/PackML_PLC_Example>
- MITRE caldera-ot (future attach point): <https://github.com/mitre/caldera-ot>
- Excluded for licensing:
  - Labshock (non-commercial): <https://github.com/zakharb/labshock>
  - Security Onion (Elastic License 2.0):
    <https://github.com/Security-Onion-Solutions/securityonion>
  - EMQX (BSL): <https://www.emqx.com/en/content/license-faq>

### 21.7 Threat context (brewery cyber incidents)

- Molson Coors (March 2021) and an industry history:
  <https://www.americancraftbeer.com/?p=127820>
- Duvel Moortgat (March 2024):
  <https://www.vrt.be/vrtnws/en/2024/03/06/cyber-attack-brings-production-at-duvel-moortgat-breweries-to-a/>,
  <https://www.bleepingcomputer.com/news/security/duvel-says-it-has-more-than-enough-beer-after-ransomware-attack/>
- Asahi (September–October 2025):
  <https://www.bloomberg.com/news/articles/2025-10-03/asahi-warns-of-data-loss-in-attack-that-crippled-beer-plants>

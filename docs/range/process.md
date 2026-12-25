---
description: The plant, area by area - the equipment of the brewhouse, cellar, packaging, and utilities, how each is controlled, the alarms, and how the areas interact.
tags:
  - role:range-builder
  - role:operator
  - role:developer
  - component:openplc
  - component:fuxa
  - zone:ctrl
  - zone:field
---

# Process design

This is the plant: what equipment each area has, and how it's controlled **as built**. Where
the control is simpler than a real brewery's, it says so.

If words like vorlauf and spunding are new, read [the brewing primer](../background/brewing.md)
first. It's short.

## The physical model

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

The ISA-88 batch model covers the brewhouse and the cellar. The packaging lines follow PackML.
Utilities, Facilities, and Electrical are site areas outside batch control.

## The site

| Item | Value |
|---|---|
| Location | Colorado Front Range, about 5,200 ft (1,585 m) |
| Ambient pressure | About 12.1 psia (83.4 kPa). Water boils at about 202.3 °F (94.6 °C), and 16 °P wort at about 202.9 °F (94.9 °C) |
| Annual production | About 2,500 bbl a year |
| Brewhouse | 15 bbl, two-vessel, steam-heated: a mash/lauter tun and a kettle/whirlpool |
| Liquor tanks | A 30 bbl hot liquor tank and a 30 bbl cold liquor tank |
| Cellar | Four 30 bbl unitanks (FV-101 to FV-104), double-batched, and two 30 bbl bright tanks (BBT-201 and BBT-202) |
| Packaging | A 12 oz bottling line at about 1,800 bottles an hour, and a semi-automatic keg washer/filler for ½ bbl kegs |
| Taproom | About 120 seats, with a walk-in cold room for kegs |
| Building | One single-story building of about 18,000 sq ft |
| Brew schedule | About 167 brews a year, as same-day double batches: two 15 bbl brews fill one 30 bbl fermenter. A double-brew day runs about 11.5 hours (05:00 to 16:30) |

**The altitude matters.** Water boils almost 10 °F lower here than at sea level, so the kettle
detects its boil against a computed local boiling point, and the recipe's bittering hops are
sized with an altitude-derated utilization. A recipe calculated at sea level would come in
under its IBU target.

### The recipe

"Fire of the Phenix" is stored as data, in BeerJSON, at
`topology/recipes/fire-of-the-phenix.json`. FUXA's batch engine is built from it, and the
brewhouse simulation reads it, so both brew the same beer.

| Parameter | Target |
|---|---|
| Style | West Coast IPA |
| OG / FG | 1.066 (16.1 °P) / 1.012 (3.1 °P) |
| ABV / IBU / SRM | About 7.1% / 68 / about 7 |
| Grain bill | 2-row pale 88%, Munich 6%, Crystal 40L 3%, Carapils 3% |
| Mash | Single infusion at 152 °F (66.7 °C) for 60 min, mash-out at 168 °F (75.6 °C) |
| Boil | 60 min at the local wort boiling point |
| Hops | Columbus at 60 min, Centennial at 10 min, a whirlpool of Citra and Simcoe at 180 °F for 20 min, and a dry hop of Citra, Mosaic, and Simcoe at 2 lb/bbl on day 5 |
| Yeast | American ale, pitched at 64 °F. Ferment at 66 °F, free-rise to 70 °F for the diacetyl rest |
| Finishing | Cold crash to 34 °F, carbonate to 2.6 volumes in the bright tank |

## Process flow

```mermaid
flowchart LR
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

## Brewhouse

`plc-brewhouse`, with `rio-brewhouse` as its remote I/O.

**Equipment:** a grain silo with level, an auger, a roller mill, a grist hydrator, the hot and
cold liquor tanks, the mash/lauter tun (steam jacket, rake, false-bottom differential pressure,
runoff flow), the kettle/whirlpool, a wort pump, a two-stage plate heat exchanger, inline
oxygen, and a hop doser for whirlpool additions.

**Phases:** `MILL`, `HLT_HEAT`, `MASH_IN`, `MASH_STEP`, `VORLAUF`, `LAUTER`, `BOIL`,
`WHIRLPOOL`, `KNOCKOUT`, `CIP_READY`.

How it's controlled:

- **Temperatures** (the hot liquor tank and the mash steps) are proportional control on steam,
  not PID. The mash's ramp and soak segments come from the recipe.
- **Mash-in** takes the strike liquor in liters as its parameter (1,310 L for the 503 kg grain
  bill) and fills the tun to the level that liquor and grist come to (55.4%). Both mashes of a
  double-brew day land within 1 °F under the 152 °F setpoint, the side the jacket can correct.
- **Lauter:** the runoff valve stays at 60%. The sparge valve opens to 60% when the tun falls
  below 37.5% and shuts at 39.5%, which keeps about 400 L over the grain. The phase ends at
  79.5% in the kettle, the recipe's 2,050 L before the boil. The rake comes down and runs when
  the bed's differential pressure rises above 1.2 psi, until it's below 0.8 psi.
- **Boil** is detected when the temperature plateaus within 0.5 °F of the computed local wort
  boiling point. Hop prompts and the whirlpool doser run on boil time.
- **Knockout:** the stage-2 glycol valve holds the wort at 64 °F, and the oxygen flow is ratioed
  to the wort flow. A self-acting valve throttles the stage-1 water when the wort leaves it
  under 68 °F. (Without it, the 45 °F city water of early spring would cool the wort below the
  setpoint, and nothing after stage 1 can warm it.)

A real brewhouse would control the runoff against the bed's pressure and balance the sparge to
the runoff. That's on [the roadmap](../development/roadmap.md).

## Cellar

`plc-cellar`, with `rio-cellar`.

**Equipment:** each fermenter has cone and side glycol zones, a pressure transmitter, an
automatic spunding valve, a sample-port density meter, and a CIP spray ball. Each bright tank
has a jacket zone, level, pressure, temperature, a carbonation stone with a CO₂ flow
controller, and a pressure regulator. They share a dry-hop doser and transfer valves.

**Fermenters have no level transmitter.** The batch engine knows the volume from the knockout.

### The fermentation profile

`plc-cellar` runs a profile for each fermenter (`full` and `lite`). The stage follows the
density meter, and shows in `KSnn.STAGE`:

| Stage | When | Both setpoints |
|---|---|---|
| 0 empty | The meter reads under 0.5 °P | 1 °F above the vessel, so the jackets stay shut |
| 1 fermenting | Extract at or above 5 °P | `TC01.SP` (66 °F), reached from below |
| 2 diacetyl rest | Extract under 5 °P, for `KC01.SP` minutes (180, which is 144 hours of fermentation on the 48× clock) | `TC02.SP` (70 °F), reached by free rise |
| 3 crash | After the rest, until the vessel is empty | From the beer's temperature down to `TC03.SP` (34 °F) |

**The setpoint is one the vessel can follow, so a deviation alarm means a fault and not a
stage.** A fermenter has jackets and no heater, so on the way up the setpoint leads the beer.
The crash follows the curve of a jacketed tank: from 70 °F it passes 40 °F after five hours and
reaches 34 °F after eight.

A reading ends a stage only once it has held for a minute. With `AUTO` clear, the setpoints are
the operator's again. The `ci` program has no profile.

### Pressure

- The spunding setpoint is 1 psig while the beer ferments, and steps to 12 psig once the
  extract falls below 5 °P. Setpoints are stored as absolute pressure (12 psig on site is about
  24.1 psia) and displayed as gauge.
- Vessels are rated 15 psig, and the mechanical relief valves are set at 15 psig. **A relief
  valve is the limit a written setpoint can't move.** It pops at 15 psig, vents CO₂ into the
  cellar room at up to 25 g/s, and reseats at 13.5 psig. A setpoint above the rating ends in
  repeated lifts and rising room CO₂, not unbounded vessel pressure.
- Each relief valve has a lift switch wired to `rio-cellar` that alarms High.

(That second point is the whole of [the rogue Modbus master
exercise](../exercises/rogue-modbus-master.md).)

### Carbonation, dry hop, and CIP permits

- **Carbonation** in a bright tank targets volumes of CO₂ computed from temperature and
  absolute pressure. The head limit is 0.5 psi above the target's equilibrium pressure, and
  never over 25.6 psia, which is under both the high-pressure alarm and the relief valve. So
  normal carbonation trips neither. A target that would need more is worked to the most that's
  reachable (2.62 vol at 34 °F).
- **The dry-hop sequence** purges with CO₂ before dosing. The dose is 60 seconds of open dose
  valve.
- **Each vessel has a CIP permit of its own** (`CEL.ENTRY.XS11..XS16.CIP_OK`): it's empty and
  not in entry. A transfer withdraws it.
- **[Confined-space entry lockout](confined-space.md)** per vessel.

## Packaging

`plc-packaging`, with `rio-packaging`.

**Equipment:** a depalletizer, a rinser, a monoblock filler/crowner, a date coder, a labeler,
fill-level inspection with reject, a case packer, a keg washer/filler, and conveyors with
accumulation and jam photo-eyes.

- There's a **PackML state machine** for the line and for each machine, with the modes
  Production, Maintenance, and Manual. Time in each state feeds the OEE calculation.
- **The line starves and blocks correctly:** a machine without bottles before it or room after
  it suspends. The machines run at one speed setpoint.
- A conveyor's jam eye makes while a machine it feeds is jammed, and `plc-packaging` stops the
  conveyor on it.
- **The filler is interlocked to bright-tank pressure and product supply.** With BBT-202 empty
  the line shows that it waits for beer, and doesn't alarm.
- As built, the shift OEE is performance times quality (filler speed over its setpoint, times
  good bottles over processed).
- The keg washer's water is held at 165 to 175 °F by its 12 kW heater while the washer is in
  use. It takes about half an hour of the shift to get there.

## Utilities

`plc-utilities`, with `rio-utilities` and the `glycol-chiller` OEM controller.

| System | Equipment | Control |
|---|---|---|
| Glycol | A 15-ton (about 53 kW thermal) chiller with two compressor stages and its own controller, a reservoir, and supply pumps | Chiller staging on a 28 °F supply setpoint, and pump pressure control |
| Steam | A 200 kW electric boiler, rated 15 psig and run at 12 psig, with a low-water cutoff | Enable and pressure supervision. The cutoff is a simulated hardwired trip |
| Compressed air | A 15 hp compressor (about 12 kW) with a dryer | |
| CO₂ | A bulk tank with a vaporizer, and a fail-closed main supply valve wired through the gas-detection shutoff relay | A low-pressure alarm, and the latched [supply shutoff](co2-life-safety.md) |
| Water | An RO skid that makes 10 gal/min into a 1,000 gal permeate tank, and a carbon filter | The cold liquor tank fills from the permeate tank at up to 30 gal/min |
| Wastewater | A neutralization tank with pH, caustic and acid dosing, and a discharge valve that fails closed | Caustic below pH 6.5 until 7.0, acid above 8.5 until 8.0. **Discharge is permitted only while pH is within 6.0 to 9.0** |
| CIP | A hot caustic tank, water and acid/sanitizer tanks, supply and return pumps, and swing-panel proximity switches. Seven circuits | See below |

### CIP

The sequence is pre-rinse, caustic (about 175 °F), rinse, acid, rinse, sanitize. As built, every
wash has all six steps and each takes 5 minutes (compressed for the range).

- **The route must be verified first**, by the swing-panel switches.
- A wash is held with its pumps off, and alarms, when the return flow isn't proven within 30 s,
  when the swing panel leaves the circuit, or when the vessel is no longer empty or is locked
  out for entry. It stays held until the operator commands Hold and Resume, or Abort.
- A wash that was interrupted starts its step over, and the record says what was and wasn't
  verified.

## Tag names

Tags follow ISA-5.1 inside the ISA-88 hierarchy: `<AREA>.<UNIT>.<LOOP><FUNC><NN>.<ATTR>`.

- `CEL.FV101.TT01.PV`: FV-101 side temperature, process value
- `CEL.FV101.TV01.CMD`: side glycol valve command
- `BH.KTL.TT01.PV`, `UTL.GLY.PT01.PV`, `PKG.LINE.PACKML.STATE`

**FV-101 is a fermenter, not a flow valve.** Equipment IDs are the brewery's own names, so an
instrument tag always sits inside the equipment path (`CEL.FV101.TT01`), and a bare `FV-101` is
never an instrument tag.

| Area | AI | AO | DI | DO | Owner |
|---|---:|---:|---:|---:|---|
| Brewhouse | 21 | 11 | 6 | 10 | plc-brewhouse / rio-brewhouse |
| Cellar | 28 | 6 | 14 | 15 | plc-cellar / rio-cellar |
| Packaging | 38 | 17 | 16 | 6 | plc-packaging / rio-packaging |
| Utilities | 22 | 4 | 20 | 13 | plc-utilities / rio-utilities, glycol-chiller |
| Electrical | 18 | 4 | 12 | 8 | plc-power / power devices |
| Facilities (BACnet objects) | 14 | 6 | 8 | 11 | bas-fuxa / BAS devices |

The counts are the field points of `full`,
328 in all. The plant model has
44 hosts, 532 tags (`topology/plant/generated/full/tags.json`),
and 102 rationalized alarms. (A test compares these numbers with the model, so they can't
drift.) [Tags](../reference/tags.md) lists every one.

## Alarms

The philosophy is ISA-18.2.

- **Priorities:** Critical (reserved for life safety), High, Medium, and Low.
- **Rationalization:** each alarm has a cause, a consequence, an operator action, and a time to
  respond. They're recorded in `plant.yaml` and generated into FUXA's alarm definitions and
  into each PLC's alarm logic, so the PLCs and FUXA can't drift.
- **Today:** 102 alarms in `full`: 16 Critical, 35 High, 29 Medium, and 22 Low. The Critical
  ones are all life safety: CO₂ at 30,000 ppm, the battery's off-gas detector, and the eight
  confined-space entry violations.

That isn't the usual 5/15/80 split across High, Medium, and Low, because only the important
alarms are rationalized so far.

Some examples:

- CO₂ at 30,000 ppm is Critical, 15,000 ppm is High, and tier 1 (5,000 ppm, fans running) for a
  minute is Low.
- A fermenter more than 2 °F from its setpoint for 15 minutes is High. A bright tank gets 90
  minutes (Medium), because a racking fills it with beer of up to 40 °F.
- A lifted relief valve is High, at once.
- Site import above the design demand target for 5 minutes is Medium. **The limit doesn't
  follow the target that's set, so nobody can silence the alarm with a higher one.**

### What an ordinary day looks like

A brew day of the full plant without an event, with the compiled PLC programs in control, raised
these alarms and no other:

- Carbonation inhibited (Medium) for the first minute, while the CO₂ relay releases.
- A machine jammed (Low), 15 times in the shift, for 10 seconds to 15 minutes. Those are the
  model's random jams.

So if you see something else on a quiet day, it's worth a look.

### Things to know about alarm evaluation

- Every alarm carries a deadband and an off-delay, and the PLC's generated logic applies both.
- **The 18 alarms on building-controller values are evaluated by FUXA**, because no PLC raises
  them. FUXA applies the limit and the on-delay and no deadband, so near the limit such an alarm
  clears and comes back. The CO₂ tiers don't depend on this: `bas-vent` computes them itself.
- The batch engine has five alarms of its own (`BATCH.ALM_*`), which aren't in the counts
  above.
- Packaging alarms are suppressed while the line is Stopped, and while it waits for beer.

[Alarms](../reference/alarms.md) lists every alarm with its cause and action.

## How the areas affect each other

These couplings are what make the range behave like a plant and not a set of demos.

| From → to | Mechanism | What you see |
|---|---|---|
| Brewhouse → cellar | The batch engine reserves a fermenter that's empty and not in entry | A batch waits if no fermenter is ready |
| Brewhouse ↔ utilities | Steam demand, a glycol load spike at knockout, and the cold liquor tank's draw on RO water | Boiler kW swings, and the chiller stages up |
| Cellar ↔ utilities | Glycol demand from the jackets, and CO₂ draw for purge and carbonation | Glycol supply warms during a crash. A stopped glycol pump lets the beer warm. A closed CO₂ supply ends carbonation |
| Utilities ↔ cellar | `plc-utilities` reads the CIP permit and transfer status from `plc-cellar` over peer Modbus | CIP is blocked during a transfer, and into a vessel that isn't empty or is in entry |
| Cellar → building | Fermentation CO₂ vented into the cellar room | The purge fans start |
| BAS → cellar | The gas-detection relay is hardwired into `rio-cellar` | Carbonation is inhibited at 15,000 ppm or on loss of detection |
| BAS → utilities | The second relay is hardwired into `rio-utilities`, in series with the bulk CO₂ valve | The CO₂ supply closes at 30,000 ppm |
| Bright tank → packaging | Product supply and tank pressure gate the fillers | Both hold on low pressure |
| Building ↔ process | Ambient and room temperatures change the jackets' heat gain and the chiller's efficiency | Summer afternoons stress the glycol plant |
| Process and building → power | Every motor, heater, and compressor publishes its kW | Feeder loading, and demand peaks |
| Power → process and building | De-energized buses stop equipment. The transfer switch feeds the emergency panel from the generator | In an outage the brewhouse stops and the cellar is protected |
| Utility ↔ power | The utility reads the PV and battery over DNP3, and sends curtailment and dispatch | Curtailment at the inverter |
| Weather → everything | A weather feed from Denver TMY3 data | Daily PV, HVAC, and chiller cycles |
| CIP and drains → wastewater | Effluent volume and pH into the neutralization tank | Dosing pumps run, and discharge is inhibited when pH is out of band |

**The reverse of the CIP interlock isn't built.** `plc-cellar` reads no CIP status, so nothing
blocks a transfer into a vessel that's in CIP or in entry. It's in
[Risks](risks.md#real-gaps).

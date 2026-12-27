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
| Packaging | A 12 oz bottling line at about 1,800 bottles an hour (about 5.4 bbl an hour), and a semi-automatic two-station keg washer/filler at 20 kegs an hour (½ bbl kegs, 10 bbl an hour). A shift packages one bright tank, about 28 bbl: 4,800 bottles (14.5 bbl) in 2 h 40 min and 27 kegs (13.5 bbl) in 1 h 21 min, and jams on top of that |
| Packaging plan | One packaging shift for each double-brew day, half of the beer in bottles and half in kegs. The half is a choice, made to have work for the bottling line: small craft breweries sell more on draught, 78 % at the median brewery of a Brewers Association survey ([Sources](../reference/sources.md#open-data)) |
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
controller, and a pressure regulator.

Each fermenter also has a knockout inlet valve with a limit switch, and a key switch that the
crew turns when the vessel is cleaned (`CEL.KO`). The vessels share:

- A dry-hop doser (a CO₂-purged hop port) with a manifold of one valve per fermenter
  (`CEL.DHS`).
- A transfer pump whose starter has a permissive relay in series, and a transfer panel with a
  proximity switch on each port (`CEL.ROUTE`).
- A second contact on each cellar position of the CIP swing panel, energized while the CIP line
  is off the vessel (`CEL.VSL.ZSnn.CLEAR`).

All of these are wired to `rio-cellar`, in `full` and `lite`.

**Fermenters have no level transmitter.** The batch engine knows the volume from the knockout.
So `plc-cellar` can't tell a full fermenter that ferments from a half-full one: the batch
engine counts the brews, and an operator who selects a fermenter by hand has to know.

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

### Empty, and ready for wort

**Empty** (`CEL.VSL.XSnn.EMPTY`) is one rule for both kinds of vessel, and it takes two
readings. For a minute, the instrument that sees the liquid reads none (a fermenter's density
meter under 0.5 °P, a bright tank's level at 0.5 % or less), **and** the head is open to the
room (12.7 psia or less). Neither alone is enough:

- A density meter that fails at 0 looks like an empty fermenter. But beer has CO₂ over it: at
  least 1 psig in a fermenter, and about 12 psig in a bright tank, to its last barrel.
- The exception is new wort. The head of a fermenter stays near the room's pressure until the
  yeast works, about an hour and a half from the first wort in the model, and for that time
  only the density meter says the vessel isn't empty.
- A tank at 5 %, where `plc-cellar` shuts its outlet, still holds about 45 gallons of beer.
- A head that's still full of CO₂ is a reason to refuse a wash by itself: caustic absorbs the
  gas, and a closed tank collapses.
- Every input reads 0 until the first poll and after a restart of the RIO, so a head of 5 psia
  or less (no vessel has one) counts as no reading and not as empty.

**Knockout inlets.** The batch engine, or the operator, selects a fermenter
(`CEL.KO.XC01.SEL`), and its inlet opens while the vessel is ready for wort (`XSnn.READY`):
cleaned, the CIP line off it, not in entry, and either empty or in stage 1 of its fermentation,
for the second brew of the day. Once open, the inlet shuts for an entry, the CIP line, or the
cleaned key, or when the selection ends. It doesn't shut when the density meter says something
else: half a brew must not stay in the kettle for a failed meter. A selected inlet that isn't
open for 30 s alarms Medium (`CEL.KO.XA01`), and `KS01.WHY` says what keeps it shut.

**The transfer pump.** The crew runs it in Hand at its starter, and the starter's permissive
relay (`CEL.ROUTE.XY01.CMD`) stops it there too. `plc-cellar` closes the relay for a route from
one vessel to another with nobody and no CIP line on either. `CEL.ROUTE.KS01.WHY` says why it's
open. A pump that runs for 5 s without it alarms High (`CEL.ROUTE.XA01`).

### Carbonation, dry hop, and CIP permits

- **Carbonation** in a bright tank targets volumes of CO₂ computed from temperature and
  absolute pressure. The head limit is 0.5 psi above the target's equilibrium pressure, and
  never over 25.6 psia, which is under both the high-pressure alarm and the relief valve. So
  normal carbonation trips neither. A target that would need more is worked to the most that's
  reachable (2.62 vol at 34 °F).
- **The dry-hop sequence** purges with CO₂ for 3 minutes before dosing, into the fermenter
  that the operator selected (`CEL.DHS.XC01.SEL`): its manifold valve is the one that opens.
  The dose is about 60 lb, in 60 seconds of open dose valve. A request is refused, and cleared,
  when no fermenter is selected, or when the selected one is in entry, has the CIP line on it,
  or holds no beer. `CEL.DHS.KS01.WHY` says which, in words on the Cellar view. A finished dose
  clears the selection, so a second request by mistake doses nothing. (The 3 minutes are from
  the manual of a doser of this size. The purge's flow, 50 standard L/min, is an assumption.)
- **Each vessel has a CIP permit of its own** (`CEL.ENTRY.XS11..XS16.CIP_OK`): it's empty, not
  in entry, and, for a fermenter, its knockout inlet is shut. A transfer withdraws it.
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
- **A shift has an order: 4,800 bottles and 27 kegs.** The crew starts the line once there's
  beer on line. It loads no more glass and no more kegs than the order, so the keg machine
  suspends (starved) when its kegs are full, and after the last bottle the crew stops the line.
  With the jams of the model, that was between 08:45 and 09:15 in the offline runs. When beer
  runs out in between, the line waits for the next tank until the shift ends. A line that
  somebody starts after that has material for as long as there's beer.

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
| CIP | A hot caustic tank, water and acid/sanitizer tanks, supply and return pumps, and swing-panel proximity switches, those of the cellar's vessels with a second contact for `plc-cellar`. Seven circuits | See below |

### CIP

The sequence is pre-rinse, caustic (about 175 °F), rinse, acid, rinse, sanitize. As built, every
wash has all six steps and each takes 5 minutes (compressed for the range).

- **The route must be verified first**, by the swing-panel switches.
- A wash is held with its pumps off, and alarms, when the return flow isn't proven within 30 s,
  when the swing panel leaves the circuit, or when the vessel is no longer empty and open to
  the room, or is locked out for entry. It stays held until the operator commands Hold and
  Resume, or Abort. A wash that was interrupted starts its step over.
- **One wash is one verification record**, from its Start until it's done or aborted. A lamp
  on the skid (`UTL.CIP.YL01`) is on for as long, in a hold too. The record adds the times of
  flow and of contact up over the holds and pauses.
- A second counts as contact only when the return flow is proven, the return has at least
  40 mS/cm of caustic (about 0.75 % NaOH, half of the tank's strength), and the supply is at
  160 °F or more. For the acid and the sanitizer it's 10 mS/cm. No second of a pause counts.
- The wash is verified with 2.5 minutes of caustic contact, then the acid, a rinse under
  5 mS/cm, and 2 minutes of contact with the sanitizer. These stand for 10 and 8 minutes,
  compressed four times like the steps.
- A wash whose pumps have stood for an hour is closed there and then, as not verified: what was
  left on the walls has dried, and a late Resume doesn't make it good.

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
| Brewhouse | 22 | 11 | 6 | 10 | plc-brewhouse / rio-brewhouse |
| Cellar | 28 | 6 | 35 | 24 | plc-cellar / rio-cellar |
| Packaging | 38 | 17 | 16 | 6 | plc-packaging / rio-packaging |
| Utilities | 22 | 4 | 20 | 14 | plc-utilities / rio-utilities, glycol-chiller |
| Electrical | 18 | 4 | 12 | 8 | plc-power / power devices |
| Facilities (BACnet objects) | 14 | 6 | 9 | 11 | bas-fuxa / BAS devices |

The counts are the field points of `full`,
361 in all. The plant model has
44 hosts, 588 tags (`topology/plant/generated/full/tags.json`),
and 106 rationalized alarms. (A test compares these numbers with the model, so they can't
drift.) [Tags](../reference/tags.md) lists every one.

## Alarms

The philosophy is ISA-18.2.

- **Priorities:** Critical (reserved for life safety), High, Medium, and Low.
- **Rationalization:** each alarm has a cause, a consequence, an operator action, and a time to
  respond. They're recorded in `plant.yaml` and generated into FUXA's alarm definitions and
  into each PLC's alarm logic, so the PLCs and FUXA can't drift.
- **Today:** 106 alarms in `full`: 16 Critical, 36 High, 31 Medium, and 23 Low. The Critical
  ones are all life safety: CO₂ at 30,000 ppm, the battery's off-gas detector, and the eight
  confined-space entry violations.

That isn't the usual 5/15/80 split across High, Medium, and Low, because only the important
alarms are rationalized so far.

Some examples:

- CO₂ at 30,000 ppm is Critical, 15,000 ppm is High, and tier 1 (5,000 ppm, fans running) for a
  minute is Low.
- A fermenter more than 2 °F from its setpoint for 15 minutes is High. A bright tank gets 30
  minutes (Medium), which don't run while it fills or cools
  ([Warm beer in a cold tank](#warm-beer-in-a-cold-tank)).
- A lifted relief valve is High, at once.
- The transfer pump running without its permissive is High. A pump that stops when
  `plc-cellar` takes the permissive away is the interlock at work, and no alarm.
- A knockout with nowhere to go is Medium, twice: `CEL.KO.XA01` says the selected inlet isn't
  open, and why, and `BH.WORT.XA01` says the knockout pump runs and no wort moves. Hot wort can
  wait in the kettle for some minutes.
- Site import above the demand target that the operator set (`PWR.DMD.JY01.SP`) for 5 minutes
  is Medium. **A target that isn't the design value is Low, at once**, so nobody can silence
  the first alarm unseen with a higher target.

### What an ordinary day looks like

A brew day of the full plant without an event, with the compiled PLC programs in control, raised
these alarms and no other:

- Carbonation inhibited (Medium) for the first minute, while the CO₂ relay releases.
- A machine jammed (Low), 10 times in the three hours that the line ran, for 10 seconds to
  8 minutes. Those are the model's random jams.

So if you see something else on a quiet day, it's worth a look.

**An outage** brings two more. The boiler and the compressor have no 480 V supply, so the low
steam alarm (Medium) comes up about 5 minutes into it, and the low air alarm (Medium) after 2.5
to 5.5 minutes, because the header starts anywhere between 100 and 120 psig. They clear about
4 minutes after the utility is back. A brew goes on by itself, and an outage and its load shed
stretch the batch engine's time limits by as long as they last.

The text of the low air alarm says that pneumatic valves stop under 60 psig. **In the
simulation, only the packaging machines follow the air pressure:** the filler holds under 90
psig and the other machines under 60. The valves of the brewhouse and the cellar move without
air.

### Warm beer in a cold tank

A racking fills a bright tank with beer of up to 40 °F, and its jacket takes an hour and a
half to bring a full tank near its 34 °F. That's a deviation, and no fault. So the delay of the
alarm depends on the cause (`approach` and `fill` in `plant.yaml`):

- It starts over while the level goes up, and each time the beer has come another 0.5 °F
  nearer to its setpoint.
- A tank that cools slower than 1 °F an hour, holds its temperature, or warms makes no such
  step, and alarms 30 minutes after the last one.
- When the jacket works again, the alarm stays until the beer is within 1.5 °F of its
  setpoint.

The cellar model with the compiled `plc-cellar` gives these times:

| Case | The alarm comes |
|---|---|
| Racking of 40 °F beer into BBT-201, glycol at 28.0, 29.5, and 30.5 °F | Not at all (88, 104, and 119 min over the limit) |
| The jacket valve sticks shut 5, 20, or 40 min into the cool-down | 25, 30, and 21 min after the fault |
| The glycol pumps stop 5, 20, or 40 min into the cool-down | 25, 30, and 21 min after they stop |
| The jacket valve sticks shut on a cold tank | 30 min after the reading has passed 36 °F. It takes a full tank about 15 h to warm that far |
| The glycol pumps stop for 3 h with a cold tank | Not from the tank, which warms by 0.5 °F. The glycol's own pressure alarm comes after a minute |

### Things to know about alarm evaluation

- Every alarm carries a deadband and an off-delay, and the PLC's generated logic applies both.
- **The 18 alarms on building-controller values are evaluated by FUXA**, because no PLC raises
  them. FUXA applies the limit and the on-delay and no deadband, so near the limit such an alarm
  clears and comes back. The CO₂ tiers don't depend on this: `bas-vent` computes them itself.
- The batch engine has five alarms of its own (`BATCH.ALM_*`), which aren't in the counts
  above.
- Packaging alarms are suppressed while the line is Stopped, and while it waits for beer.
- **A limit can follow a setpoint.** A high alarm of a PLC can have a `setpoint` in
  `plant.yaml`, and its limit is then that tag plus `limit`. Only the demand alarm has one. A
  change of the setpoint doesn't reset the alarm: a lower setpoint counts at once, and a higher
  one counts for the way back only when no lower one was set for the on-delay.

[Alarms](../reference/alarms.md) lists every alarm with its cause and action.

## How the areas affect each other

These couplings are what make the range behave like a plant and not a set of demos.

| From → to | Mechanism | What you see |
|---|---|---|
| Brewhouse → cellar | The batch engine reserves a fermenter that `plc-cellar` reports ready for wort, selects its inlet there, and starts the knockout when the inlet is open | A batch waits if no fermenter is ready |
| Brewhouse ↔ utilities | Steam demand, a glycol load spike at knockout, and the cold liquor tank's draw on RO water | Boiler kW swings, and the chiller stages up |
| Cellar ↔ utilities | Glycol demand from the jackets, and CO₂ draw for purge and carbonation | Glycol supply warms during a crash. A stopped glycol pump lets the beer warm. A closed CO₂ supply ends carbonation |
| Utilities ↔ cellar | `plc-utilities` reads the CIP permit and transfer status from `plc-cellar` over peer Modbus. The other way, a second contact on each cellar position of the CIP swing panel is wired to `rio-cellar` | CIP is blocked during a transfer, and into a vessel that isn't empty and vented, or is in entry. Wort, beer, and hops are blocked from a vessel with the CIP line on it |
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
| CIP panel and entry permits → transfer pump | The transfer permissive. The proximity switches of the transfer panel tell `plc-cellar` the route, and it closes a relay in series with the pump's starter for a complete route with no vessel in entry or with the CIP line on it (`CEL.ROUTE`) | The pump doesn't run, in Hand either. The cellar crew takes the hoses off after 10 minutes and comes back later. A pump that runs all the same alarms High, and Critical too if a vessel on the route is in entry |
| Cellar → brewhouse | The knockout inlets. `plc-cellar` opens the one of the selected fermenter while that vessel is cleaned, out of entry, off the CIP line, and empty or in its first day (`CEL.KO`) | With every inlet shut the pump moves nothing: the wort stays in the kettle, and three alarms say so and why (`CEL.KO.XA01`, `BH.WORT.XA01`, and the batch engine's) |

### Where plc-cellar gets the CIP state

The last two rows need to know which cellar vessel the CIP skid is on. **The swing panel has
the answer:** a vessel can only get caustic through the panel's bend, and each position has a
proximity switch. A second contact of that switch is wired to `rio-cellar`, energized while
the line is *off* the vessel, so a broken wire, a dead switch, or a RIO that wasn't read yet
counts as a line that's on.

The alternatives were a peer read of a CIP-active bit from `plc-utilities`, a write from
`plc-utilities` into `plc-cellar`, and outputs of `rio-utilities` wired to `rio-cellar`. The
first two add a flow between two PLCs (and two PLCs that each wait for the other's bit can
both start in the same second). The third says what `plc-utilities` intends, and not where the
line is.

No packet is added by the choice, and the interlock works with `plc-utilities` stopped. **Its
price:** a line that's left on a vessel after its wash keeps that vessel out of use until
somebody swings the panel away (the `cip-panel` event with `none`). The Cellar view and the
reason codes say so.

### When something is missing

Each of the two interlocks fails toward "shut":

| Case | Transfer | Knockout |
|---|---|---|
| `rio-cellar` not read yet, or restarted | The panel's switches read 0: no route, no permissive | Every inlet reads as with the CIP line on: shut. The wort waits |
| `rio-cellar` unreachable | `plc-cellar` keeps the last inputs, and its commands don't arrive: the relay and the inlets stay as they are. A RIO heartbeat would close this ([roadmap](../development/roadmap.md#control-and-safety)) | The same |
| `plc-cellar` stopped, or a program upload | The runtime writes 0: the relay opens and a transfer stops where it is | The inlets shut in the middle of the knockout, the wort waits in the kettle, and `BH.WORT.XA01` comes after a minute |
| `plc-cellar` restarted | The relay closes again within a second, for a route that's still good | The selection isn't retained, so no inlet opens by itself. The batch engine writes it again every second while its knockout runs, and the wort goes on |
| `plc-cellar` silent for 300 s | The simulation's built-in operator takes the cellar over and permits by the same rule, without the entry permits, which only a PLC has | It opens the inlet of the fermenter that's being filled, or of the first one that's clean and empty, so a knockout that was under way goes on |
| `plc-brewhouse` restarted | No effect | The phase is lost and the batch is held, with its alarm. Restart runs the knockout again, and it goes on in the fermenter that has the first part |
| MCC-1 without power | The pump stops and runs again when the power is back | The same, and `BH.WORT.XA01` comes after a minute |
| `plc-utilities` stopped or its RIO dead | No effect: the contact is the cellar's own | No effect |
| `scada-fuxa` down | No effect | The inlet stays as it was selected, and the knockout goes on. The next one waits for FUXA, as the whole batch does |

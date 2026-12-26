---
description: How real breweries are automated, which of those patterns this range copies, the standards it applies, and the brewery practices it encodes in control logic.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
---

# How breweries are automated

The range isn't a generic "ICS network" with brewery labels on it. Its shape comes from how
breweries of this size are built. This page is what was copied, and from where.

## Architecture patterns

| What real breweries do | What the range does |
|---|---|
| **A PLC/SCADA split.** PLCs own real-time control: I/O, loops, sequences, and interlocks. SCADA owns recipes, batch execution, alarm acknowledgement, and trends | [OpenPLC](openplc.md) owns control. [FUXA](fuxa.md) owns recipes, batch sequencing, and alarms |
| **Batch control with ISA-88.** Procedures and recipe parameters live in a batch engine. Equipment modules and their interlocks live in the PLC. (Stone Brewing moved its brewhouse to Rockwell PLCs with Ignition for HMI, historian, batch, and MES on these lines) | The PLC programs expose ISA-88 *phases* (`MASH_IN`, `BOIL`, `KNOCKOUT`). FUXA's server scripts sequence them from recipe parameters |
| **OEM islands on packaging.** Packaging machines arrive with their own controllers and protocols. (Lakefront Brewery's line runs on a GuardLogix safety controller over EtherNet/IP) | Packaging gets its own PLC, a different SCADA protocol (S7comm), and a PackML state model |
| **One PLC for a small cellar**, with a glycol solenoid per jacket zone on every fermenter | A dedicated cellar PLC runs per-zone glycol control for every fermenter and bright tank |

That third row is why the plant speaks five protocols and not one. A real plant is a pile of
purchases, and each purchase brought its own.

## The standards

| Standard | What it's used for here |
|---|---|
| ISA-88 (IEC 61512) | The physical model (site, area, process cell, unit) and the procedural model (procedure, operation, phase) |
| ISA-95 (IEC 62264) | The level model, and the topic hierarchy on the MQTT broker |
| ISA-TR88.00.02 (PackML) | The bottling line's state machine and PackTags. OEE is computed from PackTags |
| ISA-101 | High-performance HMI: gray backgrounds, color reserved for abnormal states, a display hierarchy |
| ISA-18.2 (IEC 62682) | The alarm philosophy, priorities, and rationalization |
| ISA/IEC 62443-3-2 and 3-3 | Zones and conduits, and security level targets |
| ISA-5.1 | Instrument tag naming |
| IEEE 1547-2018 | DER interoperability. This design uses DNP3 to the utility and Modbus locally |

[Standards and regulations](../range/standards.md) is the long list, with the codes a real
brewery would answer to.

## Practices the range encodes

These are things a brewery does that ended up as control logic.

**CIP route verification.** Before a wash starts, swing-panel proximity switches must prove
the route, and a cellar vessel must be empty and open to the room. A return-flow switch proves
the circuit is complete. A product transfer withdraws the CIP permit of the cellar's circuits,
which stops both CIP pumps. The other way round, a vessel with the CIP line on it takes no
wort, no beer, and no hops. Every wash has one verification record, with its times,
temperature, conductivity, and flow, however often it was held.

**CO₂ life safety.** The cellar's alarm tiers are **5,000 / 15,000 / 30,000 ppm**: start the
purge fans, then alarm, then evacuate. They aren't arbitrary:

- 5,000 ppm is OSHA's permissible exposure limit, as an 8-hour average.
- 30,000 ppm is NIOSH's 15-minute short-term limit. 40,000 ppm is immediately dangerous to
  life.
- The Denver Fire Department's policy on CO₂ beverage systems sets exactly these three tiers,
  with detectors 12 to 24 inches above the floor, and **an automatic supply shutoff valve that
  fails closed on loss of power or detection** at the top one. Denver's 2025 fire code has the
  same tiers and valve in its own §5307.3, and puts the detectors no more than 12 inches above
  the floor.

[CO₂ life safety](../range/co2-life-safety.md) is how the range builds that.

**Glycol.** About 35% propylene glycol at about 28 °F, with separate cone and side jacket
zones on each tank.

**Wastewater.** Caustic and acid effluent is neutralized to a permit band (pH 6.0 to 9.0)
before it's discharged.

**Compliance data.** A US brewer must keep daily records of production and removals for three
years, and pays excise by the barrel. So **the historian and the packaging counts are
compliance-grade data**, which raises the stakes for their integrity. The historian keeps a
three-year `records` bucket beside its 30-day raw data for this reason. (If you want an
exercise about data integrity and not about pressure, there it is.)

**Altitude.** Boil detection uses the local wort boiling point, not 212 °F. Pressure setpoints
are stored as absolute pressure and shown as gauge.

## Energy benchmarks

The loads were checked against published benchmarks, not tuned to them.

- The Brewers Association's 2014 to 2018 benchmarking puts a brewery of this size at a median
  of 65 kWh of electricity per barrel, plus 3.8 therms of gas. Most of those breweries heat
  with gas. An all-electric equivalent is roughly 150 to 176 kWh/bbl.
- The range, all-electric with steam from an electric boiler, uses about 303 MWh a year, for
  the 83 double-brew days and 2,490 bbl a year of [the site](../range/process.md#the-site).
  That's 122 kWh/bbl, below the peer-median equivalent. Most of the loads don't follow the
  brews, so more beer makes each barrel cheaper: with two double-brew days in every week
  (3,120 bbl a year) it would be 102 kWh/bbl.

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

**Refrigeration is 11% of the electricity in the range**, and 15% without the electric boiler.
The literature has 32 to 37% for an average brewery, and 66% for one microbrewery of almost
10,000 bbl a year. Those are shares, and what a share is depends on what else is in the bill.
For each barrel the range's refrigeration is 13 kWh: more than the 4 to 9 kWh of the average
brewery of the literature, and about two fifths of the microbrewery's 34. The range leaves
these out:

- It has one small cold room for kegs (4.4 kWh/bbl), and no cold store for bottles, lager, or
  the taproom's own coolers. The microbrewery's stores take 20.3 kWh/bbl.
- The cold liquor tank isn't chilled, and there's no ice bank: 1.2 kWh/bbl.
- The fermentation runs 48 times faster than the plant's clock, and only the real-time heat
  reaches the glycol. About 0.7 kWh/bbl of the chiller's electricity is missing for that.

**The loads aren't tuned to the benchmarks.** A physical parameter was changed only where a
source or a calculation showed that it was wrong: the chiller's COP, the room that heats the
glycol piping, the heat of the glycol pumps, and the heat of the cold room's fans.
[The archive](../archive/electrical-detail.md) has the load table behind these numbers.

## Sources

[Sources](../reference/sources.md#brewery-automation-case-studies-and-practice) has the case
studies and the benchmark reports.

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
the route, and a cellar vessel must be empty. A return-flow switch proves the circuit is
complete. Every cycle records its parameters as a verification record.

**CO₂ life safety.** The cellar's alarm tiers are **5,000 / 15,000 / 30,000 ppm**: start the
purge fans, then alarm, then evacuate. They aren't arbitrary:

- 5,000 ppm is OSHA's permissible exposure limit, as an 8-hour average.
- 30,000 ppm is NIOSH's 15-minute short-term limit. 40,000 ppm is immediately dangerous to
  life.
- The Denver Fire Department's policy on CO₂ beverage systems sets exactly these three tiers,
  with detectors 12 to 24 inches above the floor, and **an automatic supply shutoff valve that
  fails closed on loss of power or detection** at the top one.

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
- The range, all-electric with steam from an electric boiler, uses about 330 MWh a year. That's
  about 130 kWh/bbl at 2,500 bbl a year, below the peer-median equivalent.
- The published literature puts refrigeration at 37 to 44% of a brewery's electricity. **In
  the model it's 10%.** The insulated vessels and the cold room gain little heat, and
  lighting and an air compressor that runs unloaded day and night take 55% instead.

That last point is a known softness of the model. Larger heat gains would also move the
chiller's staging, the length of a cold crash, and what the generator carries, so it isn't a
number to tune casually.

## Sources

[Sources](../reference/sources.md#brewery-automation-case-studies-and-practice) has the case
studies and the benchmark reports.

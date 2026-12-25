---
description: The load table with its code notes, the utility tariff derivation from open data, and the DER link detail, from the original design document.
---

# Electrical: loads, tariff, and DER link detail (original)

Taken from the original design document as it was on 2026-12-25, in its original words. The current page is [Electrical and energy](../range/power.md).

## Loads

| Load | Rated kW | What it does in a simulated week | July week, kWh | January week, kWh | MWh/yr |
|---|---:|---|---:|---:|---:|
| Electric steam boiler | 200 | Two double-brew days, up to 188 kW; 90 to 105 kWh on a day without a brew, for the header's losses and the hot liquor tank | 1,732 | 1,893 | 95 |
| Glycol chiller (2 stages) + pumps (EP-1) | 22 | The pumps run all the time, the stages for the jackets, the crashes, and the knockouts | 534 | 350 | 23 |
| Bottling line + conveyors | 25 | Five packaging shifts (06:00–14:30), as long as there is beer | 353 | 354 | 18 |
| Keg washer heater | 12 | The same shifts | 125 | 125 | 7 |
| Air compressor (15 hp) | 12 (input) | Loaded for 23% of the time, and 3.5 kW unloaded for the rest | 923 | 923 | 48 |
| Mill, rake, pumps (MCC-1) | 15 | Brew days; 0.6 kW of controls all the time | 133 | 133 | 7 |
| CIP supply and return pumps (MCC-1) | 3 | Nothing: the simulated crew cleans by hand. 330 washes of 30 min would take 0.5 MWh a year | 0 | 0 | 0 |
| Exhaust and makeup-air fans (purge fans on EP-1) | 6 | Boils and purge events | 18 | 18 | 1 |
| Taproom RTU, DX cooling (gas heat) | 12 | Cooling in July, in January the fan only | 596 | 129 | 19 |
| Cold room condensing unit, incl. defrost and evaporator fans (EP-1) | 3 | Cycles on the room temperature | 186 | 186 | 10 |
| Lighting, plugs, office IT (LP-1) | 16 | 16 kW while the taproom is open (11:00–22:00), else 4 kW | 1,596 | 1,596 | 83 |
| OT and network racks (EP-1) | 2 | Continuous | 336 | 336 | 18 |
| RO skid, dosing, misc. | 4 | On demand, 5 h a week; 0.3 kW at rest | 70 | 70 | 4 |
| **Total** | **332 nameplate** | | **6,602** | **6,113** | **about 330** |

- **Where the figures come from.** Two offline runs of the whole plant on
  2026-12-25: the seven federates of the full variant in one process, one step a
  second, under their built-in operators (no PLC). Each covers seven days from a
  Wednesday at 04:30 (2026-07-15 and 2026-01-14) and starts as in
  [§9.4](../range/simulation.md), with the synthetic weather and not the EPW
  file. Brews are on Monday and Wednesday, two on each day. The yearly figure is
  the mean of the two weeks, 365/7 times, so it stands for 104 double-brew days,
  and not for the 83 of [§3.1](../range/process.md#the-site).
- **Peaks.** The rated loads never run together. The highest demand comes on the
  Wednesday, when the bottling line runs beside two brews: at most 256 kW over 15
  minutes with the built-in operator, which overlaps the brews, and 209 kW with
  the PLCs in control. Less the PV, the 256 kW were 215 kW in the July week and
  240 kW in the January week. These are the peaks the BESS shaves: it held the
  import at 170 kW in both
  ([§7.3](../range/power.md)).
- **Emergency panel.** EP-1's rated load is 33 kW (chiller and pumps 22, fans
  6, cold room 3, OT racks 2; `plant.yaml` `loads`), plus egress lighting. The
  100 kW genset leaves margin for compressor starting. The model puts the whole
  6 kW fan load (kettle exhaust, makeup air, purge) on EP-1.
- **Service.** T-1 (500 kVA) has a full-load current of about 601 A at
  480 V. 125 % of that is 752 A, and the main breaker and MSB are the next
  standard size up, 800 A, which the NEC's rule for transformer secondary
  protection permits (from general knowledge; the article was not read). PV and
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
    [§18A.3](../range/standards.md#life-safety-fire-and-equipment); that paper part is not
    modeled. The `bess-pcs` points carry power, state of charge, connection,
    and a fault bit, plus the BMS's hottest cell temperature
    (`PWR.BESS.TT01.PV`; Medium at 122 °F, High at 140 °F, where the PCS
    trips) and an enclosure off-gas detector (`PWR.BESS.AT01.PV`, Critical at
    50 ppm), the early warning UL 9540A testing is built around. A
    `bess-thermal` event drives a failing cell toward thermal runaway. After
    the trip the PCS reads disconnected. The operator can also take the battery
    off line on the Power view (Off and On at the battery).

## Utility tariff from open data

The fictional utility's commercial tariff, *SV-SGT*, is built from **open
data**: [OpenEI Utility Rate Database
(URDB)](https://apps.openei.org/USURDB/) records, released CC0, for
Colorado's largest investor-owned utility (Public Service Co. of Colorado,
EIA ID 15466), effective 2026-01-01.

| Component | Source record | Value used |
|---|---|---|
| Distribution demand | Schedule SG, time-differentiated demand ([URDB 69bda768f0300279d30f154c](https://apps.openei.org/USURDB/rate/view/69bda768f0300279d30f154c)) | $9.66/kW-month on the monthly maximum demand |
| Generation/transmission demand (seasonal) | same record, TOU demand periods | **Summer (Jun–Sep): $27.14/kW**; **other months: $19.79/kW**. All hours (the record defines no hourly demand window) |
| Energy TOU window | Schedule SG-TOU ([URDB 69bdaa2ade50eca8ee0baa6a](https://apps.openei.org/USURDB/rate/view/69bdaa2ade50eca8ee0baa6a)) | **On-peak: weekdays 17:00–21:00, all year**; weekends off-peak |
| Energy rates | same record | On-peak $0.38375/kWh (Jun–Sep), $0.23371/kWh (Oct–May); off-peak $0.09927/kWh |
| Fixed charge | both records | $91.79/month |

Notes and disclosures:

- **Values.** All values are copied as recorded in URDB, without riders or
  adjustments. The holidays below are the one addition.
- **A snapshot of January 2026.** The utility's rates rose on 2026-08-29 (PUC
  Proceeding 25AL-0494E, about $157 million a year over all customers). On
  2026-12-25 URDB had no record of these schedules newer than 2026-01-01, so
  SV-SGT keeps the January values, and the model (`tariff.py`) uses them.
- **Blend.** SV-SGT is a deliberate notional blend of two real schedules:
  - Schedule SG-TOU applies only to customers with demand under 50 kW
    (URDB `peakkwcapacitymax` = 50). A brewery that peaks at 170 kW could
    not take it. Only its TOU energy window and energy rates are used.
  - Not used: SG's own energy charge ($0.04771/kWh) and SG-TOU's flat
    demand charge ($1.71/kW).
  - The SG-TOU energy rates are priced for a small-customer schedule,
    while SV-SGT also carries SG's demand charges.
- **Effective cost.** Over a year like the two weeks of
  [§7.2](../range/power.md) (four months like the July week,
  eight like the January week) the plant imports about 220 MWh of its 330 MWh,
  and the PV covers the rest. At a billed peak of 170 kW in every month, a load
  factor of 15%, SV-SGT works out to about $89k/yr, or $0.41/kWh. Demand charges
  are 73% of that. This is intentional: it makes peak shaving and load shifting
  economically visible in exercises. Each 50 kW of shaved peak saves about
  $19k/yr. Without the battery those weeks would bill 215 and 240 kW, about $23k
  a year more in demand charges.
- **Window.** The 17:00–21:00 weekday window matches the Colorado PUC's
  Xcel time-of-use decision (Proceeding 24AL-0377E): on-peak 5–9 PM on
  non-holiday weekdays year-round, moved from 3–7 PM, for residential and
  small-commercial customers, announced for October 2025 and in effect from
  November 1, 2025. SG-TOU is that small-commercial schedule, which is why
  its window is used.
- **Holidays.** The URDB record has no holiday period, but the utility's own
  tariff book (COLO. PUC No. 8 Electric) makes on-peak "weekdays except
  holidays" and names eleven: New Year's Day, Martin Luther King Jr. Day,
  Presidents' Day, Memorial Day, Juneteenth, Independence Day, Labor Day,
  Frances Xavier Cabrini Day, Veterans Day, Thanksgiving, and Christmas. The
  meter has no on-peak hours on them, and the ATS controller's calendar tells
  plc-power (`PWR.GEN.XS01.PV`). The book has no rule for a holiday on a
  weekend, so none moves to a weekday.
- **Demand interval.** The URDB records leave the demand interval blank
  (`demandwindow` is null), so SV-SGT assumes the common 15-minute interval.
  The interval that runs at the end of a month is closed there and counts in
  the old month.
- **Verification.** Both records were re-read through the URDB API on
  2026-11-09 (`api.openei.org/utility_rates`, `getpage=<id>`,
  `detail=full`) and match the table: SG's demand periods cover all 24 hours
  every day, and SG-TOU's on-peak period is weekday hours 17–20 only.

**Operational consequences built into the scenario:**

- Double-brew days start at 05:00, and both boils finish by about 15:45.
- Cold crashes are scheduled off-peak.
- Demand is billed at all hours on the monthly peak, so brew-day boiler
  peaks are the primary shaving target (BESS priority 1). The 17:00–21:00
  energy shift is secondary.
- The power federate publishes the month-to-date bill
  (`power/tariff.cost_usd`) and the monthly peak into the ground truth, and the
  `cherrymountain` app reports demand, peak demand, and kWh/bbl in its KPIs
  ([§9.5](../range/simulation.md#the-event-api)).

## Utility DER link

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
| BO | 0 | **52-M trip (1 opens, 0 no action)** (relay-main) | `PWR.MAIN.HS01.CMD` | |
| BO | 1 | **Boiler feeder trip** (relay-main) | `PWR.MAIN.HS02.CMD` | |
| BO | 2 | **Packaging feeder trip** (relay-main) | `PWR.MAIN.HS03.CMD` | |
| BO | 3 | **RTU-1 feeder trip** (relay-main) | `PWR.MAIN.HS04.CMD` | |
| BO | 4 | PV inverter enable (pv-inverter) | `PWR.PV.HS01.CMD` | |
| BO | 5 | BESS utility enable (bess-pcs) | `PWR.BESS.HS01.CMD` | |
| BO | 6 | BESS site enable (bess-pcs; plc-power's point) | `PWR.BESS.HS02.CMD` | |
| AO | 0 | PV site limit, % (pv-inverter; plc-power's point) | `PWR.PV.JC01.SP` | 1 |
| AO | 1 | **PV utility limit, %** (pv-inverter) | `PWR.PV.JC02.SP` | 1 |
| AO | 2 | BESS power setpoint (bess-pcs; plc-power's dispatch) | `PWR.BESS.JC01.SP` | 1 |
| AO | 3 | **BESS utility dispatch, kW** (bess-pcs) | `PWR.BESS.JC02.SP` | 1 |

- **Expected utility operations.** The DERMS polls every input (Class 0) and
  writes AO 1 (curtailment) and AO 3 (dispatch); it may operate BO 4 and 5 (DER
  enable, the IEEE 1547 permit to energize), and a disable stands because no
  other host writes them. Those are the baseline: Suricata
  sids 9000134 to 9000136 log an analog setpoint (object group 41) from
  utility-derms at priority 4, and sid 9000137 a binary control (group 12) at
  priority 3.
- **Exposed but not expected.** The FEP maps the relay-main breaker (BO 0) and
  the three feeder commands (BO 1 to 3: boiler, PP-PKG, and RTU-1's breaker on
  LP-1), and the site's own points (BO 6, AO 0
  and 2), because rtu-der is a second Modbus client of the FIELD-PWR devices and
  plantgen maps every point of them. A utility CROB of 1 on BO 0 to 3 opens the
  service or a feeder. While plc-power runs, it writes 0 again within its 250 ms
  poll, so the breaker is open for a step of the power federate (1 s) or not at
  all. For a feeder that is the whole effect. For 52-M it is not: plc-power takes
  the second without it for an outage, holds the three feeders open, and recloses
  them one every 60 s, and PV and the battery stay off for 300 s. The CO₂ supply
  valve closes for that second and opens again
  ([§6.7](../range/co2-life-safety.md)). Repeated
  commands, or a stopped plc-power, keep a breaker open. Suricata sids 9000138
  and 9000139 and the Zeek notice `DNP3_Breaker_Command` alert on it from any
  host, and any control operation from a host other than utility-derms alerts at
  priority 1 (sids 9000130 to 9000133). Writes to BO 6, AO 0, and AO 2 fight
  plc-power, which rewrites them every poll. Restricting the FEP map to the
  utility points is
  [future work](../development/roadmap.md#network-and-the-ranges-own-security) ([§19](../range/risks.md)).

---
description: The load table with its code notes, the utility tariff from a real utility's public rates, and the DER link detail, from the original design document.
---

# Electrical: loads, tariff, and DER link detail (original)

Taken from the original design document as it was on 2026-12-25, in its original words. The current page is [Electrical and energy](../range/power.md).

## Loads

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
    [§3.1](../range/process.md#the-site), 83 double-brew days a year: seven days without a
    brew and 1.6 times what a double-brew day adds. The yearly figure is the mean of
    the two seasons.
- **The year.** 2,490 bbl take 303 MWh, 122 kWh/bbl. The utility delivers 194 MWh of
  it, for about $88k ([§7.4](../range/power.md)). Most of the loads
  do not follow the brews: with two double-brew days in every week (104 a year,
  3,120 bbl), a quarter more beer would take 5 % more electricity (318 MWh, 102 kWh/bbl),
  208 MWh from the utility, and $90k.
- **Peaks.** The rated loads never run together. The highest demand over 15
  minutes was 217 kW in these runs, where the built-in operator overlaps the two
  brews, and 201 kW on a day with two brews and a packaging shift with the PLCs in
  control. Less the PV, the highest was 175 kW in July and 204 kW in January.
  These are the peaks the BESS shaves: it held the import at 170 kW in both
  ([§7.3](../range/power.md)).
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
    [§18A.3](../range/standards.md#life-safety-fire-and-equipment); that paper part is not
    modeled. The `bess-pcs` points carry power, state of charge, connection,
    and a fault bit, plus the BMS's hottest cell temperature
    (`PWR.BESS.TT01.PV`; Medium at 122 °F, High at 140 °F, where the PCS
    trips) and an enclosure off-gas detector (`PWR.BESS.AT01.PV`, Critical at
    50 ppm), the early warning UL 9540A testing is built around. A
    `bess-thermal` event drives a failing cell toward thermal runaway. After
    the trip the PCS reads disconnected. The operator can also take the battery
    off line on the Power view (Off and On at the battery).

## Utility tariff from public rates

The fictional utility's commercial tariff, *SV-SGT*, has the rates that were in
effect in December 2026 at Colorado's largest investor-owned utility (Public
Service Co. of Colorado, EIA ID 15466). They come from the utility's electric
tariff, COLO. PUC No. 8 Electric (the *book* below), and from its *Summary of
Electric Rates as of 10-19-26*, the last one it had published on 2026-12-25
([§21.1](../reference/sources.md#open-data)).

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
- **Effective cost.** Over the year of [§7.2](../range/power.md)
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
  DNP3 command operates them, whoever sends it ([§12.3](../range/control.md)).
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
  [§14](../range/monitoring.md).
- **What the utility can still do.** It can take the PV and the battery off line,
  curtail the PV to 0 %, and order the battery to charge or discharge up to its
  rating for 15 minutes a write. A DNP3 cold restart (function 13) does more: ot-sim
  writes 0 to the four outputs and does not answer for 3 minutes (seen in the same
  test). The PV and the battery then stay off line until the DERMS enables them again,
  and an enabled PV stays at 0 % until the DERMS writes a new limit. No rule alerts on
  a restart ([future work](../development/roadmap.md#network-and-the-ranges-own-security)).
- **What can still open a breaker.** The `utility-breaker` event
  ([§9.5](../range/simulation.md#the-event-api)) takes the utility away. A trip
  needs a write to relay-main, which only FIELD-PWR reaches: a Modbus write, from
  plc-power or from another host there, rtu-der's own shell included, or the `write`
  command of relay-main's Telnet shell ([§10.4](../range/network.md)). plc-power writes
  its trip commands four times a second, so a single foreign write opens a breaker for
  one step of the power federate (1 s) or not at all. plc-power rides through that
  ([§7.3](../range/power.md)); PV and the battery stay off for 300 s, and
  the CO₂ supply valve closes for the second
  ([§6.7](../range/co2-life-safety.md)). To hold a breaker open, the writer
  has to repeat the trip or stop plc-power first.

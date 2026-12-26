---
description: What each federate implements and how each model was validated offline, from the original design document as it stood on 2026-12-25.
---

# Simulation: implementation status and validation (original)

Taken from the original design document as it was on 2026-12-25, in its original words. The current overview is [Simulation](../range/simulation.md).

`sim/cherrymountain_sim` has seven federates: weather (with the event API),
brewhouse, cellar (with the bright tanks), utilities, packaging (PackML),
power (OpenDSS, the tariff, and the BESS and genset), and building. It also has
a ground-truth writer and an offline harness (`cherrymountain-local`) that runs
every federate without HELICS. `sim/tests/test_helics.py` runs the federates as
processes under a real HELICS 3.6.1 broker: the start and the end of a
federation, SIGTERM, a lost federate that comes back, and a lost broker. The tests in `sim/` and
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
| Feeder voltages | ANSI C84.1 Range A up to 332 kW: 0.980 pu at the MSB and 0.969 pu at LP-1 there with no battery, and 0.984 pu at the MSB with the battery at its 100 kW |
| BESS | Holds the import at about 170 kW, 10 kW under the 180 kW target |
| Genset | Carries EP-1 at 10 s |
| Peak shaving | $19,140 per 50 kW-year |
| PackML | Matches PackMLpy's table; 5000-command fuzz |
| Cellar CO₂ | 2627 ppm steady state at 1 g/s (3415 ppm at the highest sensor, below the purge stop); tiers clear 10 % below their limit |
| Relief valves | A 30 psig spunding setpoint holds FV-102 between 13.5 and 15.5 psig with repeated lifts, all vented gas reaching the room; a forced stone lifts the BBT PSV; normal carbonation peaks at 25.4 psia (13.3 psig) at 2.6 vol and 25.6 psia at 2.8 and 3.0 vol over 6 h, never over the 26.1 psia alarm and with no lift (`test_relief.py`) |
| KPI API | After 2.5 h offline (an hour into the shift): 1,447 bottles, 19 kegs, 247 kWh, 39 kW demand, 13.9 TTB barrels, 12.04 fl oz mean fill |
| Genset exercise (NFPA 110, 40 CFR 60.4211(f)) | With every EP-1 load set to its rating, a remote start runs 33 kW for 40 min and is logged as an exercise that met 30 min at 30 % of nameplate; the 15 to 18 kW EP-1 draws in the weekly exercise does not until a 40 kW load bank is added; an outage during a test is logged as an emergency run; test hours accrue against the 100 h/yr cap |
| Wastewater discharge record (40 CFR 403.5, POTW permit) | A pH 12 caustic slug with the discharge valve commanded is inhibited (120 s inhibited, 1 event), and so is one that is due although the controller has dropped its command; the discharge that follows stays inside 6.0–9.0; hourly samples accumulate; an inhibit across midnight is on both days' records and once in the KPI, which counts the run |
| CIP verification record | A six-step wash run by the compiled plc-utilities reaches 174 °F and is verified (supply past 160 °F, return past 40 mS/cm, flow proven 10 min over the wash, and at its end a rinse under 5 mS/cm and 4 min of sanitizer), three times in a row; the same wash with the boiler tripped, or the steam valve stuck shut, alarms in the caustic step and is not verified; a wash that stops after its caustic and a 2 min rinse are logged and not verified |
| Fill level (NIST HB 133 Table 2-6, 27 CFR 25.142(d)) | 5,000+ bottles in a shift: rejects below 11.5 fl oz under 1 %, lot mean at or above 12 fl oz, quarterly barrel-equivalent variance inside 0.5 %, packaged barrels per the 25.158 case table |
| 12 h offline run | 2 brews, 8,415 bottles and 97 kegs, 170 kW billed peak; the line stood without beer for about 3.5 of its 8.5 h |
| 7 days offline, a week in July and one in January | 4 brews and 6,602 and 6,113 kWh of load, billed peak 170 kW in both ([§7.2](../range/power.md)) |
| 24 h under HELICS (3.6.1; the seven federates and a broker, each a process, on one machine; `--no-realtime`, so the day took 100 minutes; the building federate at 1 s) | All seven stepped to the end and exited with 0; no federate went silent; memory flat at 47 to 52 MB each (power 84 MB); 2 brews, 8,313 bottles, 166 kegs, 218 kW peak (the demand target was 250 kW then), the bottles and kegs exactly as in an offline run of the same day. It says nothing about the real-time pacing or the ot-sim devices |

The IBU check uses the published Tinseth formula; Brewtarget itself was not
run.

**Implementation notes** (behavior the sections above do not spell out):

- Chiller staging, the BAS interlocks, and the PV site limit live in the
  federates, not in ot-sim `logic` blocks ([§12.3](../range/control.md)).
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
  plc-brewhouse, the brewhouse and cellar federates, and the engine script
  under Node, and brews a double-brew day (about 11.5 simulated hours) from a
  `start-batch` event and from the schedule alone.
- With plc-packaging in control, the line still needs somebody to start it:
  the PLC relays a line command and gives none of its own. The packaging
  federate's line operator does it at the operator panel at the filler
  (`PKG.PANEL.HS01.PV`, an input of rio-packaging that holds the PackML code of
  the button being pressed). The operator presses Reset and Start when the
  shift starts (06:00 on weekdays), Stop when it ends (14:30), and Clear,
  Reset, and Start again when the line has stood stopped or aborted for two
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
  BBT-201. A transfer takes 10 minutes to set up and runs at 30 gal/min with
  the transfer pump, fed from MCC-1, in Hand at its starter: plc-cellar gives the pump no
  command and reads its run feedback as a transfer in progress, which withdraws
  the CIP permit. The tanks keep the roles plc-cellar gives them: BBT-201
  conditions, BBT-202 serves and is topped up with the same beer. The crew
  never changes a setpoint, so it racks only what has been crashed: by the
  built-in operator, or by plc-cellar's fermentation profile
  ([§6.3](../range/process.md#brewhouse)).
- The filler's supply is the beer line (`cellar/beer.supply_psia`): the head of
  the bright tank whose outlet is open and that holds beer, and 0 otherwise. The
  bowl's own pressure (`PKG.FILLER.PT01.PV`, absolute) reads the air, 12.1 psia, with
  the product valve shut. A filler without product holds on its low bowl and
  unholds when a tank is on line again, and the keg filler does the same. Both
  also hold while the CO₂ header is under 20 psig, and every machine while the
  compressed air is under 60 psig (stop reason 25). The low-bowl switch
  (`PKG.FILLER.LSL01.PV`) reads the beer line and the bowl, whatever else holds
  the filler, so its alarm comes with a lost supply and not with a jam. BBT-202's
  low-level switch (`cellar/beer.tank_empty`) makes at 6 %, above the 5 % at which
  plc-cellar shuts the outlet: with it made, the lost supply is a wait for beer and
  not an alarm ([§6.5](../range/process.md#alarms)).
- **A PLC that stops writes 0 to every output.** OpenPLC v4.3.2 does it on a
  `stop-plc`, on a program upload (the PLC is stopped before the compile and
  stays stopped until it is started), on an orderly end of the service, and
  after a watchdog fault: it sets every `%Q` to 0 and gives the plugins 500 ms
  to send that (`plc_state_manager.cpp`, `plc_outputs_off`; seen in Docker with
  `tests/integration/plc_zips.py`). A PLC that loses its power or its network,
  or whose runtime crashes, sends nothing, and its last commands stay
  ([§12.1](../range/control.md)). What the 0s do, from the
  simulation:

  | PLC | When its outputs go to 0 |
  |---|---|
  | plc-brewhouse | Steam, pumps, and valves close and the phase in progress stops where it is |
  | plc-cellar | The glycol valves shut, carbonation and the hop-port purges stop, BBT-202's outlet shuts and the filler loses its beer, and the spunding valves shut (a setpoint of 0 psia means closed), so a sealed tank keeps its head and a fermenting one vents through its relief valve |
  | plc-packaging | The machines' speed setpoints read 0 and the line stops |
  | plc-utilities | The glycol pumps, chillers, boiler, and air compressor stop and the bulk CO₂ valve closes: the CO₂ header is empty in a minute, and in 290 s the steam falls from 13 to 9.5 psig and the air from 110 to 66 psig |
  | plc-power | No breaker moves, because 0 is "no trip" ([§7.3](../range/power.md)). The PV limit reads 0 %, so the PV stops, and the battery goes off line. Nobody takes over: that lasts until plc-power runs again |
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
  only while the CO₂ relay is healthy ([§6.7](../range/co2-life-safety.md)).
  It keeps BBT-201's outlet closed and BBT-202's open while that tank holds more
  than 5 %, as plc-cellar does.
- The hop doser belongs to no fermenter: its purge draws 50 L/min from the CO₂
  supply into the room, and a dose changes no beer. Only FV-103's dose at the
  start is in the model ([future work](../development/roadmap.md#simulation)).
- The live kettle IBU keeps rising after the boil: about 44 at its end, 74 at the
  end of the whirlpool stand, and 93 when the last of the wort leaves the kettle,
  above the recipe's 68 IBU stand-only estimate.
- Beyond the sketch of [§12.6](../range/control.md), the `plant.yaml`
  schema has signed `int16` points, `written_by` holding registers and coils, alarm
  kinds `highhigh`, `lowlow`, and `state`, ISA-18.2 `suppress` bits, PACKML
  tags, and NTP role defaults.
- The FUXA tags for OPC UA and S7 points have `address: null`. The
  `cherrymountain` app resolves them from the compiled program's
  `debug_map.json` ([§12.1](../range/control.md)).
- The compliance records of [§18A](../range/standards.md)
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
[§12.3](../range/control.md), a 24 h HELICS soak in real time with the
ot-sim I/O modules, and any run on a VM
([FUTURE_WORK.md](../development/roadmap.md)).

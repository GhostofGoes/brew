---
description: The brewery's 480 V service, its loads, the rooftop PV, the battery and the standby generator, and how plc-power rides through an outage and caps demand.
tags:
  - role:range-builder
  - role:operator
  - component:opendss
  - component:openplc
  - component:ot-sim
  - zone:field
  - zone:derlink
  - protocol:dnp3
  - protocol:modbus
---

# Electrical and energy

The brewery takes a 12.47 kV feeder from a (fictional) utility, Summit Valley Power, through a
500 kVA pad-mount transformer down to a 480 V, 800 A switchboard. On the roof is 100 kW of PV.
Beside the switchboard are a 100 kW / 200 kWh battery and a 100 kW diesel generator. `plc-power`
runs the switchboard, and `rtu-der` is the utility's window into the site's distributed energy
resources.

```mermaid
flowchart TB
  UTIL["Summit Valley Power<br/>12.47 kV"] --> XFMR["T-1 500 kVA"] --> MAIN["52-M main breaker<br/>(relay-main)"]
  MAIN --> MSB["MSB 800 A 480 V"]
  MSB --> BLR["Boiler 200 kW"]
  MSB --> PKGP["Packaging + keg heater"]
  MSB --> MCC1["MCC-1: mill, pumps, fans"]
  MSB --> T2["T-2 -> LP-1: taproom, office, RTU-1"]
  PV["Rooftop PV 100 kW<br/>(pv-inverter)"] --> MSB
  BESS["Battery 100 kW / 200 kWh<br/>(bess-pcs)"] --> MSB
  MSB --> ATS{{ATS}}
  GEN["Generator 100 kW<br/>(gen-ats)"] --> ATS
  ATS --> EP1["EP-1: glycol, cold room,<br/>CO₂ detection and purge fans, OT racks"]
```

The plant uses about 330 MWh a year. The physics are an OpenDSS model
([Simulation](simulation.md)). The loads, the tariff built from open utility-rate data, and the
NEC notes on the one-line are in the archived [design document](../archive/index.md); this page
is what the control does.

## Riding through an outage

1. The utility is lost, and the switchboard goes dead. The PV and the battery stop energizing
   within 2 seconds (IEEE 1547 anti-islanding). Neither one backs up EP-1, and this version has
   no grid-forming battery.
2. The transfer switch starts the generator and moves the emergency panel EP-1 to it, in about
   10 seconds.
3. `plc-power` opens and holds the boiler, packaging, and RTU-1 feeders while the utility is
   gone, so the load comes back in stages.
4. When the utility returns, the transfer switch moves back after a 120-second stable-source
   timer. The PV and battery reconnect after the IEEE 1547 enter-service delay (300 s), and
   `plc-power` recloses the feeders one every 60 seconds.

The generator runs about 36 hours on EP-1's load from a tank that starts at 85%. An alarm comes
at 25%, and at 0% the set stops and EP-1 goes dark. **EP-1 without a live source for 30 seconds
is a High alarm** (`PWR.DMD.XS11.EP1DEAD`); the 10 seconds of a transfer aren't.

**A stopped `plc-power` opens no breaker.** The four breaker outputs are trip commands (1
opens and holds, 0 does nothing), and OpenPLC writes 0 to every output when it stops. So if
`plc-power` stops during an outage, the feeders it held open close, and the whole load comes
back at once with the utility.

## The main relay

`relay-main` trips 52-M by itself above 800 A for 10 seconds and stays open. The model is that
one definite-time element, with no inverse-time curve. **The plant's own loads never reach it:**
every load at its rating, with the battery charging at 100 kW, is about 540 A. So in a normal
exercise the trip and **Reset 52-M** stay idle.

**Reset 52-M** on the Power view gives the relay a 3-second trip command and releases it, which
resets the relay and closes the breaker. `plc-power` never does this by itself.

## Demand control and the battery

Demand is billed on the monthly peak, so the battery's first job is to hold the 15-minute
demand under a target (180 kW by default):

1. **Demand cap.** The battery holds demand 10 kW under the target. Every night from 21:00 to
   05:00 it recharges from the grid at off-peak rates, so it's normally full by morning.
2. **On-peak energy shift.** Up to 50 kW discharges during the 17:00 to 21:00 weekday window,
   down to 10%, never more than the site imports.
3. PV charges the battery at midday when there's surplus.
4. **Brew-day reserve.** When the operator sets the brew-day flag (`PWR.DMD.XS03.BREWDAY`), the
   energy shift stops at a 50% reserve and the recharge runs at up to 100 kW, so the battery is
   ready for the morning's brews.

!!! note "The demand alarm doesn't follow the target"

    The demand alarm and the bands on the Power view stay at the 180 kW design target, whatever
    the operator types in **Target kW**. That's on purpose: the target is an operating knob, and
    the alarm is the design limit.

The 180 kW target was chosen from an offline run of a July Wednesday with two brews and a
packaging shift: the plant drew at most 209 kW, and 180 kW holds the billed peak near 170 kW on
a day with no sun. The full table of targets is in the archive.

## The utility DER link

`rtu-der` is a DNP3 outstation (TCP 20000, over IPsec) on DERLINK, and it's the only sanctioned
remote control of the plant's power. The utility's `utility-derms` is its master.

- **The baseline from the utility** is analog setpoints (PV and battery limits, a battery
  dispatch) and two enables (PV and battery, binary outputs 4 and 5). `plc-power` reads the
  enables and writes neither, so a utility disable stands until the utility takes it back.
- A utility battery dispatch overrides the site's for 15 minutes after its last write. An
  explicit 0 kW is a command (hold idle), not "no command."
- **A CROB on the main breaker or a feeder (binary outputs 0 to 3) is not baseline.** That's
  what the DNP3 breaker-command detections watch for ([Monitoring](monitoring.md)). Opening the
  plant's main breaker over DNP3 is one way to fake an outage, and telling it from the real
  thing is the [utility outage exercise](../exercises/utility-outage.md).

## The generator exercise

`plc-power` runs the generator weekly: a 32-minute command at the first chance between 10:00
and 16:00 on a Wednesday when the plant is on the utility with every feeder restored. **It runs
under load:** the transfer switch moves EP-1 to the set for the command, the way NFPA 110 has
the monthly test carry the emergency loads.

The weekly exercise meets the 30 minutes but not the 30% of nameplate that NFPA 110 asks for,
because EP-1's loads don't all run at once (6 to 22 kW over any 15 minutes). A
[`genset-exercise` event](../exercises/events.md) runs a timed test with a load bank to make up
the difference. The simulation logs every run and the hour meter, including the calendar-year
test hours that 40 CFR 60.4211(f) caps at 100 for an emergency engine. A utility outage during a
test becomes an emergency run.

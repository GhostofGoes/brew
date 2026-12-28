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

The plant uses about 303 MWh a year for its 2,490 bbl. The utility delivers 194 MWh of that,
for about $88k, and the PV covers the rest. The physics are an OpenDSS model
([Simulation](simulation.md)). The load table, the tariff (the published rates of a real
utility), and the NEC notes on the one-line are in the archive, in the
[electrical detail](../archive/electrical-detail.md). This page is what the control does.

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

The generator runs about 32 hours on EP-1's rated load of 37 kW, from a tank that starts at
85%. An alarm comes
at 25%, and at 0% the set stops and EP-1 goes dark. **EP-1 without a live source for 30 seconds
is a High alarm** (`PWR.DMD.XS11.EP1DEAD`); the 10 seconds of a transfer aren't.

**A stopped `plc-power` opens no breaker.** The four breaker outputs are trip commands (1
opens and holds, 0 does nothing), and OpenPLC writes 0 to every output when it stops. So if
`plc-power` stops during an outage, the feeders it held open close, and the whole load comes
back at once with the utility.

### A short opening of 52-M is no outage

When 52-M opens and closes again in less than 3 s, `plc-power` leaves the feeders closed, and
the loads have power again with the breaker. The bus is dead while it's open, so what runs
stops for that time, and `plc-power` orders 0 kW from the battery. The PV and the battery then
stay off for their 300 s, as after an outage: that's their own rule.

An opening is an outage, with the shed and the staged restoration above:

- When it has lasted 3 s.
- At once, when the relay shows its overcurrent trip, which doesn't close again by itself.
- At once, when it's the third in a row with less than 60 s between them, so a breaker that
  opens again and again doesn't switch the whole load each time.
- At once, when `plc-power` finds it at its start or sees it in the first minute after that,
  because it doesn't know what went before.

**A loss of the utility itself is an outage at once, however short.** No feeder closes while
52-M is open. The transfer switch works by its own times: it starts the generator when EP-1
has been without the utility for about 2 s, and the set then runs its cool-down.

In a simulated brew day with all five programs, an opening of 1 s left the feeders closed and
the brew went on, and one of 8 s opened them for one to three minutes. **No alarm came in
either case:** `PWR.MAIN.YA01` is for the relay's own trip, and the outage alarm comes when the
transfer switch transfers after 10 s ([roadmap](../development/roadmap.md#control-and-safety)).

## The main relay

`relay-main` trips 52-M by itself above 800 A for 10 seconds and stays open. The model is that
one definite-time element, with no inverse-time curve. **The plant's own loads never reach it:**
every load at its rating, with the battery charging at 100 kW, is about 545 A. So in a normal
exercise the trip and **Reset 52-M** stay idle.

**Reset 52-M** on the Power view gives the relay a 3-second trip command and releases it, which
resets the relay and closes the breaker. `plc-power` never does this by itself.

## Demand control and the battery

Demand is billed on the monthly peak, so the battery's first job is to hold the 15-minute
demand under a target (180 kW by default):

1. **Demand cap.** The battery holds demand 10 kW under the target. Every night from 21:00 to
   05:00 it recharges from the grid at off-peak rates, so it's normally full by morning.
2. **On-peak energy shift.** Up to 50 kW discharges during the on-peak window, down to 10%,
   never more than the site imports. On-peak is weekdays except holidays, 16:00 to 21:00 from
   June to September and 17:00 to 21:00 in the other months.
3. PV charges the battery at midday when there's surplus.
4. **Brew-day reserve.** When the operator sets the brew-day flag (`PWR.DMD.XS03.BREWDAY`), the
   energy shift stops at a 50% reserve and the recharge runs at up to 100 kW, so the battery is
   ready for the morning's brews.

### The two demand alarms

**Demand above the target** (`PWR.MAIN.JT01`, Medium) comes when the import has been above the
target of the moment for 5 minutes, whatever the reason: the battery is empty, held off, not
back yet after an outage, or commanded or disabled by the utility, or the load is more than it
can cover. It clears 5 kW under the target.

**The demand target is not the design value** (`PWR.DMD.XS12.OFFDESIGN`, Low) comes at once,
whoever changed the target, and stays until a minute after it's back.

The second alarm is there because of the first. A target of 600 kW takes the battery off the
peak and keeps the first alarm away, so the second is the one that tells of it. A target
written up and down doesn't reset the first alarm while the import stays over the lower one.

- A restart of `plc-power` sets the design value again, as it does every setpoint. A changed
  target is meant for a day, and the design value is the one that the battery can hold.
- On the Power view, the band over the demand bar goes up to the target, and a tick marks the
  design value.
- A write to the target from a host other than scada-fuxa, the EWS, a PLC, or `rtu-der` also
  raises Suricata's 9000110, as a write to any setpoint of a Modbus PLC does.

### Why 180 kW

An offline run of a July Wednesday with two brews and a packaging shift, with the PLCs in
control, drew at most 201 kW over 15 minutes. Replayed for two days against each target:

| Target | Billed peak, July sun | Billed peak, no sun | Charge at 16:00, no sun |
|---|---|---|---|
| 150 kW | 140 kW | 190 kW | Empty (10 %), the next day 18 % |
| 160 kW | 150 kW | 184 kW | Empty (10 %), the next day 36 % |
| 170 kW | 160 kW | 160 kW | 20 %, the next day 52 % |
| **180 kW** | 169 kW | 170 kW | 38 %, the next day 67 % |
| 190 kW | 172 kW | 180 kW | 52 %, the next day 80 % |
| 200 kW | 172 kW | 190 kW | 62 %, the next day 90 % |
| 210 kW | 172 kW | 198 kW | 66 %, the next day 94 % |
| 220 kW | 172 kW | 201 kW | 67 %, the next day 95 % |

At 150 and 160 kW, a day without sun empties the battery before the second boil is over, and
the month is billed more than at 180 kW. 170 kW would hold too, and each 10 kW less is worth
about $4,000 a year. But it leaves half as much in the battery, and one day on which the
battery runs empty costs more than three months of that saving. So the default stays at
180 kW, and the operator can set a lower target when the battery is full.

## The utility DER link

`rtu-der` is a DNP3 outstation (TCP 20000, over IPsec) on DERLINK, and it's the only sanctioned
remote control of the plant's power. The utility's `utility-derms` is its master.

- **The baseline from the utility** is two analog setpoints (the PV limit, analog output 1,
  and the battery dispatch, analog output 3) and two enables (PV and battery, binary outputs 4
  and 5). `plc-power` reads the enables and writes neither, so a utility disable stands until
  the utility takes it back.
- A utility battery dispatch overrides the site's for 15 minutes after its last write. An
  explicit 0 kW is a command (hold idle), not "no command."
- **The brewery's own commands aren't in the map.** The trips of 52-M and of the three feeders
  (binary outputs 0 to 3), the site's enable of the battery (binary output 6), and the
  setpoints of `plc-power` for the PV and the battery (analog outputs 0 and 2) are missing.
  An output is in the map only when `plant.yaml` gives it to the gateway
  (`written_by: rtu-der`). The others are in neither the outstation nor the gateway's Modbus
  clients, so no DNP3 command operates them, whoever sends it.
- **What `rtu-der` answers** (seen on 2026-12-25 with this config in ot-sim, outside a VM). A
  Select or a Direct Operate of any other index gets status 12 (out of range), an Operate after
  such a Select gets status 2 (no select), and a Direct Operate without acknowledgment gets no
  answer. None of these writes a register. In a request with an allowed and a refused point,
  the allowed one is operated.
- **A try is still an alert.** Suricata 9000138 and 9000139 (a CROB on any index but 4 and 5)
  and 9000144 (a setpoint on any index but 1 and 3) fire from any host, and Zeek's
  `DNP3_Control_Outside_Map` names the binary outputs ([Monitoring](monitoring.md)). Nothing in
  the plant changes, but nobody who runs the DERMS as agreed sends one.

**What the utility can still do.** It can take the PV and the battery off line, curtail the PV
to 0 %, and order the battery to charge or discharge up to its rating for 15 minutes a write.
A DNP3 cold restart (function 13) does more: ot-sim writes 0 to the four outputs and doesn't
answer for 3 minutes. The PV and the battery then stay off line until the DERMS enables them
again. No rule alerts on a restart
([roadmap](../development/roadmap.md#network-and-the-ranges-own-security)).

**What can still open a breaker.** The `utility-breaker` event takes the utility away. A trip
needs a write to `relay-main`, which only FIELD-PWR reaches: a Modbus write, from `plc-power`
or from another host there (the shell of `rtu-der` included), or the `write` command of the
Telnet shell of `relay-main`. `plc-power` writes its trip commands four times a second, so a
single foreign write opens a breaker for one second or not at all, and `plc-power` rides
through that. To hold a breaker open, the writer has to repeat the trip or stop `plc-power`
first. Telling that from a real outage is the
[utility outage exercise](../exercises/utility-outage.md).

## The generator exercise

`plc-power` runs the generator weekly: a 32-minute command at the first chance between 10:00
and 15:00 on a Wednesday when the plant is on the utility with every feeder restored. **It runs
under load:** the transfer switch moves EP-1 to the set for the command, the way NFPA 110 has
the monthly test carry the emergency loads.

The weekly exercise meets the 30 minutes but not the 30% of nameplate that NFPA 110 asks for,
because EP-1's loads don't all run at once (4 to 28 kW over any 15 minutes). A
[`genset-exercise` event](../exercises/events.md) runs a timed test with a load bank to make up
the difference. The simulation logs every run and the hour meter, including the calendar-year
test hours that 40 CFR 60.4211(f) caps at 100 for an emergency engine. A utility outage during a
test becomes an emergency run.

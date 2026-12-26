---
description: How the cellar's CO2 detection, purge fans, carbonation inhibit, and supply shutoff work, what each failure does, and what a rogue write can't do.
tags:
  - role:red-team
  - role:blue-team
  - role:operator
  - component:openplc
  - component:ot-sim
  - zone:bas
  - zone:field
  - protocol:bacnet
  - protocol:modbus
---

# CO₂ life safety

Fermentation makes CO₂, the plant pipes more of it in to carbonate the beer, and it's heavier
than air. A cellar is a low room full of tanks. People have died this way, in real breweries.

So the range has a gas detection system, built the way a code-compliant one is, and it's the
most interesting target in the building. This page is how it works, and where it can and
can't be beaten.

## The idea: relays, not networks

**No supervisory host is in the safety path.** Detection and the trips are in the BAS
controller (`bas-vent`) and in hardwired relay contacts. The PLCs add an inhibit, a latch, and
an operator reset. The HMIs only display.

```mermaid
flowchart LR
  s["4 cellar sensors<br/>+ tank, filler, cold room"] --> bv["bas-vent<br/>(local logic)"]
  bv -- "tier 1: 5,000 ppm" --> fans["Purge fans"]
  bv -- "relay 1 opens at tier 2:<br/>15,000 ppm" --> rc["rio-cellar DI<br/>CEL.SYS.XS01.CO2_OK"]
  rc --> pc["plc-cellar<br/>carbonation inhibit"]
  bv -- "relay 2 opens at tier 3:<br/>30,000 ppm" --> sol["Bulk CO₂ valve solenoid"]
  bv -- "relay 2" --> ru["rio-utilities DI<br/>UTL.CO2.XS01.CO2_OK"]
  ru --> pu["plc-utilities<br/>latch + reset"]
  bv -- "tier 3" --> horn["Horns and strobes"]
```

Every area has the same three tiers:

| Tier | At | What happens | Who does it |
|---|---|---|---|
| 1 | 5,000 ppm | Both cellar purge fans start. In the other areas, the area exhaust runs | `bas-vent`, by itself |
| 2 | 15,000 ppm | Relay 1 opens: carbonation and hop-port CO₂ purges are inhibited | The relay, then `plc-cellar` |
| 3 | 30,000 ppm | Relay 2 opens: the bulk CO₂ valve closes and the shutoff latches. Horns and strobes | The relay and the wiring, then `plc-utilities` |

## Detection and ventilation

Four low-mounted sensors in the cellar feed the logic of `bas-vent`, which acts on the highest
of the four. `bas-vent` is also the gas detection controller for the other CO₂ areas, with one
low sensor each at the bulk tank and vaporizer, the filler, and the cold room and draft system.

Tier 1 in one of the other areas runs its exhaust (`FAC.VENT.FAN03.CMD`) and sets
`FAC.VENT.AY02.TIER1`. Tier 3 anywhere sounds the horns and strobes (`FAC.VENT.XA01.CMD`).

## Carbonation inhibit (tier 2)

The gas detection relay output of `bas-vent` is wired to a discrete input of `rio-cellar`,
`CEL.SYS.XS01.CO2_OK`. **The relay is de-energize to trip.** It's closed (TRUE) only while the
sensed CO₂ is below tier 2, and the detection panel works and has power.

While the contact is open, `plc-cellar` sets `CEL.SYS.XS01.CO2_INHIBIT`. It forces both bright
tank carbonation valves (`FCV01.OUT`) to 0, closes the hop-port CO₂ purge valve, and holds a
dry-hop sequence in its purge step.

- The inhibit clears only after the contact has been closed again for 60 s, so a tier that
  chatters doesn't cycle the carbonation stones. The tier itself clears when the sensed value
  falls 10 % below it.
- **At startup, carbonation is inhibited**, and it's released 60 s after the first healthy
  report. An unpowered panel would behave the same way.

## Supply shutoff (tier 3)

Denver's CO₂ policy (under IFC 5307) wants an automatic shutoff of the CO₂ supply at 30,000
ppm that fails closed on loss of power or of detection. It's built like the inhibit, with a
second relay.

**The relay is wired in series with the solenoid of the bulk CO₂ main valve**
(`UTL.CO2.XV01.CMD`), and also to a discrete input of `rio-utilities`, `UTL.CO2.XS01.CO2_OK`.
It's closed only while no area is at tier 3 and the panel is healthy and has power. When it
opens, the valve closes whatever any PLC commands. The fail-closed part is in the wiring, not
in software. The limit switch of the valve (`UTL.CO2.ZSO01.PV`) reports the real position.

`plc-utilities` adds the latch and the reset:

- When the relay opens, it drops its command and latches `UTL.CO2.XS02.SHUTOFF` (a High
  alarm).
- Only the operator's reset (`UTL.CO2.XC01.RESET`, from scada-fuxa) clears it, and only once
  the relay has been healthy for 60 s.
- The latch arms the first time the relay is healthy after the PLC starts, so a power-up isn't
  a trip.
- **The latch is an internal, retained variable, and the tag is its copy.** Neither a restart
  of the PLC nor a write to the tag reopens the supply.

### Why plc-utilities, and not plc-cellar

The valve is on `rio-utilities` and belongs to the I/O of `plc-utilities`. If `plc-cellar`
commanded it, a PLC-to-PLC write over CTRL would sit in a life-safety path, which is exactly
what the design rules out. The cellar relay also trips at half the set point of the policy, and
covers only the cellar, so it would miss a release at the tank or the filler.

## The detection panel's battery

The panel is on the emergency panel EP-1, and its battery carries it for 24 hours. EP-1 charges
an empty battery in 48 hours.

Without the battery, the 10 s until the generator carries EP-1 would be a loss of detection,
and every outage would latch the CO₂ supply shut until an operator resets it. With it, only
the valve is without power for that time. The supply header falls from 60 to about 35 psig, the
filler holds only below 25, and the valve opens again by itself.

!!! note "Where the 24 and the 48 hours come from"

    IFC §916.5 asks for standby or emergency power for a gas detection system, and gives no
    time. The code's general minimum for standby power is 2 hours (§1203.1.5). Both numbers
    here come from NFPA 72 (2025 edition): a secondary supply that runs the system for at least
    24 hours (10.6.7.2.1), and a charger that fills the batteries again within 48 hours of one
    such discharge (10.6.10.3.2). The range has no fire alarm system, so for this panel NFPA 72
    is a model and not a duty. But makers build to the same time: a CO₂ alarm for beverage gas
    takes a battery unit with 24 hours of standby.

### A dead battery, and the trouble signal

The `battery-fail` action of the `gas-detection` event kills the battery, and
`battery-restore` fits a new one. So an exercise can train the loss of detection that an
outage then causes ([A dead battery in the gas detection](../exercises/detection-battery.md)).

Real panels commonly supervise their battery and have a trouble contact, so the range has one
too: `FAC.VENT.XS02.TROUBLE`, a binary input of `bas-vent`. It's on for a dead battery, for a
loss of EP-1, and for a failed panel, and doesn't say which. A lamp on the Building view of
bas-fuxa shows it.

**It raises no alarm, on purpose.** The site wired the contact to the building controller and
nobody gave it an alarm, so only an operator who looks at the panel's lamp finds the dead
battery before the outage does. scada-fuxa doesn't read the point. A real site would alarm on
it, and send it to the fire alarm system.

The exercise of the generator doesn't find the battery either. In the simulation, the transfer
switch moves EP-1 between two live sources without a moment in the dark, on the way back too.
A real open-transition switch has a short one, and whether a panel rides through it depends on
its power supply.

## What each failure does

This is the table to study, whichever team you're on.

| Failure | Effect on the interlock |
|---|---|
| A BBMD (`ot-svc` or `bas-bbmd`), the BBMD conduits, or `fw-ot` | None. The relay path is hardwired. scada-fuxa loses its CO₂ display, and its BACnet tags go stale (FUXA keeps the last value) |
| scada-fuxa or bas-fuxa down | None. Only the display and the BAS alarms are lost |
| BACnet on `bas-vent` down | None. Ventilation and the relay are the local logic of the controller |
| EP-1 dead, for up to 24 h (a transfer to the generator takes about 10 s) | The panel runs on its battery: the readings, the tiers, the horns, and both relays go on, and the trouble signal of the panel is on. The solenoid of the bulk CO₂ valve has no power, so the valve closes, and it opens again with EP-1. Nothing latches. **The purge fans are on EP-1 too, and don't run** |
| EP-1 dead until the battery of the panel is empty | Both relays drop: carbonation is inhibited, and the CO₂ supply shuts off and latches. The readings stay at their last value, and no tier or horn is on. The purge fans are commanded on, and run when EP-1 is back |
| The battery of the panel dead (the `gas-detection` event, `battery-fail`) | None while EP-1 is live: only the trouble signal is on. With the next loss of EP-1, the 10 s until the generator carries it included, both relays drop: carbonation is inhibited until 60 s after EP-1 is back, and **the CO₂ supply shuts off and latches until the operator resets it**. When the generator runs out of fuel they drop again. A new battery starts empty, so it carries the panel only after EP-1 has charged it |
| CO₂ at or above 15,000 ppm | Relay 1 drops: carbonation and hop-port purges are inhibited until the sensed value falls 10 % below the tier and the release delay passes |
| `rio-cellar` or the FIELD-CEL link down | The Modbus master of `plc-cellar` keeps the last input values, so **the inhibit holds its last state** |
| `plc-cellar` stopped | The runtime writes 0 to every output, once, as it stops, so the stones close and the purge of the hop port ends. The glycol valves, the knockout inlets, and the tank outlets close, the transfer pump loses its permissive, and the spunding valves shut, so a tank that ferments vents through its relief valve. A program upload does the same for the minutes that the compile takes. Without a PLC, the cellar autopilot takes over after 300 s and honors the relay itself |
| CO₂ at or above 30,000 ppm in any area | Relay 2 drops: the bulk CO₂ valve closes through its solenoid, and `plc-utilities` latches the shutoff. A leak on the supply piping stops as the header bleeds down |
| The gas detection panel failed (the `gas-detection` event) | Both relays drop. The readings stay at their last value, and no tier or horn is on. The purge fans and the area exhaust run, because nothing watches the rooms |
| `rio-utilities` or the FIELD-UTL link down | The valve still closes on a trip, because its solenoid is on the relay and not on the RIO. `plc-utilities` keeps the last input values, so **its latch may not set** |
| `plc-utilities` stopped | The runtime writes 0 to every output as it stops: the bulk CO₂ valve closes and the supply header bleeds down within a minute. The glycol pumps, the chiller, the boiler, and the air compressor stop too. After 300 s without a PLC, the utilities autopilot takes over and opens the valve again, unless it has latched a shutoff |
| **A rogue write of 1 to the coil of the valve** | **None for the trip.** The solenoid has no power while the relay is open. The write is detected (Suricata 9000170 and 9000171, Zeek `Life_Safety_Write`) |

The two rows about a RIO going quiet are real gaps. A RIO heartbeat would let the PLC fail safe
there, and it's on the [roadmap](../development/roadmap.md).

## So where's the attack surface?

The relays can't be written. Here's what can:

- **The purge fans.** They're BACnet outputs of `bas-vent`, and a BACnet command at a higher
  priority overrides the controller's own logic until somebody releases it. bas-fuxa and the
  EWS are allowed writers. [CO₂ leak with the purge fans stopped](../exercises/co2-fans-stopped.md)
  is that attack.
- **The view.** scada-fuxa and bas-fuxa only display. An operator who sees old values doesn't
  respond.
- **The release itself.** A spunding setpoint above the relief limit makes a fermenter vent
  into the cellar. [Rogue Modbus master](../exercises/rogue-modbus-master.md) is that one.
- **The latch, sideways.** With `rio-utilities` or FIELD-UTL down, the latch may not set, so
  the supply may come back by itself when the tier clears.

## What's simplified

- The building part of the simulation computes the relay states, and other parts republish
  them as the RIO points. So a crash of the `bas-vent` process doesn't drop the relay, which a
  real controller failure would.
- `ci` has no building simulation and no bright tank, so the inhibit point doesn't exist
  there.
- The three other areas are well-mixed volumes: the tank room, the filler area (the packaging
  hall), and the cold room. A `co2-leak` event opens a leak on the supply piping in one of
  them ([the table below](#a-leak-on-the-supply-piping)). A leak upstream of the valve (the
  tank itself) isn't modeled.
- The policy also asks for an annunciator panel outside the hazard areas, and supervision by
  the fire alarm system. The range has the horns and strobes as a BACnet output, and no fire
  alarm system.
- The 5 minutes of alarm after 24 hours of standby aren't modeled.

## A leak on the supply piping

The table gives the flow of a `co2-leak` event at the 60 psig of the supply header. The flow
follows the header's pressure, which it lowers by 0.02 psi for each standard liter a minute,
and comes out of the bulk tank. **So the shutoff stops the leak, where it trips.**

| `rate` | Flow at 60 psig | Tank room, 100 m³ | Filler area, 1,200 m³ | Cold room, 60 m³ |
|---|---|---|---|---|
| `low` | 2 g/s: a hole of 1.5 mm | Tier 1. Levels off near 5,900 ppm | Tier 1 after about two hours. Stays below 6,000 ppm | Tier 1. Levels off near 10,700 ppm |
| `medium` | 10 g/s: a hole of 3.4 mm | Tier 2. Levels off near 25,500 ppm | Tier 1 after 13 minutes. Levels off near 6,200 ppm | Shutoff after about 7 minutes |
| `high` | 40 g/s: a broken 1/4 in line. At the filler 200 g/s: its broken 3/4 in branch | Shutoff after about 3 minutes | Tier 2 after about 7 minutes, shutoff after about 19 | Shutoff after about 1.5 minutes |

The event lasts 600 s unless it names a `duration`, so at the filler only a longer one
(1800 s) reaches the shutoff.

The numbers of the filler area come from a hall of 2,100 ft² that's 20 ft high, with an
exhaust of 1.0 m³/s from tier 1 on (the policy's 1 cfm/ft²) and general ventilation of
0.3 m³/s. The broken branch is 5 m of 3/4 in copper pipe. With the header's droop it passes
66 g/s, and the header falls to about 20 psig: its low-pressure alarm comes a minute later,
and below 20 psig the fillers hold. The hall takes 43 kg of CO₂ before its sensor reads
30,000 ppm.

---
description: An attack walkthrough - a new host on the cellar's field network fights the PLC over a fermenter's spunding setpoint until the relief valve lifts.
attack:
  - T0848
  - T0836
  - T0806
  - T0858
  - T0880
tags:
  - role:red-team
  - role:blue-team
  - component:openplc
  - component:ot-sim
  - component:cm-viz
  - zone:field
  - protocol:modbus
---

# Rogue Modbus master

| | |
|---|---|
| **Goal** | Red: over-pressure a fermenter from the field network. Blue: catch a host that doesn't belong, and a writer that isn't the PLC |
| **Roles** | Red team, blue team, operators |
| **Time** | Open. In the harness, the relief valve lifts a little under an hour in |
| **Variant** | `lite` or `full` (a SOC only in `full`) |
| **ATT&CK for ICS** | [T0848](https://attack.mitre.org/techniques/T0848/) Rogue Master, [T0836](https://attack.mitre.org/techniques/T0836/) Modify Parameter, [T0806](https://attack.mitre.org/techniques/T0806/) Brute Force I/O, [T0858](https://attack.mitre.org/techniques/T0858/) Change Operating Mode, [T0880](https://attack.mitre.org/techniques/T0880/) Loss of Safety |

**Nothing scripts this one on the range either.** The pictures come from the offline harness
of cm-viz (scenario `spunding-attack`), where no PLC runs.

## Background, in three sentences

A fermenting tank makes CO₂, and a spunding valve holds the head pressure at a setpoint by
venting the rest. The vessel is rated for 15 psig, and a relief valve lifts there. If the
spunding setpoint is above the relief limit, the spunding valve never opens, the pressure
climbs to the limit, and the relief valve vents straight into the cellar.

## What red does

The target is `CEL.FV102.PCV01.SP`, the spunding setpoint of FV-102, on `rio-cellar`
(10.20.12.10) on FIELD-CEL. It's in psia, and the site ambient is 12.1 psia.

1. **Get onto FIELD-CEL.** The field VLANs are unrouted islands: only the field interface of
   `plc-cellar` (10.20.12.1) and `rio-cellar` belong there. Getting a host onto one is most of
   the work.
2. **Write the setpoint, and keep writing it.** The harness writes 30 psig (42.1 psia) every
   minute. The positioner holds it at the top of its range, 40.0 psia (27.9 psig).
3. **Deal with the PLC.** This is the catch: **a running `plc-cellar` writes its own setpoint
   back within a second, and then nothing happens.** The attack needs the PLC stopped or
   displaced. And a stopped PLC writes 0 to every output as it stops, which shuts the spunding
   valves anyway.

With the PLC stopped, the cellar autopilot takes over after 300 s. A rogue master that keeps writing keeps
the autopilot out too: it takes control back 300 s after the last write.

![The cm-viz Fermenters scene 57 minutes in: FV-102 at 14.6 psig with its relief valve lifted](../examples/viz-fermenters-psv-lift.png)

In the harness, FV-102 reaches 14.6 psig 57 minutes in, its relief valve lifts, and it vents
25 g/s into the cellar. From there it's a [CO₂ leak](cellar-co2-leak.md) that nobody injected.

## What each team can see

??? success "Operators"

    On the Cellar screen: the spunding setpoint of FV-102 at 40.0 psia, its head pressure
    climbing, a triangle flag (high) under the pressure scale, and the high-pressure alarm in
    the list. Later, a green ring around FV-102 on the Cellar CO2 plan, and the sensors
    climbing.

    ![The Cellar screen just before the relief valve lifts, with the high-pressure alarm in the list](../examples/fuxa-scenario-spunding-attack-cellar.png)

    If the PLC was stopped to make room for the attack, the operators see that first: every
    output of the cellar at 0, and the status of the PLC.

??? success "Blue team"

    This one is loud, if FIELD-CEL is mirrored (it is, in `full`).

    | Detection | Why it fires |
    |---|---|
    | Suricata 9000140, Zeek `Field_Host_Unknown` | A host that isn't in the plant inventory spoke on a field VLAN |
    | Suricata 9000110 | A Modbus write from a host other than scada-fuxa, the EWS, a PLC, or `rtu-der` |
    | Suricata 9000150, Zeek `PLC_REST_Unexpected_Client` | If red stopped the PLC through its API from a host other than the EWS |
    | Wazuh 100412 | If red stopped the PLC with `cm_plc_tool.py` on the EWS |

    A known gap applies: the Modbus rules can miss a write on a session that Suricata picked
    up midstream ([Monitoring](../range/monitoring.md#known-gaps-in-malcolm)). A new host opens
    a new session, so this attack doesn't get that lucky.

??? question "What if red writes through the PLC instead of around it?"

    A write of the setpoint to `plc-cellar` over Modbus, from scada-fuxa or the EWS, is a
    normal operator action and raises nothing. But the PLC is still in charge then: with
    **Profile on**, it writes its own setpoint. Red would have to switch the fermenter to
    **By hand** first, and an operator can see that on the Cellar screen.

??? question "Why isn't the relief valve the end of the story?"

    The relief valve did its job: the vessel didn't burst. But it vented into a room with
    people in it. From here the gas detection takes over, and the question becomes whether the
    purge fans run ([CO₂ leak with the purge fans stopped](co2-fans-stopped.md)). Chain the two
    for an advanced exercise.

## Reset

1. Remove the rogue host, or stop its writes.
2. Start `plc-cellar` again if it was stopped
   ([Troubleshooting](../get-started/troubleshooting.md#a-plc-stopped-by-itself-and-all-its-outputs-are-0)).
   It writes its own setpoints within a second.
3. Let the cellar clear, and acknowledge the alarms.

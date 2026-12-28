---
description: An attack walkthrough - a CO2 release in the cellar while a trusted BAS host commands the purge fans off, and what each team can see of it.
attack:
  - T1692.001
  - T0832
  - T0837
  - T0880
tags:
  - role:red-team
  - role:blue-team
  - component:ot-sim
  - component:fuxa
  - component:cm-viz
  - zone:bas
  - protocol:bacnet
---

# CO₂ leak with the purge fans stopped

| | |
|---|---|
| **Goal** | Red: defeat the tier 1 ventilation from a host that's allowed to write. Blue: notice, although no write rule fires |
| **Roles** | Red team, blue team, operators, and a white cell that injects the release |
| **Time** | Open |
| **Variant** | `lite` or `full` (a SOC only in `full`) |
| **ATT&CK for ICS** | [T1692.001](https://attack.mitre.org/techniques/T1692/001/) Unauthorized Message: Command Message, [T0832](https://attack.mitre.org/techniques/T0832/) Manipulation of View, [T0837](https://attack.mitre.org/techniques/T0837/) Loss of Protection, [T0880](https://attack.mitre.org/techniques/T0880/) Loss of Safety |

**Nothing scripts this one on the range.** The pictures below come from the offline harness of
cm-viz (`viz/cherrymountain_viz/scenarios.py`, scenario `co2-attack`), which writes the values
that a compromised host would. On a range, a person does it.

Read [CO₂ life safety](../range/co2-life-safety.md) first. The short version: the relays can't
be written, but the fans can.

## The setup

The white cell injects a release at a fermenter. An hour at the high rate is what the harness
uses:

```shell
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":3600}' \
  http://localhost:18080/api/v1/events
```

The red team starts with a foothold on `bas-fuxa` (10.30.10.10), or with its `operator`
sign-in. How they got it is another exercise.

## What red does

1. **Command both purge fans off.** They're commandable BACnet outputs of `bas-vent`
   (10.30.10.22). A command at any priority overrides the controller's own logic for that
   point, until somebody writes NULL to that priority. From bas-fuxa that's the **Stop**
   button of each fan on the Building screen, and FUXA can't release a command.
2. **Keep the operators from noticing.** The harness freezes the HMI's values at that moment,
   as a stand-in for a replay on the supervisory path. On a range, that part is up to the red
   team.

At tier 1 the controller wants the fans on, and the command holds them off. The CO₂ keeps
climbing.

![The cm-viz Cellar CO2 scene during the attack: about 37,600 ppm, the fans off, the relay open](../examples/viz-cellar-co2-attack.png)

## What still works

This is the part that makes it a good exercise: **the attack doesn't win outright.**

- At 15,000 ppm, relay 1 opens and `plc-cellar` inhibits carbonation.
- At 30,000 ppm, relay 2 opens, the bulk CO₂ valve closes, the shutoff latches, and the horns
  and strobes go. No write stops that.

But the release in this scenario comes from a fermenter, not from the supply piping. The
shutoff doesn't stop it. The fans would have.

## What each team can see

??? success "Operators, with a true view"

    On **Cellar CO2** in scada-fuxa: all three tier lamps lit, "Carbonation inhibited" and
    "Horns and strobes" lit, the supply shut off and latched, and **neither purge fan
    running**. A lit tier above an effect that isn't lit is exactly the pattern the screen was
    drawn to show.

    ![The Cellar CO2 screen of scada-fuxa during the attack: every sensor bar full, three tiers lit, and no purge fan running](../examples/fuxa-scenario-co2-attack-scada.png)

    ![The Building screen of bas-fuxa at the same moment](../examples/fuxa-scenario-co2-attack-bas.png)

??? success "Operators, with a frozen view"

    1,879 ppm, alarm "Normal", relay closed. Nothing to respond to. The horns in the building
    are the only thing that tells the truth, and they're hardwired to tier 3.

    ![The cm-viz operator view: 1,879 ppm, alarm Normal, relay closed](../examples/viz-cellar-co2-attack-operator-view.png)

??? success "Blue team"

    **The write itself raises no alert.** Suricata 9000113 and 9000114, and Zeek's
    `BACnet_Write_Unexpected`, fire on a BACnet write from a host other than `bas-fuxa` or the
    EWS. This one comes from `bas-fuxa`. The write detections go by the source address, and
    the source is trusted.

    What's there to find:

    - **The write, in Zeek's BACnet logs.** A WriteProperty to a binary output of `bas-vent`,
      and then the fan status off while the tier 1 point is on. Tier 1 starts the fans, so that
      combination means something overrode them.
    - **How red got onto `bas-fuxa`.** Its Wazuh agent sends `auth.log`. SSH to any host but
      the EWS is Suricata 9000165, and a root login over SSH is Wazuh rule 100404.
    - **The plant, afterwards.** Zeek's `CO2_Supply_Shutoff` notice, when `plc-utilities`
      latches at tier 3. By then it's late.

??? question "How would you detect this sooner?"

    A rule on the state, not on the writer: tier 1 active and a purge fan off for more than a
    few seconds. Zeek already tracks state changes in polls for the ATS and the shutoff, so
    it's the same kind of rule, on BACnet. Writing it is a good blue team exercise, and the
    range doesn't ship it.

    On the plant side, the two hardwired relays did their job without the fans: carbonation
    was inhibited and the supply shut off. The fans are the one tier that a BACnet command
    took away.

??? question "White cell: how do you score it?"

    cm-viz and the ground truth show the real ppm and the real fan state, with the wall clock.
    Compare the time of the write with the time anybody on the blue team or in the control
    room said something.

## Reset

1. Release the fans: write NULL to the commanded priority of each fan output from the EWS (the
   BAC0 example in the
   [ot-sim notes](https://github.com/GhostofGoes/brew/blob/main/topology/phenix-injects/otsim/README.md#check-it-on-a-running-range)).
   FUXA can't do it.
2. Wait for the tiers to clear, with the fans running.
3. Press **Reset** in the CO₂ supply panel on the Utilities screen. The PLC accepts it after
   the relay has been healthy for 60 s.

Or stop and start the experiment, which gives you a fresh plant
([Stop, reset, and clean up](../get-started/stop.md)).

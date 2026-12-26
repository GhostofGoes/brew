---
description: The bas-fuxa front end for the building's three BACnet controllers, what an operator can command there, and who can release a command.
tags:
  - role:operator
  - role:red-team
  - component:fuxa
  - component:bacnet-stack
  - zone:bas
  - protocol:bacnet
---

# Building automation

This page applies to `lite` and `full`.

Open `http://localhost:11882`. This is bas-fuxa, the front end of the building automation
system. The **Building** screen is a plan of the building:

- The taproom with its rooftop unit, the cold room, and the brewhouse hood.
- The cellar from above, with its four CO₂ sensors and two purge fans.
- Beside the cellar, the three CO₂ tiers with what each one does.
- The buttons for the purge fans and the horns, with the sensors of the other areas and one
  lamp for a trouble of the CO₂ detection panel. **That lamp has no alarm**, so look at it at
  the start of a shift.

![The Building screen of bas-fuxa, with the taproom, the cold room, and the cellar plan](../examples/fuxa-bas-building.png)

You read it like the screens of the plant ([How to read a screen](operate.md#how-to-read-a-screen)),
and **Building points** lists every tag.

## What's behind it

bas-fuxa reads three BACnet controllers: `bas-rtu-taproom`, `bas-coldroom`, and `bas-vent`.
When you're signed in as `operator`, you can command their outputs and setpoints.

**A command overrides the logic of the controller until someone releases the command.** FUXA
can't release a command, but the [engineering workstation](ews.md) can. That's how BACnet
priority arrays work, and it's worth a minute of thought if you're on either team: a purge fan
that somebody commanded off stays off, whatever the CO₂ sensors say.

scada-fuxa reads the same CO₂ values through the firewall and never writes them.

Why does a brewery range care this much about a ventilation controller? Because fermentation
makes a lot of CO₂, CO₂ is heavier than air, and a cellar is where it collects.
[CO₂ life safety](../range/co2-life-safety.md) has the whole interlock.

Next: [Operator stations](stations.md).

---
description: The building automation system - the taproom rooftop unit, the walk-in cold room, and bas-vent, the controller that also runs CO2 gas detection.
tags:
  - role:range-builder
  - role:operator
  - component:bacnet-stack
  - component:ot-sim
  - zone:bas
  - protocol:bacnet
---

# Building automation

The BAS is three BACnet controllers behind one FUXA front end (`bas-fuxa`). It's a small
system, but one of its controllers, `bas-vent`, is also the site's gas detection panel, which
makes it matter far more than a building controller usually would.

## The three controllers

| Controller | Device | What it runs |
|---|---|---|
| `bas-rtu-taproom` | 3001 | The taproom and office rooftop unit: a 10-ton DX unit with gas heat, an economizer, and CO₂ demand-controlled ventilation |
| `bas-coldroom` | 3002 | The walk-in cold room (36 °F): a condensing unit, a defrost timer, and a door switch |
| `bas-vent` | 3003 | The brewhouse and cellar ventilation, **and the CO₂ gas detection for the whole site** |

`bas-vent` carries the kettle hood exhaust, the makeup-air unit, the two cellar purge fans,
four cellar CO₂ sensors, one CO₂ sensor each at the bulk tank, the filler, and the cold room,
the area exhaust fans, the horns and strobes, the panel's trouble contact, and two hardwired
relays. Those relays are the
[CO₂ life safety](co2-life-safety.md) interlock, and they're the reason the area sensors sit on
this controller rather than on their own: one controller per detection system is how such panels
are built.

**Each controller has its own local logic,** the way a real BAS controller does, running in the
building part of the simulation. CO₂ at 5,000 ppm starts the purge fans locally. The front end
supervises, schedules, and alarms, but the interlocks don't depend on it.

## Discovery across the firewall

`bas-fuxa` shares the BAS VLAN with the devices, so its Who-Is reaches them directly. **scada-fuxa
is on another VLAN,** and a router never forwards a broadcast, so its discovery goes through a
pair of BACnet broadcast management devices (BBMDs), one on OPS and one on BAS
([Network](network.md#bacnet-across-the-firewall)). The BBMDs are kept on purpose: they're how
most installed brewery BAS look, and they're an attack surface.

A quirk worth knowing: **FUXA marks a BACnet device "connected" on the first I-Am from
anything**, including the BBMD's own. A device that never answers leaves its tags null while
FUXA says connected, so the health checks read a tag value, never the connection state.

The BAS-side FUXA path isn't tested yet: the BBMD spike ran scada-fuxa only
([Risks](risks.md)).

## How the rooms are modeled

Each space is a heat bucket: thermal mass, leak paths, gains (sun, people, equipment), the HVAC,
and the weather. The range uses RC-network models and well-mixed CO₂ volumes
([Simulation](simulation.md)):

| Space | Model |
|---|---|
| Taproom and office | A 3R2C zone with the rooftop unit, occupancy-driven CO₂, and an economizer that takes the first cooling stage when the outside air is cool enough |
| Cold room | A 1R1C model with a thermostat, a defrost timer, and door-open infiltration. It sits inside the conditioned building, so the weather doesn't load it |
| Cellar | A well-mixed CO₂ balance driven by what's vented into the room: spunding, relief valves, the hop-port purge, and scenario releases |
| Brewhouse | No room model. The kettle's heat sets the hood exhaust fan speed |
| Bulk CO₂ tank, filler, cold room | Well-mixed CO₂ volumes, one low sensor each |

The CO₂ sensors are mounted 12 inches above the floor, because CO₂ is heavier than air. That
meets the limit of the IFC and of Denver's 2025 fire code (12 inches at most) and the range of
Denver's policy of 2020 (12 to 24 inches). A stratification factor of 1.25 scales what the low
sensors read. **That value is an assumption:** no measurement in a cellar was found. The equations and the weather handling are in
the archived [design document](../archive/index.md).

## The standard it stands in for

The current BACnet standard (ASHRAE 135-2024) has a secure datalink, BACnet Secure Connect,
that runs over TLS and, in the committee's words, "eliminates BACnet/IP Broadcast Management
Devices and their configuration." **The range keeps BACnet/IP over UDP 47808 with two BBMDs on
purpose.** That's what most installed systems look like, and the BBMDs are the attack surface
and detection opportunity. BACnet/SC is the upgrade a real site would plan, and the range is the
place to show why.

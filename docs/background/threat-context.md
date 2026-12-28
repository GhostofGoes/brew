---
description: Why a brewery is a credible target - three real attacks that stopped production - and the one protocol-level exposure this range adds on purpose.
tags:
  - role:red-team
  - role:blue-team
  - protocol:bacnet
---

# Threat context

Nobody's stealing the recipe. Breweries get attacked for the same reason every manufacturer
does: they can't afford to stop.

## It has happened

Production stoppages from cyberattacks are well documented in brewing:

- **Molson Coors, March 2021.** Production and shipments were disrupted.
- **Duvel Moortgat, March 2024.** Ransomware halted bottling.
- **Asahi, September to October 2025.** Ransomware halted most domestic production in Japan.

Those are large companies. The range models a small one, which depends on production just as
much and has far fewer people to defend it.

[Sources](../reference/sources.md#threat-context-brewery-cyber-incidents) has the reports.

## What the range does with it

**No attacks are emulated.** The range is a plant with a blue-team layer on top. The
detections, the baseline, and the ground truth are there so that *you* can bring the attack.

The paths a real attacker would take are all present, because they're how the plant works:

- **The vendor path.** An integrator's laptop, a VPN, a jump host, and an engineering
  workstation that can program every PLC ([Vendor remote access](../range/vendor-access.md)).
- **The utility link.** A DNP3 connection from outside. It carries the utility's own four
  controls of the PV inverter and the battery, and no command of the brewery: the gateway
  refuses the rest, and a try is an alert ([Electrical and energy](../range/power.md)).
- **The flat parts.** Field protocols with no authentication, and PLCs that trust whoever
  writes to them.

## One exposure that's there on purpose

The BACnet broadcast management devices (BBMDs) that carry discovery across the OT firewall
can forward broadcasts between zones, and their distribution tables can be rewritten over the
network. The range treats that as an attack surface and a detection opportunity, not as a bug
to hide ([Network: BACnet across the firewall](../range/network.md#bacnet-across-the-firewall)).

## ATT&CK for ICS

Each exercise page lists the ATT&CK for ICS techniques it involves, and the
[coverage matrix](../exercises/attack-coverage.md) collects them, so you can see which
techniques the range can exercise today and which it can't.

---
description: CherryMountain Brewery is an open-source OT cyber range for phenix - a notional Colorado microbrewery with its process, PLCs, SCADA, power, building, and a SOC.
tags:
  - role:range-builder
  - role:operator
  - role:red-team
  - role:blue-team
  - role:developer
  - component:phenix
---

# CherryMountain Brewery

An open-source OT cyber range for [phenix](background/phenix.md): a notional Colorado
microbrewery with its process, PLCs, SCADA, power and building systems, a SOC, and a vendor's
way in. Its flagship West Coast IPA is "Fire of the Phenix".

![The Overview screen of scada-fuxa, with the brewhouse, the cellar, packaging, the utilities, and power](examples/fuxa-scada-overview.png)

It's a plant that behaves like a plant. The mash tun heats through its steam jacket, a
fermenter gives off CO₂ while it ferments, the battery discharges through the evening's
on-peak window, and when somebody stops the purge fans during a CO₂ leak, the room fills. So
an operator can learn it, a red team can break it, and a blue team can watch both.

!!! warning "It hasn't booted on a phenix host yet"

    Everything is built and tested offline, and CI publishes every VM image. **Nobody has
    started a variant on a real phenix host.** I'd rather you know that now than after an
    afternoon. [Known limits](known-limits.md) has what did run, and what to look at first.

## What's in it

- **A whole brewery:** brewhouse, cellar, bottling and kegging, and the utilities behind them
  (glycol, steam, compressed air, CO₂, water treatment, wastewater, and CIP).
- **Plant power:** a 480 V service with PV, a battery, and a standby generator, and a utility
  that talks to it over DNP3.
- **A building:** a BAS on BACnet, with the cellar's CO₂ detection and purge fans.
- **Five PLCs** running real IEC 61131-3 programs, 588 tags, and 106 alarms.
- **Five industrial protocols:** Modbus, OPC UA, S7, BACnet, and DNP3
  ([Protocols](reference/protocols/index.md)).
- **A segmented network:** two firewalls, a DMZ, a field network per PLC, and a conduit matrix
  that's tested ([Network](range/network.md)).
- **A SOC:** Malcolm and Wazuh, with rules written for this plant
  ([Detections](reference/detections.md)).
- **A vendor's way in:** WireGuard, a jump host with MFA, and an engineering workstation.
- **Exercises:** six scripted runs, events you inject by hand, and two attack walkthroughs
  ([Exercises](exercises/index.md)).

All of it is open source, and so is everything it's built on:

| Role | Component |
|---|---|
| SCADA and HMI | [FUXA](background/fuxa.md) |
| PLCs | [OpenPLC](background/openplc.md) |
| Field devices | [ot-sim](background/ot-sim.md) |
| Physics co-simulation | [HELICS](background/helics.md) and [OpenDSS](background/opendss.md) |
| Network monitoring and SIEM | [Malcolm](background/malcolm.md) and [Wazuh](background/wazuh.md) |
| Routers and firewalls | [VyOS](background/vyos.md) |

## Three sizes

--8<-- "variants.md"

**Start with `ci`**, even if you're headed for `full`. It's five VMs on 8 GB of memory, and it
proves your host and your images work. [Pick a variant](get-started/variants.md) has
what each one leaves out. `ferrofire` isn't a fourth size: it's `ci` with
[another program in its remote I/O](range/ferrofire.md).

**A multi-site variant is in progress:** four breweries and a head office, joined by a VPN
over a mock internet. The files of its four sites and of its WAN exist, and no site has started
yet. [The multi-site fleet](multisite/index.md) has the parts that you can run today.

## Where to go

| If you want to | Go to |
|---|---|
| Get it running | [Get started](get-started/index.md) |
| See what a running range looks like, station by station | [Tour](tour/index.md) |
| Run an exercise | [Exercises](exercises/index.md) |
| Learn how beer is made, or what Malcolm is | [Background](background/index.md) |
| Understand how the range is built, and why | [The range](range/index.md) |
| Look up a node, an address, a tag, or a rule | [Reference](reference/index.md) |
| Change it | [Development](development/index.md) |

You know phenix, minimega, and OT security, and these pages assume it. **They don't assume
you know brewing**, or every component in the stack. That's what
[Background](background/index.md) is for, and a dotted underline on a term means it has a
definition: hover over it, or look in the [glossary](reference/glossary.md).

## Offline copy

A range often lives on a network without internet. So the whole site is a zip you can carry
in:

[Download the offline copy](downloads/cherrymountain-brewery-docs.zip){ .md-button }

Unzip it and open `index.html`. Everything works from the file system: the search, the
diagrams, and the downloads. It's rebuilt with every change to the site, and its footer says
which commit it was built from. (In the offline copy itself, that button goes nowhere. You're
already holding it.)

## The fine print

- **The brewery isn't real.** CherryMountain Brewery is notional, and so are its vendor and
  its utility. The addresses outside its firewall are documentation ranges.
- **The passwords and keys are for a practice range.** Don't use any of it to protect
  something real ([Licensing and safety](range/licensing.md)).
- It's licensed under the [AGPL-3.0](https://github.com/GhostofGoes/brew/blob/main/LICENSE).
- Found something wrong? Every page has a "Report a problem with this page" link at the
  bottom, and it opens an issue with the page already named.

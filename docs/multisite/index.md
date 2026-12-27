---
description: The multi-site fleet - four breweries and a head office joined by a site-to-site VPN over a mock internet of five BGP networks - and what exists of it today.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - role:blue-team
  - component:vyos
  - zone:wan
  - protocol:bgp
  - protocol:ipsec
---

# The multi-site fleet

One brewery is a plant. Four breweries and a head office are a company, with a WAN, a shared
SOC, and the kind of site-to-site trust that makes a compromise at the smallest site
everybody's problem. That's the `fleet` variant.

**It's a plan with tested parts, not a range you can start.** There's no `phenix-fleet.yml`,
and no site has started on VMs. [Run the parts of the fleet](run.md) has what you can run
today, and [the plan](PLANS.md) has the design, the decisions, and the stages.

## The company

CherryMountain Brewing grew the way companies grow: it built one brewery, built a second with
what it learned, bought a competitor, and opened a pub. So the four sites aren't copies. Each
one has the network that a site with its history would have.

| Site | What it is | How it joined the company | What its network looks like |
|---|---|---|---|
| `fr` Front Range | The flagship brewery and taproom. It's the plant of the `full` variant | The first brewery. Its network was rebuilt to the company's standard after it grew | Two firewalls with a DMZ between them, and a zone for each level: [the network of the single brewery](../range/network.md) |
| Head office, at `fr` | The company's one SOC, the vendor's way in, and the hub of the VPN | Part of the flagship | Behind the same edge, `fr-fw-edge`. It has an AS and a public prefix of its own, on two ISPs |
| `ep` Eastern Plains | A production brewery with no taproom | The company built it new, to the standard and one step past it | The same two firewalls, a control network for each PLC, and a jump host of its own in the DMZ |
| `cs` Colorado Springs | A brewery and taproom with no on-site power | Bought from another company, network included | One firewall, and one flat plant network. The building has a zone. It kept its `192.168.0.0/16` addresses |
| `fc` Fort Collins | A brewpub: no packaging line, no on-site power, no engineer | Opened as a pub. Nobody on site looks after its network | One firewall, and one flat network for everything that controls anything |

```mermaid
flowchart TB
  CB(["Continental Backbone<br/>transit carrier"])
  SC(["ShadeCast<br/>Cable"])
  TW(["Tumbleweed<br/>Fiber"])
  MM(["Marmot<br/>Wireless"])
  BC(["Bristlecone<br/>Broadband"])
  FC["<b>fc</b> Fort Collins<br/>brewpub"]
  EP["<b>ep</b> Eastern Plains<br/>production brewery"]
  CS["<b>cs</b> Colorado Springs<br/>bought brewery"]
  FR["<b>fr</b> Front Range<br/>flagship, head office,<br/>and the SOC"]
  CB --- SC
  CB --- TW
  CB --- BC
  SC -.-|peers| TW
  TW --- MM
  MM --- FC
  SC --- FC
  SC --- EP
  TW --- EP
  BC --- CS
  SC --- FR
  TW --- FR
  FC ==>|"2 tunnels"| FR
  EP ==>|"2 tunnels"| FR
  CS ==>|"1 tunnel"| FR
```

The thin lines are links to an ISP, and the thick ones are the VPN. Every tunnel ends at the
head office, so there's no direct path between two of the other sites.

## What it's for

This is what a fleet would give an exercise that one brewery can't:

- **The same foothold is worth something different at each site.** An office PC at `fc` is one
  firewall away from the PLCs. At `fr` and `ep` it's two firewalls and a DMZ. A foothold on the
  engineering workstation of `cs` shares a VLAN with every PLC, and at `ep` one PLC can't reach
  another without going through the firewall.
- **The pub's edge is the least looked-after router in the company, and it has a BGP session
  into the head office.** What the head office accepts from it is the interesting part: only the
  pub's own routes, and only packets from the pub's own addresses
  ([The WAN](wan.md#what-the-edges-filter)).
- **Some outages aren't the company's to fix.** An ISP fails, a carrier is slow to route around
  it, or an ISP announces a prefix that isn't its own. One site's tunnel is down, and nothing is
  wrong at either end.
- **An integration is half done.** `cs` has the company's VPN and sensor on a network that the
  company didn't design.
- **One SOC watches four plants**, through a sensor at each site that has no SOC, over the same
  VPN that an attacker would like to use or cut.

## The parts

phenix can apply five workflows today: each site by itself, and the WAN with no plant.

--8<-- "fleet.md"

The `wan` part isn't on top of the sites. Its four edges and its four site hosts stand in for
the real ones. [How the fleet is planned to start](run.md#how-the-fleet-is-planned-to-start)
has the size of the whole.

## What exists, and what doesn't

| Part | What's there | What isn't |
|---|---|---|
| [The four sites](sites.md) | The nodes, the firewall rules, the health checks, and the PLC and SCADA configuration, all generated. [netcheck](../development/testing.md#what-each-suite-proves), the static check of the network, passes for each site, and so does a phenix dry run, which starts no VM | A first boot, and a phenix with [the draft change](https://github.com/GhostofGoes/sceptre-phenix/pull/27) that the edge routers need |
| [The WAN](wan.md) | The whole layout ran in network namespaces. Its core ran on four VyOS routers under phenix, in CI | The other six routers on VMs, and a phenix with the same draft change |
| Between the sites | The firewall rules for [the sensors](sites.md#the-sensor) | The rules for process data, logs, time, names, and engineering |
| The head office | The SOC of `fr` | A historian for the whole company, and a jump host for its engineers |
| The `fleet` workflow | Nothing | All of it: no file puts the sites and the internet in one experiment |

[The plan](PLANS.md#8-stages) has the stages, and
[the roadmap](../development/roadmap.md) has the rest of what's open.

## What it changes outside the fleet

Not much, if you never touch it. `full`, `lite`, and `ci` keep their names, their addresses, and
their firewall rules, and they don't need the draft phenix change.

- **The VLAN IDs overlap.** The fleet uses 100 to 599, and the three variants use 101 to 118.
  So stop what's running before you start a part of the fleet, and the other way around.
- **There are two more sources to generate from**, `topology/plant/sites.yaml` and
  `topology/wan/wan.yaml`. A change to `plant.yaml`, or to one of the hand-written files that
  the sites are made from, now changes the sites' files too
  ([Regenerate and test](../development/regenerate.md)).
- **There's one more image**, `cm-sensor`, and none of the three variants uses it.

## Where to go next

| If you want to | Go to |
|---|---|
| Know what's at a site, how it's generated, and what its network lets through | [The four sites](sites.md) |
| Know the ISPs, the VPN, and what fails over | [The WAN](wan.md) |
| Run or check something | [Run the parts of the fleet](run.md) |
| See the options, the decisions, and what each spike found | [The plan](PLANS.md) |
| See the utilities, prices, and rules of the four places | [The four places](REGIONS.md) |

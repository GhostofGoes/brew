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

[The architecture of the fleet](architecture.md) has the whole network in one picture, with what's
built and what's planned.

## The company

CherryMountain Brewing grew the way companies grow: it built one brewery, built a second with
what it learned, bought a competitor, and opened a pub. So the four sites aren't copies. Each
one has the network that a site with its history would have.

- [`fr` Front Range](front-range.md) is the flagship brewery and taproom, and the plant of the
  `full` variant. It was the first brewery, and its network was rebuilt to the company's standard
  after it grew: two firewalls with a DMZ between them, and a zone for each level. That's
  [the network of the single brewery](../range/network.md).
- [`ep` Eastern Plains](eastern-plains.md) is a production brewery with no taproom. The company
  built it new, to the standard and one step past it: the same two firewalls, a control network
  for each PLC, and a jump host of its own in the DMZ.
- [`cs` Colorado Springs](colorado-springs.md) is a brewery and taproom with no on-site power. The
  company bought it from a competitor, network included: one firewall, one flat plant network, a
  zone for the building, and the `192.168.0.0/16` addresses that it came with.
- [`fc` Fort Collins](fort-collins.md) is a brewpub: no packaging line, no on-site power, no
  engineer. It opened as a pub, and nobody on site looks after its network: one firewall, and one
  flat network for everything that controls anything.

The head office is part of the flagship, behind the same edge, `fr-fw-edge`. It has the
company's one SOC, the vendor's way in, and the hub of the VPN. It also has an AS and a public
prefix of its own, on two ISPs.

```mermaid
%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, "flowchart": {"rankSpacing": 40, "wrappingWidth": 300, "minNodeWidth": 40, "padding": 8}}}%%
flowchart TB
  CB(["Continental Backbone<br/>transit carrier"])
  MM(["Marmot<br/>Wireless"])
  TW(["Tumbleweed<br/>Fiber"])
  SC(["ShadeCast<br/>Cable"])
  BC(["Bristlecone<br/>Broadband"])
  FC["<b>fc</b> Fort Collins<br/>brewpub"]
  EP["<b>ep</b> Eastern Plains<br/>production brewery"]
  CS["<b>cs</b> Colorado Springs<br/>bought brewery"]
  FR["<b>fr</b> Front Range<br/>flagship, head office,<br/>and the SOC"]
  CB --- TW
  CB --- SC
  CB --- BC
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

The rounded boxes are the mock internet: one transit carrier and four ISPs. The thin lines are
links to an ISP, and the thick ones are the VPN. Every tunnel ends at the head office, so there's
no direct path between two of the other sites. ShadeCast and Tumbleweed also peer with each other,
which the picture leaves out ([The mock internet](wan.md#the-mock-internet)).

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

The fleet exists as five phenix workflows today: one for each site, and one for the WAN with no
plant. phenix takes each of them in a dry run, and none has started on VMs.

--8<-- "fleet.md"

The `wan` part isn't a layer that you add to the four sites. It has its own copy of the four
edges, and one host behind each edge that stands in for the site.
[How the fleet is planned to start](run.md#how-the-fleet-is-planned-to-start) has the size of the
whole.

## What exists, and what doesn't

| Part | What's there | What isn't |
|---|---|---|
| [The four sites](sites.md) | The nodes, the firewall rules, the health checks, and the PLC and SCADA configuration, all generated. [netcheck](../development/testing.md#what-each-suite-proves), the static check of the network, passes for each site, and so does a phenix dry run, which starts no VM | A first boot, and a phenix with [the draft change](https://github.com/GhostofGoes/sceptre-phenix/pull/27) that the edge routers need |
| [The WAN](wan.md) | The whole layout ran in network namespaces. Its core ran on four VyOS routers under phenix, in CI | The other six routers on VMs, and a phenix with the same draft change |
| [Between the sites](architecture.md#between-the-sites) | The firewall rules for [the sensors](sites.md#the-sensor) | The rules for process data, logs, time, names, and engineering |
| The head office | The SOC of `fr` | A historian for the whole company, and a jump host for its engineers |
| The `fleet` workflow | Nothing | All of it: no file puts the sites and the internet in one experiment |

[The plan](PLANS.md#8-stages) has the stages, and
[the roadmap](../development/roadmap.md) has the rest of what's open.

## What it changes outside the fleet

Not much, if you never touch it. `full`, `lite`, and `ci` keep their names, their addresses, and
their firewall rules, and they don't need the draft phenix change.

- **The VLAN IDs overlap.** The fleet uses 100 to 599, and the other variants use 101 to 118.
  So stop what's running before you start a part of the fleet, and the other way around.
- **There are two more sources to generate from**, `topology/plant/sites.yaml` and
  `topology/wan/wan.yaml`. A change to `plant.yaml`, or to one of the hand-written files that
  the sites are made from, now changes the sites' files too
  ([Regenerate and test](../development/regenerate.md)).
- **There's one more image**, `cm-sensor`, and none of the other variants uses it.

## Where to go next

| If you want to | Go to |
|---|---|
| See the whole network, how data moves in it, and what may cross between the sites | [The architecture of the fleet](architecture.md) |
| Compare the sites, or know how one is generated | [The four sites](sites.md) |
| Know one site: its network diagram, its weak spots, and its nodes | [Front Range](front-range.md), [Eastern Plains](eastern-plains.md), [Colorado Springs](colorado-springs.md), or [Fort Collins](fort-collins.md) |
| Know the ISPs, the VPN, and what fails over | [The WAN](wan.md) |
| Run or check something | [Run the parts of the fleet](run.md) |
| See the options, the decisions, and what each spike found | [The plan](PLANS.md) |
| See the utilities, prices, and rules of the four places | [The four places](REGIONS.md) |

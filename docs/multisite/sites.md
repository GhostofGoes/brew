---
description: The four sites of the fleet side by side - what each has and lacks, how it's generated, its names and addresses, its sensor, and what hasn't run.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:malcolm
  - zone:ctrl
  - zone:soc
---

# The four sites

This page puts the four sites side by side, and has what's true for all four.
[The front page of the fleet](index.md#the-company) says who the four are and how each one
joined the company. Each one also has a page of its own, with its network diagram, its weak
spots, and its nodes: [Front Range](front-range.md), [Eastern Plains](eastern-plains.md),
[Colorado Springs](colorado-springs.md), and [Fort Collins](fort-collins.md).

A site is [the single brewery](../range/index.md) with parts left out and with its network cut
another way. **No site has a kind of device that the single brewery doesn't have**, apart from a
network sensor. The PLC programs are the same ones, and the tags keep their names.

## What each site has

| | [`fr`](front-range.md) | [`ep`](eastern-plains.md) | [`cs`](colorado-springs.md) | [`fc`](fort-collins.md) |
|---|---|---|---|---|
| Brewhouse, cellar, utilities, building | Yes | Yes | Yes | Yes |
| Packaging | Yes | Yes | Yes | No. The pub pours its beer and fills its kegs by hand |
| On-site power, and the utility's RTU | Yes | Yes | No | No |
| PLCs, tags, alarms | 5, 588, 106 | 5, 588, 106 | 4, 518, 93 | 3, 421, 85 |
| Firewalls | `fr-fw-edge`, `fr-fw-ot` | `ep-fw-edge`, `ep-fw-ot` | `cs-fw-edge` | `fc-fw-edge` |
| Between the office and a PLC | Two firewalls and a DMZ | Two firewalls and a DMZ | One firewall | One firewall |
| What shares a network with a PLC | The other PLCs | Nothing but the firewall | The other PLCs, the HMIs, the SCADA host, the historian, the EWS, `cs-ot-svc`, and the sensor | The other PLCs, the HMI, the SCADA host, the historian, the building's controllers, and the sensor |
| Pairs of hosts with no firewall between them | 34 | 17 | 65 | 45 |
| EWS | Yes | Yes | Yes, beside the PLCs | No. Nobody at a pub programs a PLC |
| Jump host | For the vendor | [For the company's own staff](eastern-plains.md#the-staff-accounts) | No | No |
| Watched by | Malcolm, Wazuh, and the two analyst desktops | A sensor | A sensor | A sensor |
| Time, and names | `fr-ot-svc` does both | `ep-ot-svc` does both | `cs-ot-svc` does both | `fc-scada-fuxa` keeps the time, and `fc-fw-edge` answers for the names |
| Who may write BACnet | `fr-bas-fuxa`, `fr-ews` | `ep-bas-fuxa`, `ep-ews` | `cs-bas-fuxa`, `cs-ews` | `fc-scada-fuxa`, which runs the building too |

The pairs in the table are a count by [netcheck](../development/testing.md#what-each-suite-proves):
one for every two hosts that share a zone network, so the five PLCs on `FR-CTRL` make ten pairs.
The field networks aren't in the count. netcheck prints it as a note, not as an error, with the
rest of what no firewall separates at a site
([part C of Run the parts of the fleet](run.md#c-the-four-sites-as-phenix-topology-files) has the
command).

What stands out at each site:

- **`fr` is `full` with `fr-` in front of each hostname**, and without the hosts of the internet,
  the vendor, and the utility.
- **`ep` puts a firewall between its PLCs**, and one rule lets one of them read another
  ([What's different there](eastern-plains.md#whats-different-here)).
- **`cs` and `fc` run the plant on one flat network**, because that's what an acquired competitor
  and a brewpub look like. From any host on it, a PLC is one hop away, and the packet never meets
  a firewall. The pages of [Colorado Springs](colorado-springs.md#the-flat-plant-network) and
  [Fort Collins](fort-collins.md#the-flat-plant-network) list the paths that are open there
  and blocked at the Front Range.
- **`cs` and `fc` have no power equipment.** The event API there answers `400` to a
  `utility-breaker` event, the 3D view has no power scene, and the power KPIs are `null`. The
  packaging KPIs are `null` at `fc` too.
- **`fc` drinks what it brews.** With no packaging line, the taps draw a steady 0.18 gallons a
  minute from the serving tank, day and night, so a fermenter is free for the next brew. The
  tank starts 12% full ([why](../range/simulation.md#at-a-site-of-the-fleet)).

Every screen that could be confused with another site's says whose it is: the FUXA header and
page title, the Grafana dashboards, and the 3D view.

## How a site is made

`topology/plant/sites.yaml` describes each site as its differences from
`topology/plant/plant.yaml`. This is part of the entry of the brewpub, `fc`:

```yaml
- code: fc
  index: 1
  title: 'Fort Collins: brewpub'
  drop_areas: [PKG, PWR]
  moves:
    CORP: {vlan: OFFICE, subnet: 10.10.10.0/24, gateway: fw-edge}
    OPS: {vlan: PLANT, subnet: 10.20.10.0/24, shift: 30, gateway: fw-edge}
    HMI: {vlan: PLANT, subnet: 10.20.10.0/24, shift: 20, gateway: fw-edge}
    CTRL: {vlan: PLANT, subnet: 10.20.10.0/24, gateway: fw-edge}
    BAS: {vlan: PLANT, subnet: 10.20.10.0/24, shift: 30, gateway: fw-edge}
```

Read it as: no packaging, no power, and four of the plant's zones moved into one VLAN. The
subnets have the numbers of the Front Range, and `index` moves them (`10.20.10.0/24` becomes
`10.21.10.0/24`). `shift` is added to a host's last octet, so two zones can merge with no
address used twice. The comment at the top of the file explains the keys.

From that, the generators write a complete set of files for each site:

- `topology/phenix-site-<code>.yml` is the workflow, with the VLAN IDs of the fleet and a bridge of
  the site's own. plantgen writes it.
- `topology/phenix-configs/topology-site-<code>.yml` has the nodes. plantgen writes it.
- `topology/phenix-configs/scenario-site-<code>.yml` has the app blocks, the firewall rules, and
  the health checks. `sync.py` writes it, with the rules from netcheck. **Its header lists what the
  site doesn't have yet**, and each health check of `full` that it leaves out, with the reason.
- `topology/plant/generated/fleet/<code>/` has the tags, registers, alarms, and app blocks.
  plantgen writes them.
- `topology/fuxa/fleet/<code>/` has the FUXA projects. The FUXA builder writes them, and the header
  of each screen names the site.
- `topology/phenix-injects/fleet/<code>/` has the site's copies of the injected files that hold a
  name or an address. plantgen and `sync.py` write them.

[What the range adds](../development/software.md#written-for-the-range) says what each of these
tools is. The files are committed, and you never edit one.
[Part C of Run the parts of the fleet](run.md#c-the-four-sites-as-phenix-topology-files) has the
commands that write them again and check them. A generator stops when an entry of `sites.yaml` doesn't fit, and the
message names the entry.

**The firewall rules aren't a second rulebook.** netcheck takes
[the conduit matrix](../range/network.md#the-conduit-matrix) of the single brewery, keeps each
row whose two ends are at the site, and works out which firewalls the traffic crosses there. So
a change to the matrix reaches every site.

plantgen's README has
[each check and each step](https://github.com/GhostofGoes/brew/blob/main/topology/tools/plantgen/README.md#sites).

## Names and addresses

| Item | Rule | Example |
|---|---|---|
| Hostname | The site's code, then the name in the single brewery | `fc-plc-cellar`, `ep-ews` |
| Federate | A federate of the plant keeps its name. A field device's federate has the hostname of the device, so it gets the site's prefix | `cellar`, `fc-rio-cellar` |
| VLAN alias | The code in capitals, then the zone | `FR-CTRL`, `EP-CTRL-CEL`, `FC-PLANT` |
| VLAN ID | A hundred for each site. A zone of the single brewery keeps its last two digits. A new zone takes 20 and up | OPS is 106, and `EP-OPS` is 306. `FC-PLANT` is 221 |
| Subnets of `fr`, `fc`, `ep` | The single brewery's plan, with the site's number added to the second octet | OPS is `10.20.30.0/24` at `fr` and `10.22.30.0/24` at `ep` |
| Subnets of `cs` | The plan that it came with | Office `192.168.10.0/24`, plant `192.168.20.0/24`, building `192.168.30.0/24` |
| Last octet | The one in the single brewery, plus the `shift` where zones merge | `historian` is .11 at `fr` and `ep`, and .41 at `cs` and `fc` |
| The port of a web page on your own machine | The single brewery's, plus 100 for each step of the site's number | FUXA is 11881 at `fr` and 12081 at `ep` |

| Site | Number | VLAN IDs | MGMT (the simulation's network) |
|---|---:|---|---|
| `fr` | 0 | 104 to 118 | `172.16.0.0/16` |
| `fc` | 1 | 209 to 221 | `172.17.0.0/16` |
| `ep` | 2 | 304 to 324 | `172.18.0.0/16` |
| `cs` | 3 | 409 to 421 | `172.19.0.0/16` |

The links to the ISPs take 500 to 506. **`fr` keeps every private address of the single
brewery**, so the rules and the notes you wrote for one still hold for the other.

The page of each site has its nodes with their addresses, and its networks with their VLAN IDs:
[`fr`](front-range.md#the-nodes), [`ep`](eastern-plains.md#the-nodes),
[`cs`](colorado-springs.md#the-nodes), and [`fc`](fort-collins.md#the-nodes).

## The sensor

The company has one SOC, at `fr`. Each other site has a sensor: `ep-sensor` behind both
firewalls, in the SOC zone, and `cs-sensor` and `fc-sensor` on the plant network. It's the
`cm-sensor` image, 4 vCPUs and 16 GB: the capture half of
[Malcolm](../background/malcolm.md), in Malcolm's own `hedgehog` profile. It runs Zeek,
Suricata, and Arkime capture. It has no OpenSearch and no dashboards.

What it records goes to `fr-malcolm` through the VPN, on three conduits.
[How the SOC sees four plants](architecture.md#how-the-soc-sees-four-plants) has them, with what
each one carries and what protects it.

- **The `cherrymountain` app makes the credentials for those conduits** for an experiment that has
  both Malcolm and a sensor. Without them, `fr-malcolm` opens neither of its two ports for the
  sensors, and a sensor stays idle: it captures nothing, and writes the reason to
  `/var/lib/cm-malcolm/idle`.
- **The sensor forwards nothing from its mirror interface**, and takes only GRE there
  ([why](architecture.md#the-simulation-behind-it)).
- **A sensor has Malcolm's stock detections only.** The range's own Suricata rules and Zeek
  script name Front Range hosts by address.
- **The account `sensor` can also sign in to Malcolm's web pages.** Malcolm's basic
  authentication has no roles. [Front Range](front-range.md#from-being-the-hub) has what the
  password opens, and from where.

## What a site alone doesn't do

A site's workflow is a whole brewery by itself, but [don't apply it
yet](run.md#c-the-four-sites-as-phenix-topology-files). These parts of it need the rest of the
company, so they'd be dead:

| Part | At a site alone |
|---|---|
| The VPN | The edge has its uplinks, its tunnels, and its BGP sessions configured, and no ISP to talk to. The tunnels stay down, and the plant runs without them |
| The internet | Nothing answers at `198.18.110.11`, which the edge and the office PC name as their time server, and the office PC as its name server |
| The sensor | Idle, and nothing mirrors traffic to it: only `fr` has the `mirror` app. One of its health checks makes sure that it knows it's idle |
| Wazuh | No agents at `ep`, `cs`, or `fc`, and their firewalls' logs go to `fr-wazuh`, which isn't there |
| The vendor | Can't get in at `fr`. The other end of the tunnel is on the internet, so the scenario has no `wireguard` app |
| Scripted runs | None. `full` has six, and they name the hosts of the single brewery |

**All four sites have the weather, the elevation, and the tariff of the Front Range.**
[The four places](REGIONS.md) has what they should be.

## What hasn't run

**No site has started on VMs.** This is what stands behind the files today:

- netcheck traces every conduit and every default drop of each site, as it does for the single
  brewery.
- The app's tests run its configure and pre-start stages for all four sites.
- phenix took the files of each site in a dry run on 2026-12-26, and every app ran. A dry run
  starts no VM. It needed a phenix with the draft change below, so CI doesn't run it.
- Four federations, each with a broker of its own, ran side by side in network namespaces, and
  one restarted without the others missing a step
  ([the spike](https://github.com/GhostofGoes/brew/blob/main/spikes/site-brokers/README.md)).
- The name service of `fc-fw-edge` answered a host of the site on a VyOS router in CI.

And this is what's missing or untested:

- **A site needs a change to phenix that's still a draft**
  ([sceptre-phenix PR 27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)). The edge takes
  its BGP and its tunnels from the `bgp` block and the `config` list of the `vrouter` app.
- **No router has had both halves of an edge.** The WAN side ran on VyOS in CI, and the zone
  rules of a site didn't, nor did `FROM-VPN`. The router commits all of it at once, so one line
  that VyOS refuses takes the rules with it.
- **The sensor hasn't booted with its first-boot files.** The scripts ran against Malcolm's own
  configurator, and nothing has sent a log to `fr-malcolm`. The published image has the Malcolm
  that those files are for (26.12.1), and nobody has booted it either.
- The mirror that feeds `fr-malcolm`, and
  [the staff accounts at `ep`](eastern-plains.md#the-staff-accounts). The mirrors that the sensors
  need don't exist yet.
- A restart of one site's simulation in VMs, with the broker that the `cherrymountain` app
  starts.

A site's first boot comes after
[the first run of the single brewery](../development/roadmap.md#the-first-run-on-a-phenix-host)
on a phenix host, since a site has the same risks and a few more. For the fleet as a whole, see
[What exists, and what doesn't](index.md#what-exists-and-what-doesnt).

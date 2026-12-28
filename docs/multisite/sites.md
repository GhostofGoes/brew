---
description: The four sites of the fleet - how each is generated, what it has and lacks, its names and addresses, its flat or cut-up network, and what hasn't run.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:malcolm
  - component:guacamole
  - zone:ctrl
  - zone:ops
  - zone:dmz
  - zone:soc
---

# The four sites

A site is [the single brewery](../range/index.md) with parts left out and with its network cut
another way. **No site has a kind of device that the single brewery doesn't have**, apart from a
network sensor. The PLC programs are the same ones, and the tags keep their names. So do the
federates of the plant, such as `cellar`. A field device's federate has the hostname of the device,
so it gets the site's prefix.

[The front page of the fleet](index.md#the-company) says who the four are and how each one
joined the company. This page is what's in them.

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

| File | What it is | Written by |
|---|---|---|
| `topology/phenix-site-<code>.yml` | The workflow, with the VLAN IDs of the fleet and a bridge of the site's own | plantgen |
| `topology/phenix-configs/topology-site-<code>.yml` | The nodes | plantgen |
| `topology/phenix-configs/scenario-site-<code>.yml` | The app blocks, the firewall rules, and the health checks. **Its header lists what the site doesn't have yet**, and each health check of `full` that it leaves out, with the reason | `sync.py`, with the rules from netcheck |
| `topology/plant/generated/fleet/<code>/` | Tags, registers, alarms, and app blocks | plantgen |
| `topology/fuxa/fleet/<code>/` | The FUXA projects. The header of each screen names the site | The FUXA builder |
| `topology/phenix-injects/fleet/<code>/` | The site's copies of the injected files that hold a name or an address | plantgen and `sync.py` |

[What the range adds](../development/software.md#written-for-the-range) says what each of these
tools is. The files are committed, and you never edit one.
[Part C](run.md#c-the-four-sites-as-phenix-topology-files) has the commands that write them
again and check them. A generator stops when an entry of `sites.yaml` doesn't fit, and the
message names the entry.

**The firewall rules aren't a second rulebook.** netcheck takes
[the conduit matrix](../range/network.md#the-conduit-matrix) of the single brewery, keeps each
row whose two ends are at the site, and works out which firewalls the traffic crosses there. So
a change to the matrix reaches every site.

plantgen's README has
[each check and each step](https://github.com/GhostofGoes/brew/blob/main/topology/tools/plantgen/README.md#sites).

## What each site has

| | `fr` | `ep` | `cs` | `fc` |
|---|---|---|---|---|
| Brewhouse, cellar, utilities, building | Yes | Yes | Yes | Yes |
| Packaging | Yes | Yes | Yes | No. The pub pours its beer and fills its kegs by hand |
| On-site power, and the utility's link | Yes | Yes | No | No |
| PLCs, tags, alarms | 5, 588, 106 | 5, 588, 106 | 4, 518, 93 | 3, 421, 85 |
| Firewalls | `fr-fw-edge`, `fr-fw-ot` | `ep-fw-edge`, `ep-fw-ot` | `cs-fw-edge` | `fc-fw-edge` |
| What shares a network with a PLC | The other PLCs | Nothing but the firewall | The other PLCs, the HMIs, the SCADA host, the historian, the EWS, `cs-ot-svc`, and the sensor | The other PLCs, the HMI, the SCADA host, the historian, the building's controllers, and the sensor |
| EWS | Yes | Yes | Yes, beside the PLCs | No. Nobody at a pub programs a PLC |
| Jump host | For the vendor | For the company's own staff | No | No |
| Watched by | Malcolm, Wazuh, and the two analyst desktops | A sensor | A sensor | A sensor |
| Time, and names | `fr-ot-svc` does both | `ep-ot-svc` does both | `cs-ot-svc` does both | `fc-scada-fuxa` keeps the time, and `fc-fw-edge` answers for the names |
| Who may write BACnet | `fr-bas-fuxa`, `fr-ews` | `ep-bas-fuxa`, `ep-ews` | `cs-bas-fuxa`, `cs-ews` | `fc-scada-fuxa`, which runs the building too |

- **`fr` is `full` with a prefix**, without the hosts of the internet, the vendor, and the
  utility.
- **`ep` puts a firewall between its PLCs.** When `ep-plc-utilities` reads the cellar's
  interlocks, the read crosses `ep-fw-ot`, and a rule allows exactly that. The rooftop unit that
  cools the taproom at `fr` cools the offices and a tasting room here.
- **`cs` and `fc` have no power equipment.** The event API there answers `400` to a
  `utility-breaker` event, the 3D view has no power scene, and the KPIs of power are `null`. The
  KPIs of packaging are `null` at `fc` too.
- **`fc` drinks what it brews.** With no packaging line, the taps draw a steady 0.18 gallons a
  minute from the serving tank, day and night, so a fermenter is free for the next brew. The
  tank starts 12% full ([why](../range/simulation.md#at-a-site-of-the-fleet)).

Every screen that could be confused with another site's says whose it is: the FUXA header and
page title, the Grafana dashboards, and the 3D view.

## Names and addresses

| Item | Rule | Example |
|---|---|---|
| Hostname | The site's code, then the name in the single brewery | `fc-plc-cellar`, `ep-ews` |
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

[The nodes and networks](#the-nodes-and-networks) at the end of this page has each site's list.

## The flat network at fc and cs

At `fr`, two firewalls and a DMZ stand between the office and a PLC, and the PLCs have a network
to themselves. At `fc` and `cs`, everything that runs the plant is in one VLAN, because that's
what a brewpub and an acquired competitor look like. netcheck counts 45 pairs of hosts at `fc`
and 65 at `cs` that share a zone network with no firewall in between (34 at `fr`, and 17 at
`ep`). It prints that as a note, not as an error.

**For an attacker, the hard part is the first step.** The office is still on a network of its
own, and no rule lets it into the plant. The field networks behind the PLCs are still unrouted.
But from any host on `FC-PLANT` or `CS-PLANT`, a PLC is one hop away, and
[no OT protocol here asks who's calling](../reference/protocols/index.md). These are some of the
paths that the Front Range blocks and that are open at both sites:

| From | To | Port |
|---|---|---|
| The brewhouse HMI | A PLC | 502 (Modbus) |
| The historian | A PLC | 502 (Modbus) |
| The SCADA host | A PLC | 8443 (the programming API) |
| A PLC | The SCADA host | 1881 (FUXA) |
| A PLC | The historian | 8086 (InfluxDB) |

`cs` adds the engineering workstation to the list: an HMI can open a remote desktop on it, and
from there, programming a PLC is what the machine is for.

**For a defender, there's nothing to log.** At the Front Range, a host that tries a PLC it
shouldn't talk to hits `fr-fw-ot`, and
[the drop is an alert in Wazuh](../range/monitoring.md). Here the packet never meets a
firewall. The packets themselves are the only evidence, which is why each of these sites gets a
sensor.

To see the list for a site:

```shell
python tools/netcheck/run_netcheck.py --site fc
```

## The sensor

The company has one SOC, at `fr`. Each other site has a sensor: `ep-sensor` behind both
firewalls, in the SOC zone, and `cs-sensor` and `fc-sensor` on the plant network. It's the
`cm-sensor` image, 4 vCPUs and 16 GB: the capture half of
[Malcolm](../background/malcolm.md), in Malcolm's own `hedgehog` profile. It runs Zeek,
Suricata, and Arkime capture. It has no OpenSearch and no dashboards.

What it records goes to `fr-malcolm` through the VPN, on three conduits:

| From | To | Port | What it carries | What protects it |
|---|---|---|---|---|
| A sensor | `fr-malcolm` | 5044/tcp | Zeek and Suricata logs, to Logstash | A client certificate |
| A sensor | `fr-malcolm` | 9200/tcp | Arkime sessions, to OpenSearch | The password of the account `sensor` |
| `fr-malcolm` | A sensor | 8005/tcp | The packets of a session that an analyst opens. The pcap files stay at the site | A secret that Malcolm and the sensors share, and a host firewall on the sensor that lets only `fr-malcolm` in |

- **The `cherrymountain` app makes those credentials** for an experiment that has both Malcolm
  and a sensor. Without them, `fr-malcolm` opens neither port, and a sensor stays idle: it
  captures nothing, and writes the reason to `/var/lib/cm-malcolm/idle`.
- **The sensor forwards nothing from its mirror interface**, and takes only GRE there. All the
  mirrors share one VLAN, which would otherwise join the four sites beneath the VPN.
- **A sensor has Malcolm's stock detections only.** The range's own Suricata rules and Zeek
  script name Front Range hosts by address.
- **The account `sensor` can also sign in to Malcolm's web pages.** Malcolm's basic
  authentication has no roles. So whoever takes a sensor gets a look at the SOC.

## The staff accounts at ep

`ep-dmz-jump` runs the same Guacamole as [the vendor's jump host](../range/vendor-access.md) at
`fr`, with the company's accounts and none of the vendor's. There are two, each a role and not a
person:

| Account | Who |
|---|---|
| `corp-controls` | The controls engineer of the head office |
| `ep-maint` | The maintenance lead of the site |

Each one gets what a vendor's technician gets at `fr`: a Guacamole user with a TOTP key, private
copies of the RDP and SSH connections to `ep-ews` with the sessions recorded, and a local
account on that workstation. The local accounts are in the group `cm-engineers`, which may read
the PLCs' engineering credential.

- The app makes new passwords and keys for each experiment and keeps them in
  `cherrymountain/staff.json` in the experiment directory. The committed ones are placeholders.
- The Wazuh rules for the vendor match the prefix `ridgeline-`, so a staff login doesn't set
  them off. No staff account may start with it.
- **Nobody can reach this host over the network yet.** The jump host may open RDP and SSH to
  `ep-ews`, and no rule lets anyone reach the jump host itself. That comes with the engineering
  conduit from the head office.

To add an account, add it to `staff` in `sites.yaml` and generate the files again.

## Between the sites

A packet from one site to another is ruled twice: where it leaves, and where it enters. What
comes out of an edge's tunnels goes through a ruleset of its own, `FROM-VPN`, which drops by
default.

**The three conduits of the sensors are all there is.** They take 30 rules: 18 at `fr`, 6 at
`ep`, and 3 each at `cs` and `fc`. The head office drops everything that one site sends to
another, because no conduit has such a path.

These are planned and have no rules yet:

- Process data from each site's historian to one at the head office.
- Logs and Wazuh agents into `fr-wazuh`.
- Time and names from `fr-ot-svc`.
- Engineering, from a jump host at the head office.
- Everything with an end at the internet, the vendor, or the utility.

[The plan](PLANS.md#46-what-the-head-office-does) has the design of each. [The WAN](wan.md) has
the tunnels themselves, and the filters that sit in front of these rules.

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
| Scripted runs | None. The six of `full` name the hosts of the single brewery |

**All four sites have the weather, the elevation, and the tariff of the Front Range.**
[The four places](REGIONS.md) has what they should be.

## What hasn't run

**No site has started on VMs.** This is what stands behind the files today:

- netcheck traces every conduit and every default drop of each site, as it does for the single
  brewery.
- The app's tests run its configure and pre-start stages for all four sites.
- A dry run started each site on 2026-12-26: phenix took the files, and every app ran, with no
  VM. It needed a phenix with the draft change below, so CI doesn't run it.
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
- The mirror that feeds `fr-malcolm`, and the staff accounts at `ep`. The mirrors that the sensors
  need don't exist yet.
- A restart of one site's simulation in VMs, with the broker that the `cherrymountain` app
  starts.

A site's first boot comes after
[the first run of the single brewery](../development/roadmap.md#the-first-run-on-a-phenix-host)
on a phenix host, since a site has the same risks and a few more.

## The nodes and networks

These come from the topology files of each site. A node does what the node of the same name does
in the single brewery, so [its page](../reference/nodes/index.md) is still right, apart from the
addresses and the differences above.

=== "fr"

    **Nodes**

    --8<-- "nodes-site-fr.md"

    **Networks**

    --8<-- "networks-site-fr.md"

=== "ep"

    **Nodes**

    --8<-- "nodes-site-ep.md"

    **Networks**

    --8<-- "networks-site-ep.md"

=== "cs"

    **Nodes**

    --8<-- "nodes-site-cs.md"

    **Networks**

    --8<-- "networks-site-cs.md"

=== "fc"

    **Nodes**

    --8<-- "nodes-site-fc.md"

    **Networks**

    --8<-- "networks-site-fc.md"

---
description: The Fort Collins site of the fleet - a brewpub with one firewall, two ISPs, and one flat network for the process and the building. Its network and weak spots.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:fuxa
  - component:malcolm
  - zone:ctrl
  - zone:ops
  - zone:bas
  - protocol:modbus
  - protocol:bacnet
---

# Fort Collins (fc)

Fort Collins is a brewpub. It brews, ferments, and pours, with no packaging line and no on-site
power. The company opened it as a pub, so nobody there programs a PLC, and nobody looks after the
network.

**Everything that controls anything is on one network: the process, the building, and the CO₂
detection.** So it's the site for an exercise about how far one foothold reaches. It's also the
site for one about a neglected router, because the pub's edge has a BGP session into the head
office.

Two things to know before you plan an exercise here:

- The red team has to start on `FC-PLANT`, or be given something to break. The one firewall lets
  three flows through, and each one is the sensor's
  ([What stands in the way](#what-stands-in-the-way)).
- The blue team has `fc-sensor` and nothing else. It's idle in a site alone, and the mirror that
  would feed it is planned ([Who's watching](#whos-watching)).

It's the smallest of the four. Like the other three, it hasn't started on VMs ([What hasn't
run](sites.md#what-hasnt-run)).

| | At `fc` |
|---|---|
| ISPs | ShadeCast Cable first, then Marmot Wireless. No BGP with either |
| Public addresses | One from each ISP: `203.0.113.10` and `198.18.102.2` |
| Tunnels | Two, `fc-a` over ShadeCast and `fc-b` over Marmot. AS 65020 inside them |
| Firewalls | `fc-fw-edge` |
| The plant | 3 PLCs, 421 tags, 85 alarms |
| Who watches it | `fc-sensor`, for the SOC at `fr`. It's idle until both are in one experiment |

## The network

A box is a network, and the number before each host is the last octet of its address. The names
leave out the prefix `fc-`. The six-sided box is the firewall, and a rounded one is a link to an
ISP. A host that's in two boxes has a foot in both networks: that's the PLCs. A box with double
sides isn't routed.

--8<-- "network-site-fc.md"

The picture is drawn from the topology file when these pages are built. It leaves out `FC-MGMT`,
the network of the simulation, which is
[out of bounds in an exercise](architecture.md#the-simulation-behind-it).

- There's one firewall, with two ISPs on one side and two networks on the other.
- `FC-PLANT` holds what the single brewery keeps in four zones: operations, the operator stations,
  the PLCs, and the building. The sensor is in there too.
- The three controllers of the building (`fc-bas-rtu-taproom`, `fc-bas-coldroom`, and
  `fc-bas-vent`) are neighbors of the PLCs.
- Each PLC is the only way into its field network.

## What's different here

- **One host does most of the jobs.** `fc-scada-fuxa` runs the screens of the process, the batch
  engine, and the screens of the building. It's the one host that's meant to write BACnet, and at
  the other sites the SCADA host only reads it. It also keeps the time for the PLCs, the operator
  station, the historian, and the sensor.
- `fc-fw-edge` answers for the names, because there's no `ot-svc`. It answers `FC-PLANT` only.
- There's no engineering workstation. The plan is for the head office to program these PLCs
  ([What's missing](#whats-missing)).
- There's no BBMD. The SCADA host and the building's controllers share a network, so a BACnet
  broadcast needs no help.
- It has one operator station. It still has a historian, because [a brewery keeps its records at
  the brewery](PLANS.md#41-what-each-site-is).
- With two ISPs, [the VPN and the default route fail over](wan.md#what-fails-over-and-how-fast).
- With no packaging line, the taps draw the beer from the serving tank
  ([What each site has](sites.md#what-each-site-has)).

## Weak spots

### The flat plant network

The flat network is on purpose: it's what a brewpub looks like. netcheck counts 45 pairs of hosts
here that share a zone network with no firewall between them, all of them on `FC-PLANT`. The Front
Range has 34. netcheck also lists the paths that are open here and blocked at the Front Range:

| From | To | Port | What answers |
|---|---|---|---|
| The HMI | A PLC | 502 | Modbus |
| The HMI | The historian | 8086 | InfluxDB, which asks for a token |
| The SCADA host | A PLC | 8443 | The programming API, which asks for a password |
| The historian | A PLC | 502 | Modbus |
| A PLC | The SCADA host | 1881 | FUXA. Anybody may look, and a write takes a sign-in |
| A PLC | The historian | 8086 | InfluxDB, which asks for a token |

netcheck tries each path with one pair of hosts. They're all on one VLAN, so every other host
there has the same reach. `fc-plc-brewhouse` serves OPC UA and not Modbus, and it's no better off:
it takes a write from [an anonymous session](../range/plc-security.md#weak-on-purpose) on port
4840. And the historian's MQTT broker, on port 1883, takes a message from anybody.

**For an attacker, the hard part is the first step.** From any host on `FC-PLANT`, a PLC is one
hop away, and [no OT protocol here asks who's calling](../reference/protocols/index.md).

**For a defender, the firewall has nothing to log.** At the Front Range, a host that tries a PLC
it shouldn't talk to hits `fr-fw-ot`, and [the drop is an alert in Wazuh](../range/monitoring.md).
Here the packet never meets a firewall. The packets themselves are the only evidence, which is why
the site gets a sensor.

To see the counts and the list:

```shell
python tools/netcheck/run_netcheck.py --site fc
```

### Other weak spots

- **The building is on the flat network.** Any host on `FC-PLANT` can send a command to
  `fc-bas-vent`, the CO₂ detection panel, and hold its purge fans off. netcheck's list above
  doesn't show that path, because it has TCP paths only, and BACnet is UDP. At the Front Range,
  `fr-fw-ot` lets three hosts send BACnet to the building.

    *What limits it:* the two CO₂ relays are wired, and
    [no write reaches them](../range/co2-life-safety.md#so-wheres-the-attack-surface).

- **`fc-scada-fuxa` has all the jobs.** It's the view of the process and of the building, the one
  address from which a BACnet write is expected, and the clock. The historian's records and the
  sensor's take their times from it.

    *What limits it:* nothing on the network. The PLCs
    [limit each setpoint](../range/plc-security.md#whats-in-good-shape) to its range, whoever
    writes it.

- **Nobody looks after `fc-fw-edge`.** Whoever owns it has the plant network behind it, and sees what
  goes into both tunnels. The sensor
  [doesn't check the certificate](front-range.md#from-being-the-hub) of `fr-malcolm` on 9200/tcp,
  so the edge can pose as `fr-malcolm` and take the sensor's password.

    *What limits it:* the head office takes only
    [the pub's own routes and addresses](wan.md#what-the-edges-filter) from it. Of those,
    `fr-fw-edge` lets `fc-sensor` through to two ports of `fr-malcolm`, and nothing else. That
    covers what `fr-fw-edge` forwards. The router itself
    [takes packets from all of the pub's addresses](front-range.md#from-being-the-hub).

- **`fc-sensor` sits on the plant network**, and every neighbor reaches it. It's the only host at the
  pub that may open a connection out of the site, and it's meant to hold
  [an account of the head office's Malcolm](sites.md#the-sensor).

    *What limits it:* a host firewall on the sensor lets only `fr-malcolm` in on 8005/tcp, where the
    packet captures are. It guards no other port.

- **The rules don't cover the firewall itself.** They filter what it forwards,
  [not what's addressed to it](../range/network.md#the-conduit-matrix). So a host in `FC-OFFICE`
  reaches the firewall's own address, and the range leaves VyOS
  [its default login](../reference/passwords.md#console-logins).

    *What limits it:* no file of the site turns on SSH, so that login is for the console. On the ISP
    links, a filter takes only [what the tunnels need](wan.md#what-the-edges-filter), and ICMP.

### What stands in the way

- **No rule lets the office into the plant**, or the plant into the office. `fc-fw-edge` lets
  three flows through in all, and each one is the sensor's. The site's health checks try the SCADA
  host and a PLC from `fc-corp-ws`, and expect a drop both times.
- From the VPN, one flow may enter: `fr-malcolm` to the sensor on 8005/tcp. A foothold at another
  site has no path to a PLC here.
- The field networks aren't routed. The way to a remote I/O is through its PLC, or from a host on
  that same VLAN.
- A new PLC program takes the password of the PLCs' API, and no host at the pub has it but the
  PLCs themselves.

That's one firewall between the office and a PLC, where `fr` and `ep` have two and a DMZ. But
today's rules let nothing through it except the sensor's three flows. An exercise has to start
the red team on `FC-PLANT`, or give it something to break.

## Who's watching

`fc-sensor` is the only pair of eyes here. It's set up to run Zeek, Suricata, and Arkime on a copy
of the site's traffic, and to send what it records to `fr-malcolm`. It's [idle in a site
alone](sites.md#the-sensor), and the mirror that would feed it is planned ([How the SOC sees four
plants](architecture.md#how-the-soc-sees-four-plants)).

With a mirror like the one at `fr`, the analysts would see who talks to a PLC or to the CO₂ panel
inside `FC-PLANT` and what they write, which is the traffic that no firewall here meets. They
wouldn't see:

- **The range's own alerts.** The sensor has Malcolm's stock detections only. The rules for a
  write from the wrong host name the hosts at `fr` by address.
- A sign-in on a host, or a packet that `fc-fw-edge` drops. No host here has a Wazuh agent, and no
  rule lets the firewall's logs through to `fr-wazuh`. Both are planned.

One thing is easier to judge here than at any other site. Nobody at the pub programs a PLC, so a
session to port 8443 from any host at the pub is worth a phone call.

## What's missing

- **A way to load a PLC program.** The plan is for `fr-ews` to do it, through one rule that
  `fc-fw-edge` keeps closed outside a maintenance window. It'll be the only conduit in the company
  that reaches a PLC from another site.
- Process data, logs, time, and names between here and the head office, also planned ([Between the
  sites](architecture.md#between-the-sites)).

[What a site alone doesn't do](sites.md#what-a-site-alone-doesnt-do) and [What hasn't
run](sites.md#what-hasnt-run) are true for all four sites.

## The nodes

| | At `fc` |
|---|---|
| Workflow | `topology/phenix-site-fc.yml` |
| Size | 19 VMs, 27 vCPUs, 55 GB |
| VLAN IDs | 209 to 221, and 502 and 503 for the links to the ISPs |
| The simulation's network | `FC-MGMT`, `172.17.0.0/16` |

Each link goes to the page of the same node in the single brewery. The image and the size that it
has there for `full` are right for this site, and the addresses aren't. The page of `scada-fuxa`
doesn't have the extra jobs of `fc-scada-fuxa`. `fc-sensor` has no page, because the single brewery
has no sensor: [The sensor](sites.md#the-sensor) has its image and its size.

--8<-- "node-index-site-fc.md"

## The networks

--8<-- "networks-site-fc.md"

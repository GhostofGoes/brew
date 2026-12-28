---
description: The Colorado Springs site of the fleet - a bought brewery with one firewall, a flat plant network, and one way out. Its network and weak spots.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:malcolm
  - zone:ctrl
  - zone:ops
  - zone:bas
  - protocol:modbus
  - protocol:s7
  - protocol:bacnet
---

# Colorado Springs (cs)

Colorado Springs is a brewery and taproom with a packaging line and no on-site power. The company
bought it from a competitor and is still bringing it into the fleet, so two designs meet here. The
edge firewall, the VPN, the sensor, and the small server for time, names, and logs are the
company's. The flat plant network and its `192.168.0.0/16` addresses came with the purchase.

**The engineering workstation and the PLCs share a VLAN.** So it's the site for an exercise about
an integration that's half done: what a flat network hands to whoever gets onto it, and what the
SOC of the new owner can see. It's also the site that a single fault cuts off from the company.

Two things to know before you plan an exercise here:

- The red team has to start on `CS-PLANT`, or be given something to break. No rule today leads to
  a PLC from an ISP, the office, the VPN, or the building
  ([What stands in the way](#what-stands-in-the-way)).
- The blue team has `cs-sensor` and nothing else. It's idle in a site alone, and the mirror that
  would feed it is planned ([Who's watching](#whos-watching)).

Like the other three, it hasn't started on VMs ([What hasn't run](sites.md#what-hasnt-run)).

| | At `cs` |
|---|---|
| ISPs | Bristlecone Broadband. No BGP with it |
| Public addresses | One from the ISP, `198.18.103.2` |
| Tunnels | One, `cs-a` over Bristlecone. AS 65040 inside it |
| Firewalls | `cs-fw-edge` |
| The plant | 4 PLCs, 518 tags, 93 alarms |
| Who watches it | `cs-sensor`, for the SOC at `fr`. It's idle until both are in one experiment |

## The network

A box is a network, and the number before each host is the last octet of its address. The names
leave out the prefix `cs-`. The six-sided box is the firewall, and the rounded one is the link
to the ISP. A host that's in two boxes has a foot in both networks: that's the PLCs. A box with
double sides isn't routed.

--8<-- "network-site-cs.md"

The picture is drawn from the topology file when these pages are built. It leaves out `CS-MGMT`,
the network of the simulation, which is
[out of bounds in an exercise](architecture.md#the-simulation-behind-it).

- There's one firewall, and everything that runs the process is on the same side of it.
- `CS-PLANT` holds what the single brewery keeps in three zones: operations, the operator
  stations, and the PLCs. The sensor is in there too.
- The building has a network of its own, so what it says to the plant goes through `cs-fw-edge`.
- Each PLC is the only way into its field network.

## What's different here

- **The engineering workstation is a neighbor of the PLCs.** In the single brewery, `ews` is [the
  one choke point](../range/vendor-access.md#the-choke-point) on the way to a PLC, behind a
  firewall and a jump host. Here there's no jump host, no DMZ, and no second firewall.
- Much of the conduit matrix has nobody to enforce it. For seven of its rows, the Front Range has
  a firewall in the path, and here the traffic stays inside `CS-PLANT`: the operator stations to
  the SCADA host and to the historian, the SCADA host to the PLCs in each of three protocols, the
  workstation to the PLCs, and the plant to `cs-ot-svc`.
- The building is the exception. Of the 25 rules on `cs-fw-edge`, 22 are between the plant and the
  building. The other three are for the sensor.
- No other site uses these addresses. The head office routes and filters three /24s that it didn't
  plan. The operator stations and the hosts of operations also have different last octets from
  the single brewery's ([Names and addresses](sites.md#names-and-addresses)).
- There's no `plc-power` and no power equipment ([What each site
  has](sites.md#what-each-site-has)).
- It has one ISP. Each of the other sites has two.

## Weak spots

### The flat plant network

The flat network is on purpose: it's what a company gets when it buys a competitor. netcheck
counts 65 pairs of hosts here that share a zone network with no firewall between them: 55 on
`CS-PLANT` and 10 on `CS-BAS`. The Front Range has 34. netcheck also lists the paths that are
open here and blocked at the Front Range:

| From | To | Port | What answers |
|---|---|---|---|
| An HMI | A PLC | 502 | Modbus |
| An HMI | The engineering workstation | 3389 | The sign-in of a remote desktop |
| An HMI | The historian | 8086 | InfluxDB, which asks for a token |
| The SCADA host | A PLC | 8443 | The programming API, which asks for a password |
| The historian | A PLC | 502 | Modbus |
| The engineering workstation | An HMI | 22 | SSH, which refuses root |
| A PLC | The SCADA host | 1881 | FUXA. Anybody may look, and a write takes a sign-in |
| A PLC | The historian | 8086 | InfluxDB, which asks for a token |

netcheck tries each path with one pair of hosts. They're all on one VLAN, so every other host
there has the same reach. The two PLCs that don't serve Modbus are no better off.
`cs-plc-brewhouse` takes a write from [an anonymous OPC UA
session](../range/plc-security.md#weak-on-purpose) on port 4840. `cs-plc-packaging` answers S7 on
port 102, from a server with [three published CVEs](../range/risks.md#decided-on-purpose). And the
historian's MQTT broker, on port 1883, takes a message from anybody.

**For an attacker, the hard part is the first step.** From any host on `CS-PLANT`, a PLC is one
hop away, and [no OT protocol here asks who's calling](../reference/protocols/index.md). The best
of those hosts is `cs-ews`. It has the tool that loads a PLC program, and the password of the
PLCs' API in a file that only root can read.

An open port 3389 isn't a session, though. No file of the site gives anybody an account on
`cs-ews`, and its remote desktop and its SSH refuse root. What's left is `xrdp` itself, which has
[open CVEs that are reachable before the sign-in](../range/risks.md#decided-on-purpose). An
exercise that wants an engineer's session has to add the account, or start at the console.

**For a defender, the firewall has nothing to log.** At the Front Range, a host that tries a PLC
it shouldn't talk to hits `fr-fw-ot`, and [the drop is an alert in Wazuh](../range/monitoring.md).
Here the packet never meets a firewall. The packets themselves are the only evidence, which is why
the site gets a sensor.

To see the counts and the list:

```shell
python tools/netcheck/run_netcheck.py --site cs
```

### Other weak spots

- **The plant reaches into the building.** `cs-scada-fuxa` and `cs-ews` may send BACnet to the
  building's controllers. The firewall goes by address and port, and can't tell a read from a
  write. So a foothold on either one reaches the purge fans,
  [the part of the CO₂ protection that can be written](../range/co2-life-safety.md#so-wheres-the-attack-surface).

    An HMI gets there too. It may open the screens of `cs-bas-fuxa`, and its kiosk holds the
    operator's password, which is good for
    [the Stop button of each fan](../exercises/co2-fans-stopped.md#what-red-does).

    *What limits it:* no rule lets an HMI or a PLC send BACnet there directly. The CO₂ relays are
    wired.

- **`cs-ot-svc` is a BBMD.** It passes a BACnet broadcast from any host on `CS-PLANT` into the
  building. At the Front Range, only a host in operations can hand it one.

    *What limits it:* `cs-fw-edge` takes the broadcast from `cs-ot-svc` alone, and only to
    `cs-bas-bbmd`.

- **There's one way out:** one ISP, one link, and one tunnel. Whoever cuts it has a site that the SOC
  can't see. In the lab, where the WAN ran without VMs, `cs` lost the head office when its own ISP
  [announced a prefix that it didn't own](wan.md#the-mock-internet).

    *What limits it:* the plant runs without the tunnel.

- **The plant and the building meet at the edge.** While `cs-fw-edge` is down, the SCADA host has no
  CO₂ readings, and the HMIs have no screen of the building.

    *What limits it:* the building's controllers run on their own logic.

- **`cs-sensor` sits on the plant network**, and every neighbor reaches it. It's the only host on
  `CS-PLANT` that may open a connection out of the site, and it's meant to hold
  [an account of the head office's Malcolm](sites.md#the-sensor).

    *What limits it:* a host firewall on the sensor lets only `fr-malcolm` in on 8005/tcp, where the
    packet captures are. It guards no other port.

- **The rules don't cover the firewall itself.** They filter what it forwards,
  [not what's addressed to it](../range/network.md#the-conduit-matrix). So a host in `CS-OFFICE`
  reaches the firewall's own address, and the range leaves VyOS
  [its default login](../reference/passwords.md#console-logins).

    *What limits it:* no file of the site turns on SSH, so that login is for the console. On the ISP
    link, a filter takes only [what the tunnel needs](wan.md#what-the-edges-filter), and ICMP.

### What stands in the way

- **No rule lets the office into the plant**, or the plant into the office. The site's health
  checks try four ports of `CS-PLANT` from `cs-corp-ws`, and expect a drop each time.
- From the VPN, one flow may enter: `fr-malcolm` to the sensor on 8005/tcp. A foothold at another
  site has no path to a PLC here.
- The field networks aren't routed. The way to a remote I/O is through its PLC, or from a host on
  that same VLAN.
- Nothing in the building may reach a PLC. Its controllers may send BACnet to `cs-scada-fuxa` and
  `cs-ews`, `cs-bas-fuxa` may write to the historian, and the rest is time, names, logs, and
  broadcasts to `cs-ot-svc`.

So none of today's rules leads to a PLC from outside `CS-PLANT`. An exercise has to start the red
team on that network, or give it something to break.

## Who's watching

`cs-sensor` is the only pair of eyes here. It's set up to run Zeek, Suricata, and Arkime on a copy
of the site's traffic, and to send what it records to `fr-malcolm`. It's [idle in a site
alone](sites.md#the-sensor), and the mirror that would feed it is planned ([How the SOC sees four
plants](architecture.md#how-the-soc-sees-four-plants)).

With a mirror like the one at `fr`, the analysts would see who talks to a PLC inside `CS-PLANT`
and what they write, which is the traffic that no firewall here meets. They wouldn't see:

- **The range's own alerts.** The sensor has Malcolm's stock detections only. The rules for a
  write from the wrong host name the hosts at `fr` by address.
- A sign-in on `cs-ews`, or a packet that `cs-fw-edge` drops. No host here has a Wazuh agent, and
  no rule lets the logs of `cs-fw-edge` and `cs-ot-svc` through to `fr-wazuh`. Both are planned.
- What happens while the tunnel is down, until it's up again.

## What's missing

- **Engineering from the head office**, which is planned: a remote desktop to `cs-ews` from a jump
  host at the head office. Neither the rule, nor the jump host, nor an account exists.
- Process data, logs, time, and names between here and the head office, also planned ([Between the
  sites](architecture.md#between-the-sites)).

[What a site alone doesn't do](sites.md#what-a-site-alone-doesnt-do) and [What hasn't
run](sites.md#what-hasnt-run) are true for all four sites.

## The nodes

| | At `cs` |
|---|---|
| Workflow | `topology/phenix-site-cs.yml` |
| Size | 26 VMs, 37 vCPUs, 69 GB |
| VLAN IDs | 409 to 421, and 506 for the link to the ISP |
| The simulation's network | `CS-MGMT`, `172.19.0.0/16` |

Each link goes to the page of the same node in the single brewery. The image and the size that it
has there for `full` are right for this site, and the addresses aren't. `cs-sensor` has no page,
because the single brewery has no sensor: [The sensor](sites.md#the-sensor) has its image and its
size.

--8<-- "node-index-site-cs.md"

## The networks

--8<-- "networks-site-cs.md"

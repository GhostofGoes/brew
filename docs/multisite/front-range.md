---
description: The Front Range site of the fleet - the flagship brewery with the company's SOC, the hub of the VPN, and the vendor's way in. Its network and weak spots.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:malcolm
  - component:wazuh
  - zone:dmz
  - zone:soc
  - zone:ctrl
  - zone:wan
  - protocol:ipsec
  - protocol:bgp
---

# Front Range (fr)

Front Range is the flagship brewery and taproom, and the first one that CherryMountain built.
Its network was rebuilt to the company's standard after it grew, and that's the network of
[the single brewery](../range/index.md). The plant, the private addresses, and the PLC programs
are the same as in `full`, and each hostname has `fr-` in front.

It's also the head office. The company's one SOC is here, with the hub of the VPN and the
vendor's way in.

**What the company shares is all behind one edge router.** So this is the site for an exercise
about the hub: what a foothold at a small site is worth here, and what the SOC sees of it.

Two things to know before you plan an exercise here:

- The red team has to start in the DMZ or in the plant, for example on `fr-dmz-jump`, which may
  open a remote desktop on `fr-ews`. No rule today leads there from an ISP or from the office.
- The blue team has the company's whole SOC, and the hub itself is the part that the SOC sees
  least ([Who's watching](#whos-watching)).

Like the other three, it hasn't started on VMs ([What hasn't run](sites.md#what-hasnt-run)).

| | At `fr` |
|---|---|
| ISPs | ShadeCast Cable and Tumbleweed Fiber, with BGP to both |
| Public addresses | A prefix of its own, `198.18.105.0/24`, from AS 64505 |
| Tunnels | All five of the company end here |
| Firewalls | `fr-fw-edge` and `fr-fw-ot`, with the DMZ between them |
| The plant | 5 PLCs, 588 tags, 106 alarms |
| Who watches it | Its own SOC: Malcolm, Wazuh, and two analyst desktops |

## The network

A box is a network, and the number before each host is the last octet of its address. The names
leave out the prefix `fr-`. A six-sided box is a firewall, and a rounded one is a link to an
ISP. A host that's in two boxes has a foot in both networks: that's the PLCs and `fr-rtu-der`. A
box with double sides isn't routed.

--8<-- "network-site-fr.md"

The picture is drawn from the topology file when these pages are built. It leaves out the two
networks of the simulation, `FR-MGMT` and `MIRROR`, which are
[out of bounds in an exercise](architecture.md#the-simulation-behind-it).

- Two firewalls and the DMZ stand between an ISP and a PLC.
- The five PLCs share `FR-CTRL`. Each one is the only way into its field network, apart from
  `FR-FIELD-PWR`, where `fr-rtu-der` has a foot too.
- The SOC is behind `fr-fw-ot`, next to the plant. So what another site sends to the SOC goes
  through the edge, the DMZ, and the second firewall.

## What's different here

Compared with the single brewery:

- **It has none of the five hosts outside the company**: the ISP's router, the host that stands
  for the internet, the utility's router and its DERMS, and the vendor's workstation. That's 39
  VMs in place of 44. There's also no rule yet for traffic with any of them.
- The edge has two ISPs in place of one, a BGP session with each, and the five tunnels. A private
  address leaves as `198.18.105.2`.
- The private addresses are the same. So the range's own Suricata rules and Zeek script, which
  name hosts by address, are right here and at no other site.

Compared with the other three sites:

- It's the only one with a SOC, with a packet mirror today, and with the vendor's gateway and
  jump host.
- It's the only one with an AS and a prefix of its own on the internet. When it loses one ISP,
  no tunnel has to move ([The VPN](wan.md#the-vpn)).
- Its edge stands between any two of the other sites, and it drops everything that one of them
  sends to another.

## Weak spots

### From the single brewery

The plant is the same as in `full`, so what's weak there is weak here:

- **Any PLC can reach the other four.** They share a network, and `fr-plc-brewhouse` gives an
  anonymous OPC UA session the operator role
  ([Weak on purpose](../range/plc-security.md#weak-on-purpose)). From outside `FR-CTRL`,
  `fr-fw-ot` lets only `fr-scada-fuxa` and `fr-ews` in.
- `fr-ews` reaches every PLC, the building's SCADA, and the building's controllers. It shares
  `FR-OPS` with the SCADA host, the historian, and `fr-ot-svc`, with no firewall in between. The
  one way to sign in to it from another zone is from `fr-dmz-jump`.
- The vendor's sign-in has a one-time code that a phishing proxy can relay, and nobody approves
  a session ([Accepted risks](../range/vendor-access.md#accepted-risks)). The vendor's jump host
  reaches `fr-ews` and no other site.

netcheck counts 34 pairs of hosts here that share a zone network with no firewall between them.
[Risks](../range/risks.md#decided-on-purpose) has the rest of the list, with the reasons.

### From being the hub

- **Every tunnel ends at `fr-fw-edge`.** Whoever owns this router sees what comes out of all five
  tunnels, and can speak to the sites as any host of the head office. While it's down, no site
  reaches the SOC.

    *What limits it:* a site's edge lets one thing through from a tunnel, and that's `fr-malcolm` to
    the site's sensor on 8005/tcp. The plants run without the tunnels. On the ISP links,
    [a filter](wan.md#what-the-edges-filter) drops what the tunnels and BGP don't need, apart
    from ICMP.

- **The rules don't cover the router itself.** They filter what it forwards,
  [not what's addressed to it](../range/network.md#the-conduit-matrix). So a host in `FR-CORP` or
  `FR-DMZ` reaches the router's own address with no filter in the way, and whoever owns the edge
  of another site reaches it through a tunnel. The range leaves VyOS
  [its default login](../reference/passwords.md#console-logins).

    *What limits it:* no file of the site turns on SSH, so that login is for the console. From a
    tunnel, only a source address of that tunnel's site gets through.

- **`fr-malcolm` takes connections from three sites.** That's a way from a sensor through both
  firewalls into `FR-SOC`, where the four hosts have no firewall between them. At `cs` and `fc`,
  the sensor is on the same network as the PLCs, the HMIs, and the SCADA host.

    *What limits it:* a rule names one sensor, one host, and one port, 5044/tcp or 9200/tcp. The
    first asks for a client certificate, the second for a password. From `FR-SOC`, a rule leads to
    `fr-ot-svc` and to the sensors, and none to a PLC.

- **The three sensors share one certificate and one account, `sensor`.** Malcolm's basic
  authentication has no roles, so the password that a sensor holds also signs in to Malcolm's web
  pages. A sensor doesn't check the certificate on 9200/tcp, so a router on the way can pose as
  `fr-malcolm` and take the password.

    *What limits it:* no rule opens the web pages (443/tcp) to another zone, so that takes a host in
    `FR-SOC`. From the sensor itself, the password is good for OpenSearch on 9200/tcp, where
    Malcolm keeps its records.

- **Four sites would share one store.** Malcolm is set to keep 24 GB of indexes, and the oldest go
  first. Enough noise at one site pushes out the records of all four.

    *What limits it:* nothing. More space is [planned](PLANS.md#46-what-the-head-office-does).

**In a site alone, `fr-malcolm` listens for no sensor.** It opens the two ports only when the
experiment has a sensor too, and no experiment has both yet. The firewall rules are in the files
already.

## Who's watching

- `fr-malcolm` gets a copy of what the hosts receive in eleven networks: every network in the
  picture except `FR-CORP`, `FR-SOC`, and the links to the ISPs.
- `fr-wazuh` has agents on eleven hosts, and the logs of `fr-fw-edge`, `fr-fw-ot`, and
  `fr-ot-svc`.

[Monitoring](../range/monitoring.md) says what each of the two can and can't see. That holds here,
without the traffic of the vendor and the utility.

**The hub is the part that they see least.** The mirror leaves out the routers and the SOC, so
Malcolm has no copy of what comes out of a tunnel. Wazuh hears about a packet from another site
only when a firewall drops it, because an allowed one isn't logged.

[How the SOC sees four plants](architecture.md#how-the-soc-sees-four-plants) has the sensors'
way in and what's planned.

## What's missing

- **The vendor's tunnel.** Its other end is on the internet, so the scenario has no `wireguard`
  app and the edge has no rule for it. `fr-dmz-vpn` starts with no tunnel, and nobody reaches
  `fr-dmz-jump` from outside.
- The utility. `fr-rtu-der` has no master, and the edge has no IPsec tunnel to it.
- The rest of the head office, which is planned: a historian for the whole company, a jump host
  for its engineers, and the logs, the time, and the names of the other sites.

[What a site alone doesn't do](sites.md#what-a-site-alone-doesnt-do) and
[What hasn't run](sites.md#what-hasnt-run) are true for all four sites.

## The nodes

| | At `fr` |
|---|---|
| Workflow | `topology/phenix-site-fr.yml` |
| Size | 39 VMs, 62 vCPUs, 151 GB |
| VLAN IDs | 104 to 118, and 500 and 501 for the links to the ISPs |
| The simulation's network | `FR-MGMT`, `172.16.0.0/16` |

Each link goes to the page of the same node in the single brewery. The image and the size that it
has there for `full` are right for this site, and so are the private addresses. The ISP side of
`fr-fw-edge` isn't.

--8<-- "node-index-site-fr.md"

## The networks

--8<-- "networks-site-fr.md"

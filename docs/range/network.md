---
description: The range's network - the Purdue zones and their SL targets, the VLAN and IP plan, the default-deny conduit matrix, the protocols, and the WAN emulation.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - component:vyos
  - zone:ops
  - zone:ctrl
  - zone:field
  - zone:dmz
  - zone:bas
  - zone:soc
  - zone:derlink
  - protocol:ipsec
  - protocol:bacnet
---

# Network

The network is cut up the way a careful OT site cuts it up: Purdue levels, zones and conduits
from ISA/IEC 62443, a default-deny firewall at each boundary, and field networks that aren't
routed at all. It's the part of the range that makes lateral movement cost something, and it's
the part a blue team reasons about most.

Two VyOS routers do the work: `fw-edge` at the perimeter and `fw-ot` into the OT zones. Both run
a rolling VyOS build, and the firewall rulesets come from the phenix `vrouter` app plus a
post-boot script for what the templates can't render.

## The zones

```mermaid
flowchart TB
  subgraph L5["Internet / external (L5)"]
    ISP["isp-rtr"]
    VWS["vendor-ws"]
    DERMS["utility-derms"]
  end
  subgraph L4["Enterprise (CORP, L4)"]
    CWS["corp-ws"]
  end
  FWEDGE{{fw-edge}}
  subgraph L35["IT/OT DMZ (L3.5)"]
    direction TB
    VPN["dmz-vpn"]
    JUMP["dmz-jump"]
    VPN ~~~ JUMP
  end
  FWOT{{fw-ot}}
  subgraph L3["Site operations (OPS, L3)"]
    direction TB
    FUXA["scada-fuxa"]
    HIST["historian"]
    EWS["ews"]
    SVC["ot-svc (BBMD)"]
    FUXA ~~~ HIST ~~~ EWS ~~~ SVC
  end
  HMI["HMI (L2): kiosks"]
  CTRL["CTRL (L1): 5 PLCs"]
  FIELD["FIELD-* (L0): unrouted I/O islands"]
  DER["DERLINK: rtu-der"]
  BAS["BAS: bas-fuxa, bas-bbmd, 3 devices"]
  SOC["SOC: malcolm, wazuh, analysts"]
  ISP --- FWEDGE
  DERMS -. IPsec .- FWEDGE
  FWEDGE --- CWS & L35
  L35 --- FWOT
  FWOT --- L3 & HMI & CTRL & DER & BAS & SOC
  CTRL --- FIELD
```

| Zone | Purdue level | SL target | What's in it |
|---|---|---|---|
| INET, VENDOR, UTIL | 5 (external) | — | Untrusted: the internet, the vendor, the utility |
| CORP | 4 | 1 | One office workstation, an attach point for business IT |
| DMZ | 3.5 | 2 | The WireGuard gateway and the Guacamole jump host |
| OPS | 3 | 2 | The historian, the EWS, the services, and the SCADA server |
| HMI | 2 | 2 | The two thin-client kiosks |
| BAS | 2 (facilities) | 1 | A separate facilities system |
| CTRL | 1 | 2 | The five PLCs |
| FIELD-* | 0 | 2 | Unrouted I/O islands |
| DERLINK | 1 | 2 | The utility-facing side of `rtu-der` |
| SOC | 3 (security) | 2 | Malcolm, Wazuh, and the two analyst desktops |
| MGMT | — | — | The simulation plane. Out of bounds for exercises |

The security-level targets are notional design targets.

**Field networks are unrouted L2 islands.** Each PLC is dual-homed (CTRL plus its own FIELD
VLAN) and is the only L1 path to its I/O. The one exception is FIELD-PWR, where `rtu-der` is a
second Modbus client of the power devices. Routing is static everywhere.

## The VLAN and IP plan

| VLAN | ID | Subnet | Gateway | Members |
|---|---:|---|---|---|
| INET | 101 | 203.0.113.0/24 | isp-rtr .1 | fw-edge .2, util-rtr .3, inet-traffic .10 |
| VENDOR | 102 | 198.51.100.0/24 | isp-rtr .1 | vendor-ws .10 |
| UTIL | 103 | 192.0.2.0/24 | util-rtr .1 | utility-derms .10 |
| CORP | 104 | 10.10.10.0/24 | fw-edge .1 | corp-ws .10 |
| DMZ | 105 | 10.10.20.0/24 | fw-edge .1 | fw-ot .2, dmz-vpn .10, dmz-jump .11 |
| OPS | 106 | 10.20.30.0/24 | fw-ot .1 | scada-fuxa .10, historian .11, ews .12, ot-svc .13 |
| HMI | 107 | 10.20.20.0/24 | fw-ot .1 | hmi-brewhouse .10, hmi-packaging .11 |
| CTRL | 108 | 10.20.10.0/24 | fw-ot .1 | plc-brewhouse .11 to plc-power .15 |
| FIELD-BH | 109 | 10.20.11.0/24 | none | plc-brewhouse .1, rio-brewhouse .10 |
| FIELD-CEL | 110 | 10.20.12.0/24 | none | plc-cellar .1, rio-cellar .10 |
| FIELD-PKG | 111 | 10.20.13.0/24 | none | plc-packaging .1, rio-packaging .10 |
| FIELD-UTL | 112 | 10.20.14.0/24 | none | plc-utilities .1, rio-utilities .10, glycol-chiller .11 |
| DERLINK | 113 | 10.20.15.0/24 | fw-ot .1 | rtu-der .10 |
| FIELD-PWR | 114 | 10.20.16.0/24 | none | plc-power .1, rtu-der .2, relay-main .20, pv-inverter .21, bess-pcs .22, gen-ats .23 |
| BAS | 115 | 10.30.10.0/24 | fw-ot .1 | bas-bbmd .5, bas-fuxa .10, bas-rtu-taproom .20, bas-coldroom .21, bas-vent .22 |
| SOC | 116 | 10.40.10.0/24 | fw-ot .1 | malcolm .10, wazuh .11, soc-analyst .12, soc-purple .13 |
| MGMT | 117 | 172.16.0.0/16 | none | The simulation and the field devices' back channel |
| MIRROR | 118 | 172.30.0.0/16 | — | Malcolm's mirror NIC |

The WireGuard tunnel (10.99.0.0/24) isn't a VLAN; it lives between `vendor-ws` and `dmz-vpn`.
[Nodes](../reference/nodes/index.md) has the generated per-node table, and
[Networks](../reference/networks.md) the per-variant VLAN list. The full routing table (the
IPsec policies, the DNAT, the NAT) is in the archived [design document](../archive/index.md).

## The conduit matrix

Default deny, stateful, logged. Every allowed flow is here; everything else is dropped at the
firewall and logged to Wazuh. **Intra-zone traffic isn't filtered** (the firewalls sit between
zones, not inside one), so a host sharing a VLAN with its neighbors reaches them, and Malcolm
sees that through the mirror.

**Traffic to a router's own address isn't filtered either:** IKE, and the routers' own NTP and
syslog. The rulesets cover only what a router forwards, and `netcheck` reports the rest as `local`.
SSH would be open too, but nothing in the range turns it on: you reach a router over its console.
One place differs. At a site of [the fleet](../multisite/index.md), the edge router
filters what its ISP links bring to the router itself
([The WAN](../multisite/wan.md#what-the-edges-filter)).

| Source → destination | Service | Firewall | Purpose |
|---|---|---|---|
| CORP → INET | 80/443/25, NTP, DNS | fw-edge | Office web and mail (protonuke noise) |
| INET → dmz-vpn | UDP 51820 (DNAT) | fw-edge | Vendor WireGuard |
| vendor tunnel → dmz-jump | TCP 443 | dmz-vpn nftables | Guacamole login. Anything else from the tunnel is dropped and alerts |
| DMZ → ot-svc | NTP, DNS | fw-ot | Time (Guacamole TOTP needs it) and names |
| utility-derms → rtu-der | TCP 20000 (DNP3) | fw-edge, fw-ot | DER telemetry and control, over IPsec |
| dmz-jump → ews | RDP 3389, SSH 22 | fw-ot | Vendor sessions |
| HMI → scada-fuxa, bas-fuxa | TCP 1881 | fw-ot | Operator HMI |
| HMI → historian | TCP 3000 | fw-ot | The historian's Grafana |
| scada-fuxa → PLCs | OPC UA 4840, S7 102, Modbus 502 | fw-ot | SCADA polling |
| scada-fuxa → BAS devices | BACnet 47808 | fw-ot | Reads of the CO₂ objects. **scada-fuxa never writes BACnet** |
| ot-svc BBMD ↔ bas-bbmd | BACnet 47808 | fw-ot | BBMD forwarding (see below) |
| BAS devices → scada-fuxa, ews | BACnet 47808 | fw-ot | The unicast I-Am that answers a forwarded Who-Is |
| ews → PLCs | OpenPLC REST 8443, 502, 4840, 102 | fw-ot | Programming and diagnostics |
| ews → bas-fuxa, BAS devices | 1881, BACnet 47808 | fw-ot | BAS engineering |
| bas-fuxa → historian | TCP 8086 | fw-ot | The building's process data |
| All routed OT zones → ot-svc | NTP, DNS, syslog | fw-ot | Time, names, logs |
| ot-svc, firewalls, agents → wazuh | syslog 514, agent 1514/1515 | fw-ot | Into the SIEM |

The SCADA-to-BACnet row is the one to dwell on: scada-fuxa reads the CO₂ objects and never
writes them, because the [CO₂ interlock](co2-life-safety.md) is hardwired. A WriteProperty from
scada-fuxa alerts ([Monitoring](monitoring.md)).

## BACnet across the firewall

A router never forwards a broadcast, and BACnet discovery is a broadcast. So two BACnet
broadcast management devices (BBMDs) carry it: one on `ot-svc` (OPS) and one on `bas-bbmd`
(BAS). Each one's broadcast distribution table lists both.

The flow, confirmed on a VyOS VM and a Linux router with a real FUXA 1.3.5 in the `bbmd` spike:

1. scada-fuxa broadcasts a Who-Is.
2. The OPS BBMD forwards it to the BAS BBMD (conduit rule 1), which rebroadcasts it on BAS.
3. The device sends its I-Am straight to scada-fuxa (conduit rule 2, which is required and has
   no router-to-router rule to cover it).
4. scada-fuxa then reads by unicast, on the I-Am's connection-tracking entry.

A third rule (BAS BBMD to OPS BBMD) carries unsolicited broadcast I-Ams and is optional, because
FUXA binds its own address and never hears a rebroadcast. The full BBMD trace, with the packet
counts, is in the archive.

## WAN emulation

The `vrouter` app applies netem to router egress, so the WAN links behave like WAN links:

- **isp-rtr:** about 30 ms of delay and 1% loss on the vendor path (VENDOR and INET egress),
  and a 50 Mbit/s limit on INET.
- **util-rtr:** about 20 ms of delay on the utility WAN.

## What hasn't run on a VM

The rulesets, the post-boot VyOS script, and the SoH network probes are checked statically by
`tools/netcheck`, which traces every conduit and every default drop through the routes, NAT,
IPsec, and rulesets. They haven't run on a VyOS VM. The IPsec conduit and the BBMD forwarding
have, in spikes. **The spike's tunnel used SHA-1 and Diffie-Hellman group 2.** The range's
phenix now sets IKEv2, AES-256, SHA-256, and group 19, the dry run checks the rendered
configuration of both routers, and no VyOS router has run it yet. [Risks](risks.md) has the
list.

---
description: The company's whole network in pictures - four sites and their zones, the VPN, how the SOC sees four plants, what may cross, and what's planned.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - role:blue-team
  - component:vyos
  - component:malcolm
  - component:wazuh
  - component:helics
  - zone:wan
  - zone:soc
  - zone:dmz
  - zone:ops
  - zone:ctrl
  - protocol:ipsec
---

# The architecture of the fleet

This is the network of the whole company: four breweries, the internet between them, and one SOC
for all four. The page goes from the big picture to the layers of a site, how process
data moves, what the SOC sees, and what may cross from one site to another.

**It's a design with tested parts: no site and no fleet has started on VMs.** For one site at a
time, with its addresses and its hosts, see [Front Range](front-range.md),
[Eastern Plains](eastern-plains.md), [Colorado Springs](colorado-springs.md), and
[Fort Collins](fort-collins.md).

## The whole picture

**Solid is built, which means that the generated files have it. Dashed is planned.** Each site is a
frame, and each box in it is a network, with the main things on it. `×5` after a name means five
such networks. A six-sided box is a firewall, which is the router too. A thick line is a site's
VPN to the head office.

```mermaid
%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, "flowchart": {"rankSpacing": 40, "wrappingWidth": 420, "minNodeWidth": 40, "padding": 8}}}%%
flowchart TB
  VEN(["the vendor"])
  UTI(["the utility"])
  NET(["<b>The mock internet</b><br/>one carrier, four ISPs, and one public host"])
  FRE{{"fr-fw-edge"}}
  FCE{{"fc-fw-edge"}}
  CSE{{"cs-fw-edge"}}
  EPE{{"ep-fw-edge"}}
  subgraph EP["<b>ep</b> Eastern Plains"]
    EPC["<b>CORP</b> one PC"]
    EPD["<b>DMZ</b> jump host"]
    EPT{{"ep-fw-ot"}}
    EPC ~~~ EPD --- EPT --- EPZ
    subgraph EPZ[" "]
      EPS["<b>SOC</b><br/><b>sensor</b>"]
      EPO["<b>OPS</b><br/>SCADA, EWS,<br/>historian"]
      EPH["<b>HMI</b> 2 kiosks"]
      EPB["<b>BAS</b> building"]
      EPL["<b>DERLINK</b><br/>utility's RTU"]
      EPK["<b>CTRL</b> ×5<br/>1 PLC each"]
      EPF["<b>FIELD</b> ×5"]
      EPS ~~~ EPH ~~~ EPB ~~~ EPL
      EPO ~~~ EPK --- EPF
    end
  end
  subgraph CS["<b>cs</b> Colorado Springs"]
    CSO["<b>OFFICE</b> one PC"]
    CSB["<b>BAS</b> building"]
    CSP["<b>PLANT</b><br/>SCADA, historian,<br/>EWS, 2 HMIs,<br/>4 PLCs, <b>sensor</b>"]
    CSF["<b>FIELD</b> ×4"]
    CSO ~~~ CSB ~~~ CSP --- CSF
  end
  subgraph FC["<b>fc</b> Fort Collins"]
    FCO["<b>OFFICE</b> one PC"]
    FCP["<b>PLANT</b><br/>SCADA, historian,<br/>1 HMI, 3 PLCs,<br/>building, <b>sensor</b>"]
    FCF["<b>FIELD</b> ×3"]
    FCO ~~~ FCP --- FCF
  end
  subgraph FR["<b>fr</b> Front Range, head office"]
    FRC["<b>CORP</b> one PC"]
    subgraph FRD["<b>DMZ</b>"]
      FRV["vendor's gateway, jump host"]
      FRH["company historian"]
      FRJ["engineers' jump host"]
      FRV ~~~ FRH ~~~ FRJ
    end
    FRT{{"fr-fw-ot"}}
    FRC ~~~ FRD --- FRT --- FRZ
    subgraph FRZ[" "]
      FRS["<b>SOC</b><br/>Malcolm, Wazuh,<br/>two analysts"]
      FR_OPS["<b>OPS</b><br/>SCADA, EWS,<br/>historian"]
      FRK["<b>CTRL</b> 5 PLCs"]
      FRM["<b>HMI</b> 2 kiosks"]
      FRB["<b>BAS</b> building"]
      FRL["<b>DERLINK</b><br/>utility's RTU"]
      FRF["<b>FIELD</b> ×5"]
      FRS ~~~ FRM ~~~ FRB ~~~ FRL
      FR_OPS ~~~ FRK --- FRF
    end
  end
  VEN -.- NET
  UTI -.- NET
  NET --- FRE
  NET --- FCE
  NET --- CSE
  NET --- EPE
  FCE --- FC
  CSE --- CS
  FRE --- FR
  EPE --- EP
  FCE ==> FRE
  CSE ==> FRE
  EPE ==> FRE
  FC ~~~ FRE
  CS ~~~ FRE
  FRE ~~~ EP
  classDef planned stroke-dasharray: 5 4
  class VEN,UTI,FRH,FRJ planned
```

The finer points of the picture:

- The inner frame with no name, at `fr` and `ep`, is what's behind the second firewall.
- A line from a firewall to a frame means that it has a leg in each network of that frame, apart
  from FIELD and what's behind the second firewall.
- The line from CTRL or PLANT to FIELD stands for the PLCs, which have a foot in both networks.
- The three boxes in the DMZ of `fr` are hosts.
- The networks of the simulation aren't drawn. [They're below](#the-simulation-behind-it).

The solid parts are in five workflows today, one for each site and one for the internet. The
single experiment that joins them is planned.

### From the outside in

1. The mock internet is a carrier and four ISPs on six BGP routers, with one host, `inet`, that
   stands for everything else. The vendor and the utility of
   [the single brewery](../range/network.md) are to become customers of an ISP.
2. The edge of each site does everything at once: the uplinks, NAT, the VPN, and the firewall.
   `cs` has one ISP, and the others have two.
3. The VPN has five tunnels, two each from `fc` and `ep` and one from `cs`. All of them end at
   `fr-fw-edge`, so the head office is between any two of the other sites.
   [The WAN](wan.md#the-vpn) has the tunnels and what fails over.
4. `fc` and `cs` have one firewall. The office has a network of its own, and nearly everything
   else shares PLANT. A foothold there is one hop from a PLC.
5. `fr` and `ep` have two firewalls, with a DMZ between them. The second one keeps operations,
   the HMIs, control, the building, the utility's link, and security apart. `ep` also keeps the
   PLCs apart from each other.
6. The field networks are behind the PLCs at every site, and no router has a leg on one. At `fr`
   and `ep`, the utility's RTU is a second way into the field network of the power equipment.
7. The head office is `fr`. It has the hub of the VPN and the company's one SOC, and two more
   hosts are planned for its DMZ: a historian for the whole company, and a jump host for its
   engineers.

## Layer by layer

**Where two layers of a site have the same network, no firewall is between them.** So read down a
column: `FC-PLANT` is five of the layers, and `CS-PLANT` is four.

| Layer | `fr` | `ep` | `cs` | `fc` |
|---|---|---|---|---|
| ISPs | ShadeCast, Tumbleweed | Tumbleweed, then ShadeCast | Bristlecone | ShadeCast, then Marmot |
| Edge | `fr-fw-edge` | `ep-fw-edge` | `cs-fw-edge` | `fc-fw-edge` |
| Office | `FR-CORP` | `EP-CORP` | `CS-OFFICE` | `FC-OFFICE` |
| DMZ | `FR-DMZ` | `EP-DMZ` | None | None |
| Second firewall | `fr-fw-ot` | `ep-fw-ot` | None | None |
| Operations | `FR-OPS` | `EP-OPS` | `CS-PLANT` | `FC-PLANT` |
| HMIs | `FR-HMI` | `EP-HMI` | `CS-PLANT` | `FC-PLANT` |
| Control | `FR-CTRL` | `EP-CTRL-BH`, `EP-CTRL-CEL`, `EP-CTRL-PKG`, `EP-CTRL-UTL`, `EP-CTRL-PWR` | `CS-PLANT` | `FC-PLANT` |
| Field | 5 networks | 5 networks | 4 networks, no power | 3 networks, no packaging and no power |
| Building | `FR-BAS` | `EP-BAS` | `CS-BAS` | `FC-PLANT` |
| The utility's link | `FR-DERLINK` | `EP-DERLINK` | None | None |
| Security | `FR-SOC`: the SOC | `EP-SOC`: a sensor | `CS-PLANT`: a sensor | `FC-PLANT`: a sensor |

At `fr` and `ep`, a packet from one layer to another crosses a firewall, apart from the field:
the PLCs and the utility's RTU have a foot in it.

In the first row, "then" marks a backup. `fr` uses both of its ISPs at once, and `ep` and `fc`
keep their second one as a backup.

## Inside a site

Process data moves the same way at every site, because the devices and the programs are the same.
What differs is how many firewalls stand along the way. An arrow points from the one that opens the
connection to the one that answers.

```mermaid
%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, "flowchart": {"rankSpacing": 40, "wrappingWidth": 300, "minNodeWidth": 40, "padding": 8}}}%%
flowchart TB
  UTIL(["the utility"])
  HMI["<b>HMI kiosk</b>"]
  FUXA["<b>SCADA host</b><br/>FUXA"]
  BAS["<b>building's<br/>FUXA</b>"]
  RTU["<b>utility's RTU</b>"]
  PLC["<b>PLCs</b><br/>OpenPLC"]
  HIST["<b>historian</b><br/>InfluxDB, Grafana"]
  FIELD["<b>field devices</b><br/>remote I/O, chiller,<br/>power devices"]
  CTL["<b>building's<br/>controllers</b>"]
  SIM(["<b>the simulation</b><br/>HELICS, on MGMT"])
  HMI -->|"1881/tcp"| FUXA
  HMI -->|"3000/tcp"| HIST
  HMI -->|"1881/tcp"| BAS
  UTIL -.->|"DNP3"| RTU
  FUXA -->|"OPC UA, S7,<br/>Modbus"| PLC
  FUXA -->|"8086/tcp"| HIST
  FUXA -->|"BACnet"| CTL
  BAS -->|"8086/tcp"| HIST
  BAS -->|"BACnet"| CTL
  RTU -->|"Modbus"| FIELD
  PLC -->|"Modbus"| FIELD
  FIELD --- SIM
  CTL --- SIM
  classDef planned stroke-dasharray: 5 4
  class UTIL planned
```

Follow the values from the bottom of the picture:

1. A field device takes its values from the simulation and serves them over Modbus. Its PLC polls
   it, on a field network that the two share.
2. The SCADA host polls the PLCs: the brewhouse over OPC UA, packaging over S7, and the rest over
   Modbus. It also reads the building's CO₂ detection, over BACnet.
3. It writes the values to the site's historian. The operator's kiosk is a browser: it shows the
   SCADA host's pages, and it can open the historian's Grafana.
4. A command goes the other way, from the kiosk to the SCADA host, the PLC, and the field device.

The building is a second, smaller system beside it, with BACnet and a FUXA of its own.
**At `fc` the two are one:** the pub's SCADA host runs the building too. It has no S7, because there's
no packaging. The utility's RTU is only at `fr` and `ep`, and the utility at the other end is
planned.

[Control system](../range/control.md) has each part, [Protocols](../reference/protocols/index.md)
has who speaks what, and [the conduit matrix](../range/network.md#the-conduit-matrix) has the rules
between the zones.

## How the SOC sees four plants

The SOC is at `fr`, and as the files stand, `fr` is all that it sees. Each of the other three sites
has a sensor that's meant to report to it through the VPN. The firewall rules for that are in the
files. The mirrors that would feed the sensors are planned, and no log from another site reaches
`fr-wazuh` yet.

Here too, solid is in the files and dashed is planned.

```mermaid
%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, "flowchart": {"rankSpacing": 40, "wrappingWidth": 300, "minNodeWidth": 40, "padding": 8}}}%%
flowchart TB
  subgraph SITE["each of ep, cs, and fc"]
    NETS["the site's networks"]
    AG["Wazuh agents"]
    LOGS["syslog"]
    SEN["<b>sensor</b><br/>Zeek, Suricata, Arkime capture,<br/>and the pcap files"]
    NETS -.->|"mirror"| SEN
  end
  subgraph HQ["fr"]
    MAL["<b>fr-malcolm</b><br/>Logstash, OpenSearch,<br/>dashboards, Arkime"]
    WAZ["<b>fr-wazuh</b>"]
    NETF["11 networks of fr"]
    LOGF["Wazuh agents,<br/>syslog of fr"]
    NETF -->|"mirror"| MAL
    LOGF --> WAZ
  end
  SEN ==>|"5044/tcp logs<br/>9200/tcp sessions"| MAL
  MAL ==>|"8005/tcp<br/>packets"| SEN
  AG -.->|"1514/tcp,<br/>1515/tcp"| WAZ
  LOGS -.->|"514/udp"| WAZ
  classDef planned stroke-dasharray: 5 4
  class AG planned
```

`fr` watches itself the way [the single brewery](../range/monitoring.md) does. The mirror copies
11 of its networks to `fr-malcolm`: all but the office, the SOC itself, and the links to the ISPs.
Logs go to `fr-wazuh`.

Each other site has [a sensor](sites.md#the-sensor), the capture half of Malcolm. At `ep` it has
a network to itself behind both firewalls. At `cs` and `fc` it's on PLANT, next to the PLCs. What it
records goes to `fr-malcolm` through the VPN, on three conduits:

- On 5044/tcp, a sensor sends its Zeek and Suricata logs to Logstash on `fr-malcolm`. A client
  certificate protects it, the same one for all three sensors.
- On 9200/tcp, a sensor sends its Arkime sessions to OpenSearch on `fr-malcolm`. The password of
  the account `sensor` protects it, and all three sensors share that account. The sensor doesn't
  check the certificate of `fr-malcolm`.
- On 8005/tcp, `fr-malcolm` asks a sensor for the packets of a session that an analyst opens. The
  pcap files stay at the site. A secret that Malcolm and the sensors share protects it, and a
  host firewall on the sensor lets only `fr-malcolm` in.

The rules for them are in the files. The rest of the picture isn't finished:

- **The mirrors that feed the sensors are planned.** Only `fr` has the `mirror` app today.
- A sensor in a site alone is idle, and `fr-malcolm` in a site alone opens neither 5044/tcp nor
  9200/tcp. Both wait for credentials that need the two in one experiment
  ([The sensor](sites.md#the-sensor)).
- Wazuh knows only `fr`. The firewalls of the other sites name `fr-wazuh` as their syslog server,
  but no rule lets a log cross, and no host there has the settings of an agent. So a blocked
  attempt at `ep`, `cs`, or `fc` raises no alert at the SOC until that's built.

## Between the sites

**Nothing crosses from one site to another unless a rule names both ends.** A packet meets the rules
twice: where it leaves, and again where it enters. An edge sends what comes out of its tunnels to a ruleset of its
own, `FROM-VPN`, which drops by default. At the head office,
[a filter on the source](wan.md#what-the-edges-filter) comes before that, so a site can't send in
another site's name.

The rules cover only what a router forwards. So whoever owns a site's edge can still reach the
router at the other end of the tunnel ([From being the hub](front-range.md#from-being-the-hub)).

The three conduits of the sensors are all there is, and they take 30 rules:

| Site | Rules | Where |
|---|---:|---|
| `fr` | 18 | 9 on `fr-fw-edge` and 9 on `fr-fw-ot`, 3 for each sensor on each |
| `ep` | 6 | 3 on `ep-fw-ot` and 3 on `ep-fw-edge` |
| `cs` | 3 | `cs-fw-edge` |
| `fc` | 3 | `fc-fw-edge` |

So a log from `ep-sensor` needs a rule on four firewalls: `ep-fw-ot`, `ep-fw-edge`, `fr-fw-edge` as it
leaves the tunnel, and `fr-fw-ot` on its way into the SOC. The head office drops everything that one
of the other three sites sends to another of them, because no conduit has such a path.

This is every flow that's meant to cross. The planned ones are dashed, and so is an end that doesn't
exist yet:

```mermaid
%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, "flowchart": {"rankSpacing": 40, "wrappingWidth": 300, "minNodeWidth": 40, "padding": 8}}}%%
flowchart LR
  subgraph SITE["ep, cs, or fc"]
    SEN["sensor"]
    LOGS["syslog"]
    AG["Wazuh agents"]
    TIME["time, names"]
    HIS["historian"]
    ENG["ep: jump host<br/>cs: EWS"]
    PLC["fc: PLCs"]
  end
  subgraph HQ["fr"]
    MAL["<b>SOC</b><br/>fr-malcolm"]
    WAZ["<b>SOC</b><br/>fr-wazuh"]
    SVC["<b>OPS</b><br/>fr-ot-svc"]
    CH["<b>DMZ</b><br/>company historian"]
    EJ["<b>DMZ</b><br/>engineers' jump host"]
    EWS["<b>OPS</b><br/>fr-ews"]
  end
  SEN ==>|"5044/tcp,<br/>9200/tcp"| MAL
  MAL ==>|"8005/tcp"| SEN
  LOGS -.->|"514/udp"| WAZ
  AG -.->|"1514/tcp,<br/>1515/tcp"| WAZ
  TIME -.->|"123/udp,<br/>53/udp"| SVC
  HIS -.->|"8086/tcp"| CH
  EJ -.->|"443/tcp,<br/>3389/tcp"| ENG
  EWS -.->|"8443/tcp"| PLC
  classDef planned stroke-dasharray: 5 4
  class AG,CH,EJ planned
```

The sensors' three flows have their rules. None of the planned flows has one yet, apart from the
last hop at `ep`, from its jump host to its EWS:

| Planned flow | From | To | Port |
|---|---|---|---|
| Process data | The historian of each site | The company's historian, in the DMZ of `fr` | 8086/tcp |
| Logs | The Wazuh agents of each site, and the syslog of its firewalls and of `ep-ot-svc` and `cs-ot-svc` | `fr-wazuh` | 1514/tcp, 1515/tcp, 514/udp |
| Time and names | `ep-ot-svc` and `cs-ot-svc`. At the pub, `fc-scada-fuxa` for the time and `fc-fw-edge` for the names | `fr-ot-svc` | 123/udp, 53/udp |
| Engineering at `ep` | The engineers' jump host, in the DMZ of `fr` | `ep-dmz-jump`, and from there `ep-ews` | 443/tcp, then 3389/tcp |
| Engineering at `cs` | The same jump host | `cs-ews` | 3389/tcp |
| Engineering at `fc` | `fr-ews` | The three PLCs of the pub | 8443/tcp, by a rule that `fc-fw-edge` keeps closed outside a maintenance window |

The last row is the only planned path from outside a site straight to a PLC, because the pub has no
engineer and no EWS. The process data ends in the DMZ, so it never reaches the operations network of
`fr`. [The plan](PLANS.md#46-what-the-head-office-does) has the reasons.

The paths to the outside have no rules either: the office PCs to the internet, the vendor to `fr`, and
the utility to `fr` and `ep`.

## The simulation behind it

A site's plant is made up by [a simulation](../range/simulation.md), and each site has one of its own:
a HELICS broker that the `cherrymountain` app starts on the site's `sim-ctl`, a federate for each part
of the plant that the site has, and a MGMT network that the other sites don't share.

- The four plants aren't coupled. An event that you send to one site changes nothing at another,
  and a site's simulation can restart by itself.
- **MGMT and MIRROR aren't part of the company, and they're out of bounds in an exercise.** No firewall
  has a leg on either. On MGMT are the simulation and the back side of the field devices and of
  the building's controllers. MIRROR carries the copied packets.
- All the mirrors of the fleet would share one VLAN, and that VLAN would join the sites underneath
  the VPN, where no firewall has a leg. So a sensor is set up to take only GRE on its mirror
  interface, and to forward nothing from it.

## What's built, and what's planned

Solid means that the files have it, and not that it ran. What ran, and where, is in
[What isn't proven on VMs](wan.md#what-isnt-proven-on-vms) for the WAN and in
[What hasn't run](sites.md#what-hasnt-run) for the sites. The dashed parts of this page are:

- the vendor's and the utility's ends, on the internet
- the company's historian and the engineers' jump host, in the DMZ of `fr`
- the mirrors that feed the three sensors, and the Wazuh agents of their sites
- process data, logs, time, names, and engineering across the VPN

[What exists, and what doesn't](index.md#what-exists-and-what-doesnt) has the table for the whole
fleet, and [the stages](PLANS.md#8-stages) have the order in which the rest is to come.

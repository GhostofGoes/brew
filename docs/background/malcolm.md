---
description: What Malcolm is and what's inside it, what the range feeds it, where to look for an OT event, and what it can't see from where it sits.
tags:
  - role:blue-team
  - role:range-builder
  - component:malcolm
  - component:zeek
  - component:suricata
  - zone:soc
---

# Malcolm

[Malcolm](https://malcolm.fyi/docs/) is CISA's open-source network traffic analysis suite. It
isn't one tool. It's a bundle of good ones behind a single login:

| Inside Malcolm | What it does |
|---|---|
| **Zeek**, with CISA's [ICSNPP](https://github.com/cisagov/ICSNPP) parsers | Turns packets into protocol logs: who read which Modbus register, who wrote which BACnet object |
| **Suricata** | Signature alerts |
| **Arkime** | Full packet capture, indexed by session, so you can pull the pcap of a flow |
| **OpenSearch and Dashboards** | Stores and searches all of it. Malcolm ships dashboards per protocol |
| **NetBox** | An asset inventory |

If you've used Security Onion, it's the same idea. (Security Onion's license is why the range
doesn't use it.)

## What it does here

`malcolm` is one VM on the SOC VLAN, `full` only. A phenix `mirror` app copies the traffic of
eleven VLANs to it: OPS, HMI, CTRL, every FIELD VLAN, DERLINK, BAS, and the DMZ.

The range adds its own detections on top of Malcolm's: a Zeek script
(`cherrymountain.zeek`) with notices for things like a write to a life-safety coil, and a set
of Suricata rules. [Detections](../reference/detections.md) lists them.

## Where to look

| You want | Look in |
|---|---|
| "Who wrote to that PLC?" | `/dashboards/`, the dashboard of the protocol: Modbus, BACnet, DNP3, OPC UA |
| The range's own findings | `/dashboards/`, the Zeek notices and the Suricata alerts |
| The packets of one conversation | `/arkime/`, Sessions |

[Tour: the SOC](../tour/soc.md) walks through it.

## What it can't see

- **Anything a firewall dropped.** A blocked attempt never reaches a mirrored host. Look in
  [Wazuh](wazuh.md) for those.
- **The SOC VLAN, the MGMT network, and the internet side.**
- **Inside TLS.** A PLC program upload is an HTTPS session on 8443. Malcolm sees who, when,
  and how big, and not what.

And two things that'll confuse you once:

- **Mirrored frames carry a VLAN tag.** A capture filter such as `tcp port 502` doesn't match
  without `vlan and` in front.
- **Malcolm takes 10 to 15 minutes to start**, every start.

## Learn more

- [Monitoring](../range/monitoring.md) for how the mirror works and what the range changes
- [Malcolm documentation](https://malcolm.fyi/docs/), and its
  [protocol list](https://malcolm.fyi/docs/protocols.html)

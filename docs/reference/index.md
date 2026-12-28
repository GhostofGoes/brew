---
description: Lookup tables for the range - nodes, networks, images, tags, alarms, registers, detections, passwords, protocols, and the Python API.
tags:
  - role:range-builder
  - role:blue-team
  - role:red-team
---

# Reference

This section is for looking things up, not for reading top to bottom.

**Most of these tables are generated when the site builds**, from the same files the range
boots from: the topology, the plant model, and the rule files. So they can't drift, and if one
is wrong, the range is wrong too.

| Page | What you look up there |
|---|---|
| [Nodes](nodes/index.md) | Every VM: zone, image, size, addresses. Each has its own page |
| [Networks](networks.md) | Every VLAN and subnet, with diagrams |
| [Protocols](protocols/index.md) | Who speaks Modbus, DNP3, BACnet, S7, and OPC UA to whom, and how to read a value |
| [Images](images.md) | Every VM image and what's in it |
| [Passwords](passwords.md) | Every account, and where its password is |
| [Tags](tags.md) | Every tag of the plant |
| [Alarms](alarms.md) | Every alarm, with its cause and the operator's action |
| [Registers](registers.md) | Every Modbus address, PLC by PLC |
| [Detections](detections.md) | Every Suricata rule, Zeek notice, and Wazuh rule the range adds |
| [The cherrymountain app](app.md) | The range's phenix app: stages and settings |
| [SCORCH components](scorch-components.md) | `plantevent` |
| [FUXA projects](fuxa-projects.md) | The screens, the graphics, and the batch engine |
| [Models](models.md) | The equations of the simulation |
| [Python API](api/index.md) | The simulation, the apps, and plantgen |
| [Screenshots](screenshots.md) | Every picture, and what's staged in it |
| [Cheat sheet](cheat-sheet.md) | One printable page of addresses, ports, and commands |
| [Glossary](glossary.md) | Every abbreviation |
| [Sources](sources.md) | The data, papers, and standards behind the design |

These describe the single site. The nodes and networks of [the fleet](../multisite/index.md) are
on its own pages: [Front Range](../multisite/front-range.md#the-nodes),
[Eastern Plains](../multisite/eastern-plains.md#the-nodes),
[Colorado Springs](../multisite/colorado-springs.md#the-nodes),
[Fort Collins](../multisite/fort-collins.md#the-nodes), and [the WAN](../multisite/wan.md).

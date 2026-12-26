---
description: What Kali Purple is, the two Sandia OT tools that come on the range's soc-purple node, and the honest limit - from the SOC it can't reach a single device.
tags:
  - role:blue-team
  - component:kali-purple
  - zone:soc
---

# Kali Purple

Kali Purple is the defensive edition of Kali Linux: the same distribution, with a toolset for
people who watch networks instead of breaking into them.

## What it does here

`soc-purple` is the second analyst desktop in the SOC, `full` only. It boots the `kali-purple`
image from
[sceptre-phenix-images](https://github.com/sandialabs/sceptre-phenix-images), which adds
Suricata, Wireshark, tcpdump, and two Sandia tools:

- **[PEAT](https://github.com/sandialabs/PEAT)** pulls configuration and logic from OT devices
  and parses what it pulled.
- **[parseus](https://github.com/sandialabs/parseus)** is a web application for Modbus
  register and function-code analytics. It's served on `https://127.0.0.1/`, to the desktop's
  own browser only.

## The honest limit

**It has the reach of the SOC and no more.** The OT firewall gives the SOC no way into OPS,
CTRL, or the field. So PEAT and parseus have no device to poll here. An analyst works on what
Malcolm holds (a pcap exported from Arkime, Zeek's Modbus logs) and on files.

That's a decision somebody has to make on a real site too. Letting a SOC workstation read the
PLCs is a new conduit into Level 1, on a protocol whose reads and writes a firewall can't tell
apart.

## Things to know

- **It's the one image you build yourself**
  ([Images](../get-started/images.md#kali-purple-full-only)).
- **It's the heaviest desktop**, and the first node to leave out on a small host.
- **parseus installs again at every start**, from a bundle baked into the image.
- **It brings the one license exception.** parseus runs Elastic's own containers
  ([Licensing](../range/licensing.md)).
- It doesn't receive the mirror, and it runs no Wazuh agent.

## Learn more

- [Monitoring](../range/monitoring.md#soc-purple)

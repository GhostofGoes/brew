---
description: What WireGuard and Apache Guacamole are, how the range chains them into the vendor's path to the engineering workstation, and what each one records.
tags:
  - role:red-team
  - role:blue-team
  - role:range-builder
  - component:wireguard
  - component:guacamole
  - zone:dmz
  - zone:vendor
  - protocol:wireguard
  - protocol:rdp
---

# Guacamole and WireGuard

These two are the vendor's way in. Together they make the classic OT attack path: a vendor
credential, a jump host, an engineering workstation.

## WireGuard

[WireGuard](https://www.wireguard.com/) is a VPN with almost no configuration: each side has a
key pair and a list of addresses it accepts from the other.

In the range, the integrator's laptop (`vendor-ws`) has a tunnel to `dmz-vpn`. The tunnel
reaches exactly one address, the jump host. It's the only thing the plant exposes to the
internet (UDP 51820).

**WireGuard itself logs almost nothing.** It has no sessions and no sign-ins, just peers that
have or haven't shaken hands lately. So the range adds a small service on `dmz-vpn` that turns
handshakes into log events for Wazuh.

## Guacamole

[Apache Guacamole](https://guacamole.apache.org/) is a remote desktop gateway in a browser.
You sign in to a web page, pick a connection, and get an RDP, VNC, or SSH session inside the
tab. Nothing but HTTPS leaves your machine.

In the range, `dmz-jump` runs it. A technician signs in with a named account and a TOTP code,
and gets two connections of their own: RDP and SSH to the engineering workstation.

**Guacamole records every session**, as a file you can play back. Wazuh watches those files
for tampering.

## The chain

```mermaid
flowchart LR
  V[vendor-ws] -- WireGuard --> W[dmz-vpn] --> G[dmz-jump<br/>Guacamole + TOTP] -- RDP --> E[ews] -- "REST, Modbus,<br/>OPC UA, S7" --> P[PLCs]
```

Every arrow is a control, and a place to watch:

| Step | Control | Evidence |
|---|---|---|
| Tunnel | Per-experiment keys, and one allowed address | Peer events in Wazuh, with approved-window rules |
| Web sign-in | A named account, and TOTP | Guacamole's log in Wazuh |
| Desktop | Only `dmz-jump` may open a session to the EWS | The session recording, and the EWS's own `auth.log` |
| PLC | Only the EWS and `scada-fuxa` may reach the PLCs | Zeek ties a PLC change to the vendor session it happened in |

**TOTP isn't phishing-resistant.** A real site would use FIDO2. It's an
[accepted risk](../range/vendor-access.md#accepted-risks) here.

## Learn more

- [Tour: vendor remote access](../tour/vendor.md) to walk it
- [Vendor remote access](../range/vendor-access.md) for the design
- [Exercise: vendor maintenance](../exercises/vendor-maintenance.md)

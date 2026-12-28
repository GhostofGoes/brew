---
description: How the integrator reaches the plant through WireGuard, Guacamole with TOTP, and the engineering workstation, and each control on that path.
tags:
  - role:red-team
  - role:blue-team
  - role:range-builder
  - component:wireguard
  - component:guacamole
  - component:wazuh
  - zone:vendor
  - zone:dmz
  - zone:ops
  - protocol:wireguard
  - protocol:rdp
  - protocol:ssh
---

# Vendor remote access

Vendor credential, jump host, engineering workstation, PLC. It's the classic OT attack path,
and this range builds it the way a careful plant would, so that both teams have something real
to work with. `full` only: the sites of [the fleet](../multisite/index.md) don't have the
vendor's tunnel yet.

```mermaid
%%{init: {"sequence": {"width": 120, "actorMargin": 25, "boxMargin": 6}}}%%
sequenceDiagram
  participant V as vendor-ws<br/>(Ridgeline)
  participant E as fw-edge
  participant W as dmz-vpn<br/>(WireGuard)
  participant G as dmz-jump<br/>(Guacamole)
  participant O as fw-ot
  participant S as ews
  participant P as PLCs
  V->>E: UDP 51820 to<br/>203.0.113.2
  E->>W: DNAT to<br/>10.10.20.10
  W-->>V: tunnel up<br/>(AllowedIPs = dmz-jump only)
  V->>G: HTTPS login + TOTP<br/>(session recorded)
  G->>O: RDP 3389<br/>to ews
  O->>S: allowed<br/>(dmz-jump -> ews only)
  S->>P: OpenPLC REST 8443 /<br/>SCADA protocols
```

**The last leg is encrypted.** The EWS talks to a PLC's OpenPLC API over TLS on 8443, so a
program change is detected from session metadata and from the logs of the EWS, never from the
contents of a request ([Monitoring](monitoring.md)).

To walk the path yourself, see [Vendor remote access](../tour/vendor.md) in the tour.

## The controls

### The tunnel

- `plantgen` writes the tunnel addresses (10.99.0.0/24: `dmz-vpn` is .1, `vendor-ws` is .2) and
  placeholder key pairs into the scenario. The placeholder keys come from a fixed seed, and
  they're public in this repository.
- **A running range never uses the committed keys.** When phenix configures the experiment,
  the `cherrymountain` app replaces them with keys of its own for that experiment
  (`wireguardKeys: generate`, the default) and keeps them in the experiment directory.
- The phenix `wireguard` app only renders `/etc/wireguard/wg0.conf` from that metadata. With
  `boot: true` it enables `wg-quick@wg0`.
- On `vendor-ws`, the AllowedIPs of the gateway peer send only `dmz-jump` (`10.10.20.11/32`)
  into the tunnel. On `dmz-vpn`, the AllowedIPs of the vendor peer accept only its tunnel
  address (`10.99.0.2/32`).

### The forward policy on dmz-vpn

AllowedIPs on the vendor's laptop don't limit where a packet goes after `dmz-vpn` unwraps it,
and `dmz-vpn` forwards without NAT. A technician (or whoever has the laptop) could rewrite the
config and reach the whole DMZ.

So `dmz-vpn` has an nftables ruleset (`topology/phenix-injects/wireguard/nftables-wireguard.nft`,
table `inet cm_wireguard`) that `70-wireguard.sh` loads before the tunnel comes up. Its
`forward` chain drops by default and allows only:

- established and related replies, and
- the vendor tunnel address (`10.99.0.2`, arriving on `wg0`) to `dmz-jump` (`10.10.20.11`) on
  TCP 443.

Every other forwarded packet is logged with the prefix `[cm-wg-drop]` (limited to 5 a second
with a burst of 10) and dropped. The Wazuh agent on `dmz-vpn` reads the line from
`/var/log/kern.log`. Rule 100105 (level 12) says the vendor peer tried to reach something other
than `dmz-jump` on TCP 443, and ten such packets in a minute also raise the scan alert, rule
100106.

**The gateway fails closed.** `dmz-vpn` turns IP forwarding on only after the forward policy
has loaded, on every boot. A policy that doesn't load leaves a tunnel that reaches nothing.

The `input` and `output` hooks stay open, because the host answers the handshake on UDP 51820
and talks to `ot-svc` and Wazuh.

### Peer events and routing

- `cm_wg_watch.py` on `dmz-vpn` polls `wg show wg0 dump` and appends `peer_up`, `peer_down`,
  and `peer_roam` lines to `/var/log/cm-wireguard/events.log`, which the Wazuh agent reads
  (rules 100201 to 100205). `cm_wg_watch.py --once` prints the state of each peer for
  debugging.
- `dmz-vpn` forwards unwrapped traffic onto the DMZ with the tunnel source address, and
  `dmz-jump` routes 10.99.0.0/24 back through `dmz-vpn`. No NAT, so Guacamole and Wazuh see
  the real tunnel address of the vendor.

### The session

- Guacamole uses its TOTP extension, so the DMZ hosts need time from `ot-svc`.
- **Every session is recorded** to disk on `dmz-jump`. The recordings are evidence for the
  blue team.
- Guacamole's own ban for failed logins is off (`BAN_ENABLED: 'false'`). Guacamole 1.6.0 bans
  an address for 5 minutes after 5 failed logins, and every vendor connection comes from the
  one tunnel address (10.99.0.2). One person guessing would lock out every technician and the
  scripted session. Wazuh rule 100304 reports the failures instead.

### Named accounts

There's no shared vendor login (IEC 62443-2-4 asks for named accounts, and so does common
sense). The `cherrymountain` app renders a roster (`vendorTechnicians`, by default `akim` and
`jdiaz`) into `ridgeline.env` for each experiment:

- Each technician is `ridgeline-<name>` in Guacamole, with their own password and TOTP key,
  and on the EWS, with their own password.
- `cm_vendor_sql.py` gives each one private copies of the `ews-rdp` and `ews-ssh` connections
  (`ews-rdp-ridgeline-akim`, with recording) that hold that technician's EWS login.
- `70-ews-vendor.sh` creates the EWS accounts and locks the shared `ridgeline` one.

So every Guacamole login, recording, EWS session, and `cm-plc-tool` event names a person.
Wazuh rules 100400 to 100402 key on the `ridgeline-` prefix, and 100403 alerts on a login as
the shared account.

**A `cm-plc-tool` event is a record of honest use, not proof.** The tool takes the name from
the account of its process, but every local user of the EWS can write such a line to syslog.

### Host access on the path

`ews`, `dmz-jump`, and `dmz-vpn` refuse root and empty-password SSH logins, and the xrdp of
`ews` refuses root. The only way in from the tunnel is the vendor account through Guacamole.

Every other image of the range refuses them too, and here's why: `fw-ot` filters between the
zones and not inside one. A technician on `ews` shares a VLAN with `scada-fuxa`, `historian`,
and `ot-svc`. With the phenix default, `ssh root@10.20.30.10` would have handed that technician
the SCADA server, its secrets, and an address from which a write to a life-safety coil raises
no alert.

On `ews` the password of root is locked. The technicians have ordinary accounts there, and
with the phenix default (an empty root password that PAM accepts) any of them would become
root with `su` or a polkit prompt.

### The choke point

The only conduit from the DMZ into Level 3 for vendor sessions is `dmz-jump` to `ews`. Logging
conduits to the SOC are separate. So the EWS is the single choke point into Level 1, which is
also what makes it the best seat in the house for an attacker.

## Accepted risks

These are on purpose. A real site should do better.

- **TOTP isn't phishing-resistant.** A real-time phishing proxy that relays the password and
  the six digits gets a session, and CISA's OT guidance asks for phishing-resistant MFA on
  remote access. A real site would use FIDO2/WebAuthn or PIV/CAC certificates through an
  identity provider in front of Guacamole, and keep TOTP only for break-glass. The range keeps
  TOTP because a scripted session can compute it, nobody needs authenticator hardware, and a
  stolen-seed or relay attack is a scenario the SOC can train on.
- **Every image keeps the phenix root console** (VNC and cc), which the white cell needs. It's
  reachable only from the phenix host, never over the range network.
- **No per-session approval.** A record of who approved a session, for what window and
  purpose, and time-boxed enablement of the vendor's WireGuard peer aren't implemented, by
  decision. The approved-window rules in Wazuh go by time of day.

## Secrets and where they come from

Every credential is for the range only. Even so, the design keeps committed values out of
running experiments where it can.

| Secret | Where it comes from | Exposure |
|---|---|---|
| OpenPLC, FUXA (admin, operator, and the JWT `secretCode`), InfluxDB, Grafana, Guacamole admin, Wazuh enrollment, and the web passwords of Malcolm (`malcolm`) and the Wazuh dashboard (`admin`) | The `cherrymountain` app generates them for each experiment (`secrets.json`, 0600), and rendered files replace the static injects. The Malcolm and Wazuh passwords reach their VMs in root-only files that only the provisioning units read | None committed for `full` and `lite`. The static `fuxa.env`, `openplc.env`, and `mysettings.json` of `ci` hold fixed values, used only when the `ci` topology runs without the app (the Docker integration test) |
| Vendor persona (for each technician: Guacamole password, TOTP key, EWS password) | Generated for each experiment (the first technician's in `secrets.json`, the others' in `vendor.json`, 0600) and rendered as `ridgeline.env` for `dmz-jump`, `ews`, and `vendor-ws` | The committed `topology/phenix-injects/guacamole/ridgeline.env` is a fallback for runs without the app |
| WireGuard private keys | Generated for each experiment, at configure and again at a start that finds no `wireguard.json` | The fixed-seed keys of the scenario are public in the repository, and are replaced unless `wireguardKeys: scenario` |
| FUXA seed password `123456` | FUXA's own default | Changed by the provisioning script on first boot |
| SSH host keys and the machine id | Made once, when an image is built | The images are public, so the private host keys are too, and every VM of one image has the same keys and machine id. Accepted for the range: no client that it configures checks a host key, and no service in it goes by the machine id |
| OpenSearch (ground truth), the event API, HELICS | No authentication | MGMT only, reached from the host through cc tunnels. Out of bounds for exercises |

The Wazuh dashboard password is generated inside what `wazuh-passwords-tool.sh` accepts: 8 to
64 characters of letters, digits, and `.+-`, with one of each class.
[Passwords](../reference/passwords.md) says where to read each one.

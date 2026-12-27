---
description: What VyOS is, the four routers and firewalls it plays in the range, what phenix configures and what a post-boot script has to add, and how to get on one.
tags:
  - role:range-builder
  - role:blue-team
  - component:vyos
  - zone:dmz
  - zone:wan
  - protocol:ipsec
  - protocol:syslog
---

# VyOS

[VyOS](https://docs.vyos.io/) is an open-source network operating system: a Linux router with
one configuration tree and a commit model, in the style of Junos. phenix has a `vrouter` app
that renders its configuration from the topology.

## What it does here

Four nodes are VyOS:

| Node | Role |
|---|---|
| `fw-edge` | The edge firewall: internet, CORP, and the DMZ. It does the NAT and ends the IPsec tunnel to the utility |
| `fw-ot` | The OT firewall. **Every conduit between zones inside the plant goes through it** |
| `isp-rtr` | The stand-in ISP |
| `util-rtr` | The utility's router, at the other end of the IPsec tunnel |

The rulesets are default-deny, stateful, and logged. They implement the
[conduit matrix](../range/network.md#the-conduit-matrix), and a static checker (`netcheck`)
compares the two in CI.

## What phenix can't configure

The `vrouter` app's templates can't turn on logging, set a syslog target, or match an IPsec
policy. So a script, `cm-vyos-config.sh`, does those three after boot: it turns on
`default-log` for every ruleset of the two firewalls, sends their logs to Wazuh, and requires
IPsec on the utility's DNP3 rule of `fw-edge`.

Each router takes the time from its own server in the `ntp` app: `fw-ot` from `ot-svc`, and
the other three from `inet-traffic`.

The app also filters only forwarded traffic, so traffic to and from a router itself is
unfiltered.

## Things to know

- **The routers have no management NIC.** Reach one through its VNC console in the phenix UI,
  and [log in as `vyos`](../get-started/connect.md#console-logins).
- **The image is a rolling build**, not a numbered release.
- **The IPsec tunnel uses IKEv2, AES-256, SHA-256, and Diffie-Hellman group 19.** The range's
  phenix sets them when both ends are VyOS routers of the experiment, and the dry run checks
  the rendered configuration of both routers. **No VyOS router has run it yet.** Upstream
  phenix (v2026.12.02 and later) still uses SHA-1 and group 2.
- **WAN impairment** on the utility and ISP legs is netem, set by the same app. It takes whole
  percentages of loss only.

## Learn more

- [Network](../range/network.md)
- [VyOS documentation](https://docs.vyos.io/)

---
description: What Wazuh is, which hosts in the range report to it and which can't, what it sees that Malcolm doesn't, and why the range stays on version 4.14.
tags:
  - role:blue-team
  - role:range-builder
  - component:wazuh
  - zone:soc
  - protocol:syslog
---

# Wazuh

[Wazuh](https://documentation.wazuh.com/) is an open-source SIEM and host monitoring
platform. Agents on hosts send logs and file-integrity events to a manager, the manager
applies rules, and alerts land in an indexer with a dashboard on top.

Where [Malcolm](malcolm.md) watches the wire, Wazuh reads what the hosts say about themselves.

## What it does here

`wazuh` is one VM on the SOC VLAN, `full` only, running the manager, the indexer, and the
dashboard together.

**Eleven hosts run an agent:** `scada-fuxa`, `historian`, `ews`, `ot-svc`, the two HMI
stations, `bas-fuxa`, `dmz-vpn`, `dmz-jump`, `malcolm`, and `soc-analyst`.

**PLCs and field devices run none.** That's realistic: you can't install an agent on a
controller.

The firewalls report by **syslog**, and that's the part people forget. Every packet a VyOS
firewall drops becomes a log line, and Wazuh turns it into an alert.

## What it's for

| You want | Why Wazuh has it |
|---|---|
| A blocked connection attempt | Only the firewall saw it |
| A sign-in, anywhere | `auth.log` from every agent |
| The vendor's session | WireGuard peer events on `dmz-vpn`, Guacamole's log and recordings on `dmz-jump` |
| A PLC program change made with the engineer's tool | The tool logs to syslog on the EWS |
| Something that raised no alert | The manager archives every event, so you can search for it |

The range's own rules are numbered 100100 to 100413.
[Detections](../reference/detections.md) lists them.

## Things to know

- **Expect alerts on a fresh range.** The health checks probe every blocked path on purpose,
  about ten minutes after a start, and each probe is a firewall drop.
- **Expect one vendor-tunnel alert at every start.** The vendor's laptop brings its tunnel up
  at boot.
- **The approved-window rules use the manager's wall clock** (the zone of the plant,
  `America/Denver`, unless you change `CM_WAZUH_TZ`), not the simulated plant clock.
- **A scan floods it.** VyOS logs every dropped packet with no rate limit.

## Why 4.14 and not 5.0

Wazuh 5.0 doesn't load 4.x rules and decoders, its manager no longer receives syslog, and a 4.x
manager can't be upgraded in place. It's a new deployment, not an upgrade. The range stays on
4.14 for now.

## Learn more

- [Monitoring](../range/monitoring.md#wazuh)
- [Wazuh documentation](https://documentation.wazuh.com/)

---
description: Find the range's OT traffic in Malcolm and its alerts in Wazuh, check that capture is live, and meet the two SOC desktops.
tags:
  - role:blue-team
  - component:malcolm
  - component:wazuh
  - component:zeek
  - component:suricata
  - component:kali-purple
  - zone:soc
  - protocol:syslog
---

# The SOC

This page applies to `full` only.

The SOC has two tools and two desktops. Malcolm watches the network through a mirror of every
VLAN. Wazuh collects logs from agents on the hosts and from the firewalls. If either tool is
new to you, read [Malcolm](../background/malcolm.md) or [Wazuh](../background/wazuh.md) first:
ten minutes there will save you an hour here.

## Malcolm

Malcolm is at `https://localhost:18443`, user `malcolm` with `malcolm_password`
([Passwords](../reference/passwords.md)).

- Use `/dashboards/` for the Zeek and Suricata dashboards. Look for Modbus, BACnet, DNP3, and
  OPC UA. Use `/arkime/` for sessions and packets.
- **Mirrored packets keep their VLAN tag, so packet filters need `vlan and ...`.** This one
  bites everybody once.
- To see if capture is live, run `cm-malcolm-health` on the `malcolm` console. It must print
  `HEALTHY` with a packet count, a count of Zeek records, and a count of Arkime sessions.
- Zeek and Suricata show traffic in seconds. Arkime indexes the capture in 2-minute files, so
  a session shows up there a few minutes later.
- `cm-malcolm-selftest` plays a test capture through Zeek and Suricata.

## Wazuh

Wazuh is at `https://localhost:18444`, user `admin` with `wazuh_password`.

- The rules of the range are ids 100100 to 100413. In Threat Hunting, filter on
  `rule.groups: cm_vendor`, `cm_wireguard`, or `cm_firewall`.
- Agents are in the groups `ops`, `hmi`, `bas`, `dmz`, and `soc`.
- On the `wazuh` console, `cm-wazuh-health` examines four things: that the setup finished, the
  services, that Filebeat reaches the indexer, and the agents.
- `cm-wazuh-selftest` feeds sample log lines through the rules.

### Alerts you should expect

**Firewall alerts about ten minutes after a start are normal.** The state of health check
tries every blocked path on purpose, and the firewalls log each try (`cm_firewall`, rules
100100 to 100104). You'll see them again in the vendor-maintenance run. The check raises none
of the range's own alerts in Malcolm.

**A vendor session outside working hours is a level 10 alert** (rules 100204, 100205, 100305,
and 100306). Working hours are 06:00 to 19:00 on weekdays, in the local time of the plant (Denver), and
they follow daylight saving time. They're real time, and not the simulated time of the plant.

- To use another zone, set `CM_WAZUH_TZ` in
  `topology/phenix-injects/wazuh/cm-wazuh.env` (for example `Europe/Berlin`) before you run
  `workflow apply`, which copies the file.
- To use other hours, change the `<time>` and `<weekday>` options in
  `cherrymountain_rules.xml` in the same directory.

[Detections](../reference/detections.md) lists every rule of the range, in Wazuh and in
Malcolm, with the traffic or the log line that fires it.

## The two desktops

- **`soc-analyst`** is the desktop of the analyst. It opens Malcolm and Wazuh in a browser by
  itself when the two are up.
- **`soc-purple`** is a Kali Purple desktop. Open its console in the phenix page. It has
  Wireshark, Suricata, `peat`, and parseus. parseus installs itself during the first minutes
  (`systemctl status parseus-install`, then `https://127.0.0.1/` in its own browser).

`soc-purple` reaches Malcolm (`https://malcolm`) and Wazuh (`https://wazuh`) and nothing in
the plant. So you must bring it data: a pcap from Arkime, or files.

Next: [The white cell](white-cell.md).

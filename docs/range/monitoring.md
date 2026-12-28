---
description: What Malcolm and Wazuh can and can't see in this range, how the packet mirror is set up, the baseline detections, and how long data is kept.
tags:
  - role:blue-team
  - role:red-team
  - role:range-builder
  - component:malcolm
  - component:wazuh
  - component:zeek
  - component:suricata
  - component:kali-purple
  - zone:soc
  - protocol:modbus
  - protocol:dnp3
  - protocol:bacnet
  - protocol:s7
  - protocol:opc-ua
  - protocol:syslog
---

# Monitoring

The blue team gets two tools and two desktops, all on the SOC VLAN, all `full` only.
[Malcolm](../background/malcolm.md) watches packets. [Wazuh](../background/wazuh.md) reads
logs. Neither one sees everything, and knowing which one sees what is half the job.

| | Malcolm | Wazuh |
|---|---|---|
| Sees | Every frame delivered to a host on a mirrored VLAN | Host logs from its agents, and syslog from the firewalls and `ot-svc` |
| Doesn't see | Flows the firewalls drop, traffic the firewalls originate, the SOC VLAN itself | Anything on a PLC or a field device (no agents there, which is realistic) |
| So use it for | Who talked to a PLC, and what they wrote | Blocked attempts, sign-ins, the vendor path |

**A blocked conduit attempt is visible only in Wazuh**, through the VyOS firewall logs.

To use the tools, see [The SOC](../tour/soc.md) in the tour. For the list of rules, see
[Detections](../reference/detections.md).

## Malcolm

Malcolm runs Zeek with CISA's ICSNPP parsers (BACnet, S7comm, DNP3 and Modbus extensions,
EtherNet/IP, OPC UA binary, and more), Suricata, and Arkime for full packet capture, with
OpenSearch Dashboards on top.

### The mirror

The phenix `mirror` app mirrors OPS, HMI, CTRL, all the FIELD VLANs, DERLINK, BAS, and the DMZ
over GRE to the `mirror` NIC of `malcolm`:

```yaml
- name: mirror
  metadata: {version: v1, mirrorNet: 172.30.0.0/16, mirrorVLAN: MIRROR, mirrorBridge: cherrymtn}
  hosts:
    - hostname: malcolm
      metadata:
        interface: mirror
        setupOVS: true
        vlans: [OPS, HMI, CTRL, FIELD-BH, FIELD-CEL, FIELD-PKG, FIELD-UTL, FIELD-PWR, DERLINK, BAS, DMZ]
```

With more than one VLAN listed, the mirror app leaves out router and firewall taps, and OVS
mirrors the frames delivered to the selected VM taps. So **a routed flow is captured once per
direction, at the host that receives it, with no duplicates.**

That has consequences you'll trip over if nobody tells you:

- **Mirrored frames carry an 802.1Q tag.** Zeek and Malcolm handle it. A pcap filter such as
  `icmp` or `tcp port 5201` doesn't match tagged frames without `vlan and`.
- **The two directions of a routed flow carry different tags.** A frame gets the tag of the
  host that receives it, so `scada-fuxa` to a PLC through `fw-ot` has one tag each way.
- **Some flows have one direction only.** `utility-derms` to `rtu-der` is one: its other end is
  on no mirrored VLAN.

### What the range changes in Malcolm

`cm-malcolm-provision` runs Malcolm's own configurator with a settings file for the profile
(`malcolm-config-full.yaml` or `-slim.yaml`), which is the unattended installation that Malcolm
documents. Then it sets the few things the range adds. These are the ones that matter when
you're debugging:

| Setting | Why |
|---|---|
| An OpenFlow flow in the capture VM | The stock in-guest bridge learns the mirrored MACs on the `sniffer` port and then drops frames for them. The `setupOVS` script of the `mirror` app adds the flow `priority=1000,in_port=sniffer,actions=output:phenix` once, at boot, and brings the `phenix` link up. Open vSwitch loses the flow when it restarts, so `cm-malcolm-capture.service` sets the same flow, and sets it again after each restart of Open vSwitch |
| `options:df_default=false` on the host's GRE port | The GRE packets of the mirror carry the don't-fragment bit, so a frame that no longer fits the 1500-byte underlay after 42 bytes of GRE is dropped silently. Raising the MTU to 9000 didn't help. The `mirror` app sets the option in the command that adds the port, on every cluster host, so there's no port without it |
| `vlan.use-for-tracking: false` and `stream.async-oneside: true` for Suricata (`cm-suricata.yaml`) | Suricata keys a flow on its VLAN and wants both directions of a TCP session. With the tags above, every rule with `flow:established` or a Modbus or DNP3 keyword was silent on a routed flow: 19 of 40 rules fired on test traffic |
| `stream.midstream: true` for Suricata | Malcolm needs 10 to 15 minutes to come up, and the pollers keep the TCP sessions they opened before that. Suricata otherwise ignores a session whose handshake it didn't see |
| `ZEEK_EXTRACTOR_MODE` is `interesting` (`full` profile) | File scanning (Strelka, YARA, ClamAV) scans only what Zeek extracts, and the default extracts nothing |
| One Zeek worker (`ZEEK_LB_PROCS_WORKER_DEFAULT=1`) | `cherrymountain.zeek` ties a PLC change to a vendor session on another connection through a global, and two workers share no script state |
| pcap from rotating files, written by tcpdump, closed every 2 minutes | Arkime indexes each closed file. tcpdump keeps the 802.1Q tag, and netsniff-ng writes the frame without it |
| Custom Suricata sids start at 9000101 | Malcolm's default OT rules use 1000001 and up, and Suricata rejects a clashing rule |
| The host settings of Malcolm's installer, in the image (`/etc/sysctl.d/99-cm-malcolm.conf`) | Among them `vm.max_map_count=524288` and `vm.overcommit_memory=1` |

To look at the option, run this in the minimega container of each cluster host:
`ovs-vsctl --columns=name,options find interface type=gre`
([Troubleshooting](../get-started/troubleshooting.md#malcolm-shows-no-traffic)).

### Is the capture live?

`cm-malcolm-health` answers that, on the console of `malcolm` and in the health checks. It
wants every container of the profile running, a capture port that's promiscuous and whose
count of received frames grows, and Zeek records and Arkime sessions from the last 15 minutes.

**It counts only what `malcolm` captured itself.** In [the fleet](../multisite/index.md), the
sensors of the other sites write to the same indexes, and their records would hide a capture
that stopped on `malcolm` itself.

### Known gaps in Malcolm

- **Modbus rules can miss a write on a session Suricata picked up midstream.** When the first
  packet Suricata sees comes from the server, it takes the server for the client. The rules on
  plain TCP name the server's port and test no direction, but the Modbus rules (9000110 and
  9000170 to 9000174) see no write on such a session. It's a matter of chance for each
  session. Zeek reads the session the right way round, and its `Life_Safety_Write` notice
  covers the life-safety coils.
- **The BACnet Suricata rules match at fixed offsets**, so a routed NPDU (DNET present) or a
  segmented request evades them. Zeek's `BACnet_Write_Unexpected` parses the APDU and has no
  such gap, so trust Zeek for BACnet writes.
- **A file closed while Malcolm is still starting may never reach Arkime.**
- **72 hours of pcap doesn't fit** ([Retention](#retention)).

## Wazuh

### Agents

Agents run on an explicit list: the hosts with a conduit to `wazuh` on TCP 1514/1515 through
`fw-ot`, or on its SOC VLAN. They are `scada-fuxa`, `historian`, `ews`, `ot-svc`,
`hmi-brewhouse`, `hmi-packaging`, `bas-fuxa`, `dmz-vpn`, `dmz-jump`, `malcolm`, and
`soc-analyst` (`app.wazuh.agents` in `plant.yaml`). Only these get the enrollment password. A
test keeps the list equal to the conduit matrix.

- `bas-bbmd` has no conduit and runs no agent. Malcolm sees its BBMD traffic, and the `fw-ot`
  logs have its drops.
- PLCs and ot-sim devices have no agents.

### What each agent sends

| Host | Logs |
|---|---|
| Every agent | `/var/log/auth.log`: sshd, PAM, sudo |
| `ews` | Also its syslog, which has the engineer's `cm-plc-tool` events |
| `dmz-vpn` | Also its kernel log and the WireGuard peer events |
| `dmz-jump` | Also its Guacamole log, and file integrity events for the recordings |

- The agent on `dmz-jump` reports a new recording, a deleted one, and a changed owner, group,
  mode, or inode. It doesn't check the size, the time, or the checksums, because guacd writes
  a recording for as long as the session runs. **An overwrite in place isn't reported.**
- Syslog comes from the VyOS firewalls and from the `ot-svc` relay.
- **The manager archives every event it receives** (`logall_json`), and Filebeat ships the
  archives beside the alerts. So an analyst can search what raised no alert.

### Why Wazuh 4.14 and not 5.0

Wazuh 5.0.0 (2026-12-15) doesn't load 4.x XML decoders and rules. Its migration tool can't
convert a frequency rule such as 100104. Its manager no longer receives syslog, which is how
the VyOS firewalls and `ot-svc` report. And a 4.x manager can't be upgraded in place. The range
stays on 4.14 for now, at 4.14.11 (2026-11-25), which has the fixes of the high-severity
advisories of December 2026. The [roadmap](../development/roadmap.md) has what a move needs.

## soc-purple

The second SOC workstation is the `kali-purple` image of `sandialabs/sceptre-phenix-images`
(release v2026.12.03): the Kali Purple desktop with Suricata, Wireshark, and tcpdump, plus two
Sandia tools.

- [PEAT](https://github.com/sandialabs/PEAT) (`/usr/local/bin/peat`) pulls configuration and
  logic from OT devices and parses what it pulled.
- [parseus](https://github.com/sandialabs/parseus) is a web application for Modbus register
  and function-code analytics. The image installs it under Docker at first boot and serves it
  on `https://127.0.0.1/` (its own browser only).

**It has the reach of the SOC and no more.** It's on the SOC VLAN at 10.40.10.13. Malcolm and
Wazuh are neighbors, and `fw-ot` gives the SOC no way into OPS, CTRL, or the field. So PEAT and
parseus have no device to poll here: an analyst works on what Malcolm holds (a pcap exported
from Arkime, Zeek's Modbus logs) and on files.

Letting `soc-purple` read the PLCs would be a new conduit from the SOC into Level 1, on a
protocol whose reads and writes a firewall can't tell apart. I've left that decision to
whoever runs the range.

It doesn't receive the mirror, runs no Wazuh agent, and gets no brand. Every start is a first
boot, so parseus installs again at every start, from the bundle baked into the image.

## Baseline detections

Normal operations should generate known, explainable events. These are the use cases the rules
cover. [Detections](../reference/detections.md) has the rule for each.

**PLC program upload, or start and stop.** The OpenPLC API on 8443 is HTTPS with a self-signed
certificate, so Zeek and Suricata see only TLS sessions. Detection rests on three things:

- The source of the session. Suricata sid 9000150 alerts on a session from any host other
  than the EWS, and 9000151 on a session from the EWS (the baseline). The Zeek notices
  `PLC_REST_Unexpected_Client` and `PLC_REST_From_EWS` say the same.
- The size. Zeek's `PLC_Program_Upload_Suspected` fires when one session sends at least
  50,000 bytes to port 8443 (the cellar program ZIP is about 100 KB).
- The logs of the EWS. `cm_plc_tool.py` writes `cm-plc-tool` events to syslog, and Wazuh rules
  100411 to 100413 alert on them. **An upload made some other way on the EWS (with `curl`,
  say) leaves only the network evidence.**

**A PLC change through the vendor path.** Zeek's `PLC_Change_During_Vendor_Session` marks an
OpenPLC session from the EWS during a `dmz-jump` RDP or SSH session to the EWS, or in the two
hours after one. The change is tied to the vendor session even when it was made with `curl`.

**Writes from the wrong host.**

- Modbus or S7 writes from a host other than `scada-fuxa` or the EWS.
- BACnet `WriteProperty` from outside `bas-fuxa` or the EWS (Suricata sids 9000113 to
  9000116, and Zeek's `BACnet_Write_Unexpected`).
- OPC UA to `plc-brewhouse`: a session from a host other than `scada-fuxa` or the EWS (sid
  9000141), and a WriteRequest from one (sid 9000142).
- DNP3 control operations from anything other than `utility-derms`. From `utility-derms`,
  analog setpoints and DER enables are the baseline.
- **A DNP3 control of a point the utility doesn't have**, the trip of 52-M for example.
  `rtu-der` refuses it, and it alerts as an attempt at priority 2, from any host: Suricata
  9000138 and 9000139 (a CROB on any index but 4 and 5), 9000144 (a setpoint on any index but
  1 and 3), and Zeek's `DNP3_Control_Outside_Map` ([Power](power.md#the-utility-der-link)).

!!! note "Known gaps in the DNP3 detections"

    The Suricata rules test the first point of each object of a request. Zeek's
    `DNP3_Control_Outside_Map` tests every point of a CROB, but the DNP3 parser of Zeek 9.0.2
    doesn't know an analog setpoint in a request, and reads nothing more of that connection.
    **After the first dispatch of a session, Suricata is the only detection there.**

**Life-safety writes.** These are the ones that can hurt somebody
([CO₂ life safety](co2-life-safety.md)):

- A coil write to `rio-utilities` (coil 4 is the bulk CO₂ valve) from anyone but
  `plc-utilities` (9000170).
- A write to any PLC's RIO output image, coil 800 and up, which no supervisory host writes
  (9000171).
- The CO₂ shutoff reset (`plc-utilities` coil 12, 9000172) or a confined-space entry permit
  (`plc-cellar` coils 35 to 40, 9000173), written from anyone but `scada-fuxa`.
- A knockout inlet, the transfer permissive, or a hop valve (`rio-cellar` coils 16 to 24,
  9000174), written from anyone but `plc-cellar`.

Suricata's `modbus: address` counts from 1, so each rule names the coil number plus 1. Zeek's
`Life_Safety_Write` covers the same coils, and the notices `CO2_Supply_Shutoff`,
`CO2_Supply_Shutoff_Reset`, `Vessel_Entry_Violation`, and `Transfer_Not_Permitted` mark the
state changes in FUXA's polls. (`Transfer_Not_Permitted` is `plc-cellar` coil 81: the transfer
pump runs without its permissive, so the relay or its coil was bypassed.)

**BBMD and BDT activity.** The two BBMDs are a lateral path between OPS and BAS. Zeek's
`bacnet.log` records the BVLC function, so these are detectable:

- Write-Broadcast-Distribution-Table, Read-BDT, or Register-Foreign-Device from anything
  other than the two BBMDs. A rewritten BDT can redirect forwarded broadcasts, and a foreign
  device registration receives copies of them.
- Forwarded-NPDU or UDP 47808 between zones outside the BACnet rows of the
  [conduit matrix](network.md#the-conduit-matrix).

**Lateral movement.**

- Telnet to the ot-sim admin shell of `relay-main` from anywhere (sid 9000143). Only FIELD-PWR
  can reach it.
- SSH to any host on a mirrored VLAN but the EWS (sid 9000165), and a login as root over SSH
  on any host with an agent (Wazuh rule 100404). `dmz-jump` to `ews` is the only SSH of the
  range.
- New hosts on field VLANs (`Field_Host_Unknown`).

**The write detections go by the source address.** They don't see what a person on
`scada-fuxa` itself writes. The two SSH detections show the way there.

**The vendor path.** A WireGuard or Guacamole session outside the approved window, 06:00 to
19:00 on weekdays in the local time of the manager (the zone of the plant, `America/Denver`,
unless you change `CM_WAZUH_TZ`).

**Plant events.** ATS transfers and load shed.

**The health check doesn't trip the alarms.** The probes of the state of health check open the
same ports (RDP and SSH on the EWS, 8443 on every PLC, 443 on `dmz-jump`) and close them
without a byte. The session detections need data from the client, so a health check raises
none of them. It does raise firewall drops in Wazuh, on purpose.

## Retention

The range is an exercise platform. An experiment runs a week at most, and what must outlive it
is exported at a stop or by SCORCH. So the range has its own targets, sized to its disks. The
last column is what a real site would need, with OMB M-21-31 as the model.

| Store | Range target | Mechanism | Disk and fit | A real site |
|---|---|---|---|---|
| Wazuh alerts (`wazuh-alerts-*`) | 30 days | ISM policy `cm-retention-alerts` (`CM_WAZUH_ALERTS_DAYS`) | 32 GB indexer disk. Alerts are a small share, except in a flood of firewall drops | 12 months hot, 18 cold |
| Wazuh archives (`wazuh-archives-*`) | 7 days | ISM policy `cm-retention-archives` (`CM_WAZUH_ARCHIVES_DAYS`) | The bulk of the disk. Each logged drop is stored five times on its first day, about 5.5 KB, so a port scan of ten hosts through `fw-ot` is several GB | As above |
| Malcolm OpenSearch (Zeek logs, Suricata alerts, Arkime sessions) | 7 days | `OPENSEARCH_INDEX_SIZE_PRUNE_LIMIT=24G`: the oldest indexes go first | 64 GB disk, shared with the pcap | 12 + 18 months, on its own storage tier |
| Arkime full pcap | As much as fits, about a day | `MANAGE_PCAP_FILES=true`, `ARKIME_FREESPACEG=10%` | **Shortfall:** 72 h of the mirror (an estimated 30 to 100 GB) doesn't fit beside the indexes. The `pcap` captures of SCORCH are the archive for a run | 72 hours, sized from measured throughput |
| Historian (`scada`, `bas`, `oee`) | 30 days | Bucket retention (`historian.retentionHours`) | 12 GB | Per site policy |
| Historian `records` | 3 years | Bucket retention, daily copy task | Negligible | 3 years (27 CFR 25.300) |
| Ground truth (OpenSearch on `sim-ctl`) | The experiment | None | 16 GB, not measured over a full week | Not applicable |

`CM_WAZUH_RETENTION_DAYS`, if set, applies one value to both Wazuh policies.

**These volumes are estimates.** Nothing has run on a VM, and I haven't verified what Malcolm's
pruning settings do on 26.12.1 ([Risks](risks.md)).

## What isn't here, and why

Security Onion 2.4 (Elastic License 2.0) and EMQX 5.9+ (BSL) are excluded because their
licenses aren't OSI-approved ([Licensing](licensing.md)).

---
description: Every detection the range adds to the SOC - the Suricata rules and Zeek notices in Malcolm and the Wazuh rules - generated from the rule files.
tags:
  - role:blue-team
  - role:red-team
  - component:suricata
  - component:zeek
  - component:wazuh
  - component:malcolm
  - zone:soc
---

# Detections

Everything the range adds on top of what Malcolm and Wazuh ship with. These tables are
generated from the rule files, so they're what's loaded.

[Monitoring](../range/monitoring.md) explains what each tool can see and can't, and how the
detections fit the use cases. **Red team: read the "from a host other than" in each rule.**
Most of these go by the source address.

## Suricata

In Malcolm. From `topology/phenix-injects/malcolm/cherrymountain.rules`.

--8<-- "detections-suricata.md"

## Zeek notices

In Malcolm. From `topology/phenix-injects/malcolm/zeek/cherrymountain.zeek`.

--8<-- "detections-zeek.md"

## Wazuh

On `wazuh`. From `topology/phenix-injects/wazuh/cherrymountain_rules.xml`. The level is
Wazuh's own scale, where a higher number is more serious.

--8<-- "detections-wazuh.md"

## Things to know

- **Malcolm can't see a flow that a firewall drops.** A blocked attempt shows up only in
  Wazuh, through the firewalls' logs.
- **None of these has fired on a running range.** The rules are tested against synthetic
  traffic and sample log lines ([How it's tested](../development/testing.md)).
- **At [the fleet's](../multisite/index.md) head office, the names differ.** The Wazuh rules
  about a firewall or the vendor's gateway take a host name with or without a site's code
  (`fr-fw-ot` or `fw-ot`). `fr-malcolm` gets its own copy of the Suricata rules and the Zeek
  script, with the BACnet writers of `fr`. The sensors of the other sites have none of these: they
  run what Malcolm ships with.

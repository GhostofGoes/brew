---
description: Short primers for what you don't already know - brewing, how real breweries are automated, and each piece of software the range is built from.
tags:
  - role:operator
  - role:red-team
  - role:blue-team
  - role:range-builder
---

# Background

Nobody knows all of this. A brewer hasn't used Malcolm, a SOC analyst hasn't run a lauter, and
a phenix developer may never have seen FUXA. These pages fill the gaps, and they're short on
purpose.

**The rest of the docs don't stop to explain these things.** They link here, and hovering over
a dotted-underlined term anywhere on the site gives you its one-line definition. The
[glossary](../reference/glossary.md) has all of them on one page.

## The brewery

| Page | Read it if |
|---|---|
| [Brewing primer](brewing.md) | "Knockout" and "spunding" mean nothing to you |
| [How breweries are automated](automation.md) | You want to know what's realistic about this plant, and which standards shaped it |
| [Threat context](threat-context.md) | You want to know why anybody would attack a brewery |

## The software

Each page says what the thing is, what it does in this range, what the range changes about it,
and where its own documentation is.

| Page | What it is here |
|---|---|
| [phenix](phenix.md) | The orchestrator that builds and runs the experiment |
| [minimega](minimega.md) | The VM and network layer under phenix |
| [OpenPLC](openplc.md) | The five PLCs |
| [FUXA](fuxa.md) | SCADA, HMI, alarms, and the batch engine |
| [ot-sim](ot-sim.md) | Every field device: remote I/O, relays, inverters, building controllers |
| [HELICS](helics.md) | The co-simulation bus that couples the plant's physics |
| [OpenDSS](opendss.md) | The electrical model |
| [Malcolm](malcolm.md) | Network security monitoring: Zeek, Suricata, Arkime |
| [Wazuh](wazuh.md) | Host and log monitoring: the SIEM |
| [VyOS](vyos.md) | The firewalls and routers |
| [Guacamole and WireGuard](remote-access.md) | The vendor's way in |
| [The historian stack](historian.md) | InfluxDB, Telegraf, Mosquitto, and Grafana |
| [Kali Purple](kali-purple.md) | The analyst's toolbox on `soc-purple` |

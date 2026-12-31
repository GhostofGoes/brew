---
description: The license of every component the range installs, and the ones left out because of their license. One isn't open source - the Elastic containers on soc-purple.
tags:
  - role:range-builder
  - role:developer
---

# Licensing

The range itself is AGPL-3.0. Everything it installs is open source, **with one exception**:
the Elasticsearch, Kibana, and Logstash containers that come with the Kali Purple image on
`soc-purple`. Leave that node out and the exception goes with it.

## What's installed

| Component | License |
|---|---|
| FUXA | MIT |
| OpenPLC v4 runtime | GPL-3.0 (also offered under a commercial license) |
| OpenPLC Editor (on the EWS) | GPL-3.0 |
| BAC0, asyncua (on the EWS) | LGPL-3.0 (asyncua: or later) |
| pymodbus, mbpoll (on the EWS) | BSD-3-Clause, GPL-3.0 |
| node-opcua, node-snap7, node-bacnet, modbus-serial (FUXA's drivers) | MIT, MIT, MIT, ISC |
| Snap7 (inside node-snap7, and in OpenPLC's S7 server) | LGPL-3.0-or-later |
| Node.js | MIT |
| Docker Engine, containerd, Compose | Apache-2.0 each |
| Wireshark and tshark (on the EWS) | GPL-2.0-or-later |
| Filebeat 7.10.2 (Wazuh's package) | Apache-2.0 |
| ot-sim | GPL-3.0 |
| phenix, sceptre-phenix-apps, sceptre-bennu | GPL-3.0 |
| HELICS and pyhelics | BSD-3-Clause |
| OpenDSS and OpenDSSDirect.py | BSD-3-Clause |
| SimPy, PackMLpy, BACpypes3, BeerJSON, `ht`, Pydantic | MIT |
| strucpp (compiles the PLC programs) | GPL-3.0. Its runtime library carries a runtime exception, so compiled programs have no strucpp license obligation |
| pyzmq | BSD-3-Clause (the libzmq it links is MPL-2.0) |
| three.js (vendored in `viz/`) | MIT |
| `websockets` (cm-viz) | BSD-3-Clause |
| Luanti (the server in the `cm-luanti` image), and linuxserver.io's image under it | LGPL-2.1-or-later (its media CC BY-SA 3.0 and others), and GPL-3.0 |
| Malcolm, Guacamole, Zeek ICSNPP | Apache-2.0, Apache-2.0, BSD-3-Clause |
| Zeek | BSD-3-Clause |
| Suricata, Wazuh | GPL-2.0 |
| Kali Linux (`soc-purple`) | A distribution: mostly GPL and other free licenses, with `non-free` firmware and tools in its archive |
| parseus, PEAT (`soc-purple`) | GPL-3.0 each |
| Elasticsearch, Kibana, Logstash 8.19 (the containers parseus runs on `soc-purple`) | **Not OSI.** Elastic's images are under the Elastic License 2.0 |
| OpenSearch (in Malcolm, and the ground-truth node on `sim-ctl`) | Apache-2.0 |
| NetBox, Arkime, Strelka (in Malcolm) | Apache-2.0 each |
| PostgreSQL | PostgreSQL License |
| nginx | BSD-2-Clause |
| xrdp (on the EWS) | Apache-2.0 |
| Chromium | BSD-3-Clause and others (it bundles third-party code under other licenses) |
| InfluxDB 2 OSS, Telegraf | MIT |
| Grafana, and its OpenSearch data source plugin | AGPL-3.0, Apache-2.0 |
| Mosquitto | EPL-2.0 / EDL-1.0 |
| VyOS (rolling, built from source) | GPL-2.0 / LGPL-2.1 |
| WireGuard | GPL-2.0 (kernel), MIT and others (tools) |
| EnergyPlus weather files | Distributed with EnergyPlus (BSD-3-Clause-style). **Confirm the redistribution terms for the bundled EPW files** before you redistribute them |

CoolProp and pvlib are cited for reference values only. The code uses neither.

## Left out because of the license

| Software | License | What the range uses instead |
|---|---|---|
| Security Onion 2.4 | Elastic License 2.0 | Malcolm and Wazuh |
| EMQX 5.9 and later | BSL 1.1 | Mosquitto |
| Labshock | Non-commercial | (nothing; it was prior art) |
| TheHive 5 and 6 | Closed source | (no case management) |

The Elastic License is the reason Security Onion was left out, and it's the same license that
comes back in through the Kali Purple image. I'd rather tell you than have you find it.

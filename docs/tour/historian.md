---
description: The historian's Grafana dashboard, what FUXA records to InfluxDB, and the ports to forward when you want the data on your own computer.
tags:
  - role:operator
  - role:blue-team
  - component:grafana
  - component:influxdb
  - component:telegraf
  - zone:ops
  - protocol:mqtt
---

# Historian

This page applies to `lite` and `full`.

Open `http://localhost:13000` (Grafana). You need no login to look.

The starter dashboard graphs the temperatures and the extract of the fermenters, from the data
that FUXA records to InfluxDB. A daily task copies the production figures that a brewery must
keep into their own bucket, `records`.

- InfluxDB is on port 8086 of the historian, and MQTT is on port 1883. If you want them on your
  computer, create a port forward
  ([Connect](../get-started/connect.md#more-about-the-tunneler-and-the-phenix-page)).
- The sign-ins for Grafana and InfluxDB are in [Passwords](../reference/passwords.md).
- **The PackTags panel stays empty** until the MQTT publisher of FUXA is built. That's a known
  gap, not something you broke. A site of [the fleet](../multisite/index.md) with no packaging
  doesn't have that panel.

Remember that a stop of the experiment deletes the historian's data, after it writes an
InfluxDB backup to the phenix host ([Stop, reset, and clean up](../get-started/stop.md)).

Next: [Vendor remote access](vendor.md).

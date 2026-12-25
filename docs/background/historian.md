---
description: The four pieces of the historian node - InfluxDB, Telegraf, Mosquitto, and Grafana - what each holds, how long, and what isn't built yet.
tags:
  - role:operator
  - role:range-builder
  - component:influxdb
  - component:telegraf
  - component:grafana
  - zone:ops
  - protocol:mqtt
---

# The historian stack

A historian is the plant's memory: every value, timestamped, kept. The range's is one node,
`historian`, running four common open-source tools.

| Tool | What it is | What it does here |
|---|---|---|
| **InfluxDB 2** | A time-series database | Holds the history. FUXA writes its tag values straight into it |
| **Telegraf** | A collection agent | Subscribes to the MQTT broker for packaging data (which nothing publishes yet) |
| **Mosquitto** | An MQTT broker | The broker that packaging data will be published to |
| **Grafana** | Dashboards | Trends for people |

## What's kept, and for how long

| Bucket | Holds | Kept |
|---|---|---|
| `scada` | Process values from `scada-fuxa` | 30 days |
| `bas` | Building values from `bas-fuxa` | 30 days |
| `oee` | Packaging line data (empty until its publisher is built) | 30 days |
| `records` | A daily copy of the series a tax audit draws on: packaging counts, bright tank levels, fermenter extract | **3 years** |

That last bucket is there because a US brewer must keep production records for three years.
It's the plant's compliance data, which makes it a more interesting target than it looks.

**"Kept" means within one run.** Every start of the range is a first boot, so the buckets
start empty. Stopping the range exports an InfluxDB backup first
([Stop and reset](../get-started/stop.md)).

## What isn't built

- **The PackTags and OEE publisher.** Telegraf already subscribes for it, which is why the
  PackTags panel in Grafana is empty.
- **Most of the dashboards.** There's one starter dashboard. The energy, demand cost, and
  glycol panels aren't built.

## Why InfluxDB 2 and not 3

The dashboards and the records task are written in Flux, which InfluxDB 3 doesn't support.

## A second Grafana

`sim-ctl` has its own Grafana, for the white cell. It shows **ground truth**, what the
simulated plant is really doing, not what the control system reports. Don't mix them up
([Tour: white cell](../tour/white-cell.md)).

## Learn more

- [Tour: the historian](../tour/historian.md)
- [Control system](../range/control.md#historian-and-engineering-workstation)

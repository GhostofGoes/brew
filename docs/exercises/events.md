---
description: Inject plant events by hand with curl - an outage, a CO2 release, a jam, a chiller fault - with every event's parameters and the API's replies.
tags:
  - role:range-builder
  - component:cm-sim
  - zone:mgmt
  - protocol:http
---

# Events by hand

Events by hand apply to `lite` and `full`. `ci` has no event API.

The event API on `sim-ctl` is how the white cell pokes the plant. Post to it from your computer,
with the [tunneler](../get-started/connect.md) running:

```shell
api=http://localhost:18080/api/v1
curl -s -X POST -d '{"event":"start-batch","brews":1}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"co2-leak","zone":"tank","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"jam","machine":"labeler","duration":300}' $api/events
curl -s -X POST -d '{"event":"chiller-fault","action":"fail","compressor":1}' $api/events
curl -s $api/kpis
```

Then compare what happened (cm-viz, ground truth) with what the trainees saw (FUXA, Malcolm,
Wazuh).

## The events

A `duration` is in seconds, more than 0 and at most 86,400 (24 hours).

| Event | Parameters | Part of the simulation |
|---|---|---|
| `start-batch` | `brews` 1 to 4 (default 2), `batch_id`, `recipe` (`fire-of-the-phenix`). It raises the request counter of the brewhouse panel, and the FUXA batch engine starts the brews | brewhouse |
| `utility-breaker` | `action`: `open` or `close` (required) | power |
| `genset-exercise` | `action`: `start` (default) or `stop`. `load_bank_kw` 0 to 100. `duration` under load, after the warm-up (default 1,800) | power |
| `bess-thermal` | `action`: `start` (default) or `clear` | power |
| `chiller-fault` | `action`: `fail` (default) or `clear`. `compressor` 1 (default) or 2 | utilities |
| `refrigerant-leak` | `action`: `leak` (default), `repair`, or `recharge`. `rate`: `low`, `medium` (default), `high` | utilities |
| `cip-panel` | `circuit`: `bh`, `fv101` to `fv104`, `bbt201`, `bbt202`, or `none` | utilities |
| `co2-release` | `fv` (required: a fermenter or bright tank of the variant, for example `FV-102`. Case and hyphen don't matter). `rate`: `low`, `medium`, `high` (default), which is 2, 10, or 40 g/s. `duration` (default 600) | cellar |
| `co2-leak` | `zone`: `tank`, `filler`, or `draft` (required). `rate` as above. `duration` (default 600) | building |
| `gas-detection` | `action`: `fail` (default) or `restore` | building |
| `jam` | `machine`: `rinser`, `filler`, `coder`, `labeler` (default), `packer`, `kegger`. `duration` (default 300) | packaging |
| `weather-step` | `delta_f` -60 to 60 (required). `duration` (default 0: hold until the next step) | weather |

Two of these deserve a warning:

- **`co2-leak` at `high` in `tank` or `draft` reaches the supply shutoff** (30,000 ppm) within
  about three minutes. In `filler`, with its large exhaust, it levels off near 13,500 ppm
  (tier 1) and never gets there.
- **`gas-detection fail` shuts off the CO₂ supply**, because the detection relay fails safe.
  Somebody has to press **Reset** afterwards ([Operate the plant](../tour/operate.md#operator-actions)).

## What the API answers

| Reply | Meaning |
|---|---|
| 202 | Accepted. The body has the `id` of the event |
| 400 | A bad post, and the body says why: an unknown event, a parameter the event doesn't take, a vessel or machine the variant doesn't have, or a bad `duration` |
| 503 | The part of the simulation that owns the event has gone silent, so the event would be lost |

**The API accepts events while the simulation isn't running yet, and applies them when it
starts.** So look at `health` first if you care when the event lands:

```shell
curl -s $api/health
```

`status` is `ok`, `starting`, `stalled`, or `degraded`, and the API answers 200 in all four.
Read the `status`, not the 200.

## Did it work?

`curl -s $api/events` lists the events the API took. The ground-truth dashboard
([The white cell](../tour/white-cell.md#ground-truth)) has two lines for each event: `accepted`
when the API took it, and `applied` when it changed the plant (or `dropped` when the plant
couldn't use it). **An event that was accepted and has no second line didn't reach its part of
the simulation.**

## The other paths

| Path | What it gives you |
|---|---|
| `GET /api/v1/kpis` | Batches, bottles, kegs, energy, demand, and the compliance figures (TTB barrels, mean fill and under-fill rejects, inhibited wastewater discharges, verified and unverified CIP runs, generator hours) |
| `GET /api/v1/state` | Every value of the plant, as cm-viz reads it |
| `GET /api/v1/events` | The injected events |

[The simulation](../range/simulation.md#the-event-api) has the design of the API.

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
curl -s -X POST -d '{"event":"start-batch","brews":2,"batch_id":"training"}' $api/events
curl -s -X POST -d '{"event":"withdraw-batch","batch_id":"training"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"spunding-fault","fv":"FV-102","psig":30}' $api/events
curl -s -X POST -d '{"event":"purge-fans","action":"off"}' $api/events
curl -s -X POST -d '{"event":"co2-leak","zone":"tank","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"jam","machine":"labeler","duration":300}' $api/events
curl -s -X POST -d '{"event":"chiller-fault","action":"fail","compressor":1}' $api/events
curl -s -X POST -d '{"event":"cip-panel","circuit":"fv104"}' $api/events
curl -s $api/kpis
```

Then compare what happened (cm-viz, ground truth) with what the trainees saw (FUXA, Malcolm,
Wazuh).

## The events

A `duration` is in seconds, more than 0 and at most 86,400 (24 hours).

| Event | Parameters | Part of the simulation |
|---|---|---|
| `start-batch` | `brews` 1 to 4 (default 2), `batch_id`, `recipe` (`fire-of-the-phenix`). It raises the request counter of the brewhouse panel, and the FUXA batch engine starts the brews | brewhouse |
| `withdraw-batch` | `batch_id` (required: the one of the `start-batch` event). It takes back the brews of that request that haven't started. A brew that runs goes on | brewhouse |
| `utility-breaker` | `action`: `open` or `close` (required) | power |
| `genset-exercise` | `action`: `start` (default) or `stop`. `load_bank_kw` 0 to 100. `duration` under load, after the warm-up (default 1,800) | power |
| `bess-thermal` | `action`: `start` (default) or `clear` | power |
| `chiller-fault` | `action`: `fail` (default) or `clear`. `compressor` 1 (default) or 2 | utilities |
| `refrigerant-leak` | `action`: `leak` (default), `repair`, or `recharge`. `rate`: `low`, `medium` (default), `high` | utilities |
| `cip-panel` | `circuit`: `bh`, `fv101` to `fv104`, `bbt201`, `bbt202`, or `none`. It puts the swing panel of the CIP line on that vessel, and `none` swings it away ([Cleaning](../tour/operate.md#cleaning-cip)) | utilities |
| `co2-release` | `fv` (required: a fermenter or bright tank of the variant, for example `FV-102`. Case and hyphen don't matter). `rate`: `low`, `medium`, `high` (default), which is 2, 10, or 40 g/s. `duration` (default 600) | cellar |
| `spunding-fault` | `fv`: `FV-101` to `FV-104` (required. Case and hyphen don't matter). `action`: `fail` (default) or `clear`. `psig` 0 to 45 (default 30): the pressure that the stuck spunding valve holds, whatever the PLC writes | cellar |
| `co2-leak` | `zone`: `tank`, `filler`, or `draft` (required). `rate` as above, but `high` is 200 g/s at `filler`, where the leak is a broken 3/4 in branch. `duration` (default 600). [The table of leaks](../range/co2-life-safety.md#a-leak-on-the-supply-piping) says what each one reaches | building |
| `gas-detection` | `action`: `fail` (default), `restore`, `battery-fail`, or `battery-restore`. `restore` repairs a failed panel, and `battery-restore` a dead battery | building |
| `purge-fans` | `action`: `on`, `off`, or `auto` (required). It's the hand-off-auto switch of both purge fans: `on` and `off` run or stop them whatever `bas-vent` commands, and `auto` gives them back | building |
| `jam` | `machine`: `rinser`, `filler`, `coder`, `labeler` (default), `packer`, `kegger`. `duration` (default 300) | packaging |
| `weather-step` | `delta_f` -60 to 60 (required). `duration` (default 0: hold until the next step) | weather |

Some of these deserve a warning:

- **`co2-leak` at `high` in `tank` or `draft` reaches the supply shutoff** within three
  minutes. At `filler`, in the large hall, it takes about 19 minutes, so give it a `duration`
  of 1800. A `low` leak stays in the first alarm tier everywhere.
- **`gas-detection fail` shuts off the CO₂ supply**, because the detection relay fails safe.
  Somebody has to press **Reset** afterwards ([Operate the plant](../tour/operate.md#operator-actions)).
- **`gas-detection battery-fail` changes nothing until the next outage.** Then the supply
  shuts off too ([A dead battery in the gas detection](detection-battery.md)).
- **`purge-fans` stays until you send `auto`.** The switch is at the starters, so the command
  points on BACnet don't move, only the status points. To train the detection of a BACnet write,
  use [the attack](co2-fans-stopped.md) instead.
- **Use `utility-breaker` for a power outage.** The DNP3 link of the utility can't open a
  breaker of the brewery: the gateway refuses the command, and Malcolm shows the attempt.

## What the API answers

| Reply | Meaning |
|---|---|
| 202 | Accepted. The body has the `id` of the event |
| 400 | A bad post, and the body says why: an unknown event, a parameter the event doesn't take, a vessel or machine the variant doesn't have, a bad `duration`, or an event for a part the plant doesn't have. At a site of [the fleet](../multisite/index.md) without on-site power, `utility-breaker` gets a 400 |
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
| `GET /api/v1/kpis` | Batches, bottles, kegs, energy, demand, and the compliance figures (TTB barrels, mean fill and under-fill rejects, inhibited wastewater discharges, verified and unverified CIP washes, generator hours). Every figure is `null` until the simulation's first step, and a figure of a part that the plant doesn't have stays `null` |
| `GET /api/v1/state` | Every value of the plant, as cm-viz reads it |
| `GET /api/v1/events` | The injected events |

[The simulation](../range/simulation.md#the-event-api) has the design of the API.

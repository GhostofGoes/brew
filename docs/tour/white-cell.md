---
description: The white cell's tools for ground truth - the cm-viz 3D view, the event API, and the simulation's own records in Grafana and OpenSearch.
tags:
  - role:range-builder
  - component:cm-viz
  - component:luanti
  - component:cm-sim
  - component:grafana
  - zone:mgmt
  - protocol:http
---

# The white cell

This page applies to `lite` and `full`.

The white cell is the team that runs an exercise. These tools show what really happens in the
plant, independently of what the operators and the SOC see. That difference is the whole point:
when an attacker freezes an HMI, the HMI lies and the simulation doesn't.

**Don't show these to trainees.**

## cm-viz

`http://localhost:18090` is a 3D view with three scenes. Select a scene with `?scene=cellar`
(cellar CO₂ and life safety), `?scene=fermenters`, or `?scene=power`. `/svg.html` is the same
view without 3D graphics. A site of [the fleet](../multisite/index.md) with no power equipment
of its own (`cs` and `fc`) has no power scene.

![The cm-viz Cellar CO2 scene in normal running, with sensors near 1,270 ppm and both fans off](../examples/viz-cellar-normal.png)

![The cm-viz Plant power scene in normal running, with utility import, PV output, and the main bus](../examples/viz-power-normal.png)

cm-viz answers only to the names `localhost` and `127.0.0.1`, so it works through the tunneler
or `ssh -L`, and not through the address of the host.

## The Luanti world

The same plant as a block game that the white cell and guests join from their own computers, with
a console that posts events. `luanti/cm-luanti.sh up` on the phenix host starts it.
[The Luanti world](../range/luanti.md) says how, and how to lock the console for an exercise.

## Event API

`http://localhost:18080/api/v1/` drives and reports on the plant:

| Path | What it gives you |
|---|---|
| `health` | Whether every part of the simulation runs |
| `kpis` | Batches, bottles, kegs, energy, demand, and compliance figures |
| `state` | Every value of the plant |
| `events` | The injected events |

[Events by hand](../exercises/events.md) shows how to post events.

## Ground truth

`http://localhost:13001` is a second Grafana, on `sim-ctl`. The dashboard "CherryMountain
ground truth" graphs the records of the simulation and lists injected events. An event has one
line when the simulation accepts it (`accepted`) and one when the plant changes (`applied`).

The records are in OpenSearch at `http://localhost:19200`, in indexes with the name
`cherrymountain-truth-<part>-<date>`. **Each record has the wall-clock time and the simulated
time**, so you can line it up with Malcolm and Wazuh.

## What it's for

Here's the same moment in two views, from the "CO₂ leak with the purge fans stopped" scenario.
The first is the truth. The second is what a frozen HMI shows the operator.

![The cm-viz Cellar CO2 scene during the attack: about 37,600 ppm, fans off, relay open](../examples/viz-cellar-co2-attack.png)

![The cm-viz operator view of the same moment: 1,879 ppm, alarm Normal, relay closed](../examples/viz-cellar-co2-attack-operator-view.png)

Next: [run an exercise](../exercises/index.md).

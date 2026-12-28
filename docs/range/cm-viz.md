---
description: The white cell's 3D view of the plant - its three scenes, where its data comes from, why it's bound to loopback, and what it'd give away if a trainee saw it.
tags:
  - role:range-builder
  - role:developer
  - component:cm-viz
  - zone:mgmt
---

# The 3D view (cm-viz)

`cm-viz` is a view of the plant in which an attack has a visible physical consequence: gas
filling a room, a relief valve venting, a bus going dark. It's drawn by the white cell's own
browser, from ground truth.

[Tour: the white cell](../tour/white-cell.md) is how to use it. This page is how it's built,
and why it's fenced in the way it is. [The Luanti world](luanti.md) draws the same data as a
game.

## What it shows

Three scenes over the same data:

| Scene | What's in it |
|---|---|
| **Cellar CO₂** | The room, the four low sensors in their tier colors, and a gas layer whose height and color follow the sensed ppm. The purge fans (which spin only when they really run), the horns and strobes, the gas-detection relay and the contact it drives, the bright tanks' carbonation-inhibit lamps, and leak plumes |
| **Fermenters** | Fill and temperature, the head-pressure band against the 15 psig rating, the glycol jacket valves, spunding vents, and relief-valve lifts with a vent plume |
| **Plant power** | The utility, the transformer, and the main breaker. The PV and its curtailment, the battery, the switchboard with each bus's loads, the generator, the transfer switch, and the emergency panel. Chevrons move along each conductor with the flow, and gray out on a dead bus |

Every scene has the simulated time, the age of the data, and a side panel of **findings**
computed from the truth. A purge fan commanded off while tier 1 is active. Horns that are
silent at tier 3. A dead battery in the CO₂ detection panel. A carbonation stone open while
the CO₂ relay is open. A spunding setpoint above the vessel's rating. A lost utility.

At a site of [the fleet](../multisite/index.md), the page's title and heading also name the site.
The sites `cs` and `fc` run no power federate, so they have no Plant power scene, and the
finding on the panel's battery takes the emergency panel EP-1 as live there.

The view grays out and says why when its data is more than 5 seconds old.

![The Cellar CO₂ scene 25 minutes into a leak: sensors at about 11,000 ppm (tier 1), the plume at FV-102, and both purge fans running](../examples/viz-cellar-co2-leak.png)

**The gas layer is a picture of the room's one well-mixed value. It isn't a dispersion model.**

## Where the data comes from

```mermaid
flowchart LR
  FED[Federates] --> W[Weather federate<br/>snapshot of the plant]
  W -- "GET /api/v1/state<br/>127.0.0.1:8081" --> V[cm-viz<br/>127.0.0.1:8090]
  V -- "WebSocket, read-only" --> B[White cell's browser]
```

The weather federate on `sim-ctl` subscribes to a snapshot of the plant (the keys under
`snapshot` in `plant.yaml`) and serves it on loopback. `cm-viz` polls it twice a second, builds
a frame of about 4 KB, and pushes it to browsers over a read-only WebSocket.

**It never writes** to the event API or the plant, and it drops anything a browser sends.

The white cell opens `http://localhost:18090` through `phenix-tunneler`, and the browser renders
with that machine's GPU. `svg.html` draws the same frames in 2.5D, for a browser without WebGL.

It's three.js, vendored in the package, so an air-gapped range loads nothing from a CDN. The
geometry is built in code. There are no binary assets.

## Why it's fenced in

**The view is ground truth. Showing it during an exercise removes the detection problem the
exercise is about.** So:

- It binds to loopback on `sim-ctl`, and its unit tells the kernel to drop anything else.
- **Nothing in the range links to it.** No HMI, no desktop, and never through Guacamole, which
  is the vendor's jump host and an attack path.
- It checks the `Host` header (which defeats DNS rebinding) and the WebSocket's `Origin` (which
  stops another site's page reading frames through the white cell's browser).
- The page's content security policy loads nothing from anywhere else.
- Every page carries a header saying it isn't to be shown to trainees without a white-cell
  decision.

What's left is the same exposure as Grafana and the event API: the port forward listens on
every interface of the phenix host
([Operations](operations.md#the-ranges-own-security)).

## The operator view

The page has a toggle between ground truth and what the operator sees. **In the range, the
operator layer isn't connected yet.** The page says so, and you put FUXA in a window beside
it.

The offline harness fills that layer, and can freeze it, which is how the screenshots show a
replayed HMI beside the truth. Connecting it in the range needs a relay that reads the
historian. It's on [the roadmap](../development/roadmap.md).

The toggle is a convenience for the white cell, not a confidentiality boundary: every frame
carries the truth.

## Cost

`cm-viz` is capped at 256 MiB and half a core. Frames are about 16 to 32 kbit/s per viewer.
`sim-ctl` stays at 2 vCPUs and 6 GB.

## Not done yet

- A run on phenix: the view through a real tunnel, and the effect of the snapshot's
  subscriptions on the federation's timing.
- The operator-view relay.
- Replay from stored ground truth.
- A brewhouse scene.

---
description: From an empty Ubuntu host to a running CherryMountain range in seven steps, with rough times for each and what you'll need.
tags:
  - role:range-builder
  - component:phenix
---

# Get started

This section takes you from an empty host to a running range. Follow it top to bottom the
first time. After that, each page works on its own.

!!! warning "Read this first"

    I haven't booted any variant on a real phenix host yet. The simulation, the apps, the PLC
    programs, and the network rules are tested offline, parts of the range have run in Docker
    and on loopback, and a GitHub runner builds the VM images. But nobody has run every step
    below on real VMs from start to end. Expect to fix a few things on the first boot, and
    **start with the small `ci` variant**. [Known limits](../known-limits.md) has the details.

## The path in one look

| Step | What you do | Time, roughly |
|---|---|---|
| [Pick a variant](variants.md) | Choose the size of range that fits your host | |
| [Prepare the host](host.md) | Install Docker, Git LFS, and oras, and make sure KVM works | 15 min |
| [Install phenix](install.md) | Clone two repositories, add the range's app to the phenix image, and start phenix and minimega | 15 min |
| [Pull the VM images](images.md) | Pull the images with `oras` (4 for `ci`, 14 for `full`) | Minutes to an hour |
| [Start the range](start.md) | Apply the workflow, which creates and starts the experiment | 5 min |
| [Check health](health.md) | Wait for the first boot, then look at the health of the range | 15 to 30 min |
| [Connect](connect.md) | Run `phenix-tunneler` on your computer and open the web pages | 5 min |

Once it's up, the [passwords](../reference/passwords.md) are in one file, and the
[tour](../tour/index.md) shows you how to use each part: SCADA, PLCs, vendor access, the SOC,
and the white cell's view.

## What you're about to run

The range is a notional Colorado microbrewery with a brewhouse, a cellar, a packaging line,
utilities, plant power, and building automation. FUXA is the SCADA and HMI software, OpenPLC
runs the PLCs, and ot-sim runs the field devices. A HELICS co-simulation supplies the physics
behind them, so a valve that opens actually moves beer.

If any of those names are new to you, [Background](../background/index.md) has a short page
on each, and a [brewing primer](../background/brewing.md) for the process itself. You don't
need either to get the range running.

## When something goes wrong

[Troubleshooting](troubleshooting.md) lists the failures I know about, by symptom. When you're
done, [Stop, reset, and clean up](stop.md) covers the ways to shut it down.

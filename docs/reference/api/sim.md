---
description: API reference of cherrymountain_sim, the plant simulation - the HELICS federates, the process models behind them, the event API, and the offline runner.
tags:
  - role:developer
  - component:cm-sim
  - component:helics
  - component:opendss
---

# `cherrymountain_sim`

The plant. Seven federates run it over HELICS, each one a thin wrapper around process models that are plain Python and run without HELICS too. That's what makes the offline tests fast.

[Simulation](../../range/simulation.md) explains how the parts fit, and [Models](../models.md) has the equations and where they came from.

## Federates

One per part of the plant. Each is a process on `sim-process`, `sim-power`, `sim-building`, or `sim-ctl`.

::: cherrymountain_sim.federate
    options:
      heading_level: 3

::: cherrymountain_sim.saved
    options:
      heading_level: 3

::: cherrymountain_sim.brewhouse
    options:
      heading_level: 3

::: cherrymountain_sim.cellar
    options:
      heading_level: 3

::: cherrymountain_sim.packaging
    options:
      heading_level: 3

::: cherrymountain_sim.utilities
    options:
      heading_level: 3

::: cherrymountain_sim.power
    options:
      heading_level: 3

::: cherrymountain_sim.building
    options:
      heading_level: 3

::: cherrymountain_sim.weather
    options:
      heading_level: 3

## Process models

The physics. None of these knows about HELICS.

::: cherrymountain_sim.brewing
    options:
      heading_level: 3

::: cherrymountain_sim.fermentation
    options:
      heading_level: 3

::: cherrymountain_sim.thermal
    options:
      heading_level: 3

::: cherrymountain_sim.carbonation
    options:
      heading_level: 3

::: cherrymountain_sim.relief
    options:
      heading_level: 3

::: cherrymountain_sim.packml
    options:
      heading_level: 3

::: cherrymountain_sim.crew
    options:
      heading_level: 3

::: cherrymountain_sim.recipe
    options:
      heading_level: 3

::: cherrymountain_sim.tariff
    options:
      heading_level: 3

::: cherrymountain_sim.timebase
    options:
      heading_level: 3

## The event API and ground truth

What `sim-ctl` serves on port 8081, and what it records.

::: cherrymountain_sim.simctl
    options:
      heading_level: 3

::: cherrymountain_sim.groundtruth
    options:
      heading_level: 3

## Offline runs

The whole federation in one process, with or without a real OpenPLC in the loop.

::: cherrymountain_sim.local
    options:
      heading_level: 3

::: cherrymountain_sim.plcloop
    options:
      heading_level: 3

---
description: API reference of plantgen, the generator that validates plant.yaml and writes every derived config of the range - registers, FUXA tags, ot-sim, and DNP3 maps.
tags:
  - role:developer
  - component:ot-sim
  - component:fuxa
  - component:openplc
---

# `plantgen`

The generator. It reads `topology/plant/plant.yaml`, checks it, and writes every file under `topology/plant/generated/`. From `topology/plant/sites.yaml`, it also writes the files of [the fleet's sites](../../multisite/sites.md), with the topology and the workflow of each. **Nothing under `generated/` is edited by hand**, and a hook fails when a committed file isn't what plantgen writes.

[Regenerate](../../development/regenerate.md) has the commands.

## The plant

::: plantgen.cli
    options:
      heading_level: 3

::: plantgen.model
    options:
      heading_level: 3

::: plantgen.allocate
    options:
      heading_level: 3

::: plantgen.checks
    options:
      heading_level: 3

::: plantgen.render
    options:
      heading_level: 3

::: plantgen.apps
    options:
      heading_level: 3

::: plantgen.wgkeys
    options:
      heading_level: 3

## The sites of the fleet

`sites` reads and checks `sites.yaml`. `fleet` turns a site into a plant description with one variant, which then goes through the same steps as `full`. `topology`, `workflow`, and `injects` write what's written by hand for the single site.

::: plantgen.sites
    options:
      heading_level: 3

::: plantgen.fleet
    options:
      heading_level: 3

::: plantgen.topology
    options:
      heading_level: 3

::: plantgen.workflow
    options:
      heading_level: 3

::: plantgen.injects
    options:
      heading_level: 3

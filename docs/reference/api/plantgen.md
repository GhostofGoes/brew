---
description: API reference of plantgen, the generator that validates plant.yaml and writes every derived config of the range - registers, FUXA tags, ot-sim, and DNP3 maps.
tags:
  - role:developer
  - component:ot-sim
  - component:fuxa
  - component:openplc
---

# `plantgen`

The generator. It reads `topology/plant/plant.yaml`, checks it, and writes every file under `topology/plant/generated/`. **Nothing under `generated/` is edited by hand**, and a hook fails when a committed file isn't what plantgen writes.

[Regenerate](../../development/regenerate.md) has the commands.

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

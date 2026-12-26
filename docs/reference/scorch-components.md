---
description: Reference for plantevent, the SCORCH component the range adds, which posts events to the event API of the simulation.
tags:
  - role:range-builder
  - role:developer
  - component:phenix
---

# SCORCH components

The range adds one component to SCORCH, phenix's scenario runner.
[Scripted runs](../exercises/scripted-runs.md) is how you use the six runs that are built
with it.

The range had a second component, `undo`, which cleaned up a canceled run. It's gone: the
`qos` and `pcap` components of the fork's phenix apps now undo what they did themselves, in
`stop` and in `cleanup`.

The text below is from the component's own README in the repository.

## plantevent

`plantevent` posts an event to the simulation's [event API](../exercises/events.md): start a
batch, open the utility breaker, release CO₂, jam the line.

--8<-- "readme-plantevent.md"

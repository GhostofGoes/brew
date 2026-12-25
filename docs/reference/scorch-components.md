---
description: Reference for the two SCORCH components the range adds - plantevent, which drives the event API, and undo, which cleans up a canceled run.
tags:
  - role:range-builder
  - role:developer
  - component:phenix
---

# SCORCH components

The range adds two components to SCORCH, phenix's scenario runner.
[Scripted runs](../exercises/scripted-runs.md) is how you use the five runs that are built
from them.

The text below is from each component's own README in the repository.

## plantevent

`plantevent` posts an event to the simulation's [event API](../exercises/events.md): start a
batch, open the utility breaker, release CO₂, jam the line.

--8<-- "readme-plantevent.md"

## undo

--8<-- "readme-undo.md"

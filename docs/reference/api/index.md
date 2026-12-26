---
description: The Python API of the range's three packages - the plant simulation, the phenix apps, and the plant generator - built from their docstrings.
tags:
  - role:developer
  - component:cm-sim
  - component:phenix
---

# Python API

Three Python packages do most of the range's work, and these pages are built from their
docstrings. So they're exactly as good as the docstrings (most public names have one).

| Package | What it is | Lives in |
|---|---|---|
| [`cherrymountain_sim`](sim.md) | The plant: every process model, the HELICS federates, and the event API | `sim/` |
| [`cherrymountain_apps`](apps.md) | The phenix app of the range and its two SCORCH components | `apps/` |
| [`plantgen`](plantgen.md) | The generator that turns `plant.yaml` into every config | `topology/tools/plantgen/` |

**None of this is a stable API.** It's documentation for people changing the range, and a name
can move in any commit.

The other two packages (`cherrymountain_viz` and `netcheck`) aren't here. Their READMEs are
the place to start: [`viz/README.md`](https://github.com/GhostofGoes/brew/blob/main/viz/README.md)
and [`tools/netcheck/`](https://github.com/GhostofGoes/brew/tree/main/tools/netcheck).

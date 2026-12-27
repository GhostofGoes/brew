---
description: What phenix is, which of its features the range leans on, and the three things about this range's use of it that surprise people who know phenix well.
tags:
  - role:range-builder
  - component:phenix
---

# phenix

[phenix](https://phenix.sceptre.dev/latest) is Sandia's orchestrator for emulation experiments.
You describe a network of VMs (a topology) and what to do to them (a scenario), and phenix
builds the experiment on [minimega](minimega.md), injects files, runs apps at each stage of
the experiment's life, and gives you a web UI on top.

You probably know it already, since it's the reason you're here. This page is only what the
range does with it.

## What the range uses

Nearly everything, which was a goal:

| Feature | Used for |
|---|---|
| Workflows | One `phenix workflow apply` per variant builds and starts the range |
| Apps | Eleven of them: `startup`, `ntp`, `vrouter`, `ot-sim`, `helics`, `mirror`, `wireguard`, `protonuke`, `soh`, `scorch`, and the range's own `cherrymountain` |
| State of health | Processes, listeners, every conduit that answers, and every blocked path |
| SCORCH | The six [scripted runs](../exercises/scripted-runs.md) |
| Image builds | Thirteen image configs in `images/` |
| Port forwards and `phenix-tunneler` | How you reach FUXA, Grafana, Malcolm, and Wazuh from your own machine |

[phenix integration](../range/phenix.md) has the design.

## What surprises people who know phenix

**It runs on a fork.** The range needs changes that aren't upstream yet, so it runs on forks
of phenix, of its apps, and of minimega, each on a branch `brew`
([What the range adds](../development/software.md#the-forks-the-range-runs-on)).

**`phenix experiment create` doesn't work.** The configs reference their injects through
`${BRANCH_NAME}`, which only a workflow fills in. Use `phenix workflow apply`.

**`phenix experiment start` works, and you don't want it.** It starts the experiment in its own
process, so the app's five-minute refresh never runs. The port forwards do open, because the
range's `phenix ui` looks after those of every running experiment. Start from `workflow apply`
or from the UI.

**Every start is a first boot.** phenix runs nodes as snapshots, so nothing a VM stored
survives a stop ([Operations](../range/operations.md#what-a-restart-resets)).

## Learn more

- [phenix documentation](https://phenix.sceptre.dev/latest)
- [sandialabs/sceptre-phenix](https://github.com/sandialabs/sceptre-phenix) and
  [sceptre-phenix-apps](https://github.com/sandialabs/sceptre-phenix-apps)

---
description: The software written for the range, where each piece lives, and the changes to phenix, its apps, and ot-sim that the range works around until they're upstream.
tags:
  - role:developer
  - component:phenix
  - component:ot-sim
  - component:bacnet-stack
---

# What the range adds

Most of the range is other people's software, configured. This page is the part that was
written for it, and the part that's waiting on somebody else's repository.

## Written for the range

| What | Where | What it does |
|---|---|---|
| **The `cherrymountain` app** | `apps/` | The range's own phenix app. It validates the plant model against the topology, generates the secrets, renders the per-experiment files for every role, provisions FUXA and the PLCs, and reports status ([reference](../reference/app.md)) |
| **`plantevent`** | `apps/` | A SCORCH component that drives the event API: start a batch, open the utility breaker, release CO₂, jam the line ([Events](../exercises/events.md)) |
| **`undo`** | `apps/` | A SCORCH component that clears a run's network impairments and ends its captures in the `cleanup` stage, for a run that was canceled |
| **plantgen** | `topology/tools/plantgen/` | The generator. From `plant.yaml` and the topology it writes the register maps, the OpenPLC and FUXA configs, the HELICS lists, the app blocks, the BACnet and DNP3 maps, and the SoH probes |
| **`cherrymountain_sim`** | `sim/` | The plant's physics: seven federates and the event API ([Simulation](../range/simulation.md)) |
| **cm-viz** | `viz/` | The white cell's 3D view ([The 3D view](../range/cm-viz.md)) |
| **The batch engine** | `topology/fuxa/batch_engine.js` | A FUXA server script that sequences the brewhouse's ISA-88 phases from the recipe |
| **The ot-sim BACnet module** | `topology/phenix-injects/otsim/` | A BACnet/IP server for the building controllers, on BACpypes3. It speaks ot-sim's message bus directly, with no fork of ot-sim |
| **The BBMD service** | `topology/phenix-injects/bbmd/` | A small BACnet broadcast management device, on `ot-svc` and `bas-bbmd` |
| **`sync.py` and netcheck** | `sync.py`, `tools/netcheck/` | Put generated files in place, and check the network plan statically |

### How the app validates its metadata

The app follows the pattern of sceptre-phenix-apps: one strict Pydantic model per metadata
shape, and annotated types that carry their own validators.

One choice is worth copying: **an error names where, not what.** A failure names the app, the
host, and the field. It never echoes the value, because metadata can hold keys and passwords.

An unknown key gets a warning with a did-you-mean suggestion, not a failure.

## Waiting on upstream

The range runs on forks ([Companion repositories](contributing.md#companion-repositories)),
and works around these until they land:

| What's needed | Where | What the range does until then |
|---|---|---|
| The `mirror` app should set `df_default=false` on the GRE port, and add the capture flow in the guest | sceptre-phenix-apps | The `cherrymountain` app sets the option, and a service in the Malcolm image adds the flow |
| A loop that reopens port forwards after a VM or UI restart, and a way to read the host port | sceptre-phenix | You start with `workflow apply`, and add a lost forward by hand |
| The `vrouter` app: a per-router NTP source, filtering of traffic to the router itself, a `log` field on rules, and fractional netem loss | sceptre-phenix | `isp-rtr` boots first, and `cm-vyos-config.sh` does the rest after boot |
| BACnet support in the `ot-sim` app | sceptre-phenix-apps | The `cherrymountain` app adds the I/O module, the BACnet module, and the annotation for the building controllers. **A test fails the day the upstream app starts to render them**, so the workaround can't linger unnoticed |
| Telnet support in the `ot-sim` app | sceptre-phenix-apps | The `cherrymountain` app injects the config |
| A BACnet module in ot-sim itself | ot-sim | The range ships its own. A version for upstream is on the `feat-bacnet-module` branch of the ot-sim fork |
| A reconnect fix for the QEMU-socket serial app (PR 130) | sceptre-phenix | The range stays on the current serial app |

[The roadmap](roadmap.md#upstream) has the list of upstream changes still to make.

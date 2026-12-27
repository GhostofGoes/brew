---
description: What every directory of the repository holds, which of them a running range reads, and which files you must never edit by hand.
tags:
  - role:developer
  - role:range-builder
---

# Repository layout

The split that matters: **`topology/` is everything a running range reads.** The rest is the
software that the images install, the tools, the tests, and the docs.

```text
brew/
├── topology/            # the topology directory: /phenix/topologies/cherrymountain-brewery
├── images/              # image configs (cm-*.yml); the Images workflow builds them
├── apps/                # the cherrymountain phenix app, and the plantevent component
├── sim/                 # cherrymountain_sim: the plant's physics
├── viz/                 # cherrymountain_viz: cm-viz, the white cell's 3D view
├── plc/                 # the five PLC programs, in Structured Text
├── brand/               # the mark, the colors, the wallpaper
├── docs/                # this site
├── legacy/              # the original README, user guide, and design document
├── tests/               # integration, SOC, BACnet, ot-sim, and brand tests
├── tools/               # netcheck, lint helpers, CI scripts, the docs build, screenshot capture
├── spikes/              # the early proof-of-concept kits, each with its result
├── sync.py              # puts generated files in place
└── zensical.toml        # the docs site's configuration
```

## What a running range reads

| Path | Contents |
|---|---|
| `topology/phenix.yml`, `phenix-lite.yml`, `phenix-ci.yml` | One workflow per variant |
| `topology/phenix-configs/` | The topology modules (`topology-{core,soc,remote-access}.yml`), the variants that include them, and the scenarios |
| `topology/phenix-injects/` | Every file phenix injects into a VM |
| `topology/plant/plant.yaml` | **The plant model.** Every tag, device, alarm, and host |
| `topology/plant/generated/{ci,full,lite}/` | plantgen's output. Committed, and checked to be current |
| `topology/plant/soh/` | The hand-written state of health checks |
| `topology/tools/plantgen/` | The generator. The `cherrymountain` app imports it at runtime |
| `topology/fuxa/` | The FUXA project builder, the projects it builds, and the batch engine |
| `topology/recipes/fire-of-the-phenix.json` | The recipe, in BeerJSON |

**Nothing in `topology/` may read a file outside it when the range runs.** The tests in it can.

## The software

| Path | Contents |
|---|---|
| `apps/` | The `cherrymountain` phenix app (five stages) and the `plantevent` SCORCH component, each with its own README |
| `sim/` | The seven federates, the event API, and an offline harness that runs them without HELICS |
| `viz/` | cm-viz: a Python bridge and a three.js page |
| `plc/plc-<name>/` | One PLC program each. `plc/plc-cellar/` also builds the `ci` ZIP |
| `plc/common/` | The builder for `full` and `lite`: alarm logic generated from `alarms.json`, then strucpp |
| `images/` | Twelve image configs, with one README that has a section per image |

## Tools and tests

| Path | Contents |
|---|---|
| `sync.py` | Embeds plantgen's app blocks into the scenarios, copies generated files into `topology/phenix-injects/`, and copies the brand to every screen |
| `tools/netcheck/` | A static check of the topology against the IP plan and the conduit matrix: every conduit and every default drop |
| `tools/lint/` | Hook scripts: `systemd-analyze` on units, shellcheck on shell embedded in image YAML |
| `tools/ci/` | The scripts of the CI workflows, with tests |
| `tools/arm64/` | Builds an image config for an arm64 phenix host |
| `tools/docs/` | The docs build: generated tables, page checks, theme overrides |
| `tools/capture/` | The scripts that take the screenshots |
| `tests/integration/` | Docker tests: the cellar slice, every PLC program in OpenPLC, OpenPLC's S7 server with the image's patch, the phenix image, and a dry-run start of every variant |
| `tests/soc/` | The Wazuh rules, the Suricata rules and Zeek script, the vendor-path scripts, and more |
| `tests/bacnet/`, `tests/otsim/` | The BACnet module and ot-sim's I/O module, against real clients and a real broker |
| `tests/brand/` | The scripts that put the brand on each screen |
| `spikes/` | Proof-of-concept kits from before the build, each with its go or no-go |

## Files you never edit by hand

- Anything under `topology/plant/generated/`
- The app blocks in the scenarios, between `sync:begin` and `sync:end`
- The FUXA projects (`topology/fuxa/<variant>/`, `scada-fuxa-project.json`)
- The copies under `topology/phenix-injects/`
- The PLC program ZIPs (`*.zip`, in Git LFS)
- **`plc/**/*.st` is hand-written, and the ZIPs are checked to be a fresh build of it.** Change
  a program and you rebuild its ZIP, even for a comment.

Change the source and [regenerate](regenerate.md).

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
├── luanti/              # the plant as a Luanti world, with its server image and launcher
├── plc/                 # the five PLC programs, in Structured Text
├── brand/               # the mark, the colors, the wallpaper
├── docs/                # this site
├── legacy/              # the original README, user guide, and design document
├── tests/               # integration, SOC, BACnet, ot-sim, and brand tests
├── tools/               # netcheck, wangen, lint helpers, CI scripts, the docs build, screenshot capture
├── spikes/              # proof-of-concept kits, each with its result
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

### The files of the fleet

[The multi-site fleet](../multisite/index.md) has its own files beside those of the single site.
`<code>` is a site: `fr`, `ep`, `cs`, or `fc`.

| Path | Contents |
|---|---|
| `topology/plant/sites.yaml` | **The four sites**, each as its differences from `plant.yaml`. Written by hand |
| `topology/wan/wan.yaml` | **The WAN**: the mock internet, and the VPN between the sites. Written by hand |
| `topology/plant/soh/site.yaml`, `topology/phenix-injects/sensor/` | The health checks that only a site needs, and the first boot of a site's network sensor. Written by hand |
| `topology/phenix-site-<code>.yml`, `topology/phenix-configs/{topology,scenario}-site-<code>.yml` | The workflow, the topology, and the scenario of each site. Generated |
| `topology/plant/generated/fleet/<code>/`, `topology/fuxa/fleet/<code>/`, `topology/phenix-injects/fleet/<code>/` | A site's plantgen output, its FUXA projects, and its own copies of the injected files that hold a name or an address. Generated |
| `topology/phenix-wan.yml`, `topology/phenix-configs/{topology,scenario}-wan.yml` | The `wan` variant, which has no plant. Generated |

[How a site is made](../multisite/sites.md#how-a-site-is-made) says which tool writes which.

## The software

| Path | Contents |
|---|---|
| `apps/` | The `cherrymountain` phenix app (five stages) and the `plantevent` SCORCH component, each with its own README |
| `sim/` | The seven federates, the event API, and an offline harness that runs them without HELICS |
| `viz/` | cm-viz: a Python bridge and a three.js page |
| `luanti/` | The Luanti world: the game, the server image, the launcher `cm-luanti.sh`, and the smoke test. It has a guide for operators and players |
| `plc/plc-<name>/` | One PLC program each. `plc/plc-cellar/` also builds the `ci` ZIP |
| `plc/common/` | The builder for `full` and `lite`: alarm logic generated from `alarms.json`, then strucpp |
| `images/` | Thirteen image configs, with one README that has a section per image. `cm-sensor` is for the fleet's sites, and the range boots the other twelve |

## Tools and tests

| Path | Contents |
|---|---|
| `sync.py` | Embeds plantgen's app blocks into the scenarios, copies generated files into `topology/phenix-injects/`, and copies the brand to every screen. It writes the scenario of each site of the fleet whole |
| `tools/netcheck/` | A static check of the topology against the IP plan and the conduit matrix: every conduit and every default drop. It checks each site of the fleet against rules that it derives from the same matrix |
| `tools/wangen/` | The generator of the fleet's WAN. It turns `topology/wan/wan.yaml` into the `wan` variant, and netcheck takes the routing and the VPN of each site's edge router from it |
| `tools/lint/` | Hook scripts: `systemd-analyze` on units, shellcheck on shell embedded in image YAML, and the syntax of the Mermaid diagrams |
| `tools/ci/` | The scripts of the CI workflows, with tests |
| `tools/arm64/` | Builds an image config for an arm64 phenix host |
| `tools/docs/` | The docs build: generated tables, page checks, theme overrides |
| `tools/capture/` | The scripts that take the screenshots |
| `tests/integration/` | Docker tests: the cellar slice, every PLC program in OpenPLC, OpenPLC's S7 server with the image's patch, the phenix image, and a dry-run start of `ci`, `lite`, and `full` (a site or the `wan` variant by name) |
| `tests/soc/` | The Wazuh rules, the Suricata rules and Zeek script, the vendor-path scripts, and more |
| `tests/bacnet/`, `tests/otsim/` | The BACnet module and ot-sim's I/O module, against real clients and a real broker |
| `tests/brand/` | The scripts that put the brand on each screen |
| `spikes/` | Proof-of-concept kits, each with its go or no-go: those from before the build, and those of the fleet (`wan-bgp`, `multisite-stamp`, `site-profiles`, `site-brokers`) |

## Files you never edit by hand

- Anything under `topology/plant/generated/`
- The app blocks in the scenarios, between `sync:begin` and `sync:end`
- The workflow, the topology, and the scenario of a site or of the `wan` variant
- The FUXA projects (`topology/fuxa/<variant>/`, `topology/fuxa/fleet/<code>/`,
  `scada-fuxa-project.json`)
- The copies under `topology/phenix-injects/`
- The PLC program ZIPs (`*.zip`, in Git LFS)
- **`plc/**/*.st` is hand-written, and the ZIPs are checked to be a fresh build of it.** Change
  a program and you rebuild its ZIP, even for a comment.

Change the source and [regenerate](regenerate.md).

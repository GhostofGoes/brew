---
description: What each test suite proves - models, generators, the network plan, PLC programs in the loop, detections - and the things no test here can prove without a VM.
tags:
  - role:developer
  - role:range-builder
---

# How it's tested

**Nothing has run on a phenix host.** So the tests carry more weight here than they would in a
project you can just boot, and it's worth knowing what each one proves, and what none of them
can.

The short version: almost everything is tested *as far as it can be without a VM*. Models
against published values. Generators against themselves. PLC programs compiled and run against
the simulation. Detections against real Suricata, Zeek, and Wazuh. What's missing is all of it
together, on phenix.

## What each suite proves

| Suite (hook) | What it runs | What it proves |
|---|---|---|
| Models (`cm-sim-tests`) | The federates, against hand calculations and published values | Fermentation timing and CO₂ mass balance, bitterness against the published Tinseth formula, heat exchanger outlet temperatures, carbonation, power-flow voltages within ANSI C84.1 Range A, and PackML's legal transitions. For each site of [the fleet](../multisite/index.md): every event acts or gets a 400, a KPI that nobody there can give is `null`, and the crew empties a fermenter of a full cellar |
| PLC programs in the loop (in `cm-sim-tests`) | **The compiled programs**, scan by scan, in control of the offline federation | `plc-brewhouse` and `plc-cellar` with the batch engine through a double-brew day, the cellar's fermentation profile, the interlocks of `plc-cellar` with the CIP sequence and the cellar crew, the packaging shift start, the CIP sequence, and `plc-power` over a simulated week |
| plantgen (`cm-plantgen-tests`) | The generator's output, for the variants and for each site of the fleet | No register gaps, all three address formats agree, every tag has an owner, every name `plant.yaml` refers to exists, every alarm is rationalized and can clear. An entry of `sites.yaml` that doesn't fit stops the generator |
| Stale files (`cm-sync-check`, `cm-fuxa-check`) | A fresh generate, compared with what's committed, for the variants and for each site | Nobody forgot to regenerate |
| wangen (`cm-wangen-tests`) | The generator of [the fleet's WAN](../multisite/index.md) | The WAN holds to its model, the files of the `wan` variant are what `wan.yaml` gives, and each router's configuration is the one that ran on VyOS in the WAN spike |
| Network (`cm-netcheck`) | Every conduit and every default drop, traced through the static routes, NAT, IPsec, and the rendered rulesets | Each conduit is delivered, its reply comes back, and it crosses exactly the firewalls its row names. **Every other host pair is dropped or unrouted**. It derives the rules of each site from the same matrix, adds the ones between sites, and checks them the same way |
| The app (`cm-app-tests`) | The `cherrymountain` app and the SCORCH component, on recorded experiments, with the real phenix-apps around them | It renders every host of `full`, and the app chain works in scenario order over two starts, for the variants and for each site. Where git and g++ exist, it also builds OpenPLC's S7 plugin at the commit that the image pins, with the image's patch, and speaks S7 to it: reads and writes of every type, single bits, and requests past the end of a block |
| Batch engine (`cm-fuxa-batch-tests`) | The engine script under Node, against a stub of FUXA's script API | An unattended brew, a double-brew day, Hold, Restart, Abort, a phase timeout, outages in a phase, no fermenter at the start or at knockout, an inlet that stays shut, a `plc-cellar` or a `plc-brewhouse` that restarts in a knockout, a lost link, PLC and FUXA restarts |
| ot-sim modules (`cm-bacnet-tests`) | The BACnet module against a real BACpypes3 client, and the I/O module beside a real HELICS broker | Commands at several priorities and relinquishing, every refused write, Who-Is through a BBMD. How a module leaves a federation: a stop, a kill and a new start, a start without a broker, an error in a step, a value that nobody publishes, and a kill under `cm-federation`, which brings it back |
| SOC (`cm-soc-tests`) | The Wazuh rules against sample lines, and the Suricata rules and Zeek script against synthetic traffic, in real Suricata and Malcolm's Zeek image | Each rule fires on what it should. Also: every script a health check or a scripted run calls is really on its VM |
| 3D view (`cm-viz-tests`) | Frames, findings, the server's headers and path handling | What the view shows matches the snapshot, and the server refuses what it should |
| 3D view in a browser (`cm-viz-browser-tests`) | The pages of cm-viz in headless Chromium, which draws WebGL on the CPU | Every scene renders. The dev container has Playwright and Chromium at pinned versions, so a run downloads nothing |
| Brand (`cm-brand-tests`) | The brand scripts, against stand-ins | The screens that can't be booted here would get their brand |
| The network check itself (`cm-netcheck-tests`) | netcheck on configs that are broken on purpose, plus the tests of `sync.py`, the BBMD service, the VyOS post-boot script, and the image configs | The check finds what it should, and the units those scripts write pass the lint |
| CI scripts (`cm-ci-tests`) | The scripts of the workflows: the image selection, the comparison with phenix's defaults, and the plugin that fails a skipped test | The right images build for each event. Each suite runs for the files it reads, and this page names every suite. The docs give the generators in the order that works |
| arm64 images (`cm-arm64-tests`) | The arm64 converter, against the real `ci` image configs | No amd64 name is left behind, and the UEFI patch applies |
| Docs (`cm-docs-tests`) | The docs build's generators and checks | The generated tables, node pages, and downloads match the model, the counts that pages quote are a variant's, and the page checks catch what they claim to |

**The network check models the rules phenix renders, not what VyOS does with them.** That gap
closes only on a VM.

## Run by hand

Three tests aren't hooks. The first two need a Docker daemon, and the third needs a ferrofire
binary ([the commands](regenerate.md#tests-that-arent-hooks)):

- **The cellar slice in Docker.** ot-sim, the real cellar federate, OpenPLC, and FUXA,
  together. This is the closest thing to a running range that exists.
- **Every full PLC program in OpenPLC.** Each loads and runs. For `plc-power` it also checks
  that a stop writes 0 to every output, that the month's peak outlives a restart, and that the
  watchdog restarts a stalled program. For `plc-packaging` it builds the S7 plugin with the
  image's patch and checks that a command, a mode, and a speed written over S7, as FUXA writes
  them, reach the filler.
- **The ferrofire device in a federation.** ferrofire with the files that the range injects, a
  HELICS broker, the real cellar federate, and `cm-federation` in front of both. It compares
  every register with the point that it's named for, writes every coil and every setpoint and
  checks that the plant has them, kills the device, and checks all of it again in the next
  federation. There's no PLC in it.

The dry run needs Docker too, and CI does it for `ci`, `ferrofire`, `lite`, and `full`
([CI](ci.md#workflows)).
**It starts the sites of the fleet and `wan` only by name**, on a phenix image that you give it,
because the range's phenix can't configure their routers yet
([the command](regenerate.md#tests-that-arent-hooks)).

## What a skipped test means

A suite skips a test when a tool is missing. **In CI, a skipped test fails**
(`tools/ci/no_skips.py`), so a tool that's missing from the dev container shows up as red, not
as a quiet gap.

## What nothing here can prove

All of this waits for the first boot:

- That VyOS accepts the rulesets, and that every conduit passes and every blocked path fails
  under SoH.
- The PLC programs against their real field devices, and the batch engine against a real
  OpenPLC.
- FUXA reading BACnet through the BBMDs.
- The hardened systemd units at runtime.
- Malcolm with the mirror's real feed.
- The six scripted runs.

The fleet has more of its own ([What hasn't run](../multisite/sites.md#what-hasnt-run)).

[The roadmap](roadmap.md#the-first-run-on-a-phenix-host) has the whole list, in the order I'd
check it.

## When the range does run

The acceptance test is state of health: **SoH passes on `full` and `lite`**. It has a probe for
every TCP conduit and the BACnet flows, and a script for every blocked path.

There's also a proposed entry for the `ci` slice in the phenix fork's tests with VMs
(`src/go/e2e` and `.github/e2e/shards.json`). It checks
that the ot-sim CPU module runs, that OpenPLC is running, that FUXA's project has the cellar
device, that the HELICS federation is complete, and that FUXA returns a changing value for
`CEL.FV101.TT01.PV`.

---
description: The ferrofire variant - the ci cellar slice with its remote I/O on ferrofire instead of ot-sim, so the two field-device programs can be compared.
tags:
  - role:range-builder
  - role:developer
  - component:ferrofire
  - component:ot-sim
  - zone:field
  - protocol:modbus
---

# The ferrofire variant

Every field device in the range runs on [ot-sim](../../background/ot-sim.md).
[ferrofire](https://github.com/adamsrnmsu/ferrofire) is a different program for the same job,
and the `ferrofire` variant puts it beside ot-sim on the same plant so you can compare them.

[PR 14](https://github.com/GhostofGoes/brew/pull/14) adds it. It's a draft.

## What it is

The `ferrofire` variant is the `ci` slice (`sim-ctl`, `sim-process`, `rio-cellar`,
`plc-cellar`, `scada-fuxa`) **with one change: `rio-cellar` boots a `cm-ferrofire` image and
runs `ferrofire field-device`.** The PLC program, the PLC's configs, and the FUXA project are
the `ci` ones, byte for byte, and tests fail if the variants differ in anything but the field
device.

| | |
|---|---|
| VMs | 5 |
| vCPUs | 7 |
| Memory | 8 GB |
| Images | The `ci` images, with `cm-ferrofire` in place of `cm-otsim` |
| Workflow | `phenix-ferrofire.yml` |
| Experiment | `cherrymountain-ferrofire` |

On the branch, you start it like the others:

```shell
docker exec phenix phenix workflow apply -b cherrymountain-ferrofire -c phenix-ferrofire.yml cherrymountain-brewery
```

**Nobody has published the `cm-ferrofire` image**, so build it from the branch's
`images/cm-ferrofire.yml` first. It uses the VLAN ids of `ci`, so stop the `ci` range before you
start this one.

## How it works

ferrofire has no phenix app, so plantgen writes the device's two files itself: a bennu
`config.xml` and a HELICS JSON. The device serves the same registers as ot-sim would, with
the same bytes, and sends writes to the federate as JSON.

**There's no `full` or `lite` ferrofire variant, and that's a limit, not an oversight.**
plantgen refuses what a ferrofire device can't serve the way ot-sim does: BACnet, DNP3,
telnet, and signed registers.

## What it's waiting on

- **A merge with `main`.** The branch starts from the `main` of November 30, 2026. It has none
  of the changes of December, and it conflicts with them.
- **A first boot.** A test on one machine runs the device with a HELICS broker and the real
  cellar federate: every register answers, and a setpoint written over Modbus moves the
  pressure of the tank. OpenPLC and FUXA haven't run against it, and nothing has booted on a
  phenix host.
- **A newer ferrofire.** The variant needs a change to ferrofire (a `<format>json</format>`
  element), and the upstream versions since v2026.12.18 have it. The branch is older than those,
  so its image still builds ferrofire from a commit: the build downloads a Rust toolchain, and
  removes it at the end.

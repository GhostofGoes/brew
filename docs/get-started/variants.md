---
description: The three sizes of the range (ci, lite, and full), what each one runs, what it needs from the host, and how to shrink full.
tags:
  - role:range-builder
  - component:phenix
---

# Pick a variant

A variant is one size of the range, and each variant is one phenix experiment.

| Variant | What it runs | Use it for |
|---|---|---|
| `ci` | The cellar only: one simulation node pair, one remote I/O, one PLC, one FUXA | A first boot, and a laptop |
| `lite` | The whole plant and its network, without the SOC and the vendor path | Process and network work |
| `full` | Everything, with Malcolm, Wazuh, a Kali Purple workstation, WireGuard, and Guacamole | Exercises with a blue team |

These are the sizes, straight from the topology files:

--8<-- "variants.md"

**Run only one variant at a time.** The variants use the same VLAN numbers, so minimega
refuses the second one. A stopped experiment of a different variant can stay around.

The rest of this guide uses tabs for commands that differ between variants. Pick yours once
and every page follows.

**`ferrofire` isn't another size.** It's `ci` with a different program in its remote I/O, so you
can compare the two. If you came to run the brewery, skip it. If you came to compare,
[The ferrofire variant](../range/ferrofire.md) has the differences, and this guide has its
commands.

## A larger size that doesn't start yet

`fleet` is planned: four breweries and a head office on a cluster of three nodes, joined by a VPN
over a mock internet. **You can't start it.** Parts of it exist, and you can run or check some of
them today. [The multi-site fleet](../multisite/index.md) has what they are.

## What the host needs

=== "ci"

    4 cores and 16 GB of memory. About 20 GB of disk: a 7 GB download, and room for the
    running VMs.

=== "ferrofire"

    The same as `ci`.

=== "lite"

    About 80 GB of memory, and about 150 GB of disk under `/phenix` if you keep every image.

=== "full"

    Sized for a host with 32 or more cores and 512 GB of memory, and about 150 GB free under
    `/phenix` for all the images and the running VMs.

## Running full on a smaller host

Most VMs of `full` sit idle, so its 68 vCPUs can be more than the host has. Its 160 GB of VM
memory can't. On a smaller host, lower the memory of the two large nodes. Give the new values
in MB to the apply in [Start the range](start.md) with `--set`, which changes no file:

```shell
docker exec phenix phenix workflow apply cherrymountain-brewery \
  --set 'spec.nodes[general.hostname=malcolm].hardware.memory=32768' \
  --set 'spec.nodes[general.hostname=soc-purple].hardware.memory=16384'
```

Give the same options in every later apply, because an apply without them goes back to the
files.

- `malcolm` has 49152. 24576 is the least that Malcolm supports, and the sensor then runs a
  smaller OpenSearch heap.
- `soc-purple` has 24576. To leave it out entirely, use
  `--set 'spec.nodes[general.hostname=soc-purple].general.do_not_boot=true'`. Then you don't
  need its image either ([Kali Purple](images.md#kali-purple-full-only)).

Next: [Prepare the host](host.md).

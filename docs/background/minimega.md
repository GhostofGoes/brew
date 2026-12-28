---
description: What minimega does underneath phenix in this range - the VMs, the VLANs, the in-guest agent, the tunnels - and the commands to know when phenix isn't enough.
tags:
  - role:range-builder
  - component:minimega
---

# minimega

[minimega](https://www.sandia.gov/minimega/) launches and manages the VMs and the virtual
network that [phenix](phenix.md) asks for. In this range you rarely talk to it directly. When
something's wrong underneath, you do.

## What it does here

- **Runs every node as a KVM VM**, as a snapshot of its image.
- **Builds the network** on an Open vSwitch bridge (`cherrymtn` for `full`), with one VLAN per
  zone.
- **Runs an agent in each guest** (`miniccc`), which is how files get in, commands get run,
  and SoH asks its questions. phenix calls this C2, and the boot order waits on it.
- **Opens the tunnels** behind every port forward, through that same agent.
- **Captures packets** at a VM's tap.

## Commands worth knowing

Run these in the minimega container on the phenix host.

| You want | Command |
|---|---|
| The VMs and their state | `vm info` |
| Whether a guest's agent has registered | `cc clients` |
| The host port of a forward | `cc tunnel list <vm>` |
| The VLAN names and ids | `vlans` |

**The host port of a forward is random** (50000 to 64999). `cc tunnel list` tells you what it
is, and so does `phenix vm forward list <experiment> <vm>` in the phenix container. The
tunneler on your own machine is the easier way in ([Connect](../get-started/connect.md)).

## Things that bite

- **Only one variant can run at a time.** They pin the same VLAN ids, and minimega refuses the
  second.
- **A tunnel is gone after a VM restart.** The range's phenix opens it again on the same host
  port ([phenix in the range](../range/phenix.md#reaching-a-service-in-a-vm)). Upstream phenix
  doesn't.
- **Forwards listen on every interface of the host.** Anyone who can reach the host can reach
  what's forwarded ([Operations](../range/operations.md#the-ranges-own-security)).

## Learn more

- [minimega](https://www.sandia.gov/minimega/) and
  [sandia-minimega/minimega](https://github.com/sandia-minimega/minimega)

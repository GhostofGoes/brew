---
description: Every node of the range by variant - zone, image, vCPUs, memory, and addresses - with a link to a page for each node.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
---

# Nodes

Every VM the range boots, by variant. **Click a node for its own page**, with its interfaces,
routes, and the files phenix injects into it.

--8<-- "variants.md"

=== "full"

    --8<-- "node-index-full.md"

=== "lite"

    --8<-- "node-index-lite.md"

=== "ci"

    --8<-- "node-index-ci.md"

=== "ferrofire"

    --8<-- "node-index-ferrofire.md"

## Download

The same list as data: [nodes.csv](../data/nodes.csv) and [nodes.json](../data/nodes.json). A
node that differs between variants has a row for each form.

## Things to know

- **MGMT (`172.16.0.0/16`) is the simulation network, not a part of the brewery.** The
  simulation's nodes and the field devices are on it, and it's out of bounds for players
  ([Rules of play](../../exercises/index.md#rules-of-play)).
- The zone is the node's `zone` label in the topology. [Network](../../range/network.md) says
  what each zone is for.
- Sizes are what the topology asks for. [Operations](../../range/operations.md#host-fit) has
  what that adds up to on a host.
- The sites of the fleet aren't in this table. Each one has its nodes on its own page, with links
  to the pages here: [Front Range](../../multisite/front-range.md#the-nodes),
  [Eastern Plains](../../multisite/eastern-plains.md#the-nodes),
  [Colorado Springs](../../multisite/colorado-springs.md#the-nodes), and
  [Fort Collins](../../multisite/fort-collins.md#the-nodes).

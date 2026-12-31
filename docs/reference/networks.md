---
description: Every VLAN of the range with its ID, subnet, and nodes, plus network diagrams generated from the topology where each node links to its page.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
---

# Networks

The VLANs, subnets, and who's on them. [Network](../range/network.md) explains the design:
the zones, the conduit matrix, and why the field networks aren't routed.

**The diagrams on this page are drawn from the topology files when the site builds.** Click a
node in one to open its page.

## VLANs

=== "full"

    --8<-- "networks-full.md"

=== "lite"

    --8<-- "networks-lite.md"

=== "ci"

    --8<-- "networks-ci.md"

=== "ferrofire"

    --8<-- "networks-ferrofire.md"

The VLAN IDs are the ones in the workflow files. phenix maps the names to these numbers on the
host's bridge. The sites of the fleet aren't in these tables. Each one has its networks on its own
page, with a diagram of the whole site: [Front Range](../multisite/front-range.md#the-networks),
[Eastern Plains](../multisite/eastern-plains.md#the-networks),
[Colorado Springs](../multisite/colorado-springs.md#the-networks), and
[Fort Collins](../multisite/fort-collins.md#the-networks).

## What joins the networks

This is `full`: every node with a foot in two or more networks, and the networks it joins.
Every other node hangs off one of these VLANs. The simulation's own networks (MGMT and
MIRROR) are left out.

--8<-- "network-backbone-full.md"

`lite` has the same backbone. `ci` and `ferrofire` are one PLC between CTRL and FIELD-CEL.

**Nothing routes into a field network.** Each PLC has an interface on CTRL and one on its own
FIELD VLAN, and `rtu-der` sits the same way between DERLINK and FIELD-PWR.

## One diagram per VLAN

These are `full`.

--8<-- "network-vlans-full.md"

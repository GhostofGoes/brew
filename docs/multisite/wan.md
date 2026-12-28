---
description: The fleet's WAN - a mock internet of five BGP networks, a route-based IPsec VPN with BGP and BFD inside, what fails over and how fast, and what's proven.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - role:blue-team
  - component:vyos
  - zone:wan
  - zone:inet
  - protocol:bgp
  - protocol:ipsec
---

# The WAN

The sites reach each other over an internet that can fail in the ways a real one does: a carrier,
four ISPs that have opinions about each other's routes, and a VPN on top that has to survive
them. All of it is VyOS routers, and all of it comes from one file, `topology/wan/wan.yaml`.

**The ten routers have never run together on VMs.** The whole layout ran in network namespaces,
and four of the routers ran on VyOS under phenix in CI. [What isn't
proven](#what-isnt-proven-on-vms) has the line between the two.

## The mock internet

```mermaid
flowchart TB
  CBS["cb-south<br/>AS 64496"]
  CBW["cb-west<br/>AS 64496"]
  INET["inet<br/>198.18.110.11"]
  SC["shadecast<br/>AS 64500"]
  TW["tumbleweed<br/>AS 64501"]
  MM["marmot<br/>AS 64502"]
  BC["bristlecone<br/>AS 64503"]
  FC["fc-fw-edge"]
  FR["fr-fw-edge<br/>AS 64505"]
  EP["ep-fw-edge"]
  CS["cs-fw-edge"]
  CBS ---|iBGP| CBW
  CBW --- INET
  CBW -->|customer| SC
  CBW -->|customer| TW
  CBS -->|customer| BC
  SC <-.->|peer| TW
  TW -->|customer| MM
  SC -->|"BGP, BFD"| FR
  TW -->|"BGP, BFD"| FR
  SC --> FC
  MM --> FC
  TW --> EP
  SC --> EP
  BC --> CS
```

An arrow points from a provider to its customer. The arrows with no label are the uplinks of the
sites, which run no BGP with their ISP.

| Network | AS | What it is | What it announces | Router |
|---|---:|---|---|---|
| Continental Backbone | 64496 | The transit carrier, with two routers | `198.18.0.0/24`, `198.18.110.0/24` | `cb-west` (Denver), `cb-south` (Colorado Springs) |
| ShadeCast Cable | 64500 | The cable ISP of the Front Range. It's the ISP of the single brewery too | `203.0.113.0/24` | `shadecast` |
| Tumbleweed Fiber | 64501 | A fiber ISP, and a peer of ShadeCast | `198.18.101.0/24` | `tumbleweed` |
| Marmot Wireless | 64502 | A small wireless ISP, a customer of Tumbleweed | `198.18.102.0/24` | `marmot` |
| Bristlecone Broadband | 64503 | An access ISP in Colorado Springs, which reaches the others only through the carrier | `198.18.103.0/24` | `bristlecone` |
| CherryMountain Brewing | 64505 | The head office, with two ISPs | `198.18.105.0/24` | `fr-fw-edge` |

Every address and AS number in the table is from a range that's reserved for documentation or
testing.

The ISPs follow the rules that real ones do. An ISP prefers a customer's route to a peer's, and
a peer's to a provider's. It tells its peers and providers only about itself and its customers.
From the head office, it takes the one prefix that the head office owns. It takes no private
address space from anybody.

**From another network, an ISP takes any public prefix up to a /24**, whoever it belongs to. That
hole is on purpose, because it's how a hijack works. In the lab, Bristlecone announced the head
office's prefix. The carrier believed the shorter path, and Colorado Springs lost the head
office. ShadeCast and Tumbleweed kept their customer's route, so the other two sites didn't
notice.

The BGP timers are short: a keepalive every 3 seconds and a hold time of 9. Real routers ship
with 60 and 180, and with those, a fault in the middle of the internet would cost a site three
minutes instead of nine seconds. An exercise can lengthen them on purpose.

`inet` is one host that stands for the public internet. It answers a ping. It has no web,
mail, time, or name service yet.

## The VPN

Each site has a tunnel to the head office for each of its uplinks, five in all:

| Tunnel | From | Over | Role |
|---|---|---|---|
| `fc-a` | Fort Collins | ShadeCast | Primary |
| `fc-b` | Fort Collins | Marmot | Backup |
| `ep-a` | Eastern Plains | Tumbleweed | Primary |
| `ep-b` | Eastern Plains | ShadeCast | Backup |
| `cs-a` | Colorado Springs | Bristlecone | The only one |

A tunnel is route-based IPsec: IKEv2 with AES-256, SHA-256, and Diffie-Hellman group 14, on a VTI
that BGP and BFD run through. Each site has an AS of its own in there (65020 for `fc`, 65030 for
`ep`, 65040 for `cs`), and the primary tunnel wins by local preference at both ends.

- **The head office has one endpoint, `198.18.105.1`, in its own prefix.** Both of its ISPs
  announce that prefix. So when the head office loses one, the internet reroutes under the
  tunnels, and no tunnel has to move.
- **A site's tunnel is tied to its uplink.** A rule sends the tunnel's packets to a routing table
  that holds that uplink and nothing else. A backup that slips onto the primary uplink isn't a
  backup.
- **Only the site opens a tunnel.** The head office answers. That keeps one IKE security
  association for each tunnel. With both ends opening them, one tunnel in CI had 17 after the
  head office's edge crashed.
- **A private address never leaves in the clear.** While a tunnel is down, the edge drops what
  was meant for it, and doesn't send it out of an uplink.
- **Site-to-site traffic goes through the head office**, which decides whether to forward it. In
  the fleet it doesn't ([Between the sites](architecture.md#between-the-sites)).
- The VTI's MTU is 1400, with the TCP segment size clamped to it, so a full packet still fits in
  ESP.

These are the blocks that each end announces:

| Site | Announces into the VPN |
|---|---|
| `fr` | `10.10.0.0/16`, `10.20.0.0/16`, `10.30.0.0/16`, `10.40.0.0/16` |
| `fc` | `10.11.0.0/16`, `10.21.0.0/16` |
| `ep` | `10.12.0.0/16`, `10.22.0.0/16`, `10.32.0.0/16`, `10.42.0.0/16` |
| `cs` | `192.168.10.0/24`, `192.168.20.0/24`, `192.168.30.0/24` |

WireGuard works too: set `vpn.kind` to `wireguard` in `wan.yaml`. It passed the same checks and
it's simpler. IPsec is what the integrator of a brewery group would install, and it gives a
defender IKE and ESP to look at.
[The plan](PLANS.md#45-the-vpn) has the comparison and the finding behind each point above.

## What fails over, and how fast

The worst faults are the silent ones, where the link stays up and the packets disappear. BFD
sends once a second, and three misses mean the path is dead. So **three seconds is what a fault
next to a site should cost**, and in CI it cost that or a little less.

The VyOS column is
[run 9](https://github.com/GhostofGoes/brew/actions/runs/51912233696) in CI, on 2026-12-26: IPsec,
only the site opens the tunnels, and 1 vCPU for a router, as in the range. The lab is the whole
WAN in namespaces, with WireGuard, a BFD interval of 300 ms, and default routes at the sites that
don't move. Both are the longest run of lost pings from a site to the head office.

| Fault | What happens | VyOS, four routers | Lab, ten routers |
|---|---|---:|---:|
| A site's first uplink goes silent | The tunnel's traffic and the site's default route move to the second uplink | 2.4 s | 0.8 to 0.9 s |
| The head office's ShadeCast link goes silent | ShadeCast reaches the head office through Tumbleweed. Until it does, `fc` uses its backup tunnel. No tunnel changes its uplink | 2.4 to 2.6 s, six times | 0.6 to 1.0 s |
| Either one is repaired | Everything moves back | None | None |
| All of ShadeCast fails while the carrier routes to the head office through it | `cs` has no part in the fault and no BFD session near it. It waits for the carrier's BGP hold time | Not run | 8.8 to 9.8 s |
| The head office's edge restarts | The sites open their tunnels again | 71.2 s | Not run |
| The head office's edge crashes | The site's IKE gives the dead peer up after three tries, about 24 s, and starts over | 61.4 s | Not run |

Most of the last two is the router booting. They're one try each.

- **After 200 seconds of silence** on its first uplink, the site had given the tunnel up. It was
  back on it 10 seconds after the repair.
- **`cs` has one uplink and nothing to fail over to.** When Bristlecone is down, so is the site.
- **A connection that's open when the default route moves can't survive it.** Its translated
  source address belongs to the dead uplink. The test in CI opened a new connection, and that one
  worked.
- **An ISP that loses its own way out takes its default route back** from the head office. With
  the link between the two ISPs silent, both default routes were gone 20 seconds later, and back
  10 seconds after the repair.

The [spike's README](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md#result-on-vyos)
has every run, and [Break it on purpose](run.md#break-it-on-purpose) has these faults as SCORCH
runs, which nobody has run.

## What the edges filter

Whoever owns a site's edge has a BGP session into the head office. So the edges don't believe
what arrives:

| Filter | Where | What it does |
|---|---|---|
| Routes | The head office, for each site | Takes only that site's own blocks. An edge that announces another site's network, or a piece of the head office's own, is ignored |
| Sources | The head office, for each tunnel (rules 100 to 104) | Drops and logs a packet whose source isn't in that site's blocks. Without it, a site could send one-way UDP, such as syslog, in another site's name |
| The ISP links | Each edge (rules 300 to 399) | Covers the packets that are addressed to the router itself. Takes the answers to what it sent, ICMP, and IKE and ESP from the far end of its tunnels. The head office's also takes BGP and BFD from the ISP. Drops and logs the rest |

All three ran on the VyOS routers in CI, against the packets that they're there to stop. The
filter on the ISP links is for IPv4, and those links have no IPv6 address.

**None of these is a zone firewall.** In the `wan` variant, an edge forwards whatever its routes
allow. The rulesets between zones, and the one for what a tunnel delivers, come with a site's
scenario ([Between the sites](architecture.md#between-the-sites)).

Private addresses leave as one public address: `198.18.105.2` at the head office, through either
ISP, and the uplink's own address at a site.

## The wan variant and its generator

`tools/wangen` reads `wan.yaml`, checks that it makes sense, and writes the three files of the
`wan` variant:

| File | What's in it |
|---|---|
| `topology/phenix-configs/topology-wan.yml` | Ten routers and five hosts |
| `topology/phenix-configs/scenario-wan.yml` | The BGP and the VyOS commands of each router, the state-of-health tests, and a SCORCH run for each of four faults |
| `topology/phenix-wan.yml` | The workflow, with a VLAN ID for each link |

The hosts are stand-ins. Each site is one LAN with one host behind its edge, which is enough to
ask whether the WAN works. **The edges are the real thing**: a site's scenario takes the same
blocks from the same generator, with its own networks behind them.

wangen refuses a file that would give a dead tunnel or a route to nowhere, and says which entry
is wrong. The keys of the tunnels are placeholders that it derives from their names, so they're
public in the repository.
[Change the WAN](run.md#change-the-wan) says how to edit it, and
[wangen's README](https://github.com/GhostofGoes/brew/blob/main/tools/wangen/README.md) has what
each key holds.

=== "Nodes"

    --8<-- "nodes-wan.md"

=== "Networks"

    --8<-- "networks-wan.md"

## What isn't proven on VMs

| Where it ran | What | Result |
|---|---|---|
| Network namespaces on one machine | All ten routers with FRR, and the five tunnels with WireGuard | 30 of 30 checks |
| VyOS routers under phenix, in CI | ShadeCast, Tumbleweed, the head office's edge, and the edge of `fc`, with IPsec and with WireGuard | 64 of 64 checks in each of the three jobs |
| A phenix dry run, which starts no VM | The `wan` variant | phenix took it, and every app ran |
| VMs | The `wan` variant | **Nobody has run it** |

So these are open:

- The carrier, Marmot, Bristlecone, and the edges of `ep` and `cs` on VyOS. With them, the
  nine-second outage and the hijack.
- The state-of-health tests and the SCORCH runs of the variant.
- An edge with the WAN side and the zone rules of a site at once.
- More than one cluster node. A tunnel's packets are already full size, so a path between nodes
  that's short of room drops exactly those, while small pings get through.
- Delay and loss on the links. No link has any yet.

The routers also need a change to phenix that's still a draft
([sceptre-phenix PR 27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)). Without it, they
boot with addresses and nothing else. [Part D](run.md#d-the-whole-wan-as-a-phenix-variant-wan) has
the steps for whoever goes first. For the fleet as a whole, see
[What exists, and what doesn't](index.md#what-exists-and-what-doesnt).

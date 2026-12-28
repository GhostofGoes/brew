# wangen

wangen reads `topology/wan/wan.yaml`, the description of the mock internet and of the
company's WAN ([PLANS.md §4](../../docs/multisite/PLANS.md#4-the-choices)). The
tool uses Pydantic to make sure that the description is valid. Then it writes
the phenix files of the `wan` variant. A variant is one version of the
topology.

The outputs are committed files, and `--check` fails when they are stale. An
output is stale when a new generation gives a different file.

The files of the four sites follow `wan.yaml` too, and other tools write them. After a
change to `wan.yaml`, run all the commands of
[Regenerate and test](../../docs/development/regenerate.md) in their order.

```shell
cd tools/wangen
python -m wangen            # write the three files
python -m wangen --check    # fail if a committed file is stale
python -m pytest            # unit and consistency tests
```

The tool needs Python 3.12 or later, `pydantic` 2.7 or later, and `pyyaml`.

## Outputs

Paths are relative to the repository root.

| File | What it holds |
|---|---|
| `topology/phenix-configs/topology-wan.yml` | Ten VyOS routers and five hosts: 15 VMs, 15 vCPUs, and 25 GB. The interfaces of a router are in the order of its links in `wan.yaml` |
| `topology/phenix-configs/scenario-wan.yml` | The `bgp` block and the `config` list of each router for the phenix `vrouter` app. Also the SoH (state of health) tests, and one SCORCH run for each fault. The site hosts ping. The edges show both default routes of the head office and the BGP session in each tunnel, because a ping also gets through when one of the paths is down |
| `topology/phenix-wan.yml` | The workflow, with a VLAN ID for each of the 18 aliases |

## What wan.yaml holds

| Key | What it holds |
|---|---|
| `routers` | One VyOS router for each entry, with its BGP AS and the prefixes that it announces. The routers are two of the transit carrier, four ISPs, the edge of the head office, and the edges of three sites |
| `links` | The point-to-point links, and how the first router sees the second: `customer`, `peer`, `provider`, `ibgp`, or `static` |
| `lans` | One LAN with one host behind each edge, and one host on the internet. The VLAN of a site LAN is a zone of that site in the plan of the fleet |
| `tunnels` | One tunnel from an uplink of a site to the head office. A site with two ISPs has two tunnels |
| `site_blocks` | The private address blocks of each site |
| `vpn` | The type of tunnel (`vti` for route-based IPsec, or `wireguard`), the public endpoint of the head office, and which end opens the IPsec tunnels. Also how long IKE sends a request again before it gives a silent peer up |
| `head_office` | The edge router of the head office, its public prefix, and the address that its private addresses get on the internet |
| `timers` | The BGP keepalive and hold times, and the BFD interval |

`model.check` refuses an entry that does not fit the others, and the message
names the entry. For example, it refuses a tunnel through an ISP that has no
link to the site, two tunnels on one network, and an address block that two
sites have.

## What a configuration list holds

`wangen/vyos.py` writes one list of VyOS `set` commands for each router.
`wangen/bgp.py` splits the list for the `vrouter` app. BGP, the BFD profile,
the prefix lists, the community lists, and the route maps become the `bgp`
block of the router. The other commands stay a `config` list. phenix writes
the block as the same commands before the lines of the list, in the script
that the router runs at first boot. The router commits both at once. Both
keys need the `vrouter` app of
[GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27).
The commands hold what the `vrouter` app does not write from the topology:

- An ISP or a transit router: BGP with the customer, peer, and provider rules.
  An ISP sends the head office a default route only while the ISP holds a
  prefix of its own providers.
- The head office: its public prefix to two ISPs, and a tunnel to each uplink
  of each site. It takes a default route and the public routes from each ISP. It accepts from a site only the
  routes of that site. It drops and logs a packet from a tunnel whose source is
  not in the blocks of that site. Its private addresses go to the internet as
  one address of its own prefix, through either ISP.
- A site: a tunnel for each uplink, tied to that uplink, with BGP and BFD
  inside. A second rule drops a packet of a tunnel that cannot use its uplink. The default route of each uplink stays only while the gateway of the
  uplink answers a ping. The private addresses of the site go to the internet
  as the address of the uplink.
- Each edge: discard routes, so that a private address never leaves an uplink
  outside a tunnel.
- Each edge: a filter for the packets that come in on an ISP link and are
  addressed to the edge itself. It accepts the answers to what the edge sent,
  ICMP, and IKE and ESP from the far ends of its tunnels. For `wireguard`, it
  accepts the ports of the tunnels in place of IKE and ESP. On a link with BGP
  and BFD, it accepts those two from the address of the ISP. It drops and logs
  all other packets. The filter is for IPv4. The ISP links have no IPv6 address.

## What ran, and where

| What | Where it ran |
|---|---|
| The lists without these four items (the source filter, NAT, the failover routes, and the conditional default route) | On four VyOS routers in CI, for both types of tunnel. A test makes sure that the generator writes the same lists as that spike ([spikes/wan-bgp](../../spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers)) |
| The lists with those four items, and with the routes of each ISP at the head office | On the same four routers in CI. In run 38, each of the three jobs passed 53 of 53 checks ([spikes/wan-bgp](../../spikes/wan-bgp/README.md#findings-on-vyos), findings V9 to V11) |
| The same commands as a `bgp` block and a shorter `config` list | On the same four routers in CI. In run 43, the jobs compared what phenix rendered from the block with the generator's commands, and each router had each command after the commit ([PLANS.md 7.3.1](../../docs/multisite/PLANS.md#731-a-bgp-block-for-the-vrouter-app)) |
| The filter on the ISP links | On the edges of the head office and of the site in CI, with the phenix of the range and 1 vCPU for a router. In each of the three jobs, 64 of 64 checks passed ([spikes/wan-bgp](../../spikes/wan-bgp/README.md#findings-on-vyos), finding V13) |
| The ten routers of the `wan` variant | Not run. The variant needs a phenix host or the cluster ([Run the parts of the fleet](../../docs/multisite/run.md#d-the-whole-wan-as-a-phenix-variant-wan)) |

The keys of the tunnels come from a fixed text and the name of the tunnel
(`wangen/keys.py`): the pre-shared keys in `scenario-wan.yml`, and the key
pairs when `vpn.kind` is `wireguard`. They are placeholders for a closed range,
and they are not secrets.

## The edge of a site of the fleet

In the `wan` variant, one LAN with one host stands for each site. The
scenario of a site (`topology/phenix-configs/scenario-site-<code>.yml`) has the real
networks behind the same edge. netcheck takes the `bgp` block and the
`config` list of the edge from this generator
([netcheck README](../netcheck/README.md#the-wan-side-of-the-edge)). Two
parameters of `vyos.commands` and `vyos.metadata` are for that use:

| Parameter | What it does |
|---|---|
| `source` | The address that the packets of the edge itself carry into a tunnel. Without it, the address is that of the edge on the LAN of `wan.yaml` |
| `tunnel_ruleset_name` | For each tunnel, one rule of the forward chain sends the packets of the tunnel to the ruleset of this name. The lists do not define the ruleset. The `acl` block of the same router defines it |

The files of the `wan` variant use neither parameter, and they did not
change. No VyOS router committed the rules of `tunnel_ruleset_name` yet.

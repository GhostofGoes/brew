---
description: How to run the parts of the multi-site fleet that exist - the WAN in network namespaces, its core on VyOS, the four sites' files, and the wan variant.
tags:
  - role:range-builder
  - role:developer
  - component:vyos
  - component:phenix
  - zone:wan
  - protocol:bgp
  - protocol:ipsec
---

# Run the parts of the fleet

**There's no `phenix-fleet.yml`, so there's no fleet to start.** There are four parts that you
can run or check today, and this page has the steps for each. [How the fleet is planned to
start](#how-the-fleet-is-planned-to-start) says what's between here and the whole thing.

| Part | What it runs | You need | Time |
|---|---|---|---|
| [A](#a-the-whole-wan-on-one-linux-host) | The whole WAN as network namespaces: ten routers and a host at each site | One Linux host and root. No phenix, no VMs | 10 min |
| [B](#b-the-wans-core-on-vyos-routers-under-phenix) | The core of the WAN on four VyOS routers, under phenix and minimega | GitHub Actions on this repository | 50 to 70 min |
| [C](#c-the-four-sites-as-phenix-topology-files) | The four sites as generated phenix files, checked offline | Python | 2 min |
| [D](#d-the-whole-wan-as-a-phenix-variant-wan) | The whole WAN as a phenix variant: ten VyOS routers and five hosts. **Nobody has run this one** | A phenix host with the draft `vrouter` change, and two images | Not measured |

## A. The whole WAN on one Linux host

This is the lab of the
[wan-bgp spike](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md): the
transit carrier, four ISPs, the head office on two of those ISPs, three site edges, the five
tunnels with BGP and BFD inside, and one host behind each edge. Every router is a network
namespace with its own FRR. The tunnels are WireGuard here. The plan for the range is
route-based IPsec, and part B runs that.

**Use a host or a container whose own FRR you don't need.** The lab stays inside its own
namespaces, but it writes the FRR files of each router under `/etc/frr/<router>` and
`/var/run/frr/<router>`, and removes them at teardown.

1. Install what it needs (Ubuntu 24.04, or another system with Python 3.12 or later). The
   Python packages go into an environment of their own, because Ubuntu doesn't let pip change
   the system's Python, and its own `python3-pydantic` is too old:

    ```shell
    sudo apt-get install iproute2 frr wireguard-tools wireguard-go nftables traceroute iputils-ping python3-venv
    python3 -m venv ~/brew-venv
    ~/brew-venv/bin/pip install 'pydantic>=2.10' pyyaml
    ```

2. Run the lab from a checkout of the repository. It builds the lab, runs its checks and its
   faults, and takes it down again. That's about six minutes, and a `PASS` or `FAIL` for each
   of its 30 checks:

    ```shell
    cd spikes/wan-bgp
    sudo -E ~/brew-venv/bin/python netns_lab.py
    ```

3. To look around in it, keep it up:

    ```shell
    sudo -E ~/brew-venv/bin/python netns_lab.py --keep          # with the checks
    sudo -E ~/brew-venv/bin/python netns_lab.py --up-only       # without them
    ```

    | To see | Run |
    |---|---|
    | The routers and hosts | `sudo ip netns list` |
    | The BGP sessions of the head office | `sudo ip netns exec fr-fw-edge vtysh -N fr-fw-edge -c 'show bgp ipv4 unicast summary'` |
    | The routes of a site through its tunnels | `sudo ip netns exec fc-fw-edge vtysh -N fc-fw-edge -c 'show ip route bgp'` |
    | One of a site's tunnels (`wgs-fc-a` is the primary, `wgs-fc-b` the backup). With `wireguard-go`, `wg show` alone lists every tunnel of the lab | `sudo ip netns exec fc-fw-edge wg show wgs-fc-a` |
    | A host at Fort Collins reaching the head office | `sudo ip netns exec fc-historian ping -c 3 10.20.30.11` |
    | The path between two sites, through the head office | `sudo ip netns exec fc-historian traceroute -n 192.168.20.11` |

4. Take it down:

    ```shell
    sudo -E ~/brew-venv/bin/python netns_lab.py --down
    ```

A run writes `summary.md` under `evidence/wan-bgp-netns`, with the configuration and the final
tables of each router beside it. Set `CM_EVIDENCE_DIR` to write somewhere else.
`~/brew-venv/bin/python vyos_sketch.py` writes the same WAN as VyOS commands in `vyos-sketch/`,
one file per router.

## B. The WAN's core on VyOS routers under phenix

Four VyOS routers and two hosts boot under phenix and minimega: two ISPs, the edge of the head
office, and the Fort Collins edge. At first boot, each router takes its BGP and BFD from the
`bgp` block of phenix's `vrouter` app, and its tunnels from that app's `config` list. Both keys
need a change to phenix that's still a draft
([sceptre-phenix PR 27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)).

It runs in GitHub Actions, as the `wan-bgp-vyos` job of the
[Spikes workflow](https://github.com/GhostofGoes/brew/blob/main/.github/workflows/spikes.yml).
The job builds the VyOS image, patches phenix, boots the routers, and runs its checks, through
the faults and through a restart and a crash of the head office's edge. It has three parts: one
builds the tunnels with WireGuard, and two with route-based IPsec (only the site opens the
tunnels, or both ends do). They upload `evidence-wan-bgp-vyos-wireguard`,
`evidence-wan-bgp-vyos-vti`, and `evidence-wan-bgp-vyos-vti-both`.

To run it, start the workflow by hand with its input `spikes` set to `wan-bgp-vyos`, and leave
the other inputs alone. A run takes about 50 minutes when the month's VyOS image is in the
cache, and about 70 when the workflow has to build it.

| Run | Result |
|---|---|
| [Run 42](https://github.com/GhostofGoes/sceptre-phenix-topologies/actions/runs/45397506760), in the repository this one came from | 56 of 56 checks in each part |
| [Run 43](https://github.com/GhostofGoes/sceptre-phenix-topologies/actions/runs/46053310679), the first with the `bgp` block | Passed |
| [Run 9](https://github.com/GhostofGoes/brew/actions/runs/51912233696) in this repository, 2026-12-26 | 64 of 64 checks in each part |

- **The job can stop at its patch.** It builds the phenix that the range runs on, the fork's
  branch `brew`, with the change as a patch, and that branch moves. When the patch no longer
  applies, the
  [spike's README](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md#steps-1)
  says what to do.
- **Nobody has tried a run on another phenix host.** The steps of the job are the recipe:
  [`.github/actions/cm-lab`](https://github.com/GhostofGoes/brew/tree/main/.github/actions/cm-lab)
  prepares the host, `spikes/wan-bgp/patches/vrouter-bgp.brew.patch` goes onto phenix, and
  `sudo -E python vyos_ci.py` in `spikes/wan-bgp` runs the experiment `spike-wan-bgp`.

The spike's README has
[the results of each run](https://github.com/GhostofGoes/brew/blob/main/spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers).

## C. The four sites as phenix topology files

The generators write a set of phenix files for each site, from the single-site plant
(`topology/plant/plant.yaml`) and a short description of each site
(`topology/plant/sites.yaml`). The files are committed, so there's nothing to do to get them.
[How a site is made](sites.md#how-a-site-is-made) says what each one is.

To make them again and check them, run these from the repository root. They need Python 3.12 or
later with `pydantic` 2.10 or later and `pyyaml`, and the environment of part A has both:

```shell
. ~/brew-venv/bin/activate
(cd topology/tools/plantgen && python -m plantgen)            # the files of each site, and its topology and workflow
python topology/fuxa/build_project.py --all                   # the FUXA projects, with those of each site
python sync.py                                                # the scenario and the injected files of each site
(cd tools/netcheck && python -m netcheck --site fc)           # check one site: fr, ep, cs, or fc
```

That's enough after a change of `sites.yaml`. After a change of any other source, `plant.yaml`
or `topology/wan/wan.yaml` for example, use the longer list in
[Regenerate and test](../development/regenerate.md).

**Don't apply a site's workflow yet.** No site has started, and
[some parts are missing or haven't run](sites.md#what-hasnt-run).

netcheck prints what no firewall separates at a site.
[Fort Collins](fort-collins.md#the-flat-plant-network) and
[Colorado Springs](colorado-springs.md#the-flat-plant-network) have one flat plant network, so
their PLCs, operator stations, and SCADA host reach each other with no firewall in between.
That's on purpose: a brewpub looks like that, and so does a brewery that a competitor built.

## D. The whole WAN as a phenix variant (`wan`)

The `wan` variant is the mock internet and the company's WAN, with no plant: the transit
carrier's two routers, four ISPs, the edge of the head office, the edges of the three other
sites, a host behind each edge, and one host on the internet. That's 15 VMs, 15 vCPUs, and
25 GB.

**Nobody has run this variant.** Its files are generated and tested offline. The four routers
of part B commit the lists of the same generator in CI, the filter on an edge's ISP links
included, and passed every check there. The other six routers, the transit carrier's two among
them, and the state-of-health tests are unproven on VMs. The first run is stage 2 of
[the plan](PLANS.md#8-stages).

Before you start, make sure that the phenix host has:

- **A phenix that accepts the `bgp` block and the `config` list of the `vrouter` app for VyOS.**
  That's the draft [sceptre-phenix PR 27](https://github.com/GhostofGoes/sceptre-phenix/pull/27).
  Without it, the routers boot with addresses only, and no state-of-health test passes.
- **The images** `vyos.qc2` and `cm-svc.qc2` in `/phenix/images`
  ([Get the images](../get-started/images.md)).
- **No other variant in the `running` state.** The `wan` variant uses the fleet's VLAN IDs, 100
  to 599.

1. On the phenix host, check the workflow without starting anything:

    ```shell
    T=cherrymountain-brewery    # phenix looks the name up under /phenix/topologies
    docker exec phenix phenix workflow apply -n -b cherrymountain-wan -c phenix-wan.yml $T
    ```

2. Start the variant. The experiment is `cherrymountain-wan`, on the bridge `cherrymtn-wan`:

    ```shell
    docker exec phenix phenix workflow apply -b cherrymountain-wan -c phenix-wan.yml $T
    ```

3. Make sure that the VMs run:

    ```shell
    docker exec phenix phenix vm info cherrymountain-wan
    ```

4. Open the state-of-health page at `http://<host>:3000/soh/cherrymountain-wan`. The tests
   start five minutes after the start. Each of the four site hosts pings through the VPN, and
   pings `inet`, the host on the internet. The head office's edge must have the default route of
   each of its two ISPs, and the edge of every other site a BGP session in each of its tunnels.

5. To look inside a router, open its console in the phenix UI and
   [log in as `vyos`](../get-started/connect.md#console-logins):

    | To see | Command in the router |
    |---|---|
    | The BGP sessions | `vtysh -c 'show bgp ipv4 unicast summary'` |
    | The IPsec tunnels | `sudo swanctl --list-sas` |
    | The default routes of a site, one for each uplink | `ip -4 route show default` |
    | The packets that an edge's filter dropped. Rules 100 to 104 are the head office's source filter, and rule 399 is the filter on the ISP links | `sudo journalctl -k \| grep -e ipv4-FWD-filter -e ipv4-INP-filter` |

### Change the WAN

Edit `topology/wan/wan.yaml`. Then run the commands of
[Regenerate and test](../development/regenerate.md) in the Python environment of
[part C](#c-the-four-sites-as-phenix-topology-files), because the four sites' files follow this
file too, and apply the workflow again. `vpn.kind` picks route-based IPsec (`vti`) or
WireGuard, and `vpn.hub_opens` picks which end opens the IPsec tunnels.

### Break it on purpose

The scenario has a SCORCH run for each fault. A run makes the fault, waits 20 seconds, checks
where the traffic goes, repairs the fault, waits 90 seconds, and checks that it came back. At
each stage, every site host must reach the head office's host and the host on the internet.

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-wan --run 0
```

| Run | Name | What it does |
|---:|---|---|
| 0 | `site-uplink-silent` | ShadeCast drops every packet on its link to Fort Collins. The site's tunnel and default route move to the second uplink, and come back after the repair |
| 1 | `head-office-uplink-silent` | ShadeCast drops every packet on its link to the head office. The head office keeps one default route, and the site keeps its first tunnel |
| 2 | `isp-loses-transit` | The transit carrier drops every packet on its link to ShadeCast, and ShadeCast takes its default route back from the head office. The run doesn't ask the sites for the internet during this one: Fort Collins keeps the default route through ShadeCast, because the gateway still answers |
| 3 | `head-office-restart` | The head office's edge restarts. After eight minutes it must have both default routes, and every site host must reach the head office |

**Nobody has run these on VMs yet.** Part B runs the first, the second, and the fourth fault on
four routers.

A run repairs its own fault, also when it fails or you cancel it. If phenix itself stopped
during one of the runs 0 to 2, or the page of the run says that its cleanup failed, run the
cleanup stage alone:

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-wan --run 0 --cleanup
```

## How the fleet is planned to start

None of this works yet. It's here so you know what a start will take.
[The plan](PLANS.md#8-stages) has the stages.

| Before the fleet can start | State |
|---|---|
| The first run of the single site on a phenix host (stage 0) | Not done. [Start with `ci`](../get-started/start.md) |
| A cluster of three minimega nodes, where a full-size packet gets from one node to another on the fleet's bridge (stage C) | Not run. The test is a ping of 1472 bytes that may not be fragmented, after `phenix doctor` passes its bridge-trunk check on each node |
| A phenix that accepts the `bgp` block and the `config` list of the `vrouter` app | A draft pull request |
| A `wan` variant: the mock internet and the four site edges, 15 VMs (stage 2) | Built, and not run on VMs. That's [part D](#d-the-whole-wan-as-a-phenix-variant-wan) |
| The site files (stage 3) | Built and checked offline. That's [part C](#c-the-four-sites-as-phenix-topology-files). No site has started |
| The app's change for the sites, and the sensor image (stages 3 and 4) | Built and tested offline. The app hasn't run for a site on VMs. A build of the image booted in CI, without its first-boot files |
| The `fleet` workflow, the head office's services, and the firewall rules between sites, other than those of the sensors (stage 4) | Not built |

Once those exist, you'll start the fleet on the cluster's head node, and it takes more than the
one `workflow apply` of the other variants. The apply only stores the experiment, then phenix's
scheduler picks a node for each VM, and then you start it.
[The plan has the commands](PLANS.md#how-the-fleet-starts).

- The experiment will be `cherrymountain-fleet`, on the bridge `cherrymtn-fleet`: 136 VMs, 195
  vCPUs, and 394 GB, on three nodes of 48 cores and 512 GB.
- The workflow will set `deployMode: all`, so that the head node can run VMs too. The scheduler
  gives it none today, and what to do about that is
  [an open decision](PLANS.md#the-head-node-gets-no-vm-from-the-scheduler).
- The fleet will use VLAN IDs 100 to 599, so no other variant can run at the same time.

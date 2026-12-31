# netcheck

A static check of the CherryMountain Brewery network. It reads the topology
(with `includeTopologies`), the scenario (with `fromScenario`), and the
workflow of the full and lite variants (and, for the address, workflow,
boot-order, and inject checks, of the two cellar slices, ci and ferrofire), and checks
them against the DESIGN.md
IP plan (section 10.2), conduit matrix (section 10.3), and node inventory
(section 11). It checks each [site of the fleet](#a-site-of-the-fleet) too. It needs
no VM: it traces packets through the static routes, NAT, IPsec, and the vrouter
rulesets the way phenix renders them.

```shell
python tools/netcheck/run_netcheck.py          # from the repository root
python -m netcheck --variant lite              # from tools/netcheck/, or after pip install .
python -m netcheck --site fc                   # one site of the fleet: fr, ep, cs, or fc
(cd tools/netcheck && python -m pytest)        # the tests, some minutes
```

A prek hook runs it on every `prek run --all-files`, so CI fails on a finding.
The exit status is 1 when any check reports an error. Notes (for example, a
generated app block that plantgen has not emitted yet) are printed and do not
fail; `-q` hides them.

## What it checks

| Check | What fails it |
|---|---|
| `plan` | A node, image, resource, zone label, interface, address, mask, gateway, DNS server, route, autotunnel entry, or `delay.c2` that differs from `netcheck/plan.py`, which holds sections 10.2 and 11 as data; wrong totals (44 VMs, 68 vCPUs, 160 GB full; 37, 45, 69 lite); an `ntp-server` label |
| `addresses` | A duplicate address, an address outside its VLAN, a gateway that is not a router on the VLAN, overlapping VLAN subnets |
| `workflow` | VLAN IDs that differ from the plan, an unpinned VLAN, a scenario annotation that omits a topology that borrows from it, a `defaultBridge` that is not the variant's own (phenix lets only one stored experiment use a bridge other than `phenix`, so a shared bridge stops the second variant from being created), a `mirrorBridge` that is not the workflow's bridge |
| `boot-order` | A `delay.c2` on a node that boots later, or on an unknown node |
| `injects` | An injection whose source is not under `topology/phenix-injects/`, two injections with one destination on a node, a mode that the file's owner cannot read |
| `router-commands` | A script injected into a VyOS router that no `commands` entry runs, or that one runs from `/config/scripts/custom/` instead of `/usr/lib/live/mount/persistence/boot/vyos/rw/config/scripts/custom/` (VyOS bind-mounts `/opt/vyatta/etc/config` over `/config`, which hides the injected file), or that is not injected `0755` |
| `rulesets` | A firewall interface without a ruleset, a ruleset that is not default drop, does not start with the stateful accept, or has a rule that is not a TCP or UDP accept with a destination address and port. A key that the model does not know anywhere in the ruleset, NAT, IPsec, or netem settings fails the load: phenix ignores a misspelled one |
| `flows` | Each of the ~150 conduit flows must be delivered, its reply must come back through the same firewalls, it must cross exactly the firewalls its row names, and each of those must accept it with an explicit rule. Every other host pair and service (tens of thousands of combinations) must be dropped or have no route |
| `rule-coverage` | An explicit rule that no conduit flow uses |
| `nat-ipsec` | The SNAT, DNAT, IPsec sites and tunnels, and netem interfaces that differ from the plan |
| `soh` | An unknown host, a conduit probe missing from `testCustomReachability`, a TCP conduit without a probe, a UDP probe with another packet than its conduit's, a probe the rules block, a blocked-path test that is missing, does not connect to its target, does not expect `DROPPED`, or tests a path that is open |
| `scorch` | A run that names a component the scenario does not define, a `pcap` or `qos` component a run starts and never stops, a `soh` component with an unknown check, or one that asks for reachability tests without `network-config` (phenix skips them then) |
| `apps` | App order (ot-sim, cherrymountain, helics; a site has no `helics` app), unknown hosts or interfaces in generated blocks, an incomplete `ntp` host list, routers that are not `client: ntp`, a client whose NTP request or reply does not arrive |
| `app-hosts` | The WireGuard addresses, ports, and AllowedIPs, that both ends of the tunnel start at boot, and that the mirror copies exactly the VLANs of DESIGN 14 to the capture interface of `malcolm` |
| `services` | `plant.hosts` entries that differ from the plan, or that show an address on MGMT |

The conduit matrix is in `netcheck/conduits.py`. Edit it together with the
`vrouter` rulesets in `scenario-full.yml` when a conduit changes, and
`python -m netcheck` tells you what is missing or too wide.

## A site of the fleet

netcheck also checks one site of the fleet alone
([PLANS.md](../../docs/multisite/PLANS.md), sections 4.1 and 6). A site has
three files that `phenix workflow apply` takes.

| File | Who writes it |
|---|---|
| `topology/phenix-site-<code>.yml`, the workflow | plantgen |
| `topology/phenix-configs/topology-site-<code>.yml` | plantgen |
| `topology/phenix-configs/scenario-site-<code>.yml` | `sync.py` |

```shell
python tools/netcheck/run_netcheck.py --site ep        # one site
python tools/netcheck/run_netcheck.py --site all       # the four sites
python tools/netcheck/run_netcheck.py                  # full, lite, ci, and the four sites
```

netcheck writes no file. It computes two apps of the scenario, `vrouter` and
the network tests of `soh` (`netcheck/sitegen.py`). `sync.py` puts them into
the scenario with the app blocks that plantgen writes for the site. It also puts
in what a person wrote for `full`, with the names of the site: the health checks of
`topology/plant/soh/full.yaml` and, at `fr`, the `mirror` app. Thus one
tool writes the scenario. Run `python sync.py` after a change to the conduits. After a
change to `topology/plant/sites.yaml`, plantgen comes first
([Regenerate and test](../../docs/development/regenerate.md)).

A site has no table of its own. `netcheck/site.py` derives its plan and its
conduits from two sources. The first source is the Front Range tables in
`plan.py` and `conduits.py`. The second source is the plant description of the
site, which plantgen builds from `topology/plant/sites.yaml`.

- A node is the Front Range node with the name and the interfaces of the site.
- A conduit keeps the pairs of hosts that are both at the site.
- The firewalls that a pair crosses come from the networks and the routers of
  the site. A pair on one network crosses no firewall.
- The row `plc-peer` is the one fact that the matrix did not have. At the
  Front Range, the two PLCs share a network. At `ep`, each cell has its own
  control network, and the read crosses the OT firewall.

`netcheck/sitegen.py` computes the rulesets from these conduits. Each pair of
an enforced row gets one accept rule at each firewall on its path. A row from
a whole zone gets one rule with the subnet of the zone. Every ruleset drops by
default and starts with the stateful accept. The `soh` app gets the SoH probes
of the conduits and the tests of the blocked paths. Two of its parts differ
from the Front Range list:

- Each network that a row from a whole zone starts in has the probes of the
  row. The first host on the network sends those that the Front Range list does
  not have for it. At `ep`, the PLCs of five cells and the sensor thus each ask
  `ep-ot-svc` for time and names.
- At a site with a control network for each cell, one test goes from the PLC of
  each cell to the PLC of the next cell on 8443/tcp, and must stay blocked.
  Each PLC answers on that port, and no conduit has it between two PLCs.

| Site | Layout | Flows across a firewall | Rules |
|---|---|---:|---|
| `fr` | Two firewalls | 143 | `fr-fw-ot` 87, `fr-fw-edge` 0 |
| `ep` | Two firewalls, a control network for each cell | 109 | `ep-fw-ot` 86, `ep-fw-edge` 0 |
| `cs` | One firewall, three zones | 38 | `cs-fw-edge` 22 |
| `fc` | One firewall, two zones | 0 | `fc-fw-edge` 0 |

A site's run uses the check functions of a variant with the data of the site.
These checks run: `plan`, `addresses`, `workflow`, `boot-order`, `injects`,
`router-commands`, `rulesets`, `flows`, `rule-coverage`, `soh`, `apps`,
`app-hosts`, and `services`. One more check, `generated`, reads the committed
scenario. It fails when the `vrouter` app is not the computed one, or when the
`soh` app lacks a computed test.

Four checks are only for a site:

| Check | What it does |
|---|---|
| `wan-side` | The WAN model (`topology/wan/wan.yaml`) and the files of the site describe one edge ([The WAN side of the edge](#the-wan-side-of-the-edge)) |
| `servers` | Each node reaches the time server, the name server, and the syslog server that its files name. A server on a node of the site must pass the rules, there and back. A router that is a name server must have the name service in its `config`, for the network of the node. For a server that the site does not have, the run prints a note |
| `layout` | The office host and each PLC are on different networks, and a firewall stops the office host on its way to a PLC. This is the floor of each site (PLANS.md 4.1) |
| `fleet/vlan-ids` | The workflows of the four sites and `phenix-wan.yml` are one set of IDs. An ID has one alias, an alias has one ID, and each ID is in 100 to 599 |

The sensor is a host that only a site has. It is a device of the SOC, so the
row from `zone:SOC` to `ot-svc` carries it (`SITE_ONLY_ZONES` in `site.py`).
At `ep`, the sensor then reaches its time server through `ep-fw-ot`.

Some checks have a part that is only for a site:

| Check | What it does for a site |
|---|---|
| `workflow` | It compares each VLAN ID with the plan of the fleet. The rule is the rule of plantgen (`plantgen/workflow.py`). The single-site IDs under it are those of `plan.py`, not those of `phenix.yml`. The bridge must be the bridge of the site |
| `injects` | Each injected file exists, also each copy under `topology/phenix-injects/fleet/<code>/` |
| `plan` | It compares the VMs, the vCPUs, and the memory of the site with the table `TOTALS` in `site.py`. The source of that table is PLANS.md 4.1 |
| `apps` | The `cherrymountain` app names the site in `metadata.site`, and the scenario has no `helics` app. With that app, two brokers start on one host, and one of them fails. A time source can be `inet-traffic`, which no site has. The source must then carry the address that `topology-wan.yml` gives the host of the internet. Without the address, the ntp app of phenix uses the default source. Each other source must be a node of the site, with the name of the site |
| `services` | It compares the `plant.hosts` copy of the site with the nodes of the site. A node that injects a `plant.hosts` of a different plant is an error. A site with no `ot-svc` has no such file. Its router has the names, and the check compares those |
| `app-hosts` | The site that has `malcolm` must have the `mirror` app. The app must copy each network of the list in DESIGN 14 under its name at the site, to the `malcolm` of the site. No other site can have the app. At `fr`, a note says that `dmz-vpn` has no tunnel, because the scenario has no `wireguard` app |

A site's run leaves out these checks:

| Check | Why |
|---|---|
| `nat-ipsec` | The NAT and the tunnels of the edge are lines of `config` that wangen writes and tests. The check `wan-side` makes sure that they fit the site |
| `scorch` | The scenario of a site has no scorch app |

`tests/test_site_set.py` walks the whole set of a site: the workflow, the
topology file, the scenario, and each injected file. At `ep`, `cs`, and `fc`,
no file holds a Front Range address or the plain name of a host. The test has
a list of the exceptions, each with its reason. The walk also fails when a
file, an account, or a secret of the vendor reaches a site with no `remote`
module.

`generated`, `plan`, and `workflow` compare the files with what the generators
compute. A wrong rule in a generator passes them. Thus `tests/test_sites.py`
has a table that a person wrote, `EXPECTED_RULES`. For some destinations at
`ep` and `cs`, it lists each rule that opens the destination: the firewall,
the ruleset, and the source.

The rules of the matrix cover only the conduits inside one site. A row with
an end on the internet, at the vendor, or at the utility has no rule yet. The
run prints those rows in a `stage-4` note.

`netcheck/fleet.py` has the rows with an end at each of two sites. The first
rows are the three conduits between a site's sensor and the one Malcolm
(PLANS.md 4.6).

| Row | From | To | Port |
|---|---|---|---|
| `fleet-sensor-logs` | A sensor | `malcolm` | 5044/tcp |
| `fleet-sensor-sessions` | A sensor | `malcolm` | 9200/tcp |
| `fleet-sensor-pcap` | `malcolm` | A sensor | 8005/tcp |

An end is a role, and the plant description of a site says which host has it.
A site rules its own part of a row:

- Out of a site: each firewall between the host and the edge, and the edge.
  The rule is in the ruleset of the VLAN that the packet comes in from.
- Into a site: the edge, and each firewall behind it. The edge takes the
  packet out of a tunnel. The rule is in the edge's ruleset for its tunnels,
  `FROM-VPN`.

| Site | Rules | Where |
|---|---|---|
| `fr` | 18 | For each of the three sensors: two in `fr-fw-edge` from the tunnels, two in `fr-fw-ot` from the DMZ, and to the sensor one in `fr-fw-ot` from the SOC zone and one in `fr-fw-edge` from the DMZ |
| `ep` | 6 | Two in `ep-fw-ot` from the SOC zone, two in `ep-fw-edge` from the DMZ, one in `ep-fw-edge` from the tunnels, and one in `ep-fw-ot` from the DMZ |
| `cs`, `fc` | 3 each | In the edge: two from the plant network, and one from the tunnels |

`rule-coverage` accepts exactly these rules as rules that no conduit of the
site covers. The ends of each must be one host of the site and one address
outside it. The `flows` sweep has the three ports, so a rule that opens one of
them inside a site is an error. The run prints the rules in a `between-sites`
note. No SoH test probes them, because the far end is not in the experiment of
a site.

### The WAN side of the edge

The edge of a site is also a router of the WAN model (`topology/wan/wan.yaml`). The
WAN generator (`tools/wangen`) writes its `bgp` block and its `config` list
for the `wan` variant. There, one LAN with one host stands for the site.
`site.py` takes the same block and list for the scenario of the site
(`wan_side`). They give the edge its ISP links, its default routes, NAT, and
its tunnels to the head office. The pre-shared keys are the same as in the
`wan` variant, so the two ends of a tunnel agree.

Two things differ from the `wan` variant, and at `fc` a third one:

- The source of the packets that the edge itself sends into a tunnel. In the
  `wan` variant, it is the address of the edge on the stand-in LAN. That LAN
  is the network of the site's historian. At `fc` and `cs`, the edge has a
  leg there, and the address stays. At `fr` and `ep`, the edge has no leg
  there. The source is then its address on the network of the next hop to
  that network, which is the DMZ.
- The ruleset `FROM-VPN`. phenix binds a ruleset to an interface of the
  topology. A tunnel is not an interface of the topology, because the lines
  of `config` make it. Thus the `acl` block defines `FROM-VPN` with no
  interface, and phenix still renders it. One rule of `config` for each
  tunnel sends the packets of the tunnel to the ruleset. The numbers of these
  rules start at 200. The source filter of the head office has the numbers
  from 100, so it comes first. phenix uses the numbers from 1000.
- The name service of `fc` (`name_service` in `sitegen.py`). The pub has no
  `ot-svc`, and its hosts name `fc-fw-edge` as their name server. More lines
  of `config` start VyOS's name service there. It listens on the address of
  the router on `FC-PLANT` and answers only that network. It knows the names
  that an `ot-svc` has in `plant.hosts`, with the domain and without it. For
  each other name, the host gets an error at once. PowerDNS Recursor 5.4, the
  program behind the service, did both in a container with the settings that
  VyOS writes from these lines. One SoH test asks for a name. phenix commits
  all lines of a router together, so a line that VyOS refuses also stops the
  firewall rules. The lines `recursion-exclude-address` need a VyOS image of
  September 2026 or later. The job `wan-bgp-vyos`
  ([spikes/wan-bgp](../../spikes/wan-bgp/README.md#findings-on-vyos), finding V13)
  had these lines on a VyOS router, and a host got the right addresses.

`FROM-VPN` drops by default. Its rules are the rows of `fleet.py` whose
destination is at the site. At the head office, all five tunnels share the
ruleset. Thus the head office also drops a packet from one site to a
different site. No row has such a path today, and `sitegen.py` writes no rule
for one.

A scenario with a `bgp` block and a `config` list needs the `vrouter` app of
[GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27).
No VyOS router committed the rules for `FROM-VPN` yet. Their form is the form
of the rules that phenix renders for an Ethernet interface.

The check `rulesets` reads the `config` list of a firewall. It fails when a
tunnel interface has no rule that sends its packets to a ruleset, because the
router then forwards all of them. It also fails when such a rule names a
ruleset that the router does not have.

A rule of the forward chain in `config` comes before every ruleset. Thus an
accept there opens the router, whatever the rulesets say. The simulator walks
these rules first, so `flows`, `layout`, and the blocked paths of `soh` see an
open path. The check `rulesets` accepts only two kinds of such a rule: a drop,
and a jump that sends all packets of a tunnel to a ruleset. It fails on each
other rule, on a destination NAT, and on a line that changes a ruleset of the
`acl` block. A conduit that needs such a line must bring its check. An
example is the destination NAT for the vendor's WireGuard at the head office.

The check `wan-side` fails when the two models disagree:

| What it compares | Why |
|---|---|
| The interface and the address of each access link | The lines of `config` name `eth0` and `eth1` in the order of `wan.yaml` |
| Each routed network of the site with the blocks of the site in `wan.yaml` | The edge announces only the blocks, and the head office drops any other source that comes out of the tunnels of the site |
| The tunnel source of the edge with the addresses of the edge and with the blocks | The edge cannot send from an address that it does not have |
| Each end of a row between two sites with the blocks of its site | No tunnel carries an address outside the blocks |

A network with no router is not compared. The management network and the
field network of a PLC send nothing to the edge.

A flat network has no firewall inside it. At `cs` and `fc`, the SCADA host,
the HMIs, and the PLCs share one plant network. Hosts on one network reach
each other directly. Thus no rule can carry a conduit between them, and no
rule can stop a different flow.

The run of a site shows this in `separation` notes. A note with nothing to list is
not printed. The notes say:

- how many flows cross a firewall, and how many host pairs share a zone network
- the conduit rows with hosts on one network, which no firewall enforces there
- which of these rows the Front Range layout puts a firewall across
- the paths that the Front Range layout blocks and the site leaves open

At `fc`, 45 host pairs share a network, and six such paths are open. These notes are
not errors.

## What it does not check

- It models the `forward` filter only, which is all phenix's `vyatta.tmpl`
  renders. Traffic to a router's own address (IKE, the routers' own syslog and
  NTP, anything on the routers' addresses) is reported as `local`. The rules of
  an `input filter` in the `config` list of an edge are not modeled.
- Flows among the internet-side hosts (INET, VENDOR, UTIL) are not swept: no
  plant firewall is between them. Only their path to the NTP server is traced.
- It does not trace a flow through a tunnel from one site to another: each site is
  checked alone. A test compares the rules of a row at its two sites
  (`tests/test_fleet_conduits.py`). `tools/wangen` tests the routes, the NAT, and the
  tunnels of an edge, and they did not run on a router with the networks of a site
  behind it.
- It does not run VyOS, minimega, or any service. Flows that send no reply
  (syslog, IKE and ESP) are checked statically only, and the WireGuard tunnel
  is checked only through its configuration.
- The router settings that `cm-vyos-config.sh` applies after boot (drop logging,
  the syslog target, and the IPsec match on the utility DNP3 rule) are not modeled.

## Layout

- `netcheck/plan.py`: the VLAN and node tables.
- `netcheck/conduits.py`: the conduit matrix, SoH probes, and blocked paths.
- `netcheck/model.py`: loads the YAML like `phenix workflow apply`.
- `netcheck/sim.py`: the packet-path simulator.
- `netcheck/checks.py`: the checks. `netcheck/cli.py`: the command line.
- `netcheck/reference.py`: the data that the checks compare a variant or a site with.
- `netcheck/site.py`: the plan and the conduits of a site, derived.
- `netcheck/sitegen.py`: the rulesets and the SoH tests of a site.
- `netcheck/fleet.py`: the conduits between two sites.
- `tests/`: the committed files must pass, and each test breaks a copy
  (a deleted rule, an extra rule, a missing route, a duplicate address) and
  expects the finding. `test_sync.py` and `test_services.py` cover `sync.py` and
  the BBMD service.

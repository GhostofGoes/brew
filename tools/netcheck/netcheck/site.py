"""The plan and the conduits of one site of the fleet, derived.

A site has no table of its own. Its plan and its conduits come from two
sources: the Front Range tables (``plan``, ``conduits``) and the site's plant
description (plant/sites.yaml, through plantgen's ``fleet.site_plant``).

- A node is the Front Range node under the site's name, with the interfaces of
  the plant description. A host that the site lacks is no node.
- A conduit keeps the pairs of hosts that are both at the site. A pair with an
  end on the internet, at the vendor, at the utility, or at another site is a
  later stage (``Site.left_out`` lists those rows).
- Which firewalls a pair crosses comes from the site's networks and routers
  (``Site.route``). A pair on one network crosses none: its part of the row is
  not enforced at this site. So one row of the matrix can have parts here.
- A row of ``fleet.FLEET_CONDUITS`` has its two ends at two sites. The site
  has the part between its own end and the far side of its edge
  (``Site.fleet``). The far side of the edge is a tunnel, and the edge has one
  ruleset for all of its tunnels (``TUNNEL_SIDE``).
- The edge's WAN side comes from the WAN's model (wan/wan.yaml, through
  wangen): its ISP links, routes, NAT, and tunnels (``Site.wan``).

The one fact that the Front Range matrix needed for this is the row
``plc-peer``: there the two PLCs share a network, and at a site with a control
network for each cell the read crosses the OT firewall.
"""

from __future__ import annotations

import ipaddress
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from netcheck import conduits, fleet, plan
from netcheck.model import ROOT
from netcheck.reference import Reference


def _plantgen() -> None:
    """Put plantgen on the import path: it holds the model of sites.yaml. It is
    code, so it comes from this checkout also when ``root`` is a copy of the data."""
    path: str = str(ROOT / "tools" / "plantgen")
    if path not in sys.path:
        sys.path.insert(0, path)


def _wangen() -> None:
    """Put wangen on the import path: it holds the model of wan.yaml and writes
    an edge's configuration. It is code, as plantgen is. It is a tool of the
    repository, next to this one, and not a part of the topology directory."""
    path: str = str(ROOT.parent / "tools" / "wangen")
    if path not in sys.path:
        sys.path.insert(0, path)


#: The side of the edge that its tunnels end on, where a hop of a path names a
#: VLAN. It is no VLAN and no interface of the topology: the edge makes one
#: interface for each tunnel, and all of them share the ruleset of this name
#: (``sitegen.ruleset_name``).
TUNNEL_SIDE: str = "VPN"

#: The Front Range zone of a host that only a site has, by its plain name. The
#: sensor is a device of the SOC wherever its leg is (PLANS.md 4.6): at a site
#: with no SOC zone it stands in the plant network. So the rows from `zone:SOC`
#: carry it (time, names, and syslog at the site's ot-svc), and the rows from
#: the zone of the network that it stands in do not: it is no HMI and no PLC.
SITE_ONLY_ZONES: dict[str, str] = {"sensor": "SOC"}


#: The host that the mirror app copies the traffic to (Front Range name), and the VLAN
#: of its copies, which the fleet has once.
MONITOR: str = "malcolm"
MIRROR_VLAN: str = "MIRROR"
#: OpenPLC's REST API, on every PLC (the row `ews-plc`).
PLC_REST_PORT: int = 8443

#: The Front Range VLAN whose hosts are the office.
OFFICE_VLAN: str = "CORP"
#: (VMs, vCPUs, GB) of each site with its sensor, as PLANS.md 4.1 states them
#: ("The size of the range"). A site that is not in this table has no totals
#: to compare, and its run says so.
TOTALS: dict[str, tuple[int, int, int]] = {
    "fr": (39, 62, 151),
    "ep": (35, 47, 82),
    "cs": (26, 37, 69),
    "fc": (19, 27, 55),
}


class SiteError(Exception):
    """A site's reference could not be derived."""


class Pair(BaseModel):
    """One (source host, destination host) of a conduit row at a site."""

    model_config = ConfigDict(frozen=True)

    conduit: str
    src: str
    dst: str
    #: The firewalls that the pair crosses, in the order of the path, each with
    #: the VLAN that the packet arrives on.
    hops: tuple[tuple[str, str], ...]
    #: The source came from a ``zone:`` selector: every host of that VLAN.
    zone_src: bool


class RoleHost(BaseModel):
    """The host that has a role of the fleet's conduits at one site."""

    model_config = ConfigDict(frozen=True)

    site: str
    name: str
    address: str


class FleetPair(BaseModel):
    """One (source host, destination host) of a row of ``fleet.FLEET_CONDUITS``
    with one end at this site and the other end at another site."""

    model_config = ConfigDict(frozen=True)

    conduit: str
    src: str
    dst: str
    src_address: str
    dst_address: str
    #: This site's firewalls that rule the pair, in the order of the path, each
    #: with the VLAN that the packet arrives on. Out of the site: every
    #: firewall from the host to the edge, and the edge. Into the site: the
    #: edge, which takes the packet from a tunnel (``TUNNEL_SIDE``), and the
    #: firewalls behind it.
    hops: tuple[tuple[str, str], ...]


class WanSide(BaseModel):
    """The WAN side of a site's edge, as the WAN's model has it (wan/wan.yaml)."""

    model_config = ConfigDict(frozen=True)

    #: Whether this is the head office, where every tunnel ends.
    hub: bool
    #: (interface, address) of each access link, in the WAN model's order.
    uplinks: tuple[tuple[str, str], ...]
    #: The interfaces that the edge makes for its tunnels.
    tunnels: tuple[str, ...]
    #: The site's blocks: what the edge announces to the head office, and the
    #: only sources that the head office takes from the site's tunnels.
    blocks: tuple[str, ...]
    #: The blocks of the other sites.
    far_blocks: tuple[str, ...]
    #: The address that the edge's own packets carry into a tunnel.
    source: str
    #: The ``bgp`` block and the ``config`` list of the edge's ``vrouter``
    #: metadata (wangen, ``vyos.metadata``).
    metadata: dict[str, Any]


class Site(BaseModel):
    """A site's reference and what the derivation found on the way."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    code: str
    reference: Reference
    #: Every pair of an enforced or unenforced row, with its path.
    pairs: tuple[Pair, ...]
    #: The pairs of the fleet's conduits that have an end here.
    fleet: tuple[FleetPair, ...] = ()
    #: Rows of the matrix with no pair at the site, by why: an end is on the
    #: internet, at the vendor, or at the utility (``outside``), or the site
    #: does not have the host (``absent``).
    left_out: dict[str, tuple[str, ...]]
    #: Blocked paths of the Front Range list that no firewall separates here.
    open_paths: tuple[conduits.BlockedProbe, ...]
    #: Pairs of hosts on one zone network (a network with a router).
    same_network_pairs: int
    #: Row ids with a part that crosses no firewall here, and crosses one at
    #: the Front Range.
    flat_rows: tuple[str, ...]
    #: Row ids with a part that crosses no firewall here.
    unfiltered_rows: tuple[str, ...]
    #: Hostname -> (VLAN alias -> address), from the plant description.
    addresses: dict[str, dict[str, str]]
    #: VLAN alias -> hosts on it that are not routers (the sensor included).
    members: dict[str, tuple[str, ...]]
    routers: tuple[str, ...]
    #: The router that has the site's access links and tunnels.
    edge: str = ""
    #: The edge's WAN side. None when the site was derived without the WAN's model.
    wan: WanSide | None = None
    #: The hosts of the office, and the PLCs (see ``checks.check_layout``).
    office: tuple[str, ...] = ()
    plcs: tuple[str, ...] = ()
    doc: Any = None


def codes(root: Path = ROOT) -> list[str]:
    """The codes of the sites in plant/sites.yaml."""
    _plantgen()
    from plantgen import sites  # noqa: PLC0415
    from plantgen.model import PlantError  # noqa: PLC0415

    try:
        return [site.code for site in sites.load_file(root / "plant" / "sites.yaml")]
    except PlantError as exc:
        raise SiteError(f"plant/{exc}") from exc


def load(code: str, root: Path = ROOT) -> Site:
    """Derive the reference of the site ``code``."""
    _plantgen()
    from plantgen import fleet as plant_fleet  # noqa: PLC0415
    from plantgen import sites, topology, workflow  # noqa: PLC0415
    from plantgen.model import PlantError, load_file  # noqa: PLC0415

    try:
        plant_file = load_file(root / "plant" / "plant.yaml")
        wan = sites.load_wan(root / "wan" / "wan.yaml")
        found = sites.load(root / "plant" / "sites.yaml", plant_file, root / "wan" / "wan.yaml")
        spec = next((site for site in found if site.code == code), None)
        if spec is None:
            raise SiteError(f"sites.yaml has no site {code!r}; it has {[s.code for s in found]}")
        doc = plant_fleet.site_plant(spec, plant_file, wan)
        # The fleet's ID rule is plantgen's. The single-site IDs that it starts
        # from are this tool's own plan, not the workflow file that plantgen reads.
        single: dict[str, int] = {name: vlan.vid for name, vlan in plan.VLANS.items()}
        bridge: str = workflow.bridge(spec)
        docs: dict[str, Any] = {
            other.code: doc if other.code == code else plant_fleet.site_plant(other, plant_file, wan)
            for other in found
        }
        derived: Site = _derive(
            spec,
            doc,
            topology,
            lambda used: workflow.vlan_ids(spec, used, single, wan),
            bridge,
            sites.internet_host_address(wan),
            roles(found, docs, topology),
        )
        return derived.model_copy(update={"wan": wan_side(derived, root)})
    except (PlantError, OSError) as exc:
        raise SiteError(str(exc)) from exc


def wan_side(derived: Site, root: Path = ROOT) -> WanSide:
    """The WAN side of the site's edge: what wangen writes for the router of
    that name, with the site's own networks behind it.

    wangen writes the edge for the ``wan`` variant, where one LAN with one host
    stands for the site. Two things differ at the site. The edge's own packets
    into a tunnel carry its address on the way to that LAN's network
    (``source_address``). What a tunnel delivers goes through the edge's
    ruleset for ``TUNNEL_SIDE``, which ``sitegen`` writes from the fleet's
    conduits. wangen makes the keys of a tunnel from its name, so the two ends of
    a tunnel agree whichever file each end comes from."""
    _wangen()
    from wangen import model as lab  # noqa: PLC0415
    from wangen import vyos  # noqa: PLC0415

    from netcheck import sitegen  # noqa: PLC0415

    try:
        lab.load(root / "wan" / "wan.yaml")
    except (ValueError, OSError) as exc:
        raise SiteError(f"wan/wan.yaml: {exc}") from exc
    edge: str = derived.edge
    router = lab.BY_NAME.get(edge)
    if router is None or not vyos.is_site_edge(router):
        raise SiteError(f"site {derived.code}: wan/wan.yaml has no tunnel that ends at {edge}")
    lan = next((lan for lan in lab.LANS if lan.router == edge), None)
    if lan is None:
        raise SiteError(f"site {derived.code}: wan/wan.yaml has no LAN behind {edge}")
    source: str = source_address(derived, lan.net)
    try:
        metadata: dict[str, Any] = vyos.metadata(
            router,
            source=source,
            tunnel_ruleset_name=sitegen.ruleset_name(TUNNEL_SIDE),
        )
    except ValueError as exc:
        raise SiteError(f"site {derived.code}: {exc}") from exc
    return WanSide(
        hub=edge == lab.HUB,
        uplinks=tuple((eth, own) for eth, _link, _isp, _gateway, own in vyos.uplinks(router)),
        tunnels=tuple(
            vyos.tunnel_if(lab.KIND, tunnel)
            for tunnel in lab.TUNNELS
            if edge in (tunnel.hub, tunnel.site)
        ),
        blocks=tuple(lab.SITE_BLOCKS.get(edge, ())),
        far_blocks=tuple(
            block for name, blocks in lab.SITE_BLOCKS.items() if name != edge for block in blocks
        ),
        source=source,
        metadata=metadata,
    )


def source_address(derived: Site, lan: str) -> str:
    """The edge's address on its way to the network ``lan``: its address there,
    or its address on the network of the next hop of its route to there.

    ``lan`` is the network that stands for the site in the ``wan`` variant
    (wan.yaml, ``lans``): the network of the site's historian. The edge of a
    site with a DMZ has no leg there, and an address that the edge does not
    have cannot be the source of its packets."""
    edge = next(node for node in derived.reference.nodes if node.name == derived.edge)
    want = ipaddress.IPv4Network(lan)
    legs: dict[str, ipaddress.IPv4Network] = {
        nic.ip: ipaddress.IPv4Network(f"{nic.ip}/{nic.mask}", strict=False) for nic in edge.nics
    }
    for address, network in legs.items():
        if want.subnet_of(network):
            return address
    for route in edge.routes:
        if want.subnet_of(ipaddress.IPv4Network(route.destination)):
            for address, network in legs.items():
                if ipaddress.IPv4Address(route.next) in network:
                    return address
    raise SiteError(
        f"site {derived.code}: {derived.edge} has no leg on {lan} (the LAN of wan/wan.yaml) "
        "and no route to it"
    )


def roles(specs: list[Any], docs: dict[str, Any], topology: Any) -> dict[str, tuple[RoleHost, ...]]:
    """Role of ``fleet`` -> the hosts of the fleet that have it, in the order
    of sites.yaml. ``docs`` holds each site's plant description by its code."""
    found: dict[str, list[RoleHost]] = {"sensor": [], "malcolm": []}
    for spec in specs:
        doc: Any = docs[spec.code]
        if spec.sensor:
            node: dict[str, Any] = topology.sensor_node(spec, doc)
            found["sensor"].append(
                RoleHost(
                    site=spec.code,
                    name=node["general"]["hostname"],
                    address=node["network"]["interfaces"][0]["address"],
                )
            )
        malcolm: str = spec.host("malcolm")
        if malcolm in doc.hosts:
            leg = next(iter(doc.hosts[malcolm].interfaces.values()))
            found["malcolm"].append(
                RoleHost(site=spec.code, name=malcolm, address=leg.ip.split("/")[0])
            )
    return {role: tuple(hosts) for role, hosts in found.items()}


def _derive(
    spec: Any,
    doc: Any,
    topology: Any,
    vlan_ids: Callable[[set[str]], dict[str, int]],
    bridge: str,
    internet: str,
    role_hosts: dict[str, tuple[RoleHost, ...]] | None = None,
) -> Site:
    code: str = spec.code
    here: dict[str, str] = {
        node.name: spec.host(node.name) for node in plan.NODES if spec.host(node.name) in doc.hosts
    }
    routers: set[str] = {n.gateway for n in doc.networks.values() if n.gateway is not None}
    addresses: dict[str, dict[str, str]] = {
        name: {i.vlan: i.ip.split("/")[0] for i in host.interfaces.values()}
        for name, host in doc.hosts.items()
    }
    sensor: dict[str, Any] | None = topology.sensor_node(spec, doc) if spec.sensor else None
    # A host that only a site has (the sensor) has no Front Range name. A row
    # of the matrix carries it through its zone (`SITE_ONLY_ZONES`).
    site_only: dict[str, list[str]] = {}
    if sensor is not None:
        leg: dict[str, Any] = sensor["network"]["interfaces"][0]
        addresses[sensor["general"]["hostname"]] = {leg["vlan"]: leg["address"]}
        site_only[SITE_ONLY_ZONES["sensor"]] = [sensor["general"]["hostname"]]
    members: dict[str, list[str]] = {}
    for name, legs in addresses.items():
        if name not in routers:
            for vlan in legs:
                members.setdefault(vlan, []).append(name)

    def walk(
        start: list[str], goal: set[str], skip: str
    ) -> tuple[tuple[tuple[str, str], ...], str] | None:
        """The routers from the networks ``start`` to the first network of
        ``goal``, each with its inbound VLAN, and that network. A router
        forwards between the networks that it has a leg on, and ``skip`` does
        not forward."""
        paths: dict[str, tuple[tuple[str, str], ...]] = dict.fromkeys(start, ())
        queue: list[str] = list(start)
        while queue:
            vlan: str = queue.pop(0)
            if vlan in goal:
                return paths[vlan], vlan
            for router in sorted(routers - {skip}):
                if vlan not in addresses[router]:
                    continue
                for onward in addresses[router]:
                    if onward not in paths:
                        paths[onward] = (*paths[vlan], (router, vlan))
                        queue.append(onward)
        return None

    def route(src: str, dst: str) -> tuple[tuple[str, str], ...] | None:
        """The routers between two hosts, each with its inbound VLAN.

        Empty when the two share a network. None when no router joins them.
        A host with two networks does not forward.
        """
        if set(addresses[src]) & set(addresses[dst]):
            return ()
        goal: set[str] = set(addresses[dst]) if dst in routers else {next(iter(addresses[dst]))}
        start: list[str] = list(addresses[src]) if src in routers else [next(iter(addresses[src]))]
        found = walk(start, goal, src)
        return None if found is None else found[0]

    edge: str = spec.host("fw-edge")

    def out_of_site(host: str) -> tuple[tuple[str, str], ...]:
        """The firewalls from a host to the far side of the edge: those up to
        the edge, and the edge with the network that it takes the packet from."""
        found = walk([next(iter(addresses[host]))], set(addresses[edge]), edge)
        if found is None:
            raise SiteError(f"site {code}: no router joins {host} and {edge}")
        return (*found[0], (edge, found[1]))

    def into_site(host: str) -> tuple[tuple[str, str], ...]:
        """The firewalls on the way from a tunnel to a host: the edge, which
        takes the packet from the tunnel, and those behind it."""
        hops = route(edge, host)
        if hops is None:
            raise SiteError(f"site {code}: no router joins {edge} and {host}")
        return ((edge, TUNNEL_SIDE), *hops)

    def members_here(selector: str) -> list[str]:
        """The hosts of the site that a selector of the matrix stands for."""
        names: list[str] = [
            here[name] for name in conduits.expand_selector(selector, "full") if name in here
        ]
        if selector.startswith("zone:"):
            names += site_only.get(selector.removeprefix("zone:"), [])
        return names

    # The name that a DNS probe asks for: the site's zone has the site's names.
    front_query: str = conduits.dns_query(conduits.DNS_PROBE_NAME)
    front_name, _, domain = conduits.DNS_PROBE_NAME.partition(".")
    site_query: str = conduits.dns_query(f"{spec.host(front_name)}.{domain}")

    pairs: list[Pair] = []
    left_out: dict[str, list[str]] = {"outside": [], "absent": []}
    full: set[str] = {n.name for n in plan.nodes_for("full")}
    for cd in conduits.CONDUITS:
        found: list[Pair] = []
        ends: set[str] = set()
        for selector in cd.srcs:
            for dst_selector in cd.dsts:
                for front_src in conduits.expand_selector(selector, "full"):
                    for front_dst in conduits.expand_selector(dst_selector, "full"):
                        ends |= {front_src, front_dst}
                if cd.dst_ip:
                    continue
                for src in members_here(selector):
                    for dst in members_here(dst_selector):
                        if src == dst:
                            continue
                        hops = route(src, dst)
                        if hops is None:
                            raise SiteError(
                                f"site {code}: {cd.id}: no router joins {src} and {dst}"
                            )
                        found.append(
                            Pair(
                                conduit=cd.id,
                                src=src,
                                dst=dst,
                                hops=hops,
                                zone_src=selector.startswith("zone:"),
                            )
                        )
        if not found:
            outside: bool = bool(cd.dst_ip) or any(e in full and _shared(spec, e) for e in ends)
            left_out["outside" if outside else "absent"].append(cd.id)
        pairs += found

    fleet_pairs: list[FleetPair] = []
    for row in fleet.FLEET_CONDUITS:
        for far_src in (role_hosts or {}).get(row.src, ()):
            for far_dst in (role_hosts or {}).get(row.dst, ()):
                if code not in (far_src.site, far_dst.site):
                    continue
                if far_src.site == far_dst.site:
                    # Both ends in one topology: that is a row of the matrix,
                    # with its probes and its place in the sweep of flows.
                    raise SiteError(
                        f"site {code}: {row.id}: {far_src.name} and {far_dst.name} are at one "
                        "site, and the conduit matrix has no row for them"
                    )
                fleet_pairs.append(
                    FleetPair(
                        conduit=row.id,
                        src=far_src.name,
                        dst=far_dst.name,
                        src_address=far_src.address,
                        dst_address=far_dst.address,
                        hops=out_of_site(far_src.name)
                        if far_src.site == code
                        else into_site(far_dst.name),
                    )
                )

    def network_probes(
        cd: conduits.Conduit,
        srcs: list[str],
        dsts: tuple[str, ...],
        have: list[conduits.Probe],
    ) -> list[conduits.Probe]:
        """The probes that a part of the row ``cd`` lacks, for a row from whole
        zones: each network of its sources has a ruleset of its own.

        The Front Range probes use one host for each zone. A site can cut a
        zone into several networks (the control network of each cell at `ep`),
        or lack that host. Its networks then get the row's probes from the
        first source on each."""
        more: list[conduits.Probe] = []
        networks: dict[str, list[str]] = {}
        for src in srcs:
            networks.setdefault(next(iter(addresses[src])), []).append(src)
        for on_it in networks.values():
            probed = {(p.dst, p.proto, p.port) for p in have if p.src in on_it}
            for p in cd.probes:
                dst: str | None = here.get(p.dst)
                if dst is None or dst not in dsts or (dst, p.proto, p.port) in probed:
                    continue
                probed.add((dst, p.proto, p.port))
                packet: str | None = site_query if p.packet == front_query else p.packet
                more.append(
                    conduits.Probe(src=on_it[0], dst=dst, proto=p.proto, port=p.port, packet=packet)
                )
        return more

    site_conduits: list[conduits.Conduit] = []
    for cd in conduits.CONDUITS:
        mine: list[Pair] = [p for p in pairs if p.conduit == cd.id]
        # One part for each set of firewalls and each set of destinations, so
        # that a part's sources times its destinations are exactly its pairs.
        parts: dict[tuple[tuple[str, ...], tuple[str, ...]], list[str]] = {}
        for src in dict.fromkeys(p.src for p in mine):
            via: dict[tuple[str, ...], list[str]] = {}
            for p in mine:
                if p.src == src:
                    via.setdefault(tuple(sorted({r for r, _ in p.hops})), []).append(p.dst)
            for firewalls, dsts in via.items():
                parts.setdefault((firewalls, tuple(dict.fromkeys(dsts))), []).append(src)
        for (firewalls, dsts), srcs in parts.items():
            probes: list[conduits.Probe] = [
                conduits.Probe(
                    src=here[p.src],
                    dst=here[p.dst],
                    proto=p.proto,
                    port=p.port,
                    packet=site_query if p.packet == front_query else p.packet,
                )
                for p in cd.probes
                if here.get(p.src) in srcs and here.get(p.dst) in dsts
            ]
            if not any(p.proto == "tcp" for p in probes):
                # The Front Range probes use one host for a zone. Where that
                # host is in another part here, the part gets its own probe.
                probes += [
                    conduits.Probe(src=srcs[0], dst=dsts[0], proto="tcp", port=s.port)
                    for s in cd.services
                    if s.proto == "tcp"
                ]
            if firewalls and any(selector.startswith("zone:") for selector in cd.srcs):
                probes += network_probes(cd, srcs, dsts, probes)
            where: str = "+".join(firewalls) if firewalls else "no firewall"
            site_conduits.append(
                conduits.Conduit(
                    id=cd.id,
                    text=f"{cd.text} [site {code}: {where}]",
                    srcs=tuple(srcs),
                    dsts=dsts,
                    services=cd.services,
                    via=firewalls,
                    enforced=bool(firewalls),
                    probes=tuple(probes),
                    note=cd.note,
                )
            )

    blocked: list[conduits.BlockedProbe] = []
    open_paths: list[conduits.BlockedProbe] = []
    for bp in conduits.BLOCKED_PROBES:
        if bp.src not in here or bp.dst not in here:
            continue
        moved = conduits.BlockedProbe(src=here[bp.src], dst=here[bp.dst], port=bp.port, why=bp.why)
        (open_paths if route(moved.src, moved.dst) == () else blocked).append(moved)
    # The Front Range has every PLC on one network, so its list has no path from
    # one PLC to another. At a site with a network for each cell, one test out of
    # each cell to the next is a ring: each cell's ruleset has a test that it alone
    # makes pass. Every PLC answers on 8443, and no conduit has it between two
    # PLCs. On 502 a PLC may read another (`plc-peer`), and two of the five have
    # no server.
    cells: list[str] = [here[name] for name in spec.cells if name in here]
    for src, dst in zip(cells, [*cells[1:], *cells[:1]], strict=True):
        if route(src, dst):
            blocked.append(
                conduits.BlockedProbe(
                    src=src, dst=dst, port=PLC_REST_PORT, why="One cell has no path to another (D16)"
                )
            )

    front_range: dict[str, bool] = {cd.id: cd.enforced for cd in conduits.CONDUITS}
    unfiltered: list[str] = list(dict.fromkeys(p.conduit for p in pairs if not p.hops))
    zones: set[str] = {alias for alias, n in doc.networks.items() if n.gateway is not None}
    same: int = sum(len(m) * (len(m) - 1) // 2 for vlan, m in members.items() if vlan in zones)
    nodes: list[plan.Node] = [
        _node(spec, doc, topology, node, here[node.name], addresses, internet)
        for node in plan.nodes_for("full")
        if node.name in here
    ]
    if sensor is not None:
        nodes.append(_sensor(sensor))
    used: set[str] = {vlan for legs in addresses.values() for vlan in legs}
    monitor: str = here.get(MONITOR, "")
    if monitor:
        # The mirror app adds the interface, so no node of the topology is on this VLAN.
        used.add(MIRROR_VLAN)
    return Site(
        code=code,
        reference=Reference(
            name=code,
            nodes=tuple(nodes),
            # Every VLAN that a node is on, the routers and the sensor too.
            vlans=_vlans(doc, addresses, vlan_ids(used)),
            conduits=tuple(site_conduits),
            blocked=tuple(blocked),
            external_vlans=frozenset(a for a, _ in _uplinks(spec, doc)),
            site=True,
            bridge=bridge,
            monitor=monitor,
            mirrored=_mirrored(nodes, here),
            totals=TOTALS.get(code),
        ),
        pairs=tuple(pairs),
        fleet=tuple(fleet_pairs),
        left_out={why: tuple(ids) for why, ids in left_out.items()},
        open_paths=tuple(open_paths),
        same_network_pairs=same,
        flat_rows=tuple(i for i in unfiltered if front_range[i]),
        unfiltered_rows=tuple(unfiltered),
        addresses=addresses,
        members={vlan: tuple(hosts) for vlan, hosts in members.items()},
        routers=tuple(sorted(routers)),
        edge=edge,
        office=tuple(
            here[n.name]
            for n in plan.nodes_for("full")
            if n.name in here and not n.is_router and n.nics[0].vlan == OFFICE_VLAN
        ),
        plcs=tuple(here[name] for name in plan.PLCS if name in here),
        doc=doc,
    )


def _mirrored(nodes: list[plan.Node], here: dict[str, str]) -> tuple[str, ...]:
    """The networks of the site that hold what the Front Range's mirror copies: for each
    VLAN of that list, where its hosts are here."""
    legs: dict[tuple[str, str], str] = {(n.name, nic.name): nic.vlan for n in nodes for nic in n.nics}
    found: list[str] = [
        legs[here[front.name], nic.name]
        for vlan in plan.MIRRORED
        for front in plan.nodes_for("full")
        if front.name in here and not front.is_router
        for nic in front.nics
        if nic.vlan == vlan
    ]
    return tuple(dict.fromkeys(found))


def _shared(spec: Any, host: str) -> bool:
    """A host that the fleet has once: it is on the internet, not at a site."""
    name: str = spec.host(host)
    return name == host


def _uplinks(spec: Any, doc: Any) -> list[tuple[str, str]]:
    """(VLAN alias, address) of the edge's legs on its access links."""
    edge = doc.hosts[spec.host("fw-edge")]
    return [(leg.vlan, leg.ip) for leg in list(edge.interfaces.values())[: len(spec.uplinks)]]


def _vlans(
    doc: Any, addresses: dict[str, dict[str, str]], ids: dict[str, int]
) -> dict[str, plan.Vlan]:
    """The networks that a node of the site is on, as rows of the VLAN table,
    each with its ID in the fleet's plan."""
    return {
        alias: plan.Vlan(
            name=alias,
            vid=ids[alias],
            subnet=network.subnet,
            gateway=addresses[network.gateway][alias] if network.gateway else None,
        )
        for alias, network in doc.networks.items()
        if alias in ids
    }


def _node(
    spec: Any,
    doc: Any,
    topology: Any,
    front: plan.Node,
    name: str,
    addresses: dict[str, dict[str, str]],
    internet: str,
) -> plan.Node:
    """The Front Range node ``front`` as the site has it.

    The image, the size, and what it waits for are the Front Range plan's. The
    interfaces are the plant description's. The name server follows the plan:
    the site's ot-svc where the plan says ot-svc, the gateway where the site
    has no ot-svc, and ``internet`` where the plan says inet-traffic. That is
    the address of the fleet's one host on the internet (wan.yaml)."""
    host = doc.hosts[name]
    nics: list[plan.Nic] = []
    for number, (key, leg) in enumerate(host.interfaces.items()):
        address, mask = leg.ip.split("/")
        network = doc.networks.get(leg.vlan)
        gateway: str | None = None
        if not front.is_router and network is not None and network.gateway not in (None, name):
            gateway = addresses[network.gateway][leg.vlan]
        was: plan.Nic | None = next((n for n in front.nics if n.name == key), None)
        ot_svc: dict[str, str] | None = addresses.get(spec.host("ot-svc"))
        dns: list[str] = []
        for server in was.dns if was is not None and not front.is_router else ():
            if server == plan.OT_SVC_IP and ot_svc is not None:
                dns.append(next(iter(ot_svc.values())))
            elif server == plan.OT_SVC_IP and gateway is not None:
                dns.append(gateway)
            elif server == plan.INET_TRAFFIC_IP:
                dns.append(internet)
        nics.append(
            plan.Nic(
                name=f"eth{number}" if front.is_router else key,
                vlan=leg.vlan,
                ip=address,
                mask=int(mask),
                gateway=gateway,
                dns=tuple(dns),
            )
        )
    first: str = next(iter(host.interfaces.values())).vlan
    return plan.Node(
        name=name,
        module=front.module,
        kind=front.kind,
        image=front.image,
        vcpus=front.vcpus,
        mem_gb=front.mem_gb,
        zone=front.zone if front.is_router else first.removeprefix(f"{spec.code.upper()}-").lower(),
        description=front.description,
        nics=tuple(nics),
        # The static routes follow the site's networks: plantgen has the rule.
        routes=tuple(
            plan.Route(**r) for r in topology.static_routes(doc, name, host, front.is_router)
        ),
        autotunnel=tuple(
            f"{int(entry.split(':')[0]) + topology.TUNNEL_STEP * spec.index}:{entry.split(':')[1]}"
            for entry in front.autotunnel
        ),
        delay_c2=tuple(spec.host(d) for d in front.delay_c2 if spec.host(d) in doc.hosts),
    )


def _sensor(node: dict[str, Any]) -> plan.Node:
    """The site's sensor, which the Front Range plan does not have: plantgen's
    node (``topology.sensor_node``)."""
    leg: dict[str, Any] = node["network"]["interfaces"][0]
    return plan.Node(
        name=node["general"]["hostname"],
        module="core",
        image=node["hardware"]["drives"][0]["image"],
        vcpus=node["hardware"]["vcpus"],
        mem_gb=node["hardware"]["memory"] // 1024,
        zone=node["labels"]["zone"],
        description=node["general"]["description"],
        nics=(
            plan.Nic(
                name=leg["name"],
                vlan=leg["vlan"],
                ip=leg["address"],
                mask=leg["mask"],
                gateway=leg.get("gateway"),
            ),
        ),
    )


def subnet_of(site: Site, vlan: str) -> ipaddress.IPv4Network:
    return site.reference.vlans[vlan].network

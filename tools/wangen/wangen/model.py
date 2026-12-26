"""The WAN model: what topology/wan/wan.yaml holds, and the lookups that the generators use.

The module keeps one loaded model in module-level names (ROUTERS, LINKS, and the
others), as the wan-bgp spike does. `load()` fills them. The spike's own model
(spikes/wan-bgp/netns_lab.py) holds the same values, and a test compares the two.
"""

from __future__ import annotations

import ipaddress
from itertools import combinations
from pathlib import Path
from typing import ClassVar, Final

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

#: topology/wan/wan.yaml
DEFAULT_PATH: Final[Path] = Path(__file__).resolve().parents[3] / "topology" / "wan" / "wan.yaml"

# How a site ties each tunnel to one uplink. The generators support the mark
# only: a rule sends the tunnel's own packets to a routing table whose default
# route is the uplink (WireGuard by a firewall mark, IPsec by the source address).
PIN_MARK: Final[str] = "mark"
PIN: str = PIN_MARK

#: A tunnel's port minus this number is its mark: the firewall mark, the number
#: of its interface, and the routing table of the tunnel at its site.
PORT_BASE: Final[int] = 51720
#: Each tunnel has a second routing table, this far above its mark (`vyos.pin_backstop`).
BACKSTOP_OFFSET: Final[int] = 50
#: The highest mark. VyOS takes the routing tables 1 to 200.
MARK_MAX: Final[int] = 200 - BACKSTOP_OFFSET
#: The host of a LAN has the eleventh host address (`Lan.host_address`).
LAN_HOST_INDEX: Final[int] = 10
#: The longest site block. The prefix lists of a block admit its routes up to /24.
SITE_BLOCK_MAX_PREFIX: Final[int] = 24

WIREGUARD: Final[str] = "wireguard"
VTI: Final[str] = "vti"

RELATION_LOCAL_PREF: Final[dict[str, int]] = {"customer": 200, "peer": 150, "provider": 100}
RELATION_TAG: Final[dict[str, int]] = {"customer": 1, "peer": 2, "provider": 3}
INVERSE_RELATION: Final[dict[str, str]] = {"customer": "provider", "provider": "customer", "peer": "peer"}
#: The longest prefix that an ISP takes from the internet (the list PUBLIC of `vyos.py`).
PUBLIC_MAX_PREFIX: Final[int] = 24
RELATIONS: Final[frozenset[str]] = frozenset({"customer", "peer", "provider", "ibgp", "static"})


class WanError(ValueError):
    """wan.yaml is wrong. The message names the entry."""


class _Entry(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")


class Router(_Entry):
    """One router: an internet router, the head office's edge, or a site's edge."""

    name: str
    #: Short form for interface names.
    short: str
    asn: int
    router_id: str
    title: str
    #: Prefixes this AS originates into the internet.
    originates: list[str] = Field(default_factory=list)
    #: Install the default route of every ISP, not only the best one.
    multipath: bool = False
    #: An ISP sends its customer a default route only while its BGP table holds
    #: one of these prefixes. Empty: the prefixes of its providers.
    default_requires: list[str] = Field(default_factory=list)


class Link(_Entry):
    """A point-to-point underlay link. `a` gets the first host address."""

    a: str
    b: str
    net: str
    #: How `a` sees `b`: customer, peer, provider, ibgp, or static (no BGP).
    relation: str
    #: With relation customer: the prefixes `a` accepts from `b`.
    customer_prefixes: list[str] = Field(default_factory=list)
    bfd: bool = False

    def addresses(self) -> tuple[str, str]:
        hosts = list(ipaddress.ip_network(self.net).hosts())
        return str(hosts[0]), str(hosts[1])

    def ifname(self, end: str) -> str:
        other = self.b if end == self.a else self.a
        return f"{BY_NAME[end].short}-{BY_NAME[other].short}"


class Lan(_Entry):
    """A site LAN with one host on it."""

    router: str
    host: str
    net: str
    advertise_public: bool = False
    #: The VLAN alias and ID of the LAN in the phenix topology: the site's own zone.
    vlan: str = ""
    vlan_id: int = 0

    def gateway(self) -> str:
        return str(next(ipaddress.ip_network(self.net).hosts()))

    def host_address(self) -> str:
        return str(list(ipaddress.ip_network(self.net).hosts())[LAN_HOST_INDEX])


class Tunnel(_Entry):
    """One tunnel from a site uplink to the head office."""

    name: str
    site: str
    hub: str
    #: The site's uplink that carries the tunnel, as the name of its ISP.
    via: str
    port: int
    net: str
    primary: bool

    def endpoint(self) -> str:
        """The head-office address the site is configured to send to."""
        return HUB_ENDPOINT

    def mark(self) -> int:
        """The firewall mark and routing table of this tunnel at its site."""
        return self.port - PORT_BASE

    def hub_address(self) -> str:
        return str(ipaddress.ip_network(self.net)[0])

    def site_address(self) -> str:
        return str(ipaddress.ip_network(self.net)[1])

    def hub_if(self) -> str:
        return f"wgh-{self.name}"

    def site_if(self) -> str:
        return f"wgs-{self.name}"


class Timers(_Entry):
    core_keepalive_s: int
    core_hold_s: int
    bfd_interval_ms: int
    bfd_multiplier: int


class Retransmit(_Entry):
    """How long IKE goes on sending a request that gets no answer.

    strongSwan sends it again after `timeout_s`, then after `timeout_s` times
    `base`, and so on, `tries` times, and then gives the peer up. Its own values
    (5 tries, 4 s, 1.8) take 165 s. A site that alone opens the tunnels needs
    that long to notice a head office that came back from a crash.
    """

    tries: int = Field(ge=1, le=10)
    timeout_s: int = Field(ge=1, le=30)
    base: float = Field(ge=1.0, le=5.0)

    def give_up_s(self) -> float:
        """Seconds from the first send until IKE gives the peer up."""
        return sum(self.timeout_s * self.base**n for n in range(self.tries + 1))


class Vpn(_Entry):
    #: `vti` (route-based IPsec) or `wireguard`.
    kind: str
    #: None: strongSwan's own retry schedule.
    ike_retransmit: Retransmit | None = None
    #: Whether the head office opens the IPsec tunnels too (PLANS.md, D21).
    hub_opens: bool
    hub_endpoint: str
    vti_mtu: int


class HeadOffice(_Entry):
    router: str
    prefix: str
    #: What the head office's private addresses become on the internet. An
    #: address of `prefix` that is not the VPN endpoint.
    nat_address: str


class Wan(_Entry):
    """wan.yaml."""

    timers: Timers
    vpn: Vpn
    head_office: HeadOffice
    private: list[str]
    routers: list[Router]
    links: list[Link]
    lans: list[Lan]
    tunnels: list[Tunnel]
    site_blocks: dict[str, list[str]]


# The loaded model. `load()` fills these.
WAN: Wan | None = None
ROUTERS: list[Router] = []
LINKS: list[Link] = []
LANS: list[Lan] = []
TUNNELS: list[Tunnel] = []
BY_NAME: dict[str, Router] = {}
SITE_BLOCKS: dict[str, list[str]] = {}
PRIVATE: tuple[str, ...] = ()
HUB: str = ""
HUB_ENDPOINT: str = ""
HQ_PREFIX: str = ""
NAT_ADDRESS: str = ""
CORE_KEEPALIVE_S: int = 0
CORE_HOLD_S: int = 0
BFD_INTERVAL_MS: int = 0
BFD_MULTIPLIER: int = 0
VTI_MTU: int = 0
KIND: str = VTI
HUB_OPENS: bool = False
IKE_RETRANSMIT: Retransmit | None = None


def _network(value: str, where: str) -> None:
    try:
        ipaddress.IPv4Network(value)
    except ValueError as ex:
        raise WanError(f"{where}: {value!r} is not an IPv4 network") from ex


def _address(value: str, where: str) -> None:
    try:
        ipaddress.IPv4Address(value)
    except ValueError as ex:
        raise WanError(f"{where}: {value!r} is not an IPv4 address") from ex


def _overlap(one: str, other: str) -> bool:
    return ipaddress.ip_network(one).overlaps(ipaddress.ip_network(other))


def _inside(net: str, blocks: list[str]) -> bool:
    return any(ipaddress.IPv4Network(net).subnet_of(ipaddress.IPv4Network(block)) for block in blocks)


def check(wan: Wan) -> None:
    """Raise WanError for the first entry that does not fit the others."""
    names = [router.name for router in wan.routers]
    for label, values in (
        ("router name", names),
        ("router short name", [router.short for router in wan.routers]),
        ("tunnel name", [tunnel.name for tunnel in wan.tunnels]),
    ):
        if len(set(values)) != len(values):
            raise WanError(f"a {label} is used twice: {sorted(v for v in set(values) if values.count(v) > 1)}")
    known = set(names)
    pairs: set[frozenset[str]] = set()
    for link in wan.links:
        where = f"link {link.a} to {link.b}"
        if not {link.a, link.b} <= known:
            raise WanError(f"{where}: an end is not a router")
        if link.relation not in RELATIONS:
            raise WanError(f"{where}: relation {link.relation!r} is not one of {sorted(RELATIONS)}")
        _network(link.net, where)
        if frozenset({link.a, link.b}) in pairs:
            raise WanError(f"{where}: a second link between the same routers")
        pairs.add(frozenset({link.a, link.b}))
    for lan in wan.lans:
        if lan.router not in known:
            raise WanError(f"lan of {lan.host}: {lan.router!r} is not a router")
        _network(lan.net, f"lan of {lan.host}")
        if ipaddress.ip_network(lan.net).num_addresses - 2 <= LAN_HOST_INDEX:
            raise WanError(
                f"lan of {lan.host}: {lan.net} is too small. The host takes host address "
                f"{LAN_HOST_INDEX + 1}, so the LAN needs a /28 or a shorter prefix"
            )
        if not lan.vlan or not lan.vlan_id:
            raise WanError(f"lan of {lan.host}: it needs a vlan and a vlan_id")
    if wan.head_office.router not in known:
        raise WanError(f"head_office: {wan.head_office.router!r} is not a router")
    _network(wan.head_office.prefix, "head_office: prefix")
    _address(wan.head_office.nat_address, "head_office: nat_address")
    office = ipaddress.ip_network(wan.head_office.prefix)
    nat = ipaddress.ip_address(wan.head_office.nat_address)
    if nat not in office or str(nat) == wan.vpn.hub_endpoint:
        raise WanError(
            f"head_office: nat_address {nat} must be in {office} and must not be the VPN endpoint, "
            "which takes UDP 500 and 4500"
        )
    for router in wan.routers:
        for prefix in router.default_requires:
            _network(prefix, f"default_requires of {router.name}")
    if wan.vpn.kind not in {VTI, WIREGUARD}:
        raise WanError(f"vpn: kind {wan.vpn.kind!r} is not {VTI!r} or {WIREGUARD!r}")
    ports: set[int] = set()
    for tunnel in wan.tunnels:
        where = f"tunnel {tunnel.name}"
        if tunnel.hub != wan.head_office.router:
            raise WanError(f"{where}: its hub is not the head office's router")
        if tunnel.site not in known or tunnel.via not in known:
            raise WanError(f"{where}: its site or its ISP is not a router")
        if frozenset({tunnel.site, tunnel.via}) not in pairs:
            raise WanError(f"{where}: the site has no link to {tunnel.via}")
        _network(tunnel.net, where)
        if ipaddress.ip_network(tunnel.net).prefixlen != 31:
            raise WanError(f"{where}: {tunnel.net} is not a /31")
        if not 1 <= tunnel.port - PORT_BASE <= MARK_MAX:
            raise WanError(
                f"{where}: port {tunnel.port} is not from {PORT_BASE + 1} to {PORT_BASE + MARK_MAX}. "
                "The port gives the routing table of the tunnel, and VyOS takes the tables 1 to 200"
            )
        if tunnel.port in ports:
            raise WanError(f"{where}: port {tunnel.port} is used twice")
        ports.add(tunnel.port)
    for name, blocks in wan.site_blocks.items():
        if name not in known:
            raise WanError(f"site_blocks: {name!r} is not a router")
        for block in blocks:
            _network(block, f"site_blocks of {name}")
            if ipaddress.ip_network(block).prefixlen > SITE_BLOCK_MAX_PREFIX:
                raise WanError(
                    f"site_blocks of {name}: {block} is longer than /{SITE_BLOCK_MAX_PREFIX}. "
                    f"The prefix lists of a block admit its routes up to /{SITE_BLOCK_MAX_PREFIX}"
                )
    _check_networks(wan)
    _check_head_office(wan)
    _check_sites(wan)
    _check_routes(wan)
    _check_effect(wan)


def _check_networks(wan: Wan) -> None:
    """The links, the LANs, and the tunnels each have a network of their own, and each router an ID of its own."""
    for link in wan.links:
        if ipaddress.ip_network(link.net).num_addresses < 2:
            raise WanError(f"link {link.a} to {link.b}: {link.net} has no two addresses for the two ends")
        for prefix in link.customer_prefixes:
            _network(prefix, f"link {link.a} to {link.b}: customer_prefixes")
    for router in wan.routers:
        for prefix in router.originates:
            _network(prefix, f"originates of {router.name}")
    used = [
        *((f"link {link.a} to {link.b}", link.net) for link in wan.links),
        *((f"lan of {lan.host}", lan.net) for lan in wan.lans),
        *((f"tunnel {tunnel.name}", tunnel.net) for tunnel in wan.tunnels),
    ]
    for (first, one), (second, other) in combinations(used, 2):
        if _overlap(one, other):
            raise WanError(f"{second}: {other} overlaps {one} of the {first}")
    ids: dict[str, str] = {}
    for router in wan.routers:
        _address(router.router_id, f"router_id of {router.name}")
        if router.router_id in ids:
            raise WanError(f"router_id of {router.name}: {router.router_id} is that of {ids[router.router_id]} too")
        ids[router.router_id] = router.name


def _check_head_office(wan: Wan) -> None:
    """The head office's router, its endpoint, and its links to the ISPs."""
    office = wan.head_office
    _address(wan.vpn.hub_endpoint, "vpn: hub_endpoint")
    if ipaddress.ip_address(wan.vpn.hub_endpoint) not in ipaddress.ip_network(office.prefix):
        raise WanError(f"vpn: hub_endpoint {wan.vpn.hub_endpoint} is not in {office.prefix}, the head office's prefix")
    for router in wan.routers:
        # The generator knows the head office by `multipath`: its NAT and its tunnels follow from it.
        if router.multipath != (router.name == office.router):
            raise WanError(
                f"router {router.name}: `multipath: true` belongs to the head office's router, {office.router}, "
                "and to no other"
            )
    # The generator takes the prefix of the head office from `head_office`, and a site announces its
    # blocks inside the tunnels only. Another list in `originates` has no effect.
    sites = {tunnel.site for tunnel in wan.tunnels}
    for router in wan.routers:
        if router.name == office.router and router.originates != [office.prefix]:
            raise WanError(f"originates of {router.name}: it is not [{office.prefix}], the head office's prefix")
        if router.name in sites and router.originates:
            raise WanError(f"originates of {router.name}: a site announces nothing to the internet")
    for link in wan.links:
        if office.router not in (link.a, link.b):
            continue
        where = f"link {link.a} to {link.b}"
        isp = link.b if office.router == link.a else link.a
        if relation_seen_by(link, isp) != "customer":
            raise WanError(f"{where}: relation {link.relation!r} does not make the head office a customer of {isp}")
        if office.prefix not in link.customer_prefixes:
            raise WanError(
                f"{where}: customer_prefixes does not have {office.prefix}. The ISP takes "
                "only these prefixes from the head office, and sends it a default route only when it has one"
            )


def _check_sites(wan: Wan) -> None:
    """The blocks, the AS numbers, and the tunnels of the sites and of the head office."""
    for net in wan.private:
        _network(net, "private")
    for name, blocks in wan.site_blocks.items():
        for block in blocks:
            if not _inside(block, wan.private):
                raise WanError(f"site_blocks of {name}: {block} is in none of the networks of `private`")
            for tunnel in wan.tunnels:
                if _overlap(block, tunnel.net):
                    raise WanError(f"tunnel {tunnel.name}: {tunnel.net} is in {block}, a block of {name}")
    # A block of two sites would let each of them send as the other.
    owned = [(name, block) for name, blocks in wan.site_blocks.items() for block in blocks]
    for (first, one), (second, other) in combinations(owned, 2):
        if _overlap(one, other):
            raise WanError(f"site_blocks of {second}: {other} overlaps {one} of {first}")
    for lan in wan.lans:
        if lan.router in wan.site_blocks and not _inside(lan.net, wan.site_blocks[lan.router]):
            raise WanError(f"lan of {lan.host}: {lan.net} is in no block of {lan.router}")
    by_name = {router.name: router for router in wan.routers}
    relations = {frozenset({link.a, link.b}): link.relation for link in wan.links}
    for tunnel in wan.tunnels:
        relation = relations[frozenset({tunnel.site, tunnel.via})]
        if relation != "static":
            raise WanError(
                f"tunnel {tunnel.name}: the link of {tunnel.site} to {tunnel.via} has the relation {relation!r}. "
                "A site runs no BGP with its ISP, so it is 'static'"
            )
    tunnels: dict[str, list[Tunnel]] = {}
    for tunnel in wan.tunnels:
        tunnels.setdefault(tunnel.site, []).append(tunnel)
    edges = [wan.head_office.router, *tunnels] if tunnels else []
    systems: dict[int, str] = {}
    for name in edges:
        if name not in wan.site_blocks:
            raise WanError(f"site_blocks: {name} has tunnels and no blocks")
        if name not in {lan.router for lan in wan.lans}:
            raise WanError(f"lans: {name} has tunnels and no LAN")
        asn = by_name[name].asn
        if asn in systems:
            # A router drops a route that already carries its own AS.
            raise WanError(f"router {name}: AS {asn} is that of {systems[asn]} too, and the two share tunnels")
        systems[asn] = name
    for name, own in tunnels.items():
        primary = [tunnel.name for tunnel in own if tunnel.primary]
        if len(primary) != 1:
            raise WanError(
                f"tunnels of {name}: exactly one needs `primary: true`, and it is on {', '.join(primary) or 'none'}"
            )
        if len({tunnel.via for tunnel in own}) != len(own):
            # Both would have one pair of endpoints, and IPsec knows a tunnel by its pair.
            raise WanError(f"tunnels of {name}: two of them go through one ISP")
        tables = {tunnel.mark(): tunnel.name for tunnel in own}
        for tunnel in own:
            if other := tables.get(tunnel.mark() + BACKSTOP_OFFSET):
                raise WanError(
                    f"tunnel {tunnel.name}: port {tunnel.port} is {BACKSTOP_OFFSET} below the port of {other}. "
                    "The second routing table of the one would be the first of the other"
                )


def _check_routes(wan: Wan) -> None:
    """Each tunnel has a way through the internet: the ISPs take the prefixes at its two ends, and pass them on."""
    office = wan.head_office
    originates = {router.name: router.originates for router in wan.routers}
    announced = [(f"originates of {name}", prefix) for name, prefixes in originates.items() for prefix in prefixes]
    customers = [
        (f"link {link.a} to {link.b}: customer_prefixes", prefix)
        for link in wan.links
        for prefix in link.customer_prefixes
    ]
    for where, prefix in (*announced, *customers):
        if ipaddress.ip_network(prefix).prefixlen > PUBLIC_MAX_PREFIX:
            raise WanError(f"{where}: {prefix} is longer than /{PUBLIC_MAX_PREFIX}, and no other ISP takes it")
        for block in wan.private:
            if _overlap(prefix, block):
                raise WanError(f"{where}: {prefix} overlaps {block} of `private`, and no ISP takes it")
    for router in wan.routers:
        for prefix in router.originates:
            # The same prefix twice, or a more specific one, takes the head office's traffic.
            if router.name != office.router and _inside(prefix, [office.prefix]):
                raise WanError(f"originates of {router.name}: {prefix} is in {office.prefix}, the head office's prefix")
    systems = {router.name: router.asn for router in wan.routers}
    for link in wan.links:
        where = f"link {link.a} to {link.b}"
        if office.router not in (link.a, link.b):
            if _overlap(link.net, office.prefix):
                raise WanError(f"{where}: {link.net} is in {office.prefix}, the head office's prefix")
        elif _inside(f"{wan.vpn.hub_endpoint}/32", [link.net]) or _inside(f"{office.nat_address}/32", [link.net]):
            raise WanError(f"{where}: {link.net} has the VPN endpoint or the nat_address, which are not on a link")
        if link.relation == "static":
            continue
        if (link.relation == "ibgp") != (systems[link.a] == systems[link.b]):
            raise WanError(
                f"{where}: relation {link.relation!r} between AS {systems[link.a]} and AS {systems[link.b]}. "
                "Two routers of one AS need 'ibgp', and no others"
            )
        customer = link.b if link.relation == "customer" else link.a
        left_out = [prefix for prefix in originates[customer] if prefix not in link.customer_prefixes]
        if link.customer_prefixes and link.relation in {"customer", "provider"} and left_out:
            raise WanError(f"{where}: customer_prefixes does not have {left_out[0]}, which {customer} originates")
    _check_systems(wan)
    for lan in wan.lans:
        if lan.advertise_public:
            _owned_prefix(wan, lan.net, lan.router, f"lan of {lan.host}: {lan.net}")
    nets = {frozenset({link.a, link.b}): link.net for link in wan.links}
    for tunnel in wan.tunnels:
        where, net = f"tunnel {tunnel.name}", nets[frozenset({tunnel.site, tunnel.via})]
        prefix = _owned_prefix(wan, net, tunnel.via, f"{where}: {net}, the link of {tunnel.site} to {tunnel.via},")
        for origin, its, goal in ((office.router, office.prefix, tunnel.via), (tunnel.via, prefix, office.router)):
            if not _announced_to(wan, origin, goal, its):
                raise WanError(
                    f"{where}: {its} of {origin} does not reach {goal}. No chain of links passes it "
                    "on: a customer's prefixes go to all, those of a peer or a provider go to customers only, a "
                    "provider takes from a customer only what `customer_prefixes` lists, and a router drops a "
                    "route that has its own AS"
                )


def _owned_prefix(wan: Wan, net: str, owner: str, what: str) -> str:
    """The prefix that brings the packets for a network to the router that has it.

    Every router follows the longest prefix, so a shorter one of another router does no harm.
    """
    holders: dict[str, str] = {}
    for router in wan.routers:
        for prefix in sorted(router.originates, key=lambda own: ipaddress.ip_network(own).prefixlen):
            if _inside(net, [prefix]):
                holders[router.name] = prefix
    if owner not in holders:
        raise WanError(f"{what} is in no network that {owner} originates. Nobody on the internet has a route to it")
    longest = max(ipaddress.ip_network(prefix).prefixlen for prefix in holders.values())
    for name, prefix in holders.items():
        if name != owner and ipaddress.ip_network(prefix).prefixlen == longest:
            raise WanError(f"{what} is also in {prefix}, which {name} originates. The packets for it would go to {name}")
    return holders[owner]


def _check_effect(wan: Wan) -> None:
    """No entry is without effect: it would describe a WAN that the routers do not make."""
    for link in wan.links:
        where = f"link {link.a} to {link.b}"
        if link.customer_prefixes and link.relation not in {"customer", "provider"}:
            raise WanError(f"{where}: customer_prefixes has no effect, because no end is a customer of the other")
        if link.bfd and link.relation not in INVERSE_RELATION:
            raise WanError(f"{where}: bfd has no effect with relation {link.relation!r}")
    sends_default = {
        link.a if link.relation == "customer" else link.b
        for link in wan.links
        if link.customer_prefixes
    }
    for router in wan.routers:
        if router.default_requires and router.name not in sends_default:
            raise WanError(
                f"default_requires of {router.name}: it has no effect, because the router sends no default route. "
                "An ISP sends one to a customer with `customer_prefixes`"
            )


def _check_systems(wan: Wan) -> None:
    """The BGP routers of one AS are one network: iBGP links join them.

    Two networks with one AS cannot reach each other, because each drops the routes of the
    other. A site edge runs BGP only inside the tunnels, so its AS does not count here.
    """
    joined = {router.name: {router.name} for router in wan.routers}
    for link in wan.links:
        if link.relation == "ibgp" and joined[link.a] is not joined[link.b]:
            joined[link.a] |= joined[link.b]
            for name in joined[link.b]:
                joined[name] = joined[link.a]
    sites = {tunnel.site for tunnel in wan.tunnels}
    speakers = [router for router in wan.routers if router.name not in sites]
    for first, second in combinations(speakers, 2):
        if first.asn == second.asn and second.name not in joined[first.name]:
            raise WanError(f"router {second.name}: AS {second.asn} is that of {first.name} too, and no 'ibgp' links join them")


def _announced_to(wan: Wan, origin: str, goal: str, prefix: str) -> bool:
    """Whether a prefix that one router announces reaches another by the rules of `vyos.py`."""
    systems = {router.name: router.asn for router in wan.routers}
    # The way so far, whether its last router passes the route to everybody, and whether it has the route over iBGP.
    ways: list[tuple[list[str], bool, bool]] = [([origin], True, False)]
    while ways:
        way, to_all, internal = ways.pop()
        if way[-1] == goal:
            return True
        for link in wan.links:
            if way[-1] not in (link.a, link.b):
                continue
            other = link.b if way[-1] == link.a else link.a
            relation = relation_seen_by(link, way[-1])
            if other in way or relation == "static":
                continue
            if relation == "provider" and link.customer_prefixes and prefix not in link.customer_prefixes:
                continue
            if relation == "ibgp":
                if not internal:
                    ways.append(([*way, other], to_all, True))
            elif (to_all or relation == "customer") and systems[other] not in {systems[name] for name in way}:
                ways.append(([*way, other], relation_seen_by(link, other) == "customer", False))
    return False


def load(path: Path = DEFAULT_PATH) -> Wan:
    """Read wan.yaml, check it, and make it the loaded model."""
    global WAN, PRIVATE, HUB, HUB_ENDPOINT, HQ_PREFIX, NAT_ADDRESS, KIND, HUB_OPENS, IKE_RETRANSMIT  # noqa: PLW0603
    global CORE_KEEPALIVE_S, CORE_HOLD_S, BFD_INTERVAL_MS, BFD_MULTIPLIER, VTI_MTU  # noqa: PLW0603
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise WanError("it has no keys")
        wan = Wan.model_validate(doc)
        check(wan)
    except ValidationError as ex:
        found = "; ".join(f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in ex.errors())
        raise WanError(f"{path.name}: {found}") from ex
    except (OSError, UnicodeDecodeError, yaml.YAMLError, WanError) as ex:
        # The YAML reader gets text, so it calls each file the same.
        text = " ".join(str(ex).split()).replace('in "<unicode string>", ', "at ")
        raise WanError(f"{path.name}: {text}") from ex
    WAN = wan
    ROUTERS[:] = wan.routers
    LINKS[:] = wan.links
    LANS[:] = wan.lans
    TUNNELS[:] = wan.tunnels
    BY_NAME.clear()
    BY_NAME.update({router.name: router for router in wan.routers})
    SITE_BLOCKS.clear()
    SITE_BLOCKS.update(wan.site_blocks)
    PRIVATE = tuple(wan.private)
    HUB = wan.head_office.router
    HUB_ENDPOINT = wan.vpn.hub_endpoint
    HQ_PREFIX = wan.head_office.prefix
    NAT_ADDRESS = wan.head_office.nat_address
    KIND = wan.vpn.kind
    HUB_OPENS = wan.vpn.hub_opens
    IKE_RETRANSMIT = wan.vpn.ike_retransmit
    CORE_KEEPALIVE_S = wan.timers.core_keepalive_s
    CORE_HOLD_S = wan.timers.core_hold_s
    BFD_INTERVAL_MS = wan.timers.bfd_interval_ms
    BFD_MULTIPLIER = wan.timers.bfd_multiplier
    VTI_MTU = wan.vpn.vti_mtu
    return wan


def link_of(router: str, other: str) -> Link:
    for link in LINKS:
        if {link.a, link.b} == {router, other}:
            return link
    raise KeyError(f"no link between {router} and {other}")


def relation_seen_by(link: Link, router: str) -> str:
    if link.relation in {"ibgp", "static"}:
        return link.relation
    return link.relation if router == link.a else INVERSE_RELATION[link.relation]


def peer_of(link: Link, router: str) -> tuple[str, str, str]:
    """The neighbor's name, its address, and this router's own address on `link`."""
    first, second = link.addresses()
    if router == link.a:
        return link.b, second, first
    return link.a, first, second


def transit_prefixes(router: Router) -> list[str]:
    """The prefixes that show that an ISP still reaches the rest of the internet.

    `default_requires` if the router has it. Otherwise what the networks of its
    providers originate. An ISP that has no provider gets no list, and its
    default route has no condition.
    """
    if router.default_requires:
        return list(router.default_requires)
    providers = {
        BY_NAME[peer_of(link, router.name)[0]].asn
        for link in LINKS
        if router.name in (link.a, link.b) and relation_seen_by(link, router.name) == "provider"
    }
    return [prefix for other in ROUTERS if other.asn in providers for prefix in other.originates]


def discards(name: str) -> list[tuple[str, int]]:
    """The blackhole routes of a site edge or the head office, with their distances.

    An unused address in one of the edge's own blocks, and any private address
    while no tunnel carries it, are dropped here. Without them such traffic
    would follow the default route out of an uplink, unencrypted. Every more
    specific route (a LAN, a block learned through a tunnel, a tunnel's /31)
    still wins.
    """
    if name not in SITE_BLOCKS:
        return []
    return [(block, 250) for block in SITE_BLOCKS[name]] + [(block, 254) for block in PRIVATE]

"""The configuration lists: equal to the wan-bgp spike's without the additions, and the additions."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from wangen import keys, model, vyos

SPIKE: Path = Path(__file__).resolve().parents[3] / "spikes" / "wan-bgp"
ROUTERS: list[str] = [
    "cb-west",
    "cb-south",
    "shadecast",
    "tumbleweed",
    "marmot",
    "bristlecone",
    "fr-fw-edge",
    "fc-fw-edge",
    "ep-fw-edge",
    "cs-fw-edge",
]


@pytest.fixture
def spike():  # noqa: ANN201
    """The spike's sketch module, with its own model."""
    sys.path.insert(0, str(SPIKE))
    try:
        import vyos_sketch
    finally:
        sys.path.remove(str(SPIKE))
    before = vyos_sketch.HUB_OPENS
    yield vyos_sketch
    vyos_sketch.HUB_OPENS = before


@pytest.fixture(autouse=True)
def _loaded():  # noqa: ANN202
    model.load()
    yield
    model.load()


@pytest.mark.parametrize("name", ROUTERS)
@pytest.mark.parametrize("kind", [model.WIREGUARD, model.VTI])
@pytest.mark.parametrize("hub_opens", [False, True])
def test_the_list_equals_the_spikes(spike, name: str, kind: str, hub_opens: bool) -> None:  # noqa: ANN001
    spike.HUB_OPENS = hub_opens
    model.HUB_OPENS = hub_opens
    # The spike has placeholder texts for the keys, so both get the range's.
    theirs = spike.commands(spike.lab.BY_NAME[name], keys.wireguard, kind, keys.psk)
    ours = vyos.commands(model.BY_NAME[name], kind=kind, spike_only=True)
    assert ours == theirs


def test_the_default_kind_is_the_one_wan_yaml_names() -> None:
    edge = model.BY_NAME["fc-fw-edge"]
    assert vyos.commands(edge) == vyos.commands(edge, kind=model.KIND)
    assert any(line.startswith("set vpn ipsec ") for line in vyos.commands(edge))


def test_every_line_is_one_the_vrouter_app_takes() -> None:
    for name in ROUTERS:
        for line in vyos.commands(model.BY_NAME[name]):
            assert vyos.refused(line) == "", line


def added(name: str, kind: str = model.VTI) -> list[str]:
    """What the generator adds to the spike's list of a router."""
    router = model.BY_NAME[name]
    spike = set(vyos.commands(router, kind=kind, spike_only=True))
    return [line for line in vyos.commands(router, kind=kind) if line not in spike]


def test_the_head_office_admits_from_a_tunnel_only_its_sites_sources() -> None:
    lines = added("fr-fw-edge")
    # fc has two tunnels (marks 101 and 102); the group holds its blocks and both tunnel ends.
    group = [line.rsplit(" ", 1)[1] for line in lines if " network-group VPN-FC network " in line]
    assert group == ["10.11.0.0/16", "10.21.0.0/16", "10.255.0.1/32", "10.255.0.3/32"]
    for chain in ("forward", "input"):
        for rule, vti, site in ((100, "vti101", "FC"), (101, "vti102", "FC"), (104, "vti105", "CS")):
            base = f"set firewall ipv4 {chain} filter rule {rule}"
            assert f"{base} action drop" in lines
            assert f"{base} inbound-interface name {vti}" in lines
            assert f"{base} source group network-group '!VPN-{site}'" in lines
            assert f"{base} log" in lines
    # A site has no such filter. It has only the one on its ISP links, which is in another place.
    site = added("fc-fw-edge")
    assert not [line for line in site if " network-group VPN-" in line or "ipv4 forward filter" in line]


def input_rules(name: str, kind: str = model.VTI) -> dict[int, set[str]]:
    """The input chain of one edge: rule number to what the rule says."""
    rules: dict[int, set[str]] = {}
    prefix = "set firewall ipv4 input filter rule "
    for line in vyos.commands(model.BY_NAME[name], kind=kind):
        if line.startswith(prefix):
            number, says = line.removeprefix(prefix).split(" ", 1)
            assert says not in rules.setdefault(int(number), set()), line
            rules[int(number)].add(says)
    return rules


ISP_LINKS = "inbound-interface group ISP-LINKS"
FAR_ENDS = "source group network-group TUNNEL-ENDS"
ANSWERS = {"action accept", ISP_LINKS, "state established", "state related"}
ICMP = {"action accept", ISP_LINKS, "protocol icmp"}
IKE = {"action accept", ISP_LINKS, FAR_ENDS, "protocol udp", "destination port 500,4500"}
ESP = {"action accept", ISP_LINKS, FAR_ENDS, "protocol esp"}


def from_isp(eth: str, address: str, protocol: str, port: str) -> set[str]:
    return {
        "action accept",
        f"inbound-interface name {eth}",
        f"source address {address}",
        f"protocol {protocol}",
        f"destination port {port}",
    }


ISPS = [
    from_isp("eth0", "203.0.113.1", "tcp", "179"),
    from_isp("eth0", "203.0.113.1", "udp", "3784-3785"),
    from_isp("eth1", "198.18.101.1", "tcp", "179"),
    from_isp("eth1", "198.18.101.1", "udp", "3784-3785"),
]


def wireguard(end: str, ports: str) -> list[set[str]]:
    return [{"action accept", ISP_LINKS, FAR_ENDS, "protocol udp", f"{end} port {ports}"}]


@pytest.mark.parametrize(
    ("name", "kind", "accepts"),
    [
        ("fr-fw-edge", model.VTI, [IKE, ESP, *ISPS]),
        ("ep-fw-edge", model.VTI, [IKE, ESP]),
        ("cs-fw-edge", model.VTI, [IKE, ESP]),
        ("fc-fw-edge", model.VTI, [IKE, ESP]),
        (
            "fr-fw-edge",
            model.WIREGUARD,
            [*wireguard("destination", "51821,51822,51823,51824,51825"), *ISPS],
        ),
        # Only the head office has a fixed port. A site knows the tunnel by the port it comes from.
        ("ep-fw-edge", model.WIREGUARD, wireguard("source", "51823,51824")),
        ("cs-fw-edge", model.WIREGUARD, wireguard("source", "51825")),
        ("fc-fw-edge", model.WIREGUARD, wireguard("source", "51821,51822")),
    ],
)
def test_an_edge_takes_from_its_isp_links_only_what_it_needs(name: str, kind: str, accepts: list[set[str]]) -> None:
    rules = {number: says for number, says in input_rules(name, kind).items() if number >= vyos.UPLINK_FILTER_RULE}
    drop = rules.pop(vyos.UPLINK_FILTER_DROP)
    assert [rules[number] for number in sorted(rules)] == [ANSWERS, ICMP, *accepts]
    # The drop comes last, and phenix's own rules begin at 1000.
    assert max(rules) < vyos.UPLINK_FILTER_DROP < 1000
    assert drop == {"action drop", ISP_LINKS, "log"}


@pytest.mark.parametrize("name", ["fr-fw-edge", "ep-fw-edge", "cs-fw-edge", "fc-fw-edge"])
def test_the_filter_on_the_isp_links_knows_each_link_and_each_far_end(name: str) -> None:
    router = model.BY_NAME[name]
    lines = vyos.commands(router)
    group = {line.rsplit(" ", 1)[1] for line in lines if " interface-group ISP-LINKS " in line}
    assert group == {eth for eth, *_rest in vyos.uplinks(router)}
    # The far ends are the ones that the tunnels of this list name as their peers.
    far_ends = {line.rsplit(" ", 1)[1] for line in lines if " network-group TUNNEL-ENDS " in line}
    peers = {
        line.rsplit(" ", 1)[1].strip("'")
        for line in lines
        if line.startswith("set vpn ipsec site-to-site peer ") and " remote-address " in line
    }
    assert peers
    assert far_ends == {f"{peer}/32" for peer in peers}
    # The filter sees IPv4 only, so no ISP link has an address of IPv6.
    no_ipv6 = {line.split()[3] for line in lines if line.endswith(" ipv6 address no-default-link-local")}
    assert no_ipv6 == group
    assert not any(" ipv6 " in line for line in vyos.commands(router, spike_only=True))


def test_only_the_edges_of_the_full_list_filter_their_isp_links() -> None:
    for router in model.ROUTERS:
        filtered = any("ISP-LINKS" in line for line in vyos.commands(router))
        assert filtered == vyos.is_site_edge(router), router.name
        # The comparison with the spike has no filter, because the spike's own lists have none.
        assert not any("ISP-LINKS" in line for line in vyos.commands(router, spike_only=True)), router.name


def test_the_source_filter_names_wireguard_interfaces_with_wireguard_tunnels() -> None:
    lines = added("fr-fw-edge", kind=model.WIREGUARD)
    assert "set firewall ipv4 forward filter rule 100 inbound-interface name wg101" in lines
    assert not [line for line in lines if " name vti" in line]


def test_the_head_office_translates_to_its_nat_address_on_both_isps() -> None:
    lines = [line for line in added("fr-fw-edge") if line.startswith("set nat ")]
    assert lines == [
        "set nat source rule 100 outbound-interface name eth0",
        "set nat source rule 100 source group network-group PRIVATE",
        "set nat source rule 100 translation address 198.18.105.2",
        "set nat source rule 110 outbound-interface name eth1",
        "set nat source rule 110 source group network-group PRIVATE",
        "set nat source rule 110 translation address 198.18.105.2",
    ]
    assert model.NAT_ADDRESS != model.HUB_ENDPOINT


def test_a_site_translates_to_the_address_of_each_uplink() -> None:
    lines = [line for line in added("ep-fw-edge") if line.startswith("set nat ")]
    assert [line for line in lines if "translation" in line] == [
        "set nat source rule 100 translation address masquerade",
        "set nat source rule 110 translation address masquerade",
    ]
    assert "set firewall group network-group PRIVATE network 192.168.0.0/16" in added("ep-fw-edge")


def test_a_sites_default_routes_are_failover_routes_not_static_routes() -> None:
    lines = vyos.commands(model.BY_NAME["fc-fw-edge"])
    assert not [line for line in lines if line.startswith("set protocols static route 0.0.0.0/0 ")]
    base = "set protocols failover route 0.0.0.0/0 next-hop"
    assert [line for line in lines if line.startswith(base)] == [
        f"{base} 203.0.113.9 interface eth0",
        f"{base} 203.0.113.9 metric 10",
        f"{base} 203.0.113.9 check target 203.0.113.9 interface eth0",
        f"{base} 203.0.113.9 check timeout 2",
        f"{base} 198.18.102.1 interface eth1",
        f"{base} 198.18.102.1 metric 20",
        f"{base} 198.18.102.1 check target 198.18.102.1 interface eth1",
        f"{base} 198.18.102.1 check timeout 2",
    ]
    # The tunnels' own tables keep their static routes.
    assert "set protocols static table 101 route 0.0.0.0/0 next-hop 203.0.113.9" in lines
    # The head office gets its default routes from BGP.
    assert not [line for line in vyos.commands(model.BY_NAME["fr-fw-edge"]) if " failover " in line]


@pytest.mark.parametrize(("isp", "neighbor"), [("shadecast", "203.0.113.2"), ("tumbleweed", "198.18.101.2")])
def test_an_isp_sends_a_default_route_only_while_it_holds_a_transit_prefix(isp: str, neighbor: str) -> None:
    lines = vyos.commands(model.BY_NAME[isp])
    originate = f"set protocols bgp neighbor {neighbor} address-family ipv4-unicast default-originate"
    assert f"{originate} route-map DEFAULT-IF-TRANSIT" in lines
    assert originate not in lines
    # Continental Backbone's prefixes: what both of its routers originate.
    transit = [
        line.rsplit(" ", 1)[1]
        for line in lines
        if line.startswith("set policy prefix-list TRANSIT ") and " prefix " in line
    ]
    assert transit == ["198.18.0.0/24", "198.18.110.0/24"]
    assert "set policy route-map DEFAULT-IF-TRANSIT rule 10 match ip address prefix-list TRANSIT" in lines


def test_default_requires_replaces_the_providers_prefixes() -> None:
    model.BY_NAME["shadecast"].default_requires = ["198.18.101.0/24"]
    lines = vyos.commands(model.BY_NAME["shadecast"])
    assert "set policy prefix-list TRANSIT rule 10 prefix 198.18.101.0/24" in lines
    assert not [line for line in lines if "198.18.110.0/24" in line and "TRANSIT" in line]


def test_an_isp_with_no_provider_and_no_customer_prefix_has_no_condition() -> None:
    for name in ("cb-west", "cb-south", "marmot", "bristlecone"):
        assert not [line for line in vyos.commands(model.BY_NAME[name]) if "default-originate" in line]
    assert not [line for line in vyos.commands(model.BY_NAME["cb-west"]) if "TRANSIT" in line]


def test_the_head_office_takes_each_isps_routes_and_no_private_prefix() -> None:
    lines = vyos.commands(model.BY_NAME["fr-fw-edge"])
    for neighbor in ("203.0.113.1", "198.18.101.1"):
        base = f"set protocols bgp neighbor {neighbor} address-family ipv4-unicast route-map import"
        assert f"{base} FROM-ISP" in lines
    assert "set policy route-map FROM-ISP rule 10 match ip address prefix-list INTERNET" in lines
    internet = [line.split("INTERNET ", 1)[1] for line in lines if line.startswith("set policy prefix-list INTERNET ")]
    assert internet == [
        "rule 1 action deny",
        "rule 1 prefix 10.0.0.0/8",
        "rule 1 le 32",
        "rule 2 action deny",
        "rule 2 prefix 172.16.0.0/12",
        "rule 2 le 32",
        "rule 3 action deny",
        "rule 3 prefix 192.168.0.0/16",
        "rule 3 le 32",
        "rule 10 action permit",
        "rule 10 prefix 0.0.0.0/0",
        "rule 10 le 24",
    ]
    # Every route from an ISP gets the endpoint as its source, and a site's block gets the LAN address.
    assert "set policy route-map SET-SOURCE rule 10 match ip address prefix-list INTERNET" in lines
    assert "set policy route-map SET-SOURCE rule 10 set src 198.18.105.1" in lines
    assert "set policy route-map SET-SOURCE rule 15 match ip address prefix-list SITE-NETS" in lines
    assert not [line for line in lines if "DEFAULT-ONLY" in line]


def test_ike_gives_a_silent_peer_up_in_the_time_that_wan_yaml_sets() -> None:
    retry = model.IKE_RETRANSMIT
    assert retry is not None
    assert round(retry.give_up_s(), 1) == 23.7
    for name in ("fr-fw-edge", "fc-fw-edge", "cs-fw-edge"):
        lines = vyos.commands(model.BY_NAME[name], kind=model.VTI)
        assert "set vpn ipsec options retransmission attempts 3" in lines
        assert "set vpn ipsec options retransmission timeout 2" in lines
        assert "set vpn ipsec options retransmission base 1.8" in lines
    # WireGuard has no IKE, and the spike's lists stay as they ran.
    assert not [
        line for line in vyos.commands(model.BY_NAME["fc-fw-edge"], kind=model.WIREGUARD) if "retransmission" in line
    ]
    spike = vyos.commands(model.BY_NAME["fc-fw-edge"], kind=model.VTI, spike_only=True)
    assert not [line for line in spike if "retransmission" in line]


def test_without_a_schedule_the_lists_leave_strongswans_own() -> None:
    model.IKE_RETRANSMIT = None
    assert not [line for line in vyos.commands(model.BY_NAME["fc-fw-edge"], kind=model.VTI) if "retransmission" in line]


@pytest.mark.parametrize(
    ("kind", "match"), [(model.VTI, "source address 203.0.113.10"), (model.WIREGUARD, "fwmark 101")]
)
def test_a_tunnels_packets_have_a_backstop_table_with_only_a_blackhole(kind: str, match: str) -> None:
    lines = vyos.commands(model.BY_NAME["fc-fw-edge"], kind=kind)
    # The tunnel's own rule and table come first, by the lower rule number.
    assert f"set policy local-route rule 101 {match}" in lines
    assert "set policy local-route rule 101 set table 101" in lines
    assert f"set policy local-route rule 151 {match}" in lines
    assert "set policy local-route rule 151 set table 151" in lines
    assert [line for line in lines if line.startswith("set protocols static table 151 ")] == [
        "set protocols static table 151 route 0.0.0.0/0 blackhole"
    ]
    # Every tunnel of the model fits VyOS's tables, 1 to 200.
    assert all(1 <= tunnel.mark() + vyos.BACKSTOP_OFFSET <= 200 for tunnel in model.TUNNELS)
    assert not [line for line in vyos.commands(model.BY_NAME["fr-fw-edge"], kind=kind) if " table 15" in line]
    spike = vyos.commands(model.BY_NAME["fc-fw-edge"], kind=kind, spike_only=True)
    assert not [line for line in spike if " 151 " in line]


@pytest.mark.parametrize("name", ["fr-fw-edge", "fc-fw-edge", "ep-fw-edge", "cs-fw-edge"])
def test_a_given_source_replaces_only_the_address_of_the_stand_in_lan(name: str) -> None:
    edge = model.BY_NAME[name]
    lan = next(lan for lan in model.LANS if lan.router == name)
    plain = vyos.commands(edge)
    given = vyos.commands(edge, source="10.99.0.1")
    line = f"set policy route-map SET-SOURCE rule 15 set src {lan.gateway()}"
    assert plain.count(line) == 1
    assert given == [
        "set policy route-map SET-SOURCE rule 15 set src 10.99.0.1" if entry == line else entry for entry in plain
    ]


@pytest.mark.parametrize("kind", [model.VTI, model.WIREGUARD])
@pytest.mark.parametrize(
    ("name", "tunnels"),
    [
        ("fr-fw-edge", ["fc-a", "fc-b", "ep-a", "ep-b", "cs-a"]),
        ("ep-fw-edge", ["ep-a", "ep-b"]),
        ("cs-fw-edge", ["cs-a"]),
    ],
)
def test_every_tunnel_of_an_edge_hands_its_packets_to_the_named_ruleset(
    kind: str, name: str, tunnels: list[str]
) -> None:
    edge = model.BY_NAME[name]
    plain = vyos.commands(edge, kind=kind)
    ruled = vyos.commands(edge, kind=kind, tunnel_ruleset_name="FROM-VPN")
    # The rules come after everything else, and nothing else changes.
    assert ruled[: len(plain)] == plain
    added = ruled[len(plain) :]
    interfaces = [vyos.tunnel_if(kind, tunnel) for tunnel in model.TUNNELS if tunnel.name in tunnels]
    assert len(interfaces) == len(tunnels)
    want: list[str] = []
    for rule, interface in enumerate(interfaces, start=vyos.TUNNEL_RULESET_RULE):
        base = f"set firewall ipv4 forward filter rule {rule}"
        want += [f"{base} action jump", f"{base} inbound-interface name {interface}", f"{base} jump-target FROM-VPN"]
    assert added == want
    # Every interface that the list makes for a tunnel has its rule.
    made = {line.split()[3] for line in plain if line.startswith(("set interfaces vti ", "set interfaces wireguard "))}
    assert made == set(interfaces)


def test_the_source_filter_comes_before_the_ruleset_and_phenix_rules_after() -> None:
    hub = model.BY_NAME[model.HUB]
    lines = vyos.commands(hub, tunnel_ruleset_name="FROM-VPN")
    numbers: dict[str, list[int]] = {"drop": [], "jump": []}
    for line in lines:
        words = line.split()
        if words[:6] == ["set", "firewall", "ipv4", "forward", "filter", "rule"] and words[7] == "action":
            numbers[words[8]].append(int(words[6]))
    assert numbers["drop"] and numbers["jump"]
    # phenix numbers the rule of interface N as 1000 + N, and 2000 + N for the other direction.
    assert max(numbers["drop"]) < min(numbers["jump"]) and max(numbers["jump"]) < 1000


def test_the_ruleset_rules_are_lines_of_config_and_not_of_the_bgp_block() -> None:
    edge = model.BY_NAME["fc-fw-edge"]
    plain = vyos.metadata(edge)
    ruled = vyos.metadata(edge, source="10.21.10.1", tunnel_ruleset_name="FROM-VPN")
    assert len(ruled["config"]) == len(plain["config"]) + 3 * 2
    assert [line for line in ruled["config"] if line not in plain["config"]] == vyos.tunnel_ruleset(
        edge, model.KIND, "FROM-VPN"
    )


def test_an_isp_router_takes_no_source_and_no_tunnel_ruleset() -> None:
    isp = model.BY_NAME["shadecast"]
    with pytest.raises(ValueError, match="no site edge"):
        vyos.commands(isp, tunnel_ruleset_name="FROM-VPN")
    with pytest.raises(ValueError, match="no site edge"):
        vyos.commands(isp, source="10.0.0.1")

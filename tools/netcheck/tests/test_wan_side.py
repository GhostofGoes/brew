"""The WAN side of a site's edge: its ISP links, routes, NAT, and tunnels from
the WAN's model (wan/wan.yaml, through wangen), and the ruleset for what its
tunnels deliver (docs/multisite/PLANS.md 4.6)."""

from __future__ import annotations

import base64
import copy
import ipaddress
import shlex
import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import TOPOLOGY, edit_yaml, node_of, vrouter_host

from netcheck import checks, site, sitegen
from netcheck import model as m

CODES: list[str] = ["fr", "ep", "cs", "fc"]
#: The edge's address on its way to the network of the site's historian.
SOURCES: dict[str, str] = {
    "fr": "10.10.20.1",
    "ep": "10.12.20.1",
    "cs": "192.168.20.1",
    "fc": "10.21.10.1",
}
TUNNELS: dict[str, list[str]] = {
    "fr": ["vti101", "vti102", "vti103", "vti104", "vti105"],
    "ep": ["vti103", "vti104"],
    "cs": ["vti105"],
    "fc": ["vti101", "vti102"],
}


@pytest.fixture(scope="module")
def derived() -> dict[str, site.Site]:
    return {code: site.load(code) for code in CODES}


@pytest.fixture
def site_tree(tree: Path) -> Path:
    for rel in ("plant/plant.yaml", "plant/sites.yaml", "wan/wan.yaml"):
        (tree / rel).parent.mkdir(exist_ok=True)
        shutil.copy(TOPOLOGY / rel, tree / rel)
    return tree


def scenario(name: str) -> dict[str, Any]:
    return m.read_yaml(TOPOLOGY / "phenix-configs" / f"scenario-{name}.yml")


def errors(code: str, root: Path) -> list[str]:
    return [f"[{f.check}] {f.message}" for f in checks.run_site(code, root) if f.severity == "error"]


@pytest.mark.parametrize("code", CODES)
def test_the_edge_of_a_site_is_the_edge_of_the_wan_variant(code: str) -> None:
    """One router of wan.yaml has two files: the `wan` variant, where one LAN
    stands for the site, and the site's scenario. The two differ only in the
    source of the edge's own packets, in the rules for the tunnels' ruleset, and
    in the name service of an edge that its hosts ask for names (the pub's)."""
    edge: str = f"{code}-fw-edge"
    wan: dict[str, Any] = vrouter_host(scenario("wan"), edge)
    here: dict[str, Any] = vrouter_host(scenario(f"site-{code}"), edge)
    assert set(here) == {"acl", "bgp", "config"} and "acl" not in wan

    def set_source(block: dict[str, Any]) -> dict[str, Any]:
        route_map = next(rm for rm in block["routeMaps"] if rm["name"] == "SET-SOURCE")
        found: dict[str, Any] = next(rule for rule in route_map["rules"] if rule["rule"] == 15)["set"]
        return found

    same: dict[str, Any] = copy.deepcopy(here["bgp"])
    assert set_source(same) == {"src": SOURCES[code]}
    set_source(same)["src"] = set_source(wan["bgp"])["src"]
    assert same == wan["bgp"]
    assert here["config"][: len(wan["config"])] == wan["config"]
    added: list[str] = here["config"][len(wan["config"]) :]
    want: list[str] = []
    for number, tunnel in enumerate(TUNNELS[code], start=200):
        base = f"set firewall ipv4 forward filter rule {number}"
        want += [
            f"{base} action jump",
            f"{base} inbound-interface name {tunnel}",
            f"{base} jump-target FROM-VPN",
        ]
    assert added[: len(want)] == want
    names: list[str] = added[len(want) :]
    assert bool(names) == (code == "fc")
    for line in names:
        assert line.startswith(
            ("set service dns forwarding ", "set system static-host-mapping host-name fc-")
        ), line


def test_the_two_ends_of_a_tunnel_have_one_key() -> None:
    """Each end comes from another file, and both keys come from the tunnel's name."""
    secrets: dict[str, dict[str, str]] = {}
    for code in CODES:
        for line in vrouter_host(scenario(f"site-{code}"), f"{code}-fw-edge")["config"]:
            words: list[str] = line.split()
            if words[:5] == ["set", "vpn", "ipsec", "authentication", "psk"] and words[6] == "secret":
                secrets.setdefault(words[5], {})[code] = words[7]
    assert set(secrets) == {"fc-a", "fc-b", "ep-a", "ep-b", "cs-a"}
    for tunnel, ends in secrets.items():
        assert set(ends) == {"fr", tunnel.split("-")[0]} and len(set(ends.values())) == 1, tunnel


def test_the_two_ends_of_a_wireguard_tunnel_have_the_keys_of_one_pair(site_tree: Path) -> None:
    """`vpn.kind: wireguard` in wan.yaml: VyOS takes a key only as the Base64 of 32 bytes, and an
    interface without its private key fails the commit of the edge."""

    def wireguard(doc: dict[str, Any]) -> None:
        doc["vpn"]["kind"] = "wireguard"

    edit_yaml(site_tree / "wan" / "wan.yaml", wireguard)
    private: dict[tuple[str, str], bytes] = {}
    public: dict[tuple[str, str], bytes] = {}
    for code in CODES:
        side = site.load(code, site_tree).wan
        assert side is not None
        assert list(side.tunnels) == [name.replace("vti", "wg") for name in TUNNELS[code]]
        for line in side.metadata["config"]:
            words: list[str] = shlex.split(line)
            if words[-2] == "private-key":
                private[code, words[3]] = base64.b64decode(words[-1], validate=True)
            elif words[-2] == "public-key":
                public[code, words[3]] = base64.b64decode(words[-1], validate=True)
    assert set(private) == set(public) and len(private) == 2 * 5
    assert {len(key) for key in (*private.values(), *public.values())} == {32}
    from wangen import keys  # noqa: PLC0415

    for (code, name), key in public.items():
        (far,) = [own for (other, tunnel), own in private.items() if tunnel == name and other != code]
        assert key == keys.x25519(far, (9).to_bytes(32, "little")), (code, name)


@pytest.mark.parametrize("code", CODES)
def test_the_wan_model_and_the_topology_have_one_edge(code: str, derived: dict[str, site.Site]) -> None:
    side = derived[code].wan
    assert side is not None
    edge: m.TNode = m.load_site(code).topology.node(f"{code}-fw-edge")
    # The access links are the edge's first interfaces, with the WAN model's addresses.
    assert [(i.name, i.address) for i in edge.interfaces[: len(side.uplinks)]] == list(side.uplinks)
    assert list(side.tunnels) == TUNNELS[code]
    # The source of the edge's own packets is an address that it has, inside the site's blocks.
    assert side.source == SOURCES[code]
    assert side.source in {i.address for i in edge.interfaces}
    assert any(ipaddress.ip_address(side.source) in ipaddress.ip_network(b) for b in side.blocks)
    # The committed file is read the same way: every tunnel goes to the one ruleset.
    assert edge.router.tunnels == TUNNELS[code]
    assert edge.router.config_inbound == dict.fromkeys(TUNNELS[code], "FROM-VPN")


@pytest.mark.parametrize("code", CODES)
def test_an_edge_has_one_size_in_both_of_its_topologies(code: str) -> None:
    """A run of the `wan` variant shows whether BFD holds on an edge, so the edge there needs the
    size that it has at its site: a router that waits for a CPU drops its sessions."""
    sizes: list[tuple[int, int]] = []
    for name in ("wan", f"site-{code}"):
        path: Path = TOPOLOGY / "phenix-configs" / f"topology-{name}.yml"
        hardware = node_of(m.read_yaml(path), f"{code}-fw-edge")["hardware"]
        sizes.append((hardware["vcpus"], hardware["memory"]))
    assert sizes[0] == sizes[1]


@pytest.mark.parametrize("code", CODES)
def test_the_tunnel_ruleset_drops_by_default_and_is_bound_to_no_interface(
    code: str, derived: dict[str, site.Site]
) -> None:
    acl: dict[str, Any] = sitegen.rulesets(derived[code])[f"{code}-fw-edge"]
    found: dict[str, Any] = next(rs for rs in acl["rulesets"] if rs["name"] == "FROM-VPN")
    assert found["default"] == "drop" and found["rules"][0]["stateful"] is True
    assert "FROM-VPN" not in acl["egress"].values()
    # Only the edge has the ruleset.
    for router, other in sitegen.rulesets(derived[code]).items():
        if router != f"{code}-fw-edge":
            assert "FROM-VPN" not in [rs["name"] for rs in other["rulesets"]]
    # Every rule of it is a rule between two sites, with this site's host as the destination.
    known = sitegen.fleet_rules(derived[code])
    for rule in found["rules"][1:]:
        assert f"{code}-fw-edge:FROM-VPN:{rule['id']}" in known
        assert rule["destination"]["address"] in {
            a for legs in derived[code].addresses.values() for a in legs.values()
        }


def test_the_head_office_carries_nothing_from_one_site_to_another(derived: dict[str, site.Site]) -> None:
    """Every destination of the head office's tunnel ruleset is a host of the head office."""
    acl: dict[str, Any] = sitegen.rulesets(derived["fr"])["fr-fw-edge"]
    found: dict[str, Any] = next(rs for rs in acl["rulesets"] if rs["name"] == "FROM-VPN")
    side = derived["fr"].wan
    assert side is not None
    blocks = [ipaddress.ip_network(b) for b in side.blocks]
    for rule in found["rules"][1:]:
        assert any(ipaddress.ip_address(rule["destination"]["address"]) in b for b in blocks)


def test_a_tunnel_that_goes_to_no_ruleset_is_found(site_tree: Path) -> None:
    def cut(doc: dict[str, Any]) -> None:
        host = vrouter_host(doc, "fc-fw-edge")
        host["config"] = [line for line in host["config"] if "forward filter rule 201 " not in line]

    edit_yaml(site_tree / "phenix-configs" / "scenario-site-fc.yml", cut)
    found = errors("fc", site_tree)
    assert any(
        "[fc/rulesets]" in line
        and "makes the tunnel interface vti102 and sends its packets to no ruleset" in line
        for line in found
    ), found


def test_a_tunnel_ruleset_that_no_tunnel_goes_to_is_found(site_tree: Path) -> None:
    def cut(doc: dict[str, Any]) -> None:
        host = vrouter_host(doc, "cs-fw-edge")
        host["config"] = [line for line in host["config"] if "jump-target" not in line]

    edit_yaml(site_tree / "phenix-configs" / "scenario-site-cs.yml", cut)
    found = errors("cs", site_tree)
    assert any("cs-fw-edge: ruleset FROM-VPN is defined but not bound" in line for line in found), found
    assert any("vti105 and sends its packets to no ruleset" in line for line in found), found


def test_a_rule_for_a_tunnel_that_names_no_ruleset_of_the_edge_is_found(site_tree: Path) -> None:
    def rename(doc: dict[str, Any]) -> None:
        host = vrouter_host(doc, "cs-fw-edge")
        host["config"] = [line.replace("jump-target FROM-VPN", "jump-target FROM-NOWHERE") for line in host["config"]]

    edit_yaml(site_tree / "phenix-configs" / "scenario-site-cs.yml", rename)
    found = errors("cs", site_tree)
    assert any("cs-fw-edge: ruleset FROM-NOWHERE is bound but not defined" in line for line in found), found


def test_an_open_tunnel_ruleset_is_found(site_tree: Path) -> None:
    def open_it(doc: dict[str, Any]) -> None:
        acl = vrouter_host(doc, "fc-fw-edge")["acl"]
        next(rs for rs in acl["rulesets"] if rs["name"] == "FROM-VPN")["default"] = "accept"

    edit_yaml(site_tree / "phenix-configs" / "scenario-site-fc.yml", open_it)
    found = errors("fc", site_tree)
    assert any("FROM-VPN" in line and "[fc/rulesets]" in line for line in found), found


#: The start of a rule of the forward chain in a `config` list.
FORWARD: str = "set firewall ipv4 forward filter rule"


def with_lines(tree: Path, code: str, lines: list[str]) -> list[str]:
    """The errors of a site whose edge has more lines in `config`, without the
    one that says that the file was edited."""

    def add(doc: dict[str, Any]) -> None:
        vrouter_host(doc, f"{code}-fw-edge")["config"] += lines

    edit_yaml(tree / "phenix-configs" / f"scenario-site-{code}.yml", add)
    return [line for line in errors(code, tree) if "/generated]" not in line]


def test_an_accept_before_the_rulesets_opens_the_plant_and_is_found(site_tree: Path) -> None:
    """phenix numbers its own rules from 1000. An accept with a lower number
    comes first on the router, and no ruleset sees the packet."""
    found = with_lines(site_tree, "cs", [f"{FORWARD} 10 action accept"])
    assert any("[cs/rulesets] cs-fw-edge: forward rule 10 of `config` has the action 'accept'" in line for line in found)
    # The simulator walks the rule, so each check of a path sees the open firewall.
    assert any("[cs/flows] cs-corp-ws -> cs-plc-cellar tcp/502 is allowed" in line for line in found)
    assert any("[cs/layout] no firewall stops cs-corp-ws on its way to the PLC cs-plc-cellar" in line for line in found)
    assert any("[cs/soh] blocked-path probe cs-corp-ws -> cs-plc-cellar tcp/502 is not blocked" in line for line in found)


@pytest.mark.parametrize(
    ("lines", "says"),
    [
        # The rule for the tunnel's ruleset is number 200.
        (
            [f"{FORWARD} 150 action accept", f"{FORWARD} 150 inbound-interface name vti105"],
            "forward rule 150 of `config` has the action 'accept'",
        ),
        (
            [f"{FORWARD} 10 action accept", f"{FORWARD} 10 destination port 502"],
            "forward rule 10 of `config` has words that netcheck does not know: destination port 502",
        ),
        (
            [
                f"{FORWARD} 10 action jump",
                f"{FORWARD} 10 inbound-interface name eth1",
                f"{FORWARD} 10 jump-target FROM-CS-PLANT",
            ],
            "forward rule 10 of `config` jumps for eth1, which is no tunnel",
        ),
        # The rule for the tunnel's ruleset, for the packets of one source only.
        (
            [
                "set firewall group network-group HUB network 10.40.10.0/24",
                f"{FORWARD} 200 source group network-group HUB",
            ],
            "forward rule 200 of `config` jumps only for the sources of the group HUB",
        ),
        # A ruleset that `config` makes, and a jump to it before the one to FROM-VPN.
        (
            [
                "set firewall ipv4 name OPEN default-action accept",
                f"{FORWARD} 150 action jump",
                f"{FORWARD} 150 inbound-interface name vti105",
                f"{FORWARD} 150 jump-target OPEN",
            ],
            "ruleset OPEN is bound but not defined",
        ),
        # The number of the rule that phenix writes for eth1.
        ([f"{FORWARD} 1001 action drop"], "forward rule 1001 of `config` has a number of phenix's own rules"),
        (
            [f"{FORWARD} 150 action drop", f"{FORWARD} 150 inbound-interface name 'vti*'"],
            "forward rule 150 of `config` has words that netcheck does not know",
        ),
        (
            [f"{FORWARD} 150 action drop", f"{FORWARD} 150 inbound-interface name '!eth0'"],
            "forward rule 150 of `config` has words that netcheck does not know",
        ),
        (
            [f"{FORWARD} 150 action jump", f"{FORWARD} 150 inbound-interface name vti105"],
            "forward rule 150 of `config` jumps to no ruleset",
        ),
        (
            ["set nat destination rule 10 translation address 192.168.20.12"],
            "`set nat destination rule 10 translation address 192.168.20.12` changes the firewall or the NAT",
        ),
        (
            ["set firewall ipv4 name FROM-CS-OFFICE rule 3 action accept"],
            "`set firewall ipv4 name FROM-CS-OFFICE rule 3 action accept` changes the firewall",
        ),
        (
            ["set firewall ipv4 forward filter default-action accept"],
            "`set firewall ipv4 forward filter default-action accept` changes the firewall",
        ),
        (
            ["delete firewall ipv4 name FROM-VPN default-action"],
            "`delete firewall ipv4 name FROM-VPN default-action` changes the firewall",
        ),
    ],
    ids=[
        "tunnel",
        "unknown-word",
        "jump",
        "narrow-jump",
        "first-jump",
        "phenix-number",
        "wildcard-interface",
        "other-interfaces",
        "no-target",
        "dnat",
        "ruleset",
        "default",
        "delete",
    ],
)
def test_a_line_that_can_open_a_path_past_the_rulesets_is_found(
    site_tree: Path, lines: list[str], says: str
) -> None:
    found = with_lines(site_tree, "cs", lines)
    assert any(line.startswith(f"[cs/rulesets] cs-fw-edge: {says}") for line in found), found


def test_the_drops_and_the_input_filter_of_an_edge_are_known(site_tree: Path) -> None:
    """A drop for a tunnel's sources, as the head office has it, and a filter
    for the packets that are addressed to the edge itself, open no path."""
    lines = [
        "set firewall group network-group VPN-FR network 10.10.0.0/16",
        f"{FORWARD} 100 action drop",
        f"{FORWARD} 100 inbound-interface name vti105",
        f"{FORWARD} 100 source group network-group '!VPN-FR'",
        f"{FORWARD} 100 log",
        "set firewall group interface-group ISP interface eth0",
        "set firewall ipv4 input filter default-action drop",
        "set firewall ipv4 input filter rule 10 action accept",
        "set firewall ipv4 input filter rule 10 inbound-interface group ISP",
        "set firewall ipv4 input filter rule 10 protocol esp",
    ]
    assert with_lines(site_tree, "cs", lines) == []


def test_a_drop_before_the_rulesets_that_stops_a_conduit_is_found(site_tree: Path) -> None:
    """The building network is 192.168.30.0/24. The drop takes every source
    that is not in the group, so SCADA no longer reads the building."""
    lines = [
        "set firewall group network-group BUILDING network 192.168.30.0/24",
        f"{FORWARD} 10 action drop",
        f"{FORWARD} 10 source group network-group '!BUILDING'",
    ]
    found = with_lines(site_tree, "cs", lines)
    assert any(
        "[cs/flows] cs-scada-fuxa -> cs-bas-vent udp/47808 (fuxa-bacnet): not delivered" in line
        and "cs-fw-edge `config` forward rule 10: drop" in line
        for line in found
    ), found
    assert not any("/rulesets]" in line for line in found), found


def test_a_network_outside_the_sites_blocks_is_found(site_tree: Path) -> None:
    """The edge announces only the blocks of wan.yaml, and the head office
    takes only those sources from the site's tunnels."""

    def cut(doc: dict[str, Any]) -> None:
        doc["site_blocks"]["ep-fw-edge"].remove("10.42.0.0/16")

    edit_yaml(site_tree / "wan" / "wan.yaml", cut)
    at_ep = errors("ep", site_tree)
    assert any(
        "[ep/wan-side] EP-SOC (10.42.10.0/24) is in none of the site's blocks" in line
        for line in at_ep
    ), at_ep
    assert any("ep-sensor (10.42.10.60) is in no block of this site" in line for line in at_ep), at_ep
    at_fr = errors("fr", site_tree)
    assert any("ep-sensor (10.42.10.60) is in no block of another site" in line for line in at_fr), at_fr


def test_an_access_link_that_the_two_models_number_differently_is_found(site_tree: Path) -> None:
    def swap(doc: dict[str, Any]) -> None:
        legs = node_of(doc, "fc-fw-edge")["network"]["interfaces"]
        legs[0]["address"], legs[1]["address"] = legs[1]["address"], legs[0]["address"]

    edit_yaml(site_tree / "phenix-configs" / "topology-site-fc.yml", swap)
    found = errors("fc", site_tree)
    assert any(
        "[fc/wan-side] fc-fw-edge eth0: wan.yaml has the access link's address 203.0.113.10" in line
        for line in found
    ), found


def test_a_site_without_a_tunnel_in_wan_yaml_is_an_error(site_tree: Path) -> None:
    def cut(doc: dict[str, Any]) -> None:
        doc["tunnels"] = [t for t in doc["tunnels"] if t["site"] != "cs-fw-edge"]

    edit_yaml(site_tree / "wan" / "wan.yaml", cut)
    found = errors("cs", site_tree)
    assert found and all("[cs/load]" in line for line in found), found


def test_the_lines_of_config_are_read_for_tunnels_and_their_rulesets() -> None:
    cfg = m.RouterConfig()
    m._config_lines(
        cfg,
        [
            "set interfaces vti vti7 address 10.255.0.1/31",
            "set interfaces vti vti7 description 'a tunnel; with words'",
            "set interfaces wireguard wg8 port 51820",
            "set interfaces dummy dum0 address 198.18.105.1/32",
            # A drop rule names an interface and sends its packets nowhere.
            "set firewall ipv4 forward filter rule 100 action drop",
            "set firewall ipv4 forward filter rule 100 inbound-interface name vti7",
            "set firewall ipv4 forward filter rule 200 action jump",
            "set firewall ipv4 forward filter rule 200 inbound-interface name vti7",
            "set firewall ipv4 forward filter rule 200 jump-target FROM-VPN",
            # The input chain rules what is for the router itself, not what it forwards.
            "set firewall ipv4 input filter rule 300 action jump",
            "set firewall ipv4 input filter rule 300 inbound-interface name wg8",
            "set firewall ipv4 input filter rule 300 jump-target FROM-VPN",
            "set vpn ipsec authentication psk x secret 'unclosed",
        ],
    )
    assert cfg.tunnels == ["vti7", "wg8"]
    assert cfg.config_inbound == {"vti7": "FROM-VPN"}
    assert cfg.config_forward == {
        100: m.ForwardRule(id=100, action="drop", interface="vti7"),
        200: m.ForwardRule(id=200, action="jump", interface="vti7", jump_target="FROM-VPN"),
    }
    assert cfg.config_unknown == []

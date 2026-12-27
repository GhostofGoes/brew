"""wan.yaml loads, is consistent, and equals the model that the wan-bgp spike ran."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from wangen import model, vyos

SPIKE: Path = Path(__file__).resolve().parents[3] / "spikes" / "wan-bgp"


@pytest.fixture(autouse=True)
def _loaded() -> None:
    model.load()


def test_wan_yaml_loads() -> None:
    assert len(model.ROUTERS) == 10
    assert model.BY_NAME[model.HUB].asn == 64505
    assert [tunnel.name for tunnel in model.TUNNELS] == ["fc-a", "fc-b", "ep-a", "ep-b", "cs-a"]
    assert model.KIND == model.VTI


def test_wan_yaml_equals_the_spikes_model() -> None:
    """The spike's runs are the evidence for these values, so the two must not drift."""
    sys.path.insert(0, str(SPIKE))
    try:
        import netns_lab as spike
        import vyos_sketch
    finally:
        sys.path.remove(str(SPIKE))
    # `default_requires` is the generator's own: the spike's ISPs have no condition. The spike's
    # `loopbacks` and `hub_endpoint` serve its first way to tie a tunnel to an uplink, with an
    # address of the head office for each uplink. The range uses the mark, and nothing reads them.
    # Its lab also asks `public_bgp` which edges run no BGP with an ISP. Here the links say so.
    ours = [r.model_dump(exclude={"default_requires"}) for r in model.ROUTERS]
    assert ours == [r.model_dump(exclude={"loopbacks", "public_bgp"}) for r in spike.ROUTERS]
    links = [link.model_dump() for link in spike.LINKS]
    # The one difference: the utility's router comes to this link later, and a /30 has room for two.
    (office,) = [link for link in links if (link["a"], link["b"]) == ("shadecast", "fr-fw-edge")]
    assert office["net"] == "203.0.113.0/30"
    office["net"] = "203.0.113.0/29"
    assert [link.model_dump() for link in model.LINKS] == links
    # The spike's LANs have no VLAN: it names its own.
    assert [lan.model_dump(exclude={"vlan", "vlan_id"}) for lan in model.LANS] == [
        lan.model_dump() for lan in spike.LANS
    ]
    assert [t.model_dump() for t in model.TUNNELS] == [t.model_dump(exclude={"hub_endpoint"}) for t in spike.TUNNELS]
    assert model.SITE_BLOCKS == spike.SITE_BLOCKS
    assert model.PRIVATE == spike.PRIVATE
    assert (model.HUB_ENDPOINT, model.HQ_PREFIX) == (spike.HUB_ENDPOINT, spike.HQ_PREFIX)
    assert (model.CORE_KEEPALIVE_S, model.CORE_HOLD_S, model.BFD_MULTIPLIER) == (
        spike.CORE_KEEPALIVE_S,
        spike.CORE_HOLD_S,
        spike.BFD_MULTIPLIER,
    )
    assert (model.BFD_INTERVAL_MS, model.VTI_MTU) == (vyos_sketch.BFD_INTERVAL_MS, vyos_sketch.VTI_MTU)
    for tunnel, other in zip(model.TUNNELS, spike.TUNNELS, strict=True):
        assert (tunnel.mark(), tunnel.hub_address(), tunnel.site_address()) == (
            other.mark(),
            other.hub_address(),
            other.site_address(),
        )


def small_office(doc: dict[str, Any]) -> None:
    """The head office has half of its prefix, in each place that names it."""
    half = "198.18.105.0/25"
    doc["head_office"]["prefix"] = half
    doc["routers"][6]["originates"] = [half]
    for number in (6, 7):
        doc["links"][number]["customer_prefixes"] = [half]


def without_the_office(doc: dict[str, Any]) -> None:
    """The carrier takes from its two ISPs what they originate, and nothing of their customers."""
    doc["links"][1]["customer_prefixes"] = ["203.0.113.0/24"]
    doc["links"][2]["customer_prefixes"] = ["198.18.101.0/24", "198.18.102.0/24"]


def one_more_isp(doc: dict[str, Any]) -> None:
    """An ISP behind bristlecone carries a second tunnel of cs, and the carrier does not take its prefix."""
    doc["routers"].append(
        {**doc["routers"][5], "name": "larkspur", "short": "lark", "title": "Larkspur", "asn": 64510,
         "router_id": "198.18.104.1", "originates": ["198.18.104.0/24"]}
    )  # fmt: skip
    doc["links"].append({"a": "bristlecone", "b": "larkspur", "net": "198.18.0.40/30", "relation": "customer"})
    doc["links"].append({"a": "larkspur", "b": "cs-fw-edge", "net": "198.18.104.0/30", "relation": "static"})
    doc["tunnels"].append(
        {**doc["tunnels"][4], "name": "cs-b", "via": "larkspur", "net": "10.255.0.14/31", "port": 51826, "primary": False}
    )


def one_more_isp_and_its_filter(doc: dict[str, Any]) -> None:
    one_more_isp(doc)
    doc["links"][3]["customer_prefixes"] = ["198.18.103.0/24"]


def peers_only(doc: dict[str, Any]) -> None:
    """The carrier is a peer of its three neighbors. It passes on nothing from one peer to another."""
    for number in (1, 2, 3):
        doc["links"][number]["relation"] = "peer"


def one_carrier(doc: dict[str, Any]) -> None:
    """shadecast and tumbleweed become two routers of one AS."""
    doc["routers"][3].update(asn=64500)
    doc["links"][4].update(relation="ibgp")


def from_the_head_office(link: dict[str, Any]) -> dict[str, Any]:
    """The same link, written from the end of the head office."""
    link.update(a=link["b"], b=link["a"], relation="provider")
    return link


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda doc: doc["links"][0].update(b="nobody"), "an end is not a router"),
        (lambda doc: doc["links"][0].update(relation="friend"), "relation 'friend'"),
        (lambda doc: doc["tunnels"][0].update(via="bristlecone"), "the site has no link to bristlecone"),
        (lambda doc: doc["tunnels"][1].update(port=51821), "port 51821 is used twice"),
        (lambda doc: doc["tunnels"][0].update(net="10.255.0.0/30"), "is not a /31"),
        # The port gives the routing table, and VyOS has the tables 1 to 200.
        (lambda doc: doc["tunnels"][0].update(port=51900), "port 51900 is not from 51721 to 51870"),
        (lambda doc: doc["tunnels"][0].update(port=51720), "port 51720 is not from 51721 to 51870"),
        # The host of a LAN has the eleventh host address.
        (lambda doc: doc["lans"][0].update(net="10.99.1.0/29"), "10.99.1.0/29 is too small"),
        # A block longer than /24 gets a prefix list that VyOS refuses.
        (lambda doc: doc["site_blocks"].update({"fc-fw-edge": ["10.11.0.0/25"]}), "10.11.0.0/25 is longer than /24"),
        (lambda doc: doc["vpn"].update(kind="gre"), "kind 'gre'"),
        (lambda doc: doc["site_blocks"].update({"nobody": ["10.9.0.0/16"]}), "'nobody' is not a router"),
        (lambda doc: doc["routers"][1].update(name="cb-west"), "a router name is used twice"),
        (lambda doc: doc["tunnels"][1].update(name="fc-a"), "a tunnel name is used twice: ..fc-a"),
        # A value that is no address or no network.
        (lambda doc: doc["tunnels"][0].update(net="fc"), "tunnel fc-a: 'fc' is not an IPv4 network"),
        (lambda doc: doc["head_office"].update(prefix="office"), "head_office: prefix: 'office' is not"),
        (lambda doc: doc["head_office"].update(nat_address="nat"), "head_office: nat_address: 'nat' is not"),
        (lambda doc: doc["vpn"].update(hub_endpoint="vpn"), "vpn: hub_endpoint: 'vpn' is not"),
        (lambda doc: doc["private"].append("home"), "private: 'home' is not"),
        (lambda doc: doc["routers"][2].update(originates=["isp"]), "originates of shadecast: 'isp' is not"),
        (
            lambda doc: doc["links"][6]["customer_prefixes"].append("office"),
            "link shadecast to fr-fw-edge: customer_prefixes: 'office' is not",
        ),
        (lambda doc: doc["routers"][2].update(router_id="shade"), "router_id of shadecast: 'shade' is not"),
        (
            lambda doc: doc["routers"][3].update(router_id="203.0.113.254"),
            "router_id of tumbleweed: 203.0.113.254 is that of shadecast too",
        ),
        # A link needs an address for each end, so a /31 is long enough and a /32 is too long.
        (lambda doc: doc["links"][8].update(net="203.0.113.9/32"), "link shadecast to fc-fw-edge: 203.0.113.9/32"),
        # Two of the links, the LANs, and the tunnels on one network.
        (
            lambda doc: doc["links"][9].update(net="198.18.103.0/30"),
            "link bristlecone to cs-fw-edge: 198.18.103.0/30 overlaps 198.18.103.0/30 of the link marmot",
        ),
        (
            lambda doc: doc["lans"][2].update(net="10.21.10.128/25"),
            "lan of ep-historian: 10.21.10.128/25 overlaps 10.21.10.0/24 of the lan of fc-historian",
        ),
        (
            lambda doc: doc["tunnels"][4].update(net="10.255.0.0/31"),
            "tunnel cs-a: 10.255.0.0/31 overlaps 10.255.0.0/31 of the tunnel fc-a",
        ),
        (lambda doc: doc["tunnels"][0].update(net="10.21.250.0/31"), "tunnel fc-a: 10.21.250.0/31 is in 10.21.0.0/16"),
        # The blocks decide what a site can send, so no two sites have one.
        (
            lambda doc: doc["site_blocks"]["cs-fw-edge"].append("10.21.8.0/21"),
            "site_blocks of fc-fw-edge: 10.21.0.0/16 overlaps 10.21.8.0/21 of cs-fw-edge",
        ),
        (
            lambda doc: doc["site_blocks"]["cs-fw-edge"].append("198.51.100.0/24"),
            "site_blocks of cs-fw-edge: 198.51.100.0/24 is in none of the networks of `private`",
        ),
        (
            lambda doc: doc["site_blocks"]["ep-fw-edge"].remove("10.22.0.0/16"),
            "lan of ep-historian: 10.22.30.0/24 is in no block of ep-fw-edge",
        ),
        (lambda doc: doc["site_blocks"].pop("cs-fw-edge"), "site_blocks: cs-fw-edge has tunnels and no blocks"),
        (lambda doc: doc["lans"].pop(1), "lans: fc-fw-edge has tunnels and no LAN"),
        # The tunnels of a site.
        (lambda doc: doc["tunnels"][1].update(primary=True), "tunnels of fc-fw-edge: .* it is on fc-a, fc-b"),
        (lambda doc: doc["tunnels"][4].update(primary=False), "tunnels of cs-fw-edge: .* it is on none"),
        (lambda doc: doc["tunnels"][1].update(port=51771), "tunnel fc-b: port 51771 is 50 below the port of fc-a"),
        (lambda doc: doc["tunnels"][1].update(via="shadecast"), "tunnels of fc-fw-edge: two of them go through one ISP"),
        (lambda doc: doc["routers"][8].update(asn=65020), "router ep-fw-edge: AS 65020 is that of fc-fw-edge too"),
        # The head office.
        (lambda doc: doc["vpn"].update(hub_endpoint="198.18.0.9"), "hub_endpoint 198.18.0.9 is not in 198.18.105.0/24"),
        (lambda doc: doc["routers"][6].pop("multipath"), "router fr-fw-edge: `multipath: true` belongs to"),
        (lambda doc: doc["routers"][7].update(multipath=True), "router fc-fw-edge: `multipath: true` belongs to"),
        (
            lambda doc: doc["links"][7].pop("customer_prefixes"),
            "link tumbleweed to fr-fw-edge: customer_prefixes does not have 198.18.105.0/24",
        ),
        (
            lambda doc: from_the_head_office(doc["links"][7]).pop("customer_prefixes"),
            "link fr-fw-edge to tumbleweed: customer_prefixes does not have 198.18.105.0/24",
        ),
        (
            lambda doc: doc["links"][7].update(relation="static"),
            "link tumbleweed to fr-fw-edge: relation 'static' does not make the head office a customer of tumbleweed",
        ),
        # A tunnel needs a route to both of its ends.
        (
            lambda doc: doc["links"][9].update(net="198.18.202.0/30"),
            "tunnel fc-b: 198.18.202.0/30, the link of fc-fw-edge to marmot, is in no network that marmot originates",
        ),
        (lambda doc: doc["routers"][5].pop("originates"), "tunnel cs-a: 198.18.103.0/30, .* that bristlecone"),
        (lambda doc: doc["routers"][5].update(originates=["198.18.103.0/25"]), "bristlecone: .* longer than /24"),
        (lambda doc: doc["routers"][6].pop("originates"), r"originates of fr-fw-edge: it is not \[198.18.105.0/24\]"),
        (
            lambda doc: doc["routers"][6]["originates"].append("198.18.106.0/24"),
            r"originates of fr-fw-edge: it is not \[198.18.105.0/24\]",
        ),
        (
            lambda doc: doc["routers"][7].update(originates=["198.18.107.0/24"]),
            "originates of fc-fw-edge: a site announces nothing to the internet",
        ),
        (small_office, "originates of fr-fw-edge: 198.18.105.0/25 is longer than /24"),
        (lambda doc: doc["private"].append("198.18.0.0/15"), "198.18.0.0/24 overlaps 198.18.0.0/15 of `private`"),
        (
            lambda doc: doc["links"][8].update(net="198.18.105.8/30"),
            "link shadecast to fc-fw-edge: 198.18.105.8/30 is in 198.18.105.0/24, the head office's prefix",
        ),
        (
            lambda doc: doc["links"][6].update(net="198.18.105.0/29"),
            "link shadecast to fr-fw-edge: 198.18.105.0/29 has the VPN endpoint",
        ),
        (
            lambda doc: doc["routers"][4]["originates"].append("198.18.103.0/24"),
            "tunnel cs-a: 198.18.103.0/30, .* is also in 198.18.103.0/24, which marmot originates",
        ),
        (
            lambda doc: doc["routers"][4]["originates"].append("198.18.105.0/24"),
            "originates of marmot: 198.18.105.0/24 is in 198.18.105.0/24, the head office's prefix",
        ),
        (lambda doc: doc["routers"][1].update(asn=64497), "relation 'ibgp' between AS 64496 and AS 64497"),
        # Two routers of one AS that see each other as peers pass on routes whose next hop the other cannot reach.
        (lambda doc: doc["routers"][3].update(asn=64500), "relation 'peer' between AS 64500 and AS 64500"),
        # Loop protection drops the head office's prefix on the way.
        (lambda doc: doc["routers"][5].update(asn=64505), "router fr-fw-edge: AS 64505 is that of bristlecone too"),
        (lambda doc: doc["routers"][6].update(asn=64496), "router fr-fw-edge: AS 64496 is that of cb-west too"),
        (lambda doc: doc["links"].pop(5), "tunnel fc-b: 198.18.105.0/24 of fr-fw-edge does not reach marmot"),
        (lambda doc: doc["links"][3].update(relation="static"), "tunnel cs-a: .* does not reach bristlecone"),
        (lambda doc: doc["links"].pop(3), "tunnel cs-a: .* does not reach bristlecone"),
        (peers_only, "tunnel cs-a: .* does not reach bristlecone"),
        # Two networks of one AS drop each other's routes, also where another chain of links goes round them.
        (lambda doc: doc["routers"][2].update(asn=64496), "link cb-west to shadecast: relation 'customer' between AS"),
        (lambda doc: doc["routers"][5].update(asn=64500), "router bristlecone: AS 64500 is that of shadecast too"),
        (lambda doc: doc["routers"][5].update(asn=64501), "router bristlecone: AS 64501 is that of tumbleweed too"),
        (lambda doc: doc["routers"][4].update(asn=64503), "router bristlecone: AS 64503 is that of marmot too"),
        # The head office's prefix goes out, and the site's end does not come back.
        (
            lambda doc: doc["links"][3].update(customer_prefixes=["198.18.203.0/24"]),
            "link cb-south to bristlecone: customer_prefixes does not have 198.18.103.0/24, which bristlecone",
        ),
        (
            lambda doc: doc["links"][5].update(customer_prefixes=["198.18.203.0/24"]),
            "link tumbleweed to marmot: customer_prefixes does not have 198.18.102.0/24, which marmot",
        ),
        # A list can also leave out the customer of the customer.
        (without_the_office, "tunnel cs-a: 198.18.105.0/24 of fr-fw-edge does not reach bristlecone"),
        (one_more_isp_and_its_filter, "tunnel cs-b: 198.18.104.0/24 of larkspur does not reach fr-fw-edge"),
        # The checks ping the host on the internet, so one router originates its network.
        (
            lambda doc: doc["routers"][3]["originates"].append("198.18.110.0/24"),
            "lan of inet: 198.18.110.0/24 is also in 198.18.110.0/24, which tumbleweed originates",
        ),
        (
            lambda doc: doc["routers"][0]["originates"].remove("198.18.110.0/24"),
            "lan of inet: 198.18.110.0/24 is in no network that cb-west originates",
        ),
        # A site runs BGP in its tunnels only, and the ISP would wait for a neighbor that never answers.
        (lambda doc: doc["links"][12].update(relation="customer"), "tunnel cs-a: .* has the relation 'customer'"),
        (lambda doc: doc["links"][12].update(relation="provider"), "tunnel cs-a: .* has the relation 'provider'"),
        # An entry without effect.
        (
            lambda doc: doc["links"][4].update(customer_prefixes=["198.18.101.0/24"]),
            "link shadecast to tumbleweed: customer_prefixes has no effect",
        ),
        (
            lambda doc: doc["links"][12].update(customer_prefixes=["198.18.103.0/24"]),
            "link bristlecone to cs-fw-edge: customer_prefixes has no effect",
        ),
        (lambda doc: doc["links"][12].update(bfd=True), "link bristlecone to cs-fw-edge: bfd has no effect"),
        (lambda doc: doc["links"][0].update(bfd=True), "link cb-west to cb-south: bfd has no effect"),
        (
            lambda doc: doc["routers"][6].update(default_requires=["198.18.0.0/24"]),
            "default_requires of fr-fw-edge: it has no effect",
        ),
        (
            lambda doc: doc["routers"][7].update(default_requires=["198.18.0.0/24"]),
            "default_requires of fc-fw-edge: it has no effect",
        ),
    ],
)
def test_a_wrong_entry_is_refused_by_name(tmp_path: Path, change, message: str) -> None:  # noqa: ANN001
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    change(doc)
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(model.WanError, match=message):
        model.load(path)


@pytest.mark.parametrize(
    "change",
    [
        # A link with two addresses is enough for its two ends, as on a tunnel.
        lambda doc: doc["links"][8].update(net="203.0.113.8/31"),
        lambda doc: doc["links"][8].update(net="203.0.113.8/29"),
        # Either end of a link can come first.
        lambda doc: from_the_head_office(doc["links"][7]),
        # Two routers of one carrier share its AS (cb-west and cb-south do so in the file itself).
        one_carrier,
        # Every router follows the longest prefix, so an aggregate over a customer's does no harm.
        lambda doc: doc["routers"][0]["originates"].append("198.18.0.0/16"),
        lambda doc: doc["routers"][3].update(originates=["198.18.100.0/22"]),
        # Both routers of a carrier can announce its prefix.
        lambda doc: doc["routers"][1].update(originates=["198.18.0.0/24"]),
        # The head office can give its ISP a link in its own prefix.
        lambda doc: doc["links"][6].update(net="198.18.105.248/30"),
        lambda doc: doc["links"][3].update(customer_prefixes=["198.18.103.0/24"]),
        # The customer of a customer is on the other side of two ISPs.
        one_more_isp,
        lambda doc: doc["routers"][2].update(default_requires=["198.18.0.0/24"]),
        # The tables of two sites are on two routers.
        lambda doc: doc["tunnels"][2].update(port=51771),
        # The transit carrier of one ISP is enough.
        lambda doc: doc["links"].pop(1),
        # The blocks of a site stay when its tunnels go.
        lambda doc: doc["tunnels"].pop(4),
    ],
)
def test_an_entry_that_fits_is_taken(tmp_path: Path, change) -> None:  # noqa: ANN001
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    change(doc)
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    model.load(path)
    for router in model.ROUTERS:
        assert vyos.commands(router)


@pytest.mark.parametrize(
    ("change", "key"),
    [
        (lambda doc: doc["routers"][0].update(colour="red"), "colour"),
        # Three values that no generator reads: a change to one of them would change nothing.
        (lambda doc: doc["routers"][6].update(loopbacks=["198.18.105.1/32"]), "loopbacks"),
        (lambda doc: doc["tunnels"][0].update(hub_endpoint="198.18.105.1"), "hub_endpoint"),
        (lambda doc: doc["routers"][7].update(public_bgp=False), "public_bgp"),
    ],
)
def test_an_unknown_key_is_refused(tmp_path: Path, change, key: str) -> None:  # noqa: ANN001
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    change(doc)
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(ValueError, match=f"wan.yaml: .*{key}: Extra inputs"):
        model.load(path)

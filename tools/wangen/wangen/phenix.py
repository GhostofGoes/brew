"""The `wan` variant as phenix files: the topology, the scenario, and the workflow.

The variant is the mock internet, the head office's edge, the three other site
edges, and one host on each site's LAN (docs/multisite/PLANS.md, stage 2). It
has no plant. The topology, the `bgp` blocks, and the `config` lists follow what
the wan-bgp spike ran on VyOS in CI with four routers; this is all ten.
"""

from __future__ import annotations

import ipaddress
import json
from typing import Any, Final

import yaml

from wangen import model, vyos

NAME: Final[str] = "cherrymountain-wan"
BRIDGE: Final[str] = "cherrymtn-wan"
#: The fleet's range (PLANS.md, section 3), so that the fleet can take these IDs unchanged.
VLAN_RANGE: Final[tuple[int, int]] = (100, 599)
#: The access links (a site edge to an ISP) take 500 and up; the internet's own links take 510 and up.
ACCESS_BASE: Final[int] = 500
CORE_BASE: Final[int] = 510

ROUTER_IMAGE: Final[str] = "vyos.qc2"
HOST_IMAGE: Final[str] = "cm-svc.qc2"


def is_access(link: model.Link) -> bool:
    """Whether a link joins a site's edge to an ISP."""
    return link.a in model.SITE_BLOCKS or link.b in model.SITE_BLOCKS


def link_vlan(link: model.Link) -> str:
    kind = "WAN" if is_access(link) else "INET"
    return f"{kind}-{model.BY_NAME[link.a].short}-{model.BY_NAME[link.b].short}".upper()


def vlans() -> dict[str, int]:
    """Every VLAN alias of the variant with its ID."""
    plan: dict[str, int] = {}
    access = [link for link in model.LINKS if is_access(link)]
    core = [link for link in model.LINKS if not is_access(link)]
    for base, links in ((ACCESS_BASE, access), (CORE_BASE, core)):
        for number, link in enumerate(links):
            plan[link_vlan(link)] = base + number
    for lan in model.LANS:
        plan[lan.vlan] = lan.vlan_id
    low, high = VLAN_RANGE
    aliases: dict[int, str] = {}
    for alias, vid in plan.items():
        if vid in aliases:
            raise model.WanError(f"the VLANs {aliases[vid]} and {alias} have one ID, {vid}")
        if not low <= vid <= high:
            raise model.WanError(f"the ID of the VLAN {alias}, {vid}, is outside {low} to {high}")
        aliases[vid] = alias
    return dict(sorted(plan.items(), key=lambda item: item[1]))


def _interface(name: str, vlan: str, address: str, mask: int, gateway: str = "") -> dict[str, Any]:
    entry: dict[str, Any] = {"name": name, "vlan": vlan, "address": address, "mask": mask}
    if gateway:
        entry["gateway"] = gateway
    return {**entry, "proto": "static", "type": "ethernet"}


def site_of(router: model.Router) -> str:
    """`fr`, `fc`, `ep`, or `cs` for a site's edge; `inet` for a router of the internet."""
    return router.short if router.name in model.SITE_BLOCKS else "inet"


def topology() -> dict[str, Any]:
    """The topology. A router's interfaces are in the order of its links, as its `config` list expects."""
    nodes: list[dict[str, Any]] = []
    for router in model.ROUTERS:
        interfaces = [
            _interface(eth, link_vlan(link), own, ipaddress.ip_network(link.net).prefixlen)
            for eth, link, _other, _gateway, own in vyos.uplinks(router)
        ]
        for lan in model.LANS:
            if lan.router == router.name:
                mask = ipaddress.ip_network(lan.net).prefixlen
                interfaces.append(_interface(f"eth{len(interfaces)}", lan.vlan, lan.gateway(), mask))
        nodes.append(
            {
                "type": "Router",
                "general": {"hostname": router.name, "description": f"{router.title} (AS{router.asn})"},
                "labels": {"site": site_of(router)},
                "hardware": {
                    "os_type": "vyos",
                    "drives": [{"image": ROUTER_IMAGE, "inject_partition": 3}],
                    # The size of the edge in each site's own topology, so that a run of this
                    # variant shows whether BFD holds on it.
                    "memory": 2048,
                    "vcpus": 1,
                },
                "network": {"interfaces": interfaces},
            }
        )
    for lan in model.LANS:
        router = model.BY_NAME[lan.router]
        mask = ipaddress.ip_network(lan.net).prefixlen
        nodes.append(
            {
                "type": "VirtualMachine",
                "general": {"hostname": lan.host, "description": f"A host on {lan.vlan}, behind {router.name}"},
                "labels": {"site": site_of(router)},
                "hardware": {
                    "os_type": "linux",
                    "drives": [{"image": HOST_IMAGE, "inject_partition": 1}],
                    "memory": 1024,
                    "vcpus": 1,
                },
                "network": {"interfaces": [_interface("eth0", lan.vlan, lan.host_address(), mask, lan.gateway())]},
            }
        )
    return {
        "apiVersion": "phenix.sandia.gov/v1",
        "kind": "Topology",
        "metadata": {"name": NAME},
        "spec": {"nodes": nodes},
    }


def _soh_test(name: str, condition: str, passed: str, failed: str) -> dict[str, str]:
    """One SoH test. phenix passes it when its output contains `testStdout` anywhere, so the
    text of a failure must not contain the text of a success: UNREACHED contains REACHED."""
    if passed in failed:
        raise ValueError(f"{name}: a failure prints {failed}, which contains {passed}")
    return {
        "name": name,
        "executor": "bash",
        "testScript": f"if {condition}; then\n  echo {passed}\nelse\n  echo {failed}\nfi\n",
        "testStdout": passed,
    }


def _ping_test(name: str, address: str) -> dict[str, str]:
    return _soh_test(name, f"ping -c 3 -W 2 {address} >/dev/null 2>&1", "REACHED", "NO-ANSWER")


def _both_isps_test() -> dict[str, str]:
    """The head office has the default route of each of its ISPs, and has them from BGP.

    With one of them gone, every ping still gets its answer through the other ISP.
    """
    gateways = [gateway for _eth, _link, _isp, gateway, _own in vyos.uplinks(model.BY_NAME[model.HUB])]
    patterns = ["proto bgp ", *(f"via {gateway} " for gateway in gateways)]
    checks = " && ".join(f"grep -qF '{pattern}' <<<\"$routes\"" for pattern in patterns)
    return _soh_test("default-routes-of-both-isps", f"routes=$(ip -4 route show default); {checks}", "BOTH", "MISSING")


def _session_test(tunnel: model.Tunnel) -> dict[str, str]:
    """The BGP session inside one tunnel of a site. The pings do not show that the second tunnel is down."""
    neighbor = f"vtysh -c 'show bgp neighbors {tunnel.hub_address()}'"
    return _soh_test(
        f"bgp-in-tunnel-{tunnel.name}", f"{neighbor} 2>&1 | grep -q 'BGP state = Established'", "ESTABLISHED", "DOWN"
    )


def internet_lan() -> model.Lan:
    """The LAN of the host on the internet, which the checks of the internet access ping."""
    for lan in model.LANS:
        if lan.advertise_public:
            return lan
    raise model.WanError("lans: none has `advertise_public: true`. The checks need one host on the internet")


def soh_tests() -> dict[str, list[dict[str, str]]]:
    """The pings of each site host, and what each edge must have.

    Through the VPN: every site to the head office, and the head office to every
    site. Outside the VPN: every site host to the host on the internet, which
    needs the edge's NAT and a default route. A ping takes any path that works.
    So the edges also show that no path is missing: both default routes at the
    head office, and the BGP session in each tunnel at its site.
    """
    lans = {lan.router: lan for lan in model.LANS}
    hub = lans[model.HUB]
    internet = internet_lan()
    sites = sorted({tunnel.site for tunnel in model.TUNNELS}, key=[r.name for r in model.ROUTERS].index)
    tests: dict[str, list[dict[str, str]]] = {
        hub.host: [_ping_test(f"vpn-to-{lans[site].host}", lans[site].host_address()) for site in sites]
    }
    for site in sites:
        tests[lans[site].host] = [_ping_test(f"vpn-to-{hub.host}", hub.host_address())]
    for tested in tests.values():
        tested.append(_ping_test(f"internet-to-{internet.host}", internet.host_address()))
    tests[model.HUB] = [_both_isps_test()]
    for tunnel in model.TUNNELS:
        tests.setdefault(tunnel.site, []).append(_session_test(tunnel))
    return tests


def _exec(args: str, validator: str = "") -> dict[str, Any]:
    """One `cc` command that the component waits for. A validator reads the command's output on the phenix host."""
    entry: dict[str, Any] = {"type": "exec", "args": args, "wait": True}
    if validator:
        entry["validator"] = validator
    return entry


def _cc(name: str, vms: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    return {
        "name": name,
        "type": "cc",
        "metadata": {"vms": [{"hostname": hostname, **stages} for hostname, stages in vms.items()]},
    }


def _pause(name: str, duration: str) -> dict[str, Any]:
    return {"name": name, "type": "pause", "metadata": {"duration": duration}}


def _interface_to(router: str, neighbor: str) -> str:
    """The interface of `router` on its link to `neighbor`."""
    return next(eth for eth, _link, other, _gw, _own in vyos.uplinks(model.BY_NAME[router]) if other == neighbor)


def _silence(interface: str) -> str:
    """Drop what a router forwards, sends, or receives on one interface. The link stays up."""
    table = "inet cmfault"
    return (
        f"nft add table {table}; "
        f"nft add chain {table} cm_forward '{{ type filter hook forward priority -300; }}'; "
        f"nft add chain {table} cm_input '{{ type filter hook input priority -300; }}'; "
        f"nft add chain {table} cm_output '{{ type filter hook output priority -300; }}'; "
        f"nft add rule {table} cm_forward iifname {interface} counter drop; "
        f"nft add rule {table} cm_forward oifname {interface} counter drop; "
        f"nft add rule {table} cm_input iifname {interface} counter drop; "
        f"nft add rule {table} cm_output oifname {interface} counter drop"
    )


#: `add` changes nothing when the table is there. So the repair also passes when there is
#: nothing to repair: in `cleanup` after `stop` repaired the link, and after a check that
#: failed in `configure`, before the fault.
REPAIR: str = "nft add table inet cmfault; nft delete table inet cmfault"


def _fault(name: str, router: str, interface: str) -> dict[str, Any]:
    """Silence one interface in `start`, and repair it in `stop` and `cleanup`.

    After a failure or a cancel (Ctrl+C) in `start`, phenix runs `stop` and then
    `cleanup`. After one in `configure`, it runs `cleanup` only. `phenix experiment
    scorch --cleanup` also runs that stage alone, for a run that phenix did not end
    itself, for example because the phenix container stopped.
    """
    repair = [_exec(REPAIR)]
    return _cc(name, {router: {"start": [_exec(_silence(interface))], "stop": repair, "cleanup": repair}})


REACHED: str = "grep -q ' 0% packet loss'"


def scorch() -> dict[str, Any]:
    """The fault runs of the variant, as SCORCH components and runs.

    Each run makes one fault, waits, and checks where the traffic goes and that
    every site host still reaches the head office and the internet. Then it
    repairs the fault and checks the return. A run that silences a link repairs it
    in `cleanup` too (`_fault`). The faults are those of the
    wan-bgp spike (spikes/wan-bgp/README.md), and one that the spike's reduced
    lab cannot make: an ISP that loses its transit carrier.
    """
    lans = {lan.router: lan for lan in model.LANS}
    hub = lans[model.HUB]
    internet = internet_lan()
    sites = sorted({tunnel.site for tunnel in model.TUNNELS}, key=[r.name for r in model.ROUTERS].index)
    # The site with two uplinks whose first tunnel shares an ISP with the head office.
    hub_isps = [isp for _eth, _link, isp, _gw, _own in vyos.uplinks(model.BY_NAME[model.HUB])]
    pairs = [
        (primary, backup)
        for primary in model.TUNNELS
        for backup in model.TUNNELS
        if primary.primary and primary.via == hub_isps[0] and backup.site == primary.site and backup is not primary
    ]
    if not pairs:
        raise model.WanError(
            f"tunnels: no site has its primary tunnel through {hub_isps[0]}, the head office's first ISP, and a "
            "second tunnel. The fault runs need such a site"
        )
    primary, backup = pairs[0]
    site, isp = primary.site, primary.via
    site_gateways = [gateway for _eth, _link, _isp, gateway, _own in vyos.uplinks(model.BY_NAME[site])]
    hub_gateways = [gateway for _eth, _link, _isp, gateway, _own in vyos.uplinks(model.BY_NAME[model.HUB])]
    if len(hub_gateways) != 2:
        raise model.WanError(
            f"links: the head office has {len(hub_gateways)} ISP(s). The fault runs take one of two away"
        )
    carriers = [
        model.peer_of(link, isp)[0]
        for link in model.LINKS
        if isp in (link.a, link.b) and model.relation_seen_by(link, isp) == "provider"
    ]
    if not carriers:
        raise model.WanError(f"links: {isp} has no provider. One of the fault runs takes its transit carrier away")
    carrier = carriers[0]
    # The block of the head office's own LAN.
    own_lan = ipaddress.IPv4Network(hub.net)
    block = next(net for net in model.SITE_BLOCKS[model.HUB] if own_lan.subnet_of(ipaddress.IPv4Network(net)))

    def reach() -> dict[str, list[dict[str, Any]]]:
        return {stage: [] for stage in ("configure", "start", "stop")}

    # Every site host reaches the head office's host and the internet, in every stage that lists the component.
    reach_vms: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for name in sites:
        pings = [
            _exec(f"ping -c 5 -i 0.2 -W 2 {hub.host_address()}", REACHED),
            _exec(f"ping -c 5 -i 0.2 -W 2 {internet.host_address()}", REACHED),
        ]
        reach_vms[lans[name].host] = {stage: pings for stage in reach()}
    reach_vms[hub.host] = {
        stage: [_exec(f"ping -c 5 -i 0.2 -W 2 {internet.host_address()}", REACHED)] for stage in reach()
    }
    # Without the sites' internet pings. A site whose first ISP lost its transit
    # keeps that ISP's default route, because the gateway still answers, and
    # the site then reaches the VPN and not the internet.
    vpn_vms = {host: {stage: commands[:1] for stage, commands in stages.items()} for host, stages in reach_vms.items()}

    def on(tunnel: model.Tunnel) -> dict[str, Any]:
        return _exec(f"ip route show {block}", f"grep -q 'dev {vyos.tunnel_if(model.KIND, tunnel)}'")

    def default_through(gateway: str) -> dict[str, Any]:
        return _exec("ip -4 route show default | head -1", f"grep -q 'via {gateway} '")

    both_defaults = _exec("ip -4 route show default", "[ \"$(grep -c 'nexthop via')\" = 2 ]")
    # The second route has to be there: a router that lost both has no route through the first either.
    second_default_only = _exec(
        "ip -4 route show default",
        f"routes=$(cat); grep -q 'via {hub_gateways[1]} ' <<<\"$routes\" "
        f"&& ! grep -q 'via {hub_gateways[0]} ' <<<\"$routes\"",
    )
    components = [
        _cc("reach", reach_vms),
        _cc("reach-vpn", vpn_vms),
        _pause("detect", "20s"),
        _pause("recover", "90s"),
        # The site's first uplink goes silent: its tunnel and its default route move, and return.
        _fault("site-uplink-silent", isp, _interface_to(isp, site)),
        _cc(
            "site-on-second-uplink",
            {site: {"start": [on(backup), default_through(site_gateways[1])]}},
        ),
        _cc(
            "site-on-first-uplink",
            {site: {"configure": [on(primary)], "stop": [on(primary), default_through(site_gateways[0])]}},
        ),
        # The head office's first uplink goes silent: it keeps one default route, and the site keeps its tunnel.
        _fault("head-office-uplink-silent", isp, _interface_to(isp, model.HUB)),
        _cc(
            "head-office-on-one-isp",
            {model.HUB: {"start": [second_default_only], "stop": [both_defaults]}},
        ),
        # An ISP loses its transit carrier: it takes its default route back from the head office.
        _fault("isp-loses-transit", carrier, _interface_to(carrier, isp)),
        # The head office restarts: every tunnel returns without help.
        _cc(
            "head-office-restart",
            {model.HUB: {"start": [{"type": "background", "args": "sleep 2; systemctl reboot"}]}},
        ),
        _pause("restart", "8m"),
        _cc("head-office-is-back", {model.HUB: {"start": [both_defaults]}}),
    ]
    runs = [
        {
            "name": "site-uplink-silent",
            "configure": ["reach", "site-on-first-uplink"],
            "start": ["site-uplink-silent", "detect", "site-on-second-uplink", "reach"],
            "stop": ["site-uplink-silent", "recover", "site-on-first-uplink", "reach"],
            "cleanup": ["site-uplink-silent"],
        },
        {
            "name": "head-office-uplink-silent",
            "configure": ["reach", "site-on-first-uplink"],
            "start": ["head-office-uplink-silent", "detect", "head-office-on-one-isp", "reach"],
            "stop": ["head-office-uplink-silent", "recover", "head-office-on-one-isp", "site-on-first-uplink", "reach"],
            "cleanup": ["head-office-uplink-silent"],
        },
        {
            "name": "isp-loses-transit",
            "configure": ["reach"],
            "start": ["isp-loses-transit", "detect", "head-office-on-one-isp", "reach-vpn"],
            "stop": ["isp-loses-transit", "recover", "head-office-on-one-isp", "reach"],
            "cleanup": ["isp-loses-transit"],
        },
        {
            "name": "head-office-restart",
            "configure": ["reach"],
            "start": ["head-office-restart", "restart", "head-office-is-back", "reach"],
        },
    ]
    # Through JSON, so that a command used in three stages is written three times and not as a YAML alias.
    return json.loads(json.dumps({"name": "scorch", "metadata": {"components": components, "runs": runs}}))


def scenario() -> dict[str, Any]:
    routers = {router.name: vyos.metadata(router) for router in model.ROUTERS}
    tests = soh_tests()
    return {
        "apiVersion": "phenix.sandia.gov/v2",
        "kind": "Scenario",
        "metadata": {"name": NAME, "annotations": {"topology": NAME}},
        "spec": {
            "apps": [
                {"name": "startup"},
                {
                    "name": "vrouter",
                    "hosts": [{"hostname": name, "metadata": metadata} for name, metadata in routers.items()],
                },
                {
                    "name": "soh",
                    "metadata": {
                        "startupDelay": "5m",
                        "c2Timeout": "15m",
                        "testReachability": "off",
                        # phenix runs no custom test on a host of this list, so the edges are not in it.
                        "skipHosts": [router.name for router in model.ROUTERS if router.name not in tests],
                        "hostCustomTests": tests,
                    },
                },
                scorch(),
            ]
        },
    }


def workflow() -> dict[str, Any]:
    low, high = VLAN_RANGE
    return {
        "apiVersion": "phenix.sandia.gov/v0",
        "kind": "Workflow",
        "metadata": {},
        "spec": {
            "auto": {"create": "${BRANCH_NAME}", "update": True, "restart": True},
            "topology": NAME,
            "scenario": NAME,
            "vlans": vlans(),
            "vlanRange": {"min": low, "max": high},
            "defaultBridge": BRIDGE,
        },
    }


HEADERS: Final[dict[str, str]] = {
    "topology": """\
# cherrymountain-wan: the mock internet and the company's WAN, with no plant
# (docs/multisite/PLANS.md, stage 2). Ten VyOS routers and five hosts:
#   the transit carrier (cb-west, cb-south), four ISPs (shadecast, tumbleweed,
#   marmot, bristlecone), the head office's edge (fr-fw-edge), the edges of the
#   three other sites (fc, ep, cs), one host on each site's LAN, and one host
#   on the internet.
# 15 VMs, 15 vCPUs, 25 GB. A router's interfaces are in the order that its
# `config` list in scenario-wan.yml expects.
#
# Generated by tools/wangen from topology/wan/wan.yaml. Do not edit: change wan.yaml and
# run `python -m wangen` in tools/wangen.
""",
    "scenario": """\
# cherrymountain-wan scenario (docs/multisite/PLANS.md, stage 2). The `vrouter`
# app gets two keys for each router. The `bgp` block holds BGP, its policies,
# and the BFD profile. The `config` list holds the rest: the tunnels to the head
# office, each tunnel's tie to its uplink, the discard routes, NAT, a site's
# failover default routes, the head office's source filter on each tunnel, and
# each edge's filter on its ISP links. phenix writes the block as VyOS commands
# before the lines of the list, and the router commits both at once. Both keys
# need the vrouter app of GhostofGoes/sceptre-phenix#27. The soh app pings from
# each site's host: through the VPN, and to the host on the internet. On the
# edges, it looks for both default routes of the head office and for the BGP
# session in each tunnel. The scorch app has one run for each fault. Nobody ran
# the SoH tests or the runs on VMs yet.
#
# The keys of the tunnels are placeholders derived from a fixed text, for a
# closed range. They are not secrets.
#
# Generated by tools/wangen from topology/wan/wan.yaml. Do not edit: change wan.yaml and
# run `python -m wangen` in tools/wangen.
""",
    "workflow": """\
# Workflow for the wan variant: the mock internet and the company's WAN, with
# no plant (docs/multisite/PLANS.md, stage 2). Apply it with its own branch:
#   docker exec phenix phenix workflow apply \\
#     -b cherrymountain-wan -c phenix-wan.yml cherrymountain-brewery
# The VLAN IDs are the fleet's: a site's zone keeps its ID, the access links to
# the ISPs take 500 to 506, and the internet's own links take 510 and up.
#
# Generated by tools/wangen from topology/wan/wan.yaml. Do not edit: change wan.yaml and
# run `python -m wangen` in tools/wangen.
""",
}


def render(kind: str) -> str:
    """One generated file as text."""
    document = {"topology": topology, "scenario": scenario, "workflow": workflow}[kind]()
    body = yaml.safe_dump(document, sort_keys=False, default_flow_style=False, width=10_000, allow_unicode=True)
    return HEADERS[kind] + body

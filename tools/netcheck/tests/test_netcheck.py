"""netcheck on the committed configs, and on copies with one thing broken."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import edit_yaml, node_of, ruleset, vrouter_host

from netcheck import checks, conduits, plan
from netcheck import model as m
from netcheck.sim import Net, flow, trace


def errors(findings: list[checks.Finding]) -> list[str]:
    return [f"[{f.check}] {f.message}" for f in findings if f.severity == "error"]


def run(tree: Path, variant: str = "full") -> list[str]:
    return errors(checks.run_variant(variant, tree))


def has(found: list[str], *words: str) -> bool:
    return any(all(w in line for w in words) for line in found)


def scenario(tree: Path, variant: str = "full") -> Path:
    return tree / "phenix-configs" / f"scenario-{variant}.yml"


# --- the committed files -------------------------------------------------------


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_committed_variant_is_clean(variant: str) -> None:
    assert errors(checks.run_variant(variant)) == []


@pytest.mark.parametrize("variant", plan.SLICES)
def test_committed_slice_is_clean(variant: str) -> None:
    """ci, and ferrofire: the ci slice with rio-cellar on another field device."""
    assert errors(checks.run_ci(variant=variant)) == []


def test_design_totals() -> None:
    assert len(plan.nodes_for("lite")) == 37
    assert plan.totals("lite") == (37, 45, 69)
    assert plan.totals("full") == (44, 68, 160)


def test_every_design_flow_is_traced_both_ways() -> None:
    v: m.Variant = m.load_variant("full")
    net: Net = Net(v.topology)
    seen: int = 0
    for cd in conduits.CONDUITS:
        if not cd.enforced:
            continue
        for src, dst, proto, port in conduits.expand(cd, "full"):
            fwd, rev = flow(net, src, dst, proto, port, dst_ip=cd.dst_ip)
            assert fwd.result == "allowed", (cd.id, src, dst, fwd)
            assert rev is not None
            assert rev.result in ("allowed", "local"), (cd.id, src, dst, rev)
            seen += 1
    assert seen > 100


def test_dnp3_crosses_ipsec_and_both_firewalls() -> None:
    v: m.Variant = m.load_variant("full")
    fwd = trace(Net(v.topology), "utility-derms", "10.20.15.10", "tcp", 20000)
    assert fwd.result == "allowed"
    assert fwd.path == ["utility-derms", "util-rtr", "fw-edge", "fw-ot", "rtu-der"]
    assert fwd.fw_in == {"util-rtr": "eth1", "fw-edge": "eth0", "fw-ot": "eth0"}


def test_snat_is_undone_for_the_reply() -> None:
    v: m.Variant = m.load_variant("full")
    fwd, rev = flow(Net(v.topology), "corp-ws", "inet-traffic", "tcp", 443)
    assert fwd.snat == [("fw-edge", "203.0.113.2", "10.10.10.10")]
    assert rev is not None
    assert rev.result == "allowed"
    assert rev.final_node == "corp-ws"


def test_wireguard_dnat_reaches_dmz_vpn() -> None:
    v: m.Variant = m.load_variant("full")
    fwd = trace(Net(v.topology), "vendor-ws", "203.0.113.2", "udp", 51820)
    assert fwd.result == "allowed"
    assert fwd.final_node == "dmz-vpn"
    assert trace(Net(v.topology), "vendor-ws", "203.0.113.2", "udp", 51821).result == "local"


# --- one thing broken -----------------------------------------------------------


def test_a_missing_rule_fails_its_conduit(tree: Path) -> None:
    def drop_dnp3(doc: dict[str, Any]) -> None:
        rs = ruleset(doc, "fw-ot", "FROM-DMZ")
        rs["rules"] = [r for r in rs["rules"] if not r.get("description", "").startswith("dnp3")]

    edit_yaml(scenario(tree), drop_dnp3)
    found: list[str] = run(tree)
    assert has(found, "utility-derms -> rtu-der", "(dnp3)", "not delivered")
    assert has(found, "fw-ot", "dnp3", "no") or has(found, "(dnp3)")


def test_an_extra_rule_is_an_uncovered_path(tree: Path) -> None:
    def open_hmi_to_plc(doc: dict[str, Any]) -> None:
        rs = ruleset(doc, "fw-ot", "FROM-HMI")
        rs["rules"].append(
            {
                "id": 990,
                "action": "accept",
                "description": "oops: HMI to the cellar PLC",
                "protocol": "tcp",
                "source": {"address": "10.20.20.0/24"},
                "destination": {"address": "10.20.10.12", "port": 502},
            }
        )

    edit_yaml(scenario(tree), open_hmi_to_plc)
    found: list[str] = run(tree)
    assert has(found, "hmi-brewhouse -> plc-cellar tcp/502", "no conduit covers it")
    assert has(found, "rule 990", "matches no conduit flow")


def test_a_default_accept_is_caught(tree: Path) -> None:
    def accept_corp(doc: dict[str, Any]) -> None:
        ruleset(doc, "fw-edge", "FROM-CORP")["default"] = "accept"

    edit_yaml(scenario(tree), accept_corp)
    found: list[str] = run(tree)
    assert has(found, "FROM-CORP", "default is accept")
    assert has(found, "corp-ws", "no conduit covers it")


def test_a_missing_route_is_a_gap(tree: Path) -> None:
    def no_ot_route(doc: dict[str, Any]) -> None:
        n = node_of(doc, "fw-edge")
        n["network"]["routes"] = [
            r for r in n["network"]["routes"] if r["destination"] != "10.20.0.0/16"
        ]

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", no_ot_route)
    found: list[str] = run(tree)
    assert has(found, "utility-derms -> rtu-der", "no-route")
    assert has(found, "fw-edge", "routes is")


def test_a_duplicate_address_is_caught(tree: Path) -> None:
    def clash(doc: dict[str, Any]) -> None:
        node_of(doc, "ews")["network"]["interfaces"][0]["address"] = "10.20.30.11"

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", clash)
    found: list[str] = run(tree)
    assert has(found, "10.20.30.11 on both")
    assert has(found, "ews", "interfaces")


def test_a_wrong_vlan_id_is_caught(tree: Path) -> None:
    edit_yaml(tree / "phenix.yml", lambda d: d["spec"]["vlans"].update({"OPS": 150}))
    assert has(run(tree), "VLAN OPS is 150")


def test_a_removed_probe_is_caught(tree: Path) -> None:
    def drop(doc: dict[str, Any]) -> None:
        app = next(a for a in doc["spec"]["apps"] if a["name"] == "soh")
        tests = app["metadata"]["testCustomReachability"]
        app["metadata"]["testCustomReachability"] = [
            t for t in tests if not (t["src"] == "utility-derms" and t["port"] == 20000)
        ]

    edit_yaml(scenario(tree), drop)
    assert has(run(tree), "no testCustomReachability for utility-derms -> rtu-der")


@pytest.mark.parametrize("key", ["hostServices", "hostProcesses", "hostCustomTests", "skipHosts"])
def test_a_check_on_an_unknown_host_is_caught(tree: Path, key: str) -> None:
    """phenix passes over it, and the State of Health stays green."""

    def misspell(doc: dict[str, Any]) -> None:
        md = next(a for a in doc["spec"]["apps"] if a["name"] == "soh")["metadata"]
        if isinstance(md[key], list):
            md[key].append("ot-svcc")
        else:
            md[key]["ot-svcc"] = md[key].pop("ot-svc")

    edit_yaml(scenario(tree), misspell)
    assert has(run(tree), f"{key}: unknown host ot-svcc")


@pytest.mark.parametrize(
    ("vlans", "said"),
    [(plan.MIRRORED[1:], "does not copy OPS to"), ((*plan.MIRRORED, "CORP"), "CORP is not")],
)
def test_the_mirror_copies_the_monitored_vlans(tree: Path, vlans: tuple[str, ...], said: str) -> None:
    """Malcolm is blind to a zone that is not in the list."""

    def change(doc: dict[str, Any]) -> None:
        app = next(a for a in doc["spec"]["apps"] if a["name"] == "mirror")
        app["hosts"][0]["metadata"]["vlans"] = list(vlans)

    edit_yaml(scenario(tree), change)
    assert has(run(tree), said)


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda app: app.update(hosts=[]), "must copy to malcolm"),
        (lambda app: app["hosts"][0].update(hostname="wazuh"), "must copy to malcolm"),
        (lambda app: app["hosts"][0]["metadata"].update(interface="IF1"), "interface must be mirror"),
        (lambda app: app["hosts"][0]["metadata"].pop("setupOVS"), "needs setupOVS"),
    ],
    ids=["no host", "another host", "another interface", "no OVS"],
)
def test_the_mirror_reaches_the_capture_interface(
    tree: Path, change: Callable[[dict[str, Any]], Any], said: str
) -> None:
    def edit(doc: dict[str, Any]) -> None:
        change(next(a for a in doc["spec"]["apps"] if a["name"] == "mirror"))

    edit_yaml(scenario(tree), edit)
    assert has(run(tree), said)


def test_a_negative_test_for_an_open_path_is_caught(tree: Path) -> None:
    # hmi-brewhouse -> scada-fuxa:1881 is a conduit; claim it is blocked.
    def lie(doc: dict[str, Any]) -> None:
        app = next(a for a in doc["spec"]["apps"] if a["name"] == "soh")
        tests = app["metadata"]["hostCustomTests"]["hmi-brewhouse"]
        tests.append(dict(tests[0], name="blocked-scada-fuxa-1881"))

    edit_yaml(scenario(tree), lie)
    assert has(run(tree), "blocked-scada-fuxa-1881", "not in the blocked-path list")


def test_a_wait_cycle_is_caught(tree: Path) -> None:
    def cycle(doc: dict[str, Any]) -> None:
        node_of(doc, "plc-cellar")["delay"] = {"c2": [{"hostname": "scada-fuxa", "useUUID": False}]}

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", cycle)
    assert has(run(tree), "plc-cellar waits for scada-fuxa", "later in boot order")


def test_the_ntp_label_is_caught(tree: Path) -> None:
    def label(doc: dict[str, Any]) -> None:
        node_of(doc, "ot-svc")["labels"]["ntp-server"] = "IF0"

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", label)
    assert has(run(tree), "ntp-server label")


def test_a_wrong_ipsec_peer_is_caught(tree: Path) -> None:
    def wrong(doc: dict[str, Any]) -> None:
        vrouter_host(doc, "util-rtr")["ipsec"][0]["remote"] = "203.0.113.9"

    edit_yaml(scenario(tree), wrong)
    assert has(run(tree), "util-rtr", "IPsec remote")


def test_each_wrong_setting_is_named(tree: Path) -> None:
    """One run on a copy with many mistakes, each of which only its own check reports."""

    def mistakes(doc: dict[str, Any]) -> None:
        apps = {a["name"]: a for a in doc["spec"]["apps"]}
        wireguard = {h["hostname"]: h["metadata"] for h in apps["wireguard"]["hosts"]}
        wireguard["vendor-ws"]["peers"][0]["allowed_ips"] = "10.10.20.11/32, 10.20.0.0/16"
        wireguard["dmz-vpn"]["peers"][0]["allowed_ips"] = "0.0.0.0/0"
        for host in wireguard.values():
            host["boot"] = False
        vrouter_host(doc, "util-rtr")["ipsec"][0]["tunnels"][0]["remote"] = "10.20.0.0/16"
        for router in ("isp-rtr", "util-rtr"):
            vrouter_host(doc, router)["emulators"].pop()
        ruleset(doc, "fw-ot", "FROM-DMZ")["rules"].pop(0)
        blocked = [
            t
            for tests in apps["soh"]["metadata"]["hostCustomTests"].values()
            for t in tests
            if t["name"].startswith("blocked-")
        ]
        blocked[0]["testStdout"] = "ALLOWED"
        blocked[1]["testScript"] = blocked[1]["testScript"].replace("/dev/tcp/10.", "/dev/tcp/11.")

    def no_execute_bit(doc: dict[str, Any]) -> None:
        for injection in node_of(doc, "fw-ot")["injections"]:
            injection["permissions"] = "0644"

    edit_yaml(scenario(tree), mistakes)
    edit_yaml(tree / "phenix-configs" / "topology-core.yml", no_execute_bit)
    found: list[str] = run(tree)
    unnamed: list[str] = [
        words
        for words in (
            "vendor-ws AllowedIPs must admit dmz-jump",  # not the OT networks
            "dmz-vpn peer AllowedIPs must be the vendor tunnel address only",
            "vendor-ws wireguard needs boot: true",
            "dmz-vpn wireguard needs boot: true",
            "IPsec tunnels must mirror",  # or DNP3 does not pass
            "isp-rtr netem must cover eth0 and eth1",
            "util-rtr netem must cover eth0 and eth1",
            "fw-ot FROM-DMZ: the first rule must be the stateful accept",
            "must expect DROPPED",  # a blocked-path test that passes on an open path
            "does not connect to",  # or one that tries another address
            "must be injected 0755 to run",
        )
        if not has(found, words)
    ]
    assert unnamed == []


def test_a_rule_without_a_protocol_is_caught(tree: Path) -> None:
    """phenix then writes the port without a protocol, and VyOS refuses the
    whole firewall commit."""

    def drop(doc: dict[str, Any]) -> None:
        del ruleset(doc, "fw-ot", "FROM-OPS")["rules"][1]["protocol"]

    edit_yaml(scenario(tree), drop)
    assert has(run(tree), "fw-ot FROM-OPS rule", "protocol None is not tcp or udp")


@pytest.mark.parametrize(
    ("host", "path", "key"),
    [
        ("fw-edge", ("dnat", 0), "srcPort"),
        ("fw-edge", ("ipsec", 0), "secret"),
        ("fw-edge", ("ipsec", 0, "tunnels", 0), "protocol"),
        ("fw-ot", ("acl", "rulesets", 0), "defaultAction"),
        ("fw-ot", ("acl", "rulesets", 0, "rules", 1), "dstPort"),
        ("fw-ot", ("acl", "rulesets", 0, "rules", 1, "destination"), "ports"),
        ("isp-rtr", ("emulators", 0), "jitter"),
    ],
)
def test_an_unknown_vrouter_setting_is_caught(
    tree: Path, host: str, path: tuple[str | int, ...], key: str
) -> None:
    """A misspelled key is lost in phenix, and one that phenix knows (a source
    port on the DNAT rule, a secret on one IPsec peer) changes the router."""

    def add(doc: dict[str, Any]) -> None:
        at: Any = vrouter_host(doc, host)
        for step in path:
            at = at[step]
        at[key] = 1

    edit_yaml(scenario(tree), add)
    assert has(run(tree), "[full/load]", f"bad vrouter settings of {host}", key)


def test_an_ntp_reply_without_a_route_is_caught(tree: Path) -> None:
    def no_route(doc: dict[str, Any]) -> None:
        del node_of(doc, "inet-traffic")["network"]["routes"]

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", no_route)
    assert has(run(tree), "ntp: the reply of inet-traffic does not reach utility-derms", "isp-rtr")


def test_an_ntp_source_behind_a_firewall_is_caught(tree: Path) -> None:
    def wrong_source(doc: dict[str, Any]) -> None:
        app = next(a for a in doc["spec"]["apps"] if a["name"] == "ntp")
        host = next(h for h in app["hosts"] if h["hostname"] == "corp-ws")
        host["metadata"]["source"] = {"hostname": "ot-svc", "interface": "IF0"}

    edit_yaml(scenario(tree), wrong_source)
    assert has(run(tree), "ntp: corp-ws cannot reach ot-svc", "FROM-CORP")


def test_a_probe_with_the_packet_of_another_protocol_is_caught(tree: Path) -> None:
    def swap(doc: dict[str, Any]) -> None:
        app = next(a for a in doc["spec"]["apps"] if a["name"] == "soh")
        udp = [t for t in app["metadata"]["testCustomReachability"] if t["proto"] == "udp"]
        ntp = next(t for t in udp if t["port"] == 123)
        next(t for t in udp if t["port"] == 53)["udpPacketBase64"] = ntp["udpPacketBase64"]

    edit_yaml(scenario(tree), swap)
    assert has(run(tree), "'udp', 53", "udpPacketBase64 is not the packet of its conduit")


@pytest.mark.parametrize("variant", ["full", "lite"])
@pytest.mark.parametrize(("leap", "passes"), [("Normal", True), ("Not synchronised", False)])
def test_the_chrony_check_needs_a_synchronized_clock(
    repo: Path, tmp_path: Path, variant: str, leap: str, passes: bool
) -> None:
    """chronyc prints the `Leap status` label in every state."""
    chronyc: Path = tmp_path / "chronyc"
    chronyc.write_text(f"#!/bin/sh\necho 'Stratum         : 10'\necho 'Leap status     : {leap}'\n")
    chronyc.chmod(0o755)
    doc: dict[str, Any] = m.read_yaml(scenario(repo / "topology", variant))
    soh = next(a for a in doc["spec"]["apps"] if a["name"] == "soh")["metadata"]
    test = next(t for t in soh["hostCustomTests"]["ot-svc"] if t["name"] == "chrony-serving")
    out: str = subprocess.run(
        ["bash", "-c", test["testScript"]],
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    assert (test["testStdout"] in out) is passes


def test_a_stale_dns_zone_is_caught(tree: Path) -> None:
    hosts: Path = tree / "phenix-injects" / "ot-svc" / "plant.hosts"
    hosts.write_text(hosts.read_text().replace("10.20.30.12 ews", "10.20.30.99 ews"))
    assert has(run(tree), "plant.hosts", "ews")


def test_a_mgmt_host_in_the_dns_zone_is_caught(tree: Path) -> None:
    """Every plant zone can ask ot-svc, and MGMT is the simulation's back-plane."""
    hosts: Path = tree / "phenix-injects" / "ot-svc" / "plant.hosts"
    hosts.write_text(hosts.read_text() + "172.16.10.1 sim-ctl\n")
    assert has(run(tree), "plant.hosts", "sim-ctl", "MGMT")


def test_a_bad_address_in_the_dns_zone_is_a_finding(tree: Path) -> None:
    """netcheck names the line instead of stopping there."""
    hosts: Path = tree / "phenix-injects" / "ot-svc" / "plant.hosts"
    hosts.write_text(hosts.read_text() + "10.20.30.313 spare\n")
    assert has(run(tree), "plant.hosts", "spare", "10.20.30.313")


def test_a_missing_inject_is_caught(tree: Path) -> None:
    (tree / "phenix-injects" / "bbmd" / "cm_bbmd.py").unlink()
    assert has(run(tree), "missing phenix-injects/bbmd/cm_bbmd.py")


def test_two_injections_with_one_destination_are_caught(tree: Path) -> None:
    def collide(doc: dict[str, Any]) -> None:
        injections = node_of(doc, "bas-bbmd")["injections"]
        injections[1]["dst"] = injections[0]["dst"]

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", collide)
    assert has(run(tree), "bas-bbmd: two injections write /etc/default/cm-bbmd")


@pytest.mark.parametrize("mode", ["0000", "0200", "rw-r--r--"])
def test_an_injection_that_its_owner_cannot_read_is_caught(tree: Path, mode: str) -> None:
    def lock(doc: dict[str, Any]) -> None:
        node_of(doc, "bas-bbmd")["injections"][0]["permissions"] = mode

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", lock)
    assert has(run(tree), "bas-bbmd: /etc/default/cm-bbmd has mode", mode)


def test_lite_checks_run_without_the_soc(tree: Path) -> None:
    assert run(tree, "lite") == []


def test_a_router_script_run_from_slash_config_is_caught(tree: Path) -> None:
    """VyOS bind-mounts /opt/vyatta/etc/config over /config, so a file injected
    into boot/vyos/rw/config/ is not under /config in the running router."""

    def old_path(doc: dict[str, Any]) -> None:
        node_of(doc, "fw-ot")["commands"] = [
            "exec sg vyattacfg -c /config/scripts/custom/cm-vyos-config.sh"
        ]

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", old_path)
    found: list[str] = run(tree)
    assert has(found, "router-commands", "fw-ot", "/config/scripts/custom/")
    assert has(found, "router-commands", "fw-ot", "no commands entry")


def test_a_router_script_that_nothing_runs_is_caught(tree: Path) -> None:
    def drop(doc: dict[str, Any]) -> None:
        del node_of(doc, "isp-rtr")["commands"]

    edit_yaml(tree / "phenix-configs" / "topology-core.yml", drop)
    assert has(run(tree), "router-commands", "isp-rtr", "no commands entry")


@pytest.mark.parametrize(
    ("variant", "workflow"),
    [("lite", "phenix-lite.yml"), ("ci", "phenix-ci.yml"), ("ferrofire", "phenix-ferrofire.yml")],
)
def test_a_bridge_shared_with_another_variant_is_caught(tree: Path, variant: str, workflow: str) -> None:
    """phenix refuses a second stored experiment on a non-default bridge."""

    def shared(doc: dict[str, Any]) -> None:
        doc["spec"]["defaultBridge"] = plan.BRIDGES["full"]

    edit_yaml(tree / workflow, shared)
    found: list[str] = errors(checks.run_ci(tree, variant)) if variant in plan.SLICES else run(tree, variant)
    assert has(found, f"{variant}/workflow", "defaultBridge must be", plan.BRIDGES[variant])


def test_bridges_are_distinct_and_fit_an_interface_name() -> None:
    assert len(set(plan.BRIDGES.values())) == len(plan.BRIDGES)
    assert all(len(b) <= plan.MAX_BRIDGE_NAME for b in plan.BRIDGES.values())


def scorch_component(doc: dict[str, Any], name: str) -> dict[str, Any]:
    app: dict[str, Any] = next(a for a in doc["spec"]["apps"] if a["name"] == "scorch")
    return next(c for c in app["metadata"]["components"] if c["name"] == name)


def test_a_soh_component_without_network_config_is_caught(tree: Path) -> None:
    """phenix runs the reachability tests only when network-config is checked."""

    def drop(doc: dict[str, Any]) -> None:
        scorch_component(doc, "health-check")["metadata"]["checks"].remove("network-config")

    edit_yaml(scenario(tree), drop)
    assert has(run(tree), "scorch", "health-check", "network-config")


def test_an_unknown_scorch_component_is_caught(tree: Path) -> None:
    def rename(doc: dict[str, Any]) -> None:
        scorch_component(doc, "settle")["name"] = "settle-down"

    edit_yaml(scenario(tree), rename)
    assert has(run(tree), "scorch", "vendor-maintenance", "no component named settle")


def test_a_capture_that_never_stops_is_caught(tree: Path) -> None:
    def never_stop(doc: dict[str, Any]) -> None:
        app: dict[str, Any] = next(a for a in doc["spec"]["apps"] if a["name"] == "scorch")
        run_md: dict[str, Any] = next(
            r for r in app["metadata"]["runs"] if r["name"] == "utility-outage"
        )
        run_md["stop"].remove("pcap-utility-outage")

    edit_yaml(scenario(tree), never_stop)
    assert has(run(tree), "scorch", "pcap-utility-outage", "never stops")


def test_wazuh_agents_are_the_hosts_with_a_conduit_to_the_manager(repo: Path) -> None:
    """plant.yaml's Wazuh agent allowlist (which alone gets the enrollment
    password) is exactly the hosts that reach wazuh on TCP 1514 through a
    conduit, plus the hosts that share its SOC VLAN and have an agent in their
    image (the range's own cm-* images; soc-purple's upstream Kali image has
    none). bas-bbmd has no conduit and is not an agent."""
    doc: dict[str, Any] = m.read_yaml(repo / "topology" / "plant" / "plant.yaml")
    agents: set[str] = set(doc["variants"]["full"]["app"]["wazuh"]["agents"])
    reach: set[str] = {
        src
        for c in conduits.CONDUITS
        for src, dst, proto, port in conduits.expand(c, "full")
        if dst == "wazuh" and proto == "tcp" and port == 1514
    }
    soc: set[str] = {
        n.name for n in plan.hosts_in("SOC", "full") if not n.is_router and n.image.startswith("cm-")
    } - {"wazuh"}
    assert "soc-purple" not in soc and plan.NODE_BY_NAME["soc-purple"].image == "kali-purple.qc2"
    assert agents == (reach | soc) - {"wazuh"}
    assert "bas-bbmd" not in agents


# --- reading the configs ---------------------------------------------------------


def test_a_reader_of_a_config_gets_its_own_document_and_sees_an_edit(tmp_path: Path) -> None:
    path: Path = tmp_path / "topology.yml"
    path.write_text("spec: {nodes: [a]}\n")
    m.read_yaml(path)["spec"]["nodes"].append("b")
    assert m.read_yaml(path) == {"spec": {"nodes": ["a"]}}
    path.write_text("spec: {nodes: [c]}\n")
    assert m.read_yaml(path) == {"spec": {"nodes": ["c"]}}


def test_a_second_variant_parses_no_config_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every load goes through all the configs, which are more with each site of the fleet."""
    parsed: list[str] = []
    load = m.yaml.load

    def count(text: str, Loader: Any) -> Any:  # noqa: N803 - the name of the parameter in PyYAML
        parsed.append(text)
        return load(text, Loader)

    monkeypatch.setattr(m.yaml, "load", count)
    m._parsed.cache_clear()
    m.load_variant("full")
    assert len(parsed) == len(set(parsed)) > 10
    first: int = len(parsed)
    m.load_variant("lite")
    assert len(parsed) == first

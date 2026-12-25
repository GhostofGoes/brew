"""The Suricata rules and the Zeek script of Malcolm agree with the topology (DESIGN.md 10.2 and 14)."""

from __future__ import annotations

import ipaddress
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from soc_paths import INJECTS, dnp3_outputs, node_ip, repo, topology_nodes  # noqa: F401 (the fixtures are used by name)

MALCOLM: Path = INJECTS / "malcolm"
RULES: Path = MALCOLM / "cherrymountain.rules"
ZEEK: Path = MALCOLM / "zeek" / "cherrymountain.zeek"
SID: re.Pattern[str] = re.compile(r"sid:\s*(\d+)")


def rule_lines() -> list[str]:
    return [line for line in RULES.read_text().splitlines() if line.startswith(("alert", "drop"))]


def field_interfaces(nodes: dict[str, dict]) -> list[dict]:
    """Every interface on a FIELD-* or DERLINK VLAN in the topology (DESIGN.md 10.2)."""
    return [
        iface
        for node in nodes.values()
        for iface in node.get("network", {}).get("interfaces", [])
        if str(iface.get("vlan", "")).startswith("FIELD-") or iface.get("vlan") == "DERLINK"
    ]


def network(interface: dict) -> str:
    return str(ipaddress.ip_network(f"{interface['address']}/{interface['mask']}", strict=False))


def zone(nodes: dict[str, dict], hostname: str) -> str:
    """The network of a host's first interface."""
    return network(nodes[hostname]["network"]["interfaces"][0])


def in_order(members: str) -> str:
    """An address or a port of a rule's header, or a list of them, in one order: `![b,a]` is `![a,b]`."""
    negation = "!" if members.startswith("!") else ""
    return f"{negation}[{','.join(sorted(members.removeprefix('!').strip('[]').split(',')))}]"


def zeek_constant(name: str) -> set[str]:
    """The members of a set that the Zeek script defines, or its one value."""
    value = re.search(rf"const {name}: [^=]+= (?:\{{(.*?)\}}|(\S+)) &redef;", ZEEK.read_text(), re.S)
    assert value, f"no constant {name}"
    return {member.strip() for member in (value[1] or value[2]).split(",") if member.strip()}


def test_every_rule_has_a_unique_custom_sid() -> None:
    sids = [int(m.group(1)) for line in rule_lines() for m in [SID.search(line)] if m]
    assert len(sids) == len(rule_lines()), "a rule has no sid"
    assert len(sids) == len(set(sids)), "sids must be unique"
    # The malcolm spike found that sids from 1000001 up clash with Malcolm's own OT rules, and
    # that 9000101 to 9000103 are its own test rules.
    assert min(sids) >= 9000110
    assert all(sid < 9000200 for sid in sids)


def test_every_rule_has_a_message_and_a_use_case() -> None:
    for line in rule_lines():
        assert 'msg:"CM ' in line
        assert "metadata:cm_usecase" in line, line[:80]


def test_the_tcp_rules_test_no_direction() -> None:
    """`to_server` never matches on a session that was open before Suricata started and
    whose first packet came from the server. The header names the server's port instead."""
    rules = [line for line in rule_lines() if line.startswith("alert tcp") and "established" in line]
    assert rules
    for rule in rules:
        assert "flow:established;" in rule, rule[:90]
        assert re.search(r"-> \S+ (\d+|\[\d+,\d+\]) \(", rule), rule[:90]


def test_the_field_inventory_matches_the_topology(topology_nodes: dict[str, dict]) -> None:
    expected = {str(iface["address"]) for iface in field_interfaces(topology_nodes)}
    assert len(expected) == 17, expected
    assert zeek_constant("field_inventory") == expected


def test_every_rule_names_its_hosts_and_its_port(topology_nodes: dict[str, dict]) -> None:
    """A host too many in a `![...]` source is a blind spot, and one too few alerts on normal
    traffic: plc-utilities, for example, writes its RIO every scan. The pcaps have one host and
    one port per rule and show neither."""

    def host(name: str, interface: str = "IF0") -> str:
        return node_ip(topology_nodes, name, interface)

    def but(*hosts: str) -> str:
        return f"![{','.join(hosts)}]"

    scada, ews, ot_svc, bas_fuxa = host("scada-fuxa"), host("ews"), host("ot-svc"), host("bas-fuxa")
    jump, derms, tunnel = host("dmz-jump"), host("utility-derms"), "10.99.0.0/24"
    ctrl, bas = zone(topology_nodes, "plc-cellar"), zone(topology_nodes, "bas-fuxa")
    masters = [host(name, "IF1") for name in topology_nodes if name.startswith(("plc-", "rtu-"))]
    bbmds_only = (but(ot_svc, host("bas-bbmd")), "any", "47808")
    fields = field_interfaces(topology_nodes)
    new_hosts = {network(interface) for interface in fields} | {f"!{interface['address']}" for interface in fields}
    expected: dict[int, tuple[str, str, str]] = {
        9000110: (but(scada, ews, *masters), "any", "502"),
        9000111: (but(scada, ews), "any", "102"),
        9000112: (but(ews), "any", "102"),
        9000113: (but(bas_fuxa, ews), "any", "47808"),
        9000114: (but(bas_fuxa, ews), "any", "47808"),
        9000115: ("any", "any", "47808"),
        9000116: ("any", "any", "47808"),
        **dict.fromkeys(range(9000120, 9000126), bbmds_only),
        9000126: (but(scada, ews, ot_svc, bas), bas, "47808"),
        9000127: (bas, but(scada, ews, ot_svc, bas), "47808"),
        **dict.fromkeys(range(9000130, 9000134), (but(derms), "any", "any")),
        **dict.fromkeys(range(9000134, 9000138), (derms, "any", "any")),
        9000138: ("any", "any", "any"),
        9000139: ("any", "any", "any"),
        9000144: ("any", "any", "any"),
        9000140: (f"[{','.join(new_hosts)}]", "any", "any"),
        9000141: (but(scada, ews), host("plc-brewhouse"), "4840"),
        9000142: (but(scada, ews), host("plc-brewhouse"), "4840"),
        9000143: ("any", host("relay-main"), "23"),
        9000150: (but(ews), ctrl, "8443"),
        9000151: (ews, ctrl, "8443"),
        9000160: ("any", host("dmz-vpn"), "51820"),
        9000161: (tunnel, jump, "443"),
        9000162: (tunnel, but(jump), "any"),
        9000163: (jump, ews, "[3389,22]"),
        9000164: (but(jump), ews, "[3389,22]"),
        9000165: ("any", but(ews), "22"),
        9000170: (but(host("plc-utilities", "IF1")), host("rio-utilities"), "502"),
        9000171: ("any", ctrl, "502"),
        9000172: (but(scada), host("plc-utilities"), "502"),
        9000173: (but(scada), host("plc-cellar"), "502"),
        9000174: (but(host("plc-cellar", "IF1")), host("rio-cellar"), "502"),
    }
    headers: dict[int, list[str]] = {}
    for line in rule_lines():
        _action, _protocol, source, _any, _arrow, destination, port = line.partition(" (")[0].split()
        sid = SID.search(line)
        assert sid is not None, line
        headers[int(sid[1])] = [in_order(source), in_order(destination), in_order(port)]
    assert headers == {sid: [in_order(part) for part in parts] for sid, parts in expected.items()}


def test_the_lists_of_the_zeek_script_match_the_topology(topology_nodes: dict[str, dict]) -> None:
    scada, ews, ot_svc, bas_fuxa, bas_bbmd, jump = (
        node_ip(topology_nodes, name) for name in ("scada-fuxa", "ews", "ot-svc", "bas-fuxa", "bas-bbmd", "dmz-jump")
    )
    expected: dict[str, set[str]] = {
        "bbmd_hosts": {ot_svc, bas_bbmd},
        "bacnet_writers": {bas_fuxa, ews},
        "bacnet_ops_peers": {scada, ews, ot_svc},
        "bacnet_ops_net": {zone(topology_nodes, "ews")},
        "bacnet_bas_net": {zone(topology_nodes, "bas-fuxa")},
        "field_nets": {network(interface) for interface in field_interfaces(topology_nodes)},
        "ews_host": {ews},
        "jump_host": {jump},
        "vendor_ports": {"3389/tcp", "22/tcp"},
        "plc_rest_port": {"8443/tcp"},
        "dnp3_binary_outputs": {str(index) for index in dnp3_outputs()["bo"]},
        "nobody": {"set()"},
    }
    assert {name: zeek_constant(name) for name in expected} == expected


def test_life_safety_addresses_match_plantgen(repo: Path) -> None:
    """The coil numbers the life-safety rules and notices name (DESIGN.md 6.3, 6.7)
    are plantgen's, and the power-state bit Zeek watches is still load shed."""
    regs = json.loads((repo / "topology" / "plant" / "generated" / "full" / "registers.json").read_text())
    by_tag = {r["tag"]: r for r in regs["registers"]}
    valve = by_tag["UTL.CO2.XV01.CMD"]
    assert (valve["rio"], valve["otsim_register"], valve["slave_pdu_address"]) == ("rio-utilities", 4, 804)
    assert by_tag["UTL.CO2.XC01.RESET"]["slave_pdu_address"] == 12
    assert by_tag["UTL.CO2.XS02.SHUTOFF"]["slave_pdu_address"] == 10
    assert by_tag["PWR.DMD.XS02.SHED"]["slave_pdu_address"] == 10
    permits = [by_tag[f"CEL.ENTRY.HS0{n}.ENTRY"]["slave_pdu_address"] for n in range(1, 7)]
    assert permits == list(range(35, 41))
    # What keeps wort, beer, and hops off a vessel, on the RIO: coils that follow each other.
    route = [f"CEL.KO.XV0{n}.CMD" for n in range(1, 5)] + ["CEL.ROUTE.XY01.CMD"]
    route += [f"CEL.DHS.XV0{n}.CMD" for n in range(1, 5)]
    outputs = [by_tag[tag]["otsim_register"] for tag in route]
    assert {by_tag[tag]["rio"] for tag in route} == {"rio-cellar"}
    assert outputs == list(range(outputs[0], outputs[0] + len(route)))
    zeek = ZEEK.read_text()
    bypassed = by_tag["CEL.ROUTE.XA01.PV"]["slave_pdu_address"]
    assert f'$server=10.20.10.12, $fc=1, $address={bypassed}, $name="transfer_not_permitted"' in zeek
    for n in range(1, 7):
        address = by_tag[f"CEL.ENTRY.XA0{n}.PV"]["slave_pdu_address"]
        assert f"$server=10.20.10.12, $fc=1, $address={address}," in zeek
    assert '$server=10.20.10.15, $fc=1, $address=10, $name="load_shed"' in zeek
    assert '$server=10.20.10.14, $fc=1, $address=10, $name="co2_shutoff"' in zeek
    watched = re.findall(r"\[\$server=(\S+), \$first=(\d+), \$last=(\d+), \$writers=(.+),\n", zeek)
    assert sorted(watched) == sorted(
        [
            ("10.20.14.10/32", str(valve["otsim_register"]), str(valve["otsim_register"]), "set(10.20.14.1)"),
            ("10.20.10.0/24", "800", "65535", "nobody"),
            ("10.20.10.14/32", "12", "12", "set(10.20.30.10)"),
            ("10.20.10.12/32", str(permits[0]), str(permits[-1]), "set(10.20.30.10)"),
            ("10.20.12.10/32", str(outputs[0]), str(outputs[-1]), "set(10.20.12.1)"),
        ]
    )
    # Suricata counts Modbus addresses from 1 (modbus-keyword.rst), and the ends of a
    # range are not in it. The RIO output image starts at %QX100.0, coil 800.
    assert by_tag["CEL.FV101.TV01.CMD"]["slave_pdu_address"] == 800
    reset = by_tag["UTL.CO2.XC01.RESET"]["slave_pdu_address"]
    for sid, address in (
        (9000171, ">800"),
        (9000172, f"{reset + 1}"),
        (9000173, f"{permits[0]}<>{permits[-1] + 2}"),
        (9000174, f"{outputs[0]}<>{outputs[-1] + 2}"),
    ):
        rule = next(line for line in rule_lines() if f"sid:{sid};" in line)
        assert f"modbus: access write coils, address {address};" in rule, sid


def test_the_dnp3_master_is_the_utility_derms_address(repo: Path) -> None:
    text = (repo / "topology" / "phenix-configs" / "topology-core.yml").read_text()
    assert "192.0.2.10" in text
    assert text.count("![192.0.2.10]") == 0
    assert RULES.read_text().count("![192.0.2.10]") == 4


@pytest.mark.skipif(shutil.which("suricata") is None, reason="suricata is not installed")
def test_suricata_loads_the_rules(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            "suricata", "-T", "-c", "/etc/suricata/suricata.yaml", "-S", str(RULES), "-l", str(tmp_path),
            "--set", "app-layer.protocols.modbus.enabled=yes", "--set", "app-layer.protocols.dnp3.enabled=yes",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    if "Unable to open" in output and "suricata.yaml" in output:
        pytest.skip("no suricata.yaml")
    assert result.returncode == 0, output
    assert "Duplicate signature" not in output
    assert "<Error>" not in output

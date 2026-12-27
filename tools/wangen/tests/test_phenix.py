"""The wan variant's phenix files: current, complete, and consistent with the configuration lists."""

from __future__ import annotations

import ipaddress
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from wangen import bgp, cli, keys, model, phenix, vyos


@pytest.fixture(autouse=True)
def _loaded() -> None:
    model.load()


def nodes() -> dict[str, dict[str, Any]]:
    return {node["general"]["hostname"]: node for node in phenix.topology()["spec"]["nodes"]}


def test_the_committed_files_are_current() -> None:
    assert cli.stale() == [], "run `python -m wangen` in tools/wangen"


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("timers:", "timers: [", "while parsing"),
        ("  short: cbw", "  shrt: cbw", "routers.0.short: Field required; routers.0.shrt: Extra inputs"),
        ("  asn: 64503", "  asn: 64505", "router fr-fw-edge: AS 64505 is that of bristlecone too"),
        ("  title: Marmot", "  title: \xb0 Marmot", "codec can't decode byte"),
        ("  vlan_id: 520", "  vlan_id: 421", "the VLANs CS-PLANT and INET-LAN have one ID, 421"),
        ("  vlan_id: 520", "  vlan_id: 20", "the ID of the VLAN INET-LAN, 20, is outside"),
        ("  advertise_public: true", "  advertise_public: false", "lans: none has `advertise_public: true`"),
    ],
)
def test_the_command_says_in_one_line_what_is_wrong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], old: str, new: str, message: str
) -> None:
    text = model.DEFAULT_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "wan.yaml"
    path.write_text(text.replace(old, new, 1), encoding="latin-1")
    monkeypatch.setattr(cli, "WAN", path)
    assert cli.main(["--check"]) == 1
    (said,) = capsys.readouterr().err.splitlines()
    assert said.startswith("wangen: wan.yaml: ") and message in said


def test_a_file_without_entries_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "wan.yaml"
    path.write_text("# Nothing yet.\n", encoding="utf-8")
    with pytest.raises(model.WanError, match="^wan.yaml: it has no keys$"):
        model.load(path)


def test_a_wan_that_is_refused_late_changes_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The scenario needs a site with two tunnels, and the topology comes before it."""
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    del doc["tunnels"][1]
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    monkeypatch.setattr(cli, "WAN", path)
    monkeypatch.setattr(cli, "OUTPUTS", {kind: tmp_path / kind for kind in cli.OUTPUTS})
    assert cli.main([]) == 1
    assert list(tmp_path.iterdir()) == [path]


def test_the_variant_has_every_router_and_one_host_for_each_lan() -> None:
    found = nodes()
    routers = [name for name, node in found.items() if node["type"] == "Router"]
    assert routers == [router.name for router in model.ROUTERS]
    assert [name for name in found if name not in routers] == [lan.host for lan in model.LANS]
    assert sum(node["hardware"]["vcpus"] for node in found.values()) == 15
    assert sum(node["hardware"]["memory"] for node in found.values()) == 25 * 1024
    assert "# 15 VMs, 15 vCPUs, 25 GB." in phenix.render("topology")


def test_a_routers_interfaces_are_the_ones_its_list_configures() -> None:
    """The `config` list names eth0, eth1, ... by the order of the router's links."""
    found = nodes()
    for router in model.ROUTERS:
        interfaces = found[router.name]["network"]["interfaces"]
        for (eth, link, _other, _gateway, own), interface in zip(vyos.uplinks(router), interfaces, strict=False):
            assert (interface["name"], interface["address"]) == (eth, own)
            assert interface["vlan"] == phenix.link_vlan(link)
        assert [interface["name"] for interface in interfaces] == [f"eth{n}" for n in range(len(interfaces))]


def test_both_ends_of_a_vlan_share_a_subnet_and_no_address_is_used_twice() -> None:
    by_vlan: dict[str, set[ipaddress.IPv4Network]] = {}
    addresses: list[str] = []
    for node in nodes().values():
        for interface in node["network"]["interfaces"]:
            network = ipaddress.IPv4Interface(f"{interface['address']}/{interface['mask']}").network
            by_vlan.setdefault(interface["vlan"], set()).add(network)
            addresses.append(interface["address"])
    assert all(len(networks) == 1 for networks in by_vlan.values()), by_vlan
    assert len(addresses) == len(set(addresses))
    assert set(by_vlan) == set(phenix.vlans())


def test_the_vlan_ids_follow_the_fleets_plan() -> None:
    plan = phenix.vlans()
    access = {alias: vid for alias, vid in plan.items() if alias.startswith("WAN-")}
    assert sorted(access.values()) == list(range(500, 507))
    assert plan["FR-OPS"] == 106
    assert plan["FC-PLANT"] == 221
    assert plan["EP-OPS"] == 306
    assert plan["CS-PLANT"] == 421
    assert phenix.workflow()["spec"]["vlans"] == plan


def test_every_router_gets_its_block_and_its_list_and_every_line_is_one_the_app_takes() -> None:
    """The block and the list together are the router's commands, and no command is in both."""
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    hosts = {host["hostname"]: host["metadata"] for host in apps["vrouter"]["hosts"]}
    assert list(hosts) == [router.name for router in model.ROUTERS]
    for name, metadata in hosts.items():
        commands = vyos.commands(model.BY_NAME[name])
        block, rest = bgp.split(commands)
        assert set(metadata) <= {"bgp", "config"}
        assert metadata["bgp"] == block
        assert metadata["bgp"]["localAS"] == model.BY_NAME[name].asn
        lines = metadata.get("config", [])
        assert lines == rest
        assert all(vyos.refused(line) == "" for line in lines)
        # The list keeps the order of the commands, and has no routing command left.
        assert lines == [line for line in commands if line in set(lines)]
        assert not [line for line in lines if bgp.owned(shlex.split(line)[1:])]
    edge = "\n".join(hosts["fc-fw-edge"]["config"])
    assert f"secret '{keys.psk(model.TUNNELS[0])}'" in edge
    assert "protocols bgp" not in edge


def test_soh_pings_through_the_vpn_in_both_directions() -> None:
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    tests = apps["soh"]["metadata"]["hostCustomTests"]
    assert sorted(host for host in tests if host not in model.BY_NAME) == [
        "cs-historian",
        "ep-historian",
        "fc-historian",
        "fr-historian",
    ]
    assert [test["name"] for test in tests["fr-historian"]] == [
        "vpn-to-fc-historian",
        "vpn-to-ep-historian",
        "vpn-to-cs-historian",
        "internet-to-inet",
    ]
    assert "10.20.30.11" in tests["fc-historian"][0]["testScript"]


def test_soh_pings_the_internet_host_from_every_site() -> None:
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    for host, tests in apps["soh"]["metadata"]["hostCustomTests"].items():
        if host in model.BY_NAME:
            continue
        last = tests[-1]
        assert last["name"] == "internet-to-inet", host
        assert "198.18.110.11" in last["testScript"]


def run_soh(test: dict[str, str], programs: dict[str, str], where: Path) -> bool:
    """Run an SoH test with stand-ins for the programs of the guest, and judge it as phenix does:
    the test passes when its output contains `testStdout` anywhere (api/soh/util.go, customTest)."""
    where.mkdir(exist_ok=True)
    for name, body in programs.items():
        (where / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (where / name).chmod(0o755)
    ran = subprocess.run(
        [test["executor"], "-c", test["testScript"]],
        env={"PATH": f"{where}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    return test["testStdout"] in ran.stdout


def test_a_soh_ping_passes_with_an_answer_and_fails_without_one(tmp_path: Path) -> None:
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    pings = [
        test
        for host, tests in apps["soh"]["metadata"]["hostCustomTests"].items()
        for test in tests
        if host not in model.BY_NAME
    ]
    assert len(pings) == 10
    for test in pings:
        assert run_soh(test, {"ping": "exit 0"}, tmp_path), test["name"]
        assert not run_soh(test, {"ping": "exit 1"}, tmp_path), test["name"]


def scorch() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, list[str]]]]:
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    metadata = apps["scorch"]["metadata"]
    return (
        {component["name"]: component for component in metadata["components"]},
        {run["name"]: run for run in metadata["runs"]},
    )


def commands(component: dict[str, Any], hostname: str, stage: str) -> list[dict[str, Any]]:
    return next(vm for vm in component["metadata"]["vms"] if vm["hostname"] == hostname).get(stage, [])


def test_every_scorch_run_names_components_that_exist_and_act_in_that_stage() -> None:
    components, runs = scorch()
    assert list(runs) == ["site-uplink-silent", "head-office-uplink-silent", "isp-loses-transit", "head-office-restart"]
    known = {router.name for router in model.ROUTERS} | {lan.host for lan in model.LANS}
    for run in runs.values():
        for stage in ("configure", "start", "stop", "cleanup"):
            for name in run.get(stage, []):
                component = components[name]
                if component["type"] == "cc":
                    vms = component["metadata"]["vms"]
                    assert {vm["hostname"] for vm in vms} <= known
                    assert any(vm.get(stage) for vm in vms), f"{name} does nothing in {stage}"


def test_a_fault_is_made_at_the_isp_and_repaired_in_the_same_run() -> None:
    components, runs = scorch()
    for name, router, interface in (
        ("site-uplink-silent", "shadecast", "eth3"),
        ("head-office-uplink-silent", "shadecast", "eth2"),
        ("isp-loses-transit", "cb-west", "eth1"),
    ):
        fault = commands(components[name], router, "start")[0]["args"]
        assert f"iifname {interface} counter drop" in fault
        assert f"oifname {interface} counter drop" in fault
        assert runs[name]["start"][0] == name
        assert runs[name]["stop"][0] == name
        # phenix runs `cleanup` after `stop`, also when the run failed or was canceled. The repair
        # adds the table first, so it passes when `stop` has repaired the link before.
        assert runs[name]["cleanup"] == [name]
        for stage in ("stop", "cleanup"):
            (repair,) = commands(components[name], router, stage)
            assert repair["args"] == "nft add table inet cmfault; nft delete table inet cmfault"
    # The interface names are those of the topology.
    found = nodes()
    by_vlan = {interface["vlan"]: interface["name"] for interface in found["shadecast"]["network"]["interfaces"]}
    assert (by_vlan["WAN-SC-FC"], by_vlan["WAN-SC-FR"]) == ("eth3", "eth2")
    by_vlan = {interface["vlan"]: interface["name"] for interface in found["cb-west"]["network"]["interfaces"]}
    assert by_vlan["INET-CBW-SC"] == "eth1"


def test_soh_looks_at_every_edge_and_phenix_runs_what_it_asks() -> None:
    """phenix runs no custom test on a host of `skipHosts`."""
    apps = {app["name"]: app for app in phenix.scenario()["spec"]["apps"]}
    soh = apps["soh"]["metadata"]
    assert soh["skipHosts"] == ["cb-west", "cb-south", "shadecast", "tumbleweed", "marmot", "bristlecone"]
    assert not set(soh["skipHosts"]) & set(soh["hostCustomTests"])
    assert {host: [test["name"] for test in tests] for host, tests in soh["hostCustomTests"].items() if host in model.BY_NAME} == {
        "fr-fw-edge": ["default-routes-of-both-isps"],
        "fc-fw-edge": ["bgp-in-tunnel-fc-a", "bgp-in-tunnel-fc-b"],
        "ep-fw-edge": ["bgp-in-tunnel-ep-a", "bgp-in-tunnel-ep-b"],
        "cs-fw-edge": ["bgp-in-tunnel-cs-a"],
    }


PING: str = "PING 10.20.30.11 (10.20.30.11) 56(84) bytes of data.\n\n5 packets transmitted, {got} received, {lost}% packet loss, time 804ms\n"
#: As VyOS printed them in the spike (spikes/wan-bgp/evidence).
BOTH_DEFAULTS: str = (
    "default nhid 24 proto bgp src 198.18.105.1 metric 20 \n"
    "\tnexthop via 198.18.101.1 dev eth1 weight 1 \n\tnexthop via 203.0.113.1 dev eth0 weight 1 \n"
)
FIRST_DEFAULT: str = "default nhid 20 via 203.0.113.1 dev eth0 proto bgp src 198.18.105.1 metric 20 \n"
SECOND_DEFAULT: str = "default nhid 22 via 198.18.101.1 dev eth1 proto bgp src 198.18.105.1 metric 20 \n"
BLOCK_ON: str = "10.20.0.0/16 nhid 31 dev {tunnel} proto bgp src 10.21.10.1 metric 20 \n"
SITE_DEFAULT: str = "default via {gateway} dev {eth} proto static metric 20 \n"
#: For each check that a run makes, by its component, its stage, and its place there: output that
#: must pass, and outputs that must not.
CHECKS: dict[tuple[str, str, int], tuple[str, list[str]]] = {
    ("site-on-second-uplink", "start", 0): (BLOCK_ON.format(tunnel="vti102"), [BLOCK_ON.format(tunnel="vti101")]),
    ("site-on-second-uplink", "start", 1): (
        SITE_DEFAULT.format(gateway="198.18.102.1", eth="eth1"),
        [SITE_DEFAULT.format(gateway="203.0.113.9", eth="eth0")],
    ),
    ("site-on-first-uplink", "configure", 0): (BLOCK_ON.format(tunnel="vti101"), [BLOCK_ON.format(tunnel="vti102")]),
    ("site-on-first-uplink", "stop", 0): (BLOCK_ON.format(tunnel="vti101"), [BLOCK_ON.format(tunnel="vti102")]),
    ("site-on-first-uplink", "stop", 1): (
        SITE_DEFAULT.format(gateway="203.0.113.9", eth="eth0"),
        [SITE_DEFAULT.format(gateway="198.18.102.1", eth="eth1")],
    ),
    ("head-office-on-one-isp", "start", 0): (SECOND_DEFAULT, [BOTH_DEFAULTS, FIRST_DEFAULT]),
    ("head-office-on-one-isp", "stop", 0): (BOTH_DEFAULTS, [SECOND_DEFAULT, FIRST_DEFAULT]),
    ("head-office-is-back", "start", 0): (BOTH_DEFAULTS, [SECOND_DEFAULT, FIRST_DEFAULT]),
}


def test_every_check_of_a_run_passes_good_output_and_fails_bad_output(tmp_path: Path) -> None:
    """A wrong check shows only on a range: it stops a run whose steps all worked, or lets a failed
    step pass. The `cc` component writes a check to a file, which bash runs on the phenix host with
    the command's output on its input."""
    script = tmp_path / "check.sh"

    def passes(check: str, output: str) -> bool:
        script.write_text(check, encoding="utf-8")
        return subprocess.run(["bash", str(script), "host"], input=output, text=True, check=False).returncode == 0

    pings = (PING.format(got=5, lost=0), [PING.format(got=got, lost=lost) for got, lost in ((0, 100), (4, 20), (2, 60))])
    checked = set()
    for name, component in scorch()[0].items():
        for vm in component["metadata"].get("vms", []):
            for stage in ("configure", "start", "stop", "cleanup"):
                for place, command in enumerate(vm.get(stage, [])):
                    if "validator" not in command:
                        continue
                    step = (name, stage, place)
                    good, bad = pings if command["args"].startswith("ping ") else CHECKS[step]
                    assert passes(command["validator"], good), (step, good)
                    # "" is what a command gives that does not start, and `ip` where there is no route.
                    for output in ("", *bad):
                        assert not passes(command["validator"], output), (step, output)
                    checked.add(step)
    assert checked > set(CHECKS)


def test_soh_fails_when_the_head_office_lost_the_default_route_of_an_isp(tmp_path: Path) -> None:
    (test,) = phenix.soh_tests()["fr-fw-edge"]

    def with_routes(text: str) -> bool:
        (tmp_path / "routes").write_text(text, encoding="utf-8")
        return run_soh(test, {"ip": f"[ \"$*\" = '-4 route show default' ] && cat {tmp_path}/routes"}, tmp_path)

    assert with_routes(BOTH_DEFAULTS)
    # A static default route, which phenix would install ahead of both, hides them.
    static = "default nhid 7 proto static metric 20 \n\tnexthop via 198.18.101.1 dev eth1 weight 1 \n\tnexthop via 203.0.113.1 dev eth0 weight 1 \n"
    for wrong in (FIRST_DEFAULT, SECOND_DEFAULT, static, ""):
        assert not with_routes(wrong), wrong


#: `vtysh -c 'show bgp neighbors <address>'`, as FRR prints it.
NEIGHBOR: str = "BGP neighbor is {address}, remote AS 64505, local AS 65020, external link\n  BGP state = {state}\n"


def test_soh_fails_when_a_tunnel_of_a_site_has_no_bgp_session(tmp_path: Path) -> None:
    for site, wanted in (("fc-fw-edge", ["10.255.0.0", "10.255.0.2"]), ("cs-fw-edge", ["10.255.0.8"])):
        tests = phenix.soh_tests()[site]
        assert len(tests) == len(wanted)
        for test, address in zip(tests, wanted, strict=True):

            def with_state(state: str, test: dict[str, str] = test, address: str = address) -> bool:
                (tmp_path / "answer").write_text(NEIGHBOR.format(address=address, state=state), encoding="utf-8")
                asked = f"-c show bgp neighbors {address}"
                return run_soh(test, {"vtysh": f"[ \"$*\" = '{asked}' ] && cat {tmp_path}/answer"}, tmp_path)

            assert with_state("Established, up for 00:04:12")
            for state in ("Connect", "Active", "Idle", "OpenConfirm"):
                assert not with_state(state), state
            assert not run_soh(test, {"vtysh": "echo '% No such neighbor in this view/vrf'"}, tmp_path)
            assert not run_soh(test, {"vtysh": "exit 1"}, tmp_path)


def test_the_site_checks_name_its_tunnels_and_gateways() -> None:
    components, _runs = scorch()
    moved = commands(components["site-on-second-uplink"], "fc-fw-edge", "start")
    assert [command["validator"] for command in moved] == ["grep -q 'dev vti102'", "grep -q 'via 198.18.102.1 '"]
    back = commands(components["site-on-first-uplink"], "fc-fw-edge", "stop")
    assert [command["validator"] for command in back] == ["grep -q 'dev vti101'", "grep -q 'via 203.0.113.9 '"]
    assert moved[0]["args"] == "ip route show 10.20.0.0/16"


def test_every_site_host_checks_the_head_office_and_the_internet_in_every_stage() -> None:
    components, _runs = scorch()
    reach = {vm["hostname"]: vm for vm in components["reach"]["metadata"]["vms"]}
    assert sorted(reach) == ["cs-historian", "ep-historian", "fc-historian", "fr-historian"]
    for stage in ("configure", "start", "stop"):
        assert [command["args"].split()[-1] for command in reach["cs-historian"][stage]] == [
            "10.20.30.11",
            "198.18.110.11",
        ]
        assert all(command["validator"] == "grep -q ' 0% packet loss'" for command in reach["cs-historian"][stage])
        assert [command["args"].split()[-1] for command in reach["fr-historian"][stage]] == ["198.18.110.11"]


def test_the_transit_run_does_not_ask_a_site_for_the_internet_during_the_fault() -> None:
    """The failover check proves the ISP's first router only, so fc keeps ShadeCast's default route."""
    components, runs = scorch()
    assert "reach-vpn" in runs["isp-loses-transit"]["start"]
    assert "reach" not in runs["isp-loses-transit"]["start"]
    assert "reach" in runs["isp-loses-transit"]["stop"]
    during = commands(components["reach-vpn"], "fc-historian", "start")
    assert [command["args"].split()[-1] for command in during] == ["10.20.30.11"]
    # The head office's host still reaches the internet, through the other ISP.
    assert commands(components["reach-vpn"], "fr-historian", "start")[0]["args"].endswith("198.18.110.11")


def one_isp_for_the_head_office(doc: dict[str, Any]) -> None:
    """Without its link to its second ISP. Each tunnel still has a way through the first one."""
    doc["links"] = [link for link in doc["links"] if {link["a"], link["b"]} != {"tumbleweed", "fr-fw-edge"}]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda doc: doc["tunnels"].pop(1), "tunnels: no site has its primary tunnel through shadecast"),
        (
            lambda doc: [doc["tunnels"][n].update(primary=not doc["tunnels"][n]["primary"]) for n in (0, 1)],
            "tunnels: no site has its primary tunnel through shadecast",
        ),
        (lambda doc: doc["links"].pop(1), "links: shadecast has no provider"),
        (one_isp_for_the_head_office, r"links: the head office has 1 ISP\(s\)"),
        (lambda doc: doc["lans"][4].update(advertise_public=False), "lans: none has `advertise_public: true`"),
    ],
)
def test_a_wan_that_the_fault_runs_do_not_fit_is_refused_by_name(tmp_path: Path, change, message: str) -> None:  # noqa: ANN001
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    change(doc)
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    model.load(path)
    with pytest.raises(model.WanError, match=message):
        phenix.scorch()

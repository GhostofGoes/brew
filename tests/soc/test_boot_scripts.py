"""The boot scripts of the service hosts, on stand-ins for the programs they call: the loader of the
container images (DESIGN.md 15.7), the time and name services of ot-svc and inet-traffic (11), the
time zone of the Wazuh manager (14), the capture port of Malcolm (14), and the vendor's gateway (13)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from soc_paths import INJECTS, node_ip, topology_nodes  # noqa: F401 (the fixture is used by name)

#: /etc/chrony/chrony.conf as phenix's ntp app writes it for a server without a source of its own:
#: its template src/go/tmpl/templates/chrony_linux.tmpl, rendered with Server true and no Source.
PHENIX_CHRONY: str = """\
# /etc/chrony/chrony.conf, configuration for chronyd; see chrony.conf(5) for help

driftfile /var/lib/chrony/chrony.drift

# Step the system clock if offset exceeds 1s, allowing stepping for ~10 min
# to handle delayed server connectivity after VM startup.
makestep 1.0 100

# Enable kernel synchronization of the real-time clock (RTC).
rtcsync

# Specify directory for log files.
logdir /var/log/chrony

# Specify one or more NTP servers.

# No upstream source; use local clock as time reference.
local stratum 10

# Allow NTP clients to access this server.
allow all
"""


def run_with(stand_ins: dict[str, str], script: Path, tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Runs a script with the stand-ins (name: body in bash) first on the PATH. ``$CALLS`` is their log."""
    programs: Path = tmp_path / "bin"
    programs.mkdir(exist_ok=True)
    for name, body in stand_ins.items():
        (programs / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "$CALLS"\n{body}\n')
        (programs / name).chmod(0o755)
    return subprocess.run(
        ["bash", str(script)],
        env={"PATH": f"{programs}:{os.environ['PATH']}", "CALLS": str(tmp_path / "calls"), **env},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def calls(tmp_path: Path) -> list[str]:
    return (tmp_path / "calls").read_text().splitlines() if (tmp_path / "calls").is_file() else []


# --- cm-load-images ---------------------------------------------------------------------

#: A daemon that answers and holds the images named in $LOADED.
DOCKER: str = 'case "$1" in image) grep -qxF -- "$3" "$LOADED" ;; esac'


def load_images(tmp_path: Path, skopeo: str = "") -> subprocess.CompletedProcess[str]:
    (tmp_path / "loaded").touch()
    return run_with(
        {"docker": DOCKER, "skopeo": skopeo},
        INJECTS / "docker" / "cm-load-images",
        tmp_path,
        CM_IMAGES_LIST=str(tmp_path / "images.list"),
        LOADED=str(tmp_path / "loaded"),
    )


def image_list(tmp_path: Path, *refs: str) -> list[Path]:
    """images.list as the INSTALL scripts of the images write it, one ``REF DIRECTORY`` per line."""
    directories: list[Path] = [tmp_path / f"image-{number}" for number in range(len(refs))]
    for directory in directories:
        directory.mkdir()
    (tmp_path / "images.list").write_text("".join(f"{r} {d}\n" for r, d in zip(refs, directories, strict=True)))
    return directories


def test_every_listed_image_is_loaded_once(tmp_path: Path) -> None:
    """An image that an interrupted boot already loaded is not copied again. The directories go,
    because the disk has no room for both copies, and so does the list."""
    one, two = image_list(tmp_path, "nginx:1", "guacamole/guacd:2")
    (tmp_path / "loaded").write_text("nginx:1\n")
    result = load_images(tmp_path)
    assert result.returncode == 0, result.stderr
    copies = [call for call in calls(tmp_path) if call.startswith("skopeo")]
    assert copies == [f"skopeo copy --quiet dir:{two} docker-daemon:guacamole/guacd:2"]
    assert not one.exists() and not two.exists()
    assert not (tmp_path / "images.list").exists() and (tmp_path / "images.list.loaded").is_file()
    assert "PASS" in result.stdout
    assert load_images(tmp_path).returncode == 0, "the next boot has no list and nothing to do"


@pytest.mark.parametrize("fault", ["the directory is missing", "the copy fails"])
def test_a_failed_load_keeps_the_list(tmp_path: Path, fault: str) -> None:
    """The unit then fails where an operator sees it, and the next boot tries again."""
    (directory,) = image_list(tmp_path, "nginx:1")
    if fault == "the directory is missing":
        directory.rmdir()
    result = load_images(tmp_path, skopeo="exit 1")
    assert result.returncode != 0 and "PASS" not in result.stdout
    assert (tmp_path / "images.list").is_file()
    assert directory.exists() == (fault == "the copy fails")


# --- ot-svc: chrony ---------------------------------------------------------------------


def test_the_time_server_answers_the_plants_networks_only(tmp_path: Path) -> None:
    conf: Path = tmp_path / "chrony.conf"
    conf.write_text(PHENIX_CHRONY)
    hook: Path = INJECTS / "ot-svc" / "60-ot-svc.sh"
    assert run_with({"systemctl": ""}, hook, tmp_path, CM_CHRONY_CONF=str(conf)).returncode == 0
    lines: list[str] = conf.read_text().splitlines()
    assert "allow all" not in lines
    assert [line for line in lines if line.startswith("allow")] == [
        "allow 10.10.20.0/24",
        "allow 10.20.0.0/16",
        "allow 10.30.10.0/24",
        "allow 10.40.10.0/24",
    ]
    assert "cmdallow 127.0.0.1" in lines and "local stratum 10" in lines
    assert "systemctl restart --no-block chrony.service" in calls(tmp_path)

    # A reboot without a new inject runs the hook on its own result.
    before: str = conf.read_text()
    assert run_with({"systemctl": ""}, hook, tmp_path, CM_CHRONY_CONF=str(conf)).returncode == 0
    assert conf.read_text() == before
    assert len([call for call in calls(tmp_path) if "chrony" in call]) == 1


# --- wazuh: the zone of the vendor's approved window --------------------------------------

#: A restart that waits for a start of the manager that still runs (see 65-wazuh.sh).
RESTART_THE_MANAGER: str = (
    "systemd-run --quiet --no-block --property=After=wazuh-manager.service systemctl try-restart wazuh-manager.service"
)


@pytest.mark.parametrize(
    ("setting", "timedatectl", "zone_calls"),
    [
        # The file as the range ships it, and a file without the setting: the plant's zone.
        (None, "", ["timedatectl set-timezone America/Denver", RESTART_THE_MANAGER]),
        ("", "", ["timedatectl set-timezone America/Denver", RESTART_THE_MANAGER]),
        ("UTC", "", []),
        ("Europe/Berlin", "", ["timedatectl set-timezone Europe/Berlin", RESTART_THE_MANAGER]),
        ("Mars/Olympus", "exit 1", ["timedatectl set-timezone Mars/Olympus"]),
    ],
)
def test_the_window_of_the_vendor_rules_has_a_zone(tmp_path: Path, setting: str | None, timedatectl: str, zone_calls: list[str]) -> None:
    """The rules go by the manager's local time, which it reads when it starts. phenix sets UTC at
    every boot, and the manager can be up, or half up, before the hook. The daemons in the
    manager's chroot read the zone there: with the image's UTC, monitord took the day's alert
    file away while analysisd still wrote it. A zone that does not exist costs the window its
    hours, not the range its SIEM."""
    env: Path = tmp_path / "cm-wazuh"
    if setting is None:
        shutil.copy(INJECTS / "wazuh" / "cm-wazuh.env", env)
    else:
        env.write_text(f"CM_WAZUH_TZ={setting}\n")
    in_the_chroot: Path = tmp_path / "ossec" / "etc" / "localtime"
    in_the_chroot.parent.mkdir(parents=True)
    in_the_chroot.write_bytes(b"UTC")
    result = run_with(
        {"systemctl": "", "systemd-run": "", "timedatectl": timedatectl},
        INJECTS / "wazuh" / "65-wazuh.sh",
        tmp_path,
        CM_WAZUH_ENV=str(env),
        CM_WAZUH_HOME=str(tmp_path / "ossec"),
    )
    assert result.returncode == 0, result.stderr
    zone: str = zone_calls[0].split()[-1] if RESTART_THE_MANAGER in zone_calls else ""
    assert in_the_chroot.read_bytes() == (Path("/usr/share/zoneinfo", zone).read_bytes() if zone else b"UTC")
    assert calls(tmp_path) == [
        *zone_calls,
        "systemctl daemon-reload",
        "systemctl enable --now --no-block cm-wazuh-provision.service",
    ]
    assert ("WARNING" in result.stderr) == bool(timedatectl)


def test_the_expected_alerts_are_found_through_the_end_of_daylight_saving_time(tmp_path: Path) -> None:
    """At 01:10 MST the alerts of 01:05 MST are five minutes old, and those of 01:05 MDT over an
    hour. As local times without their offset, 01:05 is before `30 minutes ago`, 01:40 MDT."""
    alerts: Path = tmp_path / "alerts.json"
    lines = {"100201": "2026-11-01T01:05:00.123-0700", "100301": "2026-11-01T01:05:00.123-0600", "100311": "2026-11-01T13:35:00.000+0530"}
    alerts.write_text("".join(json.dumps({"timestamp": at, "rule": {"id": rule, "description": rule}}) + "\n" for rule, at in lines.items()))
    now = int(datetime(2026, 11, 1, 1, 10, tzinfo=timezone(timedelta(hours=-7))).timestamp())
    date: str = f'if [ "$1" = +%s ]; then echo {now}; else exec /bin/date "$@"; fi'
    script: Path = tmp_path / "expect.sh"
    script.write_text(f'bash "{INJECTS}/wazuh/cm-wazuh-expect" 100201 100301 100311\n')
    result = run_with({"date": date}, script, tmp_path, CM_WAZUH_ALERTS=str(alerts))
    assert re.findall(r"^(PASS|FAIL): (\d+)", result.stdout, re.M) == [("PASS", "100201"), ("FAIL", "100301"), ("PASS", "100311")], result.stdout + result.stderr
    assert result.returncode == 1


def test_the_wazuh_vm_gets_its_settings_file(topology_nodes: dict[str, dict]) -> None:  # noqa: F811
    injected: dict[str, str] = {i["dst"]: i["src"] for i in topology_nodes["wazuh"]["injections"]}
    assert injected["/etc/default/cm-wazuh"].endswith("/wazuh/cm-wazuh.env")


# --- malcolm: the capture port ------------------------------------------------------------


def test_the_mirror_feeds_the_capture_port(tmp_path: Path) -> None:
    """Without this flow the bridge learns the mirrored addresses and passes on only the first
    frames: Zeek and Suricata see almost nothing, and no program reports an error."""
    script: Path = INJECTS / "malcolm" / "cm-malcolm-capture"
    result = run_with({"ovs-vsctl": "", "ovs-ofctl": "", "ip": ""}, script, tmp_path)
    assert result.returncode == 0, result.stderr
    assert [call for call in calls(tmp_path) if not call.startswith("ovs-vsctl")] == [
        "ovs-ofctl add-flow phenix priority=1000,in_port=sniffer,actions=output:phenix",
        "ip link set phenix up promisc on",
        "ovs-ofctl dump-flows phenix",
    ]


def test_the_capture_unit_fails_while_the_bridge_is_missing(tmp_path: Path) -> None:
    """systemd then starts it again. A unit that ended well would never add the flow."""
    script: Path = INJECTS / "malcolm" / "cm-malcolm-capture"
    result = run_with({"ovs-vsctl": "exit 1", "ovs-ofctl": "", "ip": ""}, script, tmp_path, CM_BRIDGE_TIMEOUT="0")
    assert result.returncode != 0 and "PASS" not in result.stdout
    assert not [call for call in calls(tmp_path) if not call.startswith("ovs-vsctl")]


# --- dmz-vpn: the vendor's gateway --------------------------------------------------------


@pytest.mark.parametrize(("nft", "forwarding"), [("", 1), ("exit 1", 0)], ids=["the policy loads", "the policy does not load"])
def test_the_gateway_forwards_only_behind_its_policy(
    tmp_path: Path, topology_nodes: dict[str, dict], nft: str, forwarding: int  # noqa: F811
) -> None:
    """Forwarding without the policy opens the whole DMZ to the vendor's tunnel."""
    result = run_with({"nft": nft, "sysctl": "", "systemctl": ""}, INJECTS / "wireguard" / "70-wireguard.sh", tmp_path)
    assert result.returncode == 0, result.stderr
    policy = "/etc/cherrymountain/nftables-wireguard.nft"
    assert calls(tmp_path) == [
        f"nft -f {policy}",
        f"sysctl -qw net.ipv4.ip_forward={forwarding}",
        "systemctl daemon-reload",
        "systemctl enable --now --no-block cm-wg-watch.service",
    ]
    assert ("did not load" in result.stderr) == bool(nft)
    injected: dict[str, str] = {i["dst"]: i["src"] for i in topology_nodes["dmz-vpn"]["injections"]}
    assert injected[policy].endswith("/wireguard/nftables-wireguard.nft")


# --- ot-svc and inet-traffic: dnsmasq ---------------------------------------------------

RESOLVERS: dict[str, str] = {
    "ot-svc": "ot-svc/dnsmasq-plant.conf",
    "inet-traffic": "inet-traffic/dnsmasq-public.conf",
}


@pytest.mark.parametrize("host", sorted(RESOLVERS))
def test_a_resolver_listens_on_its_own_address(topology_nodes: dict[str, dict], host: str) -> None:  # noqa: F811
    """With bind-interfaces, dnsmasq does not start on an address that the host does not have, and
    a hosts file that is not there gives an empty zone."""
    text: str = (INJECTS / RESOLVERS[host]).read_text()
    assert re.findall(r"^listen-address=(.*)$", text, re.M) == [node_ip(topology_nodes, host)]
    injected: dict[str, str] = {i["dst"]: i["src"] for i in topology_nodes[host]["injections"]}
    assert any(src.endswith(RESOLVERS[host]) and dst.startswith("/etc/dnsmasq.d/") for dst, src in injected.items())
    for hosts_file in re.findall(r"^addn-hosts=(.*)$", text, re.M):
        assert hosts_file in injected


@pytest.mark.skipif(shutil.which("dnsmasq") is None, reason="dnsmasq is not installed")
@pytest.mark.parametrize("host", sorted(RESOLVERS))
def test_dnsmasq_takes_the_configuration(host: str) -> None:
    result = subprocess.run(
        ["dnsmasq", "--test", f"--conf-file={INJECTS / RESOLVERS[host]}"], capture_output=True, text=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr

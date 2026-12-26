"""The Wazuh decoders and rules in Wazuh's own engine: a manager container that runs the
two daemons which wazuh-logtest needs, and no others. (The module daemon would unpack a
vulnerability feed of more than 8 GB.) Skipped when Docker or the image is not there;
tests/soc/test_wazuh.py checks the same files without Wazuh.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from soc_paths import INJECTS, image_pin
from test_wazuh import samples

VERSION: str = image_pin("cm-wazuh.yml", r"WAZUH_VERSION=([\d.]+)-")
IMAGE: str = f"wazuh/wazuh-manager:{VERSION}"

pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None or subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False).returncode != 0,
    reason=f"needs Docker with the image {IMAGE}",
)

#: The first logtest calls fail until analysisd has loaded the rules.
WAIT: str = """
for _ in $(seq 60); do
  echo x | /var/ossec/bin/wazuh-logtest 2>&1 | grep -q 'Phase 1' && exit 0
  sleep 2
done
exit 1
"""

#: The image keeps /var/ossec aside for its volumes.
START: str = """
cp -a /var/ossec/data_tmp/permanent/var/ossec/. /var/ossec/
cp -a /var/ossec/data_tmp/exclusion/var/ossec/. /var/ossec/
install -o root -g wazuh -m 660 /w/cherrymountain_decoders.xml.in /var/ossec/etc/decoders/cherrymountain_decoders.xml
install -o root -g wazuh -m 660 /w/cherrymountain_rules.xml /var/ossec/etc/rules/
/var/ossec/bin/wazuh-analysisd -t && /var/ossec/bin/wazuh-db && /var/ossec/bin/wazuh-analysisd || exit 1
"""


@pytest.fixture(scope="module")
def manager() -> Iterator[str]:
    # --init: without it nothing reaps a daemon that a test stops, and pkill finds it for ever.
    run = ["docker", "run", "--detach", "--init", "--network", "none", "--entrypoint", "sleep", IMAGE, "infinity"]
    container = subprocess.run(run, capture_output=True, text=True, check=True).stdout.strip()
    try:
        # Copied and not mounted: in the dev container the daemon is the host's, which may not know this path.
        subprocess.run(["docker", "cp", str(INJECTS / "wazuh"), f"{container}:/w"], capture_output=True, check=True)
        started = subprocess.run(["docker", "exec", container, "bash", "-c", START + WAIT], capture_output=True, text=True, timeout=300, check=False)
        assert started.returncode == 0, started.stdout + started.stderr
        yield container
    finally:
        subprocess.run(["docker", "rm", "--force", "--volumes", container], capture_output=True, check=False)


def fired(container: str, lines: list[str]) -> list[int]:
    """The rule that each line of one logtest session ends at."""
    logtest = subprocess.run(
        ["docker", "exec", "--interactive", container, "/var/ossec/bin/wazuh-logtest"],
        input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=300, check=True,
    )
    return [int(rule) for rule in re.findall(r"^\tid: '(\d+)'$", logtest.stderr, re.M)]


def test_the_selftest_passes(manager: str) -> None:
    """The tool the range ships, on the samples it ships."""
    selftest = subprocess.run(
        ["docker", "exec", "--env", "CM_WAZUH_SAMPLES=/w/samples.txt", manager, "bash", "/w/cm-wazuh-selftest"],
        capture_output=True, text=True, timeout=540, check=False,
    )
    assert selftest.returncode == 0, selftest.stdout + selftest.stderr
    assert selftest.stdout.count("PASS: ") == len(samples())


@pytest.mark.parametrize(
    ("host", "prefix", "drop", "scan"),
    [
        ("fw-edge", "[ipv4-FROM-INET-default-D]", 100103, 100104),
        ("fw-ot", "[ipv4-FROM-DMZ-default-D]", 100101, 100104),
        ("dmz-vpn", "[cm-wg-drop]", 100105, 100106),
        # The same hosts at sites of the fleet.
        ("ep-fw-edge", "[ipv4-FROM-EP-OFFICE-default-D]", 100103, 100104),
        ("fr-fw-ot", "[ipv4-FROM-FR-DMZ-default-D]", 100101, 100104),
        ("fr-dmz-vpn", "[cm-wg-drop]", 100105, 100106),
    ],
)
def test_the_tenth_drop_of_a_source_is_a_scan(manager: str, host: str, prefix: str, drop: int, scan: int) -> None:
    def line(second: int, source: str) -> str:
        return (
            f"Nov  9 12:00:{second:02d} {host} kernel: [   {second}.100000] {prefix}IN=eth0 OUT=eth1 MAC= SRC={source} DST=10.20.10.12 "
            f"LEN=60 TOS=0x00 PREC=0x00 TTL=63 ID=42 DF PROTO=TCP SPT=400{second:02d} DPT=502 WINDOW=64240 RES=0x00 SYN URGP=0"
        )

    assert fired(manager, [line(second, "10.99.0.2") for second in range(10, 22)]) == [drop] * 9 + [scan] + [drop] * 2
    assert fired(manager, [line(second, f"10.99.0.{second % 2 + 2}") for second in range(10, 22)]) == [drop] * 12


def test_the_fifth_failed_login_of_an_address_is_guessing(manager: str) -> None:
    signed_in, failed = (next(line for wanted, line in samples() if wanted[0] == rule) for rule in (100301, 100303))
    assert fired(manager, [failed] * 5) == [100303] * 4 + [100304]
    assert fired(manager, [failed, failed.replace("10.99.0.2", "10.99.0.3")] * 4) == [100303] * 8
    assert 100304 not in fired(manager, [signed_in] * 6)


#: The boot hook with the settings of the range, on stand-ins for systemd, and the daemons after it.
BOOT_HOOK: str = r"""
mkdir -p /stand-ins
printf '#!/bin/sh\nln -sf "/usr/share/zoneinfo/$2" /etc/localtime\n' > /stand-ins/timedatectl
printf '#!/bin/sh\n' > /stand-ins/systemd-run
cp /stand-ins/systemd-run /stand-ins/systemctl
chmod 755 /stand-ins/*
PATH=/stand-ins:$PATH CM_WAZUH_ENV=/w/cm-wazuh.env bash /w/65-wazuh.sh || exit 1
while pkill -x 'wazuh-(analysis|monitor)d'; do sleep 1; done
: > /var/ossec/logs/ossec.log
/var/ossec/bin/wazuh-analysisd && /var/ossec/bin/wazuh-monitord || exit 1
""" + WAIT

#: An event as the syslog listener hands it to analysisd.
SEND: str = """
import socket, sys
queue = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
queue.connect("/var/ossec/queue/sockets/queue")
queue.send(b"1:10.10.10.11:" + sys.argv[1].encode())
"""


def test_every_daemon_is_in_the_plants_zone_and_an_alert_keeps_its_time(manager: str) -> None:
    """monitord reads the zone in the manager's chroot: in UTC there, it compressed and deleted
    the alert file of the plant's day in the afternoon. An alert carries the offset of the
    zone, from which Filebeat's pipeline makes the UTC time of the index."""
    booted = subprocess.run(["docker", "exec", manager, "bash", "-c", BOOT_HOOK], capture_output=True, text=True, timeout=300, check=False)
    assert booted.returncode == 0, booted.stdout + booted.stderr
    line = next(line for wanted, line in samples() if wanted[0] == 100201)
    subprocess.run(["docker", "exec", manager, "python3", "-c", SEND, line], check=True, timeout=60)
    denver = datetime.now(ZoneInfo("America/Denver"))
    read = "for _ in $(seq 30); do grep -h '\"id\":\"10020' /var/ossec/logs/alerts/alerts.json && break; sleep 1; done; cat /var/ossec/logs/ossec.log"
    out = subprocess.run(["docker", "exec", manager, "bash", "-c", read], capture_output=True, text=True, timeout=60, check=True).stdout
    alert = json.loads(next(text for text in out.splitlines() if text.startswith("{")))
    stamped = datetime.strptime(alert["timestamp"], "%Y-%m-%dT%H:%M:%S.%f%z")
    assert stamped.utcoffset() == denver.utcoffset()
    assert abs(stamped - denver) < timedelta(minutes=2)
    for daemon in ("analysisd", "monitord"):
        started = re.search(rf"^(\S+ \S+) wazuh-{daemon}: INFO: Started", out, re.M)
        assert started, out
        local = datetime.strptime(started[1], "%Y/%m/%d %H:%M:%S")
        assert abs(local - denver.replace(tzinfo=None)) < timedelta(minutes=5), f"{daemon} is not in the zone: {started[0]}"


def test_the_approved_window_is_in_the_managers_zone(manager: str) -> None:
    """The lines carry a time of their own, 12:00, and the rules do not read it. The last test of
    the file: it moves the manager's clock face to noon and to midnight."""
    windowed = [(wanted, line) for wanted, line in samples() if len(wanted) == 3]
    for wanted_hour in (12, 0):
        offset = (wanted_hour - datetime.now(timezone.utc).hour + 12) % 24 - 12
        local = datetime.now(timezone(timedelta(hours=offset)))
        zone = f"/usr/share/zoneinfo/Etc/GMT{-offset:+d}"  # the names of these zones have the sign turned round
        restart = f"ln -sf {zone} /etc/localtime; while pkill -x wazuh-analysisd; do sleep 1; done; /var/ossec/bin/wazuh-analysisd" + WAIT
        moved = subprocess.run(["docker", "exec", manager, "bash", "-c", restart], capture_output=True, text=True, timeout=300, check=False)
        assert moved.returncode == 0, moved.stdout + moved.stderr
        # A line of the samples names its rules in this order: in the window, at night, on a weekend.
        weekend, night = local.weekday() >= 5, wanted_hour == 0
        places = [1, 2] if weekend and night else [2] if weekend else [1] if night else [0]
        for (wanted, line), rule in zip(windowed, fired(manager, [line for _wanted, line in windowed]), strict=True):
            assert rule in [wanted[place] for place in places], f"{local:%A %H:%M} in {zone}: {line}"

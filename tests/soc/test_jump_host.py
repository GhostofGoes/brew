"""The container stack of dmz-jump, as its detections need it (DESIGN.md 13 and 14): who signs in from
where, with which factors, and where the evidence goes."""

from __future__ import annotations

import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
import yaml

from soc_paths import INJECTS

GUACAMOLE: Path = INJECTS / "guacamole"
SERVICES: dict[str, dict[str, Any]] = yaml.safe_load((GUACAMOLE / "docker-compose.yml").read_text())["services"]
WEB: dict[str, str] = SERVICES["guacamole"]["environment"]


def watched(tag: str) -> set[str]:
    """What the Wazuh agent of dmz-jump reads (``location``) or watches (``directories``)."""
    root = ET.fromstring(f"<root>{(INJECTS / 'wazuh' / 'agent-conf' / 'dmz.conf').read_text()}</root>")
    configs = [c for c in root.iter("agent_config") if c.get("name") in (None, "dmz-jump")]
    return {(e.text or "").strip() for c in configs for e in c.iter(tag)}


def test_a_login_event_has_the_address_of_the_client() -> None:
    """The Wazuh rules tell the vendor's tunnel from every other source. Without the valve, each login
    comes from the proxy's container. With a header that the client can add to, it comes from
    wherever the client says."""
    nginx = (GUACAMOLE / "nginx.conf").read_text()
    assert re.findall(r"^\s*proxy_set_header\s+X-Forwarded-For\s+(.*);", nginx, re.M | re.I) == ["$remote_addr"]
    assert WEB["REMOTE_IP_VALVE_ENABLED"] == "true"
    proxies = re.compile(WEB["REMOTE_IP_VALVE_INTERNAL_PROXIES"])
    assert proxies.fullmatch("172.18.0.5") and not proxies.fullmatch("10.99.0.2")


@pytest.mark.parametrize(
    ("rosters", "said"),
    [
        (("ridgeline.env",), ["creating the vendor technicians' named accounts"]),
        (("staff.env",), ["no {etc}/ridgeline.env: no vendor account", "creating the named accounts of the company's staff"]),
        ((), ["no {etc}/ridgeline.env: no vendor account", "no {etc}/staff.env either: only the app's cmadmin can sign in"]),
    ],
    ids=["the vendor's", "the staff's", "none"],
)
def test_the_start_says_who_can_sign_in(tmp_path: Path, rosters: tuple[str, ...], said: list[str]) -> None:
    """The start script on stand-ins for docker and openssl: what it writes to the journal
    about the accounts is true at a jump host of the vendor, of the staff, and of nobody."""
    etc, bin_dir = tmp_path / "etc", tmp_path / "bin"
    (etc / "guacamole-tls").mkdir(parents=True)
    (etc / "guacamole-tls/server.key").write_text("key\n")
    bin_dir.mkdir()
    (bin_dir / "openssl").write_text("#!/bin/sh\necho 00\n")
    (bin_dir / "docker").write_text('#!/bin/sh\ncase "$1" in inspect) echo healthy ;; exec) cat > /dev/null ;; esac\n')
    for name in ("docker", "openssl"):
        (bin_dir / name).chmod(0o755)
    for name in rosters:
        source = INJECTS / ("fleet/ep/guacamole" if name == "staff.env" else "guacamole") / name
        (etc / name).write_text(source.read_text())
    script = (GUACAMOLE / "cm-guacamole-start").read_text()
    for name, path in (("DIR=/opt/cherrymountain/guacamole", tmp_path), ("ETC=/etc/cherrymountain", etc), ("LIB=/usr/local/lib/cm-guacamole", GUACAMOLE)):
        assert script.count(f"\n{name}\n") == 1
        script = script.replace(f"\n{name}\n", f"\n{name.partition('=')[0]}={path}\n")
    ran = subprocess.run(["bash", "-c", script], env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}, capture_output=True, text=True, check=False, timeout=60)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    lines = [line.removeprefix("cm-guacamole-start: ") for line in ran.stdout.splitlines()]
    about = [line for line in lines if "account" in line or "sign in" in line]
    assert about == [line.format(etc=etc) for line in said]


def test_mfa_is_on_when_the_settings_file_does_not_say() -> None:
    """The unit starts without /etc/default/cm-guacamole too, for example in a range without the app."""
    assert WEB["TOTP_ENABLED"] == "${TOTP_ENABLED:-true}"


def test_session_recordings_go_to_the_directory_that_wazuh_watches() -> None:
    """guacd writes a recording to HISTORY_PATH, which is the web application's search path. It has to
    be one directory of the host for both. In a volume, nobody sees a new recording or a deleted one."""
    mounts: dict[str, dict[str, str]] = {
        name: {target: f"{source}:{mode}" for source, target, mode in ((*v.split(":"), "rw")[:3] for v in SERVICES[name]["volumes"])}
        for name in ("guacamole", "guacd")
    }
    target = WEB["RECORDING_SEARCH_PATH"]
    assert mounts["guacd"][target] == "/var/lib/cm-guacamole/recordings:rw"
    assert mounts["guacamole"][target] == "/var/lib/cm-guacamole/recordings:ro"
    assert "/var/lib/cm-guacamole/recordings" in watched("directories")


def test_every_container_logs_to_the_file_that_wazuh_reads() -> None:
    """The web application writes the logins to its own output, and Docker names the container in
    each line. A name that the rsyslog rule lacks leaves the login in /var/log/syslog, unread."""
    rule = (GUACAMOLE / "30-cm-guacamole.conf").read_text()
    assert set(re.findall(r"\$programname == '([^']+)'", rule)) == {s["container_name"] for s in SERVICES.values()}
    (file,) = re.findall(r'file="([^"]+)"', rule)
    assert file in watched("location")
    for name, service in SERVICES.items():
        assert service["logging"] == {
            "driver": "syslog",
            "options": {"syslog-address": "unixgram:///dev/log", "tag": "{{.Name}}"},
        }, name

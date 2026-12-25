"""Run the synthetic traffic through Suricata and Zeek (DESIGN.md 14), where they are installed.

The prek hook cm-soc-tests runs these tests with what the machine has. The Suricata
tests need Malcolm's image, or else a `suricata` on the PATH (the dev container has
noble's 7.0.3, which passes). The Zeek tests need Malcolm's image. A test without its
program is skipped, but not in CI, which pulls both images and fails on a skip. To run
them all on your machine, pull the images of the release that images/cm-malcolm.yml
installs:

    tag=$(sed -n 's/^ *MALCOLM_IMAGE_TAG=//p' images/cm-malcolm.yml)
    docker pull ghcr.io/idaholab/malcolm/suricata:$tag
    docker pull ghcr.io/idaholab/malcolm/zeek:$tag
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from soc_paths import INJECTS, ROOT, dnp3_outputs

scapy = pytest.importorskip("scapy")
import detection_pcaps  # noqa: E402

MALCOLM: Path = INJECTS / "malcolm"
#: The release of the sensor VM, so that the rules are tested in what the range runs.
MALCOLM_TAG: str = re.search(r"MALCOLM_IMAGE_TAG=(\S+)", (ROOT / "images" / "cm-malcolm.yml").read_text())[1]  # type: ignore[index]
SURICATA_IMAGE: str = f"ghcr.io/idaholab/malcolm/suricata:{MALCOLM_TAG}"
ZEEK_IMAGE: str = f"ghcr.io/idaholab/malcolm/zeek:{MALCOLM_TAG}"
RULES: Path = MALCOLM / "cherrymountain.rules"
ZEEK_SCRIPTS: Path = MALCOLM / "zeek"
SURICATA_INCLUDE: Path = MALCOLM / "cm-suricata.yaml"


def image_present(image: str) -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode == 0


SURICATA_IN_DOCKER: bool = image_present(SURICATA_IMAGE)
needs_suricata = pytest.mark.skipif(
    not SURICATA_IN_DOCKER and shutil.which("suricata") is None, reason="neither Malcolm's Suricata image nor suricata is available"
)
needs_zeek = pytest.mark.skipif(not image_present(ZEEK_IMAGE), reason="Malcolm's Zeek image is not available")


def in_container(image: str, program: str, args: list[str], work: Path, scripts: dict[Path, str]) -> subprocess.CompletedProcess[str]:
    """Run ``program`` in ``work``, which has the same path in the container, next to copies
    of the ``scripts`` directories. The files are copied in and out, not mounted: in the
    dev container the daemon is the host's, which knows no path of the container."""
    create = ["docker", "create", "--network", "none", "--user", "root", "--workdir", str(work), "--entrypoint", program, image, *args]
    container = subprocess.run(create, capture_output=True, text=True, check=True).stdout.strip()
    try:
        # `docker cp` makes no parent directory; an archive that names the whole path does.
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tree:
            for source, target in {work: str(work), **scripts}.items():
                tree.add(source, arcname=target)
        subprocess.run(["docker", "cp", "-", f"{container}:/"], input=archive.getvalue(), capture_output=True, check=True)
        result = subprocess.run(["docker", "start", "--attach", container], capture_output=True, text=True, check=False)
        subprocess.run(["docker", "cp", f"{container}:{work}/.", str(work)], capture_output=True, check=True)
        return result
    finally:
        subprocess.run(["docker", "rm", "--force", "--volumes", container], capture_output=True, check=False)


def suricata(work: Path, *args: str) -> str:
    """Run Suricata and return its standard output."""
    if SURICATA_IN_DOCKER:
        result = in_container(SURICATA_IMAGE, "suricata-offline", list(args), work, {MALCOLM: str(MALCOLM)})
    else:
        result = subprocess.run(["suricata", *args], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def suricata_config(work: Path, include: Path | None) -> Path:
    """The stock configuration, with ``include`` added the way Malcolm adds it (an include
    at the end)."""
    stock = Path("/etc/suricata/suricata.yaml")
    if SURICATA_IN_DOCKER:
        text = subprocess.run(
            ["docker", "run", "--rm", "--entrypoint", "cat", SURICATA_IMAGE, str(stock)], capture_output=True, text=True, check=True
        ).stdout
    else:
        text = stock.read_text()
    config = work / "suricata.yaml"
    config.write_text(text + (f"\ninclude:\n  - {include}\n" if include else ""))
    return config


def suricata_events(pcap: Path, work: Path, include: Path | None = SURICATA_INCLUDE) -> list[dict]:
    """The alerts Suricata raises on ``pcap`` with the range's rules."""
    work.mkdir()
    shutil.copy(pcap, work / "t.pcap")
    suricata(
        work, "-r", str(work / "t.pcap"), "-c", str(suricata_config(work, include)), "-S", str(RULES), "-l", str(work), "-k", "none",
        "--set", "app-layer.protocols.modbus.enabled=yes", "--set", "app-layer.protocols.dnp3.enabled=yes",
    )
    events = (json.loads(line) for line in (work / "eve.json").read_text().splitlines())
    return [event for event in events if event.get("event_type") == "alert"]


def sids(events: list[dict]) -> set[int]:
    return {int(event["alert"]["signature_id"]) for event in events}


@needs_suricata
def test_every_rule_fires_on_its_traffic(tmp_path: Path) -> None:
    pcap = tmp_path / "t.pcap"
    detection_pcaps.suricata_pcap(pcap)
    fired = sids(suricata_events(pcap, tmp_path / "log", include=None))
    assert detection_pcaps.EXPECTED_SIDS <= fired, f"silent rules: {sorted(detection_pcaps.EXPECTED_SIDS - fired)}"


@needs_suricata
def test_every_rule_fires_on_mirrored_traffic(tmp_path: Path) -> None:
    """The same traffic as the mirror delivers it: one VLAN tag per direction of a
    routed flow, and one direction only of a flow whose other end is on no mirrored
    VLAN. Suricata's defaults (the VLAN in the flow key, both directions needed for an
    established session) lose every rule with flow:established or an application-layer
    keyword on such a flow; cm-suricata.yaml is what makes them fire."""
    plain = tmp_path / "t.pcap"
    detection_pcaps.suricata_pcap(plain)
    pcap = tmp_path / "mirrored.pcap"
    kept, dropped = detection_pcaps.mirrored(plain, pcap)
    assert kept > 0 and dropped > 0, "the pcap has no flow with an end outside the mirrored VLANs"
    fired = sids(suricata_events(pcap, tmp_path / "with"))
    assert detection_pcaps.EXPECTED_SIDS <= fired, f"silent rules: {sorted(detection_pcaps.EXPECTED_SIDS - fired)}"
    # Without the include the test would not notice its loss: the defaults must miss some.
    default = sids(suricata_events(pcap, tmp_path / "without", include=None))
    assert detection_pcaps.EXPECTED_SIDS - default, "Suricata's defaults fire every rule: the pcap is not mirror-shaped"


@needs_suricata
def test_the_life_safety_rules_match_their_coils_and_no_others(tmp_path: Path) -> None:
    """Suricata counts Modbus addresses from 1, so a rule names the coil's PDU address + 1."""
    expected = detection_pcaps.coil_writes_pcap(tmp_path / "t.pcap")
    fired: dict[int, set[int]] = {port: set() for port in expected}
    for event in suricata_events(tmp_path / "t.pcap", tmp_path / "log"):
        fired[event["src_port"]].add(int(event["alert"]["signature_id"]))
    assert fired == expected


@needs_suricata
def test_a_trip_after_a_dispatch_on_the_same_session_is_seen(tmp_path: Path) -> None:
    """utility-derms keeps one session open and dispatches over it. Zeek reads nothing more
    of a session after a setpoint, so Suricata must."""
    detection_pcaps.trip_after_dispatch_pcap(tmp_path / "t.pcap")
    fired = {int(event["alert"]["signature_id"]) for event in suricata_events(tmp_path / "t.pcap", tmp_path / "log")}
    assert fired == {9000136, 9000137, 9000138}


@needs_suricata
def test_every_plc_operation_and_every_control_outside_the_dnp3_map_is_seen(tmp_path: Path) -> None:
    """One S7comm function or one DNP3 point that a rule leaves out is a blind spot, for
    example the start of a PLC, or the trip of the RTU-1 feeder. The utility's own points
    raise no more than the baseline."""
    expected = detection_pcaps.operations_pcap(tmp_path / "t.pcap", dnp3_outputs())
    fired: dict[int, set[int]] = {port: set() for port in expected}
    for event in suricata_events(tmp_path / "t.pcap", tmp_path / "log"):
        fired[event["src_port"]].add(int(event["alert"]["signature_id"]))
    assert {port: found - {9000134, 9000135, 9000136} for port, found in fired.items()} == expected


@needs_suricata
def test_a_breaker_command_in_a_second_object_is_seen(tmp_path: Path) -> None:
    """The rules test every object of a DNP3 request, and the first point of each."""
    second_object, second_point = detection_pcaps.two_breaker_requests_pcap(tmp_path / "t.pcap")
    fired: dict[int, set[int]] = {second_object: set(), second_point: set()}
    for event in suricata_events(tmp_path / "t.pcap", tmp_path / "log"):
        fired[event["src_port"]].add(int(event["alert"]["signature_id"]))
    assert fired == {second_object: {9000137, 9000138}, second_point: {9000137}}


@needs_suricata
@pytest.mark.parametrize(
    ("server_first", "silent"),
    [
        pytest.param(False, set(), id="client first"),
        pytest.param(
            True, {9000110, 9000170, 9000171, 9000172, 9000173}, id="server first",
            marks=pytest.mark.skipif(not SURICATA_IN_DOCKER, reason="Suricata 7 does not turn such a DNP3 session round"),
        ),
    ],
)
def test_the_rules_fire_on_sessions_that_were_open_before_suricata(tmp_path: Path, server_first: bool, silent: set[int]) -> None:
    """Malcolm is up after the pollers, which keep one TCP session open. When the first
    packet Suricata sees of a session is the server's, it takes the server for the client:
    the Modbus rules are silent then, and no others. 9000143 matches the SYN itself."""
    plain, mirror, pcap = (tmp_path / name for name in ("t.pcap", "mirrored.pcap", "open.pcap"))
    detection_pcaps.suricata_pcap(plain)
    detection_pcaps.mirrored(plain, mirror)
    detection_pcaps.without_handshakes(mirror, pcap, server_first)
    fired = sids(suricata_events(pcap, tmp_path / "log"))
    assert detection_pcaps.EXPECTED_SIDS - fired == {9000143} | silent


@needs_suricata
@pytest.mark.parametrize("server_first", [False, True])
def test_normal_polling_on_an_open_session_is_quiet(tmp_path: Path, server_first: bool) -> None:
    """On a session that Suricata reads the wrong way round, a PLC's echo of a write is a
    write from the PLC. Such a session also hides a Modbus attack from Suricata."""
    plain, pcap = tmp_path / "t.pcap", tmp_path / "mirrored.pcap"
    detection_pcaps.open_sessions_pcap(plain, server_first)
    detection_pcaps.mirrored(plain, pcap)
    fired = sids(suricata_events(pcap, tmp_path / "log"))
    assert fired - {9000171} == {9000137, 9000138}
    assert server_first or 9000171 in fired


@needs_suricata
def test_the_include_keeps_the_rest_of_the_stream_section(tmp_path: Path) -> None:
    """A nested `stream:` in an included file replaces the section Malcolm wrote (its
    memory caps and checksum setting); the dotted keys of cm-suricata.yaml do not."""
    dump = suricata(tmp_path, "--dump-config", "-c", str(suricata_config(tmp_path, SURICATA_INCLUDE)))
    values = dict(line.split(" = ", 1) for line in dump.splitlines() if " = " in line)
    assert values["vlan.use-for-tracking"] == "false"
    assert values["stream.async-oneside"] == "true"
    assert values["stream.midstream"] == "true"
    assert "stream.memcap" in values and "stream.reassembly.depth" in values


@needs_suricata
def test_a_health_check_raises_no_alert_and_hides_no_vendor_session(tmp_path: Path) -> None:
    """SCORCH run 0 starts with the health check, and the vendor's session follows at once.
    The probes open the same ports without a byte: an alert on one of them would also use up
    the one alert in 5 minutes that the session gets."""
    plain, pcap = tmp_path / "t.pcap", tmp_path / "mirrored.pcap"
    detection_pcaps.after_health_check_pcap(plain, minutes=3, vendor=True)
    detection_pcaps.mirrored(plain, pcap)
    events = suricata_events(pcap, tmp_path / "log")
    assert sorted((int(event["alert"]["signature_id"]), event["dest_ip"], event["dest_port"]) for event in events) == [
        (9000151, "10.20.10.12", 8443),
        (9000161, "10.10.20.11", 443),
        (9000163, "10.20.30.12", 3389),
    ]


def zeek_notices(pcap: Path, work: Path) -> list[dict[str, str]]:
    """The notices the range's script raises on ``pcap`` in Malcolm's Zeek image, one
    dictionary of the log's fields for each."""
    work.mkdir()
    shutil.copy(pcap, work / "t.pcap")
    custom = {ZEEK_SCRIPTS: "/usr/local/zeek/share/zeek/site/custom"}
    result = in_container(ZEEK_IMAGE, "/usr/local/zeek/bin/zeek-offline", ["-C", "-r", "t.pcap", "local"], work, custom)
    assert result.returncode == 0, result.stderr[-2000:]
    log = work / "notice.log"
    lines = log.read_text().splitlines() if log.exists() else []  # Zeek writes no log without a notice
    if not lines:
        return []
    fields = next(line for line in lines if line.startswith("#fields")).split("\t")[1:]
    return [dict(zip(fields, line.split("\t"), strict=True)) for line in lines if not line.startswith("#")]


@needs_zeek
def test_every_notice_fires_on_its_traffic(tmp_path: Path) -> None:
    detection_pcaps.zeek_pcap(tmp_path / "t.pcap")
    notices = zeek_notices(tmp_path / "t.pcap", tmp_path / "log")
    raised = {notice["note"] for notice in notices}
    assert detection_pcaps.EXPECTED_NOTICES <= raised, f"silent notices: {sorted(detection_pcaps.EXPECTED_NOTICES - raised)}"
    # The range's own BACnet discovery (Who-Is to the limited broadcast) is not a notice.
    assert not [notice for notice in notices if "255.255.255.255" in notice.values()], "a notice on the range's normal BACnet discovery"


@needs_zeek
def test_a_bacnet_write_is_seen_after_the_device_spoke_first(tmp_path: Path) -> None:
    expected = detection_pcaps.bacnet_device_first_pcap(tmp_path / "t.pcap")
    notices = zeek_notices(tmp_path / "t.pcap", tmp_path / "log")
    assert {(notice["note"], notice["src"], notice["dst"]) for notice in notices} == expected


@needs_zeek
def test_zeek_sees_the_attacks_on_open_sessions(tmp_path: Path) -> None:
    """The cover for the sessions that Suricata reads the wrong way round."""
    detection_pcaps.open_sessions_pcap(tmp_path / "t.pcap", server_first=True)
    raised = {notice["note"] for notice in zeek_notices(tmp_path / "t.pcap", tmp_path / "log")}
    assert raised == {"CherryMountain::Life_Safety_Write", "CherryMountain::DNP3_Control_Outside_Map"}


@needs_zeek
def test_zeek_names_every_binary_control_outside_the_dnp3_map(tmp_path: Path) -> None:
    """The CROBs that Suricata gets: a notice names each point that the utility does not have,
    whatever the encoding of the index, and none of its two enables. Zeek's parser does not
    read a setpoint."""
    outputs = dnp3_outputs()
    detection_pcaps.operations_pcap(tmp_path / "t.pcap", outputs)
    notices = zeek_notices(tmp_path / "t.pcap", tmp_path / "log")
    seen = [re.search(r" on binary output (\d+) from 192\.0\.2\.10", notice["msg"]) for notice in notices if notice["note"].endswith("::DNP3_Control_Outside_Map")]
    assert all(seen)
    assert {int(found[1]) for found in seen if found} == {*range(9), 0x0104, 0x0400} - outputs["bo"]


@needs_zeek
def test_zeek_sees_a_breaker_command_anywhere_in_a_request(tmp_path: Path) -> None:
    """The cover for the point that the Suricata rules do not see."""
    detection_pcaps.two_breaker_requests_pcap(tmp_path / "t.pcap")
    notices = zeek_notices(tmp_path / "t.pcap", tmp_path / "log")
    assert {notice["note"] for notice in notices} == {"CherryMountain::DNP3_Control_Outside_Map"}
    assert [output for output in ("output 2", "output 3") if any(output in notice["msg"] for notice in notices)] == ["output 2", "output 3"]


@needs_zeek
@pytest.mark.parametrize(
    ("open_minutes", "upload_minute", "correlated"),
    [(180, 150, True), (10, 100, True), (10, 150, False)],
    ids=["in a session of three hours", "within two hours after one", "later"],
)
def test_a_plc_change_is_tied_to_the_vendor_session(tmp_path: Path, open_minutes: int, upload_minute: int, correlated: bool) -> None:
    detection_pcaps.vendor_session_pcap(tmp_path / "t.pcap", open_minutes, upload_minute)
    raised = {notice["note"] for notice in zeek_notices(tmp_path / "t.pcap", tmp_path / "log")}
    assert "CherryMountain::PLC_Program_Upload_Suspected" in raised
    assert ("CherryMountain::PLC_Change_During_Vendor_Session" in raised) == correlated


@needs_zeek
@pytest.mark.parametrize(("minutes", "vendor"), [(3, True), (90, False)], ids=["the vendor, soon after", "the engineer, later"])
def test_a_health_check_is_not_a_vendor_session(tmp_path: Path, minutes: int, vendor: bool) -> None:
    """The probes open RDP and SSH from dmz-jump and the REST port of every PLC, without a
    byte. They were a vendor session and five PLC changes: the notice of a real change in the
    next 10 minutes was suppressed, and an upload of the brewery's own engineer in the next
    two hours was put down to the vendor."""
    detection_pcaps.after_health_check_pcap(tmp_path / "t.pcap", minutes, vendor)
    notices = zeek_notices(tmp_path / "t.pcap", tmp_path / "log")
    expected = {("CherryMountain::PLC_Program_Upload_Suspected", "10.20.10.12")}
    if vendor:
        expected.add(("CherryMountain::PLC_Change_During_Vendor_Session", "10.20.10.12"))
    assert {(notice["note"], notice["id.resp_h"]) for notice in notices} == expected

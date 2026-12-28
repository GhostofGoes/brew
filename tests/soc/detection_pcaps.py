"""Synthetic traffic for the baseline detections of Malcolm (DESIGN.md 14).

Two pcaps that every detection must fire on, built with scapy:

* ``suricata_pcap``: one flow per Suricata rule of topology/phenix-injects/malcolm/cherrymountain.rules
  (a Modbus write from a host that may not write, an S7comm PLC stop from a host
  that is not the EWS, BDT management from a host that is not a BBMD, and so on), next
  to flows that must stay quiet.
* ``zeek_pcap``: the same for cherrymountain.zeek, plus Modbus polls in which the ATS and
  the load-shed bit change.

``mirrored`` rewrites a pcap into what Malcolm's capture port really gets from the
phenix mirror: each frame with the VLAN tag of the host it was delivered to, and no
frame for a host that is not on a mirrored VLAN.

``test_detection_traffic.py`` runs them through Suricata and through Zeek's image
when those are installed (and is skipped otherwise). Run the module to write the files:

    python3 detection_pcaps.py DIRECTORY

Needs scapy (pip install scapy). The traffic is hand-built and valid at the
protocol level (full TCP sessions, DNP3 link CRCs); it is no model of the plant.
"""

from __future__ import annotations

import base64
import ipaddress
import struct
import sys
from pathlib import Path

import yaml
from scapy.layers.inet import IP, TCP, UDP
from scapy.layers.l2 import Dot1Q, Ether
from scapy.packet import Raw
from scapy.utils import rdpcap, wrpcap

CONFIGS: Path = Path(__file__).resolve().parents[2] / "topology" / "phenix-configs"
#: The vendor's tunnel address reaches dmz-jump from dmz-vpn, a host on the DMZ: the
#: answers to it are delivered at dmz-vpn's tap.
TUNNEL: tuple[str, str] = ("10.99.0.0/24", "DMZ")

#: What the Suricata pcap must raise: every sid of cherrymountain.rules.
EXPECTED_SIDS: frozenset[int] = frozenset(
    {
        9000110, 9000111, 9000112, 9000113, 9000114, 9000115, 9000116, 9000120, 9000121, 9000122, 9000123, 9000124,
        9000125, 9000126, 9000127, 9000130, 9000131, 9000132, 9000133, 9000134, 9000135, 9000136,
        9000137, 9000138, 9000139,
        9000140, 9000141, 9000142, 9000143, 9000144, 9000150, 9000151, 9000160, 9000161, 9000162, 9000163, 9000164,
        9000165,
        9000170, 9000171, 9000172, 9000173, 9000174,
    }
)
#: What the Zeek pcap must raise (the notice types of cherrymountain.zeek that need no TLS).
EXPECTED_NOTICES: frozenset[str] = frozenset(
    {
        "CherryMountain::BACnet_BBMD_Management",
        "CherryMountain::BACnet_Forwarded_NPDU_Unexpected",
        "CherryMountain::BACnet_Cross_Zone_Unexpected",
        "CherryMountain::BACnet_Write_Unexpected",
        "CherryMountain::Field_Host_Unknown",
        "CherryMountain::PLC_Program_Upload_Suspected",
        "CherryMountain::ATS_Transfer_To_Emergency",
        "CherryMountain::ATS_Transfer_To_Utility",
        "CherryMountain::Load_Shed_Active",
        "CherryMountain::Load_Shed_Cleared",
        "CherryMountain::DNP3_Control_Outside_Map",
        "CherryMountain::Life_Safety_Write",
        "CherryMountain::CO2_Supply_Shutoff",
        "CherryMountain::CO2_Supply_Shutoff_Reset",
        "CherryMountain::Vessel_Entry_Violation",
        "CherryMountain::Transfer_Not_Permitted",
        "CherryMountain::PLC_Change_During_Vendor_Session",
    }
)


def ethernet() -> Ether:
    """An Ethernet header with fixed addresses. Without them scapy looks up a route and a
    neighbor for every packet, and a pcap takes minutes instead of a second."""
    return Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")


def crc_dnp(data: bytes) -> bytes:
    crc: int = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA6BC if crc & 1 else crc >> 1
    return struct.pack("<H", ~crc & 0xFFFF)


def dnp3_frame(ctrl: int, dest: int, src: int, user: bytes) -> bytes:
    head: bytes = b"\x05\x64" + bytes([5 + len(user), ctrl]) + struct.pack("<HH", dest, src)
    out: bytes = head + crc_dnp(head)
    for i in range(0, len(user), 16):
        block: bytes = user[i : i + 16]
        out += block + crc_dnp(block)
    return out


class Builder:
    """Collects packets, one tick of 10 ms apart."""

    def __init__(self) -> None:
        self.packets: list = []
        self.now: float = 1_700_000_000.0
        self.port: int = 30000

    def add(self, packet) -> None:
        packet.time = self.now
        self.now += 0.01
        self.packets.append(packet)

    def udp(self, src: str, dst: str, payload: bytes, dport: int = 47808, sport: int = 47808) -> None:
        self.add(ethernet() / IP(src=src, dst=dst) / UDP(sport=sport, dport=dport) / Raw(payload))

    def tcp(self, src: str, dst: str, dport: int, request: bytes = b"", response: bytes = b"", sport: int | None = None) -> None:
        """A full session: handshake, one request, one answer, close."""
        if sport is None:
            self.port += 1
            sport = self.port
        seq, ack = 1000, 5000
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="S", seq=seq))
        self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="SA", seq=ack, ack=seq + 1))
        seq += 1
        ack += 1
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="A", seq=seq, ack=ack))
        for i in range(0, len(request), 1400):
            chunk: bytes = request[i : i + 1400]
            self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="PA", seq=seq, ack=ack) / Raw(chunk))
            seq += len(chunk)
            self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="A", seq=ack, ack=seq))
        if response:
            self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="PA", seq=ack, ack=seq) / Raw(response))
            ack += len(response)
            self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="A", seq=seq, ack=ack))
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="FA", seq=seq, ack=ack))
        self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="FA", seq=ack, ack=seq + 1))
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="A", seq=seq + 1, ack=ack + 1))

    def open_session(self, client: str, server: str, dport: int, messages: list[tuple[str, bytes]]) -> None:
        """Messages of a session that was open before the capture began: no handshake and
        no close. Each message is ("request" or "answer", payload)."""
        self.port += 1
        seq, ack = 1000, 5000
        for kind, payload in messages:
            if kind == "request":
                self.add(ethernet() / IP(src=client, dst=server) / TCP(sport=self.port, dport=dport, flags="PA", seq=seq, ack=ack) / Raw(payload))
                seq += len(payload)
            else:
                self.add(ethernet() / IP(src=server, dst=client) / TCP(sport=dport, dport=self.port, flags="PA", seq=ack, ack=seq) / Raw(payload))
                ack += len(payload)

    def modbus_poll(self, src: str, dst: str, function: int, start: int, quantity: int, answers: list[bytes]) -> None:
        """One TCP session with a read per answer, so that a watched bit can change between reads."""
        self.port += 1
        sport: int = self.port
        seq, ack = 1000, 5000
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=502, flags="S", seq=seq))
        self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=502, dport=sport, flags="SA", seq=ack, ack=seq + 1))
        seq += 1
        ack += 1
        self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=502, flags="A", seq=seq, ack=ack))
        for tid, data in enumerate(answers, start=1):
            request: bytes = struct.pack(">HHHBBHH", tid, 0, 6, 1, function, start, quantity)
            self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=502, flags="PA", seq=seq, ack=ack) / Raw(request))
            seq += len(request)
            response: bytes = struct.pack(">HHHBBB", tid, 0, 3 + len(data), 1, function, len(data)) + data
            self.add(ethernet() / IP(src=dst, dst=src) / TCP(sport=502, dport=sport, flags="PA", seq=ack, ack=seq) / Raw(response))
            ack += len(response)
            self.add(ethernet() / IP(src=src, dst=dst) / TCP(sport=sport, dport=502, flags="A", seq=seq, ack=ack))


def mbap(tid: int, pdu: bytes) -> bytes:
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, 1) + pdu


def s7(function: int, extra: bytes = b"") -> bytes:
    """An S7comm job: TPKT, COTP, the S7 header, and the function as the first parameter byte."""
    param: bytes = bytes([function]) + extra
    header: bytes = bytes.fromhex("3201") + b"\x00\x00" + b"\x00\x01" + struct.pack(">HH", len(param), 0)
    body: bytes = bytes.fromhex("02f080") + header + param
    return b"\x03\x00" + struct.pack(">H", len(body) + 4) + body


READ_PROPERTY: bytes = bytes.fromhex("810a001101040005010c0c02000bb9194d")
WRITE_PROPERTY: bytes = bytes.fromhex("810a001901040005020f0c0100000119553e91013f")
WRITE_PROPERTY_MULTIPLE: bytes = bytes.fromhex("810a001901040005021 00c0100000119553e91013f".replace(" ", ""))
FORWARDED_NPDU: bytes = bytes.fromhex("81040012") + bytes([10, 20, 30, 10, 0xBA, 0xC0]) + bytes.fromhex("0120ffff00ff1008")
WHO_IS: bytes = bytes.fromhex("810b000c0120ffff00ff1008")


I_AM: bytes = bytes.fromhex("810a00150100" + "1000c40200001622" + "05c49100220104")
#: The WriteProperty above with a destination network in the NPDU, which moves the APDU.
ROUTED_WRITE: bytes = bytes.fromhex("810a001a" + "012400050101ff") + WRITE_PROPERTY[6:]


def FORWARDED_WRITE(original: bytes) -> bytes:  # noqa: N802 (reads like the constants)
    """An Original-Unicast request rewrapped as a Forwarded-NPDU from 10.20.20.10."""
    npdu: bytes = original[4:]
    return bytes([0x81, 0x04]) + struct.pack(">H", 10 + len(npdu)) + bytes([10, 20, 20, 10, 0xBA, 0xC0]) + npdu


def suricata_pcap(path: Path) -> None:
    b: Builder = Builder()
    write_6: bytes = mbap(1, bytes([6]) + struct.pack(">HH", 2, 999))
    write_15: bytes = mbap(2, bytes([15]) + struct.pack(">HHBB", 0, 1, 1, 1))
    read_3: bytes = mbap(3, bytes([3]) + struct.pack(">HH", 0, 4))
    # Modbus: only the first is a violation.
    b.tcp("10.10.20.11", "10.20.10.12", 502, write_6, write_6)
    b.tcp("10.20.30.12", "10.20.10.12", 502, write_6, write_6)
    b.tcp("10.20.30.10", "10.20.10.12", 502, write_15, b"")
    b.tcp("10.20.12.1", "10.20.12.10", 502, write_15, b"")
    b.tcp("10.20.20.10", "10.20.10.12", 502, read_3, b"")
    # Life-safety coils (DESIGN.md 6.3, 6.7): the CO2 valve on rio-utilities from a
    # rogue host and from plc-utilities (quiet); a PLC's RIO output image (plc-utilities
    # coil 804, the CO2 valve); the CO2 shutoff reset and an entry permit from the EWS,
    # and both from scada-fuxa (quiet); the transfer permissive on rio-cellar from the EWS,
    # and all of that RIO's coils from plc-cellar (quiet).
    b.tcp("10.20.14.99", "10.20.14.10", 502, mbap(4, bytes([5]) + struct.pack(">HH", 4, 0xFF00)), b"")
    b.tcp("10.20.14.1", "10.20.14.10", 502, mbap(4, bytes([15]) + struct.pack(">HHBB", 0, 8, 1, 0x10)), b"")
    b.tcp("10.20.30.10", "10.20.10.14", 502, mbap(5, bytes([5]) + struct.pack(">HH", 804, 0xFF00)), b"")
    b.tcp("10.20.30.12", "10.20.10.14", 502, mbap(6, bytes([5]) + struct.pack(">HH", 12, 0xFF00)), b"")
    b.tcp("10.20.30.10", "10.20.10.14", 502, mbap(6, bytes([5]) + struct.pack(">HH", 12, 0xFF00)), b"")
    b.tcp("10.20.30.12", "10.20.10.12", 502, mbap(7, bytes([5]) + struct.pack(">HH", 36, 0x0000)), b"")
    b.tcp("10.20.30.10", "10.20.10.12", 502, mbap(7, bytes([5]) + struct.pack(">HH", 36, 0xFF00)), b"")
    b.tcp("10.20.30.12", "10.20.12.10", 502, mbap(8, bytes([5]) + struct.pack(">HH", 20, 0xFF00)), b"")
    b.tcp("10.20.12.1", "10.20.12.10", 502, mbap(8, bytes([15]) + struct.pack(">HHB", 0, 25, 4) + bytes(4)), b"")
    # S7comm: a write and a PLC stop from the wrong hosts.
    write_var: bytes = s7(0x05, bytes.fromhex("01120a10020001000184000000") + bytes.fromhex("000400"))
    b.tcp("10.10.20.11", "10.20.10.13", 102, write_var)
    b.tcp("10.20.30.10", "10.20.10.13", 102, write_var)
    b.tcp("10.20.30.10", "10.20.10.13", 102, s7(0x29, b"\x00\x00\x00\x00\x00\x09P_PROGRAM"))
    b.tcp("10.20.30.12", "10.20.10.13", 102, s7(0x29, b"\x00\x00\x00\x00\x00\x09P_PROGRAM"))
    # BACnet: BBMDs talking to each other are fine; the rest is not.
    b.udp("10.20.30.13", "10.30.10.5", FORWARDED_NPDU)
    b.udp("10.30.10.5", "10.20.30.13", FORWARDED_NPDU)
    b.udp("10.20.30.10", "10.30.10.22", READ_PROPERTY)
    b.udp("10.20.30.12", "10.30.10.22", WRITE_PROPERTY)
    # scada-fuxa only reads the BAS devices (DESIGN.md 6.7): its write alerts.
    b.udp("10.20.30.10", "10.30.10.22", WRITE_PROPERTY)
    # A write sent as Distribute-Broadcast-To-Network (0x09) is still a write, and
    # one relayed in a Forwarded-NPDU (here by the BAS BBMD) is never expected.
    b.udp("10.20.20.10", "10.30.10.5", bytes([0x81, 0x09]) + WRITE_PROPERTY[2:])
    b.udp("10.30.10.5", "10.30.10.22", FORWARDED_WRITE(WRITE_PROPERTY))
    b.udp("10.30.10.5", "10.30.10.22", FORWARDED_WRITE(WRITE_PROPERTY_MULTIPLE))
    b.udp("10.20.20.10", "10.30.10.22", WRITE_PROPERTY)
    b.udp("10.20.20.10", "10.30.10.22", WRITE_PROPERTY_MULTIPLE)
    for function in (1, 2, 5, 6, 8):
        b.udp("10.10.20.11", "10.30.10.5", bytes([0x81, function, 0, 4]))
    b.udp("10.20.20.10", "10.30.10.21", FORWARDED_NPDU)
    b.udp("10.30.10.20", "10.20.20.10", READ_PROPERTY)
    # DNP3: control operations from the wrong host and from utility-derms.
    crob: bytes = bytes([0x41, 0x01]) + struct.pack("<II", 100, 100) + bytes([0x00])

    def operate(function: int) -> bytes:
        return dnp3_frame(0xC4, 4, 3, bytes([0xC1, 0xC1, function, 0x0C, 0x01, 0x17, 0x01, 0x02]) + crob)

    for function in (3, 4, 5, 6):
        b.tcp("10.10.20.11", "10.20.15.10", 20000, operate(function))
    # From utility-derms: a CROB on BO 2 (the packaging feeder's trip, which is not the
    # utility's: 9000137 and 9000138), one on BO 2 with a 2-byte index (9000139), the
    # setpoints of the DER dispatch in each Analog Output Block variation (9000134 to
    # 9000136), and one on AO 2, plc-power's battery setpoint (9000144).
    b.tcp("192.0.2.10", "10.20.15.10", 20000, operate(5))
    b.tcp(
        "192.0.2.10",
        "10.20.15.10",
        20000,
        dnp3_frame(0xC4, 4, 3, bytes([0xC1, 0xC1, 5, 0x0C, 0x01, 0x28, 0x01, 0x00, 0x02, 0x00]) + crob),
    )
    for variation, value in ((1, struct.pack("<i", 500)), (2, struct.pack("<h", 500)), (3, struct.pack("<f", 50.0))):
        ao: bytes = bytes([0xC1, 0xC1, 5, 0x29, variation, 0x17, 0x01, 0x03]) + value + b"\x00"
        b.tcp("192.0.2.10", "10.20.15.10", 20000, dnp3_frame(0xC4, 4, 3, ao))
    b.tcp("192.0.2.10", "10.20.15.10", 20000, dnp3_frame(0xC4, 4, 3, setpoint(3, 2)))
    # OPC UA to plc-brewhouse: scada-fuxa is expected, an HMI kiosk is not, and an
    # HMI kiosk's WriteRequest (MSG chunk, service node 673) alerts too.
    hello: bytes = b"HELF" + struct.pack("<I", 28) + bytes(20)
    write_req: bytes = b"MSGF" + struct.pack("<I", 32) + bytes(16) + bytes.fromhex("0100a102") + bytes(8)
    b.tcp("10.20.30.10", "10.20.10.11", 4840, hello)
    b.tcp("10.20.20.10", "10.20.10.11", 4840, hello + write_req)
    # Telnet to relay-main from plc-power's FIELD-PWR address.
    b.tcp("10.20.16.1", "10.20.16.20", 23, b"\xff\xfd\x18")
    # A host that is not in the inventory on a field VLAN, and one that is.
    b.tcp("10.20.11.99", "10.20.11.10", 502, read_3, b"")
    b.tcp("10.20.11.1", "10.20.11.10", 502, read_3, b"")
    # OpenPLC REST, and the vendor path.
    b.tcp("10.10.20.11", "10.20.10.12", 8443, b"A" * 200)
    b.tcp("10.20.30.12", "10.20.10.12", 8443, b"A" * 200)
    b.udp("203.0.113.2", "10.10.20.10", bytes.fromhex("01000000") + b"\x11" * 144, dport=51820, sport=50000)
    b.tcp("10.99.0.2", "10.10.20.11", 443, b"GET / HTTP/1.1\r\n\r\n")
    b.tcp("10.99.0.2", "10.20.30.12", 3389, b"x" * 50)
    b.tcp("10.10.20.11", "10.20.30.12", 3389, b"x" * 50)
    b.tcp("10.10.20.12", "10.20.30.12", 22, b"SSH-2.0-x\r\n")
    # From the EWS to scada-fuxa, inside the zone, where no firewall sees it.
    b.tcp("10.20.30.12", "10.20.30.10", 22, b"SSH-2.0-x\r\n")
    wrpcap(str(path), b.packets)


def coil_writes_pcap(path: Path) -> dict[int, set[int]]:
    """Coil writes at the edges of what 9000171 to 9000174 watch, one session each, from
    the EWS (which 9000110 allows) and from scada-fuxa. Returns the sids to expect by
    source port."""
    utilities, cellar, rio_cellar = "10.20.10.14", "10.20.10.12", "10.20.12.10"
    b: Builder = Builder()
    expected: dict[int, set[int]] = {}

    def one(first: int) -> bytes:
        return mbap(1, bytes([5]) + struct.pack(">HH", first, 0))

    def many(first: int, count: int) -> bytes:
        data: bytes = bytes((count + 7) // 8)
        return mbap(1, bytes([15]) + struct.pack(">HHB", first, count, len(data)) + data)

    cases: list[tuple[str, bytes, set[int]]] = [
        # The RIO output image starts at coil 800.
        (utilities, one(799), set()),
        (utilities, one(800), {9000171}),
        (utilities, many(792, 8), set()),
        (utilities, many(796, 16), {9000171}),
        # The CO2 shutoff reset is coil 12.
        (utilities, one(11), set()),
        (utilities, one(12), {9000172}),
        (utilities, one(13), set()),
        (utilities, many(8, 4), set()),
        (utilities, many(8, 5), {9000172}),
        (utilities, many(13, 3), set()),
        # ... also as the second request of one segment.
        (utilities, mbap(1, bytes([3]) + struct.pack(">HH", 0, 1)) + one(12), {9000172}),
        # The entry permits are coils 35 to 40.
        (cellar, one(34), set()),
        (cellar, one(35), {9000173}),
        (cellar, one(40), {9000173}),
        (cellar, one(41), set()),
        (cellar, many(30, 5), set()),
        (cellar, many(30, 6), {9000173}),
        (cellar, many(30, 20), {9000173}),
        (cellar, many(41, 3), set()),
        # What keeps wort, beer, and hops off a cellar vessel is coils 16 to 24 of its RIO.
        (rio_cellar, one(15), set()),
        (rio_cellar, one(16), {9000174}),
        (rio_cellar, one(24), {9000174}),
        (rio_cellar, one(25), set()),
        (rio_cellar, many(0, 16), set()),
        (rio_cellar, many(0, 17), {9000174}),
        (rio_cellar, many(25, 3), set()),
        # Reads of the same coils are normal.
        (utilities, mbap(1, bytes([1]) + struct.pack(">HH", 0, 16)), set()),
        (cellar, mbap(1, bytes([1]) + struct.pack(">HH", 0, 64)), set()),
    ]
    for server, request, alerts in cases:
        b.tcp("10.20.30.12", server, 502, request)
        expected[b.port] = alerts
    for server, request in ((utilities, one(12)), (utilities, many(8, 5)), (cellar, one(36)), (cellar, many(35, 6))):
        b.tcp("10.20.30.10", server, 502, request)
        expected[b.port] = set()
    b.tcp("10.20.12.1", rio_cellar, 502, many(0, 25))    # what plc-cellar sends once a second
    expected[b.port] = set()
    wrpcap(str(path), b.packets)
    return expected


def setpoint(variation: int, index: int, two_bytes: bool = False) -> bytes:
    """A Direct Operate of one analog output block (group 41): 32-bit, 16-bit, float, double."""
    value: bytes = {1: struct.pack("<i", 50), 2: struct.pack("<h", 50), 3: struct.pack("<f", 50), 4: struct.pack("<d", 50)}[variation]
    point: bytes = struct.pack("<BHH", 0x28, 1, index) if two_bytes else bytes([0x17, 1, index])
    return bytes([0xC1, 0xC1, 5, 0x29, variation]) + point + value + b"\x00"


def two_breaker_requests_pcap(path: Path) -> tuple[int, int]:
    """Two DNP3 requests from utility-derms in which BO 4, a DER enable that is allowed,
    hides a breaker behind it: BO 2 in a second object, and BO 3 as the second point of
    one object. Returns their source ports."""
    crob: bytes = bytes([0x41, 0x01]) + struct.pack("<II", 100, 100) + bytes([0x00])
    head: bytes = bytes([0xC1, 0xC1, 5])
    b: Builder = Builder()
    ports: list[int] = []
    for request in (
        head + bytes([0x0C, 0x01, 0x17, 0x01, 0x04]) + crob + bytes([0x0C, 0x01, 0x17, 0x01, 0x02]) + crob,
        head + bytes([0x0C, 0x01, 0x17, 0x02, 0x04]) + crob + bytes([0x03]) + crob,
    ):
        b.tcp("192.0.2.10", "10.20.15.10", 20000, dnp3_frame(0xC4, 4, 3, request))
        ports.append(b.port)
    wrpcap(str(path), b.packets)
    return ports[0], ports[1]


def trip_after_dispatch_pcap(path: Path) -> None:
    """One session of utility-derms with a poll, three dispatches of the battery (AO 3), and
    then a CROB on BO 0, the trip of the main breaker, each with its answer."""
    messages: list[tuple[str, bytes]] = []
    crob: bytes = bytes.fromhex("c1c1050c01170100" + "4101") + struct.pack("<II", 100, 100) + b"\x00"
    for request, status in ((setpoint(3, 3), 0), (setpoint(3, 3), 0), (setpoint(3, 3), 0), (crob, 12)):
        messages.append(("request", dnp3_frame(0xC4, 4, 3, bytes.fromhex("c1c1013c0206"))))
        messages.append(("answer", dnp3_frame(0x44, 3, 4, bytes.fromhex("c1c1810000"))))
        messages.append(("request", dnp3_frame(0xC4, 4, 3, request)))
        messages.append(("answer", dnp3_frame(0x44, 3, 4, bytes.fromhex("c1c1810000") + request[3:-1] + bytes([status]))))
    b: Builder = Builder()
    b.open_session("192.0.2.10", "10.20.15.10", 20000, messages)
    wrpcap(str(path), b.packets)


def operations_pcap(path: Path, outputs: dict[str, set[int]]) -> dict[int, set[int]]:
    """Each S7comm function that changes what a PLC runs, from scada-fuxa and from the EWS, and
    a DNP3 control of each index up to 8 on rtu-der with an index of 1 and of 2 bytes: a CROB
    and a setpoint of each variation. ``outputs`` are the indexes that the utility has. Returns
    the sids to expect by source port, without 9000134 to 9000136, which come once in 300 s."""
    b: Builder = Builder()
    expected: dict[int, set[int]] = {}
    # Request download, download block, download ended, PLC control (start), PLC stop.
    for function in (0x1A, 0x1B, 0x1C, 0x28, 0x29):
        for client, alerts in (("10.20.30.10", {9000112}), ("10.20.30.12", set())):
            b.tcp(client, "10.20.10.13", 102, s7(function, bytes(7)))
            expected[b.port] = alerts
    # Setup communication and Read Var, with which FUXA polls plc-packaging.
    for function in (0xF0, 0x04):
        b.tcp("10.20.30.10", "10.20.10.13", 102, s7(function, bytes(7)))
        expected[b.port] = set()
    crob: bytes = bytes([0x41, 0x01]) + struct.pack("<II", 100, 100) + bytes([0x00])
    for index in [*range(9), 0x0104, 0x0400]:  # the last two have a 4 in one byte only
        for sid, one_point in ((9000138, bytes([0x17, 0x01, index & 0xFF])), (9000139, struct.pack("<BHH", 0x28, 1, index))):
            if index > 0xFF and sid == 9000138:
                continue
            request: bytes = bytes([0xC1, 0xC1, 5, 0x0C, 0x01]) + one_point + crob
            b.tcp("192.0.2.10", "10.20.15.10", 20000, dnp3_frame(0xC4, 4, 3, request))
            expected[b.port] = {9000137} if index in outputs["bo"] else {9000137, sid}
        for variation in (1, 2, 3, 4):
            for two_bytes in (False, True)[index > 0xFF :]:
                b.tcp("192.0.2.10", "10.20.15.10", 20000, dnp3_frame(0xC4, 4, 3, setpoint(variation, index, two_bytes)))
                expected[b.port] = set() if index in outputs["ao"] else {9000144}
    wrpcap(str(path), b.packets)
    return expected


def mirror_plan() -> dict[ipaddress.IPv4Network, int]:
    """Network -> a VLAN number, for the VLANs the mirror app listens on
    (scenario-full.yml) with the subnets the topologies give them. The numbers are
    made up (phenix assigns them at start); only that they differ matters."""
    scenario = yaml.safe_load((CONFIGS / "scenario-full.yml").read_text(encoding="utf-8"))
    mirror = next(app for app in scenario["spec"]["apps"] if app["name"] == "mirror")
    vlans: list[str] = mirror["hosts"][0]["metadata"]["vlans"]
    plan: dict[ipaddress.IPv4Network, int] = {}
    for name in ("core", "soc", "remote-access"):
        topology = yaml.safe_load((CONFIGS / f"topology-{name}.yml").read_text(encoding="utf-8"))
        for node in topology["spec"]["nodes"]:
            for iface in node["network"]["interfaces"]:
                if iface.get("vlan") in vlans and iface.get("address"):
                    network = ipaddress.IPv4Network(f"{iface['address']}/{iface['mask']}", strict=False)
                    plan[network] = 100 + vlans.index(iface["vlan"])
    plan[ipaddress.IPv4Network(TUNNEL[0])] = 100 + vlans.index(TUNNEL[1])
    return plan


def mirrored(source: Path, path: Path) -> tuple[int, int]:
    """Write ``source`` as the mirror delivers it (DESIGN.md 14): OVS mirrors a frame at
    the tap of the host that receives it, with that host's VLAN tag, and the routers'
    taps are left out. So the two directions of a routed flow carry different tags,
    and a frame to a host that is on no mirrored VLAN (an answer to utility-derms) is
    never captured. Broadcasts are kept on the sender's VLAN. Returns (kept, dropped)."""
    plan = mirror_plan()

    def vlan_of(address: str) -> int | None:
        ip = ipaddress.ip_address(address)
        return next((vlan for network, vlan in plan.items() if ip in network), None)

    kept: list = []
    dropped: int = 0
    for packet in rdpcap(str(source)):
        destination: str = packet[IP].dst
        vlan = vlan_of(packet[IP].src if destination == "255.255.255.255" else destination)
        if vlan is None:
            dropped += 1
            continue
        frame = Ether(src=packet[Ether].src, dst=packet[Ether].dst) / Dot1Q(vlan=vlan) / packet[IP]
        frame.time = packet.time
        kept.append(frame)
    wrpcap(str(path), kept)
    return len(kept), dropped


def without_handshakes(source: Path, path: Path, server_first: bool = False) -> None:
    """Write ``source`` as a sensor sees it that started after its sessions did. With
    ``server_first``, the first packet of each session is an acknowledgment of the server."""
    out: list = []
    seen: set[tuple[str, int, str, int]] = set()
    for packet in rdpcap(str(source)):
        if TCP in packet:
            ip, tcp = packet[IP], packet[TCP]
            if "S" in tcp.flags:
                continue
            session = (ip.src, tcp.sport, ip.dst, tcp.dport)
            if server_first and session not in seen:  # a session's first packet left is the client's
                ack = ethernet() / IP(src=ip.dst, dst=ip.src) / TCP(sport=tcp.dport, dport=tcp.sport, flags="A", seq=tcp.ack, ack=tcp.seq)
                ack.time = packet.time
                out.append(ack)
            seen |= {session, (ip.dst, tcp.dport, ip.src, tcp.sport)}
        out.append(packet)
    wrpcap(str(path), out)


def open_sessions_pcap(path: Path, server_first: bool) -> None:
    """Sessions that were open before the capture began, as the pollers' are when Malcolm
    comes up. ``server_first`` makes the first packet of each an answer. Two carry normal
    traffic: a PLC that writes its RIO every scan, and a command from scada-fuxa. Two carry
    an attack after some polls: coil 804 of plc-utilities, written over scada-fuxa's
    session, and a CROB on BO 2 over utility-derms' session."""
    b: Builder = Builder()
    poll: list[tuple[str, bytes]] = [
        ("request", mbap(1, bytes([2]) + struct.pack(">HH", 0, 8))),
        ("answer", mbap(1, bytes([2, 1, 0]))),
    ]
    scan: list[tuple[str, bytes]] = [
        ("request", mbap(2, bytes([15]) + struct.pack(">HHBB", 0, 8, 1, 0x10))),
        ("answer", mbap(2, bytes([15]) + struct.pack(">HH", 0, 8))),
    ]
    link: list[tuple[str, bytes]] = [
        ("request", dnp3_frame(0xC4, 4, 3, bytes.fromhex("c1c1013c0206"))),
        ("answer", dnp3_frame(0x44, 3, 4, bytes.fromhex("c1c1810000"))),
    ]
    crob: bytes = bytes.fromhex("c1c1050c01170102" + "4101") + struct.pack("<II", 100, 100) + b"\x00"

    def coil(address: int) -> list[tuple[str, bytes]]:
        write: bytes = mbap(3, bytes([5]) + struct.pack(">HH", address, 0xFF00))
        return [("request", write), ("answer", write)]

    skip: int = 1 if server_first else 0
    b.open_session("10.20.11.1", "10.20.11.10", 502, ((poll + scan) * 3)[skip:])
    b.open_session("10.20.30.10", "10.20.10.12", 502, (poll * 3 + coil(20))[skip:])
    b.open_session("10.20.30.10", "10.20.10.14", 502, (poll * 3 + coil(804))[skip:])
    b.open_session("192.0.2.10", "10.20.15.10", 20000, (link * 3 + [("request", dnp3_frame(0xC4, 4, 3, crob))])[skip:])
    wrpcap(str(path), b.packets)


def zeek_pcap(path: Path) -> None:
    b: Builder = Builder()
    read_3: bytes = mbap(3, bytes([3]) + struct.pack(">HH", 0, 4))
    # Normal discovery, which must stay quiet: FUXA's driver, the OPS BBMD, and BAC0 on
    # the EWS send their Who-Is to the limited broadcast address.
    for host in ("10.20.30.10", "10.20.30.13", "10.20.30.12"):
        b.udp(host, "255.255.255.255", WHO_IS)
    b.udp("10.20.30.13", "10.30.10.5", FORWARDED_NPDU)
    b.udp("10.30.10.5", "10.20.30.13", FORWARDED_NPDU)
    b.udp("10.30.10.10", "10.30.10.22", READ_PROPERTY)
    b.udp("10.20.30.12", "10.30.10.22", WRITE_PROPERTY)
    b.udp("10.30.10.10", "10.30.10.22", WRITE_PROPERTY)
    b.udp("10.10.20.11", "10.30.10.5", bytes.fromhex("81020004"))
    b.udp("10.10.20.11", "10.30.10.5", bytes.fromhex("81010004"))
    b.udp("10.20.30.10", "10.30.10.5", bytes.fromhex("810500060000"))
    b.udp("10.20.20.10", "10.30.10.21", FORWARDED_NPDU)
    b.udp("10.20.20.10", "10.30.10.22", WRITE_PROPERTY)
    b.tcp("10.20.11.99", "10.20.11.10", 502, read_3, b"")
    b.tcp("10.20.11.1", "10.20.11.10", 502, read_3, b"")
    # A vendor RDP session from dmz-jump, then the EWS's upload: correlated.
    b.tcp("10.10.20.11", "10.20.30.12", 3389, b"x" * 64)
    b.tcp("10.20.30.12", "10.20.10.12", 8443, b"A" * 90000)
    # gen-ats discrete inputs 10001 to 10003 (running, on the emergency source, utility ok):
    # the emergency bit goes 0, 0, 1, 1, 0. plc-power's coil 10 (load shed) goes 0, 1, 0.
    b.modbus_poll("10.20.16.1", "10.20.16.23", 2, 10001, 3, [b"\x05", b"\x05", b"\x07", b"\x07", b"\x05"])
    b.modbus_poll("10.20.30.10", "10.20.10.15", 1, 0, 16, [b"\x00\x00", b"\x00\x04", b"\x00\x00"])
    # plc-utilities' coil 10 (the CO2 supply shutoff) goes 0, 1, 0; plc-cellar's coil 55
    # (an entry violation on FV-102) goes 0, 1, and its coil 81 (the transfer pump runs
    # without its permissive) 0, 1, 0.
    b.modbus_poll("10.20.30.10", "10.20.10.14", 1, 0, 16, [b"\x00\x00", b"\x00\x04", b"\x00\x00"])
    b.modbus_poll("10.20.30.10", "10.20.10.12", 1, 48, 16, [b"\x00\x00", b"\x80\x00"])
    b.modbus_poll("10.20.30.10", "10.20.10.12", 1, 72, 16, [b"\x00\x00", b"\x00\x02", b"\x00\x00"])
    # Life-safety writes: the CO2 valve from a rogue host on FIELD-UTL, and an entry
    # permit cleared from the EWS (from scada-fuxa it is quiet), and the transfer permissive
    # forced on at rio-cellar.
    b.tcp("10.20.14.99", "10.20.14.10", 502, mbap(4, bytes([5]) + struct.pack(">HH", 4, 0xFF00)), b"")
    b.tcp("10.20.30.12", "10.20.10.12", 502, mbap(7, bytes([15]) + struct.pack(">HHBB", 35, 6, 1, 0x00)), b"")
    b.tcp("10.20.30.10", "10.20.10.12", 502, mbap(7, bytes([15]) + struct.pack(">HHBB", 35, 6, 1, 0x3F)), b"")
    b.tcp("10.20.12.99", "10.20.12.10", 502, mbap(8, bytes([5]) + struct.pack(">HH", 20, 0xFF00)), b"")
    # A DNP3 CROB from utility-derms on rtu-der BO 1 (the boiler feeder's trip).
    crob: bytes = bytes([0x41, 0x01]) + struct.pack("<II", 100, 100) + bytes([0x00])
    b.tcp(
        "192.0.2.10",
        "10.20.15.10",
        20000,
        dnp3_frame(0xC4, 4, 3, bytes([0xC1, 0xC1, 5, 0x0C, 0x01, 0x17, 0x01, 0x01]) + crob),
    )
    wrpcap(str(path), b.packets)


def bacnet_device_first_pcap(path: Path) -> set[tuple[str, str, str]]:
    """Devices that speak before the host that writes to them. BACnet/IP uses UDP 47808 on
    both ends, and a device answers a Who-Is with a unicast I-Am, so Zeek takes the device
    for the originator of the connection. Returns the notices to expect, as (type, source,
    destination): scada-fuxa only reads, and bas-fuxa may write."""
    b: Builder = Builder()
    for host, device in (("10.20.30.10", "10.30.10.21"), ("10.20.30.10", "10.30.10.22"), ("10.20.30.10", "10.30.10.5"), ("10.30.10.10", "10.30.10.22")):
        b.udp(host, "255.255.255.255", WHO_IS)
        b.udp(device, host, I_AM)
    b.udp("10.20.30.10", "10.30.10.21", WRITE_PROPERTY)
    b.udp("10.20.30.10", "10.30.10.22", ROUTED_WRITE)
    b.udp("10.20.30.10", "10.30.10.5", bytes.fromhex("81010004"))
    b.udp("10.30.10.10", "10.30.10.22", WRITE_PROPERTY)
    wrpcap(str(path), b.packets)
    return {
        ("CherryMountain::BACnet_Write_Unexpected", "10.20.30.10", "10.30.10.21"),
        ("CherryMountain::BACnet_Write_Unexpected", "10.20.30.10", "10.30.10.22"),
        ("CherryMountain::BACnet_BBMD_Management", "10.20.30.10", "10.30.10.5"),
    }


def vendor_session_pcap(path: Path, open_minutes: int, upload_minute: int) -> None:
    """A vendor's RDP session from dmz-jump to the EWS, with traffic every minute for
    ``open_minutes``, and a program upload from the EWS ``upload_minute`` after its start."""
    b: Builder = Builder()
    start: float = b.now
    jump, ews, sport = "10.10.20.11", "10.20.30.12", 45000

    def packet(client: bool, flags: str, seq: int, ack: int, data: bytes = b"") -> None:
        ends = IP(src=jump, dst=ews) / TCP(sport=sport, dport=3389) if client else IP(src=ews, dst=jump) / TCP(sport=3389, dport=sport)
        ends[TCP].flags, ends[TCP].seq, ends[TCP].ack = flags, seq, ack
        b.add(ethernet() / ends / Raw(data) if data else ethernet() / ends)

    packet(True, "S", 1000, 0)
    packet(False, "SA", 5000, 1001)
    packet(True, "A", 1001, 5001)
    for minute in range(1, max(open_minutes, upload_minute) + 1):
        b.now = start + 60 * minute
        # The plant's polling, which moves Zeek's clock on when the session is over.
        b.udp("10.20.30.10", "10.30.10.22", READ_PROPERTY)
        if minute <= open_minutes:
            packet(True, "PA", 991 + 10 * minute, 5001, b"x" * 10)
        if minute == open_minutes:
            packet(True, "FA", 1001 + 10 * minute, 5001)
            packet(False, "FA", 5001, 1002 + 10 * minute)
            packet(True, "A", 1002 + 10 * minute, 5002)
        if minute == upload_minute:
            b.tcp(ews, "10.20.10.12", 8443, b"A" * 90000)
    wrpcap(str(path), b.packets)


def health_check(b: Builder) -> None:
    """The reachability probes of the state of health check (scenario-full.yml), as miniccc
    makes them: a TCP connection that it closes without a byte, or one UDP datagram.
    vendor-ws reaches dmz-jump through the tunnel, with its tunnel address."""
    addresses: dict[str, list[ipaddress.IPv4Interface]] = {"vendor-ws": [ipaddress.IPv4Interface("10.99.0.2/32")]}
    for name in ("core", "soc", "remote-access"):
        topology = yaml.safe_load((CONFIGS / f"topology-{name}.yml").read_text(encoding="utf-8"))
        for node in topology["spec"]["nodes"]:
            interfaces = [i for i in node["network"]["interfaces"] if i.get("address")]
            addresses.setdefault(
                node["general"]["hostname"], [ipaddress.IPv4Interface(f"{i['address']}/{i['mask']}") for i in interfaces]
            )
    scenario = yaml.safe_load((CONFIGS / "scenario-full.yml").read_text(encoding="utf-8"))
    soh = next(app for app in scenario["spec"]["apps"] if app["name"] == "soh")
    for probe in soh["metadata"]["testCustomReachability"]:
        target = addresses[probe["dst"].partition("|")[0]][0]
        own = addresses[probe["src"]]
        source = next((a for a in own if a.network == target.network), own[0])
        if probe["proto"] == "tcp":
            b.tcp(str(source.ip), str(target.ip), probe["port"])
        else:
            b.port += 1
            b.udp(str(source.ip), str(target.ip), base64.b64decode(probe["udpPacketBase64"]), dport=probe["port"], sport=b.port)


def after_health_check_pcap(path: Path, minutes: int, vendor: bool) -> None:
    """A health check, and ``minutes`` later an upload to plc-cellar from the EWS: by the
    vendor, over the whole vendor path, or by the brewery's own engineer."""
    b: Builder = Builder()
    health_check(b)
    b.now += 60 * minutes
    if vendor:
        b.tcp("10.99.0.2", "10.10.20.11", 443, b"x" * 200)
        b.tcp("10.10.20.11", "10.20.30.12", 3389, b"x" * 200)
    b.tcp("10.20.30.12", "10.20.10.12", 8443, b"A" * 90000)
    wrpcap(str(path), b.packets)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    out: Path = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    suricata_pcap(out / "suricata-detections.pcap")
    zeek_pcap(out / "zeek-detections.pcap")
    print(f"wrote the pcaps to {out}")

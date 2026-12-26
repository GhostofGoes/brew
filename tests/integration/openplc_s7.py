"""The S7 server of OpenPLC in the tests: the range's patch, its data blocks, and a client.

``images/cm-openplc.yml`` patches OpenPLC's S7 plugin (it has the reason). The published
runtime image has no patch, so ``plc_zips.py`` takes it from there, and
``test_openplc_s7.py`` builds the plugin with it.

:class:`S7Client` names the type of each item, as FUXA's driver and most S7 tools do.
A client that only moves bytes does not see what the patch corrects.
"""

from __future__ import annotations

import re
import socket
import struct
import textwrap
from enum import IntEnum
from pathlib import Path
from typing import Any, NamedTuple

IMAGE_CONFIG: Path = Path(__file__).resolve().parent.parent.parent / "images" / "cm-openplc.yml"
#: The answer for an item that was done; any other code is a refusal.
OK: int = 0xFF


def runtime_commit() -> str:
    """The runtime commit that the image is built from."""
    text = IMAGE_CONFIG.read_text(encoding="utf-8")
    match = re.search(r"^ *OPENPLC_COMMIT=([0-9a-f]{40})$", text, re.MULTILINE)
    assert match is not None
    return match[1]


def patch_script() -> str:
    """The lines of the image config that check the plugin's file and patch it, for ``sh -e``
    in the runtime's directory. The tests run them as the image build does."""
    text = IMAGE_CONFIG.read_text(encoding="utf-8")
    match = re.search(
        r"^ *PLUGIN=[^\n]*\n(?:.*\n)*? *git apply --unidiff-zero <<'EOF'\n(?:.*\n)*? *EOF\n", text, re.MULTILINE
    )
    assert match is not None
    return textwrap.dedent(match[0])


def config(layout: dict[str, Any], port: int) -> dict[str, Any]:
    """``conf/s7comm.json`` for a layout of ``registers.json``, as the cherrymountain app
    writes it (``render.s7comm_config``; ``test_openplc_s7.py`` compares the two)."""
    words = {"QW": layout["holding_registers"]["qw_count"], "IW": layout["input_registers"]["iw_count"]}
    words["MW"] = layout["holding_registers"]["mw_count"]
    bits = {"IX": layout["discrete_inputs"]["ix_bits"], "QX": layout["coils"]["qx_bits"]}
    sizes = {area: count * 2 for area, count in words.items()} | {area: -(-n // 8) for area, n in bits.items()}
    kinds = {"QW": "int_output", "IW": "int_input", "MW": "int_memory", "IX": "bool_input", "QX": "bool_output"}
    return {
        "server": {"enabled": True, "bind_address": "0.0.0.0", "port": port},  # noqa: S104 - in a container
        "data_blocks": [
            {
                "db_number": number,
                "description": area,
                "size_bytes": max(sizes[area], 1),
                "mapping": {"type": kind, "start_buffer": 0},
            }
            for number, (area, kind) in enumerate(kinds.items(), start=1)
        ],
    }


class Kind(IntEnum):
    """The type of an item (the transport size of the S7 protocol)."""

    BIT = 1
    BYTE = 2
    CHAR = 3
    WORD = 4
    INT = 5
    DWORD = 6
    DINT = 7
    REAL = 8

    @property
    def size(self) -> int:
        """Bytes of one element. A bit takes a byte in a message."""
        return {"WORD": 2, "INT": 2, "DWORD": 4, "DINT": 4, "REAL": 4}.get(self.name, 1)


class Item(NamedTuple):
    """``count`` elements of a data block from a byte (and, for a bit, a bit of it)."""

    kind: Kind
    db: int
    byte: int
    count: int = 1
    bit: int = 0


class S7Client:
    """One connection to an S7 server: read and write requests of one or more items."""

    def __init__(self, host: str, port: int = 102, timeout: float = 10.0) -> None:
        self.socket = socket.create_connection((host, port), timeout)
        self.socket.settimeout(timeout)
        # The ISO connection (rack 0, slot 1), then the S7 one with a PDU of 480 bytes.
        self._exchange(bytes.fromhex("11e00000000100c0010ac1020100c2020101"))
        self._job(struct.pack(">BBHHH", 0xF0, 0, 1, 1, 480))

    def close(self) -> None:
        self.socket.close()

    def _receive(self, count: int) -> bytes:
        data = b""
        while len(data) < count:
            part = self.socket.recv(count - len(data))
            if not part:
                raise ConnectionError("the S7 server closed the connection")
            data += part
        return data

    def _exchange(self, cotp: bytes) -> bytes:
        self.socket.sendall(struct.pack(">BBH", 3, 0, len(cotp) + 4) + cotp)
        return self._receive(struct.unpack(">H", self._receive(4)[2:])[0] - 4)

    def _job(self, parameters: bytes, data: bytes = b"") -> bytes:
        """The data of the answer to one job."""
        header = struct.pack(">BBHHHH", 0x32, 1, 0, 1, len(parameters), len(data))
        answer = self._exchange(b"\x02\xf0\x80" + header + parameters + data)[3:]
        length, _, error = struct.unpack(">HHH", answer[6:12])
        if error:
            raise ConnectionError(f"the S7 server refused the request: {error:#06x}")
        return answer[12 + length :]

    @staticmethod
    def _address(item: Item) -> bytes:
        head = struct.pack(">BBBBHHB", 0x12, 10, 0x10, item.kind, item.count, item.db, 0x84)
        return head + (item.byte * 8 + item.bit).to_bytes(3, "big")

    def read(self, *items: Item) -> list[bytes | int]:
        """The bytes of each item, or the code of its refusal."""
        data = self._job(bytes([4, len(items)]) + b"".join(map(self._address, items)))
        values: list[bytes | int] = []
        for _ in items:
            code, unit, length = struct.unpack(">BBH", data[:4])
            if code != OK:
                values.append(code)
                data = data[4:]
                continue
            count = length // 8 if unit in (4, 5) else length
            values.append(data[4 : 4 + count])
            data = data[4 + count + count % 2 :]
        return values

    def write(self, *items: tuple[Item, bytes]) -> list[int]:
        """The code of each item: ``OK``, or its refusal."""
        data = b""
        for item, value in items:
            unit = {Kind.BIT: 3, Kind.CHAR: 9, Kind.REAL: 7}.get(item.kind, 4)
            data += bytes(len(data) % 2)
            data += struct.pack(">BBH", 0, unit, len(value) if unit != 4 else len(value) * 8) + value
        return list(self._job(bytes([5, len(items)]) + b"".join(self._address(i) for i, _ in items), data))

    def bytes_of(self, db: int, byte: int, count: int) -> bytes:
        """A part of a data block, read as bytes."""
        (value,) = self.read(Item(Kind.BYTE, db, byte, count))
        assert isinstance(value, bytes), f"DB{db}.DBB{byte} is refused: {value}"
        return value

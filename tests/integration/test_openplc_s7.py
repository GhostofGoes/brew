"""OpenPLC's S7 server, as ``images/cm-openplc.yml`` builds it, does what it answers OK to.

The plugin comes from the runtime commit that the image pins, with the image's patch, and
runs behind ``s7_plugin_stub.cpp`` in place of the runtime. A client speaks S7 to it over
TCP. Without the patch, a WORD that FUXA writes is answered OK and is not stored.

The source (3 MB) is fetched once into the cache that ``plc/common/build_zip.sh`` uses.
``plc_zips.py`` checks the same in the real runtime, with the program of plc-packaging.
"""

from __future__ import annotations

import ctypes
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE: Path = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "apps")]

from cherrymountain_apps.cherrymountain import render  # noqa: E402

import openplc_s7  # noqa: E402
from openplc_s7 import OK, Item, Kind, S7Client  # noqa: E402

TOPOLOGY: Path = HERE.parents[1] / "topology"
RUNTIME_URL: str = "https://github.com/Autonomy-Logic/openplc-runtime.git"
#: The blocks of the test: the images of the range's PLC, and the wider ones that the
#: plugin can serve. (type, journal number, bytes of an element, elements)
BLOCKS: dict[int, tuple[str, int, int, int]] = {
    1: ("int_output", 6, 2, 60),
    2: ("int_input", 5, 2, 60),
    3: ("int_memory", 7, 2, 9),
    4: ("bool_input", 0, 1, 30),
    5: ("bool_output", 1, 1, 30),
    6: ("dint_memory", 10, 4, 12),
    7: ("lint_memory", 13, 8, 6),
}


#: What git gives a hook in a commit of a linked worktree. With them, a command would
#: change this repository in place of the one in its directory.
GIT_REPOSITORY = {"GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX"}


def git(*args: str, cwd: Path) -> None:
    env = {name: value for name, value in os.environ.items() if name not in GIT_REPOSITORY}
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True, timeout=300)  # noqa: S603, S607


def runtime_source() -> Path:
    """The pinned commit of the runtime (only ``core/src``), from the cache or from GitHub."""
    commit = openplc_s7.runtime_commit()
    cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "cherrymountain"
    source = cache / f"openplc-runtime-{commit[:12]}"
    if not source.is_dir():
        fetched = cache / f"{source.name}.{os.getpid()}"
        fetched.mkdir(parents=True)
        try:
            git("init", "-q", cwd=fetched)
            git("sparse-checkout", "set", "core/src", cwd=fetched)
            git("remote", "add", "origin", RUNTIME_URL, cwd=fetched)
            git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit, cwd=fetched)
            git("checkout", "-q", "FETCH_HEAD", cwd=fetched)
        except subprocess.CalledProcessError as error:
            shutil.rmtree(fetched)
            pytest.skip(f"cannot fetch the OpenPLC runtime: {error.stderr[-300:]}")
        fetched.rename(source)
    return source


class Server:
    """The plugin in this process, and a client of it."""

    def __init__(self, work: Path) -> None:
        shutil.copytree(runtime_source() / "core", work / "core")
        subprocess.run(["sh", "-ec", openplc_s7.patch_script()], cwd=work, check=True, timeout=60)  # noqa: S603, S607
        native = work / "core/src/drivers/plugins/native"
        s7 = native / "s7comm"
        sources = [*s7.glob("snap7/*/*.cpp"), *s7.glob("*.cpp"), *s7.glob("*.c"), *native.glob("*.c")]
        includes = [s7, *s7.glob("snap7/*/"), native, native / "cjson", native.parent.parent, work / "core/src/lib"]
        subprocess.run(  # noqa: S603
            ["gcc", "-shared", "-fPIC", "-w", "-std=gnu++11", "-DOS_UNIX", *(f"-I{path}" for path in includes),  # noqa: S607
             *map(str, sources), str(native / "cjson/cJSON.c"), str(HERE / "s7_plugin_stub.cpp"),
             "-lstdc++", "-lpthread", "-lrt", "-o", str(work / "s7.so")],
            check=True, timeout=600,
        )  # fmt: skip
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        conf = {
            "server": {"enabled": True, "bind_address": "127.0.0.1", "port": port},
            "data_blocks": [
                {"db_number": db, "size_bytes": size * count, "mapping": {"type": kind, "start_buffer": 0}}
                for db, (kind, _, size, count) in BLOCKS.items()
            ],
        }
        (work / "s7comm.json").write_text(json.dumps(conf), encoding="utf-8")
        self.lib = ctypes.CDLL(str(work / "s7.so"))
        self.lib.stub_get.restype = ctypes.c_ulonglong
        self.lib.stub_set.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulonglong]
        assert self.lib.stub_start(str(work / "s7comm.json").encode()) == 0
        self.client = S7Client("127.0.0.1", port)

    def image(self, db: int) -> bytes:
        """The variables behind a block, as the bytes that a client should see."""
        _, table, size, count = BLOCKS[db]
        if size == 1:
            return bytes(sum(self.lib.stub_get(table, i, bit) << bit for bit in range(8)) for i in range(count))
        return b"".join(self.lib.stub_get(table, i, 0).to_bytes(size, "big") for i in range(count))

    def fill(self, db: int, data: bytes) -> None:
        """Give the variables behind a block the values of these bytes."""
        _, table, size, count = BLOCKS[db]
        for i in range(count):
            value = int.from_bytes(data[i * size : (i + 1) * size], "big")
            for bit in range(8 if size == 1 else 1):
                self.lib.stub_set(table, i, bit, value >> bit & 1 if size == 1 else value)


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    missing = [tool for tool in ("gcc", "g++", "git") if shutil.which(tool) is None]
    if missing:
        pytest.skip(f"{' and '.join(missing)} not on PATH")
    running = Server(tmp_path_factory.mktemp("s7"))
    yield running
    running.client.close()
    running.lib.stub_stop()


def packaging_tags(variant: str) -> list[tuple[str, str, bool]]:
    """(name, S7 address, whether an operator may write it) of each S7 tag that FUXA has."""
    project = json.loads((TOPOLOGY / "fuxa" / variant / "scada-fuxa-project.json").read_text(encoding="utf-8"))
    tags = json.loads(
        (TOPOLOGY / "plant/generated" / variant / "fuxa/scada-fuxa-tags.json").read_text(encoding="utf-8")
    )
    access = {tag["name"]: tag["access"] for device in tags["devices"] for tag in device["tags"]}
    return [
        (tag["name"], tag["address"], access[tag["name"]] == "read-write")
        for device in project["devices"].values()
        if device["type"] == "SiemensS7"
        for tag in device["tags"].values()
    ]


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_what_fuxa_writes_arrives(server: Server, variant: str) -> None:
    """FUXA's driver writes a word as one WORD and a bit as one BIT, and reads bytes."""
    writable = [(name, address) for name, address, write in packaging_tags(variant) if write]
    assert {"PKG.LINE.PACKML.CMD", "PKG.LINE.PACKML.SPEED_SP"} <= {name for name, _ in writable}
    for value, (name, address) in enumerate(writable, start=0x0205):
        match = re.fullmatch(r"DB(\d+)\.DB([WX])(\d+)(?:\.(\d))?", address)
        assert match is not None, address
        db, byte, bit = int(match[1]), int(match[3]), int(match[4] or 0)
        before = bytearray(server.image(db))
        if match[2] == "W":
            assert server.client.write((Item(Kind.WORD, db, byte), value.to_bytes(2, "big"))) == [OK]
            before[byte : byte + 2] = value.to_bytes(2, "big")
        else:
            assert server.client.write((Item(Kind.BIT, db, byte, bit=bit), b"\1")) == [OK]
            before[byte] |= 1 << bit
        assert server.image(db) == before, name
        assert server.client.bytes_of(db, 0, len(before)) == before, name


def test_a_bit_leaves_its_neighbors_alone(server: Server) -> None:
    """Each is a variable of its own, which the program can change at the same time."""
    server.fill(5, bytes([0b10100101] * 30))
    writes = server.lib.stub_writes()
    assert server.client.write((Item(Kind.BIT, 5, 20, bit=3), b"\1")) == [OK]
    assert server.image(5)[20] == 0b10101101
    assert server.lib.stub_writes() == writes + 1


def test_a_request_past_the_end_of_a_block_is_refused(server: Server) -> None:
    """Whole: the words of it that are in the block are not written either."""
    before = server.image(3)
    size = len(before)
    past = [
        Item(Kind.WORD, 3, size - 2, count=2),
        Item(Kind.WORD, 3, size - 1),
        Item(Kind.DWORD, 3, size - 2),
        Item(Kind.BYTE, 3, size),
        Item(Kind.BIT, 3, size),
        Item(Kind.WORD, 9, 0),
    ]
    for item in past:
        assert server.client.write((item, b"\1" * item.count * item.kind.size)) != [OK], item
        assert isinstance(server.client.read(item)[0], int), item
    assert server.image(3) == before


def test_any_type_at_any_address_is_bytes_of_the_block(server: Server) -> None:
    """The blocks behave as the memory of an S7 PLC: random requests against a model."""
    rng = random.Random(7)  # noqa: S311 - a test, not a secret
    for db, (_, _, size, count) in BLOCKS.items():
        model = bytearray(rng.randbytes(size * count))
        server.fill(db, bytes(model))
        for _ in range(150):
            items: list[Item] = []
            number = rng.randint(1, 4)
            read = rng.random() < 0.5
            # Snap7's server takes the length of a CHAR or a REAL for bits, and so does not
            # find the item of a write request that follows one.
            kinds = [kind for kind in Kind if read or number == 1 or kind not in (Kind.CHAR, Kind.REAL)]
            for _ in range(number):
                kind = rng.choice(kinds)
                length = 1 if kind is Kind.BIT else rng.randint(1, min(5, len(model) // kind.size))
                byte = rng.randrange(len(model) - length * kind.size + 1)
                items.append(Item(kind, db, byte, length, rng.randrange(8) if kind is Kind.BIT else 0))
            if read:
                want: list[bytes] = [
                    bytes([model[i.byte] >> i.bit & 1])
                    if i.kind is Kind.BIT
                    else bytes(model[i.byte : i.byte + i.count * i.kind.size])
                    for i in items
                ]
                assert server.client.read(*items) == want, items
                continue
            data: list[tuple[Item, bytes]] = []
            for item in items:
                value = rng.randbytes(item.count * item.kind.size)
                if item.kind is Kind.BIT:
                    value = bytes([value[0] & 1])
                    model[item.byte] = model[item.byte] & ~(1 << item.bit) | value[0] << item.bit
                else:
                    model[item.byte : item.byte + len(value)] = value
                data.append((item, value))
            assert server.client.write(*data) == [OK] * len(data), items
            assert server.image(db) == model, items


def test_the_patch_takes_only_the_file_it_was_made_for(server: Server, tmp_path: Path) -> None:
    """It has no context lines, so git also puts it into a file that has moved, at the wrong
    lines. With two more lines here, the plugin still built, and answered each read with 0."""
    path = "core/src/drivers/plugins/native/s7comm/s7comm_plugin.cpp"
    moved = tmp_path / path
    moved.parent.mkdir(parents=True)
    start, read, rest = (runtime_source() / path).read_text(encoding="utf-8").partition("    if (Operation == OperationRead) {\n")
    moved.write_text(start + read + "    // one\n    // two\n" + rest, encoding="utf-8")
    before = moved.read_bytes()
    build = subprocess.run(["sh", "-ec", openplc_s7.patch_script()], cwd=tmp_path, timeout=60)  # noqa: S603, S607
    assert build.returncode != 0
    assert moved.read_bytes() == before


def test_the_docker_test_has_the_data_blocks_of_the_app() -> None:
    """``plc_zips.py`` runs without the app's packages, so it has a copy of the layout."""
    registers = json.loads((TOPOLOGY / "plant/generated/full/registers.json").read_text(encoding="utf-8"))
    layout = registers["slave_layouts"]["plc-packaging"]
    assert openplc_s7.config(layout, 102) == render.s7comm_config(layout, 102)

#!/usr/bin/env python3
"""Every full PLC program ZIP in an OpenPLC v4.3.2 runtime, in Docker (no KVM).

Each ``topology/phenix-injects/openplc/full/<plc>.zip`` is uploaded, compiled, and
started in a container of its own with ``openplc_provision.sh`` (beside this
script). The runtime must report ``STATUS:RUNNING``, and the container's peak
memory, which the compile sets, must stay under ``--max-mb``.

plc-power's ``modbus_master`` is pointed at a small Modbus server in its container
(this file, ``--rio``), one port per field device, to check three things a PLC
program cannot check offline:

- ``stop-plc`` writes 0 to every output on the field devices, and that opens no
  breaker (DESIGN.md 9.6);
- the month's peak demand and the operator's battery hold (``VAR RETAIN``) are
  still there after a stop and a start;
- after ``docker restart`` the program starts by itself, with both.

plc-utilities is made to stand still for three seconds, as a VM without its CPU:

- the runtime's watchdog stops the program, and nothing in the runtime starts it again;
- ``cm-openplc-watch`` (``topology/phenix-injects/openplc``) does, but it leaves a
  program alone that ``stop-plc`` stopped (DESIGN.md 12.1).

plc-packaging gets the data blocks that the cherrymountain app gives it, and the operator's
command, mode, and speed over S7 in the form that FUXA writes them. The published runtime
answers OK to those writes and drops them, so the container first builds the S7 plugin
again with the patch of ``images/cm-openplc.yml``.

Needs Docker, curl, and Python 3.12. The compiles take a few minutes in all:

    python3 tests/integration/plc_zips.py [plc ...] [--max-mb 512]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import openplc_s7
from openplc_s7 import OK, Item, Kind, S7Client

HERE: Path = Path(__file__).resolve().parent
TOPOLOGY: Path = HERE.parent.parent / "topology"
ZIPS: Path = TOPOLOGY / "phenix-injects" / "openplc" / "full"
WATCH: Path = ZIPS.parent / "cm-openplc-watch.sh"
REGISTERS: Path = TOPOLOGY / "plant" / "generated" / "full" / "registers.csv"
LAYOUTS: Path = REGISTERS.with_suffix(".json")
IMAGE: str = os.environ.get("CM_OPENPLC_IMAGE", "ghcr.io/autonomy-logic/openplc-runtime:v4.3.2")
PLCS: list[str] = ["plc-brewhouse", "plc-cellar", "plc-packaging", "plc-power", "plc-utilities"]
RIO_PORT: int = 1502
RIO_STATE: str = "/tmp/cm-rio.json"  # noqa: S108 - inside the container
RIO_DEMAND: str = "/tmp/cm-demand"  # noqa: S108 - the meter's demand register
PEAK_KW: int = 123
#: What the field devices read beside the demand: 52-M and its feeders closed, a healthy
#: utility, and the ATS controller's month.
RIO_INPUTS: dict[str, dict[str, int]] = {
    "relay-main": {"10001": 1, "10003": 1, "10004": 1, "10005": 1},
    "gen-ats": {"10003": 1, "30006": 7},
}


# -- the field devices, inside the container ------------------------------------------


def serve_rio(names: list[str]) -> None:
    """One Modbus TCP server per device; every write is saved to ``RIO_STATE``."""
    written: dict[str, dict[str, int]] = {name: {} for name in names}
    lock = threading.Lock()

    def server(name: str, port: int) -> socketserver.ThreadingTCPServer:
        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                while len(head := self.rfile.read(7)) == 7:
                    tid, _, length, unit = struct.unpack(">HHHB", head)
                    pdu = self.rfile.read(length - 1)
                    fc, start, count = struct.unpack(">BHH", pdu[:5])
                    demand = {"30006": int(Path(RIO_DEMAND).read_text(encoding="utf-8"))}
                    have = demand | RIO_INPUTS.get(name, {}) | written[name]
                    now = [have.get(str(start + i), 0) for i in range(count)]
                    if fc in (1, 2):
                        bits = sum(bool(v) << i for i, v in enumerate(now))
                        data = bits.to_bytes((count + 7) // 8, "little")
                        reply = bytes([fc, len(data)]) + data
                    elif fc in (3, 4):
                        reply = bytes([fc, 2 * count]) + struct.pack(f">{count}H", *now)
                    else:
                        raw = int.from_bytes(pdu[6:], "little")
                        words = [raw >> i & 1 for i in range(count)] if fc == 15 else struct.unpack(f">{count}H", pdu[6:])
                        written[name] |= {str(start + i): v for i, v in enumerate(words)}
                        with lock:
                            Path(f"{RIO_STATE}.new").write_text(json.dumps(written), encoding="utf-8")
                            Path(f"{RIO_STATE}.new").replace(RIO_STATE)
                        reply = pdu[:5]
                    self.wfile.write(struct.pack(">HHHB", tid, 0, len(reply) + 1, unit) + reply)

        return socketserver.ThreadingTCPServer(("127.0.0.1", port), Handler)

    for i, name in enumerate(names):
        threading.Thread(target=server(name, RIO_PORT + i).serve_forever).start()


# -- the checks, on the host ------------------------------------------------------------


def run(*cmd: str, timeout: float = 900, **env: str) -> str:
    """A command's output; its failure ends the test."""
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=os.environ | env, check=False)  # noqa: S603
    if done.returncode:
        sys.exit(f"FAIL: {' '.join(cmd)}\n{done.stdout[-3000:]}{done.stderr[-2000:]}")
    return done.stdout


def check(ok: bool, what: str) -> None:
    print(f"  {'ok' if ok else 'FAIL'}: {what}", flush=True)
    if not ok:
        sys.exit(1)


def local_rio(src: Path, out: Path) -> list[str]:
    """A copy of the ZIP whose field devices are the servers of ``serve_rio``."""
    names: list[str] = []
    with zipfile.ZipFile(src) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename == "conf/modbus_master.json":
                devices = json.loads(data)
                for i, dev in enumerate(devices):
                    dev["config"] |= {"host": "127.0.0.1", "port": RIO_PORT + i}
                    names.append(dev["name"])
                data = json.dumps(devices).encode()
            new.writestr(item, data)
    return names


def with_data_blocks(src: Path, out: Path) -> None:
    """A copy of the ZIP with the S7 server of plc-packaging. The app adds it on a range."""
    layout = json.loads(LAYOUTS.read_text(encoding="utf-8"))["slave_layouts"]["plc-packaging"]
    shutil.copyfile(src, out)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as program:
        program.writestr("conf/s7comm.json", json.dumps(openplc_s7.config(layout, 102)))


class Plc:
    """One container and its web API."""

    def __init__(self, plc: str) -> None:
        self.box = f"cm-zip-{plc}"
        run("docker", "rm", "-f", self.box)
        mounts = ("-v", f"{HERE}:/cm:ro", "-v", f"{WATCH}:/cm-openplc-watch:ro")
        run("docker", "run", "-d", "--name", self.box, "--cap-add", "sys_nice", *mounts, IMAGE)

    @property
    def ip(self) -> str:
        return run("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", self.box).strip()

    def shell(self, script: str) -> str:
        return run("docker", "exec", self.box, "sh", "-c", script)

    def api(self, path: str, *args: str) -> str:
        retry = ("--retry", "60", "--retry-delay", "2", "--retry-all-errors", "-m", "20")
        return run("curl", "-ksS", *retry, *args, f"https://{self.ip}:8443/api/{path}")

    def token(self) -> str:
        login = self.api("login", "-H", "Content-Type: application/json", "-d", '{"username":"admin","password":"cm-spike-pass"}')
        return f"Authorization: Bearer {json.loads(login)['access_token']}"

    def patch_s7(self, work: Path) -> None:
        """Build the S7 plugin with the image's patch, as the runtime's install.sh does."""
        (work / "s7.patch").write_text(openplc_s7.patch(), encoding="utf-8")
        run("docker", "cp", str(work / "s7.patch"), f"{self.box}:/tmp/s7.patch")
        plugin = "core/src/drivers/plugins/native/s7comm"
        self.shell(
            "set -e; cd /workdir; git apply --unidiff-zero /tmp/s7.patch; "
            f"cmake -DOPENPLC_ROOT=/workdir -S {plugin} -B /tmp/s7; cmake --build /tmp/s7 -j 2; "
            "install -m 755 /tmp/s7/plugins/libs7comm_plugin.so build/plugins/"
        )

    def load(self, program: Path) -> None:
        self.api("version")
        run("bash", str(HERE / "openplc_provision.sh"), PLC=self.ip, ZIP=str(program))

    def status(self) -> str:
        return json.loads(self.api("status", "-H", self.token()))["status"].strip().removeprefix("STATUS:")

    def running(self) -> bool:
        return self.status() == "RUNNING"

    def becomes(self, status: str, seconds: float) -> bool:
        """Whether the runtime says ``status`` within ``seconds``."""
        deadline = time.monotonic() + seconds
        while (now := self.status()) != status and time.monotonic() < deadline:
            time.sleep(2)
        return now == status

    def rio(self, names: list[str], demand: int) -> None:
        self.shell(f"echo {demand} > {RIO_DEMAND}")
        run("docker", "exec", "-d", self.box, "python3", "/cm/plc_zips.py", "--rio", ",".join(names))

    def written(self) -> dict[str, dict[str, int]]:
        return json.loads(self.shell(f"cat {RIO_STATE}"))

    def peak_mib(self) -> float:
        """The container's peak memory (cgroup v2, else v1)."""
        files = "/sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory/memory.max_usage_in_bytes"
        return int(self.shell(f"cat {files} 2>/dev/null || true").split()[0]) / 2**20

    def modbus(self, fc: int, address: int, value: int) -> bytes:
        """One request to the PLC's own Modbus server; the data of the reply."""
        code = (
            "import socket,struct;s=socket.create_connection(('127.0.0.1',502),5);"
            f"s.sendall(struct.pack('>HHHBBHH',1,0,6,1,{fc},{address},{value}));print(s.recv(64)[9:].hex())"
        )
        return bytes.fromhex(self.shell(f'python3 -c "{code}"').strip())

    def peak_kw(self) -> int:
        return int.from_bytes(self.modbus(3, slave_address("PWR.DMD.JY02.PV"), 1), "big")

    def battery_held_off(self) -> bool:
        """The operator's hold is set, and the site's enable at the inverter is 0."""
        hold = self.modbus(1, slave_address("PWR.DMD.XS06.BESSOFF"), 1)[0] & 1
        return bool(hold) and self.written()["bess-pcs"]["2"] == 0


def slave_address(tag: str) -> int:
    """A tag's address on its PLC's own Modbus server."""
    with REGISTERS.open(encoding="utf-8", newline="") as f:
        return next(int(row["slave_pdu_address"]) for row in csv.DictReader(f) if row["tag"] == tag)


def s7_word(tag: str) -> Item:
    """A tag's word in the data blocks of plc-packaging, where FUXA finds it."""
    with REGISTERS.open(encoding="utf-8", newline="") as f:
        iec = next(row["plc_iec"] for row in csv.DictReader(f) if row["tag"] == tag)
    return Item(Kind.WORD, {"QW": 1, "IW": 2, "MW": 3}[iec[1:3]], 2 * int(iec[3:]))


def packaging_checks(plc: Plc) -> None:
    """What the operator writes from FUXA arrives in the program and at the machines."""
    client = S7Client(plc.ip)

    def value(tag: str) -> int:
        item = s7_word(tag)
        return int.from_bytes(client.bytes_of(item.db, item.byte, 2), "big")

    def given(tag: str, raw: int) -> bool:
        """The write is answered OK, and the filler has the value within 6 s."""
        code = client.write((s7_word(f"PKG.LINE.PACKML.{tag}"), raw.to_bytes(2, "big")))
        deadline = time.monotonic() + 6
        while value(f"PKG.FILLER.PACKML.{tag}") != raw and time.monotonic() < deadline:
            time.sleep(0.1)
        return code == [OK] and value(f"PKG.FILLER.PACKML.{tag}") == raw

    check(given("SPEED_SP", 250) and value("PKG.LINE.PACKML.SPEED_SP") == 250, "the speed is stored and reaches the filler")
    check(given("MODE_CMD", 2) and value("PKG.LINE.PACKML.MODE_CMD") == 2, "and so does the mode")
    check(all(given("CMD", command) for command in (1, 2, 3)), "Reset, Start, and Stop reach it, one after the other")
    client.write((s7_word("PKG.LINE.PACKML.SPEED_SP"), (900).to_bytes(2, "big")))
    time.sleep(1)
    check(value("PKG.LINE.PACKML.SPEED_SP") == 600, "the program holds a speed that is too high at 60 bottles/min")
    past = s7_word("PKG.LINE.KQ01.OEE")._replace(count=2)
    check(client.write((past, bytes(4))) != [OK], "a write past the end of the block is refused")
    client.close()


def power_checks(plc: Plc, names: list[str]) -> None:
    """The stop, the retained values, and the start after a reboot of the container."""
    time.sleep(10)
    on = plc.written()
    check(on["pv-inverter"]["40001"] == 1000 and on["bess-pcs"]["2"] == 1, "plc-power writes its outputs")
    check([on["relay-main"][str(i)] for i in (1, 2, 3, 4)] == [0, 0, 0, 0], "it trips no breaker on a healthy service")
    check(plc.peak_kw() == PEAK_KW, f"the month's peak is {PEAK_KW} kW")
    plc.modbus(5, slave_address("PWR.DMD.XS06.BESSOFF"), 0xFF00)
    time.sleep(3)
    check(plc.battery_held_off(), "the operator's Off takes the battery off line")
    plc.api("stop-plc", "-H", plc.token())
    time.sleep(3)
    check(not any(v for dev in plc.written().values() for v in dev.values()), "stop-plc writes 0 to every output")
    plc.shell(f"echo 0 > {RIO_DEMAND}")
    plc.api("start-plc", "-H", plc.token())
    time.sleep(8)
    check(plc.running() and plc.peak_kw() == PEAK_KW, "the peak is kept over a stop and a start")
    check(plc.battery_held_off(), "and so is the battery hold, though the stop wrote 0 to its bit")
    time.sleep(3)
    run("docker", "restart", plc.box)
    plc.rio(names, demand=0)
    plc.api("version")
    time.sleep(15)
    check(plc.running(), "the program starts by itself after a restart of the container")
    check(plc.peak_kw() == PEAK_KW and plc.battery_held_off(), "with the peak and the battery hold it had")


def watch_checks(plc: Plc) -> None:
    """A PLC that stood still, with and without the watch, and a stop by hand."""
    run("docker", "update", "--cpuset-cpus", "0", plc.box)  # a PLC's VM has one CPU
    run("docker", "pause", plc.box)
    time.sleep(3)
    run("docker", "unpause", plc.box)
    check(plc.becomes("ERROR", 60), "the watchdog stops the program of a PLC that stood still for 3 s")
    time.sleep(45)
    check(plc.status() == "ERROR", "nothing in the runtime starts it again")
    run("docker", "exec", "-d", "-e", "OPENPLC_PASSWORD=cm-spike-pass", plc.box, "bash", "/cm-openplc-watch")
    check(plc.becomes("RUNNING", 90), "cm-openplc-watch does")
    plc.api("stop-plc", "-H", plc.token())
    time.sleep(45)
    check(plc.status() == "STOPPED", "a program that stop-plc stopped stays stopped")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plcs", nargs="*", default=PLCS)
    ap.add_argument("--max-mb", type=int, default=512, help="the most memory a container may use")
    ap.add_argument("--rio", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.rio:
        serve_rio(args.rio.split(","))
        return
    for name in args.plcs or PLCS:
        print(name, flush=True)
        program = ZIPS / f"{name}.zip"
        plc = Plc(name)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                names: list[str] = []
                if name == "plc-power":
                    names = local_rio(program, Path(tmp) / "plc-power.zip")
                    program = Path(tmp) / "plc-power.zip"
                    plc.rio(names, demand=PEAK_KW * 10 + 4)
                if name == "plc-packaging":
                    plc.patch_s7(Path(tmp))
                    program = Path(tmp) / "plc-packaging.zip"
                    with_data_blocks(ZIPS / program.name, program)
                started = time.monotonic()
                plc.load(program)
                peak = plc.peak_mib()
                check(peak < args.max_mb, f"RUNNING after {time.monotonic() - started:.0f} s, peak memory {peak:.0f} MiB")
                if name == "plc-packaging":
                    packaging_checks(plc)
                if name == "plc-power":
                    power_checks(plc, names)
                if name == "plc-utilities":
                    watch_checks(plc)
        finally:
            run("docker", "rm", "-f", plc.box)
    print("PASS")


if __name__ == "__main__":
    main()

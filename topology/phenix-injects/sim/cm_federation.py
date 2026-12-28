#!/usr/bin/env python3
"""Forms the HELICS federation again when a member of it was lost (DESIGN.md 15.9).

HELICS 3.6.1 lets nobody join a federation that runs, and a member that was killed
stops the values of all the others within minutes. So one lost module needs a new
federation: every member leaves, a new broker starts, and every member joins it. Two
parts of this file do that together:

* ``serve`` is the coordinator, a service on sim-ctl next to the broker. It knows the
  members, sees one that is lost, ends the federation, starts the next broker for as
  many members as there are, and tells each one when to join.
* ``member`` runs on every host with a federate, one for each: it starts the federate
  (a ``cherrymountain_sim`` federate, ot-sim's I/O module, or a ferrofire device) when
  the coordinator says so, and ends it when the federation is over. The unit and ot-sim's
  CPU module start it in place of the federate.

``status`` and ``restart`` are for the white cell, on sim-ctl.

**Protocol.** One TCP connection for each member, to port 23406 of sim-ctl, which the
MGMT policy already opens for the broker (HELICS uses 23404 and 23405). Both sides send
a JSON object on a line, and one at least every 5 s. A member sends its state:
``name``, ``running`` (the number of the federation its federate is in, or null),
``told`` (the last one it was told to join), and after a loss ``lost``. The coordinator
answers ``{"start": 3, "fresh": 0, "reason": "..."}`` or ``{"stop": 2}``. ``fresh`` is the
last federation that began with a new plant: a state from before it does not count.

**When it restarts.** A member whose federate ended comes back at once and asks to
join: that is the trigger. One whose connection is gone (its VM is off or restarts) gets
2 minutes to come back, and then the federation starts without it. One that was stopped
(``systemctl stop``) took its leave: the others run on, and nothing restarts until it is
started again. A network cut or a paused VM that ends in time costs nothing.

**Limits.** The second automatic restart within an hour waits until 1 minute after the
first, the third 5 minutes, the fourth 15 minutes. After four it stops, until somebody
runs ``restart``. Every restart is in the journal and in ``status``, and each federate
writes it to the ground truth.

The coordinator is not needed while the federation runs: when it ends, the members run
on, and it finds them and the broker again when systemd has started it.

Standard library only: it runs on the images' own Python.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import ctypes
import json
import logging
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

LOG: logging.Logger = logging.getLogger("cm-federation")
PORT: int = 23406
BROKER_PORT: int = 23404
#: Each side sends a line at least this often, and gives the connection up when it has
#: heard nothing for SILENT_S.
BEAT_S: float = 5.0
SILENT_S: float = 20.0
#: How long a member may be without a connection before the federation goes on without
#: it: enough for its VM to start again.
GRACE_S: float = 120.0
#: The pause between an automatic restart and the next, by how many there were within
#: WINDOW_S. After the last one of the list it takes a person.
PAUSES_S: tuple[float, ...] = (0.0, 60.0, 300.0, 900.0)
WINDOW_S: float = 3600.0
#: How long the federates may need to join once all of them were told to.
FORM_S: float = 30.0
#: A member kills a federate that has not ended by itself after END_S; the coordinator
#: waits a little longer for all of them.
END_S: float = 20.0
STOP_S: float = 30.0
#: Before a federate that found no broker is started again.
RETRY_S: float = 5.0
#: The exit status of a federate that may just try again: it had not joined yet.
EXIT_RETRY: int = 1
MAX_LINE: int = 4096
NAME: re.Pattern[str] = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def encode(doc: dict[str, Any]) -> bytes:
    """One line of the protocol."""
    return json.dumps(doc).encode() + b"\n"


def decode(line: bytes) -> dict[str, Any]:
    """The object of a line; raises ValueError for anything else."""
    doc: Any = json.loads(line)
    if not isinstance(doc, dict):
        raise ValueError("not an object")
    return doc


# ---------------------------------------------------------------- broker


def listener(port: int) -> int | None:
    """The process that listens on a TCP port of this host."""
    inodes: set[str] = set()
    for table in ("tcp", "tcp6"):
        with contextlib.suppress(OSError):
            for line in Path("/proc/self/net", table).read_text().splitlines()[1:]:
                field = line.split()
                if field[3] == "0A" and int(field[1].rpartition(":")[2], 16) == port:
                    inodes.add(f"socket:[{field[9]}]")
    if not inodes:
        return None
    for proc in Path("/proc").iterdir():
        if proc.name.isdigit():
            with contextlib.suppress(OSError):
                if any(os.readlink(fd) in inodes for fd in (proc / "fd").iterdir()):
                    return int(proc.name)
    return None


FEDERATES: re.Pattern[str] = re.compile(r"(-f|--federates=)(\d+)")


def broker_count(argv: list[str]) -> int:
    """How many federates a broker waits for (``-f16``, as the helics app writes it)."""
    for arg in argv:
        if found := FEDERATES.fullmatch(arg):
            return int(found[2])
    raise ValueError(f"no -f<count> in {argv}")


def with_count(argv: list[str], count: int) -> list[str]:
    """The same command for another number of federates."""
    return [
        FEDERATES.sub(rf"\g<1>{count}", a) if FEDERATES.fullmatch(a) else a
        for a in argv
    ]


class Broker:
    """The root broker. A startup script starts the first one (the helics app's, or at a
    site of the fleet the cherrymountain app's 55-cm-helics-broker.sh); this
    starts every later one with the same command."""

    def __init__(self, port: int) -> None:
        self.port = port
        self.pid: int | None = None
        self.argv: list[str] = []
        self.child: subprocess.Popen[bytes] | None = None

    def find(self) -> bool:
        """Take over the broker that listens on the port."""
        pid = listener(self.port)
        if pid is None:
            return False
        argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[:-1]
        self.argv = [os.fsdecode(a) for a in argv]
        broker_count(self.argv)  # raises for a process that is not a broker
        self.pid = pid
        return True

    def alive(self) -> bool:
        """Whether the process still runs (one that ended and waits for its parent
        does not)."""
        if self.child is not None:
            self.child.poll()
        try:
            stat = Path(f"/proc/{self.pid}/stat").read_text()
        except OSError:
            return False
        return stat.rpartition(")")[2].split()[0] != "Z"

    def identity(self) -> str:
        """Which process it is, also when a later one has the same number."""
        try:
            stat = Path(f"/proc/{self.pid}/stat").read_text()
        except OSError:
            return ""
        return f"{self.pid} started at {stat.rpartition(')')[2].split()[19]}"

    async def replace(self, count: int) -> None:
        """Kill the broker and start the next. It is killed: one that waits for a lost
        member answers nothing, and no member is left that a goodbye would help."""
        for _ in range(100):
            pid = listener(self.port)
            if pid is None:
                break
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            await asyncio.sleep(0.1)
        if self.child is not None:
            self.child.poll()
        self.argv = with_count(self.argv, count)
        self.child = subprocess.Popen(
            self.argv, stdin=subprocess.DEVNULL, start_new_session=True
        )
        for _ in range(300):
            self.pid = listener(self.port)
            if self.pid is not None:
                return
            if self.child.poll() is not None:
                break
            await asyncio.sleep(0.1)
        raise RuntimeError(f"the broker did not start: {' '.join(self.argv)}")


# ---------------------------------------------------------------- coordinator


class Peer:
    """A member as the coordinator sees it."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.writer: asyncio.StreamWriter | None = None
        self.running: int | None = None
        #: The federation this connection was told to start.
        self.told: int | None = None
        #: Since when (monotonic) it has no connection.
        self.gone: float | None = None

    def send(self, doc: dict[str, Any]) -> None:
        if self.writer is not None:
            self.writer.write(encode(doc))


class Coordinator:
    """See the module docstring."""

    def __init__(
        self,
        broker: Broker,
        state: Path,
        config: Path | None = None,
        automatic: bool = True,
        grace_s: float = GRACE_S,
        pauses_s: tuple[float, ...] = PAUSES_S,
        form_s: float = FORM_S,
        absent: set[str] | None = None,
    ) -> None:
        self.broker = broker
        self.state = state
        self.automatic = automatic
        self.grace_s = grace_s
        self.pauses_s = pauses_s
        self.form_s = form_s
        self.peers: dict[str, Peer] = {}
        #: The number of this federation: 1 is the one that the experiment starts with.
        self.generation = 0
        #: ``adopting`` (no broker yet), ``forming``, ``running``, or ``stopping``.
        self.phase = "adopting"
        #: Federates that the broker waits for.
        self.expected = 0
        #: Since when (monotonic) all of them were told to join.
        self.whole_since = 0.0
        #: Whether all of them were in one federation once. Before that, some have
        #: perhaps not started for the first time, and each new broker waits for them.
        self.complete = False
        #: The members that joined this federation.
        self.started: set[str] = set()
        #: Why this federation is broken.
        self.problems: list[str] = []
        self.restarts: list[dict[str, Any]] = []
        #: The last automatic restarts did not help: wait for a person.
        self.held = False
        #: The last federation that began with a new plant (0: none after the first).
        self.fresh = 0
        run = os.environ.get("RUNTIME_DIRECTORY")
        #: The broker's command. systemd keeps this file until sim-ctl starts again.
        self.note = Path(run) / "broker.json" if run else None
        #: The federates that this experiment leaves out. One of them may still join.
        self.absent: set[str] = absent or set()
        self.names: set[str] = set()
        if config is not None and config.is_file():
            doc = json.loads(config.read_text(encoding="utf-8"))
            self.names = set(doc.get("federates", {})) | {
                f["federate_name"] for f in doc.get("io_federates", {}).values()
            }

    # -- what survives a restart of this service, or of sim-ctl ------------------------

    def save(self) -> None:
        doc = {
            "broker": self.broker.identity(),
            "generation": self.generation,
            "expected": self.expected,
            "complete": self.complete,
            "whole": self.phase == "running",
            "started": sorted(self.started),
            "restarts": self.restarts[-100:],
            "held": self.held,
            "fresh": self.fresh,
        }
        files = [(self.state, doc)]
        if self.note is not None:
            files.append((self.note, {"argv": self.broker.argv}))
        for path, content in files:
            new = path.with_suffix(".new")
            new.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8")
            new.replace(path)

    async def adopt(self) -> None:
        """Wait for the broker, and find out which federation it belongs to."""
        said = 0.0
        while not self.broker.find():
            if self.note is not None and self.note.is_file():
                # It ended while this service was down, and the startup script
                # starts one only when sim-ctl starts.
                self.broker.argv = decode(self.note.read_bytes())["argv"]
                self.problem("the broker ended")
                break
            if time.monotonic() - said > 60.0:
                LOG.info("waiting for the broker on port %d", self.broker.port)
                said = time.monotonic()
            await asyncio.sleep(1.0)
        self.expected = broker_count(self.broker.argv)
        old: dict[str, Any] = {}
        with contextlib.suppress(OSError, ValueError):
            old = decode(self.state.read_bytes())
        if old:
            self.generation = int(old["generation"])
            self.complete = bool(old["complete"])
            self.started = set(old["started"])
            self.restarts = list(old["restarts"])
            self.held = bool(old["held"])
            self.fresh = int(old["fresh"])
            for name in self.started:
                if self._peer(name).writer is None:
                    self._peer(name).gone = time.monotonic()
        self.phase = "forming"
        if not old:
            self.generation = 1
        elif old["broker"] == self.broker.identity():
            # Without the members that were stopped, it is whole all the same.
            self.phase = "running" if old["whole"] else "forming"
        elif not self.problems:
            # Its federation is a new one, and the members are still in the last.
            self.problems.append("sim-ctl or its broker started again")
        self._whole()
        self.save()
        LOG.info(
            "federation %d: the broker (process %s) waits for %d federates",
            self.generation,
            self.broker.pid,
            self.expected,
        )
        self._start_waiting()

    # -- members -----------------------------------------------------------------------

    def _peer(self, name: str) -> Peer:
        return self.peers.setdefault(name, Peer(name))

    def _whole(self) -> None:
        """Whether every federate that the broker waits for was told to join."""
        if self.phase == "forming" and len(self.started) >= self.expected:
            self.phase = "running"
            self.complete = True
            self.whole_since = time.monotonic()
            LOG.info(
                "federation %d: all %d federates are there",
                self.generation,
                self.expected,
            )

    def problem(self, text: str) -> None:
        """The federation has to form again, for this reason."""
        if text not in self.problems:
            self.problems.append(text)
            LOG.warning("federation %d is broken: %s", self.generation, text)

    def _start(self, peer: Peer) -> None:
        last = self.restarts[-1] if self.restarts else {}
        self.started.add(peer.name)
        peer.told = self.generation
        peer.send(
            {
                "start": self.generation,
                "fresh": self.fresh,
                "reason": last.get("reason", ""),
            }
        )
        LOG.info(
            "federation %d: %s joins (%d of %d)",
            self.generation,
            peer.name,
            len(self.started),
            self.expected,
        )
        self._whole()
        self.save()

    def _start_waiting(self) -> None:
        for peer in list(self.peers.values()):
            if peer.writer is not None and peer.running is None:
                self._waits(peer, None)

    def _waits(self, peer: Peer, told: int | None, lost: str = "") -> None:
        """A member without a running federate: let it join, or see that it is lost."""
        if self.phase in ("adopting", "stopping"):
            return
        if peer.name in self.started:
            if peer.told == self.generation and told != self.generation:
                return  # its line and the start crossed
            self.problem(
                f"{peer.name}: {lost or 'its host or its service started again'}"
            )
        elif self.phase == "forming":
            self._start(peer)
        else:
            self.problem(f"{peer.name} asks to join")

    def heard(self, peer: Peer, doc: dict[str, Any]) -> None:
        """A member's state."""
        running = doc.get("running")
        peer.running = running if isinstance(running, int) else None
        if peer.running is None:
            self._waits(peer, doc.get("told"), str(doc.get("lost") or "")[:200])
        elif self.phase == "adopting":
            return
        elif peer.running == self.generation:
            self.started.add(peer.name)
        else:
            peer.send({"stop": peer.running})

    def left(self, peer: Peer, clean: bool) -> None:
        """A member that was stopped, or whose federate reached the end time."""
        LOG.info("federation %d: %s left", self.generation, peer.name)
        self.peers.pop(peer.name, None)
        if peer.name in self.started and self.phase in ("forming", "running"):
            # The broker keeps the place of one that ended without a goodbye, or that
            # was in the federation before it ran, and waits for it for good.
            if not clean:
                self.problem(f"{peer.name} was stopped and could not take its leave")
            elif (
                self.phase == "forming"
                or time.monotonic() - self.whole_since < self.form_s
            ):
                self.problem(f"{peer.name} was stopped while the federation formed")
        self.started.discard(peer.name)
        self.save()

    async def member(
        self,
        first: dict[str, Any],
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """One member's connection, from its first line on."""
        peer = self._peer(str(first["name"]))
        if peer.writer is not None:
            peer.writer.close()
        peer.writer, peer.gone, peer.told = writer, None, None
        doc = first
        with contextlib.suppress(OSError, ValueError):
            while True:
                if doc.get("leaving"):
                    self.left(peer, bool(doc.get("clean")))
                    return
                self.heard(peer, doc)
                line = await asyncio.wait_for(reader.readline(), SILENT_S)
                if not line:
                    break
                doc = decode(line)
        if peer.writer is writer:
            peer.writer = None
            if peer.name in self.started:
                peer.gone = time.monotonic()
                LOG.warning(
                    "federation %d: no connection to %s", self.generation, peer.name
                )
            else:
                self.peers.pop(peer.name, None)

    # -- the restart -------------------------------------------------------------------

    def due(self) -> bool:
        """Whether an automatic restart may start now (``Limits`` above)."""
        if self.held or not self.automatic:
            return False
        now = time.time()
        recent = [
            r["time"]
            for r in self.restarts
            if r["counts"] and now - r["time"] < WINDOW_S
        ]
        if len(recent) >= len(self.pauses_s):
            self.held = True
            LOG.error(
                "federation %d: %d automatic restarts within an hour did not help. "
                "Find the cause, and then run: cm-federation restart",
                self.generation,
                len(recent),
            )
            self.save()
            return False
        return not recent or now >= recent[-1] + self.pauses_s[len(recent)]

    async def tick(self) -> None:
        """Look for what no member can say, and restart when it is time."""
        if self.phase not in ("forming", "running"):
            return
        now = time.monotonic()
        for peer in list(self.peers.values()):
            if peer.gone is not None and now - peer.gone > self.grace_s:
                self.peers.pop(peer.name)
                self.started.discard(peer.name)
                self.problem(f"{peer.name}: no connection for {self.grace_s:.0f} s")
        if not self.broker.alive():
            self.problem("the broker ended")
        back = self.peers and all(p.gone is None for p in self.peers.values())
        if self.problems and back and self.due():
            await self.restart()

    async def restart(self, by_hand: bool = False, fresh: bool = False) -> None:
        """End this federation and form the next."""
        reason = "; ".join(self.problems) or "by hand"
        LOG.warning("federation %d ends: %s", self.generation, reason)
        self.phase = "stopping"
        if fresh:
            self.fresh = self.generation + 1
        if by_hand:
            self.held = False
            self.restarts = [{**r, "counts": False} for r in self.restarts]
        self.restarts.append(
            {
                "time": time.time(),
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "ended": self.generation,
                "reason": reason,
                "by_hand": by_hand,
                # For the limit. A restart by hand ends the count of those before it.
                "counts": not by_hand,
            }
        )
        for peer in self.peers.values():
            if peer.running is not None:
                peer.send({"stop": peer.running})
        deadline = time.monotonic() + STOP_S
        while time.monotonic() < deadline and any(
            p.running is not None and p.writer is not None for p in self.peers.values()
        ):
            await asyncio.sleep(0.1)
        there = [p for p in self.peers.values() if p.writer is not None]
        if self.complete or by_hand:
            self.expected = max(len(there), 1)
        try:
            await self.broker.replace(self.expected)
        except (OSError, RuntimeError):
            LOG.exception("the restart failed; the next try follows the pauses")
            self.phase = "running"
            self.problem("the last restart failed")
            return
        self.generation += 1
        self.started, self.problems = set(), []
        self.phase = "forming"
        for peer in list(self.peers.values()):
            peer.gone = None
            if peer.writer is None:
                self.peers.pop(peer.name)
        if len(self.peers) < len(there) and (self.complete or by_hand):
            self.problem("a member was lost while the broker started")
        LOG.warning(
            "federation %d forms, for %d federates", self.generation, self.expected
        )
        self._start_waiting()
        self.save()

    # -- people ------------------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        """What ``cm-federation status`` prints."""
        there = {p.name for p in self.peers.values() if p.writer is not None}
        running = {
            p.name
            for p in self.peers.values()
            if p.name in there and p.running == self.generation
        }
        return {
            "federation": self.generation,
            "phase": self.phase,
            "expected": self.expected,
            "running": sorted(running),
            "waiting": sorted(there - running),
            "missing": sorted((self.names - self.absent | self.started) - there),
            "absent": sorted(self.absent - self.started - there),
            "problems": self.problems,
            "automatic": self.automatic and not self.held,
            "restarts": [
                {k: r[k] for k in ("utc", "ended", "reason", "by_hand")}
                for r in self.restarts
            ],
        }

    async def command(self, doc: dict[str, Any], writer: asyncio.StreamWriter) -> None:
        """A command from this host."""
        peer = writer.get_extra_info("peername")
        if not str(peer[0]).startswith("127."):
            raise ValueError("commands only from this host")
        if doc["command"] == "restart":
            if self.phase not in ("forming", "running"):
                raise ValueError(f"not now: {self.phase}")
            await self.restart(by_hand=True, fresh=bool(doc.get("fresh")))
        writer.write(encode(self.status()))
        await writer.drain()

    async def connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """A new connection: a member, or a command."""
        try:
            doc = decode(await asyncio.wait_for(reader.readline(), SILENT_S))
            if "command" in doc:
                await self.command(doc, writer)
            else:
                name = str(doc.get("name"))
                if not NAME.fullmatch(name) or (self.names and name not in self.names):
                    # The broker would wait for it, and every value with it.
                    raise ValueError(f"no federate of the plant: {name[:80]!r}")
                await self.member(doc, reader, writer)
        except (OSError, ValueError) as exc:
            LOG.warning("a connection ended: %s", exc or type(exc).__name__)
        finally:
            writer.close()

    async def beat(self) -> None:
        """Let the members know that this side is there."""
        while True:
            for peer in list(self.peers.values()):
                peer.send({})
            await asyncio.sleep(BEAT_S)

    async def serve(self, host: str, port: int) -> None:
        """Run until SIGTERM. The broker and the members run on without it."""
        server = await asyncio.start_server(self.connection, host, port, limit=MAX_LINE)
        async with server:
            beat = asyncio.create_task(self.beat())
            await self.adopt()
            while not beat.done():
                await self.tick()
                await asyncio.sleep(1.0)
            await beat  # raises what ended it


# ---------------------------------------------------------------- member


def die_with_parent() -> None:
    """In the new process: end when the member process is killed. A federate that
    nobody watches would stay in the old federation, and an I/O module would send its
    values into the device beside those of the next one."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG


class Member:
    """Runs one federate, when the coordinator says so."""

    def __init__(
        self,
        name: str,
        address: tuple[str, int],
        argv: list[str],
        end: signal.Signals,
        retry: bool = True,
    ) -> None:
        self.name = name
        self.address = address
        self.argv = argv
        self.end = end
        #: Whether EXIT_RETRY says that the federate had not joined yet.
        self.retry = retry
        self.sock: socket.socket | None = None
        self.buffer = b""
        self.heard = self.sent = self.tried = 0.0
        self.child: subprocess.Popen[bytes] | None = None
        #: The federation its federate is in, also while that is started again.
        self.running: int | None = None
        self.told: int | None = None
        self.lost = ""
        self.order: dict[str, Any] = {}
        self.retry_at: float | None = None
        #: When the federate that was told to end is killed.
        self.kill_at: float | None = None
        #: SIGTERM came, and the federate was told.
        self.stopping = self.leaving = False
        run = os.environ.get("RUNTIME_DIRECTORY")
        #: ot-sim's I/O module (cm-otsim.yml) makes this file when it has joined a
        #: federation, and then refuses to join another.
        self.joined = Path(run) / "joined-federation" if run else None

    # -- the connection ----------------------------------------------------------------

    def drop(self, why: str) -> None:
        if self.sock is not None:
            LOG.warning("%s: no connection to the coordinator: %s", self.name, why)
            self.sock.close()
        self.sock, self.buffer = None, b""

    def say(self, **more: Any) -> None:
        """Send this member's state."""
        if self.sock is None:
            return
        doc = {
            "name": self.name,
            "running": self.running,
            "told": self.told,
            "lost": self.lost,
            **more,
        }
        try:
            self.sock.sendall(encode(doc))
            self.sent = time.monotonic()
        except OSError as exc:
            self.drop(str(exc))

    def tend(self) -> None:
        """Keep the connection up, and do what the coordinator says."""
        now = time.monotonic()
        if self.sock is None:
            if now - self.tried < 2.0:
                time.sleep(0.2)
                return
            self.tried = now
            try:
                self.sock = socket.create_connection(self.address, timeout=5.0)
            except OSError:
                return
            self.heard = time.monotonic()
            LOG.info("%s: connected to the coordinator", self.name)
            self.say()
        elif now - self.heard > SILENT_S:
            self.drop("it is silent")
        elif now - self.sent > BEAT_S:
            self.say()
        if self.sock is None or not select.select([self.sock], [], [], 0.2)[0]:
            return
        try:
            data = self.sock.recv(MAX_LINE)
        except OSError as exc:
            self.drop(str(exc))
            return
        if not data:
            self.drop("it ended")
            return
        self.heard = time.monotonic()
        *lines, self.buffer = (self.buffer + data).split(b"\n")
        for line in lines:
            self.obey(decode(line))

    def obey(self, doc: dict[str, Any]) -> None:
        if "start" in doc and self.running is None and not self.stopping:
            self.order, self.lost = doc, ""
            self.running = self.told = int(doc["start"])
            self.start()
            self.say()
        elif (
            doc.get("stop") == self.running
            and self.running is not None
            and self.kill_at is None
        ):
            LOG.info("%s: federation %s is over", self.name, self.running)
            self.finish(self.end)

    # -- the federate ------------------------------------------------------------------

    def start(self) -> None:
        self.retry_at = None
        if self.joined is not None:
            self.joined.unlink(missing_ok=True)  # this is another federation
        info = {
            "federation": self.running,
            "fresh": self.order.get("fresh", 0),
            "reason": self.order.get("reason", ""),
        }
        self.child = subprocess.Popen(
            self.argv,
            env={**os.environ, "CM_FEDERATION": json.dumps(info)},
            preexec_fn=die_with_parent,  # noqa: PLW1509 - this process has one thread
        )
        LOG.info(
            "%s: joins federation %s (process %d)",
            self.name,
            self.running,
            self.child.pid,
        )

    def finish(self, sig: signal.Signals) -> None:
        """Tell the federate to end."""
        self.retry_at = None
        self.kill_at = time.monotonic() + END_S
        if self.child is not None:
            with contextlib.suppress(ProcessLookupError):
                self.child.send_signal(sig)

    def ended(self, code: int) -> int | None:
        """The federate ended. An exit status for this process when it should too."""
        self.child = None
        if self.stopping or (code == 0 and self.kill_at is None):
            self.say(leaving=True, clean=code == 0)
            return 0
        if (
            self.kill_at is None
            and self.retry
            and code == EXIT_RETRY
            and not (self.joined and self.joined.exists())
        ):
            LOG.info(
                "%s: did not find the broker; next try in %.0f s", self.name, RETRY_S
            )
            self.retry_at = time.monotonic() + RETRY_S
            return None
        if self.kill_at is None:
            self.lost = (
                f"ended by {signal.Signals(-code).name}"
                if code < 0
                else f"ended with status {code}"
            )
            LOG.warning(
                "%s: lost from federation %s: %s", self.name, self.running, self.lost
            )
        self.running, self.kill_at = None, None
        self.say()
        return None

    def step(self) -> int | None:
        """One pass; an exit status at the end."""
        if self.stopping and not self.leaving:
            self.leaving = True
            self.finish(signal.SIGTERM)
            self.kill_at = None  # systemd and the CPU module have limits of their own
        self.tend()
        if self.child is not None:
            code = self.child.poll()
            if code is not None:
                return self.ended(code)
            if self.kill_at is not None and time.monotonic() > self.kill_at:
                self.child.kill()
        elif self.stopping:
            self.say(leaving=True, clean=True)
            return 0
        elif self.kill_at is not None:  # told to end between two tries
            self.running, self.kill_at = None, None
            self.say()
        elif self.retry_at is not None and time.monotonic() > self.retry_at:
            self.start()
        return None

    def stop(self) -> None:
        """SIGTERM: the federate takes its leave, and so does this process."""
        self.stopping = True

    def run(self) -> int:
        signal.signal(signal.SIGTERM, lambda *_: self.stop())
        while (code := self.step()) is None:
            pass
        return code


# ---------------------------------------------------------------- command line


def ask(port: int, doc: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    """One command to the coordinator on this host."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall(encode(doc))
        with sock.makefile("rb") as reply:
            line = reply.readline()
    if not line:
        raise ValueError("the coordinator refused it; see journalctl -u cm-federation")
    return decode(line)


def restart(port: int, fresh: bool, wait_s: float = 120.0) -> int:
    """``cm-federation restart``: 0 when every member has started its federate for the
    new federation. The values move some seconds later."""
    doc = ask(port, {"command": "restart", "fresh": fresh})
    want, deadline = doc["federation"], time.monotonic() + wait_s
    while time.monotonic() < deadline:
        doc = ask(port, {"command": "status"})
        if (
            doc["federation"] == want
            and doc["phase"] == "running"
            and not doc["waiting"]
        ):
            break
        time.sleep(1.0)
    print(json.dumps(doc, indent=2))
    return 0 if doc["phase"] == "running" and not doc["problems"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="cm-federation",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--port", type=int, default=PORT, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="command", required=True)
    serve = sub.add_parser(
        "serve", help="the coordinator (cm-federation.service on sim-ctl)"
    )
    serve.add_argument("--broker-port", type=int, default=BROKER_PORT)
    serve.add_argument(
        "--state", type=Path, required=True, help="where it keeps its state"
    )
    serve.add_argument(
        "--config", type=Path, help="helics.json, for the names of the members"
    )
    serve.add_argument(
        "--absent",
        default="",
        help="members of helics.json that the experiment leaves out, with commas between",
    )
    serve.add_argument("--host", default="0.0.0.0")  # noqa: S104 - the MGMT policy says who reaches it
    serve.add_argument("--automatic", choices=("yes", "no"), default="yes")
    serve.add_argument("--grace", type=float, default=GRACE_S)
    serve.add_argument("--pauses", type=float, nargs="+", default=PAUSES_S)
    serve.add_argument("--form", type=float, default=FORM_S)
    member = sub.add_parser("member", help="run one federate")
    member.add_argument("--coordinator", required=True, help="address of sim-ctl")
    member.add_argument(
        "--end-signal",
        choices=("USR1", "KILL"),
        default="KILL",
        help="how the federate ends with its federation",
    )
    member.add_argument(
        "--no-retry",
        action="store_true",
        help="exit status 1 is a loss too: the program has it for every error, also "
        "after it joined (ferrofire)",
    )
    member.add_argument("name")
    member.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("status", help="what the federation does (JSON)")
    again = sub.add_parser(
        "restart", help="form the federation again, with the members that are there"
    )
    again.add_argument(
        "--fresh", action="store_true", help="the plant starts from its initial state"
    )
    args = ap.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(name)s: %(message)s", stream=sys.stdout
    )
    if args.command == "serve":
        coordinator = Coordinator(
            Broker(args.broker_port),
            args.state,
            args.config,
            args.automatic == "yes",
            args.grace,
            tuple(args.pauses),
            args.form,
            {name for name in args.absent.split(",") if name},
        )
        asyncio.run(coordinator.serve(args.host, args.port))
        return 0
    if args.command == "member":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        return Member(
            args.name,
            (args.coordinator, args.port),
            command,
            signal.Signals[f"SIG{args.end_signal}"],
            not args.no_retry,
        ).run()
    try:
        if args.command == "restart":
            return restart(args.port, args.fresh)
        print(json.dumps(ask(args.port, {"command": "status"}), indent=2))
    except (OSError, ValueError) as exc:
        print(f"cm-federation: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""A federation that lost a member forms again (DESIGN.md §15.9).

The program is ``topology/phenix-injects/sim/cm_federation.py``. The first tests run it
as the range does, with a real HELICS broker and real federates, each a process of its
own. The others ask the coordinator alone what it does, with a broker that is none.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Coroutine, Iterator, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from test_helics import BROKER, Federation, free_port, wait_for

PROGRAM: Path = (
    Path(__file__).resolve().parents[2]
    / "topology"
    / "phenix-injects"
    / "sim"
    / "cm_federation.py"
)
spec = importlib.util.spec_from_file_location("cm_federation", PROGRAM)
assert spec is not None and spec.loader is not None
cm: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)

NAMES: tuple[str, ...] = ("utilities", "weather", "power")


class Truth:
    """An OpenSearch that keeps what it is sent."""

    docs: list[dict[str, Any]]
    server: ThreadingHTTPServer

    def __init__(self) -> None:
        self.docs = docs = []

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/_bulk":
                    docs.extend(json.loads(line) for line in body.splitlines()[1::2])
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_PUT = do_POST = answer

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def events(self, kind: str) -> list[dict[str, Any]]:
        return [d for d in self.docs if d.get("event", {}).get("type") == kind]


class Range(Federation):
    """The federation with a coordinator, and a member process for each federate."""

    coordinator_port: int

    def __init__(self, home: Path, truth: str) -> None:
        super().__init__(home)
        self.coordinator_port = free_port()
        self.only(NAMES)
        doc = json.loads(self.config.read_text(encoding="utf-8"))
        doc["ground_truth"] = {"endpoint": truth}
        doc["io_federates"] = {}
        self.config.write_text(json.dumps(doc), encoding="utf-8")

    def command(self, *argv: str) -> list[str]:
        port = str(self.coordinator_port)
        return [sys.executable, "-I", str(PROGRAM), "--port", port, *argv]

    def broker(self, count: int) -> None:
        """As the helics app's script starts it."""
        self._start(
            "broker",
            str(BROKER),
            "--name",
            "sim-ctl",
            f"-f{count}",
            f"--port={self.port}",
            "--ipv4",
            "--autorestart",
        )

    def coordinator(self, *extra: str) -> None:
        self._start(
            "coordinator",
            *("env", f"RUNTIME_DIRECTORY={self.home}"),
            *self.command(
                "serve",
                "--broker-port",
                str(self.port),
                "--state",
                str(self.home / "state.json"),
            ),
            *(
                "--config",
                str(self.config),
                "--grace",
                "4",
                "--form",
                "0",
                "--pauses",
                "0",
                "0",
                "0",
                "0",
                *extra,
            ),
        )

    def member(self, name: str) -> None:
        """As cm-federate@.service."""
        self._start(
            name,
            *self.command(
                "member",
                "--coordinator",
                "127.0.0.1",
                "--end-signal",
                "USR1",
                name,
                "--",
            ),
            *(
                sys.executable,
                "-m",
                "cherrymountain_sim",
                "--config",
                str(self.config),
                "--federate",
                name,
            ),
            *(
                "--broker-address",
                f"127.0.0.1:{self.port}",
                "--state-dir",
                str(self.home),
            ),
        )

    def status(self) -> dict[str, Any]:
        """``cm-federation status``."""
        proc = subprocess.run(
            self.command("status"), capture_output=True, text=True, check=True
        )
        doc: dict[str, Any] = json.loads(proc.stdout)
        return doc

    def whole(self, federation: int, count: int = 3) -> dict[str, Any]:
        """Wait until all are in this federation, and it steps."""

        def check() -> dict[str, Any] | None:
            try:
                doc = self.status()
                if doc["federation"] != federation or len(doc["running"]) != count:
                    return None
                return doc if self.health()["step_age_s"] is not None else None
            except (OSError, subprocess.CalledProcessError):
                return None  # not up yet

        found: dict[str, Any] = wait_for(check, 90, f"federation {federation}")
        assert found["phase"] == "running" and not found["problems"], found
        return found

    def ok(self) -> None:
        wait_for(lambda: self.health()["status"] == "ok", 40, "running plant")

    def child(self, name: str) -> int:
        """The federate of a member process."""
        pid = self.procs[name].pid
        return int(Path(f"/proc/{pid}/task/{pid}/children").read_text().split()[0])

    def state(self) -> dict[str, Any]:
        """``GET /state``."""
        with urllib.request.urlopen(f"{self.api}/state", timeout=5) as resp:
            doc: dict[str, Any] = json.loads(resp.read())
            return doc

    def close(self) -> None:
        super().close()
        # The coordinator's brokers outlive it, as in the range.
        if (pid := cm.listener(self.port)) is not None:
            os.kill(pid, signal.SIGKILL)


@pytest.fixture
def truth() -> Iterator[Truth]:
    found = Truth()
    yield found
    found.server.shutdown()
    found.server.server_close()


@pytest.fixture
def plant(tmp_path: Path, truth: Truth) -> Iterator[Range]:
    """Three federates in a running federation."""
    found = Range(tmp_path, truth.url)
    try:
        found.broker(len(NAMES))
        found.coordinator()
        for name in NAMES:
            found.member(name)
        found.whole(1)
        found.ok()
        yield found
    finally:
        found.close()


def test_the_plant_goes_on_after_a_federate_was_killed(
    plant: Range, truth: Truth
) -> None:
    """One federate dies without a goodbye. Nobody does anything: all of them are in a
    new federation, the plant and its clock go on where they were, an event that was in
    force still is, and the ground truth says what happened."""
    assert plant.post({"event": "utility-breaker", "action": "open"})[0] == 202
    wait_for(
        lambda: plant.state()["values"]["power/gen-ats.utility_ok"] == 0, 20, "outage"
    )
    before = plant.state()
    os.kill(plant.child("power"), signal.SIGKILL)
    status = plant.whole(2)
    plant.ok()
    after = plant.state()
    assert after["values"]["power/gen-ats.utility_ok"] == 0
    assert before["t_s"] <= after["t_s"] < before["t_s"] + 60
    assert [r["reason"] for r in status["restarts"]] == ["power: ended by SIGKILL"]

    notes = wait_for(
        lambda: (e := truth.events("federation-restart")) and len(e) == 3 and e,
        20,
        "record",
    )
    assert {n["federate"] for n in notes} == set(NAMES)
    for note in notes:
        assert note["event"]["id"] == "federation-2"
        assert note["event"]["params"]["reason"] == "power: ended by SIGKILL"
        assert note["event"]["params"]["resumed"] is True
        assert note["t_s"] >= before["t_s"] - 11.0

    # The white cell wants a new plant: ``cm-federation restart --fresh``.
    again = subprocess.run(
        plant.command("restart", "--fresh"), capture_output=True, text=True, check=True
    )
    assert json.loads(again.stdout)["restarts"][-1]["by_hand"] is True
    plant.whole(3)
    plant.ok()
    fresh = plant.state()
    assert fresh["values"]["power/gen-ats.utility_ok"] == 1
    assert fresh["t_s"] < after["t_s"]


def test_only_a_member_that_wants_back_costs_a_restart(plant: Range) -> None:
    """``systemctl stop`` of one federate leaves the others alone, for as long as
    somebody wants it so. ``systemctl start`` brings it back. A lost broker and a lost
    coordinator cost nobody a hand either."""
    plant.procs["power"].send_signal(signal.SIGTERM)
    assert plant.procs["power"].wait(20) == 0
    wait_for(lambda: plant.health()["silent"], 40, "silent power")
    status = plant.status()
    assert (status["federation"], status["missing"]) == (1, ["power"])
    assert status["problems"] == status["restarts"] == []

    plant.member("power")
    status = plant.whole(2)
    assert status["restarts"][-1]["reason"] == "power asks to join"

    broker = cm.listener(plant.port)
    os.kill(broker, signal.SIGKILL)
    status = plant.whole(3)
    assert status["restarts"][-1]["reason"] == "the broker ended"

    # All at once, and a federate with them: nobody but the coordinator starts a broker.
    plant.procs["coordinator"].kill()
    plant.procs["coordinator"].wait(10)
    os.kill(plant.child("power"), signal.SIGKILL)
    os.kill(cm.listener(plant.port), signal.SIGKILL)
    plant.coordinator()
    status = plant.whole(4)
    reasons = status["restarts"][-1]["reason"].split("; ")
    assert {"the broker ended", "power: ended by SIGKILL"} <= set(reasons), reasons

    # The coordinator is started again, by systemd in the range.
    plant.procs["coordinator"].kill()
    plant.procs["coordinator"].wait(10)
    plant.coordinator()
    time.sleep(8.0)  # longer than the 4 s that a member without a connection has
    assert plant.whole(4)["restarts"] == status["restarts"]
    plant.ok()


def test_the_others_go_on_without_a_host_that_is_gone(plant: Range) -> None:
    """A VM that was switched off: its federate said no goodbye, so without a new
    federation the broker would stop the values of all the others."""
    plant.procs["power"].kill()
    status = plant.whole(2, count=2)
    assert status["missing"] == ["power"] and status["expected"] == 2
    assert status["restarts"][-1]["reason"] == "power: no connection for 4 s"
    plant.member("power")
    assert plant.whole(3)["missing"] == []
    plant.ok()


# -- the coordinator alone -------------------------------------------------------------


class FakeBroker:
    """A broker that always runs."""

    port = 0
    pid = 1
    argv = ("helics_broker", "-f3")

    def __init__(self) -> None:
        self.counts: list[int] = []
        #: What happens while it starts.
        self.meanwhile: Callable[[], None] | None = None

    def find(self) -> bool:
        return True

    def alive(self) -> bool:
        return True

    def identity(self) -> str:
        return "1 started at 100"

    async def replace(self, count: int) -> None:
        self.counts.append(count)
        if self.meanwhile is not None:
            self.meanwhile()
            self.meanwhile = None


class Line:
    """A member's connection."""

    def __init__(self) -> None:
        self.said: list[dict[str, Any]] = []

    def write(self, data: bytes) -> None:
        self.said.append(json.loads(data))

    def close(self) -> None:
        pass


class Members:
    """A coordinator with members that do at once what it says."""

    def __init__(
        self, path: Path, names: Sequence[str] = ("a", "b", "c"), **settings: Any
    ) -> None:
        self.broker = FakeBroker()
        #: The federation and the ``fresh`` of each start.
        self.starts: list[tuple[int, int]] = []
        self.it = cm.Coordinator(self.broker, path / "state.json", **settings)
        asyncio.run(self.it.adopt())
        for name in names:
            self.asks(name)

    def asks(self, name: str, **state: Any) -> None:
        """A new process of this member."""
        peer = self.it._peer(name)
        peer.writer, peer.gone, peer.told = Line(), None, None
        self.it.heard(peer, state)
        self.obey(name)

    def obey(self, name: str) -> None:
        peer = self.it.peers[name]
        said, peer.writer.said = peer.writer.said, []
        for doc in said:
            if "start" in doc:
                self.starts.append((doc["start"], doc["fresh"]))
                self.it.heard(peer, {"running": doc["start"]})
            elif "stop" in doc and peer.running == doc["stop"]:
                self.it.heard(peer, {})

    def run(self, does: Coroutine[Any, Any, None]) -> None:
        """What the coordinator does, and the members with it."""

        async def both() -> None:
            task = asyncio.create_task(does)
            while not task.done():
                await asyncio.sleep(0)
                for name in list(self.it.peers):
                    self.obey(name)
            await task

        asyncio.run(both())

    def tick(self) -> None:
        self.run(self.it.tick())

    def restart(self, fresh: bool = False) -> None:
        """``cm-federation restart``."""
        self.run(self.it.restart(by_hand=True, fresh=fresh))


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The wall clock of the coordinator."""
    now = [1_000_000.0]
    monkeypatch.setattr(cm.time, "time", lambda: now[0])
    return now


def test_restarts_are_further_and_further_apart_and_end(
    tmp_path: Path, clock: list[float]
) -> None:
    """A member that crashes again and again does not take the plant with it for ever."""
    members = Members(tmp_path)
    at: list[float] = []
    for _ in range(600):
        if members.it.phase == "running" and not members.it.problems:
            members.asks("b")  # it has died once more
        before = members.it.generation
        members.tick()
        if members.it.generation > before:
            at.append(clock[0] - 1_000_000.0)
        clock[0] += 5.0
    assert at == [0.0, 60.0, 360.0, 1260.0]
    status = members.it.status()
    assert status["automatic"] is False and status["problems"]
    # It does not begin again after an hour, nor when the service starts again.
    clock[0] += 7200.0
    members.tick()
    assert members.it.generation == 5
    again = Members(tmp_path, names=())
    assert again.it.held and again.it.generation == 5
    # A person has found the cause.
    members.restart()
    assert members.it.generation == 6
    # The ones before no longer count for the limit, and the record of them stays true.
    by_hand = [r["by_hand"] for r in members.it.status()["restarts"]]
    assert by_hand == [False, False, False, False, True]
    members.asks("b")
    members.tick()
    assert members.it.generation == 7


@pytest.mark.parametrize(
    ("form_s", "clean", "reason"),
    [
        (0.0, True, None),
        (0.0, False, "c was stopped and could not take its leave"),
        (30.0, True, "c was stopped while the federation formed"),
    ],
)
def test_one_that_was_stopped_costs_a_restart_only_when_the_broker_waits_for_it(
    tmp_path: Path, form_s: float, clean: bool, reason: str | None
) -> None:
    """HELICS keeps the place of a federate that ended before the first step, whatever its
    goodbye was, and of one without a goodbye."""
    members = Members(tmp_path, form_s=form_s)
    members.it.left(members.it.peers["c"], clean)
    members.tick()
    assert [r["reason"] for r in members.it.restarts] == ([reason] if reason else [])
    assert members.broker.counts == ([2] if reason else [])


def test_a_restart_by_hand_only(tmp_path: Path) -> None:
    """``federation.automatic: false``: the loss shows, and stays."""
    members = Members(tmp_path, automatic=False)
    members.asks("b", lost="ended by SIGSEGV")
    members.tick()
    status = members.it.status()
    assert status["federation"] == 1
    assert status["problems"] == ["b: ended by SIGSEGV"]
    assert status["waiting"] == ["b"]


def test_a_federation_that_never_was_whole_waits_for_all(tmp_path: Path) -> None:
    """While the VMs start, one federate dies: the next broker waits for the ones that
    have not come yet, too. A restart by hand takes those that are there."""
    members = Members(tmp_path, names=("a", "b"))
    assert members.it.phase == "forming"
    members.asks("b")
    members.tick()
    assert members.broker.counts == [3]
    assert members.it.status()["expected"] == 3
    members.asks("c")
    assert members.it.phase == "running"
    members.restart()
    assert members.broker.counts == [3, 3]


def test_a_member_of_an_old_federation_is_told_to_end(tmp_path: Path) -> None:
    """sim-ctl was started again: its broker is new, and the others still step alone in
    the federation of the one before."""
    Members(tmp_path)
    state = tmp_path / "state.json"
    doc = json.loads(state.read_text(encoding="utf-8"))
    state.write_text(json.dumps({**doc, "broker": "1 started at 99"}), encoding="utf-8")
    members = Members(tmp_path, names=())
    assert members.it.problems == ["sim-ctl or its broker started again"]
    for name in "abc":
        members.asks(name, running=1)
    members.tick()
    assert members.it.generation == 2 and members.broker.counts == [3]
    # One whose host was away for longer than that comes back, still in the old one.
    members.asks("d", running=1)
    assert members.it.problems == ["d asks to join"]


def test_a_new_coordinator_knows_that_the_federation_is_whole(tmp_path: Path) -> None:
    """One member was stopped on purpose, and then systemd started the coordinator again.
    It took the federation for one that still forms: it sent the next member into it,
    which HELICS refuses, and undid the next stop."""
    before = Members(tmp_path, form_s=0.0)
    before.it.left(before.it.peers["c"], clean=True)
    members = Members(tmp_path, names=(), form_s=0.0)
    for name in "ab":
        members.asks(name, running=1)
    assert members.it.status()["phase"] == "running"
    members.it.left(members.it.peers["b"], clean=True)
    members.tick()
    assert members.it.generation == 1 and members.it.problems == []
    members.asks("c")
    assert members.starts == [] and members.it.problems == ["c asks to join"]


def test_a_new_plant_is_new_for_every_member(tmp_path: Path) -> None:
    """``restart --fresh``, and one is lost before all are in: the next federation does
    not take the old plant again, and nor does one that was away meanwhile."""
    members = Members(tmp_path, pauses_s=(0.0, 0.0))
    members.restart(fresh=True)
    members.asks("b")
    members.tick()
    assert members.starts == [(1, 0)] * 3 + [(2, 2)] * 3 + [(3, 2)] * 3
    again = Members(tmp_path, names=(), pauses_s=(0.0, 0.0))
    for name in "abc":
        again.asks(name, running=3)
    again.asks("d")
    again.tick()
    assert again.starts == [(4, 2)] * 4


def test_one_that_is_lost_while_the_broker_starts_is_not_waited_for(
    tmp_path: Path,
) -> None:
    """The broker was started for it too, and would wait for good."""
    members = Members(tmp_path, pauses_s=(0.0, 0.0))
    members.broker.meanwhile = lambda: members.it.left(members.it.peers["c"], True)
    members.asks("b")
    members.tick()
    assert members.it.phase == "forming"
    members.tick()
    assert members.broker.counts == [3, 2]
    assert members.it.phase == "running" and members.it.problems == []


def test_a_member_says_what_it_lost_until_it_starts_again(tmp_path: Path) -> None:
    """The coordinator may be away when the federate dies, or wait for the next restart.
    The reason goes into the ground truth."""
    said: list[dict[str, Any]] = []

    class Sock:
        def sendall(self, data: bytes) -> None:
            said.append(json.loads(data))

    member = cm.Member("b", ("127.0.0.1", 1), ["true"], signal.SIGKILL)
    member.obey({"start": 1})
    member.child.wait()
    assert member.ended(-signal.SIGKILL) is None
    member.sock = Sock()
    member.say()
    member.say()
    assert [d["lost"] for d in said] == ["ended by SIGKILL"] * 2
    member.obey({"start": 2})
    member.child.wait()
    assert (said[-1]["running"], said[-1]["lost"]) == (2, "")


@pytest.mark.parametrize(
    ("flags", "running", "lost"),
    [([], 1, ""), (["--no-retry"], None, "ended with status 1")],
)
def test_a_program_with_one_status_for_every_error_is_lost_with_it(
    monkeypatch: pytest.MonkeyPatch, flags: list[str], running: int | None, lost: str
) -> None:
    """Status 1 of a federate and of ot-sim's module means: found no broker, try again.
    ferrofire has the same status when it falls out of a running federation, and trying
    again there would go on for good with nobody told."""
    seen: list[Any] = []
    monkeypatch.setattr(cm.Member, "run", lambda self: seen.append(self) or 0)
    monkeypatch.delenv("RUNTIME_DIRECTORY", raising=False)
    argv = ["member", "--coordinator", "127.0.0.1", *flags, "rio-cellar", "--", "true"]
    assert cm.main(argv) == 0
    (member,) = seen
    assert member.argv == ["true"]
    member.running = 1
    assert member.ended(cm.EXIT_RETRY) is None
    assert (member.running, member.lost) == (running, lost)
    assert (member.retry_at is None) == bool(flags)


def test_a_stranger_does_not_join(tmp_path: Path) -> None:
    """One line from any host of MGMT cost the plant a restart, and the next broker waited
    for a federate that does not exist."""
    config = tmp_path / "helics.json"
    config.write_text(json.dumps({"federates": dict.fromkeys("abc", {})}))
    members = Members(tmp_path, config=config)

    async def call() -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(cm.encode({"name": "d"}))
        reader.feed_eof()
        await members.it.connection(reader, Line())

    asyncio.run(call())
    members.tick()
    assert members.it.problems == [] and members.it.generation == 1


def test_one_that_the_experiment_leaves_out_is_not_missing(tmp_path: Path) -> None:
    """Its VM does not boot, so the broker does not wait for it. The health check takes
    ``missing`` for a loss, and was red in a range that was as it should be. When
    somebody starts it after all, it joins as any other."""
    config = tmp_path / "helics.json"
    config.write_text(json.dumps({"federates": dict.fromkeys("abcd", {})}))
    members = Members(tmp_path, config=config, absent={"d"})
    status = members.it.status()
    assert (status["phase"], status["missing"], status["absent"]) == ("running", [], ["d"])
    members.it.left(members.it.peers["c"], clean=True)
    assert members.it.status()["missing"] == ["c"]
    members.asks("c")
    members.asks("d")
    members.tick()
    status = members.it.status()
    assert (status["running"], status["missing"], status["absent"]) == (list("abcd"), [], [])
    # Now it is one of them, and its loss is a loss.
    members.it.peers["d"].writer = None
    assert members.it.status()["missing"] == ["d"]


def test_the_names_that_are_left_out_come_as_one_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As the unit gives them, also when there are none."""
    seen: list[set[str]] = []

    async def serve(self: Any, host: str, port: int) -> None:
        seen.append(self.absent)

    monkeypatch.setattr(cm.Coordinator, "serve", serve)
    for word in ("--absent=", "--absent=fc-bas-vent,brewhouse"):
        assert cm.main(["serve", "--state", str(tmp_path / "state.json"), word]) == 0
    assert seen == [set(), {"fc-bas-vent", "brewhouse"}]


def test_the_next_broker_has_the_same_command() -> None:
    argv = [
        "helics_broker",
        "--name",
        "sim-ctl",
        "--web",
        "-f19",
        "--ipv4",
        "--autorestart",
    ]
    assert cm.broker_count(argv) == 19
    assert cm.with_count(argv, 18) == [*argv[:4], "-f18", *argv[5:]]
    with pytest.raises(ValueError, match="no -f<count>"):
        cm.broker_count(["nginx"])

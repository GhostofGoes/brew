"""The federates under a real HELICS broker: what only a federation shows.

Every federate and the broker is a process of its own, on a free port, as in the
range. ``helics`` is on PyPI with the broker in its wheel; without it these
tests skip (the ``cm-sim-tests`` hook installs it).
"""

from __future__ import annotations

import json
import random
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_sim.federate import EXIT_NO_REJOIN

helics = pytest.importorskip("helics", reason="helics is not installed")

FULL: Path = (
    Path(__file__).resolve().parents[2]
    / "topology"
    / "plant"
    / "generated"
    / "full"
    / "helics.json"
)
BROKER: Path = Path(helics.__file__).parent / "install" / "bin" / "helics_broker"
#: What an ot-sim I/O module does at its start: subscribe and step at 1 s. It prints
#: whatever the inputs hold, updated or not (the image's module passes on only the updated).
IO_MODULE: str = """
import json, sys, helics as h
broker, keys = sys.argv[1], json.loads(sys.argv[2])
fi = h.helicsCreateFederateInfo()
h.helicsFederateInfoSetCoreTypeFromString(fi, "zmq")
h.helicsFederateInfoSetCoreInitString(fi, f"--federates=1 --broker={broker}")
h.helicsFederateInfoSetFlagOption(fi, h.HELICS_FLAG_REALTIME, True)
h.helicsFederateInfoSetTimeProperty(fi, h.HELICS_PROPERTY_TIME_PERIOD, 1.0)
fed = h.helicsCreateCombinationFederate("bas-vent", fi)
subs = {k: h.helicsFederateRegisterSubscription(fed, k, "") for k in keys}
h.helicsFederateEnterExecutingMode(fed)
h.helicsFederateRequestTime(fed, 1.0)
get = {"boolean": h.helicsInputGetBoolean, "double": h.helicsInputGetDouble}
print(json.dumps({k: get[t](subs[k]) for k, t in keys.items()}), flush=True)
h.helicsFederateDisconnect(fed)
"""


def free_port() -> int:
    """The first of 32 free TCP ports in a row: the broker takes two, and each
    federate one of the next. They are below 32768, where Linux begins to hand
    ports to whoever asks for any, so nobody takes one in the meantime."""
    while True:
        port = random.randrange(20000, 32000)
        try:
            for used in range(port, port + 32):
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", used))
        except OSError:
            continue
        return port


def wait_for(check: Callable[[], Any], seconds: float, what: str) -> Any:
    """The first true value ``check`` returns within ``seconds``."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if found := check():
            return found
        time.sleep(0.2)
    pytest.fail(f"no {what} within {seconds:.0f} s")


class Federation:
    """A broker and federates, each a process with a log in ``home``."""

    home: Path
    port: int
    api: str
    config: Path
    procs: dict[str, subprocess.Popen[bytes]]

    def __init__(self, home: Path) -> None:
        self.home = home
        self.port = free_port()
        self.procs = {}
        api_port = free_port()
        self.api = f"http://127.0.0.1:{api_port}/api/v1"
        doc = json.loads(FULL.read_text(encoding="utf-8"))
        doc["ground_truth"] = None
        doc["federates"]["weather"]["sim"]["event_api_port"] = api_port
        self.config = home / "helics.json"
        self.config.write_text(json.dumps(doc), encoding="utf-8")

    def only(self, names: Sequence[str]) -> None:
        """Take the other federates out of the plant."""
        doc = json.loads(self.config.read_text(encoding="utf-8"))
        doc["federates"] = {n: f for n, f in doc["federates"].items() if n in names}
        for fed in doc["federates"].values():
            fed["subscriptions"] = [
                s for s in fed["subscriptions"] if s["key"].partition("/")[0] in names
            ]
        self.config.write_text(json.dumps(doc), encoding="utf-8")

    def _start(self, name: str, *argv: str) -> None:
        with (self.home / f"{name}.log").open("wb") as log:
            self.procs[name] = subprocess.Popen(
                argv,
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=Path(__file__).parents[1],
            )

    def broker(self, count: int) -> None:
        """The root broker, for ``count`` federates."""
        self._start(
            "broker",
            str(BROKER),
            f"-f{count}",
            f"--port={self.port}",
            "--ipv4",
            "--loglevel=connections",
        )

    def federate(self, name: str, *extra: str, log: str | None = None) -> None:
        """A federate as its systemd unit runs it."""
        self._start(
            log or name,
            sys.executable,
            "-m",
            "cherrymountain_sim",
            "--config",
            str(self.config),
            "--federate",
            name,
            "--broker-address",
            f"127.0.0.1:{self.port}",
            *extra,
        )

    def log(self, name: str) -> str:
        """What the process has written so far."""
        return (self.home / f"{name}.log").read_text(encoding="utf-8", errors="replace")

    def wait_executing(self, names: Sequence[str]) -> None:
        """Wait until every named federate is in executing mode."""
        for name in names:
            wait_for(
                lambda n=name: "federate executing" in self.log(n),
                120,
                f"executing {name}",
            )

    def health(self) -> dict[str, Any]:
        """``GET /health``."""
        with urllib.request.urlopen(f"{self.api}/health", timeout=5) as resp:
            doc: dict[str, Any] = json.loads(resp.read())
            return doc

    def post(self, event: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """``POST /events``: the status and the reply."""
        req = urllib.request.Request(
            f"{self.api}/events", data=json.dumps(event).encode()
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def close(self) -> None:
        """Kill whatever still runs."""
        for proc in self.procs.values():
            proc.kill()
            proc.wait(10)


@pytest.fixture
def federation(tmp_path: Path) -> Iterator[Federation]:
    """An empty federation; everything it started is killed at the end."""
    fed = Federation(tmp_path)
    yield fed
    fed.close()


def test_all_seven_federates_run_to_their_end(federation: Federation) -> None:
    """Two minutes of the whole federation, as fast as it goes: every federate
    ends by itself with exit code 0."""
    names = list(json.loads(federation.config.read_text(encoding="utf-8"))["federates"])
    federation.broker(len(names))
    for name in names:
        federation.federate(name, "--no-realtime", "--duration", "120")
    for name in names:
        assert federation.procs[name].wait(180) == 0, federation.log(name)


def test_an_io_module_reads_the_initial_state_at_its_first_step(
    federation: Federation,
) -> None:
    """The first values reach a field device before its first step. HELICS's own
    defaults used to: true for a boolean (every CO2 tier, the horn, and the
    purge fans at bas-vent) and -1e49 for a number, for a whole period of the
    publisher, 10 s here."""
    doc = json.loads(federation.config.read_text(encoding="utf-8"))
    doc["federates"]["building"]["period_s"] = 10.0
    federation.config.write_text(json.dumps(doc), encoding="utf-8")
    keys = {
        p["key"]: p["type"]
        for p in doc["federates"]["building"]["publications"]
        if p.get("device") == "bas-vent" and p["type"] in ("boolean", "double")
    }
    federation.broker(2)
    federation.federate("building")
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            IO_MODULE,
            f"127.0.0.1:{federation.port}",
            json.dumps(keys),
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=True,
    )
    values = json.loads(probe.stdout.splitlines()[-1])
    assert values["building/bas-vent.co2_tier_3"] is False
    assert values["building/bas-vent.purge_fan_1_status"] is False
    assert 300.0 < values["building/bas-vent.co2_1_ppm"] < 2000.0
    assert all(value > -1e9 for value in values.values())


def test_sigterm_leaves_the_federation_and_ends_a_waiting_federate(
    federation: Federation,
) -> None:
    """``systemctl stop``: a running federate disconnects and exits with 0, so
    the others keep their pace; one that still waits for the federation to form
    ends at once, although that wait is a call into C."""
    federation.broker(2)
    federation.federate("utilities")
    wait_for(
        lambda: "utilities" in federation.log("broker"), 60, "federate at the broker"
    )
    time.sleep(1.0)
    federation.procs["utilities"].send_signal(signal.SIGTERM)
    assert federation.procs["utilities"].wait(10) == -signal.SIGTERM

    federation.procs["broker"].kill()
    federation.procs["broker"].wait(10)
    federation.port = free_port()
    federation.broker(2)
    federation.federate("utilities")
    federation.federate("cellar")
    federation.wait_executing(["utilities", "cellar"])
    time.sleep(3.0)
    federation.procs["utilities"].send_signal(signal.SIGTERM)
    assert federation.procs["utilities"].wait(20) == 0, federation.log("utilities")
    forced = federation.log("cellar").count("forced Granted Time")
    time.sleep(6.0)
    assert federation.procs["cellar"].poll() is None
    # One more can come from the step in which utilities left.
    assert federation.log("cellar").count("forced Granted Time") <= forced + 1


def test_a_lost_federate_shows_in_health_and_is_not_let_back_in(
    federation: Federation,
) -> None:
    """In real-time mode the federates go on without one that has left, on the last
    values they received. ``/health`` names it, and an event for it is refused.
    HELICS 3.6.1 lets nobody join a running federation, and the broker takes the
    refused one's goodbye for that of the federate that joined first. When this
    test fails there with a newer HELICS, DESIGN.md 15.9 can change too."""
    names = ["utilities", "weather", "power"]
    federation.only(names)
    federation.broker(len(names))
    federation.federate("utilities")
    wait_for(
        lambda: "registering federate utilities" in federation.log("broker"),
        120,
        "first federate",
    )
    for name in names[1:]:
        federation.federate(name)
    federation.wait_executing(names)
    wait_for(lambda: federation.health()["status"] == "ok", 40, "running plant")
    assert federation.post({"event": "utility-breaker", "action": "open"})[0] == 202

    federation.procs["power"].send_signal(signal.SIGTERM)
    health = wait_for(
        lambda: (h := federation.health())["silent"] and h, 40, "silent power"
    )
    assert health["status"] == "degraded" and set(health["silent"]) == {"power"}
    assert health["step_age_s"] < 10.0
    code, reply = federation.post({"event": "utility-breaker", "action": "close"})
    assert code == 503 and re.search(
        r"power federate has sent nothing for \d+ s", reply["error"]
    )
    assert federation.post({"event": "chiller-fault"})[0] == 202
    assert federation.procs["utilities"].poll() is None

    federation.federate("power", log="power-again")
    assert federation.procs["power-again"].wait(60) == EXIT_NO_REJOIN
    assert "already in initialization mode" in federation.log("power-again")
    assert federation.procs["utilities"].wait(60) == EXIT_NO_REJOIN


def test_a_federate_lost_while_the_federation_forms_does_not_retry(federation: Federation) -> None:
    """The broker keeps the place of a federate that died before the federation ran,
    and refuses the next one of that name. That ended with exit status 1, so its unit
    tried again every 5 s for ever, and nothing said that the federation could not form
    any more. The restart of DESIGN.md 15.9 forms it: all of them stop, and start again
    on a new broker."""
    names = ["utilities", "weather", "power"]
    federation.only(names)
    federation.broker(len(names))
    for name in names[:2]:
        federation.federate(name)
        wait_for(
            lambda n=name: f"registering federate {n}" in federation.log("broker"), 120, name
        )
    federation.procs["weather"].kill()
    federation.procs["weather"].wait(10)
    federation.federate("weather", log="weather-again")
    assert federation.procs["weather-again"].wait(60) == EXIT_NO_REJOIN
    said = federation.log("weather-again")
    assert "duplicate federate name detected" in said
    assert "only a restart of the whole federation helps" in said
    federation.federate("power")
    time.sleep(10.0)
    for name in ("utilities", "power"):
        assert "federate executing" not in federation.log(name), name
        federation.procs[name].send_signal(signal.SIGTERM)
        federation.procs[name].wait(10)
    federation.procs["broker"].kill()
    federation.procs["broker"].wait(10)
    federation.port = free_port()
    federation.broker(len(names))
    for name in names:
        federation.federate(name)
    federation.wait_executing(names)


def test_a_lost_broker_shows_in_health(federation: Federation) -> None:
    """The federates go on without it, each alone."""
    names = ["weather", "utilities"]
    federation.only(names)
    federation.broker(len(names))
    for name in names:
        federation.federate(name)
    federation.wait_executing(names)
    wait_for(lambda: federation.health()["status"] == "ok", 40, "running plant")
    federation.procs["broker"].kill()
    health = wait_for(
        lambda: (h := federation.health())["silent"] and h, 40, "silent utilities"
    )
    assert health["status"] == "degraded" and set(health["silent"]) == {"utilities"}
    assert federation.post({"event": "chiller-fault"})[0] == 503

"""The federates under a real HELICS broker: what only a federation shows.

Every federate and the broker is a process of its own, on a free port, as in the
range. ``helics`` is on PyPI with the broker in its wheel; without it these
tests skip (the ``cm-sim-tests`` hook installs it).
"""

from __future__ import annotations

import json
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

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
#: What an ot-sim I/O module does at its start: subscribe, step at 1 s, and pass on
#: whatever the inputs hold, updated or not.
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
    """A free TCP port that has a free one after it (the broker takes both)."""
    while True:
        with socket.socket() as first, socket.socket() as second:
            first.bind(("127.0.0.1", 0))
            port: int = first.getsockname()[1]
            try:
                second.bind(("127.0.0.1", port + 1))
            except (OSError, OverflowError):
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
    config: Path
    procs: dict[str, subprocess.Popen[bytes]]

    def __init__(self, home: Path) -> None:
        self.home = home
        self.port = free_port()
        self.procs = {}
        api_port = free_port()
        doc = json.loads(FULL.read_text(encoding="utf-8"))
        doc["ground_truth"] = None
        doc["federates"]["weather"]["sim"]["event_api_port"] = api_port
        self.config = home / "helics.json"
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
                60,
                f"executing {name}",
            )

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

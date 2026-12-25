"""How ot-sim's I/O module leaves a HELICS federation (DESIGN.md 15.9).

The module is the one of the image: ot-sim at the pinned commit (installed by the
``cm-bacnet-tests`` hook), with the patch that ``images/cm-otsim.yml`` applies. A real
broker and two small federates run beside it, each as a process.
"""

from __future__ import annotations

import os
import random
import re
import shutil
import signal
import socket
import subprocess
import sys
import textwrap
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

helics = pytest.importorskip("helics", reason="helics is not installed")
otsim = pytest.importorskip("otsim", reason="ot-sim's Python package is not installed")

ROOT: Path = Path(__file__).resolve().parents[2]
IMAGE: Path = ROOT / "images" / "cm-otsim.yml"
BROKER: Path = Path(helics.__file__).parent / "install" / "bin" / "helics_broker"
#: util.ExitNoRestart of ot-sim's CPU module.
EXIT_NO_RESTART: int = 101
#: helics first, as ot-sim's own import order has it (both bring a libzmq).
IO_MODULE: str = "import helics, sys; from otsim.io.io import main; sys.exit(main())"
#: Publishes the time under its own name and prints what it reads from the other.
PEER: str = """
import sys, helics as h
name, other, port = sys.argv[1:]
fi = h.helicsCreateFederateInfo()
h.helicsFederateInfoSetCoreTypeFromString(fi, "zmq")
h.helicsFederateInfoSetCoreInitString(fi, f"--federates=1 --broker_address=tcp://127.0.0.1:{port}")
h.helicsFederateInfoSetFlagOption(fi, h.HELICS_FLAG_REALTIME, True)
h.helicsFederateInfoSetTimeProperty(fi, h.HELICS_PROPERTY_TIME_PERIOD, 0.5)
fed = h.helicsCreateCombinationFederate(name, fi)
pub = h.helicsFederateRegisterGlobalPublication(fed, name, h.HELICS_DATA_TYPE_DOUBLE, "")
sub = h.helicsFederateRegisterSubscription(fed, other, "")
h.helicsFederateEnterExecutingMode(fed)
t = 0.0
while True:
    t = h.helicsFederateRequestTime(fed, t + 0.5)
    h.helicsPublicationPublishDouble(pub, t)
    if h.helicsInputIsUpdated(sub):
        print(h.helicsInputGetDouble(sub), flush=True)
"""


def free_port() -> int:
    """The first of 16 free TCP ports in a row: the broker takes two, and each
    federate one of the next."""
    while True:
        port = random.randrange(20000, 32000)
        try:
            for used in range(port, port + 16):
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", used))
        except OSError:
            continue
        return port


def wait_for(check: Callable[[], bool], what: str, seconds: float = 40) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, f"no {what} within {seconds:.0f} s"
        time.sleep(0.1)


@pytest.fixture(scope="session")
def patched(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The directory of an ot-sim package with the patch of the image."""
    found = re.search(r"^ *git apply <<'EOF'\n(.*?)^ *EOF$", IMAGE.read_text(encoding="utf-8"), re.DOTALL | re.MULTILINE)
    assert found is not None, "images/cm-otsim.yml applies no patch"
    home = tmp_path_factory.mktemp("otsim")
    python = home / "src" / "python"
    shutil.copytree(Path(otsim.__file__).parent, python / "otsim")
    # A real directory without a repository above it, or git apply skips the files.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(home.parent)}
    subprocess.run(
        ["git", "apply", "-"], cwd=home, env=env, check=True, input=textwrap.dedent(found[1]), text=True
    )
    assert "\nFULL_STATUS_STEPS = 1\n" in (python / "otsim" / "io" / "io.py").read_text(encoding="utf-8")
    return python


class Federation:
    """A broker, the peers ``a`` and ``b``, and the I/O module, with logs in ``home``."""

    def __init__(self, home: Path, python: Path) -> None:
        self.home = home
        self.python = python
        self.port = free_port()
        self.run = home / "run"  # the unit's RuntimeDirectory
        self.run.mkdir()
        self.procs: list[subprocess.Popen[bytes]] = []
        self.config = home / "config.xml"
        self.config.write_text(
            f"""<ot-sim><io name="io">
                 <broker-endpoint>tcp://127.0.0.1:{self.port}</broker-endpoint>
                 <federate-name>rio</federate-name>
                 <subscription><key>a</key><type>double</type><tag>a</tag></subscription>
               </io></ot-sim>""",
            encoding="utf-8",
        )

    def start(self, log: str, *argv: str, **env: str) -> subprocess.Popen[bytes]:
        with (self.home / log).open("wb") as out:
            proc = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, env={**os.environ, **env})
        self.procs.append(proc)
        return proc

    def broker(self, count: int) -> None:
        self.start("broker", str(BROKER), f"-f{count}", f"--port={self.port}", "--ipv4", "--loglevel=connections")

    def peers(self) -> None:
        for name, other in (("a", "b"), ("b", "a")):
            self.start(name, sys.executable, "-c", PEER, name, other, str(self.port))
            # One after the other: the broker drops the first one when it refuses another.
            wait_for(lambda name=name: name in self.log("broker"), f"peer {name}")

    def io(self, log: str = "io") -> subprocess.Popen[bytes]:
        return self.start(
            log,
            *(sys.executable, "-c", IO_MODULE, str(self.config)),
            PYTHONPATH=str(self.python),
            RUNTIME_DIRECTORY=str(self.run),
        )

    def log(self, name: str) -> str:
        path = self.home / name
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

    def values_pass(self) -> None:
        """Both peers read new values of the other one."""
        before = {name: len(self.log(name)) for name in "ab"}
        wait_for(lambda: all(len(self.log(n)) > before[n] + 8 for n in "ab"), "values between the peers", 15)


@pytest.fixture
def federation(tmp_path: Path, patched: Path) -> Iterator[Federation]:
    fed = Federation(tmp_path, patched)
    yield fed
    for proc in reversed(fed.procs):
        proc.kill()
        proc.wait()


def test_sigterm_leaves_the_running_federation(federation: Federation) -> None:
    """Without the goodbye the broker queues for the lost one until it is full, and
    then passes nothing between the others."""
    federation.broker(3)
    federation.peers()
    io = federation.io()
    wait_for(lambda: "entered execution mode" in federation.log("io"), "running federation")
    federation.values_pass()
    assert "got disconnect" not in federation.log("broker")
    io.send_signal(signal.SIGTERM)
    assert io.wait(9) == 0, "the CPU module kills it after 10 s"
    wait_for(lambda: "got disconnect" in federation.log("broker"), "goodbye at the broker", 5)
    federation.values_pass()


def test_sigterm_ends_a_module_that_waits_for_the_others(federation: Federation) -> None:
    federation.broker(2)
    io = federation.io()
    wait_for(lambda: "entering execution mode" in federation.log("io"), "waiting module")
    time.sleep(1)
    io.send_signal(signal.SIGTERM)
    io.wait(9)
    assert not list(federation.run.iterdir()), "it was in no running federation"


def test_a_killed_module_does_not_try_to_join_again(federation: Federation) -> None:
    """HELICS refuses it, and drops the federate that joined first."""
    federation.broker(3)
    federation.peers()
    io = federation.io()
    wait_for(lambda: bool(list(federation.run.iterdir())), "note of the running federation")
    io.kill()
    io.wait()
    again = federation.io("again")
    assert again.wait(20) == EXIT_NO_RESTART
    assert "restart the federation" in federation.log("again")
    federation.values_pass()


def test_a_module_without_a_broker_ends_to_be_started_again(federation: Federation) -> None:
    """The first start: the range's broker may come up after the devices."""
    assert federation.io().wait(60) == 1
    assert not list(federation.run.iterdir())

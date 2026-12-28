"""How ot-sim's I/O module leaves a HELICS federation (DESIGN.md 15.9).

The module is the one of the image: ot-sim at the pinned commit (installed by the
``cm-bacnet-tests`` hook), with the patch that ``images/cm-otsim.yml`` applies. A real
broker and two small federates run beside it, each as a process. One test starts all of
them through ``cm-federation``, as the range does.
"""

from __future__ import annotations

import importlib.util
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


def installed(package: str) -> Path:
    """The directory of a package, without an import: helics and pyzmq each bring a libzmq,
    and tests/bacnet, which the hook runs in this process too, crashes with both loaded."""
    spec = importlib.util.find_spec(package)
    if spec is None or spec.origin is None:
        pytest.skip(f"{package} is not installed", allow_module_level=True)
    return Path(spec.origin).parent


HELICS: Path = installed("helics")
OTSIM: Path = installed("otsim")

ROOT: Path = Path(__file__).resolve().parents[2]
IMAGE: Path = ROOT / "images" / "cm-otsim.yml"
BROKER: Path = HELICS / "install" / "bin" / "helics_broker"
MEMBER: Path = ROOT / "topology" / "phenix-injects" / "sim" / "cm_federation.py"
#: util.ExitNoRestart of ot-sim's CPU module.
EXIT_NO_RESTART: int = 101
#: helics first, as ot-sim's own import order has it (both bring a libzmq).
IO_MODULE: str = "import helics, sys; from otsim.io.io import main; sys.exit(main())"
#: The same module with an error in one of its steps.
BROKEN_MODULE: str = """
import helics, sys
from otsim.io import io
def fail(self, data, ts):
    if ts > 3:
        raise RuntimeError("a step failed")
io.IO.action_subscriptions = fail
sys.exit(io.main())
"""
#: The same module, which prints what it sends to the other modules of the device.
OPEN_MODULE: str = """
import helics, sys
from otsim.io import io
def push(self, topic, env):
    for point in env["contents"].get("measurements", []):
        print("sent", point["tag"], point["value"], flush=True)
io.Pusher.push = push
sys.exit(io.main())
"""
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
        print("value", h.helicsInputGetDouble(sub), flush=True)
"""
#: So many inputs fill the broker's queue for a lost module within seconds.
MANY: int = 160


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
    # phenix drops the blank lines of a build script. A patch that needs them is corrupt.
    script = re.sub(r"\n\s*(?=\n)", "", IMAGE.read_text(encoding="utf-8"))
    found = re.search(
        r"^ *git (apply [^\n]*)<<'EOF'\n(.*?)^ *EOF$", script, re.DOTALL | re.MULTILINE
    )
    assert found is not None, "images/cm-otsim.yml applies no patch"
    home = tmp_path_factory.mktemp("otsim")
    python = home / "src" / "python"
    shutil.copytree(OTSIM, python / "otsim")
    # A real directory without a repository above it, or git apply skips the files.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(home.parent)}
    subprocess.run(
        ["git", *found[1].split(), "-"],
        cwd=home,
        env=env,
        check=True,
        input=textwrap.dedent(found[2]),
        text=True,
    )
    assert "\nFULL_STATUS_STEPS = 1\n" in (python / "otsim" / "io" / "io.py").read_text(
        encoding="utf-8"
    )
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
        self.configure()

    def configure(self, inputs: int = 1) -> None:
        """The module reads the value of peer ``a``, ``inputs`` times."""
        reads = "".join(
            f"<subscription><key>a</key><type>double</type><tag>a{n}</tag></subscription>"
            for n in range(inputs)
        )
        self.config.write_text(
            f"""<ot-sim><io name="io">
                 <broker-endpoint>tcp://127.0.0.1:{self.port}</broker-endpoint>
                 <federate-name>rio</federate-name>
                 {reads}
               </io></ot-sim>""",
            encoding="utf-8",
        )

    def start(self, log: str, *argv: str, **env: str) -> subprocess.Popen[bytes]:
        with (self.home / log).open("wb") as out:
            proc = subprocess.Popen(
                argv, stdout=out, stderr=subprocess.STDOUT, env={**os.environ, **env}
            )
        self.procs.append(proc)
        return proc

    def broker(self, count: int) -> None:
        self.start(
            "broker",
            str(BROKER),
            f"-f{count}",
            f"--port={self.port}",
            "--ipv4",
            "--loglevel=connections",
        )

    def peers(self) -> None:
        # One after the other: the broker drops the first one when it refuses another.
        self.peer("a", "b")
        self.peer("b", "a")

    def peer(self, name: str, other: str) -> None:
        self.start(name, sys.executable, "-c", PEER, name, other, str(self.port))
        wait_for(
            lambda: f"registering federate {name}(" in self.log("broker"),
            f"peer {name}",
        )

    def io(
        self, log: str = "io", program: str = IO_MODULE
    ) -> subprocess.Popen[bytes]:
        return self.start(
            log,
            *(sys.executable, "-c", program, str(self.config)),
            PYTHONPATH=str(self.python),
            RUNTIME_DIRECTORY=str(self.run),
        )

    def log(self, name: str) -> str:
        path = self.home / name
        return (
            path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        )

    def values_pass(self) -> None:
        """Both peers read new values of the other one. (HELICS logs there too.)"""

        def read(name: str) -> int:
            return self.log(name).count("\nvalue ")

        before = {name: read(name) for name in "ab"}
        wait_for(
            lambda: all(read(n) >= before[n] + 3 for n in "ab"),
            "values between the peers",
            10,
        )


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
    federation.configure(MANY)
    federation.broker(3)
    federation.peers()
    io = federation.io()
    wait_for(
        lambda: "entered execution mode" in federation.log("io"), "running federation"
    )
    federation.values_pass()
    assert "got disconnect" not in federation.log("broker")
    io.send_signal(signal.SIGTERM)
    assert io.wait(9) == 0, "the CPU module kills it after 10 s"
    wait_for(
        lambda: "got disconnect" in federation.log("broker"), "goodbye at the broker", 5
    )
    time.sleep(10)  # the queue of a lost one would be full by now: the next test
    federation.values_pass()


def test_a_killed_module_stops_the_values_of_the_others(federation: Federation) -> None:
    """What the goodbye is for, and that ``values_pass`` can tell."""
    federation.configure(MANY)
    federation.broker(3)
    federation.peers()
    io = federation.io()
    wait_for(
        lambda: "entered execution mode" in federation.log("io"), "running federation"
    )
    federation.values_pass()
    io.kill()
    time.sleep(10)
    with pytest.raises(AssertionError, match="no values between the peers"):
        federation.values_pass()


def test_sigterm_ends_a_module_that_waits_for_the_others(
    federation: Federation,
) -> None:
    federation.broker(2)
    io = federation.io()
    wait_for(
        lambda: "entering execution mode" in federation.log("io"), "waiting module"
    )
    time.sleep(1)
    io.send_signal(signal.SIGTERM)
    io.wait(9)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGKILL])
def test_a_module_that_ends_before_the_federation_runs_does_not_join_again(
    federation: Federation, sig: signal.Signals
) -> None:
    """The broker knows its name already. The CPU module tried until the federation
    ran, and then the refused try cost the federate that had joined first."""
    federation.broker(3)
    federation.peer("a", "b")
    io = federation.io()
    wait_for(
        lambda: "entering execution mode" in federation.log("io"), "waiting module"
    )
    io.send_signal(sig)
    io.wait(9)
    assert federation.io("again").wait(20) == EXIT_NO_RESTART
    federation.peer("b", "a")
    federation.values_pass()


def test_a_killed_module_does_not_try_to_join_again(federation: Federation) -> None:
    """HELICS refuses it, and drops the federate that joined first."""
    federation.broker(3)
    federation.peers()
    io = federation.io()
    wait_for(
        lambda: "entered execution mode" in federation.log("io"), "running federation"
    )
    io.kill()
    io.wait()
    again = federation.io("again")
    assert again.wait(20) == EXIT_NO_RESTART
    assert "restart the federation" in federation.log("again")
    federation.values_pass()


def test_a_killed_module_comes_back_in_the_next_federation(
    federation: Federation,
) -> None:
    """The CPU module starts ``cm-federation`` in place of the I/O module, and that one
    knows that the note about the last federation does not count for the next."""
    spec = importlib.util.spec_from_file_location("cm_federation", MEMBER)
    assert spec is not None and spec.loader is not None
    program = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(program)
    cm = (sys.executable, "-I", str(MEMBER), "--port", str(free_port()))
    member = (*cm, "member", "--coordinator", "127.0.0.1")
    port = str(federation.port)
    state = str(federation.home / "state.json")
    env = {
        "PYTHONPATH": str(federation.python),
        "RUNTIME_DIRECTORY": str(federation.run),
    }

    def runs(times: int) -> bool:
        return federation.log("io").count("entered execution mode") == times

    federation.broker(3)
    federation.start(
        "coordinator", *cm, "serve", "--broker-port", port, "--state", state
    )
    try:
        for name, other in ("ab", "ba"):
            peer = (sys.executable, "-c", PEER, name, other, port)
            federation.start(name, *member, name, "--", *peer)
        module = (sys.executable, "-c", IO_MODULE, str(federation.config))
        io = federation.start("io", *member, "rio", "--", *module, **env)
        wait_for(lambda: runs(1), "running federation")
        assert (federation.run / "joined-federation").exists()
        federation.values_pass()
        children = Path(f"/proc/{io.pid}/task/{io.pid}/children").read_text()
        os.kill(int(children.split()[0]), signal.SIGKILL)
        wait_for(lambda: runs(2), "next federation", 60)
        federation.values_pass()
        assert "restart the federation" not in federation.log("io")
        assert io.poll() is None
    finally:
        # The coordinator's broker outlives it, as in the range.
        if (broker := program.listener(federation.port)) is not None:
            os.kill(broker, signal.SIGKILL)


def test_a_module_whose_federate_failed_ends(federation: Federation) -> None:
    """ot-sim keeps the process, without its federate. Nobody would see that the device is
    lost, and ``cm-federation`` starts only what has ended."""
    federation.configure(MANY)
    federation.broker(3)
    federation.peers()
    io = federation.io(program=BROKEN_MODULE)
    assert io.wait(60) == 1
    assert "a step failed" in federation.log("io")
    time.sleep(10)  # it took its leave: the queue of a lost one would be full by now
    federation.values_pass()


def test_a_value_that_nobody_publishes_does_not_reach_the_device(
    federation: Federation,
) -> None:
    """A federation that formed without the VM of a federate. HELICS reads true and -1e49
    for the values of that one, and the device has to keep the last ones it got."""
    gone = "".join(
        f"<subscription><key>gone/{typ}</key><type>{typ}</type><tag>{typ}</tag></subscription>"
        for typ in ("boolean", "double")
    )
    config = federation.config.read_text(encoding="utf-8")
    federation.config.write_text(config.replace("</io>", f"{gone}</io>"), encoding="utf-8")
    federation.broker(3)
    federation.peers()
    federation.io(program=OPEN_MODULE)
    wait_for(lambda: federation.log("io").count("sent a0 ") >= 3, "values at the device")
    said = federation.log("io").splitlines()
    assert {line.split()[1] for line in said if line.startswith("sent ")} == {"a0"}
    assert "-1e+49" not in federation.log("io")


def test_a_module_without_a_broker_ends_to_be_started_again(
    federation: Federation,
) -> None:
    """The first start: the range's broker may come up after the devices."""
    assert federation.io().wait(60) == 1
    assert not list(federation.run.iterdir())

"""Where frames come from.

- :class:`SimctlSource` (the range): polls the sim-ctl event API's
  ``GET /api/v1/state`` on ``127.0.0.1`` and builds a frame whenever the
  snapshot's ``seq`` moves. It never writes to the API. When the API stops
  answering, the snapshot stops advancing, or a federate stops publishing, the
  last frame is re-sent marked ``stale`` with the reason, so the page greys out
  and says why instead of looking healthy. Before the simulation's first step
  there is no frame.
- :class:`LocalSource` (offline): runs every federate in-process with the
  offline harness (``cherrymountain_sim.local``, no HELICS), paced against the
  wall clock, and plays a scripted :mod:`~cherrymountain_viz.scenarios`
  scenario. Its frames carry an operator view (the published field values,
  which a scenario can freeze to stand in for a replay attack on the HMI). Used
  for development, the screenshots, and the browser test.
- :class:`StaticSource`: one fixed frame, for tests.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, Field

from cherrymountain_viz.frame import (
    Frame,
    Hold,
    OperatorView,
    Value,
    build_frame,
    operator_from_values,
)
from cherrymountain_viz.scenarios import SCENARIOS, Step

if TYPE_CHECKING:
    from cherrymountain_sim.local import LocalFederation

LOG: logging.Logger = logging.getLogger("cherrymountain_viz.sources")
#: A snapshot older than this (wall seconds) is stale: the federate steps every
#: second, so a few missed steps mean it stopped.
STALE_AFTER_S: float = 5.0
#: What a frame's ``problem`` says when the snapshot stops advancing.
STOPPED: str = "the simulation snapshot has stopped advancing"
NOT_STARTED: str = "the simulation has not started: sim-ctl's snapshot is still empty"


class Source(Protocol):
    """Anything that can produce the latest frame."""

    def frame(self) -> Frame | None:
        """The latest frame, or None before the first one."""
        ...

    def health(self) -> str | None:
        """Why the source cannot be trusted now (it stopped, it cannot reach
        its data), or None while it is healthy."""
        ...


class StateSnapshot(BaseModel):
    """``GET /api/v1/state`` (``cherrymountain_sim.simctl.State``)."""

    seq: int = 0
    t_s: float = 0.0
    sim_time: str | None = None
    wall_time: float = 0.0
    variant: str = ""
    #: Federates that stopped publishing: their values are the last ones they sent.
    silent: list[str] = Field(default_factory=list)
    values: dict[str, float | bool | str] = Field(default_factory=dict)


def load_buses(helics_json: Path | None) -> dict[str, str]:
    """Load name -> bus, from the power federate's ``loads`` in plantgen's
    helics.json (the power scene draws each load on its bus)."""
    if helics_json is None or not helics_json.is_file():
        return {}
    doc = json.loads(helics_json.read_text(encoding="utf-8"))
    loads = doc.get("federates", {}).get("power", {}).get("loads", [])
    return {str(ld["name"]): str(ld["bus"]) for ld in loads}


def has_power(helics_json: Path | None) -> bool:
    """Whether the plant has a power system of its own: a power federate in its
    helics.json. The snapshot cannot say it, because it can lack a value of a
    federate that runs. Without the file nobody knows, and the page keeps its scene."""
    if helics_json is None or not helics_json.is_file():
        return True
    doc = json.loads(helics_json.read_text(encoding="utf-8"))
    return "power" in doc.get("federates", {})


def site_name(helics_json: Path | None) -> str | None:
    """The site's name in its helics.json. A variant that is one brewery alone has none."""
    if helics_json is None or not helics_json.is_file():
        return None
    name: str | None = json.loads(helics_json.read_text(encoding="utf-8")).get("site_name")
    return name


class StaticSource:
    """Always the same frame."""

    fixed: Frame

    def __init__(self, fixed: Frame) -> None:
        self.fixed = fixed

    def frame(self) -> Frame:
        """The fixed frame."""
        return self.fixed

    def health(self) -> str | None:
        """Always healthy (a stale fixed frame says so itself)."""
        return None


class SimctlSource(threading.Thread):
    """Polls the sim-ctl snapshot in its own thread."""

    url: str
    poll_s: float
    timeout_s: float
    buses: dict[str, str]
    power: bool
    site: str | None
    latest: Frame | None
    last_seq: int
    last_change: float
    last_ok: float
    last_error: str | None
    #: The event API answers, but the simulation has not taken a step.
    not_started: bool
    hold: Hold
    lock: threading.Lock
    stop: threading.Event

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8081",
        *,
        poll_s: float = 0.5,
        timeout_s: float = 2.0,
        buses: Mapping[str, str] | None = None,
        power: bool = True,
        site: str | None = None,
    ) -> None:
        super().__init__(name="simctl-poll", daemon=True)
        self.url = base_url.rstrip("/") + "/api/v1/state"
        self.poll_s = poll_s
        self.timeout_s = timeout_s
        self.buses = dict(buses or {})
        self.power = power
        self.site = site
        self.latest = None
        self.last_seq = -1
        self.last_change = 0.0
        self.last_ok = time.time()
        self.last_error = None
        self.not_started = False
        self.hold = Hold()
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def fetch(self) -> StateSnapshot:
        """One GET of the snapshot."""
        with urllib.request.urlopen(self.url, timeout=self.timeout_s) as resp:  # noqa: S310 - fixed local URL
            return StateSnapshot.model_validate_json(resp.read())

    def poll_once(self) -> None:
        """Fetch, and publish a new frame (or mark the last one stale)."""
        now = time.time()
        try:
            snap = self.fetch()
        except Exception as exc:  # noqa: BLE001 - any failure: stale, retry
            # URLError, a timeout, http.client.IncompleteRead, a bad document...
            self.last_error = f"{type(exc).__name__}: {exc}"
            LOG.debug("snapshot fetch failed: %s", self.last_error)
            self._mark_stale(self._unreachable())
            return
        self.last_ok = now
        self.last_error = None
        # The weather federate serves its API before the federation starts, with
        # an empty state that no step has stamped yet.
        self.not_started = snap.wall_time <= 0
        if self.not_started:
            self._mark_stale(NOT_STARTED)
            return
        if snap.seq != self.last_seq:
            self.last_seq = snap.seq
            self.last_change = now
            problem = STOPPED if now - snap.wall_time > STALE_AFTER_S else None
            if snap.silent:
                problem = (
                    f"no new values from {', '.join(snap.silent)}: these are the last ones. "
                    "If that lasts, restart the federation"
                )
            frame = build_frame(
                snap.values,
                seq=snap.seq,
                source="sim-ctl",
                variant=snap.variant,
                site_name=self.site,
                sim_t_s=snap.t_s,
                sim_time=snap.sim_time,
                sampled_wall_ms=snap.wall_time * 1000.0,
                load_buses=self.buses,
                has_power=self.power,
                stale=problem is not None,
                problem=problem,
                hold=self.hold,
                notes=["Operator view: not connected in the range yet (FUXA beside this window)"],
            )
            with self.lock:
                self.latest = frame
        elif now - self.last_change > STALE_AFTER_S:
            self._mark_stale(STOPPED)

    def _unreachable(self) -> str:
        return f"sim-ctl snapshot unreachable: {self.last_error}"

    def _mark_stale(self, problem: str) -> None:
        with self.lock:
            if self.latest is not None and self.latest.problem != problem:
                self.latest = self.latest.model_copy(update={"stale": True, "problem": problem})

    def frame(self) -> Frame | None:
        """The latest frame."""
        with self.lock:
            return self.latest

    def health(self) -> str | None:
        """The poller stopped, sim-ctl has not answered for a while, or the
        simulation has not started."""
        if self.ident is not None and not self.is_alive():
            return "the sim-ctl poller stopped"
        if self.last_error and time.time() - self.last_ok > STALE_AFTER_S:
            return self._unreachable()
        return NOT_STARTED if self.not_started else None

    def run(self) -> None:
        """Poll until stopped. Nothing but stop() ends the loop: an error in a
        poll is logged, the last frame goes stale, and the next poll retries."""
        while not self.stop.is_set():
            try:
                self.poll_once()
            except Exception as exc:  # noqa: BLE001 - keep polling
                self.last_error = f"{type(exc).__name__}: {exc}"
                LOG.exception("snapshot poll failed")
                self._mark_stale(self._unreachable())
            self.stop.wait(self.poll_s)


class LocalSource(threading.Thread):
    """The offline harness, paced against the wall clock in its own thread."""

    fed: LocalFederation
    speed: float
    steps: list[Step]
    notes: list[str]
    frozen: OperatorView | None
    buses: dict[str, str]
    site: str | None
    hold: Hold
    latest: Frame | None
    seq: int
    lock: threading.Lock
    stop: threading.Event

    def __init__(
        self,
        config: Path,
        *,
        speed: float = 1.0,
        scenario: str = "none",
        fast_forward_s: float = 0.0,
        scenario_at_s: float = 0.0,
    ) -> None:
        """``scenario_at_s`` shifts the scenario's steps later (an outage at
        midday instead of at the 04:30 start)."""
        super().__init__(name="local-federation", daemon=True)
        # The simulation is an optional dependency: the range's cm-viz reads
        # sim-ctl and does not need it.
        from cherrymountain_sim.federate import HelicsConfig  # noqa: PLC0415
        from cherrymountain_sim.local import LocalFederation  # noqa: PLC0415

        self.fed = LocalFederation(HelicsConfig.load(config))
        self.speed = speed
        self.steps = sorted(
            (s.model_copy(update={"at_s": s.at_s + scenario_at_s}) for s in SCENARIOS[scenario]),
            key=lambda s: s.at_s,
        )
        self.notes = []
        self.frozen = None
        self.buses = load_buses(config)
        self.site = site_name(config)
        self.hold = Hold()
        self.latest = None
        self.seq = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.advance_to(fast_forward_s)
        self.publish()

    def _apply(self, step: Step) -> None:
        """Apply one scenario step; a repeating step queues its next run and
        is noted only the first time."""
        from cherrymountain_sim.federate import ScenarioEvent  # noqa: PLC0415

        if step.every_s:
            again = step.model_copy(update={"at_s": step.at_s + step.every_s})
            self.steps = sorted([*self.steps, again], key=lambda s: s.at_s)
        if not any(n.endswith(step.note) for n in self.notes):
            LOG.info("t=%.0f s: %s", self.fed.t, step.note)
            self.notes.append(f"t={self.fed.t:.0f}s {step.note}")
        match step.kind:
            case "event":
                event = ScenarioEvent.model_validate(step.payload)
                if not self.fed.feds[step.federate].dispatch_event(event):
                    raise RuntimeError(f"{step.federate} rejected {step.payload}")
            case "write":
                if not self.fed.feds[step.federate].handle_message(json.dumps(step.payload)):
                    raise RuntimeError(f"{step.federate} rejected {step.payload}")
            case "freeze-hmi":
                self.frozen = operator_from_values(self.values(), "HMI (replayed)", frozen=True)

    def values(self) -> dict[str, Value]:
        """Every published value, as the weather federate's snapshot holds them."""
        return dict(self.fed.values)

    def advance_to(self, t_s: float) -> None:
        """Step the federation to ``t_s`` federate seconds, applying due steps."""
        while self.fed.t < t_s:
            while self.steps and self.steps[0].at_s <= self.fed.t:
                self._apply(self.steps.pop(0))
            self.fed.step(1.0)

    def publish(self) -> None:
        """Build the frame for the current state."""
        self.seq += 1
        values = self.values()
        operator = self.frozen or operator_from_values(values, "HMI (field values)")
        weather = self.fed.feds.get("weather")
        frame = build_frame(
            values,
            seq=self.seq,
            source="offline harness",
            variant=self.fed.config.variant,
            site_name=self.site,
            sim_t_s=self.fed.t,
            sim_time=weather.clock.at(self.fed.t).isoformat() if weather else None,
            sampled_wall_ms=time.time() * 1000.0,
            load_buses=self.buses,
            has_power="power" in self.fed.feds,
            operator=operator,
            speed=self.speed,
            hold=self.hold,
            notes=self.notes[-5:],
        )
        with self.lock:
            self.latest = frame

    def frame(self) -> Frame | None:
        """The latest frame."""
        with self.lock:
            return self.latest

    def health(self) -> str | None:
        """The offline federation stopped (a scenario step failed)."""
        if self.ident is not None and not self.is_alive():
            return "the offline federation stopped"
        return None

    def run(self) -> None:
        """Step the federation to keep pace with the wall clock."""
        t0_wall = time.monotonic()
        t0_sim = self.fed.t
        while not self.stop.is_set():
            target = t0_sim + (time.monotonic() - t0_wall) * self.speed
            if self.fed.t + 1.0 <= target:
                self.advance_to(math.floor(target))
                self.publish()
            self.stop.wait(0.02)

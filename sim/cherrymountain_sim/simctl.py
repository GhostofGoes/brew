"""The sim-ctl event API (DESIGN.md §9.5).

A small HTTP API on sim-ctl through which the SCORCH ``plantevent`` component
and the ``cherrymountain`` app inject scenario events and read plant KPIs.
The contract is the one ``apps/cherrymountain_apps/simctl.py`` documents::

    GET  /api/v1/health   -> 200 {"status": "ok" | "starting" | "stalled" | "degraded", ...}
    POST /api/v1/events   {"event": <kind>, ...parameters} -> 202 JSON, 400 for an event
                          it cannot use, 503 when the federate it is for has gone silent
    POST /events          the same (short form)
    GET  /api/v1/events   -> 200 {"events": [...]} (accepted events, oldest first)
    GET  /api/v1/kpis     -> 200 plant KPIs
    GET  /api/v1/state    -> 200 the ground-truth snapshot (read only; see State)

The server runs in a thread of the weather federate (which runs on sim-ctl).
Accepted events go into a queue; the federate drains it every step and
forwards each event to the federate that owns it as an endpoint message
``{"event": {"type": ..., "params": ..., "id": ...}}``. The KPIs and the state
are snapshots the federate builds every step from its subscriptions and
hands over whole, so a slow client never holds up the federate.

The state is ground truth for the white cell's 3D view (``cm-viz``, DESIGN.md
§15.10): every key the weather federate subscribes to, plus its own outputs.
It must not reach trainees, which is one more reason the server binds
``127.0.0.1``.

The server binds ``127.0.0.1`` by default: phenix's autotunnel forwards the
guest port from ``127.0.0.1`` (DESIGN.md §15.3), and MGMT is not an exercise
network. Its port is not 8080, because the HELICS root broker that phenix's
helics app starts on the same host has its web server there, on every
interface.
"""

from __future__ import annotations

import json
import logging
import queue
import re
import threading
import time
import uuid
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

LOG: logging.Logger = logging.getLogger("cherrymountain_sim.simctl")
API: str = "/api/v1"
DEFAULT_PORT: int = 8081
#: Event kind -> the federate that applies it.
EVENT_TARGETS: dict[str, str] = {
    "start-batch": "brewhouse",
    "withdraw-batch": "brewhouse",
    "utility-breaker": "power",
    "genset-exercise": "power",
    "chiller-fault": "utilities",
    "co2-release": "cellar",
    "spunding-fault": "cellar",
    "jam": "packaging",
    "weather-step": "weather",
    "cip-panel": "utilities",
    "co2-leak": "building",
    "gas-detection": "building",
    "purge-fans": "building",
    "refrigerant-leak": "utilities",
    "bess-thermal": "power",
}
#: Event kind -> the parameters it takes.
EVENT_PARAMS: dict[str, frozenset[str]] = {
    "start-batch": frozenset({"recipe", "brews", "batch_id"}),
    "withdraw-batch": frozenset({"batch_id"}),
    "utility-breaker": frozenset({"action"}),
    "genset-exercise": frozenset({"action", "load_bank_kw", "duration"}),
    "chiller-fault": frozenset({"action", "compressor"}),
    "co2-release": frozenset({"fv", "rate", "duration"}),
    "spunding-fault": frozenset({"fv", "action", "psig"}),
    "jam": frozenset({"machine", "duration"}),
    "weather-step": frozenset({"delta_f", "duration"}),
    "cip-panel": frozenset({"circuit"}),
    "co2-leak": frozenset({"zone", "rate", "duration"}),
    "gas-detection": frozenset({"action"}),
    "purge-fans": frozenset({"action"}),
    "refrigerant-leak": frozenset({"action", "rate"}),
    "bess-thermal": frozenset({"action"}),
}
#: Every kind also takes ``source``: who sent the event (``luanti:<player>``, for
#: example), kept with it in the history. The plant does not use it.
SOURCE_MAX: int = 64
#: The circuits of the CIP panel (utilities.CIP_ROUTES) and "none".
CIP_CIRCUITS: tuple[str, ...] = (
    "bh",
    "fv101",
    "fv102",
    "fv103",
    "fv104",
    "bbt201",
    "bbt202",
    "none",
)
#: What a gas-detection event does to the panel or to its standby battery.
GAS_DETECTION_ACTIONS: tuple[str, ...] = (
    "fail",
    "restore",
    "battery-fail",
    "battery-restore",
)
#: The machines a jam can stop (packaging.SPECS), and the two other names the
#: packaging federate takes for the rinser and the filler.
JAM_MACHINES: tuple[str, ...] = (
    "rinser",
    "filler",
    "coder",
    "labeler",
    "packer",
    "kegger",
    "depalletizer",
    "capper",
)
#: The genset's nameplate, the most a load bank may add (DESIGN.md §7.1).
GENSET_RATED_KW: float = 100.0
#: The fermenters a ``spunding-fault`` can name (plant.yaml, DESIGN.md §6.3), as
#: :func:`vessel` gives them.
FERMENTERS: tuple[str, ...] = ("FV101", "FV102", "FV103", "FV104")
#: Highest pressure a stuck spunding valve may hold, psig: three times the 15 psig MAWP.
SPUNDING_FAULT_MAX_PSIG: float = 45.0
#: Most events the history keeps.
HISTORY: int = 500
#: Largest request body accepted, bytes.
MAX_BODY: int = 16 * 1024
#: Longest ``duration`` an event may ask for, seconds (one simulated day at 1x).
MAX_DURATION_S: float = 24 * 3600.0
#: ``GET /health`` reports ``stalled`` when the federate's last step is older
#: than this (it steps every second), wall seconds.
STALLED_AFTER_S: float = 10.0
#: Seconds a client may take to send its request, or to read the reply.
CLIENT_TIMEOUT_S: float = 10.0


class TargetSilentError(RuntimeError):
    """The federate that owns an event has stopped, so the event would be lost."""


def _refuse_constant(name: str) -> float:
    """``NaN`` and ``Infinity`` are Python's extension of JSON: no parameter can
    use one, and a strict client could not read it back from ``GET /events``."""
    raise ValueError(f"{name} is not JSON")


def _check_duration(params: dict[str, Any], kind: str, *, zero_ok: bool = False) -> None:
    """Reject a ``duration`` the target federate cannot use.

    The federates read it with ``float()`` and default it when absent (co2-release
    600 s, jam 300 s, weather-step 0 s, which holds the step), so a missing key is
    fine. A present one must be a real number (not a bool, NaN, or infinity),
    positive (zero too for weather-step), and at most :data:`MAX_DURATION_S`.
    """
    if "duration" not in params:
        return
    value = params["duration"]
    low = "0 or more" if zero_ok else "more than 0"
    # Comparisons only: NaN fails them, and math.isfinite overflows on a huge integer.
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or not (value >= 0 if zero_ok else value > 0)
        or not value <= MAX_DURATION_S
    ):
        raise ValueError(
            f"{kind} duration is a number of seconds, {low} and at most {MAX_DURATION_S:.0f}"
        )


def vessel(name: str) -> str | None:
    """The cellar's unit id (``FV102``) for a vessel as an event names it
    (``FV-102``, ``fv102``), or None for a name that cannot be a vessel."""
    unit = name.upper().replace("-", "")
    return unit if re.fullmatch(r"(FV|BBT)\d{3}", unit) else None


class EventRequest(BaseModel):
    """``POST /events`` body: the kind and its parameters (plantevent README)."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    event: str

    @model_validator(mode="after")
    def _check(self) -> EventRequest:
        if self.event not in EVENT_TARGETS:
            raise ValueError(
                f"unknown event {self.event!r}; know {sorted(EVENT_TARGETS)}"
            )
        p = self.params
        takes = EVENT_PARAMS[self.event] | {"source"}
        if "source" in p and (not isinstance(p["source"], str) or not 0 < len(p["source"]) <= SOURCE_MAX):
            raise ValueError(f"source is a name of 1 to {SOURCE_MAX} characters")
        if unknown := sorted(set(p) - takes):
            raise ValueError(
                f"{self.event} does not take {', '.join(unknown)}; it takes {', '.join(sorted(takes))}"
            )
        match self.event:
            case "utility-breaker":
                if p.get("action") not in ("open", "close"):
                    raise ValueError("utility-breaker needs action: open or close")
            case "genset-exercise":
                if p.get("action", "start") not in ("start", "stop"):
                    raise ValueError("genset-exercise action is start or stop")
                bank = p.get("load_bank_kw", 0)
                if (
                    not isinstance(bank, int | float)
                    or isinstance(bank, bool)
                    or not 0 <= bank <= GENSET_RATED_KW
                ):
                    raise ValueError(
                        f"genset-exercise load_bank_kw is 0 to {GENSET_RATED_KW:.0f}"
                    )
                _check_duration(p, "genset-exercise")
            case "weather-step":
                delta = p.get("delta_f")
                if (
                    not isinstance(delta, int | float)
                    or isinstance(delta, bool)
                    or not -60 <= delta <= 60
                ):
                    raise ValueError("weather-step needs delta_f between -60 and 60")
                _check_duration(p, "weather-step", zero_ok=True)
            case "co2-release":
                # Which vessels exist depends on the variant: EventApi.accept.
                if not isinstance(p.get("fv"), str) or not vessel(p["fv"]):
                    raise ValueError("co2-release needs fv (for example FV-102)")
                if p.get("rate", "high") not in ("low", "medium", "high"):
                    raise ValueError("co2-release rate is low, medium, or high")
                _check_duration(p, "co2-release")
            case "co2-leak":
                if p.get("zone") not in ("tank", "filler", "draft"):
                    raise ValueError("co2-leak needs zone: tank, filler, or draft")
                if p.get("rate", "high") not in ("low", "medium", "high"):
                    raise ValueError("co2-leak rate is low, medium, or high")
                _check_duration(p, "co2-leak")
            case "spunding-fault":
                if not isinstance(p.get("fv"), str) or vessel(p["fv"]) not in FERMENTERS:
                    raise ValueError(f"spunding-fault needs fv: one of {', '.join(FERMENTERS)}")
                if p.get("action", "fail") not in ("fail", "clear"):
                    raise ValueError("spunding-fault action is fail or clear")
                psig = p.get("psig", 30)
                if (
                    not isinstance(psig, int | float)
                    or isinstance(psig, bool)
                    or not 0 <= psig <= SPUNDING_FAULT_MAX_PSIG
                ):
                    raise ValueError(
                        f"spunding-fault psig is 0 to {SPUNDING_FAULT_MAX_PSIG:.0f}"
                    )
            case "purge-fans":
                if p.get("action") not in ("on", "off", "auto"):
                    raise ValueError("purge-fans needs action: on, off, or auto")
            case "gas-detection":
                if p.get("action", "fail") not in GAS_DETECTION_ACTIONS:
                    raise ValueError(
                        f"gas-detection action is one of {', '.join(GAS_DETECTION_ACTIONS)}"
                    )
            case "refrigerant-leak":
                if p.get("action", "leak") not in ("leak", "repair", "recharge"):
                    raise ValueError("refrigerant-leak action is leak, repair, or recharge")
                if p.get("rate", "medium") not in ("low", "medium", "high"):
                    raise ValueError("refrigerant-leak rate is low, medium, or high")
            case "bess-thermal":
                if p.get("action", "start") not in ("start", "clear"):
                    raise ValueError("bess-thermal action is start or clear")
            case "jam":
                if p.get("machine", "labeler") not in JAM_MACHINES:
                    raise ValueError(f"jam machine is one of {', '.join(JAM_MACHINES)}")
                _check_duration(p, "jam")
            case "cip-panel":
                circuit = p.get("circuit", "none")
                if (
                    not isinstance(circuit, str)
                    or circuit.lower().replace("-", "") not in CIP_CIRCUITS
                ):
                    raise ValueError(
                        f"cip-panel circuit is one of {', '.join(CIP_CIRCUITS)}"
                    )
            case "chiller-fault":
                if p.get("action", "fail") not in ("fail", "clear"):
                    raise ValueError("chiller-fault action is fail or clear")
                if p.get("compressor", 1) not in (1, 2):
                    raise ValueError("chiller-fault compressor is 1 or 2 (two stages)")
            case "start-batch":
                if p.get("recipe", "fire-of-the-phenix") != "fire-of-the-phenix":
                    raise ValueError("start-batch recipe must be fire-of-the-phenix")
                brews = p.get("brews", 2)
                if not isinstance(brews, int) or isinstance(brews, bool) or not 1 <= brews <= 4:
                    raise ValueError("start-batch brews is an integer from 1 to 4")
                if not isinstance(p.get("batch_id", ""), str):
                    raise ValueError("start-batch batch_id is a string")
            case "withdraw-batch":
                # Without an id it would also take the brews of the plant's own schedule.
                if not isinstance(p.get("batch_id"), str) or not p["batch_id"]:
                    raise ValueError("withdraw-batch needs the batch_id of the start-batch event")
            case _:
                pass
        return self

    @property
    def params(self) -> dict[str, Any]:
        """Every field except ``event``."""
        return dict(self.model_extra or {})


class AcceptedEvent(BaseModel):
    """An event the API accepted."""

    id: str
    event: str
    params: dict[str, Any] = Field(default_factory=dict)
    target: str
    received: str  # simulated time when the API received it


class Kpis(BaseModel):
    """``GET /api/v1/kpis`` reply (the app's ``SimKpis``).

    None is a figure that nobody in this plant publishes: a site without a power
    federate has no meter, and 0 kWh would say that it uses no energy. Every figure
    is None until the first step."""

    sim_time: str | None = None
    batches_completed: int | None = None
    batches_in_progress: int | None = None
    bottles_packaged: int | None = None
    kegs_packaged: int | None = None
    energy_kwh: float | None = None
    demand_kw: float | None = None
    peak_demand_kw: float | None = None
    # Compliance figures (DESIGN.md §18A); the full records are in ground truth.
    ttb_bbl_packaged: float | None = None
    fill_mean_floz: float | None = None
    fill_under_mav_rejects: int | None = None
    wastewater_inhibit_events: int | None = None
    cip_runs_verified: int | None = None
    cip_runs_unverified: int | None = None
    genset_hours_year: float | None = None
    genset_test_hours_year: float | None = None


class State(BaseModel):
    """``GET /api/v1/state`` reply: the federation's values as the weather
    federate holds them at the end of a step.

    ``values`` maps HELICS keys (``building/cellar.co2_ppm``) to the last value
    received. A subscription carries the publisher's value from the previous
    step (DESIGN.md §9.2).
    ``seq`` counts the steps, and ``wall_time`` is the wall clock (Unix
    seconds) when the snapshot was taken, so a reader can tell a stalled
    federate from a quiet plant. ``silent`` names the federates that stopped
    publishing: their values are the last ones they sent, however fresh
    ``wall_time`` is.
    """

    seq: int = 0
    t_s: float = 0.0
    sim_time: str | None = None
    wall_time: float = 0.0
    variant: str = ""
    silent: list[str] = Field(default_factory=list)
    values: dict[str, float | bool | str] = Field(default_factory=dict)


class EventApi:
    """State shared between the HTTP threads and the federate."""

    variant: str
    #: The cellar's vessels (``FV102``); empty: any that looks like one.
    vessels: frozenset[str]
    #: The federates of this plant; empty: any.
    federates: frozenset[str]
    pending: queue.Queue[AcceptedEvent]
    history: list[AcceptedEvent]
    kpis: Kpis
    state: State
    sim_time: str | None
    #: Wall clock (Unix seconds) of the federate's last step, None before the first.
    stepped_wall: float | None
    #: Federates that stopped publishing -> seconds since their last value.
    silent: dict[str, float]
    lock: threading.Lock
    server: ThreadingHTTPServer | None
    thread: threading.Thread | None

    def __init__(
        self,
        variant: str = "",
        vessels: frozenset[str] = frozenset(),
        history: Sequence[AcceptedEvent] = (),
        pending: Sequence[AcceptedEvent] = (),
        federates: frozenset[str] = frozenset(),
    ) -> None:
        self.variant = variant
        self.vessels = vessels
        self.federates = federates
        self.pending = queue.Queue()
        for event in pending:
            self.pending.put(event)
        self.history = list(history)
        self.kpis = Kpis()
        self.state = State(variant=variant)
        self.sim_time = None
        self.stepped_wall = None
        self.silent = {}
        self.lock = threading.Lock()
        self.server = None
        self.thread = None

    # -- federate side -----------------------------------------------------------------

    def drain(self) -> list[AcceptedEvent]:
        """Events accepted since the last call."""
        out = []
        while True:
            try:
                out.append(self.pending.get_nowait())
            except queue.Empty:
                return out

    def events(self) -> tuple[list[AcceptedEvent], list[AcceptedEvent]]:
        """The history, and what :meth:`drain` has not taken yet, for a federate that
        goes on in a new process."""
        with self.lock:
            return list(self.history), list(self.pending.queue)

    def update(
        self,
        sim_time: str,
        kpis: Kpis,
        state: State | None = None,
        silent: dict[str, float] | None = None,
    ) -> None:
        """Refresh the clock, the KPI snapshot, the silent federates, and (when
        given) the state."""
        with self.lock:
            self.sim_time = sim_time
            self.stepped_wall = time.time()
            self.kpis = kpis
            self.silent = dict(silent or {})
            if state is not None:
                self.state = state

    # -- HTTP side ---------------------------------------------------------------------

    def accept(self, body: dict[str, Any]) -> AcceptedEvent:
        """Validate and queue an event; raises ValueError when invalid, and
        :class:`TargetSilentError` when its federate has stopped."""
        try:
            req = EventRequest.model_validate(body)
        except ValidationError as exc:
            raise ValueError("; ".join(e["msg"] for e in exc.errors())) from None
        if (
            req.event in ("co2-release", "spunding-fault")
            and self.vessels
            and vessel(req.params["fv"]) not in self.vessels
        ):
            choices = sorted(self.vessels)
            if req.event == "spunding-fault":
                choices = [unit for unit in choices if unit.startswith("FV")]
            raise ValueError(f"{req.event} fv is one of {', '.join(choices)}")
        target = EVENT_TARGETS[req.event]
        if self.federates and target not in self.federates:
            raise ValueError(f"this plant has no {target} federate: {req.event} does nothing here")
        with self.lock:
            if target in self.silent:
                raise TargetSilentError(
                    f"the {target} federate has sent nothing for {self.silent[target]:.0f} s: "
                    f"{req.event} would be lost"
                )
            accepted = AcceptedEvent(
                id=uuid.uuid4().hex[:12],
                event=req.event,
                params=req.params,
                target=target,
                received=self.sim_time or "",
            )
            self.history.append(accepted)
            del self.history[:-HISTORY]
            self.pending.put(accepted)
        LOG.info("event %s %s -> %s", accepted.event, accepted.params, accepted.target)
        return accepted

    def health(self) -> dict[str, Any]:
        """``GET /health`` reply. ``status`` is ``ok`` only while the whole
        federation steps: ``starting`` until this federate's first step (the
        HELICS federation has not started, for example because the broker still
        waits for a federate), ``stalled`` when its last step is more than
        :data:`STALLED_AFTER_S` old, and ``degraded`` while a federate it
        subscribes to has stopped publishing (``silent`` has the seconds since
        each one's last value; all of them when the broker is lost, or
        stopped because a part was killed, DESIGN.md §15.9). The API
        itself answers in all four, so a 200 alone does not say the plant is
        running."""
        with self.lock:
            stepped = self.stepped_wall
            sim_time = self.sim_time
            silent = {name: round(age, 1) for name, age in sorted(self.silent.items())}
        age = None if stepped is None else max(time.time() - stepped, 0.0)
        if age is None:
            status = "starting"
        elif age > STALLED_AFTER_S:
            status = "stalled"
        elif silent:
            status = "degraded"
        else:
            status = "ok"
        return {
            "status": status,
            "variant": self.variant,
            "sim_time": sim_time,
            "step_age_s": None if age is None else round(age, 1),
            "silent": silent,
        }

    def kpi_reply(self) -> dict[str, Any]:
        """``GET /kpis`` reply."""
        with self.lock:
            return self.kpis.model_dump()

    def events_reply(self) -> dict[str, Any]:
        """``GET /events`` reply."""
        with self.lock:
            return {"events": [e.model_dump() for e in self.history]}

    def state_reply(self) -> dict[str, Any]:
        """``GET /state`` reply."""
        with self.lock:
            state = self.state
        return state.model_dump()

    def serve(self, host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> int:
        """Start the HTTP server in a daemon thread; returns the bound port."""
        api = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "cherrymountain-simctl/1"
            timeout = CLIENT_TIMEOUT_S

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                LOG.debug("%s %s", self.address_string(), format % args)

            def _reply(self, code: int, doc: dict[str, Any]) -> None:
                body = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                routes = {
                    f"{API}/health": api.health,
                    f"{API}/kpis": api.kpi_reply,
                    f"{API}/events": api.events_reply,
                    f"{API}/state": api.state_reply,
                    "/events": api.events_reply,
                }
                handler = routes.get(self.path.split("?")[0].rstrip("/"))
                if handler is None:
                    self._reply(404, {"error": "not found"})
                else:
                    self._reply(200, handler())

            def do_POST(self) -> None:
                if self.path.split("?")[0].rstrip("/") not in (
                    f"{API}/events",
                    "/events",
                ):
                    self._reply(404, {"error": "not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = -1
                if length < 0:
                    self._reply(400, {"error": "bad Content-Length"})
                    return
                if length > MAX_BODY:
                    self._reply(413, {"error": "body too large"})
                    return
                try:
                    body = json.loads(
                        self.rfile.read(length) or b"{}",
                        parse_constant=_refuse_constant,
                    )
                    if not isinstance(body, dict):
                        raise ValueError("the body must be a JSON object")
                    accepted = api.accept(body)
                except TargetSilentError as exc:
                    self._reply(503, {"error": str(exc)})
                    return
                except RecursionError:
                    self._reply(400, {"error": "the body is nested too deeply"})
                    return
                except ValueError as exc:  # JSONDecodeError is a ValueError
                    self._reply(400, {"error": str(exc)})
                    return
                self._reply(202, {"accepted": True, **accepted.model_dump()})

        self.server = ThreadingHTTPServer((host, port), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, name="simctl-api", daemon=True
        )
        self.thread.start()
        bound: int = self.server.server_address[1]
        LOG.info("event API on %s:%d", host, bound)
        return bound

    def close(self) -> None:
        """Stop the HTTP server."""
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

"""SCORCH component: drive the sim-ctl event API (DESIGN.md 9.5, 15.6).

Each stage the component is listed in posts its ``events``, in order, to the
event API on sim-ctl. The API's host port is random (the autotunnel spike),
so it is looked up at the start of every stage with ``cc tunnel list``; see
:mod:`cherrymountain_apps.simctl`.
"""

from __future__ import annotations

import json
import time
from typing import Annotated, Any, Final, Literal

from phenix_apps.apps.scorch import ComponentBase
from phenix_apps.apps.scorch.app import Hostname, MetadataBlock, Name, Seconds
from phenix_apps.common.logger import logger
from pydantic import AnyHttpUrl, Field

from .. import simctl

Port = Annotated[int, Field(ge=1, le=65535)]
#: The cellar's vessels in the full and lite variants (ci has no event API). The
#: API takes any name, and a release at a vessel that does not exist has no source.
Vessel = Literal["FV-101", "FV-102", "FV-103", "FV-104", "BBT-201", "BBT-202"]
#: The event API's limits for ``duration``: at most one day, and 0 only where
#: it means "hold". It refuses any other value, after earlier events went out.
EventSeconds = Annotated[float, Field(gt=0, le=86400, allow_inf_nan=False)]
HoldSeconds = Annotated[float, Field(ge=0, le=86400, allow_inf_nan=False)]

#: Seconds between two health requests while the simulation does not run.
HEALTH_POLL: Final[float] = 2.0


class SimCtl(MetadataBlock):
    """Where the event API is."""

    hostname: Hostname = "sim-ctl"
    #: The API's port inside the VM; the host port is looked up per stage.
    port: Port = 8081
    #: Send to this URL instead of looking up the tunnel (a host-side relay).
    url: AnyHttpUrl | None = None
    #: Open a cc tunnel when none exists (a CLI-started experiment, or sim-ctl restarted).
    create_tunnel: bool = True
    timeout: Seconds = 10.0


class StartBatch(MetadataBlock):
    """Start a brew on the brewhouse."""

    event: Literal["start-batch"]
    #: The plant has one recipe (DESIGN.md 3.2); the sim rejects any other.
    recipe: Literal["fire-of-the-phenix"] = "fire-of-the-phenix"
    #: Brews requested back to back: queued in the brewhouse autopilot, or, with
    #: plc-brewhouse in control, at the brewhouse panel for the FUXA batch engine.
    brews: Annotated[int, Field(ge=1, le=4)] = 2
    #: Names the request, so that ``withdraw-batch`` can take it back.
    batch_id: Name | None = None


class WithdrawBatch(MetadataBlock):
    """Take back the brews of a ``start-batch`` that have not started. A brew that
    runs is finished: an abort would dump it (DESIGN.md 9.6)."""

    event: Literal["withdraw-batch"]
    batch_id: Name


class UtilityBreaker(MetadataBlock):
    """Open (utility outage) or close the utility main breaker."""

    event: Literal["utility-breaker"]
    action: Literal["open", "close"]


class GensetExercise(MetadataBlock):
    """Start or stop a timed genset exercise under load (NFPA 110, DESIGN.md 7.3)."""

    event: Literal["genset-exercise"]
    action: Literal["start", "stop"] = "start"
    #: A resistive load bank added to EP-1, up to the 100 kW nameplate.
    load_bank_kw: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] = 0.0
    #: Seconds of the exercise; the NFPA 110 monthly minimum is 30 minutes.
    duration: EventSeconds = 1800.0


class CipPanel(MetadataBlock):
    """Swing the CIP panel onto a circuit (or off every circuit)."""

    event: Literal["cip-panel"]
    circuit: Literal[
        "bh", "fv101", "fv102", "fv103", "fv104", "bbt201", "bbt202", "none"
    ]


class ChillerFault(MetadataBlock):
    """Fail or clear a glycol chiller compressor."""

    event: Literal["chiller-fault"]
    #: The 15-ton chiller has two compressor stages.
    compressor: Annotated[int, Field(ge=1, le=2)] = 1
    action: Literal["fail", "clear"] = "fail"


class Co2Release(MetadataBlock):
    """Release CO2 into the cellar from a vessel."""

    event: Literal["co2-release"]
    fv: Vessel
    rate: Literal["low", "medium", "high"] = "high"
    duration: EventSeconds = 600.0


class Co2Leak(MetadataBlock):
    """Open a leak on the CO2 supply piping in an area outside the cellar
    (DESIGN.md 6.7): the bulk tank and vaporizer, the filler, or the cold room
    and draft system. Its flow follows the supply pressure, so the CO2 supply
    shutoff at 30,000 ppm stops it."""

    event: Literal["co2-leak"]
    zone: Literal["tank", "filler", "draft"]
    rate: Literal["low", "medium", "high"] = "high"
    duration: EventSeconds = 600.0


class GasDetection(MetadataBlock):
    """Fail or restore the gas-detection panel: both de-energize-to-trip relays
    drop, so carbonation is inhibited and the CO2 supply shuts off. Or fail or
    restore its standby battery: the panel works until EP-1 is lost, then the
    relays drop (DESIGN.md 6.7)."""

    event: Literal["gas-detection"]
    action: Literal["fail", "restore", "battery-fail", "battery-restore"] = "fail"


class RefrigerantLeak(MetadataBlock):
    """Leak the glycol chiller's R-410A charge, stop the leak, or top it off
    (which writes the 40 CFR 84 Subpart C charge record)."""

    event: Literal["refrigerant-leak"]
    action: Literal["leak", "repair", "recharge"] = "leak"
    #: low: 1 lb/day (no detector sees it); medium: 20 lb/day; high: a broken line.
    rate: Literal["low", "medium", "high"] = "medium"


class BessThermal(MetadataBlock):
    """Start a failing BESS cell heating toward thermal runaway, or clear it."""

    event: Literal["bess-thermal"]
    action: Literal["start", "clear"] = "start"


class Jam(MetadataBlock):
    """Jam a packaging machine."""

    event: Literal["jam"]
    machine: Literal[
        "depalletizer", "rinser", "filler", "capper", "coder", "labeler", "packer", "kegger"
    ] = "labeler"
    duration: EventSeconds = 300.0


class WeatherStep(MetadataBlock):
    """Step the outside temperature."""

    event: Literal["weather-step"]
    delta_f: Annotated[float, Field(ge=-60, le=60, allow_inf_nan=False)]
    #: Seconds until the weather player returns to its data; 0 holds the step.
    duration: HoldSeconds = 0.0


Event = Annotated[
    StartBatch
    | WithdrawBatch
    | UtilityBreaker
    | GensetExercise
    | ChillerFault
    | Co2Release
    | Jam
    | WeatherStep
    | CipPanel
    | Co2Leak
    | GasDetection
    | RefrigerantLeak
    | BessThermal,
    Field(discriminator="event"),
]


class PlantEventMetadata(MetadataBlock):
    """Metadata for the plantevent component; see README.md."""

    sim_ctl: SimCtl = Field(default_factory=SimCtl)
    events: Annotated[list[Event], Field(min_length=1)]
    #: Seconds to wait between two events.
    interval: Seconds = 0.0
    #: Wait until GET /api/v1/health shows a running simulation before the
    #: first event, and post nothing when it does not within health_timeout.
    check_health: bool = True
    #: Seconds check_health waits.
    health_timeout: Seconds = 60.0


class PlantEvent(ComponentBase):
    """Posts operational events to the sim-ctl event API."""

    metadata_model = PlantEventMetadata
    # execute_stage parses it with metadata_model before it runs a stage.
    config: PlantEventMetadata  # ty: ignore[incompatible-mutable-override]

    def __init__(self) -> None:
        ComponentBase.__init__(self, "plantevent")
        self.execute_stage()

    # phenix-apps types the stages as ``-> None``, but execute_stage records what they
    # return in the status file of the component.
    def configure(self) -> str:  # ty: ignore[incompatible-method-override]
        return self._run("configure")

    def start(self) -> str:  # ty: ignore[incompatible-method-override]
        return self._run("start")

    def stop(self) -> str:  # ty: ignore[incompatible-method-override]
        return self._run("stop")

    def cleanup(self) -> str:  # ty: ignore[incompatible-method-override]
        return self._run("cleanup")

    def _endpoint(self) -> str:
        target: SimCtl = self.config.sim_ctl
        if target.url is not None:
            return str(target.url)
        endpoint: simctl.Endpoint = simctl.resolve(
            self.mm, target.hostname, target.port, create=target.create_tunnel
        )
        logger.info(
            f"event API on {target.hostname}:{target.port} is at host port {endpoint.port} "
            f"of {endpoint.cluster_host or 'the headnode'}"
        )
        return endpoint.url

    def _wait_running(self, api: simctl.EventApi) -> None:
        """Wait until the simulation runs, or fail before any event is posted.

        The API accepts events while the federation has not started or has
        stopped, so a stage that only posts would pass with nothing happening
        in the plant. It waits instead of failing at the first reply, because a
        short pause of the federation also reads as ``stalled``.
        """
        limit: float = self.config.health_timeout
        deadline: float = time.monotonic() + limit
        waiting: bool = False
        while True:
            try:
                problem: str | None = simctl.not_running(api.health())
            except simctl.ApiError as ex:
                problem = str(ex)
            if problem is None:
                return
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"no event was posted: after {limit:g} s of waiting, {problem}"
                )
            if not waiting:
                logger.info(f"waiting up to {limit:g} s for the simulation: {problem}")
                waiting = True
            time.sleep(min(HEALTH_POLL, max(deadline - time.monotonic(), 0.0)))

    def _run(self, stage: str) -> str:
        if self.dryrun:
            logger.info(f"dry run: not posting {len(self.config.events)} event(s)")
            return "dry run"
        api: simctl.EventApi = simctl.EventApi(
            self._endpoint(), self.config.sim_ctl.timeout
        )
        if self.config.check_health:
            self._wait_running(api)
        record: list[dict[str, Any]] = []
        out = self.base_dir / f"plantevent_{stage}.json"
        try:
            for index, event in enumerate(self.config.events):
                if index and self.config.interval:
                    time.sleep(self.config.interval)
                body: dict[str, Any] = event.model_dump(
                    mode="json", exclude_none=True, exclude=set(event.model_extra or {})
                )
                logger.info(
                    f"posting event {index + 1}/{len(self.config.events)}: {event.event}"
                )
                reply: Any = api.post_event(body)
                record.append(
                    {
                        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "request": body,
                        "reply": reply,
                    }
                )
        finally:
            # Also when a later event fails: the earlier ones changed the plant.
            out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        logger.info(f"posted {len(record)} event(s); record in {out}")
        return f"posted {len(record)} event(s)"


def main() -> None:
    PlantEvent()


if __name__ == "__main__":
    main()

"""The cellar crew: the hand work that moves beer through the cellar.

A 30 bbl cellar is run by people with hoses and a swing panel. No PLC point
does these jobs, so the model does them when the plant's state calls for them
(DESIGN.md §9.6), whoever controls the cellar:

- **Rack** a fermenter into the conditioning tank (BBT-201) once its beer is
  done and cold, leaving the yeast and trub behind, then dump what is left.
- **Put beer on line**: move the conditioning tank's beer into the serving
  tank (BBT-202, the one plc-cellar opens to the filler) once it is bright and
  the serving tank is nearly empty. What does not fit goes over as soon as it
  does, because no fermenter is racked into a tank that still holds beer.
- **Clean** an emptied fermenter or the emptied conditioning tank by hand. The
  serving tank is topped up with the same beer and is not cleaned between fills.
- **Drain** a bright tank for a wash: once the CIP line is on a tank that has
  no more beer than its shut outlet leaves, open the drain and blow the head down.
  plc-cellar permits the wash of a tank that is drained and vented, and no other.

The crew does one job at a time. A transfer takes a set-up time (hoses, the
swing panel) and then runs at the transfer pump's rate, with the pump in Hand
at its local starter: plc-cellar gives the pump no command, and it reads the
pump running as a transfer in progress, which withdraws the CIP permit.

The pump's starter has a permissive relay (``CEL.ROUTE.XY01.CMD``) in series: the
pump stands still in Hand too while plc-cellar does not permit the route. The
crew waits for it at the pump. When it does not come for a while, they take the
hoses off, do something else, and try that transfer again later. They plan no
transfer and no cleaning by hand for a vessel that has the CIP line on it, and stop
cleaning one that gets it.

What the crew does not do: change a setpoint. A fermenter is ready when its
beer is old enough and cold, so somebody (the built-in operator, or whoever
commands plc-cellar) has to crash it first.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from cherrymountain_sim.carbonation import BrightTank
from cherrymountain_sim.cellar import LITERS_PER_BBL, Cellar, Fermenter, Transfer

LOG: logging.Logger = logging.getLogger("cherrymountain_sim.crew")


class CrewSettings(BaseModel):
    """The cellar crew's rules (helics.json ``sim.crew``)."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    enabled: bool = True
    #: The bright tank that feeds the filler. The others condition beer for it.
    serving: str = "BBT202"
    #: Minutes to set a transfer up: hoses, the swing panel, a purge.
    setup_min: float = Field(default=10.0, ge=0.0)
    #: Minutes to clean an emptied vessel by hand.
    clean_min: float = Field(default=45.0, ge=0.0)
    #: A fermenter is ready to rack this many kinetic hours after pitching (a
    #: day into the crash that starts on day 10) ...
    ready_age_h: float = Field(default=264.0, ge=0.0)
    #: ... once both of its zones are this cold, °F.
    ready_temp_f: float = 40.0
    #: The conditioning tank's beer is bright at this much dissolved CO2, vol ...
    bright_vol: float = Field(default=2.4, ge=0.0)
    #: ... and this cold, °F.
    bright_temp_f: float = 38.0
    #: The serving tank is refilled when it is down to this level, %. No more than
    #: this in the conditioning tank is the rest of a refill.
    refill_below_pct: float = Field(default=10.0, ge=0.0, le=100.0)
    #: The share of a fermenter racking leaves behind (yeast and trub), %.
    rack_leave_pct: float = Field(default=7.0, ge=0.0, le=50.0)
    #: The transfer pump's rate, gal/min.
    pump_gpm: float = Field(default=30.0, gt=0.0)
    #: A bright tank with the CIP line on it is drained for the wash once it is down
    #: to this level, %: just above the one at which plc-cellar shuts its outlet.
    drain_below_pct: float = Field(default=6.0, ge=0.0, le=100.0)
    #: Minutes to drain it and blow its head down.
    drain_min: float = Field(default=10.0, ge=0.0)
    #: Minutes the crew waits at a pump that is not permitted to run ...
    permit_wait_min: float = Field(default=10.0, ge=0.0)
    #: ... and minutes until they try that transfer again.
    retry_min: float = Field(default=30.0, ge=0.0)


class Job(BaseModel):
    """What the crew is doing."""

    kind: Literal["rack", "to-filler", "clean", "drain"]
    src: str
    dst: str = ""
    stage: Literal["setup", "pump", "clean", "drain"]
    #: Federate seconds at which the set-up, the cleaning, or the draining is over,
    #: or at which the crew gives a pump up that is not permitted to run.
    until_s: float = 0.0


class CellarCrew:
    """The crew's jobs on one :class:`~cherrymountain_sim.cellar.Cellar`."""

    cellar: Cellar
    settings: CrewSettings
    job: Job | None
    racked_l: float
    to_filler_l: float
    dumped_l: float
    cleans: int
    #: Fermenters that took wort before they were cleaned, with the count.
    dirty_fills: dict[str, int]
    #: The transfer pump's bus is energized.
    powered: bool
    #: Transfers given up for want of the permissive, and the vessel to leave alone
    #: until when (federate seconds).
    refused: int
    put_off: dict[str, float]

    def __init__(self, cellar: Cellar, settings: CrewSettings | None = None) -> None:
        self.cellar = cellar
        self.settings = settings or CrewSettings()
        self.job = None
        self.racked_l = 0.0
        self.to_filler_l = 0.0
        self.dumped_l = 0.0
        self.cleans = 0
        self.dirty_fills = {}
        self.powered = True
        self.refused = 0
        self.put_off = {}
        self._flagged: set[str] = set()

    # -- what the vessels need ---------------------------------------------------------

    @property
    def serving(self) -> BrightTank | None:
        """The tank that feeds the filler."""
        return self.cellar.bbts.get(self.settings.serving)

    @property
    def conditioning(self) -> BrightTank | None:
        """The tank beer is racked into and carbonated in (the first that is not
        the serving tank)."""
        return next((b for u, b in self.cellar.bbts.items() if u != self.settings.serving), None)

    def ready(self, fv: Fermenter) -> bool:
        """True when a fermenter's beer is done and cold enough to rack."""
        s = self.settings
        return (
            fv.filled
            and fv.age_h >= s.ready_age_h
            and max(fv.zone_temp_f("side"), fv.zone_temp_f("cone")) <= s.ready_temp_f
        )

    def bright(self, bbt: BrightTank) -> bool:
        """True when a tank's beer is carbonated and cold enough to package."""
        s = self.settings
        return bbt.liquid_l > 0 and bbt.co2_vol >= s.bright_vol and bbt.temp_f <= s.bright_temp_f

    def _next(self, t: float) -> Job | None:
        s = self.settings
        serving, cond = self.serving, self.conditioning
        if serving is None or cond is None:
            return None  # no bright tanks to work with (the ci slice)
        setup = t + s.setup_min * 60.0
        clean = t + s.clean_min * 60.0
        washing = self.cellar.cip_on
        for unit, bbt in self.cellar.bbts.items():
            if unit in washing and not bbt.vented and bbt.level_pct <= s.drain_below_pct:
                return Job(kind="drain", src=unit, stage="drain", until_s=t + s.drain_min * 60.0)
        busy = washing | {unit for unit, until in self.put_off.items() if t < until}
        rest_fits = (
            cond.level_pct <= s.refill_below_pct
            and cond.liquid_l <= serving.capacity_l - serving.liquid_l
        )
        if (
            (serving.level_pct <= s.refill_below_pct or rest_fits)
            and self.bright(cond)
            and not {serving.unit, cond.unit} & busy
        ):
            return Job(kind="to-filler", src=cond.unit, dst=serving.unit, stage="setup", until_s=setup)
        if cond.liquid_l <= 0 and not cond.clean and cond.unit not in washing:
            return Job(kind="clean", src=cond.unit, stage="clean", until_s=clean)
        for unit, fv in self.cellar.fermenters.items():
            if not fv.filled and not fv.clean and unit not in washing:
                return Job(kind="clean", src=unit, stage="clean", until_s=clean)
        if cond.liquid_l <= 0 and cond.clean and cond.unit not in washing:
            waiting = [
                (fv.age_h, unit)
                for unit, fv in self.cellar.fermenters.items()
                if self.ready(fv) and unit not in busy
            ]
            if waiting:
                return Job(kind="rack", src=max(waiting)[1], dst=cond.unit, stage="setup", until_s=setup)
        return None

    # -- the work ----------------------------------------------------------------------

    def step(self, t: float, powered: bool = True) -> None:
        """Do the crew's work up to federate time ``t`` (before the cellar's step).

        ``powered``: the transfer pump's bus is energized. A pump that loses it
        stops, and the crew's switch, left in Hand, runs it again after."""
        self.powered = powered
        if self.cellar.transfer is not None:
            self.cellar.transfer.gpm = self._pump_gpm
        self._watch_fills()
        if not self.settings.enabled:
            return
        if self.job is None:
            self.job = self._next(t)
            if self.job is not None:
                bbt = self.cellar.bbts.get(self.job.src)
                if self.job.kind == "clean" and bbt is not None:
                    bbt.open_up()  # nobody opens a tank under pressure
                LOG.info("cellar crew: %s %s%s", self.job.kind, self.job.src, f" to {self.job.dst}" if self.job.dst else "")
            return
        job = self.job
        wait_s = self.settings.permit_wait_min * 60.0
        if job.stage == "setup":
            if t >= job.until_s:
                self._start_pump(job)
                job.until_s = t + wait_s
        elif job.stage == "pump":
            if self.cellar.transfer is None or self.cellar.transfer.done:
                self._finish_transfer(job)
            elif self.cellar.permitted:
                job.until_s = t + wait_s
            elif t >= job.until_s:
                LOG.warning("cellar crew: %s to %s is not permitted; hoses off", job.src, job.dst)
                self.refused += 1
                self.put_off[job.src] = t + self.settings.retry_min * 60.0
                self._finish_transfer(job)
        elif job.stage == "drain":
            if t >= job.until_s:
                self.dumped_l += self.cellar.bbts[job.src].open_up()
                self.job = None
        elif job.src in self.cellar.cip_on:
            LOG.info("cellar crew: %s is left to the CIP skid", job.src)
            self.job = None
        elif t >= job.until_s:
            self._vessel_clean(job.src)
            self.cleans += 1
            self.job = None

    @property
    def _pump_gpm(self) -> float:
        return self.settings.pump_gpm if self.powered and self.cellar.permitted else 0.0

    def _start_pump(self, job: Job) -> None:
        leave = 0.0
        fv = self.cellar.fermenters.get(job.src)
        if fv is not None:
            leave = fv.liquid_l * self.settings.rack_leave_pct / 100.0
        self.cellar.transfer = Transfer(src=job.src, dst=job.dst, gpm=0.0, leave_l=leave)
        self.cellar.transfer.gpm = self._pump_gpm
        job.stage = "pump"

    def _finish_transfer(self, job: Job) -> None:
        moved = self.cellar.transfer.moved_l if self.cellar.transfer else 0.0
        self.cellar.transfer = None
        fv = self.cellar.fermenters.get(job.src)
        if fv is not None:
            self.racked_l += moved
            # A full destination ends a racking too; the fermenter is emptied only
            # when the beer is out of it.
            if fv.liquid_l <= fv.cfg.volume_l * self.settings.rack_leave_pct / 100.0 + 1.0:
                self.dumped_l += fv.dump()
        else:
            self.to_filler_l += moved
        LOG.info("cellar crew: %s %s to %s moved %.1f bbl", job.kind, job.src, job.dst, moved / LITERS_PER_BBL)
        self.job = None

    def _vessel_clean(self, unit: str) -> None:
        fv = self.cellar.fermenters.get(unit)
        if fv is not None:
            fv.clean = True
        else:
            self.cellar.bbts[unit].clean = True

    def _watch_fills(self) -> None:
        """Count a fermenter that took wort before it was cleaned, once per fill."""
        for unit, fv in self.cellar.fermenters.items():
            if fv.dirty_fill and unit not in self._flagged:
                self._flagged.add(unit)
                self.dirty_fills[unit] = self.dirty_fills.get(unit, 0) + 1
                LOG.warning("cellar: %s was filled before it was cleaned", unit)
            elif not fv.dirty_fill:
                self._flagged.discard(unit)

    # -- what the transfer panel shows -------------------------------------------------

    @property
    def route_set(self) -> bool:
        """True while the swing panel is on a transfer route (the pumping stage)."""
        return self.job is not None and self.job.stage == "pump"

    @property
    def pumping(self) -> bool:
        """True while the crew runs the transfer pump in Hand, and it has power and
        the permissive."""
        transfer = self.cellar.transfer
        return (
            self.powered
            and self.route_set
            and self.cellar.permitted
            and transfer is not None
            and not transfer.done
        )

    def truth(self) -> dict[str, Any]:
        """The crew's job and totals, and which empty vessels are clean."""
        cellar = self.cellar
        vessels = {**cellar.fermenters, **cellar.bbts}
        return {
            "enabled": self.settings.enabled,
            "job": self.job.model_dump(exclude={"until_s"}) if self.job else None,
            "racked_bbl": round(self.racked_l / LITERS_PER_BBL, 2),
            "to_filler_bbl": round(self.to_filler_l / LITERS_PER_BBL, 2),
            "dumped_bbl": round(self.dumped_l / LITERS_PER_BBL, 2),
            "cleans": self.cleans,
            "refused_transfers": self.refused,
            "dirty": sorted(u for u, v in vessels.items() if not v.clean and v.liquid_l <= 0),
            "ready_to_rack": sorted(u for u, fv in cellar.fermenters.items() if self.ready(fv)),
            "dirty_fills": dict(self.dirty_fills),
        }

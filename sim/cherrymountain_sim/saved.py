"""A federate's saved state: how the plant goes on after a restart (DESIGN.md §15.9).

HELICS lets nobody back into a running federation, so one lost module costs every
federate a restart. The models then go on from here instead of from the first
morning: temperatures, tanks, batches, the counters, the battery, the meters, the
operator's writes, and the simulated clock.

The federate saves itself every :data:`EVERY_S` steps, after each scenario event, and
when the federation ends. One that was killed has lost what came after its last save,
so its clock can be that much behind the others'.

The file is a pickle of the :class:`~cherrymountain_sim.federate.Federate`, written and
read by the same unit in its own state directory. A class that holds something that is
no value (a SimPy process, the OpenDSS library, a server) says in ``__getstate__`` what
goes into the file, and makes the rest again.
"""

from __future__ import annotations

import datetime as dt
import logging
import pickle
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

if TYPE_CHECKING:
    from cherrymountain_sim.federate import Federate

LOG: logging.Logger = logging.getLogger("cherrymountain_sim.saved")
#: Federate seconds between two saves. One takes about a millisecond.
EVERY_S: float = 10.0


class Restart(BaseModel):
    """What ``cm_federation.py`` says about the federation that a federate joins
    (the environment variable ``CM_FEDERATION``)."""

    #: 1 is the federation that the experiment started with.
    federation: int = 1
    #: The last federation that began with a new plant (0: none after the first). A state
    #: that was saved in an earlier one does not count, also when this federate was away.
    fresh: int = 0
    #: Why the one before ended.
    reason: str = ""


class SavedState:
    """The state file of one federate."""

    path: Path
    #: What goes into the file as the number of the federation.
    restart: Restart
    #: :attr:`Federate.t` of the last save.
    t: float

    def __init__(self, directory: Path, name: str, restart: Restart) -> None:
        self.path = directory / f"{name}.state"
        self.restart = restart
        self.t = 0.0

    def save(self, fed: Federate) -> None:
        """Write the state. A failure is logged: the simulation goes on. The file is
        never half written, also when the VM is lost (ext4 writes the data of a file
        before it renames it over another)."""
        self.t = fed.t
        doc = {
            "saved": dt.datetime.now(dt.UTC).isoformat(),
            "federation": self.restart.federation,
            "federate": fed,
        }
        new = self.path.with_suffix(".new")
        try:
            new.write_bytes(pickle.dumps(doc))
            new.replace(self.path)
        except (OSError, pickle.PickleError, TypeError, AttributeError):
            LOG.exception("%s: the state could not be saved", fed.name)

    def due(self, fed: Federate) -> bool:
        """Whether it is time for the next save (after an event at once: the ground
        truth says that it was applied)."""
        return bool(fed.event_log) or fed.t - self.t >= EVERY_S

    def load(self, fresh: Federate) -> tuple[Federate, str]:
        """The saved federate and the time of the save (UTC), or ``fresh`` and "" when
        there is none that fits, or the plant began anew after it."""
        try:
            doc: dict[str, Any] = pickle.loads(self.path.read_bytes())
            if doc["federation"] < self.restart.fresh:
                return fresh, ""
            fed: Federate = doc["federate"]
            if type(fed) is not type(fresh) or fed.cfg != fresh.cfg:
                raise ValueError("it is of another plant model")
        except FileNotFoundError:
            return fresh, ""
        except Exception:
            # Whatever is wrong with the file, the plant has to start.
            LOG.exception("%s: starts from its initial state", fresh.name)
            return fresh, ""
        self.t = fed.t
        return fed, str(doc["saved"])

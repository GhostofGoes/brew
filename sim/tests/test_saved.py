"""The saved state of a federate: the plant goes on where it was (DESIGN.md §15.9)."""

from __future__ import annotations

import json
import math
import pickle
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_sim.federate import (
    Federate,
    HelicsConfig,
    ScenarioEvent,
    build,
    resume,
)
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.saved import EVERY_S, Restart, SavedState

FULL: Path = (
    Path(__file__).resolve().parents[2]
    / "topology"
    / "plant"
    / "generated"
    / "full"
    / "helics.json"
)
#: Something in progress in every federate.
EVENTS: dict[str, ScenarioEvent] = {
    "brewhouse": ScenarioEvent(type="start-batch", params={"brews": 2}),
    "cellar": ScenarioEvent(
        type="co2-release", params={"fv": "FV-103", "rate": "low", "duration": 900}
    ),
    "utilities": ScenarioEvent(type="chiller-fault", params={"compressor": 1}),
    "packaging": ScenarioEvent(
        type="jam", params={"machine": "labeler", "duration": 400}
    ),
    "power": ScenarioEvent(type="utility-breaker", params={"action": "open"}),
    "building": ScenarioEvent(
        type="co2-leak", params={"zone": "draft", "duration": 900}
    ),
    "weather": ScenarioEvent(
        type="weather-step", params={"delta_f": 5, "duration": 900}
    ),
}


@pytest.fixture
def config() -> HelicsConfig:
    """The full plant, which opens in the middle of the packaging shift."""
    cfg = HelicsConfig.load(FULL)
    assert cfg.clock is not None
    cfg.clock.start = "2026-07-15T09:00:00-06:00"
    return cfg


def test_the_plant_goes_on_as_if_nothing_had_happened(config: HelicsConfig) -> None:
    """Two plants run the same shift, one of them through the state files of all seven
    federates: ten minutes after them, every value and every truth is the same."""
    plants = [LocalFederation(config), LocalFederation(config)]
    for plant in plants:
        plant.run(600)
        for name, event in EVENTS.items():
            assert plant.feds[name].dispatch_event(event)
        plant.run(120)
    kept, saved = plants
    assert kept.values["packaging/bottles.total"] > 0
    saved.feds = pickle.loads(pickle.dumps(saved.feds))
    for plant in plants:
        plant.run(600)
    assert kept.feds["brewhouse"].t == saved.feds["brewhouse"].t == 1320.0
    for name, fed in kept.feds.items():
        want, have = leaves(fed.truth()), leaves(saved.feds[name].truth())
        assert want.keys() == have.keys()
        wrong = {k: (want[k], have[k]) for k in want if not same(want[k], have[k])}
        assert not wrong, name


def leaves(doc: Any, key: str = "") -> dict[str, Any]:
    """The values of a document, by path."""
    if isinstance(doc, dict):
        items = [(str(k), v) for k, v in doc.items()]
    elif isinstance(doc, list | tuple):
        items = [(str(i), v) for i, v in enumerate(doc)]
    else:
        return {key: doc}
    return {
        k: v for name, part in items for k, v in leaves(part, f"{key}/{name}").items()
    }


def same(a: Any, b: Any) -> bool:
    """Equal, and numbers to one part in a million (OpenDSS iterates)."""
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)
    return bool(a == b)


def fermenter(fed: Federate) -> float:
    """A value that moves: how long the beer of FV-102 has fermented."""
    hours: float = fed.truth()["sim_hours"]
    return hours


def test_a_restarted_federate_takes_its_state_and_notes_it(
    config: HelicsConfig, tmp_path: Path
) -> None:
    fed = build(config, "cellar")
    for _ in range(30):
        fed.step(1.0)
    SavedState(tmp_path, "cellar", Restart()).save(fed)

    restart = Restart(federation=2, reason="power: ended by SIGKILL")
    again = resume(build(config, "cellar"), SavedState(tmp_path, "cellar", restart))
    assert again.t == 30.0
    assert fermenter(again) == fermenter(fed) > 0.0
    [note] = again.event_log
    assert (note.event.type, note.event.id) == ("federation-restart", "federation-2")
    assert (note.state, note.target) == ("applied", "cellar")
    assert note.event.params["reason"] == "power: ended by SIGKILL"
    assert note.event.params["resumed"] is True
    assert note.event.params["saved"]


def test_a_state_from_before_a_fresh_plant_does_not_count(
    config: HelicsConfig, tmp_path: Path
) -> None:
    """``cm-federation restart --fresh`` made federation 3. A federate that was away then
    comes back in federation 4 with a new plant too, and goes on from what it saves there."""
    fed = build(config, "cellar")
    fed.step(1.0)
    SavedState(tmp_path, "cellar", Restart(federation=2)).save(fed)
    saved = SavedState(tmp_path, "cellar", Restart(federation=4, fresh=3))
    again = resume(build(config, "cellar"), saved)
    assert again.t == 0.0
    assert again.event_log[0].event.params["resumed"] is False
    again.step(1.0)
    saved.save(again)
    saved = SavedState(tmp_path, "cellar", Restart(federation=5, fresh=3))
    assert resume(build(config, "cellar"), saved).t == 1.0


def test_the_first_start_notes_nothing(config: HelicsConfig, tmp_path: Path) -> None:
    fed = resume(build(config, "cellar"), SavedState(tmp_path, "cellar", Restart()))
    assert fed.t == 0.0 and fed.event_log == []


@pytest.mark.parametrize("content", [b"", b"\x80\x04no pickle", b"other plant"])
def test_a_state_that_does_not_fit_is_not_used(
    config: HelicsConfig, tmp_path: Path, content: bytes
) -> None:
    """The plant starts from its initial state, and does not fail again and again."""
    saved = SavedState(tmp_path, "cellar", Restart(federation=3))
    if content == b"other plant":
        other = build(config, "cellar")
        other.cfg = other.cfg.model_copy(update={"period_s": 2.0})
        other.step(1.0)
        saved.save(other)
    else:
        saved.path.write_bytes(content)
    fed = resume(build(config, "cellar"), saved)
    assert fed.t == 0.0
    assert fed.event_log[0].event.params["resumed"] is False


def test_an_applied_event_is_saved_at_once(
    config: HelicsConfig, tmp_path: Path
) -> None:
    """The ground truth says that it was applied, so a federate that is killed in the
    next second must not come back without it."""
    fed = build(config, "cellar")
    saved = SavedState(tmp_path, "cellar", Restart())
    for _ in range(int(EVERY_S)):
        assert not saved.due(fed)
        fed.step(1.0)
    assert saved.due(fed)
    saved.save(fed)
    assert not saved.due(fed)
    fed.dispatch_event(EVENTS["cellar"])
    assert saved.due(fed)


def test_the_event_api_keeps_its_events(config: HelicsConfig) -> None:
    """``GET /events`` of the next process has them, and one that was accepted after
    the last step still reaches its federate."""
    config.federates["weather"].sim["event_api_port"] = 0
    fed = build(config, "weather")
    fed.start_api("full")  # type: ignore[attr-defined]
    fed.api.accept({"event": "utility-breaker", "action": "open"})  # type: ignore[attr-defined]
    fed.step(1.0)
    fed.outbox.clear()
    fed.api.accept({"event": "jam"})  # type: ignore[attr-defined]
    again: Any = pickle.loads(pickle.dumps(fed))
    fed.api.close()  # type: ignore[attr-defined]
    again.start_api("full")
    again.api.close()
    assert [e["event"] for e in again.api.events_reply()["events"]] == [
        "utility-breaker",
        "jam",
    ]
    again.step(1.0)
    [(dest, payload)] = again.outbox
    assert dest == "packaging/updates"
    assert json.loads(payload)["event"]["type"] == "jam"

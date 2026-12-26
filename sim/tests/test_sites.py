"""Each site of the fleet as a plant, from its own generated helics.json.

A site runs the federates of its areas only (DESIGN.md §9.2): ``cs`` has no power
federate, and ``fc``, the brewpub, has no packaging federate either. What those would
publish is a constant there (``input_defaults``), and the event API and the KPIs know
which parts the plant has.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cherrymountain_sim.federate import HelicsConfig
from cherrymountain_sim.local import LocalFederation
from cherrymountain_sim.simctl import EVENT_TARGETS, EventApi
from cherrymountain_sim.weather import WeatherFederate

FLEET: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated" / "fleet"
CODES: list[str] = ["fr", "ep", "cs", "fc"]
#: The events for which a site has no federate.
NO_POWER: set[str] = {"utility-breaker", "genset-exercise", "bess-thermal"}
ABSENT: dict[str, set[str]] = {"fr": set(), "ep": set(), "cs": NO_POWER, "fc": {*NO_POWER, "jam"}}
#: The parameters that an event cannot do without.
NEEDED: dict[str, dict[str, object]] = {
    "utility-breaker": {"action": "open"},
    "co2-release": {"fv": "FV-102", "rate": "low"},
    "weather-step": {"delta_f": 10},
    "co2-leak": {"zone": "tank", "rate": "low"},
    "withdraw-batch": {"batch_id": "B-1"},
}
#: The KPIs that nobody at a site can give.
POWER_KPIS: set[str] = {
    "energy_kwh",
    "demand_kw",
    "peak_demand_kw",
    "genset_hours_year",
    "genset_test_hours_year",
}
PACKAGING_KPIS: set[str] = {
    "bottles_packaged",
    "kegs_packaged",
    "ttb_bbl_packaged",
    "fill_mean_floz",
    "fill_under_mav_rejects",
}
NO_KPIS: dict[str, set[str]] = {
    "fr": set(),
    "ep": set(),
    "cs": POWER_KPIS,
    "fc": POWER_KPIS | PACKAGING_KPIS,
}


def config(code: str) -> HelicsConfig:
    """The site's config, with a free port for its event API."""
    found = HelicsConfig.load(FLEET / code / "helics.json")
    found.federates["weather"].sim["event_api_port"] = 0
    return found


def test_the_fleet_has_the_sites_that_this_file_tests() -> None:
    assert sorted(path.name for path in FLEET.iterdir()) == sorted(CODES)


def with_api(code: str) -> tuple[LocalFederation, EventApi]:
    """The site's federation, and its event API (close it)."""
    lf = LocalFederation(config(code))
    weather = lf.feds["weather"]
    assert isinstance(weather, WeatherFederate)
    weather.start_api(code)
    assert weather.api is not None
    return lf, weather.api


@pytest.mark.parametrize("code", CODES)
def test_an_event_acts_at_the_site_or_is_refused(code: str) -> None:
    """``utility-breaker`` at a site without a power federate was accepted with a 202,
    and nothing happened in the plant."""
    lf, api = with_api(code)
    try:
        lf.run(5)
        for fed in lf.feds.values():  # each input has a publisher, or else a default
            assert {s.key for s in fed.cfg.subscriptions} <= set(lf.values), fed.name
        ids: set[str] = set()
        for kind, target in EVENT_TARGETS.items():
            body = {"event": kind, **NEEDED.get(kind, {})}
            if kind in ABSENT[code]:
                with pytest.raises(ValueError, match=f"no {target} federate"):
                    api.accept(body)
            else:
                ids.add(api.accept(body).id)
        assert {event.event for event in api.history} == set(EVENT_TARGETS) - ABSENT[code]
        lf.run(10)
    finally:
        api.close()
    records = [record for fed in lf.feds.values() for record in fed.event_log]
    assert {record.event.id for record in records if record.state == "applied"} == ids
    assert not [record for record in records if record.state == "dropped"]


@pytest.mark.parametrize("code", CODES)
def test_a_kpi_that_nobody_at_the_site_can_give_is_null(code: str) -> None:
    """``cs`` reported 0 kWh, as if it brewed with no electricity."""
    lf, api = with_api(code)
    try:
        assert set(api.kpi_reply().values()) == {None}  # nothing before the first step
        lf.run(600)
        kpis = api.kpi_reply()
    finally:
        api.close()
    assert {key for key, value in kpis.items() if value is None} == NO_KPIS[code]
    assert kpis["batches_completed"] == 0 and kpis["cip_runs_verified"] == 0

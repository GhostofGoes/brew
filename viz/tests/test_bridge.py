"""The bridge: the server with a fixed source, the sim-ctl source against the
real event API, and the offline harness's scenarios."""

from __future__ import annotations

import asyncio
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from cherrymountain_sim.federate import CellarFederate
from websockets.asyncio.client import connect

from cherrymountain_viz import cli
from cherrymountain_viz.frame import HOLD_S, MAWP_PSIG, Frame, build_frame
from cherrymountain_viz.server import Hub, bound_port, csp, make_server, produce
from cherrymountain_viz.sources import (
    NOT_STARTED,
    STOPPED,
    LocalSource,
    SimctlSource,
    StateSnapshot,
    StaticSource,
    has_power,
    site_name,
)

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated"


def fixed_frame(seq: int = 7, stale: bool = False) -> Frame:
    return build_frame(
        {"building/cellar.co2_ppm": 1234.0},
        seq=seq,
        source="fixed",
        sim_t_s=1.0,
        sim_time="2026-07-15T04:30:01-06:00",
        sampled_wall_ms=time.time() * 1000.0,
        stale=stale,
    )


def get(url: str) -> tuple[int, dict[str, str], bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def test_server_pages_websocket_and_health() -> None:
    """GET serves the page, the frame, and health; /ws pushes the frame and
    ignores what a client sends; nothing outside web/ is served."""

    async def scenario() -> None:
        hub = Hub()
        async with make_server(hub, "127.0.0.1", 0) as server:
            port = bound_port(server)
            base = f"http://127.0.0.1:{port}"
            loop = asyncio.get_running_loop()
            code, _, body = await loop.run_in_executor(None, get, f"{base}/healthz")
            assert code == 503 and json.loads(body)["status"] == "waiting"
            task = asyncio.create_task(produce(StaticSource(fixed_frame()), hub, 20.0))
            try:
                async with connect(f"ws://127.0.0.1:{port}/ws") as ws:
                    await ws.send("please open the purge fans")  # dropped
                    frame = Frame.model_validate_json(await asyncio.wait_for(ws.recv(), 5))
                    assert frame.seq == 7 and frame.cellar.air.co2_mixed_ppm == 1234.0
                    assert frame.sent_wall_ms > 0
                code, _, body = await loop.run_in_executor(None, get, f"{base}/healthz")
                assert code == 200 and json.loads(body)["seq"] == 7
                code, headers, body = await loop.run_in_executor(None, get, f"{base}/")
                assert code == 200 and b"importmap" in body
                assert "sha256-" in headers["Content-Security-Policy"]
                assert headers["X-Frame-Options"] == "SAMEORIGIN"
                code, headers, _ = await loop.run_in_executor(
                    None, get, f"{base}/vendor/three/three.module.js"
                )
                assert code == 200 and headers["Content-Type"].startswith("text/javascript")
                for path in ("/../server.py", "/%2e%2e/server.py", "/nope.html"):
                    assert (await loop.run_in_executor(None, get, base + path))[0] == 404
                code, _, body = await loop.run_in_executor(None, get, f"{base}/frame.json")
                assert json.loads(body)["seq"] == 7
                hub.publish(fixed_frame(8, stale=True).model_dump_json(), 8, True)
                code, _, body = await loop.run_in_executor(None, get, f"{base}/healthz")
                assert code == 503 and json.loads(body)["status"] == "stale"
            finally:
                task.cancel()

    asyncio.run(scenario())


def test_csp_allows_only_the_page_import_map() -> None:
    page = b'<script type="importmap">{"imports": {}}</script>'
    assert csp(page).count("sha256-") == 1
    assert "sha256-" not in csp(b"")
    assert "'unsafe-eval'" not in csp(page)


def test_simctl_source_reads_the_event_api_and_goes_stale() -> None:
    """SimctlSource polls GET /api/v1/state; a frozen seq or a dead API marks
    the last frame stale."""
    from cherrymountain_sim.simctl import EventApi, Kpis, State

    api = EventApi("full")
    port = api.serve("127.0.0.1", 0)
    try:
        src = SimctlSource(f"http://127.0.0.1:{port}", buses={"fans": "ep1"})
        state = State(
            seq=3,
            t_s=2.0,
            sim_time="2026-07-15T04:30:02-06:00",
            wall_time=time.time(),
            variant="full",
            values={"building/load.fans.kw": 1.5, "building/cellar.co2_ppm": 900.0},
        )
        api.update(state.sim_time or "", Kpis(), state)
        src.poll_once()
        f = src.frame()
        assert f is not None and f.seq == 3 and not f.stale and f.variant == "full"
        assert f.power.loads[0].bus == "ep1" and f.cellar.air.co2_mixed_ppm == 900.0
        assert f.operator is None  # not connected in the range yet
        src.last_change -= 60.0  # the snapshot stopped advancing a minute ago
        src.poll_once()
        f = src.frame()
        assert f is not None and f.stale and f.problem == STOPPED
    finally:
        api.close()
    src2 = SimctlSource(f"http://127.0.0.1:{port}", timeout_s=0.5)
    src2.poll_once()  # nothing listens: no frame, no exception
    assert src2.frame() is None
    src.poll_once()  # the last frame says why at once, not only after STALE_AFTER_S
    f = src.frame()
    assert f is not None and f.stale and "unreachable" in (f.problem or "")


@pytest.mark.parametrize(("age_s", "problem"), [(0.0, None), (60.0, STOPPED)])
def test_the_first_snapshot_of_a_stopped_plant_is_stale(
    monkeypatch: pytest.MonkeyPatch, age_s: float, problem: str | None
) -> None:
    """A view that starts after the federation has ended has no older snapshot to
    compare with: only the age of the first one shows that its values are not live."""
    src = SimctlSource("http://127.0.0.1:9")
    monkeypatch.setattr(src, "fetch", lambda: StateSnapshot(seq=4, wall_time=time.time() - age_s))
    src.poll_once()
    f = src.frame()
    assert f is not None and f.problem == problem and f.stale is (problem is not None)


def test_a_federate_that_ended_makes_the_view_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its values are the last ones it sent, however fresh the snapshot is."""
    src = SimctlSource("http://127.0.0.1:9")
    snap = StateSnapshot(seq=4, wall_time=time.time(), silent=["cellar"])
    monkeypatch.setattr(src, "fetch", lambda: snap)
    src.poll_once()
    f = src.frame()
    assert f is not None and f.stale and "no new values from cellar" in (f.problem or "")


def test_simctl_source_waits_for_the_first_step() -> None:
    """The weather federate serves its API before the federation starts. Its
    empty state is not a plant with the utility lost: there is no frame, and
    the source says why."""
    from cherrymountain_sim.simctl import EventApi

    api = EventApi("full")
    port = api.serve("127.0.0.1", 0)
    try:
        src = SimctlSource(f"http://127.0.0.1:{port}")
        src.poll_once()
        assert src.frame() is None
        assert src.health() == NOT_STARTED
    finally:
        api.close()


@pytest.mark.parametrize(
    ("scenario", "seconds", "check"),
    [
        ("co2-attack", 200, "attack"),
        ("co2-leak", 300, "leak"),
        ("outage", 60, "outage"),
    ],
)
def test_local_source_scenarios(scenario: str, seconds: float, check: str) -> None:
    """The offline harness plays a scenario and frames show its consequences."""
    src = LocalSource(GENERATED / "full" / "helics.json", scenario=scenario, fast_forward_s=seconds)
    f = src.frame()
    assert f is not None and f.operator is not None
    if check == "attack":
        assert f.operator.frozen
        assert not any(fan.commanded for fan in f.cellar.air.fans)
        assert any(v.leak_gps == 40.0 for v in f.cellar.vessels)
        assert any("BACnet write" in n for n in f.notes)
    elif check == "leak":
        assert [v.leak_gps for v in f.cellar.vessels if v.label == "FV-102"] == [40.0]
        assert f.cellar.air.tiers[0] and all(fan.running for fan in f.cellar.air.fans)
        assert [x.text for x in f.findings] == ["CO2 release at FV-102: 40 g/s"]
        assert not f.operator.frozen and f.operator.tiers == f.cellar.air.tiers
    else:
        assert f.power.ats_on_emergency and f.power.gen_running
        assert f.power.buses["boiler"] is False
        assert f.power.ep1_kw and f.power.load_kw == 0.0  # the switchboard is dead


def test_the_spunding_attack_lifts_the_relief_valve_for_both_views() -> None:
    """The rogue setpoint, with the head already near the relief valve's set pressure
    (getting there takes most of an hour)."""
    src = LocalSource(
        GENERATED / "full" / "helics.json", scenario="spunding-attack", fast_forward_s=31.0
    )  # the write is at 30 s
    fed = src.fed.feds["cellar"]
    assert isinstance(fed, CellarFederate)
    cellar = fed.cellar
    fv = cellar.fermenters["FV102"]
    fv.gas_mol = fv.mol_at(cellar.env.ambient_psia + 14.9)
    for _ in range(300):
        src.advance_to(src.fed.t + 1.0)
        src.publish()
        f = src.frame()
        assert f is not None and f.operator is not None
        vessel = next(v for v in f.cellar.vessels if v.id == "FV102")
        if vessel.psv_lifted:
            break
    assert vessel.psv_lifted and vessel.psv_gps > 0 and f.operator.psv_lifted["FV102"]
    assert vessel.spund_sp_psig is not None and vessel.spund_sp_psig > MAWP_PSIG
    texts = " / ".join(x.text for x in f.findings)
    assert "FV-102 relief valve lifted" in texts and "above the 15 psig MAWP" in texts


def test_a_leak_at_the_bulk_tank_shows_and_its_horns_can_be_silenced() -> None:
    """The co2-leak event of the user guide, in an area that is not the cellar:
    the plant's horns sound, and a BACnet write stops them."""
    from cherrymountain_sim.federate import ScenarioEvent

    src = LocalSource(GENERATED / "full" / "helics.json", fast_forward_s=30.0)
    leak = {"zone": "tank", "rate": "high", "duration": 3600}
    building = src.fed.feds["building"]
    assert building.dispatch_event(ScenarioEvent(type="co2-leak", params=leak))

    def after(seconds: float) -> tuple[Frame, str]:
        src.advance_to(src.fed.t + seconds)
        src.publish()
        f = src.frame()
        assert f is not None
        return f, " / ".join(x.text for x in f.findings)

    for _ in range(300):
        f, _ = after(5.0)
        if f.cellar.air.horn_strobe:
            break
    air = f.cellar.air
    assert air.horn_strobe and air.area_exhaust and not any(air.tiers)
    assert air.areas[0].ppm >= 30000.0 and air.shutoff_ok is False
    f, texts = after(HOLD_S + 1)
    assert "CO2 at the bulk tank" in texts and "shutoff relay is open" in texts
    assert "silent" not in texts
    write = {"tag": "bas-vent.horn_strobe", "value": False}
    assert building.handle_message(json.dumps(write))
    after(1.0)
    f, texts = after(HOLD_S + 1)
    assert f.cellar.air.horn_strobe is False and "horns and strobes are silent" in texts


@pytest.mark.parametrize(
    ("plant", "name", "present"),
    [
        ("full", None, True),
        ("fleet/fr", "Front Range", True),
        ("fleet/ep", "Eastern Plains", True),
        ("fleet/cs", "Colorado Springs", False),
        ("fleet/fc", "Fort Collins", False),
    ],
)
def test_the_frame_names_the_site_and_says_whether_it_has_a_power_system_of_its_own(
    monkeypatch: pytest.MonkeyPatch, plant: str, name: str | None, present: bool
) -> None:
    helics = GENERATED / plant / "helics.json"
    offline = LocalSource(helics, fast_forward_s=1.0).frame()
    assert offline is not None and offline.power.present is present
    assert offline.site_name == name
    # In the range, cm-viz.service starts the command with the site's helics.json.
    served: list[SimctlSource] = []

    async def serve(source: SimctlSource, *_: Any) -> None:
        served.append(source)

    monkeypatch.setattr(cli, "run", serve)
    monkeypatch.setattr(SimctlSource, "start", lambda _: None)
    assert cli.main(["--helics", str(helics)]) == 0
    (src,) = served
    monkeypatch.setattr(src, "fetch", lambda: StateSnapshot(seq=4, wall_time=time.time()))
    src.poll_once()
    in_the_range = src.frame()
    assert in_the_range is not None and in_the_range.power.present is present
    assert in_the_range.site_name == name


def test_without_the_file_a_plant_has_a_power_system_and_no_name() -> None:
    for path in (None, Path("/nonexistent/helics.json")):
        assert has_power(path)
        assert site_name(path) is None


@pytest.mark.parametrize("site", ["fr", "ep", "cs", "fc"])
def test_a_dead_battery_of_the_detection_panel_shows_at_every_site(site: str) -> None:
    """Two of the sites have no power federate, so the snapshot has no bus of EP-1."""
    from cherrymountain_sim.federate import ScenarioEvent

    src = LocalSource(GENERATED / "fleet" / site / "helics.json", fast_forward_s=5.0)
    event = ScenarioEvent(type="gas-detection", params={"action": "battery-fail"})
    assert src.fed.feds["building"].dispatch_event(event)
    for _ in range(int(HOLD_S) + 5):
        src.advance_to(src.fed.t + 1.0)
        src.publish()
    f = src.frame()
    assert f is not None and f.cellar.air.detection_trouble
    assert ["standby battery" in x.text for x in f.findings] == [True]


def test_a_battery_in_thermal_runaway_is_a_finding() -> None:
    from cherrymountain_sim.federate import ScenarioEvent

    src = LocalSource(GENERATED / "full" / "helics.json", fast_forward_s=10.0)
    event = ScenarioEvent(type="bess-thermal", params={"action": "start"})
    assert src.fed.feds["power"].dispatch_event(event)
    while not src.fed.values["power/bess-pcs.fault"]:
        assert src.fed.t < 900.0
        src.advance_to(src.fed.t + 10.0)
    src.publish()
    f = src.frame()
    assert f is not None and f.power.bess_fault
    assert any(x.scene == "power" and x.text.startswith("BESS fault") for x in f.findings)


def test_poller_survives_any_error_and_reports_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """A truncated reply (http.client.IncompleteRead, not an OSError), a bad
    document, or a bug past the fetch must not kill the poller: it keeps
    polling, recovers, and reports the problem through health() (which
    /healthz serves) once it has lasted STALE_AFTER_S."""
    import http.client

    from cherrymountain_viz import sources

    monkeypatch.setattr(sources, "STALE_AFTER_S", 0.3)
    src = SimctlSource("http://127.0.0.1:9", poll_s=0.02)
    state = {"n": 0, "broken": False}

    def fetch() -> sources.StateSnapshot:
        state["n"] += 1
        if state["broken"] or state["n"] <= 3:
            raise http.client.IncompleteRead(b"partial")
        if state["n"] == 4:
            raise RuntimeError("bad snapshot")
        return sources.StateSnapshot(
            seq=state["n"], t_s=float(state["n"]), wall_time=time.time(), values={}
        )

    real_build = sources.build_frame
    builds = {"n": 0}

    def flaky_build(*args: Any, **kwargs: Any) -> Frame:
        builds["n"] += 1
        if builds["n"] == 1:
            raise ValueError("a bug past the fetch")
        return real_build(*args, **kwargs)

    monkeypatch.setattr(src, "fetch", fetch)
    monkeypatch.setattr(sources, "build_frame", flaky_build)
    src.start()
    try:
        deadline = time.monotonic() + 5
        while (f := src.frame()) is None or f.seq < 8:
            assert time.monotonic() < deadline
            time.sleep(0.02)
        assert src.is_alive() and src.health() is None and not f.stale
        state["broken"] = True
        time.sleep(0.6)
        assert src.is_alive()
        problem = src.health()
        assert problem is not None and "IncompleteRead" in problem
        last = src.frame()
        assert last is not None and last.stale
    finally:
        src.stop.set()
        src.join(5)
    assert src.health() == "the sim-ctl poller stopped"

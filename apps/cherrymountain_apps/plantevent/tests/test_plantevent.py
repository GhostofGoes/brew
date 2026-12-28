"""The plantevent component: metadata, tunnel lookup, and a stage against a
local stand-in for the sim-ctl event API."""

from __future__ import annotations

import ast
import io
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, get_args
from unittest.mock import MagicMock

import pytest
from phenix_apps.apps.scorch.app import validate_metadata
from phenix_apps.testing.readme import readme_components

from cherrymountain_apps import simctl
from cherrymountain_apps.plantevent import plantevent
from cherrymountain_apps.plantevent.plantevent import (
    Jam,
    PlantEvent,
    PlantEventMetadata,
)

README: Path = Path(__file__).parents[1] / "README.md"
REPO: Path = Path(__file__).parents[4]


# ---------------------------------------------------------------- metadata


def test_readme_has_examples() -> None:
    assert len(readme_components(README, "plantevent")) == 8


@pytest.mark.parametrize(
    "cmp", readme_components(README, "plantevent"), ids=lambda c: c["name"]
)
def test_readme_examples_are_valid_and_clean(cmp: dict[str, Any]) -> None:
    _, warnings = validate_metadata(PlantEventMetadata, cmp["metadata"], cmp["name"])
    assert warnings == []


def test_defaults() -> None:
    config, _ = validate_metadata(
        PlantEventMetadata, {"events": [{"event": "jam"}]}, "p"
    )
    assert (
        config.sim_ctl.hostname,
        config.sim_ctl.port,
        config.sim_ctl.create_tunnel,
    ) == ("sim-ctl", 8081, True)
    assert config.events[0].model_dump() == {
        "event": "jam",
        "machine": "labeler",
        "duration": 300.0,
    }


def test_a_jam_can_name_every_machine_of_the_simulation() -> None:
    """The keg machine and the date coder had an alarm and no event to train it."""
    source = (REPO / "sim/cherrymountain_sim/simctl.py").read_text(encoding="utf-8")
    [machines] = [
        ast.literal_eval(node.value)
        for node in ast.parse(source).body
        if isinstance(node, ast.AnnAssign)
        and node.value is not None
        and ast.unparse(node.target) == "JAM_MACHINES"
    ]
    assert set(get_args(Jam.model_fields["machine"].annotation)) == set(machines)


def test_the_life_safety_events_match_the_sim_api() -> None:
    """Every life-safety event (DESIGN.md 6.7, 18A.3) with its defaults, as the
    sim-ctl event API expects them."""
    config, _ = validate_metadata(
        PlantEventMetadata,
        {
            "events": [
                {"event": "co2-leak", "zone": "tank"},
                {"event": "gas-detection"},
                {"event": "gas-detection", "action": "battery-fail"},
                {"event": "refrigerant-leak", "action": "recharge"},
                {"event": "bess-thermal"},
            ]
        },
        "p",
    )
    assert [e.model_dump() for e in config.events] == [
        {"event": "co2-leak", "zone": "tank", "rate": "high", "duration": 600.0},
        {"event": "gas-detection", "action": "fail"},
        {"event": "gas-detection", "action": "battery-fail"},
        {"event": "refrigerant-leak", "action": "recharge", "rate": "medium"},
        {"event": "bess-thermal", "action": "start"},
    ]


def test_genset_exercise_and_cip_panel_defaults() -> None:
    """The two events the sim-ctl API accepted before this component knew them."""
    config, _ = validate_metadata(
        PlantEventMetadata,
        {"events": [{"event": "genset-exercise"}, {"event": "cip-panel", "circuit": "fv102"}]},
        "p",
    )
    assert [e.model_dump() for e in config.events] == [
        {"event": "genset-exercise", "action": "start", "load_bank_kw": 0.0, "duration": 1800.0},
        {"event": "cip-panel", "circuit": "fv102"},
    ]


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        ({}, "events: Field required"),
        (
            {"events": [{"event": "genset-exercise", "load_bank_kw": 150}]},
            "load_bank_kw: Input should be less than or equal to 100",
        ),
        (
            {"events": [{"event": "cip-panel", "circuit": "fv105"}]},
            "circuit: Input should be",
        ),
        ({"events": [{"event": "co2-leak"}]}, "co2-leak.zone: Field required"),
        ({"events": [{"event": "withdraw-batch"}]}, "withdraw-batch.batch_id: Field required"),
        (
            {"events": [{"event": "refrigerant-leak", "action": "vent"}]},
            "action: Input should be",
        ),
        ({"events": []}, "events: List should have at least 1 item"),
        ({"events": [{"event": "outage"}]}, "does not match any of the expected tags"),
        (
            {"events": [{"event": "utility-breaker"}]},
            "events.0.utility-breaker.action: Field required",
        ),
        (
            {"events": [{"event": "weather-step", "delta_f": "5"}]},
            "delta_f: Input should be a valid number",
        ),
        (
            {"events": [{"event": "co2-release", "fv": "fv102"}]},
            "fv: Input should be 'FV-101'",
        ),
        (
            {"events": [{"event": "co2-release", "fv": "FV-105"}]},
            "fv: Input should be 'FV-101'",
        ),
        (
            {"events": [{"event": "jam"}], "sim_ctl": {"port": 0}},
            "sim_ctl.port: Input should be greater than or equal to 1",
        ),
        (
            {"events": [{"event": "jam"}], "check_health": "false"},
            "check_health: Input should be a valid boolean",
        ),
    ],
)
def test_bad_metadata_fails(metadata: dict[str, Any], expected: str) -> None:
    with pytest.raises(ValueError, match="invalid metadata for component 'p'") as info:
        validate_metadata(PlantEventMetadata, metadata, "p")
    assert expected in str(info.value)


def accepts(model: Any, value: Any) -> bool:
    try:
        model.model_validate(value)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("duration", [-1, 0, 0.5, 86400, 86401])
@pytest.mark.parametrize(
    "event",
    [
        {"event": "jam"},
        {"event": "co2-release", "fv": "FV-102"},
        {"event": "co2-leak", "zone": "tank"},
        {"event": "genset-exercise"},
        {"event": "weather-step", "delta_f": 5},
    ],
    ids=lambda e: e["event"],
)
def test_durations_have_the_limits_of_the_sim_api(
    event: dict[str, Any], duration: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A value only the API refuses would fail the stage after its earlier
    events went out."""
    monkeypatch.syspath_prepend(str(REPO / "sim"))
    from cherrymountain_sim.simctl import EventRequest

    body = {**event, "duration": duration}
    assert accepts(PlantEventMetadata, {"events": [body]}) is accepts(EventRequest, body)


def test_the_vessels_are_the_ones_of_the_cellar_model() -> None:
    known = set(get_args(plantevent.Vessel))
    for variant in ("full", "lite"):
        path = REPO / "topology" / "plant" / "generated" / variant / "helics.json"
        cellar = json.loads(path.read_text())["federates"]["cellar"]
        assert {v.replace("-", "") for v in known} == set(cellar["sim"]["initial_state"])


def test_unknown_keys_warn_with_did_you_mean() -> None:
    _, warnings = validate_metadata(
        PlantEventMetadata,
        {
            "events": [{"event": "co2-release", "fv": "FV-102", "rat": "low"}],
            "intrval": 3,
        },
        "p",
    )
    assert warnings == [
        "intrval: unknown key, ignored. Fix: remove it (did you mean 'interval'?)",
        "events.0.rat: unknown key, ignored. Fix: remove it (did you mean 'rate'?)",
    ]


# ---------------------------------------------------------------- tunnel lookup


def tunnels(*rows: list[str], host: str = "mm-head") -> list[dict[str, Any]]:
    return [
        {
            "Host": host,
            "Header": ["id", "src port", "dst", "dst port"],
            "Tabular": [list(r) for r in rows],
        }
    ]


def test_resolve_finds_the_random_host_port(monkeypatch: pytest.MonkeyPatch) -> None:
    mm = MagicMock()
    mm.cc_tunnel_list.return_value = tunnels(
        ["1", "52424", "127.0.0.1", "3000"], ["2", "57571", "127.0.0.1", "8081"]
    )
    monkeypatch.setattr(simctl, "is_headnode", lambda mm, host: True)
    ep = simctl.resolve(mm, "sim-ctl", 8081, create=False)
    assert (ep.host, ep.port, ep.cluster_host, ep.created) == (
        "127.0.0.1",
        57571,
        "mm-head",
        False,
    )
    mm.cc_tunnel.assert_not_called()


def test_resolve_uses_the_compute_node_for_a_remote_vm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mm = MagicMock()
    mm.cc_tunnel_list.return_value = tunnels(
        ["2", "61480", "127.0.0.1", "8081"], host="compute-3"
    )
    monkeypatch.setattr(simctl, "is_headnode", lambda mm, host: False)
    assert simctl.resolve(mm, "sim-ctl", 8081).url == "http://compute-3:61480"


def test_resolve_without_tunnel_and_without_create_fails() -> None:
    mm = MagicMock()
    mm.cc_tunnel_list.return_value = tunnels(["1", "52424", "127.0.0.1", "3000"])
    with pytest.raises(simctl.TunnelError, match="no cc tunnel to sim-ctl:8081"):
        simctl.resolve(mm, "sim-ctl", 8081, create=False)


def test_resolve_creates_a_tunnel_like_phenix(monkeypatch: pytest.MonkeyPatch) -> None:
    mm = MagicMock()
    created: list[tuple[Any, ...]] = []

    def tunnel(vm: str, src: int, host: str, dst: int) -> None:
        if not created:
            created.append(("taken", src))
            raise RuntimeError("listen tcp :x: bind: address already in use")
        created.append((vm, src, host, dst))
        mm.cc_tunnel_list.return_value = tunnels(["1", str(src), host, str(dst)])

    mm.cc_tunnel_list.return_value = []
    mm.cc_tunnel.side_effect = tunnel
    monkeypatch.setattr(
        simctl.utils, "mm_cc_client_locate", lambda mm, vm, grace: ("uuid", "mm-head")
    )
    monkeypatch.setattr(simctl, "is_headnode", lambda mm, host: True)
    ep = simctl.resolve(mm, "sim-ctl", 8081)
    vm, src, host, dst = created[-1]
    assert (vm, host, dst) == ("sim-ctl", "127.0.0.1", 8081)
    assert simctl.PORT_BASE <= src < simctl.PORT_BASE + simctl.PORT_RANGE
    assert (ep.port, ep.created) == (src, True)


def test_resolve_without_c2_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    mm = MagicMock()
    mm.cc_tunnel_list.side_effect = RuntimeError("no such client")

    def no_client(mm: Any, vm: str, grace: float) -> Any:
        raise TimeoutError(vm)

    monkeypatch.setattr(simctl.utils, "mm_cc_client_locate", no_client)
    with pytest.raises(simctl.TunnelError, match="no active C2 client"):
        simctl.resolve(mm, "sim-ctl", 8081)


# ---------------------------------------------------------------- a stage


class StandIn(BaseHTTPRequestHandler):
    """The event API contract, recorded."""

    posted: list[Any] = []  # noqa: RUF012 - shared by the handler instances
    #: The kind of event the API refuses.
    refuse: str | None = None
    #: Health replies, in order; the last one repeats.
    health: list[Any] = []  # noqa: RUF012 - shared by the handler instances

    def _reply(self, code: int, body: Any) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path != "/api/v1/health":
            self._reply(404, {"error": "not found"})
            return
        replies = StandIn.health
        self._reply(200, replies.pop(0) if len(replies) > 1 else replies[0])

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/api/v1/events" or body.get("event") == StandIn.refuse:
            self._reply(400, {"error": f"{body.get('event')} is refused here"})
            return
        StandIn.posted.append(body)
        self._reply(202, {"id": f"ev-{len(StandIn.posted)}", "accepted": True})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


@pytest.fixture
def api() -> Iterator[int]:
    StandIn.posted = []
    StandIn.refuse = None
    StandIn.health = [{"status": "ok", "sim_time": "2026-07-15T05:00:00", "step_age_s": 0.4}]
    server = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


def experiment(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "spec": {
            "experimentName": "cherrymountain-ci",
            "baseDir": "/tmp/unused",
            "topology": {"nodes": []},
            "scenario": {
                "apps": [
                    {
                        "name": "scorch",
                        "metadata": {
                            "components": [
                                {
                                    "name": "outage",
                                    "type": "plantevent",
                                    "metadata": metadata,
                                }
                            ],
                            "runs": [
                                {
                                    "configure": [],
                                    "start": ["outage"],
                                    "stop": [],
                                    "cleanup": [],
                                }
                            ],
                        },
                    }
                ]
            },
        }
    }


def run_stage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, metadata: dict[str, Any], mm: Any
) -> Path:
    monkeypatch.setenv("PHENIX_FILES_DIR", str(tmp_path))
    monkeypatch.setattr(
        "sys.argv",
        ["phenix-scorch-component-plantevent", "start", "outage", "0", "0", "0"],
    )
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(experiment(metadata))))
    monkeypatch.setattr(PlantEvent, "mm", property(lambda self: mm))
    PlantEvent()
    return tmp_path / "scorch" / "run-0" / "outage" / "loop-0-count-0"


def test_start_posts_through_the_looked_up_port(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mm = MagicMock()
    mm.cc_tunnel_list.return_value = tunnels(["2", str(api), "127.0.0.1", "8081"])
    monkeypatch.setattr(simctl, "is_headnode", lambda mm, host: True)
    events = [
        {"event": "utility-breaker", "action": "open"},
        {"event": "co2-release", "fv": "FV-102"},
    ]
    out = run_stage(monkeypatch, tmp_path, {"events": events}, mm)
    assert StandIn.posted == [
        {"event": "utility-breaker", "action": "open"},
        {"event": "co2-release", "fv": "FV-102", "rate": "high", "duration": 600.0},
    ]
    record = json.loads((out / "plantevent_start.json").read_text())
    assert [r["reply"]["id"] for r in record] == ["ev-1", "ev-2"]
    (status,) = out.glob("start-*.json")
    assert json.loads(status.read_text())["return"] == "posted 2 event(s)"
    mm.cc_tunnel_list.assert_called_once_with("sim-ctl")


def record_of(tmp_path: Path) -> Any:
    return json.loads(
        (
            tmp_path / "scorch" / "run-0" / "outage" / "loop-0-count-0" / "plantevent_start.json"
        ).read_text()
    )


def test_a_refused_event_fails_the_stage_with_the_reason(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    StandIn.refuse = "jam"
    with pytest.raises(
        RuntimeError, match=r"POST /api/v1/events: HTTP 400 \(jam is refused here\)"
    ):
        run_stage(
            monkeypatch,
            tmp_path,
            {
                "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
                "events": [{"event": "start-batch"}, {"event": "jam"}],
            },
            MagicMock(),
        )
    # The first event reached the plant, so the record holds it.
    assert [r["request"]["event"] for r in record_of(tmp_path)] == ["start-batch"]


def test_the_stage_waits_for_the_simulation_to_run(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The API answers 200 also while the federation starts or pauses."""
    monkeypatch.setattr(plantevent, "HEALTH_POLL", 0.01)
    StandIn.health = [
        {"status": "starting", "sim_time": None, "step_age_s": None},
        {"status": "stalled", "step_age_s": 12.0},
        {"status": "ok", "step_age_s": 0.2},
    ]
    run_stage(
        monkeypatch,
        tmp_path,
        {
            "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
            "events": [{"event": "jam"}],
        },
        MagicMock(),
    )
    assert len(StandIn.posted) == 1
    assert StandIn.health == [{"status": "ok", "step_age_s": 0.2}]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ({"status": "starting", "step_age_s": None}, "the simulation is starting$"),
        (
            {"status": "stalled", "step_age_s": 73.5},
            r"the simulation is stalled, its last step was 73\.5 s ago$",
        ),
        (
            {"status": "degraded", "step_age_s": 0.4, "silent": {"power": 42.0, "building": 7.5}},
            "the simulation is degraded, nothing comes from building, power$",
        ),
        ({"status": "paused"}, "the simulation is paused$"),
    ],
    ids=["starting", "stalled", "degraded", "any-other-status"],
)
def test_nothing_is_posted_to_a_simulation_that_does_not_run(
    api: int,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reply: dict[str, Any],
    reason: str,
) -> None:
    StandIn.health = [reply]
    metadata: dict[str, Any] = {
        "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
        "events": [{"event": "jam"}],
        "health_timeout": 0,
    }
    with pytest.raises(RuntimeError, match=f"no event was posted: .*{reason}"):
        run_stage(monkeypatch, tmp_path, metadata, MagicMock())
    assert StandIn.posted == []
    # check_health: false posts whatever the state is.
    run_stage(monkeypatch, tmp_path, {**metadata, "check_health": False}, MagicMock())
    assert len(StandIn.posted) == 1


def test_a_health_reply_without_a_status_counts_as_running(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    StandIn.health = [{}]
    run_stage(
        monkeypatch,
        tmp_path,
        {
            "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
            "events": [{"event": "jam"}],
            "health_timeout": 0,
        },
        MagicMock(),
    )
    assert len(StandIn.posted) == 1


def test_an_api_that_does_not_answer_fails_after_the_wait(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(
        RuntimeError, match=r"no event was posted: .*GET /api/v1/health: ConnectionError"
    ):
        run_stage(
            monkeypatch,
            tmp_path,
            {
                "sim_ctl": {"url": "http://127.0.0.1:1"},
                "events": [{"event": "jam"}],
                "health_timeout": 0,
            },
            MagicMock(),
        )


@pytest.mark.parametrize("no_proxy", [None, "headnode"])
def test_the_api_is_reached_without_the_proxy_of_the_site(
    api: int, monkeypatch: pytest.MonkeyPatch, no_proxy: str | None
) -> None:
    """phenix passes its HTTP_PROXY on, and no NO_PROXY need name the tunnel's host."""
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        if no_proxy is not None:
            monkeypatch.setenv(name, no_proxy)
    assert simctl.EventApi(f"http://127.0.0.1:{api}", 5.0).health()["status"] == "ok"


def test_url_skips_the_tunnel_lookup(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mm = MagicMock()
    run_stage(
        monkeypatch,
        tmp_path,
        {
            "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
            "events": [{"event": "weather-step", "delta_f": -12.5}],
        },
        mm,
    )
    assert StandIn.posted == [
        {"event": "weather-step", "delta_f": -12.5, "duration": 0.0}
    ]
    mm.cc_tunnel_list.assert_not_called()


def test_unknown_keys_are_not_sent(
    api: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_stage(
        monkeypatch,
        tmp_path,
        {
            "sim_ctl": {"url": f"http://127.0.0.1:{api}"},
            "events": [{"event": "start-batch", "recipee": "x"}],
        },
        MagicMock(),
    )
    assert StandIn.posted == [
        {"event": "start-batch", "recipe": "fire-of-the-phenix", "brews": 2}
    ]


def test_headnode_check_without_the_phenix_apps_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Upstream phenix-apps has no is_headnode; the fork does.
    monkeypatch.delattr(simctl.utils, "is_headnode", raising=False)
    monkeypatch.setattr(simctl.socket, "gethostname", lambda: "range-phenix")
    assert simctl.is_headnode(MagicMock(), "range-minimega")
    assert not simctl.is_headnode(MagicMock(), "compute-3")
    assert simctl.connect_host(MagicMock(), "range") == "127.0.0.1"

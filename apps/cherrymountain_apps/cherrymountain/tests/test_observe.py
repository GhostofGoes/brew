"""post-start, running, and cleanup on the ci experiment, with minimega and
the sim-ctl event API faked."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from phenix_apps.common import utils

from cherrymountain_apps import simctl
from cherrymountain_apps.cherrymountain import kpi
from cherrymountain_apps.cherrymountain.app import CherryMountain
from cherrymountain_apps.cherrymountain.tests.conftest import RunApp, app_block


class FakeVms:
    """Answers the provisioning checks the app runs through cc, as miniccc
    does: it runs the command's words as an argument vector, with no shell
    (cmd/miniccc/commands.go), so every word after ``systemctl is-active`` is
    a unit name and gets a line of output."""

    def __init__(self, states: Mapping[str, str | dict[str, str]]) -> None:
        #: vm -> one state for every unit, or a state per unit (others inactive).
        self.states: Mapping[str, str | dict[str, str]] = states
        self.commands: list[tuple[str, str]] = []

    def __call__(
        self, app: CherryMountain, vm: str, cmd: str, timeout: float, grace: float
    ) -> dict[str, Any]:
        self.commands.append((vm, cmd))
        if vm not in self.states:
            raise TimeoutError("no C2 client")
        units = (
            cmd.split("systemctl is-active ", 1)[1].split() if "is-active" in cmd else []
        )
        state = self.states[vm]
        if isinstance(state, dict):
            lines = [state.get(u, "inactive") for u in units]
        else:
            lines = [state for _ in units] or [state]
        # systemctl is-active exits 0 only when every unit is active.
        code = 0 if lines and all(line == "active" for line in lines) else 3
        return {"exitcode": code, "stdout": "\n".join(lines), "stderr": ""}


@pytest.fixture
def mm(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock(name="minimega")
    monkeypatch.setattr(CherryMountain, "mm", property(lambda self: fake))
    return fake


def patch_exec(monkeypatch: pytest.MonkeyPatch, fake: FakeVms) -> None:
    monkeypatch.setattr(CherryMountain, "_exec", lambda self, *args: fake(self, *args))


def status(app: CherryMountain) -> dict[str, Any]:
    return app.experiment.status.apps.cherrymountain.to_dict()


def test_post_start_records_pending_and_no_kpis(
    run_app: RunApp, mm: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeVms(
        {"plc-cellar": "activating", "scada-fuxa": "inactive", "sim-process": "active"}
    )
    patch_exec(monkeypatch, fake)
    mm.cc_tunnel_list.return_value = []
    app = run_app("post-start")
    st = status(app)
    assert st["stage"] == "post-start"
    prov = st["provisioning"]
    assert prov["plc-cellar"]["state"] == "pending"
    assert prov["sim-process"] == {"state": "provisioned"}
    assert prov["sim-ctl"] == {"state": "not-checked"}
    assert prov["rio-cellar"] == {"state": "not-checked"}
    # Only the hosts that have a unit to check count.
    assert st["provisioned"] == "1/3"
    assert st["kpis"]["available"] is False
    assert "no tunnel to sim-ctl:8081" in st["kpis"]["reason"]
    assert (
        "sim-process",
        "systemctl is-active cm-federate@cellar.service cm-cellar.service",
    ) in fake.commands
    # No shell runs the command, so it holds no shell syntax.
    assert not any(set(cmd) & set("|&;<>$`") for _, cmd in fake.commands)


@pytest.mark.parametrize("stage", ["post-start", "running"])
def test_a_vm_that_is_set_not_to_boot_does_not_count(
    experiment: dict[str, Any],
    run_app: RunApp,
    mm: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """The status stayed at 2/3 for as long as the experiment ran, and each check waited
    for the client of that VM. One that phenix does not boot because its disk image is
    missing still counts: nobody left it out."""
    mm.cc_tunnel_list.return_value = []
    fake = FakeVms({"plc-cellar": "active", "scada-fuxa": "active"})
    patch_exec(monkeypatch, fake)
    exp = copy.deepcopy(experiment)
    (node,) = [
        n
        for n in exp["spec"]["topology"]["nodes"]
        if n["general"]["hostname"] == "sim-process"
    ]
    node["general"]["do_not_boot"] = True
    st = status(run_app(stage, exp))
    assert st["provisioned"] == "2/2"
    left: dict[str, str] = {"state": "not-checked", "detail": "does not boot"}
    assert st["provisioning"]["sim-process"] == left
    assert "sim-process" not in {vm for vm, _ in fake.commands}

    node["annotations"] = {"phenix/do-not-boot-reason": "missing disk image"}
    st = status(run_app(stage, exp))
    assert st["provisioned"] == "2/3"
    assert st["provisioning"]["sim-process"]["state"] == "unreachable"


def test_a_federate_run_by_its_legacy_unit_counts_as_provisioned(
    run_app: RunApp, mm: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ci topology still injects cm-cellar.service, and 60-cm-federates.sh
    then does not start cm-federate@cellar: the host is provisioned all the
    same, and a failed legacy unit is a failure."""
    mm.cc_tunnel_list.return_value = []
    patch_exec(monkeypatch, FakeVms({"sim-process": {"cm-cellar.service": "active"}}))
    assert status(run_app("post-start"))["provisioning"]["sim-process"] == {
        "state": "provisioned"
    }
    patch_exec(monkeypatch, FakeVms({"sim-process": {"cm-cellar.service": "failed"}}))
    assert status(run_app("post-start"))["provisioning"]["sim-process"] == {
        "state": "failed",
        "detail": "cm-federate@cellar.service",
    }
    patch_exec(monkeypatch, FakeVms({"sim-process": {}}))
    assert status(run_app("post-start"))["provisioning"]["sim-process"] == {
        "state": "pending",
        "detail": "cm-federate@cellar.service=inactive",
    }


@pytest.mark.parametrize("stage", ["post-start", "running"])
def test_the_ports_of_the_mirror_belong_to_the_mirror_app(
    experiment: dict[str, Any],
    run_app: RunApp,
    mm: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """The mirror app gives its GRE ports ``options:df_default=false`` in the command
    that adds them, so this app runs nothing on a cluster host."""
    exp: dict[str, Any] = copy.deepcopy(experiment)
    exp["spec"]["scenario"]["apps"].insert(
        0,
        {
            "name": "mirror",
            "metadata": {"mirrorBridge": "cherrymtn"},
            "hosts": [{"hostname": "plc-cellar", "metadata": {"interface": "mirror"}}],
        },
    )
    exp["status"]["schedules"] = {"plc-cellar": "node1"}
    exp["status"].setdefault("apps", {})["mirror"] = {
        "mirrors": {"plc-cellar": {"mirrorName": "gre1", "mirrorBridge": "cherrymtn"}}
    }
    mm.cc_tunnel_list.return_value = []
    mm.host.return_value = [{"Host": "node1", "Header": ["name"], "Tabular": [["node1"]]}]
    patch_exec(monkeypatch, FakeVms({}))
    sent: list[str] = []
    monkeypatch.setattr(utils, "_mm_socket_cmd", lambda cmd, **_: sent.append(cmd) or [])
    assert "mirror" not in status(run_app(stage, exp))
    assert sent == []


def test_running_reads_kpis_through_the_tunnel(
    run_app: RunApp, mm: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_exec(
        monkeypatch,
        FakeVms(dict.fromkeys(("plc-cellar", "scada-fuxa", "sim-process"), "active")),
    )
    mm.cc_tunnel_list.return_value = [
        {
            "Host": "phenix-host",
            "Header": ["id", "src port", "dst", "dst port"],
            "Tabular": [
                ["1", "57571", "127.0.0.1", "8081"],
                ["2", "52424", "127.0.0.1", "3000"],
            ],
        }
    ]
    monkeypatch.setattr(simctl, "is_headnode", lambda mm, host: True)
    seen: dict[str, str] = {}

    def kpis(self: simctl.EventApi) -> dict[str, Any]:
        seen["url"] = self.base_url
        return {
            "batches_completed": 2,
            "bottles_packaged": 3968,
            "kegs_packaged": 2,
            "energy_kwh": 120.0,
            "demand_kw": 88.5,
            "ttb_bbl_packaged": 13.0,
            "genset_test_hours_year": 0.5,
        }

    monkeypatch.setattr(simctl.EventApi, "kpis", kpis)
    monkeypatch.setattr(simctl.EventApi, "health", lambda self: {"status": "ok"})
    app = run_app("running")
    st = status(app)
    assert seen["url"] == "http://127.0.0.1:57571"
    assert st["provisioned"] == "3/3"
    k = st["kpis"]
    assert k["available"] is True
    assert k["batches"] == 2
    assert k["bottles"] == 3968
    # 3968 bottles x 12 oz = 12 bbl, plus 2 half-barrel kegs = 13 bbl.
    assert k["packaged_bbl"] == 13.0
    assert k["kwh_per_bbl"] == round(120.0 / 13.0, 2)
    assert k["demand_kw"] == 88.5
    # The compliance figures pass through; a genset-exercise run's test hours
    # count against the 100 h a year of 40 CFR 60.4211(f).
    assert k["compliance"]["ttb_bbl_packaged"] == 13.0
    assert k["compliance"]["genset_test_hours_left"] == 99.5
    assert k["compliance"]["cip_runs_verified"] is None


def test_failed_unit_is_reported(
    run_app: RunApp, mm: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_exec(monkeypatch, FakeVms({"plc-cellar": "failed"}))
    mm.cc_tunnel_list.return_value = []
    st = status(run_app("running"))
    assert st["provisioning"]["plc-cellar"] == {
        "state": "failed",
        "detail": "cm-openplc-provision.service",
    }
    assert st["provisioning"]["scada-fuxa"]["state"] == "unreachable"


def test_running_asks_only_the_hosts_not_provisioned_yet(
    run_app: RunApp,
    mm: MagicMock,
    experiment: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The running stage repeats every few minutes, so a host that was provisioned
    is not asked again: a settled plant gets no cc commands from this app.
    post-start, and ``verify.recheck: all``, ask every host."""
    mm.cc_tunnel_list.return_value = []
    experiment["status"]["apps"]["cherrymountain"] = {
        "provisioning": {
            "plc-cellar": {"state": "provisioned"},
            "scada-fuxa": {"state": "pending", "detail": "x"},
            "sim-process": {"state": "unreachable"},
        }
    }
    active = dict.fromkeys(("plc-cellar", "scada-fuxa", "sim-process"), "active")

    fake = FakeVms(active)
    patch_exec(monkeypatch, fake)
    st = status(run_app("running", exp=experiment))
    assert sorted(vm for vm, _ in fake.commands) == ["scada-fuxa", "sim-process"]
    assert st["provisioned"] == "3/3"
    assert st["provisioning"]["plc-cellar"] == {"state": "provisioned"}

    fake = FakeVms(active)
    patch_exec(monkeypatch, fake)
    run_app("post-start", exp=experiment)
    assert len(fake.commands) == 3

    app_block(experiment)["metadata"]["verify"] = {"recheck": "all"}
    fake = FakeVms(active)
    patch_exec(monkeypatch, fake)
    run_app("running", exp=experiment)
    assert len(fake.commands) == 3


def test_post_start_never_fails_the_start(
    run_app: RunApp, mm: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """phenix stops the experiment when a post-start stage fails, so a check
    that cannot run at all is recorded, not raised; the running stage, which
    stops nothing, still reports it to its caller."""

    def broken(self: CherryMountain, stage: str) -> None:
        raise ConnectionRefusedError("minimega socket")

    monkeypatch.setattr(CherryMountain, "_observe", broken)
    st = status(run_app("post-start"))
    assert st["stage"] == "post-start"
    assert st["error"] == "ConnectionRefusedError"
    with pytest.raises(ConnectionRefusedError):
        run_app("running")


def test_a_pass_that_can_look_clears_the_error_of_post_start(
    run_app: RunApp,
    mm: MagicMock,
    experiment: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    experiment["status"]["apps"]["cherrymountain"] = {
        "stage": "post-start",
        "error": "ConnectionRefusedError",
    }
    patch_exec(monkeypatch, FakeVms({}))
    mm.cc_tunnel_list.return_value = []
    st = status(run_app("running"))
    assert st["stage"] == "running"
    assert "error" not in st


def test_dry_run_observes_nothing(run_app: RunApp, mm: MagicMock) -> None:
    st = status(run_app("post-start", dryrun=True))
    assert st["dryRun"] is True
    mm.cc_tunnel_list.assert_not_called()


@pytest.fixture
def started(experiment: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The experiment as phenix gives it to the cleanup stage of a stop: the
    start time is set, and minimega has the VMs."""
    experiment["status"]["startTime"] = "2026-12-24T15:00:00-07:00"
    monkeypatch.setattr("phenix_apps.common.utils.mm_vm_uuid", lambda mm, name: "uuid")
    monkeypatch.setattr("cherrymountain_apps.cherrymountain.app.VM_RECHECK", 0.0)
    return experiment


def test_cleanup_exports_to_files(
    run_app: RunApp,
    mm: MagicMock,
    started: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PHENIX_FILES_DIR", str(tmp_path / "files"))
    ran: list[tuple[str, str]] = []

    def fake_exec(
        app: CherryMountain, vm: str, cmd: str, timeout: float, grace: float
    ) -> dict[str, Any]:
        ran.append((vm, cmd))
        return {"exitcode": 0, "stdout": "", "stderr": ""}

    copied: list[tuple[str, str, str]] = []
    monkeypatch.setattr(CherryMountain, "_exec", fake_exec)
    monkeypatch.setattr(
        "phenix_apps.common.utils.mm_recv",
        lambda mm, vm, src, dst: copied.append((vm, src, dst)),
    )
    st = status(run_app("cleanup"))
    assert ran == [("scada-fuxa", "/usr/local/bin/cm-export-fuxa /tmp/cm-export")]
    folder = tmp_path / "files" / "cherrymountain"
    dest = str(folder / "20261224T220000Z" / "scada-fuxa-fuxa-export.tar.gz")
    assert copied == [("scada-fuxa", "/tmp/cm-export/fuxa-export.tar.gz", dest)]
    assert st["exports"] == {"scada-fuxa": dest}

    # The next run's stop writes beside it, not over it.
    started["status"]["startTime"] = "2026-12-25T01:02:03Z"
    again = status(run_app("cleanup"))["exports"]["scada-fuxa"]
    assert again == str(folder / "20261225T010203Z" / "scada-fuxa-fuxa-export.tar.gz")


def test_cleanup_of_a_start_that_failed_asks_no_vm(
    run_app: RunApp,
    mm: MagicMock,
    experiment: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """phenix runs the cleanup stage when a start fails, and has then recorded
    no start time. An export would wait 30 s for each VM that never ran."""
    assert experiment["status"]["startTime"] == ""
    # Also when the start failed late, with the VMs up: they hold no exercise.
    monkeypatch.setattr("phenix_apps.common.utils.mm_vm_uuid", lambda mm, name: "uuid")
    calls: list[Any] = []
    monkeypatch.setattr(CherryMountain, "_exec", lambda *a, **k: calls.append(a))
    run_app("cleanup")
    assert calls == []


def test_cleanup_skips_a_vm_that_does_not_exist(
    run_app: RunApp,
    mm: MagicMock,
    started: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(
        "phenix_apps.common.utils.mm_vm_uuid", lambda mm, name: asked.append(name)
    )
    calls: list[Any] = []
    monkeypatch.setattr(CherryMountain, "_exec", lambda *a, **k: calls.append(a))
    st = status(run_app("cleanup"))
    assert st["exports"] == {"scada-fuxa": "skipped: no such VM"}
    assert asked == ["scada-fuxa", "scada-fuxa"]
    assert calls == []


def test_cleanup_failure_is_recorded_not_raised(
    run_app: RunApp,
    mm: MagicMock,
    started: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PHENIX_FILES_DIR", str(tmp_path / "files"))
    monkeypatch.setattr(CherryMountain, "_exec", lambda *a, **k: {"exitcode": 1})
    st = status(run_app("cleanup"))
    assert st["exports"] == {"scada-fuxa": "failed: RuntimeError"}


def test_cleanup_never_fails_the_stop(
    run_app: RunApp,
    mm: MagicMock,
    started: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """phenix ends its cleanup pass at the first app that fails, which would
    skip the cleanup of every app after this one. A stop whose inputs are gone
    (the topology directory was moved) exports nothing and says so."""
    app_block(started)["metadata"]["sourceDir"] = str(tmp_path / "moved")
    calls: list[Any] = []
    monkeypatch.setattr(CherryMountain, "_exec", lambda *a, **k: calls.append(a))
    st = status(run_app("cleanup", exp=started))
    assert calls == []
    assert st["exports"] == {}
    assert st["exportError"] == "AppError"


def test_cleanup_can_be_turned_off(
    run_app: RunApp,
    mm: MagicMock,
    started: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app_block(started)["metadata"]["exportOnCleanup"] = False
    calls: list[Any] = []
    monkeypatch.setattr(CherryMountain, "_exec", lambda *a, **k: calls.append(a))
    run_app("cleanup", exp=started)
    assert calls == []


def test_status_keeps_what_an_earlier_stage_wrote(
    run_app: RunApp,
    mm: MagicMock,
    experiment: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    experiment["status"]["apps"]["cherrymountain"] = {"exports": {"x": "y"}}
    patch_exec(monkeypatch, FakeVms({}))
    mm.cc_tunnel_list.return_value = []
    st = status(run_app("running", exp=experiment))
    assert st["exports"] == {"x": "y"}
    assert "provisioning" in st


# ---------------------------------------------------------------- KPI reader


def test_kpi_reader_reports_a_bad_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        simctl,
        "resolve",
        lambda *a, **k: simctl.Endpoint(
            vm="sim-ctl", guest_port=8081, cluster_host="h", host="127.0.0.1", port=1
        ),
    )
    monkeypatch.setattr(simctl.EventApi, "kpis", lambda self: {"bottles_packaged": -4})
    got = kpi.read(MagicMock(), "sim-ctl", 8081, 1.0)
    assert got.available is False
    assert got.reason == "event API: the KPI reply has the wrong shape"


def test_kpi_reader_reports_http_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        simctl,
        "resolve",
        lambda *a, **k: simctl.Endpoint(
            vm="sim-ctl", guest_port=8081, cluster_host="h", host="127.0.0.1", port=1
        ),
    )

    def boom(self: simctl.EventApi) -> Any:
        raise simctl.ApiError("GET /api/v1/kpis: HTTP 404")

    monkeypatch.setattr(simctl.EventApi, "kpis", boom)
    got = kpi.read(MagicMock(), "sim-ctl", 8081, 1.0)
    assert got.reason == "event API: GET /api/v1/kpis: HTTP 404"


@pytest.mark.parametrize(
    ("health", "sim_time", "reason"),
    [
        (
            {"status": "starting", "sim_time": None, "step_age_s": None},
            None,
            "the simulation is starting",
        ),
        (
            {"status": "stalled", "step_age_s": 95.0},
            "2026-07-15T06:10:00-06:00",
            "the simulation is stalled, its last step was 95.0 s ago",
        ),
    ],
    ids=["starting", "stalled"],
)
def test_kpis_of_a_simulation_that_does_not_run_are_not_available(
    monkeypatch: pytest.MonkeyPatch,
    health: dict[str, Any],
    sim_time: str | None,
    reason: str,
) -> None:
    """The API answers with nulls before the first step and with the last
    values after a stall: neither describes the plant now."""
    figure: int | None = 3 if sim_time else None
    monkeypatch.setattr(
        simctl,
        "resolve",
        lambda *a, **k: simctl.Endpoint(
            vm="sim-ctl", guest_port=8081, cluster_host="h", host="127.0.0.1", port=1
        ),
    )
    monkeypatch.setattr(
        simctl.EventApi,
        "kpis",
        lambda self: {
            "sim_time": sim_time,
            "batches_completed": figure,
            "energy_kwh": figure,
        },
    )
    monkeypatch.setattr(simctl.EventApi, "health", lambda self: health)
    got = kpi.read(MagicMock(), "sim-ctl", 8081, 1.0)
    assert (got.available, got.reason, got.sim_time) == (False, reason, sim_time)
    assert got.batches is None
    assert got.compliance is None


def test_a_figure_that_a_site_cannot_give_stays_null() -> None:
    """The event API sends null for the energy and the genset of a site without
    on-site power, and for the packaging of the brewpub. From its zeros came
    0 kWh for each barrel, and 100 test hours left for a genset that is not there."""
    no_power = kpi.derive(kpi.SimKpis(bottles_packaged=0, kegs_packaged=40), "now")
    assert no_power.packaged_bbl == 20.0
    assert no_power.energy_kwh is None
    assert no_power.kwh_per_bbl is None
    assert no_power.compliance is not None
    assert no_power.compliance.genset_test_hours_left is None
    pub = kpi.derive(kpi.SimKpis(batches_completed=4), "now")
    assert (pub.batches, pub.packaged_bbl) == (4, None)


def test_kpis_json_round_trip() -> None:
    k = kpi.derive(kpi.SimKpis(bottles_packaged=0, energy_kwh=10.0), "now")
    assert json.loads(k.model_dump_json())["kwh_per_bbl"] is None

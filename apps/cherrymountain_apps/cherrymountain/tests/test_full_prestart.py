"""A whole pre-start render of the full variant: every host of the full
topology, from the committed plantgen output, program ZIPs, and FUXA builder."""

from __future__ import annotations

import stat
from pathlib import Path
from typing import Any

import pytest

from cherrymountain_apps.cherrymountain import render
from cherrymountain_apps.cherrymountain.render import Context, Injection
from cherrymountain_apps.cherrymountain.sources import Sources
from cherrymountain_apps.cherrymountain.tests.conftest import ROOT, RunApp, app_block
from cherrymountain_apps.cherrymountain.tests.test_full import ctx, full  # noqa: F401 - fixtures
from cherrymountain_apps.cherrymountain.tests.test_protocol import readme_blocks

#: Files that are private in the experiment directory but must be readable in
#: the guest, with the reason.
READABLE_IN_GUEST: dict[str, str] = {
    # PostgreSQL's entrypoint runs its init files as the postgres user.
    "/opt/cherrymountain/guacamole/initdb/50-cherrymountain.sql": "postgres init file",
}


def test_full_pre_start_renders_every_host(ctx: Context) -> None:  # noqa: F811
    plan: dict[str, list[Injection]] = render.render_all(ctx)
    # Every app host with a renderer, and every MGMT member, gets files.
    for host in ("sim-ctl", "sim-process", "sim-power", "sim-building", "plc-brewhouse",
                 "plc-cellar", "plc-packaging", "plc-utilities", "plc-power", "scada-fuxa",
                 "bas-fuxa", "historian", "ews", "hmi-brewhouse", "dmz-jump", "wazuh",
                 "rio-cellar", "bas-vent"):
        assert plan.get(host), host
    for host, injects in plan.items():
        dsts: list[str] = [i.dst for i in injects]
        assert len(dsts) == len(set(dsts)), (host, "two injections to one destination")
        for inject in injects:
            assert inject.src.is_file(), (host, inject.dst)


def test_the_hosts_of_the_readmes_full_example_render(
    run_app: RunApp, full: dict[str, Any]  # noqa: F811
) -> None:
    """A user copies these blocks into a scenario, so each must also render."""
    (example,) = readme_blocks()[1]
    given: dict[str, Any] = {h["hostname"]: h["metadata"] for h in example["hosts"]}
    hosts: list[Any] = app_block(full)["hosts"]
    assert set(given) <= {h["hostname"] for h in hosts}
    for host in hosts:
        host["metadata"] = given.get(host["hostname"], host["metadata"])
    app = run_app("configure", exp=full)
    assert app.config is not None
    assert app.sources is not None
    plan = render.render_all(app._context(app.config, app.sources))
    assert any(i.dst.endswith("/opcua.json") for i in plan["plc-brewhouse"])


@pytest.mark.parametrize("variant", ["ci", "lite", "full"])
def test_the_command_that_builds_a_program_zip_exists(variant: str) -> None:
    command: str = Sources(ROOT, variant).zip_builder("plc-cellar")
    assert (ROOT.parent / command.split()[0]).is_file()


def test_full_files_with_a_credential_are_root_only_in_the_guest(ctx: Context) -> None:  # noqa: F811
    """A file the app writes 0600 (it holds a credential) is injected 0600,
    unless a service that is not root has to read it in the guest."""
    wrong: list[str] = []
    for host, injects in render.render_all(ctx).items():
        for inject in injects:
            private: bool = stat.S_IMODE(Path(inject.src).stat().st_mode) == 0o600
            if private and inject.permissions != "0600" and inject.dst not in READABLE_IN_GUEST:
                wrong.append(f"{host}: {inject.dst} ({inject.permissions})")
    assert not wrong, "credential files injected readable by others: " + ", ".join(wrong)

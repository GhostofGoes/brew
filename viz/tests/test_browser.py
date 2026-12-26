"""Headless Chromium smoke test of the page (marked ``browser``).

Runs the bridge on the offline harness and ``browser_smoke.cjs`` against it:
each scene must get a WebGL context, render frames, and bind the data. When it
fails, ``viz/test-results/`` has a picture and the console of every open page. The
``cm-viz-browser-tests`` hook runs it in the dev container, which has Node.js,
Playwright, and Chromium::

    make container-run CMD='prek run --all-files cm-viz-browser-tests'

Where ``require('playwright')`` works in Node.js, this runs it too::

    cd viz && python -m pytest -m browser
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from cherrymountain_viz.frame import Finding, Frame, build_frame
from cherrymountain_viz.server import BackgroundServer
from cherrymountain_viz.sources import LocalSource, StaticSource

HERE: Path = Path(__file__).resolve().parent
RESULTS: Path = HERE.parent / "test-results"
GENERATED: Path = HERE.parents[1] / "topology" / "plant" / "generated"
HELICS_FULL: Path = GENERATED / "full" / "helics.json"

pytestmark = pytest.mark.browser


def _playwright_ok() -> bool:
    node = shutil.which("node")
    if node is None:
        return False
    probe = subprocess.run(  # noqa: S603 - fixed argv
        [node, "-e", "require('playwright')"], capture_output=True, check=False, cwd=HERE
    )
    return probe.returncode == 0


class EmptySource:
    """No frame yet, and a reason."""

    def frame(self) -> Frame | None:
        return None

    def health(self) -> str | None:
        return "sim-ctl snapshot unreachable: refused"


@pytest.fixture(scope="module")
def urls() -> Iterator[tuple[str, ...]]:
    """Five servers: the bridge on the offline harness (co2-attack, so every
    panel has data), one whose only frame is that harness's first frame
    marked stale (a snapshot that stopped advancing) and given every text the
    2.5D page can show, one without a frame, one whose frame comes from a
    snapshot without any value, and one with a frame of the site ``cs``, which has no
    power system of its own. So only the first runs OpenDSS, a process-wide singleton."""
    src = LocalSource(HELICS_FULL, scenario="co2-attack", speed=5.0, fast_forward_s=200.0)
    first = src.frame()
    assert first is not None
    crowded = first.model_copy(update={"stale": True}, deep=True)
    for v in crowded.cellar.vessels:
        v.psv_lifted, v.psv_gps, v.leak_gps, v.pressure_psig = True, 25.0, 40.0, 14.9
    air = crowded.cellar.air
    air.tiers, air.horn_strobe, air.relay_ok, air.shutoff_ok = [True] * 3, True, False, False
    air.sensors_ppm = [38218.0] * 4
    for area in air.areas:
        area.ppm = 34567.0
    for fan in air.fans:
        fan.commanded, fan.running = True, False
    p = crowded.power
    p.utility_ok, p.gen_running, p.ats_on_emergency, p.bess_fault = False, True, True, True
    p.buses = dict.fromkeys(p.buses, False)
    # An attack gives five, and six are more than one column of the panel holds.
    crowded.findings = [Finding(level="alarm", scene="cellar", text="It is off. " * 10)] * 6
    stale = BackgroundServer(StaticSource(crowded))
    src.start()
    blank = build_frame({}, seq=1, source="t", sim_t_s=0, sim_time=None, sampled_wall_ms=0)
    no_power = LocalSource(GENERATED / "fleet" / "cs" / "helics.json", fast_forward_s=5.0).frame()
    assert no_power is not None
    servers = [
        BackgroundServer(src),
        stale,
        BackgroundServer(EmptySource()),
        BackgroundServer(StaticSource(blank)),
        BackgroundServer(StaticSource(no_power)),
    ]
    yield tuple(s.start() for s in servers)
    for s in servers:
        s.stop()
    src.stop.set()


needs_browser = pytest.mark.skipif(not _playwright_ok(), reason="node with the playwright package is needed")


def _smoke(urls: tuple[str, ...], results: Path, **env: str) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node") or "node"
    return subprocess.run(  # noqa: S603 - fixed argv
        [node, str(HERE / "browser_smoke.cjs"), *urls],
        capture_output=True,
        text=True,
        timeout=720,  # the script gives up after 540 s, and then takes its pictures
        check=False,
        cwd=HERE,
        env={**os.environ, "CM_BROWSER_RESULTS": str(results), **env},
    )


@needs_browser
def test_every_scene_renders_with_data(urls: tuple[str, ...]) -> None:
    shutil.rmtree(RESULTS, ignore_errors=True)
    run = _smoke(urls, RESULTS)
    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout.count('"webgl":2') + run.stdout.count('"webgl":1') >= 4
    assert run.stdout.count('"stale_layout":"ok"') == 2


@needs_browser
def test_a_run_that_does_not_end_leaves_a_picture_and_the_console(tmp_path: Path) -> None:
    """A page that hangs holds the script for ever. When only the time limit above ended it,
    CI had nothing to show."""
    page = "data:text/html,<script>console.log('no frame comes')</script>"
    run = _smoke((page,) * 5, tmp_path, CM_BROWSER_DEADLINE_MS="15000")
    assert run.returncode == 1
    failure = (tmp_path / "failure.txt").read_text()
    assert "not done after 15 s" in failure and "log: no frame comes" in failure
    assert (tmp_path / "page-1.png").stat().st_size > 0

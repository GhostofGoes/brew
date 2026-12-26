"""The labels of the 3D scenes: every text fits its label, no label covers another or
goes under a panel of the page, and red means that something is wrong.

``scene_labels.mjs`` builds the real scenes in Node, without a browser or WebGL.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

import pytest
from pydantic import BaseModel
from test_frame import HELICS_FULL, frame, snapshot

from cherrymountain_viz.frame import Frame, OperatorView
from cherrymountain_viz.server import WEB
from cherrymountain_viz.sources import load_buses

NODE: str | None = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node (22 or later) is needed")

GREEN, MUTED, RED = "#5cc98a", "#9aa4ae", "#ff6b5e"
AMBER, OFF = "#ffb020", "#555b62"  # COLORS.warn and COLORS.off of common.js


class Line(BaseModel):
    """A line of a label: its letters' size and its left and right ends, in pixels."""

    text: str
    color: str
    px: float
    x: tuple[float, float]


class Label(BaseModel):
    """A label's lines and its box in the window."""

    lines: list[Line]
    x: tuple[float, float]
    y: tuple[float, float]


class Lamp(BaseModel):
    """A lamp of the scene: its center in the window, and if something hides it."""

    name: str
    color: str
    hidden: bool
    x: float
    y: float


class Found(BaseModel):
    """What the page shows for a job."""

    labels: list[Label]
    lamps: list[Lamp]


class Job(NamedTuple):
    scene: str
    frame: Frame
    view: str = "truth"
    size: tuple[int, int] = (1600, 900)


def scenes(*jobs: Job) -> list[Found]:
    sent = [{**j._asdict(), "frame": j.frame.model_dump()} for j in jobs]
    run = subprocess.run(  # noqa: S603 - fixed argv
        [NODE or "node", str(Path(__file__).with_name("scene_labels.mjs"))],
        input=json.dumps(sent),
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    return [Found.model_validate(found) for found in json.loads(run.stdout)]


def labels(*jobs: Job) -> list[list[Label]]:
    return [found.labels for found in scenes(*jobs)]


def plant() -> Frame:
    """The cellar's six vessels and every bus, in normal running."""
    f = frame(snapshot(**{f"sim/load.{name}.kw": 35.5 for name in load_buses(HELICS_FULL)}))
    fv, bbt = f.cellar.vessels
    f.cellar.vessels = [
        v.model_copy(update={"id": f"{v.id[:-1]}{i}", "label": f"{v.label[:-1]}{i}"})
        for v, n in ((fv, 4), (bbt, 2))
        for i in range(1, n + 1)
    ]
    return f


def attack() -> Frame:
    """The same with the longest texts: a release, the fans stopped, no utility."""
    f = plant()
    air, p = f.cellar.air, f.power
    air.sensors_ppm, air.tiers, air.relay_ok = [38218.0] * 4, [True] * 3, False
    for v in f.cellar.vessels:
        v.glycol_valves, v.pressure_psig = [True] * len(v.glycol_valves), 14.9
        if v.kind == "fv":
            v.leak_gps, v.spund_sp_psig = 40.0, 27.9
    for fan in air.fans:
        fan.commanded = True
    f.operator = OperatorView(
        source="test", co2_sensors_ppm=[12879.0] * 4, tiers=[False] * 3, fans_running=[False] * 2
    )
    p.utility_ok, p.utility_tripped, p.bess_fault, p.bess_cell_temp_f = False, True, True, 1112.0
    p.gen_running, p.gen_kw, p.ats_on_emergency = True, 113.0, True
    p.buses = {bus: bus == "ep1" for bus in set(load_buses(HELICS_FULL).values())}
    return f


def overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > 1  # a shared edge is not an overlap


@pytest.mark.parametrize("scene", ["cellar", "fermenters", "power"])
def test_every_label_can_be_read(scene: str) -> None:
    for found in labels(Job(scene, plant()), Job(scene, attack())):
        assert len(found) >= 12
        for label in found:
            for line in label.lines:
                assert label.x[0] <= line.x[0] and line.x[1] <= label.x[1], line.text
                assert line.px >= 9, line.text
        for a, b in combinations(found, 2):
            hit = overlap(a.x, b.x) and overlap(a.y, b.y)
            assert not hit, f"{a.lines[0].text} and {b.lines[0].text}"


@pytest.mark.parametrize(
    "size",
    [
        *((1280, 600), (1366, 650), (1536, 730)),  # a laptop's screen, less the browser's bars
        *((1280, 720), (1440, 900), (1600, 900), (1920, 950), (1920, 1080)),
    ],
    ids=str,
)
@pytest.mark.parametrize("scene", ["cellar", "fermenters", "power"])
def test_no_label_is_under_a_panel_or_cut_by_the_edge(scene: str, size: tuple[int, int]) -> None:
    css = (WEB / "style.css").read_text()
    side = re.search(r"\.side \{ top: (\d+)px; right: (\d+)px; width: (\d+)px", css)
    assert side is not None
    top, right, width = map(int, side.groups())
    covered: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {
        "side panel": ((size[0] - right - width, size[0]), (top, size[1])),
        # Its box is as large as its text: this is with "offline harness · full".
        "clock panel": ((0, 323), (top, 145)),
        # With the two lines that a long name of the graphics driver takes.
        "status panel": ((0, 10 + 0.6 * size[0]), (size[1] - 63, size[1])),
    }
    for found in labels(Job(scene, plant(), size=size), Job(scene, attack(), size=size)):
        for label in found:
            name = label.lines[0].text
            for panel, (x, y) in covered.items():
                assert not (overlap(label.x, x) and overlap(label.y, y)), f"{name}: {panel}"
            # In the Fermenters scene, some of the room is out of sight.
            assert label.x[0] >= 0 or label.x[1] <= 0, f"{name}: left edge"


@pytest.mark.parametrize("scene", ["cellar", "fermenters"])
def test_every_sensor_lamp_can_be_seen(scene: str) -> None:
    """The first sensor's was behind the beer in FV-102, and the third sensor's own label
    covered it."""
    for found in scenes(Job(scene, plant()), Job(scene, attack())):
        lamps = [x for x in found.lamps if x.name.startswith("CO2-")]
        assert len(lamps) == 4
        for lamp in lamps:
            if lamp.x < 0:
                continue  # in the Fermenters scene, some of the room is out of sight
            assert not lamp.hidden, lamp.name
            for label in found.labels:
                covers = label.x[0] < lamp.x < label.x[1] and label.y[0] < lamp.y < label.y[1]
                assert not covers, f"{lamp.name}: {label.lines[0].text}"


def test_a_carbonation_lamp_is_amber_only_while_the_stone_runs() -> None:
    """The controller leaves a shut valve at some thousandths of a percent."""
    f = plant()
    bbts = [v for v in f.cellar.vessels if v.kind == "bbt"]
    bbts[0].carb_valve_pct, bbts[1].carb_valve_pct = 5.8, 0.0047
    colors = {x.name: x.color for x in scenes(Job("cellar", f))[0].lamps}
    assert (colors["BBT201 carbonation lamp"], colors["BBT202 carbonation lamp"]) == (AMBER, OFF)


def test_a_fan_that_is_off_is_red_only_while_it_should_run() -> None:
    """bas-vent runs the purge fans from tier 1 and when the detection panel has failed
    (its relay is open and no tier is on), and an operator can command them. The
    operator's view goes by the HMI's own tiers and relay."""
    f = plant()
    f.operator = OperatorView(
        source="test", co2_sensors_ppm=[900.0] * 4, tiers=[False] * 3, fans_running=[False] * 2
    )
    air = f.cellar.air
    jobs: dict[str, tuple[Job, list[str]]] = {}
    for name, commanded, running, tier1, relay_ok, shown in (
        ("healthy", False, False, False, True, ["off", MUTED]),
        ("on", True, True, False, True, ["running", GREEN]),
        ("overridden", False, False, True, True, ["off", RED]),
        ("panel failed", False, False, False, False, ["off", RED]),
        ("no power", True, False, False, True, ["commanded, stopped", RED]),
    ):
        for fan in air.fans:
            fan.commanded, fan.running = commanded, running
        air.tiers, air.relay_ok = [tier1, False, False], relay_ok
        jobs[name] = (Job("cellar", f.model_copy(deep=True)), shown)
    jobs["replay"] = (Job("cellar", jobs["overridden"][0].frame, "operator"), ["off", MUTED])
    got = labels(*(job for job, _ in jobs.values()))
    for (name, (_, shown)), found in zip(jobs.items(), got, strict=True):
        fans = [x.lines[1] for x in found if x.lines[0].text.startswith("Purge fan")]
        assert [[x.text, x.color] for x in fans] == [shown] * 2, name


def test_a_fermenter_says_the_unit_of_its_spunding_setpoint() -> None:
    (found,) = labels(Job("fermenters", plant()))
    (fv101,) = [x for x in found if x.lines[0].text.startswith("FV-101")]
    assert fv101.lines[2].text == "glycol open/shut · spund SP 1.0 psig"

"""The process graphics (fuxa/hmi_kit.py, fuxa/hmi_views.py) as they are in the
generated projects: which screens a host gets, that each fits an HMI station,
and that every live element is bound to something the project has.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from fuxa_test_support import ROOT, build_project, load_builder

GRAPHICS: dict[tuple[str, str], list[str]] = {
    ("full", "scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Packaging", "Utilities", "Power", "Cellar CO2"],
    ("lite", "scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Packaging", "Utilities", "Power", "Cellar CO2"],
    ("ci", "scada-fuxa"): ["Cellar"],
    ("full", "bas-fuxa"): ["Building"],
    ("lite", "bas-fuxa"): ["Building"],
    # The sites of the fleet, by their codes: the screens follow a site's areas.
    ("fr", "fr-scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Packaging", "Utilities", "Power", "Cellar CO2"],
    ("fr", "fr-bas-fuxa"): ["Building"],
    ("ep", "ep-scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Packaging", "Utilities", "Power", "Cellar CO2"],
    ("ep", "ep-bas-fuxa"): ["Building"],
    # no power
    ("cs", "cs-scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Packaging", "Utilities", "Cellar CO2"],
    ("cs", "cs-bas-fuxa"): ["Building"],
    # no packaging, no power, and no building front end: one SCADA host has it all
    ("fc", "fc-scada-fuxa"): ["Overview", "Brewhouse", "Cellar", "Utilities", "Cellar CO2", "Building"],
}
PROJECTS: list[tuple[str, str]] = list(GRAPHICS)


@pytest.fixture(scope="module", params=PROJECTS, ids=lambda p: f"{p[0]}-{p[1]}")
def built(request: pytest.FixtureRequest) -> tuple[str, str, dict[str, Any]]:
    variant, host = request.param
    return variant, host, build_project(variant, host)


def graphics(variant: str, host: str, project: dict[str, Any]) -> list[dict[str, Any]]:
    by_name: dict[str, dict[str, Any]] = {v["name"]: v for v in project["hmi"]["views"]}
    return [by_name[name] for name in GRAPHICS[(variant, host)]]


def plant_tags(variant: str, host: str) -> dict[str, dict[str, Any]]:
    """Tag id -> the plantgen record of a host's tag."""
    path = load_builder().generated_dir(variant) / "fuxa" / f"{host}-tags.json"
    return {t["id"]: t for d in json.loads(path.read_text())["devices"] for t in d["tags"]}


def alarms(variant: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = json.loads(
        (load_builder().generated_dir(variant) / "alarms.json").read_text()
    )["alarms"]
    return records


def bound_tags(item: dict[str, Any]) -> set[str]:
    prop: dict[str, Any] = item["property"]
    ids: set[str] = {a["variableId"] for a in prop.get("actions", [])}
    if prop.get("variableId"):
        ids.add(prop["variableId"])
    return ids


def test_a_host_gets_its_graphics_first_and_starts_on_the_first(built: tuple[str, str, dict[str, Any]]) -> None:
    variant, host, project = built
    names: list[str] = [v["name"] for v in project["hmi"]["views"]]
    wanted: list[str] = GRAPHICS[(variant, host)]
    assert [n for n in names if n in wanted] == wanted
    assert names[0] == wanted[0]
    assert project["hmi"]["layout"]["start"] == project["hmi"]["views"][0]["id"]
    # every other view is the Batch view or a generated table of a controller's points
    assert all(n in wanted or n == "Batch" or n.endswith(" points") for n in names)


def test_the_kiosks_views_are_graphics() -> None:
    """hmi-brewhouse and hmi-packaging open a view by its name."""
    names: list[str] = [v["name"] for v in build_project("full")["hmi"]["views"]]
    assert "Brewhouse" in names and "Packaging" in names
    assert "Brewhouse points" in names and "Packaging points" in names


def test_a_graphic_fits_an_hmi_station(built: tuple[str, str, dict[str, Any]]) -> None:
    """1440x900 less the 200 px menu and the header."""
    for view in graphics(*built):
        assert view["profile"]["width"] <= 1240, view["name"]
        assert view["profile"]["height"] <= 844, view["name"]


def test_every_item_is_an_element_and_no_id_is_used_twice(built: tuple[str, str, dict[str, Any]]) -> None:
    for view in graphics(*built):
        ids: list[str] = re.findall(r'\bid="([^"]+)"', view["svgcontent"])
        assert len(ids) == len(set(ids)), view["name"]
        assert set(view["items"]) <= set(ids), view["name"]
        for clip in re.findall(r'clip-path="url\(#([^)]+)\)"', view["svgcontent"]):
            assert clip in ids, view["name"]


def test_every_live_element_is_bound_to_a_tag_of_the_project(built: tuple[str, str, dict[str, Any]]) -> None:
    _variant, _host, project = built
    known: set[str] = {t for d in project["devices"].values() for t in d["tags"]}
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] == "svg-ext-html_chart":
                continue
            tags: set[str] = bound_tags(item)
            events: list[dict[str, Any]] = item["property"].get("events", [])
            assert tags or events, f'{view["name"]}: {item["name"]} is bound to nothing'
            assert tags <= known, f'{view["name"]}: {item["name"]}'


def test_a_control_is_only_on_a_tag_an_operator_may_write(built: tuple[str, str, dict[str, Any]]) -> None:
    variant, host, _project = built
    tags: dict[str, dict[str, Any]] = plant_tags(variant, host)
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] in ("svg-ext-html_input", "svg-ext-html_button"):
                tag: dict[str, Any] = tags[item["property"]["variableId"]]
                assert tag["access"] == "read-write", f'{view["name"]}: {tag["name"]}'


def test_the_kit_refuses_a_control_on_a_read_only_tag() -> None:
    builder = load_builder()
    import hmi_kit  # the builder put fuxa/ on the path

    tag = builder.PlantTag(id="t_x", name="X.Y.PV", label="x", type="Int16", access="read")
    canvas = hmi_kit.Canvas("Test", {"X.Y.PV": tag}, 100, 100)
    with pytest.raises(SystemExit, match="not read-write"):
        canvas.entry(0, 0, "X.Y.PV")
    with pytest.raises(SystemExit, match="not read-write"):
        canvas.button(0, 0, 10, 10, "Go", "X.Y.PV", 1)


def test_a_setpoint_box_shows_a_scaled_value_with_its_digits(built: tuple[str, str, dict[str, Any]]) -> None:
    """FUXA's input box takes 0 digits as "not set" and shows up to five
    decimals (html-input.component.ts: ``toFixed(digit || 5)``), which a narrow
    box cuts off: a box on a scaled tag asks for at least one."""
    variant, host, _project = built
    tags: dict[str, dict[str, Any]] = plant_tags(variant, host)
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] != "svg-ext-html_input":
                continue
            tag: dict[str, Any] = tags[item["property"]["variableId"]]
            if (tag.get("divisor") or 1) > 1:
                assert item["property"]["ranges"][0]["fractionDigits"] >= 1, f'{view["name"]}: {tag["name"]}'


def test_a_whole_number_is_asked_for_in_a_form_that_fuxa_reads(built: tuple[str, str, dict[str, Any]]) -> None:
    """FUXA tests the digits for truth (gauge-base.component.ts, getDigits), so the number 0
    is "not set" and the text "0" is not. A BACnet value is a real: a CO2 sensor read
    36070.71 ppm, which ran out of its box. (A points table leaves them unset: the tag's
    own two decimals are right there.)"""
    asked: list[Any] = [
        i["property"]["ranges"][0]["fractionDigits"]
        for v in graphics(*built) for i in v["items"].values()
        if i["type"] == "svg-ext-value" and i["property"].get("ranges")
    ]
    assert asked and all(asked)


def test_an_input_box_takes_what_the_range_of_its_tag_allows(built: tuple[str, str, dict[str, Any]]) -> None:
    """The PLC holds a setpoint inside the range of its tag (sim/tests/test_plc_setpoints.py).
    A box with wider limits would take a value that the PLC then replaces, and a box
    with narrower ones refuses a value that the points table takes."""
    variant, host, _project = built
    tags: dict[str, dict[str, Any]] = plant_tags(variant, host)
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] != "svg-ext-html_input":
                continue
            tag: dict[str, Any] = tags[item["property"]["variableId"]]
            options: dict[str, Any] = item["property"]["options"]
            assert [options["min"], options["max"]] == tag["range"], f'{view["name"]}: {tag["name"]}'


@pytest.mark.parametrize("name", ["Overview", "Power"])
def test_the_demand_band_ends_at_the_operators_target(name: str) -> None:
    """The band above the demand bar is the target of the moment, as the demand alarm's
    limit is, and a tick on it marks the design value, which plc-power starts with and
    compares the target with."""
    program: str = (ROOT.parent / "plc" / "plc-power" / "plc-power.st").read_text(encoding="utf-8")
    (design,) = re.findall(r"DEMAND_DESIGN : UINT := (\d+);", program)
    view = next(v for v in build_project("full")["hmi"]["views"] if v["name"] == name)
    moves: dict[str, tuple[str, dict[str, Any]]] = {
        i["name"]: (gid, i["property"]["actions"][0]["options"])
        for gid, i in view["items"].items() if i["name"].startswith(("PWR.MAIN.JQ01.PV fill", "PWR.DMD.JY01.SP fill"))
    }
    (_, bar), (band_id, band) = moves["PWR.MAIN.JQ01.PV fill"], moves["PWR.DMD.JY01.SP fill"]
    assert band == bar  # the same scale: the band and the bar are as long at the same value
    x: float = bar["positionMax"] + (bar["positionMax"] - bar["positionMin"]) * int(design) / bar["valueMax"]
    svg: str = view["svgcontent"]
    band = re.search(rf'<rect[^>]*id="{band_id}"[^>]*>', svg)
    assert band is not None
    band_y: float = float(band[0].split(' y="')[1].split('"')[0])
    assert f'd="M{x:g} {band_y - 3:g} L{x:g} {band_y + 4:g}"' in svg
    if name == "Power":
        assert f"tick at its design value, {design})" in svg


def test_the_power_trend_draws_the_target_that_the_operator_set() -> None:
    chart = next(c for c in build_project("full")["charts"] if c["name"] == "Power: Demand and charge, last hour")
    assert [line["name"] for line in chart["lines"]] == ["PWR.MAIN.JQ01.PV", "PWR.DMD.JY01.SP", "PWR.BESS.EY01.PV"]


def test_a_limit_that_follows_a_setpoint_is_no_mark_on_a_scale() -> None:
    """Its number in alarms.json is the distance from the setpoint."""
    load_builder()
    import hmi_kit  # the builder put fuxa/ on the path

    canvas = hmi_kit.Canvas("Test", {}, 100, 100, {"X.Y.PV": [
        {"kind": "high", "limit": 0.0, "setpoint": "X.Y.SP"}, {"kind": "highhigh", "limit": 9.0, "setpoint": None},
    ]})
    assert [a["kind"] for a in canvas.limits("X.Y.PV")] == ["highhigh"]


def test_the_process_scada_operates_nothing_in_the_building() -> None:
    """scada-fuxa reads the cellar's CO2 from the building controllers; only
    bas-fuxa commands them."""
    view = next(v for v in build_project("full")["hmi"]["views"] if v["name"] == "Cellar CO2")
    kinds: set[str] = {i["type"] for i in view["items"].values()}
    assert not kinds & {"svg-ext-html_input", "svg-ext-html_button"}


CO2_SCREENS: list[tuple[str, str]] = [("scada-fuxa", "Cellar CO2"), ("bas-fuxa", "Building")]


@pytest.mark.parametrize(("host", "name"), CO2_SCREENS)
def test_a_co2_sensor_bar_is_cut_at_the_three_tiers(host: str, name: str) -> None:
    """A sensor's bar is three fills side by side, one for each tier's span, and
    the sensor's own alarm limits are two of the cuts."""
    view = next(v for v in build_project("full", host)["hmi"]["views"] if v["name"] == name)
    limits: dict[str, set[float]] = {}
    for alarm in alarms("full"):
        if alarm["source"].startswith("FAC.VENT.AT0") and alarm.get("limit") is not None:
            limits.setdefault(alarm["source"], set()).add(alarm["limit"])
    for n in range(1, 8):
        tag: str = f"FAC.VENT.AT0{n}.PV"
        parts: list[dict[str, Any]] = sorted(
            (a["options"] for i in view["items"].values() if i["name"] == f"{tag} fill"
             for a in i["property"]["actions"]),
            key=lambda o: o["valueMin"],
        )
        spans: list[tuple[float, float]] = [(o["valueMin"], o["valueMax"]) for o in parts]
        assert spans == [(0, 5000), (5000, 15000), (15000, 30000)], tag
        for before, after in zip(parts, parts[1:], strict=False):
            assert after["positionMin"] == pytest.approx(before["positionMax"]), tag  # no gap, no overlap
        assert limits[tag] <= {hi for _lo, hi in spans}, tag


def test_each_co2_tier_is_shown_with_what_it_does() -> None:
    """On Cellar CO2 a tier's lamp stands over its effects, each read from the
    controller that carries it out, and the plan shows which vessel vents."""
    view = next(v for v in build_project("full")["hmi"]["views"] if v["name"] == "Cellar CO2")
    names: set[str] = {i["name"] for i in view["items"].values()}
    tiers: set[str] = {f"FAC.VENT.AY01.TIER{n}" for n in (1, 2, 3)}
    effects: set[str] = {
        "FAC.VENT.FAN01.PV", "FAC.VENT.FAN02.PV",  # tier 1: the purge fans' current switches
        "CEL.SYS.XS01.CO2_INHIBIT",  # tier 2: plc-cellar's interlock
        "FAC.VENT.XA01.CMD", "UTL.CO2.XS02.SHUTOFF", "UTL.CO2.ZSO01.PV valve",  # tier 3
    }
    relays: set[str] = {"CEL.SYS.XS01.CO2_OK", "FAC.VENT.XS01.SHUTOFF_OK", "UTL.CO2.XS01.CO2_OK"}
    sources: set[str] = {f"CEL.FV10{n}.ZSO01.PV ring" for n in (1, 2, 3, 4)}
    assert tiers | effects | relays | sources <= names
    assert {f"CEL.PSV.ZSH0{n}.ALM_STATE" for n in range(1, 7)} <= names  # a relief valve that lifted


def test_the_building_hmi_commands_the_purge_fans_and_the_horns() -> None:
    view = next(v for v in build_project("full", "bas-fuxa")["hmi"]["views"] if v["name"] == "Building")
    tags: dict[str, dict[str, Any]] = plant_tags("full", "bas-fuxa")
    commanded: set[str] = {
        tags[i["property"]["variableId"]]["name"] for i in view["items"].values() if i["type"] == "svg-ext-html_button"
    }
    assert commanded == {"FAC.VENT.FAN01.CMD", "FAC.VENT.FAN02.CMD", "FAC.VENT.XA01.CMD"}


def test_the_building_hmi_shows_a_trouble_of_the_detection_panel() -> None:
    """A dead standby battery has no other sign and no alarm (DESIGN.md 6.7), so it needs its
    place on the screen, away from the relays, whose lamps are lit while all is well."""
    for variant in ("full", "lite"):
        view = next(v for v in build_project(variant, "bas-fuxa")["hmi"]["views"] if v["name"] == "Building")
        assert "FAC.VENT.XS02.TROUBLE" in {i["name"] for i in view["items"].values()}
        svg: str = view["svgcontent"]
        order: list[int] = [
            svg.index(text)
            for text in ("THE RELAYS (LIT: HEALTHY", "Shutoff relay, as the building drives it", "THE DETECTION PANEL (LIT: TROUBLE)", "Battery dead, supply lost")
        ]
        assert order == sorted(order)
        assert not [a for a in alarms(variant) if a["source"] == "FAC.VENT.XS02.TROUBLE"]


def strokes(project: dict[str, Any], view: str, values: dict[str, float]) -> dict[str, str]:
    """Each wire of a view (by the tag it follows and its place) and the color it shows
    with these values; a wire that a dead source hides shows the color over it."""
    names: dict[str, str] = {t["id"]: t["name"] for d in project["devices"].values() for t in d["tags"].values()}
    shown: dict[str, str] = {}
    screen: dict[str, Any] = next(v for v in project["hmi"]["views"] if v["name"] == view)
    for key, item in screen["items"].items():
        ranges: list[dict[str, Any]] = item["property"].get("ranges") or []
        if item["type"] != "svg-ext-shapes-path" or not any("stroke" in r for r in ranges):
            continue
        tag: str = names[item["property"]["variableId"]]
        path = re.search(rf'<path[^>]*id="{re.escape(key)}"[^>]*>', screen["svgcontent"])
        assert path, key
        place = re.search(r' d="([^"]+)"', path[0])
        assert place, key
        color: str = next(r["stroke"] for r in ranges if r["min"] <= values[tag] <= r["max"])
        if color != "rgba(0,0,0,0)":
            shown[place[1]] = color
    return shown


LIVE_PLANT: dict[str, float] = {
    "PWR.GEN.ZS02.PV": 1, "PWR.MAIN.ET01.PV": 478.0, "PWR.MAIN.ZS01.PV": 1, "PWR.MAIN.ZS02.PV": 1,
    "PWR.MAIN.ZS03.PV": 1, "PWR.MAIN.ZS04.PV": 1, "PWR.PV.ZS01.PV": 1, "PWR.BESS.ZS01.PV": 1,
    "PWR.GEN.YS01.PV": 0, "PWR.GEN.JT02.PV": 14.0,
}


@pytest.mark.parametrize("view", ["Power", "Overview"])
def test_a_wire_is_dark_only_while_it_is_live(view: str) -> None:
    """In an outage every breaker of the plant stays closed, and the whole one-line was
    drawn as live, with 0 V at the service."""
    project: dict[str, Any] = build_project("full")
    normal = strokes(project, view, LIVE_PLANT)
    dark: str = next(iter(normal.values()))
    pale: str = next(c for c in normal.values() if c != dark)
    assert list(normal.values()).count(pale) == 1, "only the generator's line"
    outage = strokes(project, view, {**LIVE_PLANT, "PWR.GEN.ZS02.PV": 0, "PWR.MAIN.ET01.PV": 0.0,
                                     "PWR.PV.ZS01.PV": 0, "PWR.BESS.ZS01.PV": 0, "PWR.GEN.YS01.PV": 1})
    assert list(outage.values()).count(dark) == 2, "the generator's line and EP-1's"
    shed = strokes(project, view, {**LIVE_PLANT, "PWR.MAIN.ZS02.PV": 0})
    assert list(shed.values()).count(pale) == (2 if view == "Power" else 1), "and an open feeder's"


def test_the_overview_puts_the_generator_on_the_emergency_panel() -> None:
    """The generator feeds EP-1 through the transfer switch (DESIGN.md section 7.1). The
    Overview drew it as a third feeder of the switchboard, beside the PV and the battery."""
    normal = strokes(build_project("full"), "Overview", LIVE_PLANT)
    ends = {d: [float(p.split()[0]) for p in d[1:].split(" L")] for d in normal}
    pale: str = next(d for d, color in normal.items() if list(normal.values()).count(color) == 1)
    x: float = ends[pale][0]
    over = [d for d, xs in ends.items() if d != pale and min(xs) <= x <= max(xs)]
    assert len(over) == 1 and max(ends[over[0]]) - min(ends[over[0]]) < 100, "only EP-1's own bus"


def test_a_batch_alarm_has_a_lamp_beside_its_text() -> None:
    """Five sentences such as "Phase timed out, batch held" stood on the Brewhouse view
    with nothing that said they were not true."""
    project: dict[str, Any] = build_project("full")
    ids: dict[str, str] = {t["name"]: t["id"] for t in project["devices"]["0"]["tags"].values()}
    view: dict[str, Any] = next(v for v in project["hmi"]["views"] if v["name"] == "Brewhouse")
    lamps: set[str] = {i["property"]["variableId"] for i in view["items"].values() if i["type"] == "svg-ext-gauge_semaphore"}
    assert {ids[f"BATCH.ALM_{a}"] for a in ("TIMEOUT", "PLC", "ENGINE", "NOFV", "REFUSED")} <= lamps


def test_a_long_label_loses_its_remark_first() -> None:
    """The points tables cut "FV-101 profile stage (0 empty, 1 fermenting, ...)" in the
    middle of its remark: more than a hundred labels ended so."""
    views: list[dict[str, Any]] = build_project("full")["hmi"]["views"]
    texts: list[str] = [t for v in views for t in re.findall(r">([^<>]+)</text>", v["svgcontent"])]
    assert "FV-101 profile stage" in texts
    # beside a lamp there is room for a whole sentence
    assert "FV-101 write to a locked-out output during entry" in texts
    assert "Carbonation inhibited by the cellar CO2 relay" in texts
    assert not [t for t in texts if "(" in t and t.endswith("...")]


def test_a_link_opens_a_view_that_exists(built: tuple[str, str, dict[str, Any]]) -> None:
    _variant, _host, project = built
    view_ids: set[str] = {v["id"] for v in project["hmi"]["views"]}
    links: int = 0
    for view in graphics(*built):
        for item in view["items"].values():
            for event in item["property"].get("events", []):
                assert event["action"] == "onpage"
                assert event["actparam"] in view_ids, f'{view["name"]}: {item["name"]}'
                links += 1
    if "Overview" in GRAPHICS[(built[0], built[1])]:
        assert links >= 6  # the overview's panels


def test_a_trend_has_its_chart_and_its_tags_are_stored(built: tuple[str, str, dict[str, Any]]) -> None:
    _variant, _host, project = built
    charts: dict[str, dict[str, Any]] = {c["id"]: c for c in project["charts"]}
    stored: set[str] = {
        t["id"] for d in project["devices"].values() for t in d["tags"].values() if t["daq"]["enabled"]
    }
    trends: int = 0
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] != "svg-ext-html_chart":
                continue
            trends += 1
            chart: dict[str, Any] = charts[item["property"]["id"]]
            assert chart["lines"], item["name"]
            for line in chart["lines"]:
                assert line["id"] in stored, f'{view["name"]}: {line["name"]} is not stored, so its trend starts empty'
    assert trends >= 1 or GRAPHICS[(built[0], built[1])] == ["Building"]
    assert len(charts) == trends


def test_a_trend_has_room_for_its_lines(built: tuple[str, str, dict[str, Any]]) -> None:
    """FUXA 1.3.6 takes 53 px off a chart's height for its legend and an axis title, and the
    chart itself 80 px for the times under it. Two trends over each other had 19 px left, and
    their lines lay on one another."""
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] == "svg-ext-html_chart":
                assert item["property"]["options"]["height"] - 53 - 80 >= 60, f'{view["name"]}: {item["name"]}'


def test_the_dial_does_not_move() -> None:
    """FUXA 1.3.6 draws a dial over a gauge of its own, red and at 1, that moves on the same
    canvas for as long as the dial would. On a slow station an OEE of 0 showed that gauge."""
    dials: list[dict[str, Any]] = [
        item for view in build_project("full")["hmi"]["views"] for item in view["items"].values()
        if item["type"] == "svg-ext-html_bag"
    ]
    assert len(dials) == 2  # Overview and Packaging
    assert {d["property"]["options"]["animationSpeed"] for d in dials} == {1}


def test_every_alarm_has_a_flag_on_a_graphic(built: tuple[str, str, dict[str, Any]]) -> None:
    """An alarm in the list can be found on the plant's picture: the plant's own
    alarms and the batch engine's."""
    variant, _host, project = built
    listed: dict[str, str] = {a["name"]: a["property"]["variableId"] for a in project["alarms"]}
    plant: dict[str, dict[str, Any]] = {a["name"]: a for a in alarms(variant)}
    flagged: dict[str, dict[str, Any]] = {}
    for view in graphics(*built):
        for item in view["items"].values():
            if item["type"] == "svg-ext-shapes-g" and item.get("hide"):
                flagged[item["name"]] = item
    assert set(listed) == set(flagged), sorted(set(listed) ^ set(flagged))
    for name, item in flagged.items():
        show = next(a for a in item["property"]["actions"] if a["type"] == "show")
        alarm: dict[str, Any] = plant.get(name, {})  # the batch engine's alarms are not in alarms.json
        assert show["variableId"] == listed[name]
        if alarm.get("evaluator") != "fuxa":
            assert (show["range"]["min"], show["range"]["max"]) == (1, 1)  # a PLC alarm bit
        elif alarm["kind"] in ("high", "highhigh"):
            assert show["range"]["min"] == alarm["limit"]


def test_a_batch_alarms_flag_has_the_priority_of_the_alarm() -> None:
    project: dict[str, Any] = build_project("full")
    view: dict[str, Any] = next(v for v in project["hmi"]["views"] if v["name"] == "Brewhouse")
    digit: dict[str, str] = {"highhigh": "1", "high": "2", "low": "3", "info": "4"}
    level: dict[str, str] = {
        a["name"]: digit[next(k for k in digit if a[k]["enabled"])]
        for a in project["alarms"] if a["name"].startswith("BATCH.")
    }
    shown: dict[str, str] = {
        i["name"]: re.findall(rf'<g id="{re.escape(gid)}">.*?>(\d)</text></g>', view["svgcontent"], flags=re.S)[0]
        for gid, i in view["items"].items() if i.get("hide") and i["name"].startswith("BATCH.")
    }
    assert len(level) == 5 and shown == level


def test_a_box_that_loses_its_decimals_says_so() -> None:
    """FUXA's OPC UA driver makes a written value an integer before it applies the scale
    (devices/opcua/index.js setValue), and an input box cannot refuse decimals: beside a
    scaled setpoint of plc-brewhouse stands that it takes whole degrees."""
    project: dict[str, Any] = build_project("full")
    device: dict[str, Any] = next(d for d in project["devices"].values() if d["type"] == "OPCUA")
    scaled: set[str] = {t["id"] for t in device["tags"].values() if t.get("scale")}
    boxes: dict[str, set[str]] = {}
    for view in project["hmi"]["views"]:
        for gid, item in view["items"].items():
            if item["type"] == "svg-ext-html_input" and item["property"]["variableId"] in scaled:
                boxes.setdefault(view["name"], set()).add(gid)
    assert {name: len(ids) for name, ids in boxes.items()} == {"Brewhouse": 2, "Brewhouse points": 3}
    svg: dict[str, str] = {v["name"]: v["svgcontent"] for v in project["hmi"]["views"]}
    assert svg["Brewhouse"].count(">whole °F</text>") == 2
    assert [n for n, s in svg.items() if "in whole degrees" in s] == ["Brewhouse points"]


def test_a_hidden_element_has_a_way_to_show(built: tuple[str, str, dict[str, Any]]) -> None:
    for view in graphics(*built):
        for item in view["items"].values():
            if item.get("hide"):
                kinds: list[str] = [a["type"] for a in item["property"]["actions"]]
                assert "show" in kinds and "hide" in kinds, item["name"]


def test_alarm_colors_are_only_in_alarm_flags(built: tuple[str, str, dict[str, Any]]) -> None:
    """ISA-101: a color that means "alarm" means nothing else on the screen."""
    reserved: set[str] = {c.lower() for c in load_builder().BRAND.reserved_for_alarms.values()}
    for view in graphics(*built):
        flags: set[str] = {k for k, i in view["items"].items() if i["type"] == "svg-ext-shapes-g" and i.get("hide")}
        svg: str = view["svgcontent"]
        for gid in flags:
            svg = re.sub(rf'<g id="{re.escape(gid)}">.*?</g>', "", svg, count=1, flags=re.S)
        rest: str = (svg + json.dumps(view["items"])).lower()
        assert not {c for c in reserved if c in rest}, view["name"]


def test_a_fill_moves_through_its_whole_span(built: tuple[str, str, dict[str, Any]]) -> None:
    """A level or a pointer goes from one end of its travel to the other as its
    tag goes from the low end of its scale to the high end."""
    moves: int = 0
    for view in graphics(*built):
        for item in view["items"].values():
            for action in item["property"].get("actions", []):
                if action["type"] != "moveByTags":
                    continue
                moves += 1
                options: dict[str, Any] = action["options"]
                assert options["valueMin"] < options["valueMax"], item["name"]
                assert options["positionMin"] != options["positionMax"], item["name"]
                assert options["axis"] in ("x", "y")
    assert moves >= 4


@pytest.mark.parametrize("variant", ["full", "lite"])
def test_the_cellar_says_why_wort_beer_or_hops_wait(variant: str) -> None:
    """Every code by which plc-cellar explains a shut inlet, a pump without its
    permissive, or a refused dose is a text on the Cellar, and what can be done about
    them is there too: the two selections, and the request for a dose."""
    view = next(v for v in build_project(variant)["hmi"]["views"] if v["name"] == "Cellar")
    names: set[str] = {i["name"] for i in view["items"].values()}
    by_id = plant_tags(variant, "scada-fuxa")
    records = {t["name"]: t for t in by_id.values()}
    for unit in ("KO", "ROUTE", "DHS"):
        tag = f"CEL.{unit}.KS01.WHY"
        lowest, highest = records[tag]["range"]
        shown = {int(name.partition("=")[2].split()[0]) for name in names if name.startswith(f"{tag}=")}
        assert shown == set(range(int(lowest), int(highest) + 1)), tag
    controls: set[str] = {
        by_id[i["property"]["variableId"]]["name"]
        for i in view["items"].values()
        if i["type"] in ("svg-ext-html_button", "svg-ext-html_input")
    }
    assert {"CEL.KO.XC01.SEL", "CEL.DHS.XC01.SEL", "CEL.DH.XC01.CMD"} <= controls
    for n in range(1, 5):
        assert {f"CEL.KO.XS0{n}.READY", f"CEL.KO.ZSO0{n}.PV", f"CEL.KO.HS0{n}.CLEANED"} <= names
    for n in range(1, 7):
        assert {f"CEL.VSL.XS0{n}.EMPTY", f"CEL.VSL.ZS0{n}.CLEAR"} <= names


def test_the_ci_cellar_needs_only_the_fermenters() -> None:
    """The ci plant has plc-cellar's fermenters and nothing else: the Cellar
    still draws, without the bright tanks and the profile."""
    view = next(v for v in build_project("ci")["hmi"]["views"] if v["name"] == "Cellar")
    names: set[str] = {i["name"] for i in view["items"].values()}
    assert "CEL.FV104.TT01.PV" in names and "CEL.FV101.TT01.SP" in names
    assert not any(n.startswith(("CEL.BBT", "CEL.PROFILE", "UTL.", "BH.")) for n in names)


def test_the_ferrofire_variant_shares_the_ci_project() -> None:
    """ferrofire is the ci slice with another field device under the PLC, so
    FUXA sees the same tags and the topology injects the ci project."""
    assert build_project("ferrofire") == build_project("ci")


def test_input_boxes_get_the_layout_setting_fuxa_reads(built: tuple[str, str, dict[str, Any]]) -> None:
    """FUXA 1.3.6 reads ``layout.inputdialog`` with no default while it sets up
    an input box (fuxa-view.component.ts, onBindHtmlEvent)."""
    assert built[2]["hmi"]["layout"]["inputdialog"] == "false"

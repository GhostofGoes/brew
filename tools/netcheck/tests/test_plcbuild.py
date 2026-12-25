"""plc/common/plcbuild.py, and the constants the PLC programs share with the
simulation (the recipe, the mill, the oxygen dosing, the level switch)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plc" / "common"))
sys.path.insert(0, str(ROOT / "sim"))

import plcbuild  # noqa: E402 - a sibling script, not a package
from cherrymountain_sim import brewhouse  # noqa: E402
from cherrymountain_sim.federate import HelicsConfig, build  # noqa: E402
from cherrymountain_sim.recipe import load as load_recipe  # noqa: E402

PLCS: tuple[str, ...] = ("plc-brewhouse", "plc-cellar", "plc-packaging", "plc-utilities", "plc-power")
BREWHOUSE: str = (ROOT / "plc" / "plc-brewhouse" / "plc-brewhouse.st").read_text(encoding="utf-8")
#: Mill throughput at the 50 Hz the MILL phase commands (BrewhouseFederate._mill).
MILL_KG_PER_S: float = 0.6 * 50.0 / 60.0
#: mg of O2 per standard liter (BrewhouseFederate._knockout) and the uptake.
O2_MG_PER_L: float = 1430.0
O2_UPTAKE: float = 0.6
LITERS_PER_GALLON: float = 3.785411784
#: The step of ot-sim's HELICS federate (HelicsFederate.step_time in ot-sim).
OTSIM_STEP_S: float = 1.0


def constant(name: str) -> int:
    """An integer ``VAR CONSTANT`` of the brewhouse program."""
    m: re.Match[str] | None = re.search(rf"^\s*{name}\s*:\s*\w+\s*:=\s*(\d+)\s*;", BREWHOUSE, re.MULTILINE)
    assert m is not None, f"{name} is not a constant of plc-brewhouse.st"
    return int(m.group(1))


@pytest.mark.parametrize("variant", plcbuild.VARIANTS)
@pytest.mark.parametrize("plc", PLCS)
def test_every_program_assembles_clean(plc: str, variant: str) -> None:
    full, problems = plcbuild.assemble(plc, variant)
    assert problems == []
    assert f"TASK task0(INTERVAL := T#{plcbuild.SCAN_MS}ms" in full


def test_the_approach_block_is_only_where_an_alarm_needs_it() -> None:
    """The delay of a bright tank's temperature alarm starts over while the tank fills or
    cools. No other program carries the block, so none of them changes with it."""
    for variant in plcbuild.VARIANTS:
        assert [p for p in PLCS if "CmApproach" in plcbuild.assemble(p, variant)[0]] == ["plc-cellar"]
    full, _ = plcbuild.assemble("plc-cellar", "full")
    for n in (201, 202):
        m = re.search(rf"\bapp_(\d+) : CmApproach; \(\* CEL\.BBT{n}\.TT01\.ALM_DEVIATION \*\)", full)
        assert m is not None
        i = m.group(1)
        call = full[full.index(f"app_{i}(") : full.index(f"CEL_BBT{n}_TT01_ALM_DEVIATION := ")]
        assert f"CEL_BBT{n}_LT01_PV" in call and f"SUPPRESS := app_{i}.HOLD" in call


def test_two_names_that_differ_only_by_case_are_refused() -> None:
    """IEC 61131-3 identifiers ignore case. plc-packaging once declared the
    constant CMD_SCANS and the counter cmd_scans; every text check passed and
    strucpp refused the program."""
    full, problems = plcbuild.assemble("plc-packaging", "full")
    assert problems == []
    broken: str = full.replace("cmd_next : UINT := 0;", "cmd_time : UINT := 0;")
    assert broken != full
    assert plcbuild.name_collisions(broken) == [
        "plc_packaging: cmd_time is declared twice (as CMD_TIME and cmd_time: identifiers ignore case)"
    ]
    # A function block's own names do not collide with the program's.
    assert plcbuild.name_collisions(full) == []


def program_checks(body: str) -> list[str]:
    """plcbuild's problems with a program of one RIO output and one alarm bit."""
    located = plcbuild.parse_located("  XV01_CMD AT %QX100.0 : BOOL;\n  TT01_ALM_HIGH AT %QX200.0 : BOOL;\n")
    alarm = plcbuild.Alarm(name="TT01.ALM_HIGH", source="TT01.PV", kind="high", limit=1.0, delay_s=0.0)
    source = f"PROGRAM p\n  VAR\n    XV01_CMD : BOOL := FALSE;\n  END_VAR\n{body}\nEND_PROGRAM\n"
    return plcbuild.check(source, located, {}, [alarm])


@pytest.mark.parametrize(
    "body",
    ["  XV01_CMD := run;", "  xv01_cmd := run;", "  IF run THEN XV01_CMD := TRUE; END_IF;"],
)
def test_an_assignment_counts_in_any_case_and_place(body: str) -> None:
    assert program_checks(body) == []


@pytest.mark.parametrize(
    "body",
    [
        "",
        "  (* XV01_CMD := run; *)",
        "  (* off for now:\n  XV01_CMD := run;\n  *)",
        "  (* off (* for now *) XV01_CMD := run; *)",
        "  // XV01_CMD := run;",
        "  valve.XV01_CMD := run;",
    ],
)
def test_an_output_that_no_statement_assigns_is_refused(body: str) -> None:
    """The PLC would hold it at 0. An initial value is no assignment."""
    assert program_checks(body) == ["XV01_CMD: RIO output is never assigned"]


@pytest.mark.parametrize(
    "body",
    ["  TT01_ALM_HIGH := FALSE;", "  x := 1; TT01_ALM_HIGH := FALSE;", "  IF run THEN TT01_Alm_High := FALSE; END_IF;"],
)
def test_a_program_must_not_assign_an_alarm_bit(body: str) -> None:
    assert program_checks(f"  XV01_CMD := run;\n{body}") == [
        "TT01_ALM_HIGH: alarm bits are generated; the program must not assign them"
    ]


def test_only_a_program_with_a_following_alarm_carries_its_block() -> None:
    """The demand alarm compares two registers of different scaling. The other
    programs stay as they are."""
    power, _ = plcbuild.assemble("plc-power", "full")
    assert "SP := UINT_TO_DINT(PWR_DMD_JY01_SP) * 10, DEADBAND := 50," in power
    assert "alm_0 : CmFollowAlarm; (* PWR.MAIN.JT01.ALM_HIGH *)" in power
    assert power.index("FUNCTION_BLOCK CmAlarm") < power.index("FUNCTION_BLOCK CmFollowAlarm")
    for plc in PLCS[:-1]:
        assert "CmFollowAlarm" not in plcbuild.assemble(plc, "full")[0], plc


def test_a_scan_count_must_use_the_task_interval() -> None:
    source: str = BREWHOUSE.replace(f"SCAN_MS : UDINT := {plcbuild.SCAN_MS};", "SCAN_MS : UDINT := 250;")
    assert source != BREWHOUSE
    problems: list[str] = plcbuild.check(source, {}, {}, [])
    assert problems == [f"SCAN_MS is 250, but the task interval is {plcbuild.SCAN_MS} ms"]
    assert plcbuild.check(BREWHOUSE, {}, {}, []) == []


def test_the_mill_phase_mills_the_grain_bill() -> None:
    """The mill has no weigh cell, so the MILL phase is a time: at the
    simulated mill's throughput it must deliver the recipe's grain, and not
    more than the mash tun takes."""
    milled_kg: float = constant("MILL_MS") / 1000.0 * MILL_KG_PER_S
    grain_kg: float = load_recipe().grain_kg
    assert grain_kg <= milled_kg <= 1.05 * grain_kg


def test_knockout_oxygen_lands_in_the_target_band() -> None:
    """FC01.SP (L/min x 100) is ratioed to FT01.PV (gal/min x 10); the wort
    must leave the heat exchanger at 8 to 10 ppm dissolved oxygen (DESIGN.md 4)."""
    m: re.Match[str] | None = re.search(r"BH_KO_FC01_SP := MIN\(BH_KO_FT01_PV \* (\d+) / (\d+), 1000\);", BREWHOUSE)
    assert m is not None
    slpm_per_gpm: float = int(m.group(1)) / int(m.group(2)) * 10.0 / 100.0
    ppm: float = O2_UPTAKE * O2_MG_PER_L * slpm_per_gpm / LITERS_PER_GALLON
    assert 8.0 <= ppm <= 10.0


def test_hlt_steam_needs_the_low_level_switch_made() -> None:
    """BH.HLT.LSL01 is made while the liquor covers the steam jacket and drops
    below 15 %, in the federate and in the program alike: steam only while it
    is true, so a dead input gives no steam. (The federate once published the
    opposite sense, and the PLC never heated the tank.)"""
    fed = build(HelicsConfig.load(plcbuild.GENERATED / "full" / "helics.json"), "brewhouse")
    assert isinstance(fed, brewhouse.BrewhouseFederate)
    fed.proc.hlt.liters = 0.05 * fed.proc.hlt.capacity_l
    assert fed.values()["brewhouse/hlt.low_level"] is False
    fed.proc.hlt.liters = 0.50 * fed.proc.hlt.capacity_l
    assert fed.values()["brewhouse/hlt.low_level"] is True
    assert "IF BH_HLT_LSL01_PV THEN\n    BH_HLT_TV01_OUT := PValve(" in BREWHOUSE
    assert not re.search(r"IF NOT BH_HLT_LSL01_PV THEN\s+BH_HLT_TV01_OUT := PValve\(", BREWHOUSE)


@pytest.mark.parametrize("variant", plcbuild.VARIANTS)
def test_a_packaging_command_outlasts_a_step_of_the_federation(variant: str) -> None:
    """ot-sim's I/O module keeps the last value of each output and sends it once
    per step of the federation, and the modbus_master plugin samples the outputs
    once per poll, out of step with the scan. A command must span a step and two
    polls, or it can come and go between two steps and never reach the machines."""
    source: str = (ROOT / "plc" / "plc-packaging" / "plc-packaging.st").read_text(encoding="utf-8")
    m: re.Match[str] | None = re.search(r"^\s*CMD_TIME\s*:\s*TIME\s*:=\s*T#(\d+)s\s*;", source, re.MULTILINE)
    assert m is not None and "cmd_timer(IN := TRUE, PT := CMD_TIME);" in source
    master: list[dict[str, Any]] = json.loads(
        (plcbuild.GENERATED / variant / "openplc" / "plc-packaging" / "modbus_master.json").read_text()
    )
    polls: list[int] = [
        p["cycle_time_ms"] for dev in master for p in dev["config"]["io_points"] if p["fc"] == 16
    ]
    assert polls, "plc-packaging writes holding registers to its RIO"
    helics: HelicsConfig = HelicsConfig.load(plcbuild.GENERATED / variant / "helics.json")
    steps_ms: float = 1000.0 * max(helics.federates["packaging"].period_s, OTSIM_STEP_S)
    assert int(m.group(1)) * 1000 >= steps_ms + 2 * max(polls)


def test_a_refused_cip_start_is_dropped() -> None:
    """A CIP start that is not taken (a wash in progress, or no verified route)
    must not stay in XC01.CMD, or the wash starts by itself later."""
    source: str = (ROOT / "plc" / "plc-utilities" / "plc-utilities.st").read_text(encoding="utf-8")
    assert re.search(
        r"ELSIF UTL_CIP_XC01_CMD = CIP_CMD_START THEN\b.*?"
        r"IF \(cip_step = 0 OR cip_step = CIP_STEP_DONE\) AND UTL_CIP_XS02_ROUTE_OK THEN\s+"
        r"cip_step := 1;\s+cip_circuit := UTL_CIP_XC01_CIRCUIT;\s+END_IF;\s+UTL_CIP_XC01_CMD := 0;",
        source,
        re.DOTALL,
    )


def test_timed_steps_keep_their_time_through_a_hold() -> None:
    """No brewhouse step is timed by a TON, which restarts when a hold drops
    its input: the whirlpool would dose hops again and the mill would mill a
    second grain bill."""
    assert not re.search(r"\b(step_timer|hop_timer)\b", BREWHOUSE)
    assert "step_ms := step_ms + SCAN_MS;" in BREWHOUSE
    assert "BH_KTL_XV02_CMD := step_ms < HOP_DOSE_MS;" in BREWHOUSE

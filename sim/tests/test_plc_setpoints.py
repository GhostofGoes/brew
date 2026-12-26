"""The range of a setpoint in ``plant.yaml`` is the one its PLC keeps.

FUXA's input boxes take their limits from the range of the tag
(``topology/fuxa/hmi_kit.py`` ``Canvas.entry`` and the points tables), and the PLC limits
what any client wrote. Where the two differ, an operator enters a value that the box
accepts and the PLC replaces it in the next scan, without a message. So each compiled
program must hold both ends of the range of every register that FUXA may write, and must
bring a value one count past an end back to that end.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import st_engine
from pydantic import BaseModel, ConfigDict

GENERATED: Path = Path(__file__).resolve().parents[2] / "topology" / "plant" / "generated"
SCAN_NS: int = 100_000_000
PLCS: tuple[str, ...] = ("plc-brewhouse", "plc-cellar", "plc-packaging", "plc-utilities", "plc-power")
#: Commands: the program takes the number and clears the register, or acts on it once.
COMMANDS: frozenset[str] = frozenset({"BH.BATCH.XC01.CMD", "PKG.LINE.PACKML.CMD", "UTL.CIP.XC01.CMD"})
#: Selectors with no neighbor to fall back to: the program ignores a phase that does not
#: exist (the Start is dropped), and makes a circuit or a fermenter that does not exist
#: 0, none: the nearest one would get wort or hops that nobody meant for it.
SELECTORS: frozenset[str] = frozenset({
    "BH.BATCH.XC01.PHASE", "UTL.CIP.XC01.CIRCUIT", "CEL.KO.XC01.SEL", "CEL.DHS.XC01.SEL",
})
#: The fermenters' setpoints are the operator's only with their profile off.
PROFILE_AUTO: tuple[str, ...] = tuple(f"CEL_PROFILE_HS0{n}_AUTO" for n in (1, 2, 3, 4))


class Setpoint(BaseModel):
    """A register that FUXA may write, from ``scada-fuxa-tags.json``."""

    model_config = ConfigDict(extra="ignore")

    name: str
    type: str
    access: str
    divisor: int | None = None
    range: tuple[float, float] | None = None


def setpoints(plc: str) -> list[Setpoint]:
    """What scada-fuxa may write to ``plc``, commands and bits aside."""
    tags = json.loads((GENERATED / "full" / "fuxa" / "scada-fuxa-tags.json").read_text(encoding="utf-8"))
    (device,) = [d for d in tags["devices"] if d["name"] == plc]
    found = [Setpoint.model_validate(t) for t in device["tags"]]
    return [t for t in found if t.access == "read-write" and t.type != "Bool" and t.name not in COMMANDS]


@pytest.mark.parametrize("plc", PLCS)
def test_a_setpoint_holds_its_whole_range_and_nothing_more(plc: str, tmp_path: Path) -> None:
    gap = st_engine.toolchain_gap()
    if gap:
        pytest.skip(f"compiled ST unavailable: {gap}")
    program = st_engine.CompiledPlc.build(plc, "full", tmp_path)
    program.scan(0)
    for name in PROFILE_AUTO:
        if name in program.index:
            program.set(name, 0)
    now: int = 0
    wrong: list[str] = []
    tags = setpoints(plc)
    assert tags
    for tag in tags:
        assert tag.range is not None, tag.name
        low, high = (round(end * (tag.divisor or 1)) for end in tag.range)
        tries = {low: low, high: high}
        if tag.name not in SELECTORS:
            tries |= {n: end for n, end in ((low - 1, low), (high + 1, high)) if 0 <= n <= 65535}
        for written, kept in tries.items():
            now += SCAN_NS
            program.set(tag.name.replace(".", "_"), written)
            program.scan(now)
            got = program.get(tag.name.replace(".", "_"))
            if got != kept:
                wrong.append(f"{tag.name}: {written} becomes {got}, and the range is {low} to {high}")
    assert not wrong, "\n".join(wrong)

"""The assertions of the Docker integration test can fail: a wrong register and
an alarm without its on-delay are found. No container is needed."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ci_slice_checks as checks  # noqa: E402

HIGH: str = "CEL.FV101.PT01.ALM_HIGH"
PRESSURE: str = "CEL.FV101.PT01.PV"


@pytest.mark.parametrize(
    ("sampled", "bad"),
    [
        ({6600, 6601}, []),
        ({6600, 1}, ["TT01"]),  # one wrong sample among good ones
        ({1}, ["TT01"]),
        (set(), ["TT01"]),
    ],
)
def test_every_plc_value_must_come_from_otsim(sampled: set[int], bad: list[str]) -> None:
    assert checks.not_served({"TT01": {6599, 6600, 6601}}, {"TT01": sampled}) == bad


@pytest.mark.parametrize(("delay_s", "failed"), [(30.0, []), (0.0, ["head pressure high alarm bit"])])
def test_the_alarm_must_wait_for_its_on_delay(
    monkeypatch: pytest.MonkeyPatch, delay_s: float, failed: list[str]
) -> None:
    now: list[float] = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    class Plc:
        def ints(self, space: str, address: int, count: int = 1) -> list[int]:
            return [2700] if space == "input" else [int(now[0] >= delay_s)]

    class Fuxa:
        def get(self, names: list[str]) -> dict[str, float | None]:
            return {n: float(now[0] >= delay_s) for n in names}

    def row(tag: str) -> checks.Row:
        return checks.Row(
            tag=tag, type="", scaling=0, rio_space=None, otsim_register=None, plc_iec="",
            slave_space="", slave_pdu_address=0, scada_access="",
        )

    monkeypatch.setattr(checks, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=sleep))
    monkeypatch.setattr(checks, "Modbus", lambda _host: Plc())
    monkeypatch.setattr(checks, "Fuxa", lambda _ctx: Fuxa())
    ctx = checks.Ctx(
        rio="", plc="", fuxa="", plc_container="", rows={t: row(t) for t in (HIGH, PRESSURE)},
        layout={}, fuxa_ids={}, fuxa_user="", fuxa_password="",
    )
    results = checks.Results()
    checks.fault(ctx, results)
    assert results.failed == failed

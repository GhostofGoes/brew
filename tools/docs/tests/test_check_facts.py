"""The fact check and the name check, against the model of the repository."""

from __future__ import annotations

from pathlib import Path

import check_facts
import pytest
from check_facts import Exception_, Model

ROOT: Path = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def known() -> Model:
    return check_facts.model(ROOT)


def found(text: str, known: Model) -> list[tuple[str, str]]:
    return [(kind, value) for _, kind, value, _ in check_facts.facts(text, known)]


def test_the_model_has_the_range(known: Model) -> None:
    assert {"plc-cellar", "ews", "fw-ot", "sim-ctl"} <= known.hosts
    assert {"plc", "rio", "fw", "sim", "soc"} <= known.host_prefixes
    assert {"CTRL", "FIELD-CEL", "MGMT"} <= known.vlans
    assert "cm-openplc.qc2" in known.images and "vyos.qc2" in known.images
    assert "CEL.FV101.TT01.PV" in known.tags and "CEL.FV101" in known.tags
    assert "T0843" in known.techniques and "T0855" not in known.techniques


@pytest.mark.parametrize(
    "text",
    [
        "`plc-cellar` is at 10.20.10.12, and `mbpoll -r 101 10.20.10.12` reads it.",
        "CTRL is 10.20.10.0/24, and its broadcast address is 10.20.10.255.",
        "The plant is inside 10.20.0.0/16. A route to 0.0.0.0/0, a mask of 255.255.255.0, and 127.0.0.1.",
        "Section 1.2.3.4000 of a standard, and version 300.1.2.3.",
        "FIELD-CEL is VLAN 110, and VLAN ID 101 is INET.",
        "At the pub, `fc-plc-cellar` is on FC-PLANT, which is VLAN 221, and `ep-fw-ot` is at the brewery.",
        "`cm-openplc.qc2` is built from `images/cm-openplc.yml`, and `vyos.qc2` is not.",
        "The hook `cm-netcheck` and the unit `cm-openplc-watch.service`.",
        "`CEL.FV101.TT01.PV`, the loop `CEL.FV101.TT01`, and `ns=2;s=BH.HLT.TT01.PV`.",
        "T0843 Program Download and T1692.001.",
        "The utility-facing router is `util-rtr`. A plc-like word in prose is not read.",
        "The file `scada-fuxa-project.json`, the path `plc/plc-cellar/README.md`, and `$host-name`.",
        "See <https://example.com/plc-nothing/10.99.99.99> and [a page](plc-nothing.md).",
        "```shell\nping 10.20.10.12  # plc-cellar\n```",
    ],
)
def test_what_the_range_has_passes(known: Model, text: str) -> None:
    assert found(text, known) == []


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Read it from `plc-celar`.", ("host", "plc-celar")),
        ("```shell\nssh soc-wazuh\n```", ("host", "soc-wazuh")),
        ("The PLC is at 10.20.10.99.", ("address", "10.20.10.99")),
        ("The net is 10.77.0.0/16.", ("address", "10.77.0.0/16")),
        ("It is on FIELD-XYZ.", ("vlan", "FIELD-XYZ")),
        ("It is VLAN 999.", ("vlan", "999")),
        ("It boots `cm-openplcc.qc2`.", ("image", "cm-openplcc.qc2")),
        ("Run the hook `cm-no-such-hook`.", ("image", "cm-no-such-hook")),
        ("The tag is `BH.HLT.TT99.PV`.", ("tag", "BH.HLT.TT99.PV")),
        ("It is T0855.", ("technique", "T0855")),
        ("attack:\n  - T9999", ("technique", "T9999")),
    ],
)
def test_what_the_range_does_not_have_is_reported(known: Model, text: str, problem: tuple[str, str]) -> None:
    assert problem in found(text, known)


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("Cherry Mountain Brewery", "Cherry Mountain"),
        ("the Cherrymountain range", "Cherrymountain"),
        ("Phenix starts the VMs.", "Phenix"),
        ("Minimega runs them.", "Minimega"),
        ("Open Fuxa.", "Fuxa"),
        ("An OpenPlc runtime.", "OpenPlc"),
        ("The OT-sim devices.", "OT-sim"),
        ("Malcom has the packets.", "Malcom"),  # codespell:ignore
        ("A Wireguard tunnel.", "Wireguard"),
        ("Over Bacnet.", "Bacnet"),
        ("The OPC-UA server.", "OPC-UA"),
        ("A Scorch run.", "Scorch"),
    ],
)
def test_a_wrong_spelling_is_reported(text: str, wrong: str) -> None:
    assert [value for _, _, value, _ in check_facts.names(text)] == [wrong]


@pytest.mark.parametrize(
    "text",
    [
        "CherryMountain Brewery runs on phenix and minimega, with FUXA, OpenPLC, and ot-sim.",
        'Its IPA is "Fire of the Phenix", and the colors are "Phenix Fire".',
        'The flagship is "Fire of the\nPhenix", a West Coast IPA.',
        "The class `Phenix` and the module `cherrymountain_apps.Cherrymountain` are code.",
        "See [the docs](https://example.com/Phenix/Minimega) and <https://example.com/Fuxa>.",
        "---\ndescription: Phenix in the front matter is not prose.\n---\n\n# A title\n",
        "```text\nPhenix and Fuxa in a code block\n```",
    ],
)
def test_a_right_spelling_passes(text: str) -> None:
    assert check_facts.names(text) == []


def test_an_exception_lets_its_value_through_on_its_page(known: Model) -> None:
    pages: dict[str, str] = {"a.md": "Read `plc-next`.", "b.md": "Read `plc-next`."}
    allowed = [Exception_(value="plc-next", reason="A PLC of an example", page="a.md")]
    problems: list[str] = check_facts.judge(pages, known, allowed)
    assert len(problems) == 1 and problems[0].startswith("b.md:1: host 'plc-next'")
    allowed = [Exception_(value="plc-next", reason="A PLC of an example")]
    assert check_facts.judge(pages, known, allowed) == []


def test_an_exception_that_nothing_uses_is_a_problem(known: Model) -> None:
    allowed = [Exception_(value="plc-next", reason="A PLC of an example", page="a.md")]
    assert check_facts.judge({"a.md": "Nothing here."}, known, allowed) == [
        "tools/docs/exceptions.toml: no page uses the exception for 'plc-next' (page 'a.md')"
    ]


def test_an_exception_needs_a_reason(known: Model) -> None:
    allowed = [Exception_(value="plc-next", reason=" ")]
    assert "has no reason" in check_facts.judge({"a.md": "Read `plc-next`."}, known, allowed)[0]


def test_the_checks_leave_out_the_pages_that_cannot_pass(known: Model) -> None:
    wrong: str = "Phenix reads `plc-celar`."
    pages: dict[str, str] = {
        "archive/old.md": wrong,
        "development/unmerged/next.md": wrong,
        "README.md": wrong,
        "nodes/ews.md": f"---\ngenerated: true\n---\n\n{wrong}",
    }
    assert sorted(check_facts.judge(pages, known, [])) == [
        "README.md:1: name 'Phenix': write phenix",
        "development/unmerged/next.md:1: name 'Phenix': write phenix",
    ]


def test_every_exception_of_the_repository_is_used() -> None:
    assert check_facts.check(ROOT) == []

"""The generated tables, pages, and downloads, against the model they come from."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

import check_pages
import gen_pages
import gen_reference as ref
import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
DOCS: Path = ROOT / "docs"


@pytest.fixture(scope="module")
def every() -> dict[str, dict[str, Any]]:
    return ref.topologies(ROOT)


@pytest.fixture(scope="module")
def snippets() -> dict[str, str]:
    return ref.render(ROOT) | gen_pages.snippets(ROOT, True)


def rows(text: str) -> list[list[str]]:
    """The cells of every Markdown table in a text, without the headers."""
    lines: list[str] = [line for line in text.splitlines() if line.startswith("|")]
    rule = re.compile(r"\|[-:| ]+\|")
    body: list[str] = [
        line
        for index, line in enumerate(lines)
        if not rule.fullmatch(line) and not (index + 1 < len(lines) and rule.fullmatch(lines[index + 1]))
    ]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in body]


def test_the_variants_table_has_the_counts_of_the_topologies(every: dict[str, dict[str, Any]], snippets: dict[str, str]) -> None:
    counts: dict[str, Any] = ref.counts(ROOT, every)
    table: dict[str, list[str]] = {row[0].strip("`"): row for row in rows(snippets["variants.md"])}
    assert set(table) == set(ref.VARIANTS)
    for variant, numbers in counts.items():
        assert table[variant][2:5] == [str(numbers["vms"]), str(numbers["vcpus"]), f"{numbers['memory_gb']} GB"]
        assert len(rows(snippets[f"nodes-{variant}.md"])) == numbers["vms"]
    assert json.loads(snippets["counts.json"]) == counts


def test_the_tables_of_the_plant_have_every_tag_alarm_and_register(snippets: dict[str, str]) -> None:
    for kind, name in (("tags", "tags-full.md"), ("alarms", "alarms-full.md"), ("registers", "registers-full.md")):
        records: list[Any] = ref.generated(ROOT, "full", f"{kind}.json")[kind]
        assert len(rows(snippets[name])) == len(records), kind


def test_a_page_quotes_the_counts_of_a_variant(every: dict[str, dict[str, Any]]) -> None:
    """A count that is worth a sentence (30 or more) is the count of one of the variants."""
    counts: dict[str, Any] = ref.counts(ROOT, every)
    right: dict[str, set[int]] = {
        "VMs": {c["vms"] for c in counts.values()},
        "vCPUs": {c["vcpus"] for c in counts.values()},
        "tags": {c["tags"] for c in counts.values()},
        "alarms": {c["alarms"] for c in counts.values()},
    }
    right["hosts"] = right["nodes"] = right["VMs"]
    wrong: list[str] = []
    # A generated node page counts the tags of its PLC, and the tables are tested above.
    skipped: tuple[str, ...] = ("archive/", "development/unmerged/", "reference/nodes/")
    pages: list[Path] = [page for page in DOCS.rglob("*.md") if not page.relative_to(DOCS).as_posix().startswith(skipped)]
    for page in [*pages, ROOT / "README.md"]:
        for number, unit in re.findall(r"\b(\d+) (VMs|vCPUs|tags|alarms|hosts|nodes)\b", page.read_text(encoding="utf-8")):
            if int(number) >= 30 and int(number) not in right[unit]:
                wrong.append(f"{page.relative_to(ROOT)}: {number} {unit}")
    assert wrong == []


def test_every_node_has_a_page_that_passes_the_page_check(every: dict[str, dict[str, Any]], tmp_path: Path) -> None:
    pages: dict[str, str] = gen_pages.node_pages(ROOT, every)
    hosts: set[str] = {node["general"]["hostname"] for topology in every.values() for node in topology["spec"].get("nodes") or []}
    assert set(pages) == {f"{host}.md" for host in hosts}
    for name, text in pages.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
        assert check_pages.check_page(tmp_path / name, tmp_path) == [], name
        assert gen_pages.front_matter(text)["generated"] is True


def test_a_node_page_has_the_addresses_of_the_topology(every: dict[str, dict[str, Any]]) -> None:
    page: str = gen_pages.node_pages(ROOT, every)["plc-cellar.md"]
    node: dict[str, Any] = next(n for n in ref.nodes_of(ref.workflow(ROOT, "full")["topology"], every) if n["general"]["hostname"] == "plc-cellar")
    for nic in ref.interfaces(node):
        assert f"`{nic['address']}/{nic['mask']}`" in page
    assert "`full`" in page and "`lite`" in page and "`ci`" in page


def test_a_diagram_links_to_the_built_address_of_a_node_page() -> None:
    assert gen_pages.page_link("nodes/fw-ot", directory_urls=True) == "../nodes/fw-ot/"
    assert gen_pages.page_link("nodes/fw-ot", directory_urls=False) == "nodes/fw-ot.html"
    online: str = gen_pages.snippets(ROOT, True)["network-backbone-full.md"]
    offline: str = gen_pages.snippets(ROOT, False)["network-backbone-full.md"]
    assert 'click fw_ot href "../nodes/fw-ot/"' in online
    assert 'click fw_ot href "nodes/fw-ot.html"' in offline


def test_the_detection_tables_have_every_rule(snippets: dict[str, str]) -> None:
    injects: Path = ROOT / "topology" / "phenix-injects"
    sids: list[str] = re.findall(r"\bsid:(\d+);", (injects / "malcolm" / "cherrymountain.rules").read_text(encoding="utf-8"))
    assert sorted(row[0] for row in rows(snippets["detections-suricata.md"])) == sorted(sids)
    ids: list[str] = re.findall(r'<rule id="(\d+)"', (injects / "wazuh" / "cherrymountain_rules.xml").read_text(encoding="utf-8"))
    assert sorted(row[0] for row in rows(snippets["detections-wazuh.md"])) == sorted(ids)


def test_the_matrix_has_the_techniques_of_the_exercise_pages(snippets: dict[str, str]) -> None:
    named: set[str] = set()
    for page in (DOCS / "exercises").glob("*.md"):
        named.update(gen_pages.front_matter(page.read_text(encoding="utf-8")).get("attack") or [])
    assert named
    assert set(re.findall(r"\[(T\d{4}(?:\.\d{3})?)\]", snippets["attack-matrix.md"])) == named


def test_the_glossary_page_has_every_term_of_the_tooltips(snippets: dict[str, str]) -> None:
    terms: list[tuple[str, str]] = gen_pages.glossary_terms(ROOT)
    assert len(terms) > 50
    assert len(rows(snippets["glossary-table.md"])) == len(terms)
    assert len({term for term, _ in terms}) == len(terms), "a term has two definitions"


def test_the_downloads_have_the_records_of_the_model(every: dict[str, dict[str, Any]]) -> None:
    files: dict[str, str] = gen_pages.downloads(ROOT, every)
    assert set(files) == {f"{name}.{kind}" for name in ("tags", "alarms", "registers", "nodes") for kind in ("csv", "json")}
    for name in ("tags", "alarms", "registers", "nodes"):
        records: list[dict[str, Any]] = json.loads(files[f"{name}.json"])
        table: list[dict[str, str]] = list(csv.DictReader(io.StringIO(files[f"{name}.csv"])))
        assert len(table) == len(records) > 0, name
    assert len(json.loads(files["tags.json"])) == len(ref.generated(ROOT, "full", "tags.json")["tags"])


def test_a_page_includes_only_what_exists(snippets: dict[str, str]) -> None:
    """A snippet that was renamed must fail here, and not only in the build of the site."""
    places: list[Path] = [DOCS, ROOT / "tools" / "docs" / "includes", ROOT]
    missing: list[str] = []
    for page in DOCS.rglob("*.md"):
        for name in re.findall(r'^\s*--8<-- "([^"]+)"', page.read_text(encoding="utf-8"), re.M):
            file: str = name.split(":")[0]
            if file not in snippets and not any((place / file).is_file() for place in places):
                missing.append(f"{page.relative_to(DOCS)}: {name}")
    assert missing == []


def test_a_readme_section_keeps_its_links_working() -> None:
    """The site shows parts of four READMEs. A link in them goes to GitHub or to a page."""
    for name, (source, _first, _last, page, _shift) in gen_pages.README_SECTIONS.items():
        text: str = gen_pages.snippets(ROOT, True)[name]
        assert text.strip(), name
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            path: Path = (DOCS / page).parent / target.split("#")[0]
            assert path.resolve().is_file(), f"{source} in {page}: {target}"

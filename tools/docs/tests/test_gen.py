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

#: What the plan of the fleet says the whole of it will have.
PLANNED: tuple[tuple[int, str], ...] = ((136, "VMs"), (195, "vCPUs"))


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
    assert list(table) == list(ref.VARIANTS) == ["full", "lite", "ci", "ferrofire"]
    for variant, numbers in counts.items():
        assert table[variant][2:5] == [str(numbers["vms"]), str(numbers["vcpus"]), f"{numbers['memory_gb']} GB"]
        assert len(rows(snippets[f"nodes-{variant}.md"])) == numbers["vms"]
    assert json.loads(snippets["counts.json"]) == counts


def test_a_table_of_nodes_has_a_zone_column_only_when_a_node_has_a_zone(snippets: dict[str, str]) -> None:
    """No router of the WAN is in a zone, and an empty column makes the table too wide for the page."""
    assert snippets["nodes-wan.md"].splitlines()[0] == "| Node | Image | vCPUs | Memory | Interfaces | What it is |"
    assert snippets["nodes-full.md"].splitlines()[0] == "| Node | Zone | Image | vCPUs | Memory | Interfaces | What it is |"
    assert {len(row) for row in rows(snippets["nodes-wan.md"])} == {6}
    assert {len(row) for row in rows(snippets["nodes-full.md"])} == {7}


def test_the_fleet_table_has_each_site_and_the_wan(every: dict[str, dict[str, Any]], snippets: dict[str, str]) -> None:
    table: dict[str, list[str]] = {row[0].split("`")[1]: row for row in rows(snippets["fleet.md"])}
    counts: dict[str, Any] = ref.counts(ROOT, every, ref.FLEET)
    assert list(table) == list(ref.FLEET) == ["site-fr", "site-ep", "site-cs", "site-fc", "wan"]
    for name, numbers in counts.items():
        assert table[name][2] == f"{numbers['vms']} VMs, {numbers['vcpus']} vCPUs, {numbers['memory_gb']} GB"
        assert len(rows(snippets[f"nodes-{name}.md"])) == numbers["vms"]
        assert rows(snippets[f"networks-{name}.md"])
    assert table["site-fc"][0] == "`site-fc`, Fort Collins"
    assert (ROOT / "topology" / "phenix-site-fc.yml").is_file() and "`topology/phenix-site-fc.yml`" in table["site-fc"]
    assert set(ref.FLEET.values()) == {p.name for pattern in ("phenix-site-*.yml", "phenix-wan.yml") for p in (ROOT / "topology").glob(pattern)}


def test_an_image_that_full_does_not_boot_names_its_nodes(snippets: dict[str, str]) -> None:
    images: dict[str, list[str]] = {row[0].strip("`"): row for row in rows(snippets["images.md"])}
    assert images["cm-sensor.qc2"][3] == "none (in the fleet: ep-sensor, cs-sensor, fc-sensor)"
    assert images["cm-ferrofire.qc2"][3] == "none (in `ferrofire`: rio-cellar)"
    assert "none" not in images["cm-openplc.qc2"][3]
    # A placeholder in the comment of a config is text, not a tag of the page.
    assert "(&lt;code>-sensor)" in images["cm-sensor.qc2"][4]


def test_the_tables_of_the_plant_have_every_tag_alarm_and_register(snippets: dict[str, str]) -> None:
    for kind, name in (("tags", "tags-full.md"), ("alarms", "alarms-full.md"), ("registers", "registers-full.md")):
        records: list[Any] = ref.generated(ROOT, "full", f"{kind}.json")[kind]
        assert len(rows(snippets[name])) == len(records), kind


def test_a_page_quotes_the_counts_of_a_variant(every: dict[str, dict[str, Any]]) -> None:
    """A count that is worth a sentence (30 or more) is the count of one of the variants, of
    one of the sites, or of the WAN."""
    counts: dict[str, Any] = ref.counts(ROOT, every) | ref.counts(ROOT, every, ref.FLEET)
    right: dict[str, set[int]] = {
        "VMs": {c["vms"] for c in counts.values()},
        "vCPUs": {c["vcpus"] for c in counts.values()},
        "tags": {c["tags"] for c in counts.values()},
        "alarms": {c["alarms"] for c in counts.values()},
    }
    # The size of the whole fleet is a plan, and its page is the plan.
    planned: str = (DOCS / "multisite" / "PLANS.md").read_text(encoding="utf-8")
    for number, unit in PLANNED:
        assert f"{number} {unit}" in planned
        right[unit].add(number)
    right["hosts"] = right["nodes"] = right["VMs"]
    wrong: list[str] = []
    # A generated node page counts the tags of its PLC, and the tables are tested above.
    # The plan of the fleet counts what is not built.
    skipped: tuple[str, ...] = ("archive/", "development/unmerged/", "reference/nodes/", "multisite/PLANS.md", "multisite/REGIONS.md")
    pages: list[Path] = [page for page in DOCS.rglob("*.md") if not page.relative_to(DOCS).as_posix().startswith(skipped)]
    for page in [*pages, ROOT / "README.md"]:
        for number, unit in re.findall(r"\b(\d+) (VMs|vCPUs|tags|alarms|hosts|nodes)\b", page.read_text(encoding="utf-8")):
            if int(number) >= 30 and int(number) not in right[unit]:
                wrong.append(f"{page.relative_to(ROOT)}: {number} {unit}")
    assert wrong == []


def test_every_node_has_a_page_that_passes_the_page_check(every: dict[str, dict[str, Any]], tmp_path: Path) -> None:
    pages: dict[str, str] = gen_pages.node_pages(ROOT, every)
    # The fleet has the same nodes with other names, so its pages have tables of them instead.
    hosts: set[str] = {
        node["general"]["hostname"]
        for variant in ref.VARIANTS
        for node in ref.nodes_of(ref.workflow(ROOT, variant)["topology"], every)
    }
    assert set(pages) == {f"{host}.md" for host in hosts}
    for name, text in pages.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
        assert check_pages.check_page(tmp_path / name, tmp_path) == [], name
        assert gen_pages.front_matter(text)["generated"] is True


def test_a_node_page_says_which_variants_have_injected_files(every: dict[str, dict[str, Any]]) -> None:
    """A page without the names would say that every variant has them."""
    pages: dict[str, str] = gen_pages.node_pages(ROOT, every)
    assert "In `ferrofire`, phenix puts 2 files on this node's disk before it boots." in pages["rio-cellar.md"]
    assert "| `ferrofire` | field-cel | VirtualMachine | `cm-ferrofire.qc2` |" in pages["rio-cellar.md"]
    assert "In `ci` and `ferrofire`, phenix puts 9 files" in pages["plc-cellar.md"]
    assert re.search(r"^phenix puts \d+ files? on this node's disk", pages["dmz-vpn.md"], re.MULTILINE)
    assert "**Not in `ci` or `ferrofire`.**" in pages["plc-power.md"]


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


SITES: tuple[str, ...] = ("fr", "ep", "cs", "fc")


def boxes(diagram: str) -> dict[str, list[str]]:
    """The lines of text of every box of a Mermaid diagram, by the name on the first line."""
    labels: list[list[str]] = [label.split("<br/>") for label in re.findall(r'^\s*\w+(?:\[\[?|\(\[|\{\{)"([^"]+)"', diagram, re.MULTILINE)]
    return {re.sub(r"</?b>", "", label[0]): label[1:] for label in labels}


@pytest.mark.parametrize("code", SITES)
def test_a_site_diagram_has_every_network_and_host_of_the_site(
    code: str, every: dict[str, dict[str, Any]], snippets: dict[str, str]
) -> None:
    drawn: dict[str, list[str]] = boxes(snippets[f"network-site-{code}.md"])
    spec: dict[str, Any] = ref.workflow(ROOT, f"site-{code}")
    nodes: list[dict[str, Any]] = ref.nodes_of(spec["topology"], every)
    firewalls: set[str] = {n["general"]["hostname"] for n in nodes if n["type"] == "Firewall"}
    # The simulation's networks are left out, as in the diagrams of the single brewery.
    networks: set[str] = set(spec["vlans"]) - {f"{code.upper()}-MGMT", "MIRROR"}
    assert set(drawn) == networks | firewalls
    for node in nodes:
        hostname: str = node["general"]["hostname"]
        for nic in ref.interfaces(node):
            if nic["vlan"] in networks and hostname not in firewalls:
                line: str = f".{nic['address'].split('.')[-1]} {hostname.removeprefix(code + '-')}"
                assert line in drawn[nic["vlan"]], f"{hostname} on {nic['vlan']}"


def test_a_site_diagram_puts_a_field_network_behind_its_plc_and_not_behind_a_firewall(snippets: dict[str, str]) -> None:
    pub: str = snippets["network-site-fc.md"]
    assert "FC_PLANT --- FC_FIELD_CEL\n" in pub
    assert "fc_fw_edge --- FC_PLANT\n" in pub
    # At ep, each PLC has a network of its own, and two devices reach the power equipment.
    plains: str = snippets["network-site-ep.md"]
    assert "EP_CTRL_CEL --- EP_FIELD_CEL\n" in plains
    assert "EP_CTRL_PWR --- EP_FIELD_PWR\n" in plains
    assert "EP_DERLINK --- EP_FIELD_PWR\n" in plains
    for code in SITES:
        diagram: str = snippets[f"network-site-{code}.md"]
        assert not re.search(r"fw_\w+ --- \w*FIELD|FIELD_\w+ --- \w*fw_", diagram)
        # A box with double sides is a network that no router has an address on.
        assert set(re.findall(r'^\s*(\w+)\[\["', diagram, re.MULTILINE)) == set(re.findall(rf"\b{code.upper()}_FIELD_\w+(?=\[)", diagram))
        # Dashed means "planned" on the architecture page, and all of this is in the topology.
        assert "dash" not in diagram


def test_a_site_diagram_has_a_block_for_what_is_behind_a_second_firewall(snippets: dict[str, str]) -> None:
    flagship: str = snippets["network-site-fr.md"]
    block: str = flagship.split("  subgraph ")[1].split("\n  end\n")[0]
    assert "FR_CTRL[" in block and "FR_FIELD_PWR[" in block and "fr_fw_ot{{" in block
    assert "FR_CORP[" not in block and "FR_DMZ[" not in block and "fr_fw_edge{{" not in block
    for code in ("cs", "fc"):
        assert "subgraph" not in snippets[f"network-site-{code}.md"]


def test_a_site_diagram_names_the_isp_of_each_link(snippets: dict[str, str]) -> None:
    drawn: dict[str, list[str]] = boxes(snippets["network-site-fc.md"])
    assert drawn["WAN-SC-FC"] == ["to ShadeCast Cable"]
    assert drawn["WAN-MM-FC"] == ["to Marmot Wireless"]


def test_the_node_table_of_a_site_links_to_the_node_of_the_single_brewery(
    every: dict[str, dict[str, Any]], snippets: dict[str, str]
) -> None:
    pages: set[str] = set(gen_pages.variants_of(ROOT, every))
    counts: dict[str, Any] = ref.counts(ROOT, every, ref.FLEET)
    for code in SITES:
        table: list[list[str]] = rows(snippets[f"node-index-site-{code}.md"])
        hosts: list[str] = counts[f"site-{code}"]["hosts"]
        assert len(table) == len(hosts)
        for hostname in hosts:
            plain: str = hostname.removeprefix(f"{code}-")
            # The sensor is the one node that the single brewery does not have.
            assert (plain in pages) == (plain != "sensor")
            want: str = f"[`{hostname}`](../reference/nodes/{plain}.md)" if plain in pages else f"`{hostname}`"
            assert [row[0] for row in table].count(want) == 1
        # More columns do not fit the page: node, interfaces, and what it is.
        assert {len(row) for row in table} == {3}


def test_a_node_of_a_site_has_the_image_and_the_size_of_the_node_that_its_row_links_to(every: dict[str, dict[str, Any]]) -> None:
    """The table of a site leaves both out, and the page says that the linked page is right about them."""

    def parts(variant: str) -> dict[str, tuple[Any, ...]]:
        prefix: str = f"{variant.removeprefix('site-')}-" if variant.startswith("site-") else ""
        return {
            node["general"]["hostname"].removeprefix(prefix): (
                ref.image_of(node),
                node["hardware"]["vcpus"],
                node["hardware"]["memory"],
            )
            for node in ref.nodes_of(ref.workflow(ROOT, variant)["topology"], every)
        }

    single: dict[str, tuple[Any, ...]] = parts("full")
    for code in SITES:
        for plain, has in parts(f"site-{code}").items():
            assert plain == "sensor" or has == single[plain], f"{code}-{plain}"


def test_the_architecture_page_has_every_conduit_between_the_sites() -> None:
    """A rule for one more conduit between two sites fails here until the page has it."""
    page: str = (DOCS / "multisite" / "architecture.md").read_text(encoding="utf-8")
    services: set[str] = set()
    for code in SITES:
        text: str = (ROOT / "topology" / "phenix-configs" / f"scenario-site-{code}.yml").read_text(encoding="utf-8")
        services |= {f"{port}/{protocol}" for protocol, port in re.findall(r"description: '?fleet-[\w-]+: \S+ to \S+ (\w+)/(\d+)", text)}
    assert services
    assert [service for service in sorted(services) if service not in page] == []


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


def test_the_download_of_the_nodes_has_a_row_for_each_form_of_a_node(every: dict[str, dict[str, Any]]) -> None:
    """A node with another image or other networks in a variant has a row for it."""
    nodes: list[dict[str, Any]] = json.loads(gen_pages.downloads(ROOT, every)["nodes.json"])
    images: dict[str, str] = {node["variants"]: node["image"] for node in nodes if node["hostname"] == "rio-cellar"}
    assert images == {"full lite ci": "cm-otsim.qc2", "ferrofire": "cm-ferrofire.qc2"}
    pairs: list[tuple[str, str]] = [(node["hostname"], variant) for node in nodes for variant in node["variants"].split()]
    assert len(pairs) == len(set(pairs)) == sum(len(v) for v in gen_pages.variants_of(ROOT, every).values())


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

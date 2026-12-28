#!/usr/bin/env python3
"""Write the generated pages, diagrams, and downloads of the documentation.

``gen_reference.py`` writes tables that a page includes. This module writes the rest of
what the site takes from the files the range runs on:

- one page for each node (``docs/reference/nodes/<hostname>.md``),
- network diagrams in Mermaid, where each node links to its page,
- the detections of the SOC (Suricata rules, Zeek notices, Wazuh rules) as tables,
- the ATT&CK for ICS matrix of the exercise pages (their ``attack:`` front matter),
- the glossary as a table (from ``tools/docs/includes/glossary.md``, which also gives
  every page its tooltips),
- CSV and JSON copies of the tags, alarms, registers, and nodes
  (``docs/reference/data/``).

Nothing that this module writes is committed. ``build.py`` runs it before every build.
"""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET  # noqa: S405 - the rules file is the repository's own
from pathlib import Path
from typing import Any

import yaml

import gen_reference as ref

#: The tactics of ATT&CK for ICS, in the order of the matrix.
TACTICS: dict[str, str] = {
    "initial-access": "Initial Access",
    "execution": "Execution",
    "persistence": "Persistence",
    "privilege-escalation": "Privilege Escalation",
    "evasion": "Evasion",
    "discovery": "Discovery",
    "lateral-movement": "Lateral Movement",
    "collection": "Collection",
    "command-and-control": "Command and Control",
    "inhibit-response-function": "Inhibit Response Function",
    "impair-process-control": "Impair Process Control",
    "impact": "Impact",
}

#: Zone labels of the topology that are also tags of the ``zone`` family.
ZONE_TAGS: frozenset[str] = frozenset(
    {"inet", "vendor", "util", "corp", "dmz", "ops", "hmi", "ctrl", "field", "derlink", "bas", "soc", "mgmt", "wan"}
)


def front_matter(text: str) -> dict[str, Any]:
    """The YAML front matter of a page, or an empty mapping."""
    if not text.startswith("---\n"):
        return {}
    end: int = text.find("\n---\n", 4)
    if end < 0:
        return {}
    data: Any = yaml.safe_load(text[4:end])
    return data if isinstance(data, dict) else {}


def title_of(text: str) -> str:
    found = re.search(r"^# (.+)$", text, re.MULTILINE)
    return found.group(1).strip() if found else ""


def page_link(target: str, directory_urls: bool) -> str:
    """The URL of a page from a page in the same folder, as a browser resolves it.

    Mermaid does not rewrite a link as Markdown does, so a diagram needs the built URL.
    ``target`` is a path from the folder of the page that holds the diagram, without ``.md``.
    """
    if directory_urls:
        return f"../{target}/"
    return f"{target}.html"


# --- the nodes ------------------------------------------------------------------------------


def variants_of(root: Path, every: dict[str, dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Every node by hostname, then by the variants that have it."""
    found: dict[str, dict[str, dict[str, Any]]] = {}
    for variant in ref.VARIANTS:
        for node in ref.nodes_of(ref.workflow(root, variant)["topology"], every):
            found.setdefault(node["general"]["hostname"], {})[variant] = node
    return found


def zone_of(node: dict[str, Any]) -> str:
    return str((node.get("labels") or {}).get("zone", ""))


def memory_of(node: dict[str, Any]) -> str:
    return f"{int((node.get('hardware') or {}).get('memory', 0)) / 1024:g} GB"


def node_description(hostname: str, what: str) -> str:
    """A page description of 50 to 160 characters."""
    tail: str = "its zone, image, resources, addresses, and injected files in each variant."
    what = what.rstrip(".")
    text: str = f"The {hostname} node ({what}): {tail}" if what else f"The {hostname} node of the range: {tail}"
    if len(text) > 160:
        text = f"The {hostname} node of the range: {tail}"
    return text


def node_page(root: Path, hostname: str, variants: dict[str, dict[str, Any]], plant: dict[str, Any]) -> str:
    """The page of one node."""
    first: dict[str, Any] = next(iter(variants.values()))
    what: str = first["general"].get("description", "")
    zone: str = zone_of(first)
    tags: list[str] = ["role:range-builder"]
    zone_tag: str = "field" if zone.startswith("field") else zone
    if zone_tag in ZONE_TAGS:
        tags.append(f"zone:{zone_tag}")
    host: dict[str, Any] = (plant.get("hosts") or {}).get(hostname) or {}

    lines: list[str] = ["---", f"description: {json.dumps(node_description(hostname, what))}", "tags:"]
    lines += [f"  - {tag}" for tag in tags]
    lines += ["generated: true", "---", "", f"# {hostname}", ""]
    if what:
        lines += [f"{what}.".replace("..", "."), ""]
    lines += [
        "This page is generated from the topology files at build time, so it's what the range",
        "boots. [All nodes](index.md) has the whole list.",
        "",
    ]

    rows: list[list[Any]] = [
        [
            ref.code(variant),
            zone_of(node),
            node.get("type", ""),
            ref.code(ref.image_of(node)),
            (node.get("hardware") or {}).get("vcpus", ""),
            memory_of(node),
        ]
        for variant, node in variants.items()
    ]
    lines += ["## In each variant", "", ref.table(["Variant", "Zone", "Type", "Image", "vCPUs", "Memory"], rows)]
    missing: list[str] = [v for v in ref.VARIANTS if v not in variants]
    if missing:
        lines += [f"**Not in {' or '.join(ref.code(v) for v in missing)}.**", ""]
    if host.get("role"):
        lines += [f"The plant model gives it the role `{host['role']}`.", ""]

    lines += ["## Interfaces", ""]
    for variant, node in variants.items():
        same: list[str] = [v for v, other in variants.items() if ref.interfaces(other) == ref.interfaces(node)]
        if same[0] != variant:
            continue
        nic_rows: list[list[Any]] = [
            [
                ref.code(nic.get("name", "")),
                f"[`{nic.get('vlan', '')}`](../networks.md)",
                ref.code(f"{nic['address']}/{nic.get('mask', '')}") if nic.get("address") else nic.get("proto", ""),
                ref.code(nic.get("gateway", "")),
            ]
            for nic in ref.interfaces(node)
        ]
        if len(variants) > 1 and len(same) < len(variants):
            lines += [f"In {', '.join(ref.code(v) for v in same)}:", ""]
        lines += [ref.table(["Interface", "VLAN", "Address", "Gateway"], nic_rows)]
    routes: list[dict[str, Any]] = (first.get("network") or {}).get("routes") or []
    if routes:
        lines += ["Static routes:", ""]
        lines += [ref.table(["Destination", "Next hop"], [[ref.code(r.get("destination")), ref.code(r.get("next"))] for r in routes])]

    widest: dict[str, Any] = max(variants.values(), key=lambda n: len(n.get("injections") or []))
    injections: list[dict[str, Any]] = widest.get("injections") or []
    if injections:
        having: list[str] = [ref.code(v) for v, node in variants.items() if node.get("injections")]
        where: str = "" if len(having) == len(variants) else f"In {', '.join(having[:-1])}{' and ' if len(having) > 1 else ''}{having[-1]}, "
        lines += [
            "## Injected files",
            "",
            f"{where}phenix puts {len(injections)} {'file' if len(injections) == 1 else 'files'} on this node's disk before it boots.",
            "",
            ref.table(
                ["Path on the node", "What it is"],
                [[ref.code(i.get("dst", "")), i.get("description", "")] for i in injections],
            ),
        ]

    owned: list[dict[str, Any]] = []
    served: list[dict[str, Any]] = []
    for variant in variants:
        path: Path = root / "topology" / "plant" / "generated" / variant / "registers.json"
        if not path.is_file():
            continue
        registers: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["registers"]
        owned = [r for r in registers if r.get("plc") == hostname]
        served = [r for r in registers if r.get("rio") == hostname]
        break
    if owned:
        lines += ["## Tags", "", f"This PLC owns {len(owned)} tags. [Registers](../registers.md) has each one's address.", ""]
    if served:
        lines += [
            "## Field points",
            "",
            f"This device serves {len(served)} points to its PLC. [Registers](../registers.md) has each one's register.",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def node_pages(root: Path, every: dict[str, dict[str, Any]]) -> dict[str, str]:
    """The page of every node, by file name."""
    plant: dict[str, Any] = ref.load_yaml(root / "topology" / "plant" / "plant.yaml")
    return {f"{hostname}.md": node_page(root, hostname, variants, plant) for hostname, variants in variants_of(root, every).items()}


def nodes_index_table(root: Path, variant: str, every: dict[str, dict[str, Any]]) -> str:
    """The node table of one variant, with a link from each node to its page."""
    rows: list[list[Any]] = []
    for node in ref.nodes_of(ref.workflow(root, variant)["topology"], every):
        hostname: str = node["general"]["hostname"]
        rows.append(
            [
                f"[`{hostname}`]({hostname}.md)",
                zone_of(node),
                ref.code(ref.image_of(node)),
                (node.get("hardware") or {}).get("vcpus", ""),
                memory_of(node),
                ref.addresses(node),
                node["general"].get("description", ""),
            ]
        )
    return ref.table(["Node", "Zone", "Image", "vCPUs", "Memory", "Interfaces", "What it is"], rows)


def site_nodes_table(root: Path, code: str, every: dict[str, dict[str, Any]]) -> str:
    """The nodes of one site of the fleet, for its page in ``docs/multisite/``.

    A site has no node pages of its own. Its nodes link to those of the single brewery that
    they are made from, which also have the image and the size, so the table leaves those out
    and fits the page. A sensor has no link, because the single brewery has no sensor.
    """
    pages: set[str] = set(variants_of(root, every))
    rows: list[list[Any]] = []
    for node in ref.nodes_of(ref.workflow(root, f"site-{code}")["topology"], every):
        hostname: str = node["general"]["hostname"]
        page: str = hostname.removeprefix(f"{code}-")
        rows.append(
            [
                f"[`{hostname}`](../reference/nodes/{page}.md)" if page in pages else ref.code(hostname),
                ref.addresses(node),
                node["general"].get("description", ""),
            ]
        )
    return ref.table(["Node", "Interfaces", "What it is"], rows)


# --- the network diagrams -------------------------------------------------------------------


def ident(name: str) -> str:
    """A Mermaid node id."""
    return re.sub(r"[^A-Za-z0-9]", "_", name)


def subnet_of(nodes: list[dict[str, Any]], vlan: str) -> str:
    import ipaddress

    for node in nodes:
        for nic in ref.interfaces(node):
            if nic.get("vlan") == vlan and nic.get("address") and nic.get("mask"):
                return str(ipaddress.ip_interface(f"{nic['address']}/{nic['mask']}").network)
    return ""


def backbone_diagram(root: Path, variant: str, every: dict[str, dict[str, Any]], directory_urls: bool) -> str:
    """The VLANs and the nodes that join two or more of them. MGMT and MIRROR are left out."""
    spec: dict[str, Any] = ref.workflow(root, variant)
    nodes: list[dict[str, Any]] = ref.nodes_of(spec["topology"], every)
    skip: set[str] = {"MGMT", "MIRROR"}
    lines: list[str] = ["```mermaid", "flowchart LR"]
    used: set[str] = set()
    links: list[str] = []
    clicks: list[str] = []
    for node in nodes:
        nics: list[dict[str, Any]] = [n for n in ref.interfaces(node) if n.get("vlan") not in skip]
        if len(nics) < 2:
            continue
        hostname: str = node["general"]["hostname"]
        shape: str = f'{ident(hostname)}["{hostname}"]'
        lines.append(f"  {shape}")
        clicks.append(f'  click {ident(hostname)} href "{page_link("nodes/" + hostname, directory_urls)}" "{hostname}"')
        for nic in nics:
            used.add(nic["vlan"])
            links.append(f'  {ident(hostname)} ---|"{nic.get("address", "")}"| V_{ident(nic["vlan"])}')
    for vlan in spec["vlans"]:
        if vlan in used:
            lines.append(f'  V_{ident(vlan)}(["{vlan}<br/>{subnet_of(nodes, vlan)}"])')
    lines += links + clicks
    lines += ["  classDef vlan stroke-dasharray: 4 3", "  class " + ",".join(f"V_{ident(v)}" for v in spec["vlans"] if v in used) + " vlan", "```", ""]
    return "\n".join(lines)


def vlan_diagrams(root: Path, variant: str, every: dict[str, dict[str, Any]], directory_urls: bool) -> str:
    """One diagram for each VLAN, with every node on it."""
    spec: dict[str, Any] = ref.workflow(root, variant)
    nodes: list[dict[str, Any]] = ref.nodes_of(spec["topology"], every)
    parts: list[str] = []
    for vlan, number in spec["vlans"].items():
        members: list[tuple[str, str]] = [
            (node["general"]["hostname"], nic.get("address", ""))
            for node in nodes
            for nic in ref.interfaces(node)
            if nic.get("vlan") == vlan
        ]
        subnet: str = subnet_of(nodes, vlan)
        heading: str = f"### {vlan}\n\nVLAN {number}" + (f", `{subnet}`" if subnet else "") + f", {len(members)} nodes.\n\n"
        if not members:
            parts.append(heading.replace(f", {len(members)} nodes", ", no node has an address on it"))
            continue
        lines: list[str] = ["```mermaid", "flowchart LR", f'  V(["{vlan}<br/>{subnet}"])']
        for hostname, address in members:
            lines.append(f'  V --- {ident(hostname)}["{hostname}<br/>{address}"]')
        for hostname, _ in members:
            lines.append(f'  click {ident(hostname)} href "{page_link("nodes/" + hostname, directory_urls)}" "{hostname}"')
        lines += ["  classDef vlan stroke-dasharray: 4 3", "  class V vlan", "```", ""]
        parts.append(heading + "\n".join(lines) + "\n")
    return "".join(parts)


#: The settings of a site's diagram. The hosts of a network are lines of one box, so the box
#: is as wide as its longest line. Mermaid's own width would break a hostname at a hyphen.
SITE_DIAGRAM: str = (
    '%%{init: {"layout": "elk", "elk": {"forceNodeModelOrder": true}, '
    '"flowchart": {"rankSpacing": 40, "wrappingWidth": 260, "minNodeWidth": 40, "padding": 8}}}%%'
)


def site_diagram(root: Path, code: str, every: dict[str, dict[str, Any]]) -> str:
    """The whole network of one site: a box for each network with its hosts, and the firewalls.

    A field network hangs off the network of its PLC. No router has an address there, so its
    box has double sides. It is not dashed, because dashed means "planned" on the architecture
    page. What is behind a second firewall is a block of its own, with its networks in a
    column: side by side, the ten of a site are too small to read. The networks of the
    simulation (MGMT and MIRROR) are left out.
    """
    spec: dict[str, Any] = ref.workflow(root, f"site-{code}")
    nodes: list[dict[str, Any]] = ref.nodes_of(spec["topology"], every)
    networks: dict[str, list[tuple[str, str]]] = {
        vlan: [(n["general"]["hostname"], nic["address"]) for n in nodes for nic in ref.interfaces(n) if nic.get("vlan") == vlan]
        for vlan in spec["vlans"]
        if vlan not in {f"{code.upper()}-MGMT", "MIRROR"}
    }
    site: dict[str, Any] = next(s for s in ref.load_yaml(root / "topology" / "plant" / "sites.yaml")["sites"] if s["code"] == code)
    isps: dict[str, str] = {r["name"]: r["title"] for r in ref.load_yaml(root / "topology" / "wan" / "wan.yaml")["routers"]}
    uplinks: dict[str, str] = {link["address"].split("/")[0]: isps[link["isp"]] for link in site["uplinks"]}
    # The edge has the links to the ISPs, so it is the first.
    firewalls: list[str] = sorted(
        (n["general"]["hostname"] for n in nodes if n["type"] == "Firewall"),
        key=lambda name: not any((name, address) in members for members in networks.values() for address in uplinks),
    )
    shapes: dict[str, str] = {name: f'  {ident(name)}{{{{"{name}"}}}}' for name in firewalls}
    links: dict[str, list[str]] = {}
    for vlan, members in networks.items():
        routers: list[str] = [name for name in firewalls if name in dict(members)]
        hosts: list[tuple[str, str]] = [(name, address) for name, address in members if name not in firewalls]
        if not hosts:
            shapes[vlan] = f'  {ident(vlan)}(["<b>{vlan}</b><br/>to {uplinks[members[0][1]]}"])'
            links[vlan] = [f"  {ident(vlan)} --- {ident(routers[0])}"]
            continue
        lines: list[tuple[int, str]] = sorted((int(address.split(".")[-1]), name.removeprefix(f"{code}-")) for name, address in hosts)
        text: str = "<br/>".join(f".{octet} {name}" for octet, name in lines)
        label: str = f'["<b>{vlan}</b><br/>{subnet_of(nodes, vlan)}<br/>{text}"]'
        shapes[vlan] = f"  {ident(vlan)}{label if routers else f'[{label}]'}"
        if not routers:
            routers = [v for v, others in networks.items() if v != vlan and {name for name, _ in hosts} & {name for name, _ in others}]
        links[vlan] = [f"  {ident(routers[0])} --- {ident(vlan)}"] + [
            # A network between the two firewalls leads to the block. The rest hang off each router.
            f"  {ident(vlan)} --- INSIDE" if router in firewalls else f"  {ident(router)} --- {ident(vlan)}"
            for router in routers[1:]
        ]
    inside: list[str] = []
    if len(firewalls) > 1:
        front: str = ident(firewalls[0])
        inside = [name for name in shapes if name != firewalls[0] and not any(front in line.split() for line in links.get(name, []))]
    out: list[str] = ["```mermaid", SITE_DIAGRAM, "flowchart TB"]
    out += [shape for name, shape in shapes.items() if name not in inside]
    if inside:
        out += [f'  subgraph INSIDE["behind {firewalls[1]}"]', "  direction LR"]
        out += [shapes[name] for name in inside]
        out += [line for name in inside for line in links.get(name, [])]
        out.append("  end")
    out += [line for name, found in links.items() if name not in inside for line in found]
    out += ["```", ""]
    return "\n".join(out)


# --- the detections -------------------------------------------------------------------------


def rule_option(line: str, name: str) -> str:
    """The value of one option of a Suricata rule, or an empty string."""
    found = re.search(rf"\b{name}:\s*\"?([^;\"]+)\"?;", line)
    return found.group(1) if found else ""


def suricata_table(root: Path) -> str:
    path: Path = root / "topology" / "phenix-injects" / "malcolm" / "cherrymountain.rules"
    rows: list[list[Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not re.match(r"(alert|drop|pass|reject) ", line):
            continue
        usecase = re.search(r"cm_usecase (\w+)", line)
        rows.append(
            [
                rule_option(line, "sid"),
                rule_option(line, "msg").removeprefix("CM "),
                line.split()[1],
                rule_option(line, "priority"),
                ref.code(usecase.group(1)) if usecase else "",
            ]
        )
    rows.sort(key=lambda row: int(row[0]))
    return ref.table(["SID", "What it fires on", "Protocol", "Priority", "Use case"], rows)


def zeek_table(root: Path) -> str:
    path: Path = root / "topology" / "phenix-injects" / "malcolm" / "zeek" / "cherrymountain.zeek"
    text: str = path.read_text(encoding="utf-8")
    block = re.search(r"redef enum Notice::Type \+= \{(.*?)\n\s*\};", text, re.DOTALL)
    rows: list[list[Any]] = []
    comment: list[str] = []
    for line in (block.group(1) if block else "").splitlines():
        line = line.strip()
        if line.startswith("##"):
            comment.append(line.lstrip("#").strip())
        elif line:
            rows.append([ref.code(line.rstrip(",")), re.sub(r"\s*\(DESIGN\.md [^)]*\)", "", " ".join(comment))])
            comment = []
    return ref.table(["Notice", "What it means"], rows)


def wazuh_table(root: Path) -> str:
    path: Path = root / "topology" / "phenix-injects" / "wazuh" / "cherrymountain_rules.xml"
    # The file has several top-level <group> elements, which is not one XML document.
    tree: ET.Element = ET.fromstring("<rules>" + re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.DOTALL) + "</rules>")  # noqa: S314
    rows: list[list[Any]] = []
    for rule in tree.iter("rule"):
        description: str = re.sub(r"\s+", " ", (rule.findtext("description") or "").strip())
        groups: str = (rule.findtext("group") or "").strip().strip(",")
        rows.append([rule.get("id", ""), rule.get("level", ""), description, ", ".join(g for g in groups.split(",") if g)])
    rows.sort(key=lambda row: int(row[0]))
    return ref.table(["Rule", "Level", "What it fires on", "Groups"], rows)


# --- ATT&CK for ICS -------------------------------------------------------------------------


def attack_pages(root: Path) -> dict[str, list[tuple[str, str]]]:
    """Technique id to the exercise pages that name it, as (file name, title)."""
    found: dict[str, list[tuple[str, str]]] = {}
    for path in sorted((root / "docs" / "exercises").glob("*.md")):
        text: str = path.read_text(encoding="utf-8")
        for technique in front_matter(text).get("attack") or []:
            found.setdefault(str(technique), []).append((path.name, title_of(text)))
    return found


def attack_matrix(root: Path) -> str:
    known: dict[str, dict[str, Any]] = json.loads((root / "tools" / "docs" / "attack-ics.json").read_text(encoding="utf-8"))["techniques"]
    pages: dict[str, list[tuple[str, str]]] = attack_pages(root)
    rows: list[list[Any]] = []
    empty: list[str] = []
    for tactic, name in TACTICS.items():
        techniques: list[str] = sorted(t for t in pages if tactic in (known.get(t) or {}).get("tactics", []))
        if not techniques:
            empty.append(name)
        for index, technique in enumerate(techniques):
            url: str = "https://attack.mitre.org/techniques/" + technique.replace(".", "/") + "/"
            rows.append(
                [
                    f"**{name}**" if index == 0 else "",
                    f"[{technique}]({url}) {known[technique]['name']}",
                    ", ".join(f"[{title}]({file})" for file, title in pages[technique]),
                ]
            )
    total: int = len([t for t in known if "." not in t])
    used: int = len({t.split(".")[0] for t in pages})
    text: str = ref.table(["Tactic", "Technique", "Exercises"], rows)
    text += f"\n**{used} of {total} techniques** (sub-techniques count as their parent), across {len(TACTICS) - len(empty)} of {len(TACTICS)} tactics.\n"
    if empty:
        text += "\nNo exercise covers these tactics yet: " + ", ".join(empty) + ".\n"
    return text


# --- the glossary ---------------------------------------------------------------------------


def glossary_terms(root: Path) -> list[tuple[str, str]]:
    path: Path = root / "tools" / "docs" / "includes" / "glossary.md"
    return re.findall(r"^\*\[([^\]]+)\]:\s*(.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)


def glossary_table(root: Path) -> str:
    terms: list[tuple[str, str]] = sorted(glossary_terms(root), key=lambda term: term[0].lower())
    # A zero-width space keeps the term in the first column from getting its own tooltip.
    return ref.table(["Term", "Meaning"], [[f"**{term[0]}&#8203;{term[1:]}**", meaning] for term, meaning in terms])


# --- the downloads --------------------------------------------------------------------------


def to_csv(header: list[str], rows: list[list[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if v is None else (json.dumps(v) if isinstance(v, (list, dict)) else v) for v in row])
    return out.getvalue()


def records_csv(records: list[dict[str, Any]]) -> str:
    header: list[str] = list(dict.fromkeys(key for record in records for key in record))
    return to_csv(header, [[record.get(key) for key in header] for record in records])


def downloads(root: Path, every: dict[str, dict[str, Any]]) -> dict[str, str]:
    """The data files, by file name."""
    files: dict[str, str] = {}
    for name in ("tags", "alarms", "registers"):
        records: list[dict[str, Any]] = ref.generated(root, "full", f"{name}.json")[name]
        files[f"{name}.json"] = json.dumps(records, indent=1) + "\n"
        files[f"{name}.csv"] = records_csv(records)
    nodes: list[dict[str, Any]] = []
    for hostname, variants in variants_of(root, every).items():
        # A row for each form of the node: the image, the networks, or the size can differ.
        forms: list[tuple[dict[str, Any], list[str]]] = []
        for variant, node in variants.items():
            hardware: dict[str, Any] = node.get("hardware") or {}
            form: dict[str, Any] = {
                "zone": zone_of(node),
                "type": node.get("type", ""),
                "image": ref.image_of(node),
                "vcpus": hardware.get("vcpus", ""),
                "memory_mb": hardware.get("memory", ""),
                "interfaces": " ".join(
                    f"{nic.get('vlan', '')}={nic.get('address', nic.get('proto', ''))}" + (f"/{nic['mask']}" if nic.get("address") else "")
                    for nic in ref.interfaces(node)
                ),
                "description": node["general"].get("description", ""),
            }
            same: list[str] | None = next((names for other, names in forms if other == form), None)
            if same is None:
                forms.append((form, [variant]))
            else:
                same.append(variant)
        nodes += [{"hostname": hostname, "variants": " ".join(names), **form} for form, names in forms]
    files["nodes.json"] = json.dumps(nodes, indent=1) + "\n"
    files["nodes.csv"] = records_csv(nodes)
    return files


# --- the READMEs of the components ----------------------------------------------------------

#: The repository on GitHub, for a link to a file that is not a page of the site.
BLOB: str = "https://github.com/GhostofGoes/brew/blob/main/"

#: Sections of a component's README that a reference page shows. The README stays the one
#: source: ``snippet: (README, first heading, heading to stop before, page, heading shift)``.
#: ``None`` as the first heading starts after the title, and as the last one goes to the end.
README_SECTIONS: dict[str, tuple[str, str | None, str | None, str, int]] = {
    "readme-images.md": ("images/README.md", "The brand", None, "reference/images.md", 0),
    "readme-app.md": ("apps/cherrymountain_apps/cherrymountain/README.md", "Where it goes in the scenario", None, "reference/app.md", 0),
    "readme-plantevent.md": ("apps/cherrymountain_apps/plantevent/README.md", "What you get", None, "reference/scorch-components.md", 1),
    "readme-fuxa.md": ("topology/fuxa/README.md", "The full and lite projects", "Checked against FUXA source", "reference/fuxa-projects.md", 0),
}


def slug(title: str) -> str:
    """The anchor that the site gives a heading."""
    title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
    title = re.sub(r"[`*_]", "", title)
    return re.sub(r"[-\s]+", "-", re.sub(r"[^\w\s-]", "", title).strip().lower())


def readme_section(root: Path, source: str, first: str | None, last: str | None, page: str, shift: int) -> str:
    """A part of a README as the text of a page, with its links made to work from the page.

    A link to a file under ``docs/`` becomes a link between pages. A link to another file of
    the repository goes to GitHub. A link to a heading outside the part goes to the README
    on GitHub.
    """
    import posixpath

    lines: list[str] = (root / source).read_text(encoding="utf-8").split("\n")
    kept: list[str] = []
    fence: bool = False
    state: str = "before" if first else "title"
    for line in lines:
        if line.lstrip().startswith("```"):
            fence = not fence
        heading = None if fence else re.match(r"(#{1,6}) (.+)", line)
        if heading and state == "title" and heading.group(1) == "#":
            state = "in"
            continue
        if heading and state == "before" and heading.group(2).strip() == first:
            state = "in"
        elif heading and state == "in" and last and heading.group(2).strip() == last:
            break
        if state == "in":
            kept.append(line)
    if not kept:
        raise ValueError(f"{source}: no section {first!r}")
    anchors: set[str] = set()
    fence = False
    for line in kept:
        if line.lstrip().startswith("```"):
            fence = not fence
        heading = None if fence else re.match(r"#{1,6} (.+)", line)
        if heading:
            anchors.add(slug(heading.group(1)))
    folder: str = posixpath.dirname(source)
    page_folder: str = posixpath.dirname("docs/" + page)

    def link(match: re.Match[str]) -> str:
        target: str = match.group(1)
        if re.match(r"[a-z][a-z0-9+.-]*:", target):
            return match.group(0)
        path, _, anchor = target.partition("#")
        if not path:
            return match.group(0) if anchor in anchors else f"]({BLOB}{source}#{anchor})"
        found: str = posixpath.normpath(posixpath.join(folder, path))
        tail: str = f"#{anchor}" if anchor else ""
        if found.startswith("docs/"):
            return f"]({posixpath.relpath(found, page_folder)}{tail})"
        return f"]({BLOB}{found}{tail})"

    out: list[str] = []
    fence = False
    for line in kept:
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence:
            line = re.sub(r"\]\(([^)\s]+)\)", link, line)
            heading = re.match(r"(#{1,6}) ", line)
            if heading and shift:
                line = "#" * min(6, len(heading.group(1)) + shift) + line[len(heading.group(1)) :]
        out.append(line)
    return "\n".join(out).strip() + "\n"


# --- everything -----------------------------------------------------------------------------


def write_all(directory: Path, files: dict[str, str], keep: frozenset[str] = frozenset()) -> None:
    """Write the files, and remove what this module wrote before and no longer writes."""
    directory.mkdir(parents=True, exist_ok=True)
    for stale in directory.iterdir():
        if stale.is_file() and stale.name not in files and stale.name not in keep:
            stale.unlink()
    for name, text in files.items():
        target: Path = directory / name
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")


def snippets(root: Path, directory_urls: bool) -> dict[str, str]:
    """The generated snippets that pages include, by file name."""
    every: dict[str, dict[str, Any]] = ref.topologies(root)
    files: dict[str, str] = {
        "detections-suricata.md": suricata_table(root),
        "detections-zeek.md": zeek_table(root),
        "detections-wazuh.md": wazuh_table(root),
        "attack-matrix.md": attack_matrix(root),
        "glossary-table.md": glossary_table(root),
    }
    for name, (source, first, last, page, shift) in README_SECTIONS.items():
        files[name] = readme_section(root, source, first, last, page, shift)
    for variant in ref.VARIANTS:
        files[f"node-index-{variant}.md"] = nodes_index_table(root, variant, every)
        files[f"network-backbone-{variant}.md"] = backbone_diagram(root, variant, every, directory_urls)
        files[f"network-vlans-{variant}.md"] = vlan_diagrams(root, variant, every, directory_urls)
    for part in ref.FLEET:
        if part.startswith("site-"):
            code: str = part.removeprefix("site-")
            files[f"node-index-{part}.md"] = site_nodes_table(root, code, every)
            files[f"network-{part}.md"] = site_diagram(root, code, every)
    return files


def generate(root: Path, out: Path, *, directory_urls: bool = True) -> None:
    """Write the snippets to ``out``, and the node pages and the data files into ``docs/``."""
    every: dict[str, dict[str, Any]] = ref.topologies(root)
    write_all(out, snippets(root, directory_urls))
    write_all(root / "docs" / "reference" / "nodes", node_pages(root, every), keep=frozenset({"index.md"}))
    write_all(root / "docs" / "reference" / "data", downloads(root, every))


if __name__ == "__main__":
    here: Path = Path(__file__).resolve().parents[2]
    generate(here, here / ".cache" / "docs" / "pages")

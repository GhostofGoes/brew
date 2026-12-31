#!/usr/bin/env python3
"""Write the reference tables of the documentation from the files the range runs on.

A table that a person copies from the topology goes stale the day a node moves. These
tables are written again for every build of the site, from:

- the workflows (``topology/phenix*.yml``) and the topologies (``topology/phenix-configs/``),
  those of the multi-site fleet included,
- the output of plantgen (``topology/plant/generated/<variant>/``),
- the image configs (``images/cm-*.yml``).

Each table is a Markdown file in the output directory (``.cache/docs/generated/``, which
is not committed). A page of ``docs/reference/`` includes it with a snippet line::

    --8<-- "nodes-full.md"

Usage::

    python tools/docs/gen_reference.py [OUTDIR]
"""

from __future__ import annotations

import ipaddress
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

#: The variants, with the workflow file of each.
VARIANTS: dict[str, str] = {"full": "phenix.yml", "lite": "phenix-lite.yml", "ci": "phenix-ci.yml", "ferrofire": "phenix-ferrofire.yml"}

#: The parts of the multi-site fleet that phenix can apply: each site alone, and the WAN
#: with no plant. They have tables of their own (docs/multisite/), and no node pages: a
#: site has the nodes of the variants, with its code before each name.
FLEET: dict[str, str] = {
    "site-fr": "phenix-site-fr.yml",
    "site-ep": "phenix-site-ep.yml",
    "site-cs": "phenix-site-cs.yml",
    "site-fc": "phenix-site-fc.yml",
    "wan": "phenix-wan.yml",
}

#: The plant areas of a tag name's first part, in the order of the process.
AREAS: dict[str, str] = {
    "BH": "Brewhouse",
    "CEL": "Cellar",
    "PKG": "Packaging",
    "UTL": "Utilities",
    "PWR": "Electrical",
    "FAC": "Facilities",
}


def cell(value: Any) -> str:
    """One value as the text of a table cell."""
    if value is None or value == "":
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def table(header: list[str], rows: list[list[Any]]) -> str:
    """A Markdown table."""
    lines: list[str] = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def code(value: Any) -> str:
    return f"`{value}`" if value not in (None, "") else ""


# --- the topology ---------------------------------------------------------------------------


def load_yaml(path: Path) -> dict[str, Any]:
    data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a mapping")
    return data


def topologies(root: Path) -> dict[str, dict[str, Any]]:
    """Every topology config, by its name."""
    found: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "topology" / "phenix-configs").glob("topology-*.yml")):
        data: dict[str, Any] = load_yaml(path)
        found[data["metadata"]["name"]] = data
    return found


def nodes_of(name: str, every: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The nodes of a topology: those of the topologies it includes, in order, then its own."""
    spec: dict[str, Any] = every[name]["spec"]
    nodes: list[dict[str, Any]] = []
    for included in spec.get("includeTopologies") or []:
        nodes += nodes_of(included, every)
    return nodes + list(spec.get("nodes") or [])


def workflow(root: Path, variant: str) -> dict[str, Any]:
    return load_yaml(root / "topology" / (VARIANTS | FLEET)[variant])["spec"]


def interfaces(node: dict[str, Any]) -> list[dict[str, Any]]:
    return list((node.get("network") or {}).get("interfaces") or [])


def addresses(node: dict[str, Any]) -> str:
    """The interfaces of a node as ``VLAN address`` pairs."""
    parts: list[str] = []
    for nic in interfaces(node):
        vlan: str = nic.get("vlan", "")
        if nic.get("address"):
            parts.append(f"{vlan} `{nic['address']}/{nic.get('mask', '')}`")
        else:
            parts.append(f"{vlan} ({nic.get('proto', 'no address')})")
    return "<br>".join(parts)


def image_of(node: dict[str, Any]) -> str:
    drives: list[dict[str, Any]] = (node.get("hardware") or {}).get("drives") or []
    return drives[0].get("image", "") if drives else ""


def nodes_table(nodes: list[dict[str, Any]]) -> str:
    """One row for each node. The nodes of the WAN have no zone, so their table has no column for it."""
    zoned: bool = any((node.get("labels") or {}).get("zone") for node in nodes)
    rows: list[list[Any]] = []
    for node in nodes:
        hardware: dict[str, Any] = node.get("hardware") or {}
        rows.append(
            [
                code(node["general"]["hostname"]),
                *([(node.get("labels") or {}).get("zone", "")] if zoned else []),
                code(image_of(node)),
                hardware.get("vcpus", ""),
                f"{int(hardware.get('memory', 0)) / 1024:g} GB",
                addresses(node),
                node["general"].get("description", ""),
            ]
        )
    return table(["Node", *(["Zone"] if zoned else []), "Image", "vCPUs", "Memory", "Interfaces", "What it is"], rows)


def variants_table(root: Path, every: dict[str, dict[str, Any]]) -> str:
    rows: list[list[Any]] = []
    for variant, file in VARIANTS.items():
        spec: dict[str, Any] = workflow(root, variant)
        nodes: list[dict[str, Any]] = nodes_of(spec["topology"], every)
        vcpus: int = sum(int((n.get("hardware") or {}).get("vcpus", 0)) for n in nodes)
        memory: float = sum(int((n.get("hardware") or {}).get("memory", 0)) for n in nodes) / 1024
        rows.append(
            [code(variant), code(f"topology/{file}"), len(nodes), vcpus, f"{memory:g} GB", code(spec.get("defaultBridge", "phenix"))]
        )
    return table(["Variant", "Workflow", "VMs", "vCPUs", "Memory", "Bridge"], rows)


def fleet_table(root: Path, every: dict[str, dict[str, Any]]) -> str:
    """One row for each part of the fleet, with the name of its place."""
    sites: list[dict[str, Any]] = load_yaml(root / "topology" / "plant" / "sites.yaml")["sites"]
    names: dict[str, str] = {f"site-{site['code']}": site["title"].split(":")[0] for site in sites}
    rows: list[list[Any]] = []
    for part, numbers in counts(root, every, FLEET).items():
        spec: dict[str, Any] = workflow(root, part)
        rows.append(
            [
                f"{code(part)}, {names.get(part, 'the mock internet, the VPN, and the edges')}",
                code(f"topology/{FLEET[part]}"),
                f"{numbers['vms']} VMs, {numbers['vcpus']} vCPUs, {numbers['memory_gb']} GB",
                code(spec["defaultBridge"]),
            ]
        )
    return table(["Part", "Workflow", "Size", "Bridge"], rows)


def networks_table(root: Path, variant: str, every: dict[str, dict[str, Any]]) -> str:
    spec: dict[str, Any] = workflow(root, variant)
    nodes: list[dict[str, Any]] = nodes_of(spec["topology"], every)
    rows: list[list[Any]] = []
    for vlan, number in spec["vlans"].items():
        subnets: set[str] = set()
        members: list[str] = []
        for node in nodes:
            for nic in interfaces(node):
                if nic.get("vlan") != vlan:
                    continue
                members.append(node["general"]["hostname"])
                if nic.get("address") and nic.get("mask"):
                    subnets.add(str(ipaddress.ip_interface(f"{nic['address']}/{nic['mask']}").network))
        rows.append([code(vlan), number, ", ".join(code(s) for s in sorted(subnets)), ", ".join(dict.fromkeys(members))])
    return table(["VLAN", "ID", "Subnet", "Nodes"], rows)


# --- the images -----------------------------------------------------------------------------


def images_table(root: Path, every: dict[str, dict[str, Any]]) -> str:
    """One row for each image config, with the nodes of the full variant that boot it."""
    users: dict[str, list[str]] = {}
    for node in nodes_of(workflow(root, "full")["topology"], every):
        users.setdefault(image_of(node), []).append(node["general"]["hostname"])
    # Where the other images are: in a smaller variant, or in the fleet.
    others: dict[str, dict[str, list[str]]] = {}
    for part in VARIANTS | FLEET:
        place: str = "the fleet" if part in FLEET else code(part)
        for node in nodes_of(workflow(root, part)["topology"], every):
            others.setdefault(image_of(node), {}).setdefault(place, []).append(node["general"]["hostname"])
    for image in others.keys() - users.keys():
        where: str = "; ".join(f"in {place}: {', '.join(names)}" for place, names in others[image].items())
        users[image] = [f"none ({where})"]
    rows: list[list[Any]] = []
    for path in sorted((root / "images").glob("cm-*.yml")):
        text: str = path.read_text(encoding="utf-8")
        spec: dict[str, Any] = yaml.safe_load(text)["spec"]
        name: str = path.stem
        purpose = re.match(rf"# {re.escape(name)}: (.+?)(?:\n# [A-Z]|\n#\n|\n\n)", text, re.DOTALL)
        what: str = re.sub(r"\s*\n#\s*", " ", purpose.group(1)).strip().replace("<", "&lt;") if purpose else ""
        rows.append(
            [
                code(f"{name}.qc2"),
                f"{spec.get('release', '')} ({spec.get('variant', '')})",
                spec.get("size", ""),
                ", ".join(users.get(f"{name}.qc2", [])),
                what,
            ]
        )
    return table(["Image", "Built from", "Disk", "Nodes in `full`", "What it is for"], rows)


# --- the plant model ------------------------------------------------------------------------


def generated(root: Path, variant: str, name: str) -> dict[str, Any]:
    return json.loads((root / "topology" / "plant" / "generated" / variant / name).read_text(encoding="utf-8"))


def by_area(items: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    """Group tags or alarms by plant area, in process order. Unknown areas go last, by name."""
    groups: dict[str, list[dict[str, Any]]] = {area: [] for area in AREAS}
    for item in items:
        groups.setdefault(item[key].split(".")[0], []).append(item)
    return {area: found for area, found in groups.items() if found}


def tags_page(root: Path, variant: str) -> str:
    tags: list[dict[str, Any]] = generated(root, variant, "tags.json")["tags"]
    parts: list[str] = []
    for area, found in by_area(tags, "name").items():
        rows: list[list[Any]] = [
            [
                code(t["name"]),
                t.get("desc", ""),
                t.get("type", ""),
                t.get("units", ""),
                " to ".join(cell(v) for v in t["range"]) if t.get("range") else "",
                t.get("source", ""),
                t.get("plc", ""),
            ]
            for t in found
        ]
        parts.append(f"### {AREAS.get(area, area)} ({len(found)} tags)\n\n")
        parts.append(table(["Tag", "What it is", "Type", "Units", "Range", "Source", "PLC"], rows) + "\n")
    return "".join(parts)


def alarms_page(root: Path, variant: str) -> str:
    alarms: list[dict[str, Any]] = generated(root, variant, "alarms.json")["alarms"]
    parts: list[str] = []
    for area, found in by_area(alarms, "name").items():
        rows: list[list[Any]] = [
            [
                code(a["name"]),
                a.get("text", ""),
                a.get("kind", ""),
                f"{cell(a.get('limit'))} {a.get('units') or ''}".strip(),
                a.get("priority", ""),
                a.get("cause", ""),
                a.get("action", ""),
            ]
            for a in found
        ]
        parts.append(f"### {AREAS.get(area, area)} ({len(found)} alarms)\n\n")
        parts.append(table(["Alarm", "Text", "Kind", "Limit", "Priority", "Likely cause", "What the operator does"], rows) + "\n")
    return "".join(parts)


def registers_page(root: Path, variant: str) -> str:
    registers: list[dict[str, Any]] = generated(root, variant, "registers.json")["registers"]
    plcs: dict[str, list[dict[str, Any]]] = {}
    for register in registers:
        plcs.setdefault(register.get("plc") or "no PLC", []).append(register)
    parts: list[str] = []
    for plc, found in plcs.items():
        rows: list[list[Any]] = [
            [
                code(r["tag"]),
                r.get("type", ""),
                r.get("units", ""),
                r.get("scaling", ""),
                r.get("slave_space", ""),
                r.get("slave_pdu_address", ""),
                code(r.get("plc_iec", "")),
                r.get("rio", ""),
                r.get("otsim_register", ""),
                r.get("scada_access", ""),
            ]
            for r in found
        ]
        parts.append(f"### {plc} ({len(found)} registers)\n\n")
        parts.append(
            table(
                ["Tag", "Type", "Units", "Scaling", "Modbus table", "Address", "IEC address", "Field device", "Device register", "SCADA"],
                rows,
            )
            + "\n"
        )
    return "".join(parts)


def counts(root: Path, every: dict[str, dict[str, Any]], variants: dict[str, str] = VARIANTS) -> dict[str, Any]:
    """The numbers that prose quotes. The tests compare the pages with these."""
    out: dict[str, Any] = {}
    for variant in variants:
        nodes: list[dict[str, Any]] = nodes_of(workflow(root, variant)["topology"], every)
        # What plantgen writes for a site is in fleet/<code>/. The WAN has no plant.
        directory: Path = root / "topology" / "plant" / "generated" / variant.replace("site-", "fleet/")
        out[variant] = {
            "vms": len(nodes),
            "vcpus": sum(int((n.get("hardware") or {}).get("vcpus", 0)) for n in nodes),
            "memory_gb": round(sum(int((n.get("hardware") or {}).get("memory", 0)) for n in nodes) / 1024),
            "tags": len(json.loads((directory / "tags.json").read_text())["tags"]) if (directory / "tags.json").is_file() else 0,
            "alarms": len(json.loads((directory / "alarms.json").read_text())["alarms"])
            if (directory / "alarms.json").is_file()
            else 0,
            "hosts": sorted(n["general"]["hostname"] for n in nodes),
        }
    return out


# --- everything -----------------------------------------------------------------------------


def render(root: Path) -> dict[str, str]:
    """Every generated file, by its name."""
    every: dict[str, dict[str, Any]] = topologies(root)
    files: dict[str, str] = {
        "variants.md": variants_table(root, every),
        "fleet.md": fleet_table(root, every),
        "images.md": images_table(root, every),
        "counts.json": json.dumps(counts(root, every), indent=2) + "\n",
    }
    for variant in VARIANTS | FLEET:
        files[f"nodes-{variant}.md"] = nodes_table(nodes_of(workflow(root, variant)["topology"], every))
        files[f"networks-{variant}.md"] = networks_table(root, variant, every)
    files["tags-full.md"] = tags_page(root, "full")
    files["alarms-full.md"] = alarms_page(root, "full")
    files["registers-full.md"] = registers_page(root, "full")
    return files


def generate(root: Path, out: Path) -> None:
    """Write every generated file to ``out``, and remove a file that is no longer generated."""
    files: dict[str, str] = render(root)
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.iterdir():
        if stale.name not in files:
            stale.unlink()
    for name, text in files.items():
        target: Path = out / name
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    here: Path = Path(__file__).resolve().parents[2]
    generate(here, Path(sys.argv[1]) if len(sys.argv) > 1 else here / ".cache" / "docs" / "generated")

#!/usr/bin/env python3
"""Check what the pages say against the repository.

A page that names a host the topology does not have is wrong, and no link check finds
it. This module has the two checks that do. ``check_pages.py`` runs both.

The **fact check** reads every page outside ``archive/`` and ``development/unmerged/``
but the plan of the fleet (``NO_FACT_CHECK``), code blocks included. A value of one of these kinds must exist in the repository:

- ``host``: a word in code font that starts like a host name (``plc-``, ``rio-``, ``fw-``,
  ...) is the host name of a node in a topology config. Prose is not read for hosts,
  because "utility-facing" is English.
- ``address``: an IPv4 address is in a file of the range (the topology, the plant model,
  the image configs, the code), or it is the network or the broadcast address of a subnet
  that a node is on.
- ``vlan``: a ``FIELD-...`` name is a VLAN of a variant, and so is the number after "VLAN".
- ``image``: a ``.qc2`` file is the image of a node or has a config in ``images/``, and a
  ``cm-...`` name is in a file of the range.
- ``tag``: a dotted plant name (``BH.HLT.TT01.PV``) is a tag or an alarm of a variant, or
  the start of one.
- ``technique``: an ATT&CK for ICS id is in ``attack-ics.json``, which has no revoked id.

The **name check** reads the prose of every page outside ``archive/``, and the README and
the changelog of the repository. A product has one spelling: ``CherryMountain``, ``phenix``,
``minimega``, ``FUXA``, ``OpenPLC``, ``ot-sim``.

Sometimes a page must name something the repository does not have: an example address, a
host of a feature that is not merged. ``exceptions.toml`` lists those values, each with a
reason. An exception that no page uses fails the check too, so the list stays true.

Usage::

    python tools/docs/check_facts.py
"""

from __future__ import annotations

import fnmatch
import ipaddress
import json
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_reference as ref  # noqa: E402

#: The fact check skips these: an archived page keeps its words although the range moved
#: on, a page of an unmerged feature names what only its branch has, and the plan of the
#: fleet and the research for it name hosts and services that are not built.
NO_FACT_CHECK: tuple[str, ...] = ("archive/", "development/unmerged/", "multisite/PLANS.md", "multisite/REGIONS.md")
NO_NAME_CHECK: tuple[str, ...] = ("archive/",)

#: Besides the pages, the name check reads these files of the repository.
OTHER_PROSE: tuple[str, ...] = ("README.md", "CHANGELOG.md")

#: The folders and files that the range is made of. An address or a ``cm-`` name that is
#: in none of them is not a fact about the range.
RANGE_PATHS: tuple[str, ...] = (
    "topology",
    "images",
    "apps",
    "sim",
    "viz",
    "plc",
    "tools",
    "tests",
    "brand",
    ".github",
    "prek.toml",
    "Makefile",
    "sync.py",
)
#: Not a source of facts: prose, the docs tooling's own lists, and files that are no text.
NOT_SOURCES: tuple[str, ...] = (".md", ".png", ".jpg", ".ico", ".zip", ".qc2", ".woff2", ".pyc")
NOT_SOURCE_DIRS: frozenset[str] = frozenset({"__pycache__", "node_modules", ".git", ".venv", "docs"})

ADDRESS: re.Pattern[str] = re.compile(r"(?<![\w.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?:/(\d{1,2}))?(?![\w]|\.\d)")
HOSTLIKE: re.Pattern[str] = re.compile(r"(?<![\w./$-])([a-z][a-z0-9]*(?:-[a-z0-9]+)+)(?![\w-]|\.[a-z])")
FIELD_VLAN: re.Pattern[str] = re.compile(r"(?<![\w-])(FIELD-[A-Z0-9]+)(?![\w-])")
VLAN_ID: re.Pattern[str] = re.compile(r"\bVLAN(?: ID)? (\d{2,4})\b")
QC2: re.Pattern[str] = re.compile(r"(?<![\w.$-])([a-z0-9][a-z0-9-]*\.qc2)\b")
CM_NAME: re.Pattern[str] = re.compile(r"(?<![\w-])(cm-[a-z0-9]+(?:-[a-z0-9]+)*)(?![\w]|-[a-z0-9])")
TAG: re.Pattern[str] = re.compile(r"(?<![\w.])([A-Z][A-Z0-9]{1,4}(?:\.[A-Z][A-Z0-9_]*){2,4})(?![\w]|\.[A-Z])")
TECHNIQUE: re.Pattern[str] = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")

#: A wrong spelling, the right one, and the phrases in which the wrong one is right.
NAMES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (r"\bCherry Mountain\b", "CherryMountain", ()),
    (r"\bCherrymountain\b", "CherryMountain", ()),
    (r"\bPhenix\b", "phenix", ("Fire of the Phenix", "Phenix Fire")),
    (r"\bMinimega\b", "minimega", ()),
    (r"\bFuxa\b", "FUXA", ()),
    (r"\bOpen[Pp]lc\b|\bOpenPLc\b|\bOpen PLC\b", "OpenPLC", ()),
    (r"\bOT-?[Ss]im\b|\bO[Tt]sim\b|\bOt-sim\b", "ot-sim", ()),
    (r"\bHelics\b", "HELICS", ()),
    (r"\bOpenDss\b|\bOpendss\b", "OpenDSS", ()),
    (r"\bVyos\b|\bVYOS\b", "VyOS", ()),
    (r"\bMalcom\b", "Malcolm", ()),
    (r"\bWireguard\b", "WireGuard", ()),
    (r"\bGithub\b", "GitHub", ()),
    (r"\bBacnet\b|\bBACNet\b|\bBacNet\b", "BACnet", ()),
    (r"\bModBus\b|\bMODBUS\b", "Modbus", ()),
    (r"\bOPC-UA\b|\bOPCUA\b", "OPC UA", ()),
    (r"\bDnp3\b|\bDNP-3\b|\bDNP 3\b", "DNP3", ()),
    (r"\bInfluxdb\b|\bInfluxDb\b", "InfluxDB", ()),
    (r"\bScorch\b", "SCORCH", ()),
    (r"\bKali purple\b", "Kali Purple", ()),
)

FRONT_MATTER: re.Pattern[str] = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
FENCE: re.Pattern[str] = re.compile(r"^\s*(`{3,}|~{3,})")
URL: re.Pattern[str] = re.compile(r"https?://[^\s)>\"']+")
LINK_TARGET: re.Pattern[str] = re.compile(r"\]\([^)\s]*\)")
INLINE_CODE: re.Pattern[str] = re.compile(r"`[^`\n]*`")


@dataclass(frozen=True)
class Model:
    """What the repository has, for the fact check."""

    hosts: frozenset[str]
    host_prefixes: frozenset[str]
    addresses: frozenset[str]
    networks: tuple[ipaddress.IPv4Network, ...]
    vlans: frozenset[str]
    vlan_ids: frozenset[int]
    images: frozenset[str]
    cm_names: frozenset[str]
    tags: frozenset[str]
    techniques: frozenset[str]


@dataclass
class Exception_:
    """One entry of ``exceptions.toml``."""

    value: str
    reason: str
    page: str = "*"
    used: bool = field(default=False, compare=False)

    def covers(self, page: str, value: str) -> bool:
        if value == self.value and fnmatch.fnmatch(page, self.page):
            self.used = True
            return True
        return False


# --- what the repository has ----------------------------------------------------------------


def source_texts(root: Path) -> list[str]:
    """The text of every file that the range is made of."""
    texts: list[str] = []
    for name in RANGE_PATHS:
        start: Path = root / name
        paths: list[Path] = [start] if start.is_file() else sorted(start.rglob("*")) if start.is_dir() else []
        for path in paths:
            if not path.is_file() or path.suffix in NOT_SOURCES or NOT_SOURCE_DIRS & set(path.relative_to(root).parts):
                continue
            try:
                texts.append(path.read_text(encoding="utf-8"))
            except UnicodeDecodeError:
                continue
    return texts


def tag_names(root: Path) -> set[str]:
    """Every tag and alarm of every variant, and every start of one that ends before a dot."""
    names: set[str] = set()
    for variant in ref.VARIANTS:
        for kind in ("tags", "alarms"):
            for item in ref.generated(root, variant, f"{kind}.json")[kind]:
                parts: list[str] = item["name"].split(".")
                names.update(".".join(parts[:count]) for count in range(1, len(parts) + 1))
    return names


def model(root: Path) -> Model:
    every: dict[str, dict[str, Any]] = ref.topologies(root)
    hosts: set[str] = set()
    addresses: set[str] = set()
    networks: set[ipaddress.IPv4Network] = set()
    vlans: set[str] = set()
    vlan_ids: set[int] = set()
    images: set[str] = set()
    for topology in every.values():
        for node in topology["spec"].get("nodes") or []:
            hosts.add(node["general"]["hostname"])
            images.add(ref.image_of(node))
            for nic in ref.interfaces(node):
                vlans.add(nic.get("vlan", ""))
                if nic.get("address") and nic.get("mask"):
                    networks.add(ipaddress.IPv4Interface(f"{nic['address']}/{nic['mask']}").network)
    for variant in ref.VARIANTS | ref.FLEET:
        for vlan, number in ref.workflow(root, variant)["vlans"].items():
            vlans.add(vlan)
            vlan_ids.add(int(number))
    for path in (root / "images").glob("*.yml"):
        images.update({path.stem, f"{path.stem}.qc2"})
    cm_names: set[str] = set()
    for text in source_texts(root):
        addresses.update(match.group(1) for match in ADDRESS.finditer(text))
        cm_names.update(CM_NAME.findall(text))
    attack: dict[str, Any] = json.loads((root / "tools" / "docs" / "attack-ics.json").read_text(encoding="utf-8"))
    return Model(
        hosts=frozenset(hosts),
        host_prefixes=frozenset(host.split("-")[0] for host in hosts if "-" in host),
        addresses=frozenset(addresses),
        networks=tuple(sorted(networks)),
        vlans=frozenset(vlans - {""}),
        vlan_ids=frozenset(vlan_ids),
        images=frozenset(images - {""}),
        cm_names=frozenset(cm_names),
        tags=frozenset(tag_names(root)),
        techniques=frozenset(attack["techniques"]),
    )


# --- the fact check -------------------------------------------------------------------------


def address_known(address: str, prefix: str | None, known: Model) -> bool:
    """True for an address of the range, a subnet of it, or a net that holds one of its subnets."""
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return True  # 1.2.3.999 is a version or a section number, not an address
    if ip.is_loopback or ip.is_unspecified or int(ip) >> 24 == 255 or address in known.addresses:
        return True
    if any(ip in (network.network_address, network.broadcast_address) for network in known.networks):
        return True
    if prefix is not None:
        try:
            named = ipaddress.IPv4Network(f"{address}/{prefix}")
        except ValueError:
            return False
        return any(network.subnet_of(named) for network in known.networks)
    return False


def code_of(lines: list[str]) -> list[str]:
    """For each line, its text in code font: all of a line in a code block, else its code spans."""
    code: list[str] = []
    fence: str = ""
    for line in lines:
        marker = FENCE.match(line)
        if marker and not fence:
            fence = marker.group(1)[0] * 3
            code.append("")
        elif marker and line.strip().startswith(fence):
            fence = ""
            code.append("")
        else:
            code.append(line if fence else " ".join(INLINE_CODE.findall(line)))
    return code


def facts(text: str, known: Model) -> list[tuple[int, str, str, str]]:
    """Every value on a page that the repository does not have: line, kind, value, hint."""
    found: list[tuple[int, str, str, str]] = []
    lines: list[str] = text.split("\n")
    for number, (line, code) in enumerate(zip(lines, code_of(lines), strict=True), start=1):
        plain: str = URL.sub(" ", LINK_TARGET.sub("] ", line))
        for match in ADDRESS.finditer(plain):
            if not address_known(match.group(1), match.group(2), known):
                found.append((number, "address", match.group(0), "no file of the range has it"))
        for word in HOSTLIKE.findall(URL.sub(" ", code)):
            if word.split("-")[0] in known.host_prefixes and word not in known.hosts:
                near: list[str] = sorted(host for host in known.hosts if host.split("-")[0] == word.split("-")[0])
                found.append((number, "host", word, f"no node has this name. Nodes that start the same: {', '.join(near)}"))
        for word in FIELD_VLAN.findall(plain):
            if word not in known.vlans:
                found.append((number, "vlan", word, f"the VLANs are {', '.join(sorted(known.vlans))}"))
        for word in VLAN_ID.findall(plain):
            if int(word) not in known.vlan_ids:
                found.append((number, "vlan", word, f"the VLAN IDs are {min(known.vlan_ids)} to {max(known.vlan_ids)}"))
        for word in QC2.findall(plain):
            if word not in known.images:
                found.append((number, "image", word, "no node boots it and images/ has no config for it"))
        for word in CM_NAME.findall(plain):
            if word not in known.cm_names and word not in known.images:
                found.append((number, "image", word, "no file of the range has this name"))
        for word in TAG.findall(plain):
            if word not in known.tags:
                found.append((number, "tag", word, "no variant has a tag or an alarm with this name"))
        for word in TECHNIQUE.findall(plain):
            if word not in known.techniques:
                found.append((number, "technique", word, "not in tools/docs/attack-ics.json (a revoked id is not in it)"))
    return found


# --- the name check -------------------------------------------------------------------------


def prose(text: str) -> list[tuple[int, str]]:
    """The lines of a page that are prose: no front matter, no code, no link targets."""
    lines: list[tuple[int, str]] = []
    start: int = 0
    match = FRONT_MATTER.match(text)
    if match:
        start = match.group(0).count("\n")
    fence: str = ""
    for number, line in enumerate(text.split("\n")[start:], start=start + 1):
        marker = FENCE.match(line)
        if marker:
            if not fence:
                fence = marker.group(1)[0] * 3
            elif line.strip().startswith(fence):
                fence = ""
            continue
        if not fence:
            lines.append((number, URL.sub(" ", LINK_TARGET.sub("] ", INLINE_CODE.sub(" ", line)))))
    return lines


def names(text: str) -> list[tuple[int, str, str, str]]:
    """Every product name on a page with a wrong spelling: line, kind, value, hint."""
    found: list[tuple[int, str, str, str]] = []
    lines: list[tuple[int, str]] = prose(text)
    if not lines:
        return found
    # A phrase can go over the end of a line, so the phrases are blanked in the whole text.
    whole: str = "\n".join(line for _, line in lines)
    for _, _, unless in NAMES:
        for phrase in unless:
            spaced: str = r"\s+".join(re.escape(word) for word in phrase.split())
            whole = re.sub(spaced, lambda match: re.sub(r"\S", " ", match.group(0)), whole)
    for (number, _), line in zip(lines, whole.split("\n"), strict=True):
        for pattern, right, _ in NAMES:
            for match in re.finditer(pattern, line):
                found.append((number, "name", match.group(0), f"write {right}"))
    return found


# --- the check ------------------------------------------------------------------------------


def exceptions(root: Path) -> list[Exception_]:
    path: Path = root / "tools" / "docs" / "exceptions.toml"
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = tomllib.loads(path.read_text(encoding="utf-8")).get("exception", [])
    return [Exception_(value=str(e["value"]), reason=str(e.get("reason", "")), page=str(e.get("page", "*"))) for e in entries]


def judge(pages: dict[str, str], known: Model, allowed: list[Exception_]) -> list[str]:
    """The problems of some pages, by name. The names say which checks read a page."""
    problems: list[str] = [
        f"tools/docs/exceptions.toml: the exception for {entry.value!r} has no reason" for entry in allowed if not entry.reason.strip()
    ]
    for name, text in pages.items():
        if "\ngenerated: true\n" in (FRONT_MATTER.match(text) or [""])[0]:
            continue
        found: list[tuple[int, str, str, str]] = []
        if name not in OTHER_PROSE and not name.startswith(NO_FACT_CHECK):
            found += facts(text, known)
        if not name.startswith(NO_NAME_CHECK):
            found += names(text)
        for number, kind, value, hint in sorted(set(found)):
            if not any(entry.covers(name, value) for entry in allowed):
                problems.append(f"{name}:{number}: {kind} {value!r}: {hint}")
    for entry in allowed:
        if not entry.used:
            problems.append(f"tools/docs/exceptions.toml: no page uses the exception for {entry.value!r} (page {entry.page!r})")
    return problems


def check(root: Path) -> list[str]:
    """Every problem that the fact check and the name check find in the repository."""
    docs: Path = root / "docs"
    pages: dict[str, str] = {page.relative_to(docs).as_posix(): page.read_text(encoding="utf-8") for page in sorted(docs.rglob("*.md"))}
    pages |= {name: (root / name).read_text(encoding="utf-8") for name in OTHER_PROSE if (root / name).is_file()}
    return judge(pages, model(root), exceptions(root))


if __name__ == "__main__":
    result: list[str] = check(Path(__file__).resolve().parents[2])
    print("\n".join(result) if result else "The facts and the names pass.")
    raise SystemExit(1 if result else 0)

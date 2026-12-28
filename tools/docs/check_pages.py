#!/usr/bin/env python3
"""Check the pages of the documentation site before a build.

Zensical's strict mode finds a broken link. It does not find a page that has no
description, a tag that nobody else uses, or a page that the navigation forgot.
This script does. ``build.py`` runs it before every build, and a problem stops the build.

The rules (``docs/development/docs.md`` explains each one):

- A page starts with front matter that has a ``description`` of 50 to 160 characters.
  The description is the text under the link in a search engine, and the text on the
  social card of the page.
- A page has one ``# `` heading, as its first heading.
- A tag is ``family:value``. The families are in ``TAG_FAMILIES``, with their values.
- ``status`` is one of ``STATUSES``. A page under ``archive/`` gets its status from
  the ``meta.yml`` of the folder.
- A picture has alternative text.
- Every page is in the navigation of ``zensical.toml``, and the navigation names no
  file that does not exist.
- What a page says agrees with the repository, and a product name has its one spelling
  (``check_facts.py``, with the exceptions of ``exceptions.toml``).

Usage::

    python tools/docs/check_pages.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_facts  # noqa: E402

DESCRIPTION_MIN: int = 50
DESCRIPTION_MAX: int = 160

STATUSES: frozenset[str] = frozenset({"new", "unmerged", "archived"})

#: The tags a page can have. Add a value here when a page needs a new one, so that two
#: spellings of one thing (``modbus`` and ``modbus-tcp``) cannot both exist.
TAG_FAMILIES: dict[str, frozenset[str]] = {
    "role": frozenset({"red-team", "blue-team", "operator", "range-builder", "developer"}),
    "component": frozenset(
        {
            "bacnet-stack",
            "cm-sim",
            "cm-viz",
            "fuxa",
            "grafana",
            "guacamole",
            "helics",
            "influxdb",
            "kali-purple",
            "luanti",
            "malcolm",
            "minimega",
            "opendss",
            "openplc",
            "ot-sim",
            "ferrofire",
            "phenix",
            "protonuke",
            "suricata",
            "telegraf",
            "vyos",
            "wazuh",
            "wireguard",
            "zeek",
        }
    ),
    "zone": frozenset(
        {"inet", "vendor", "util", "corp", "dmz", "ops", "hmi", "ctrl", "field", "derlink", "bas", "soc", "mgmt", "wan"}
    ),
    "protocol": frozenset(
        {"modbus", "dnp3", "bacnet", "s7", "opc-ua", "mqtt", "syslog", "ipsec", "wireguard", "bgp", "rdp", "ssh", "http"}
    ),
}

#: Pages that the theme or a plugin fills, so the rules for prose do not apply.
NO_DESCRIPTION_LENGTH: frozenset[str] = frozenset()

FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
FENCE = re.compile(r"^(`{3,}|~{3,})")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)[^)]*\)")


def front_matter(text: str) -> dict[str, Any]:
    """The front matter of a page, or an empty mapping."""
    match = FRONT_MATTER.match(text)
    if not match:
        return {}
    try:
        data: Any = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        # A colon in a description without quotes is the usual cause.
        return {"invalid": " ".join(str(error).split())}
    return data if isinstance(data, dict) else {}


def prose_lines(text: str) -> list[tuple[int, str]]:
    """The lines of a page outside front matter and code blocks, with their line numbers."""
    lines: list[tuple[int, str]] = []
    start: int = 0
    match = FRONT_MATTER.match(text)
    if match:
        start = match.group(0).count("\n")
    fence: str = ""
    for number, line in enumerate(text.split("\n")[start:], start=start + 1):
        marker = FENCE.match(line.strip())
        if marker:
            if not fence:
                fence = marker.group(1)[0] * 3
            elif line.strip().startswith(fence):
                fence = ""
            continue
        if not fence:
            lines.append((number, line))
    return lines


def nav_files(nav: Any) -> list[str]:
    """Every file that the navigation names."""
    if isinstance(nav, str):
        return [nav] if nav.endswith(".md") else []
    if isinstance(nav, dict):
        return [name for value in nav.values() for name in nav_files(value)]
    if isinstance(nav, list):
        return [name for value in nav for name in nav_files(value)]
    return []


def folder_meta(page: Path, docs: Path) -> dict[str, Any]:
    """What the ``meta.yml`` files of the folders above a page set, the nearest last."""
    merged: dict[str, Any] = {}
    folders: list[Path] = [docs, *[docs.joinpath(*page.relative_to(docs).parts[:i]) for i in range(1, len(page.relative_to(docs).parts))]]
    for folder in folders:
        meta: Path = folder / "meta.yml"
        if meta.is_file():
            data: Any = yaml.safe_load(meta.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged.update(data)
    return merged


def check_page(page: Path, docs: Path) -> list[str]:
    """The problems of one page."""
    name: str = page.relative_to(docs).as_posix()
    text: str = page.read_text(encoding="utf-8")
    own: dict[str, Any] = front_matter(text)
    meta: dict[str, Any] = folder_meta(page, docs) | own
    problems: list[str] = []
    if "invalid" in own:
        return [f"{name}: the front matter is not valid YAML ({own['invalid']})"]

    description: Any = own.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append(f"{name}: no description in the front matter")
    elif name not in NO_DESCRIPTION_LENGTH and not DESCRIPTION_MIN <= len(description.strip()) <= DESCRIPTION_MAX:
        problems.append(
            f"{name}: the description has {len(description.strip())} characters, not {DESCRIPTION_MIN} to {DESCRIPTION_MAX}"
        )

    status: Any = meta.get("status")
    if status is not None and status not in STATUSES:
        problems.append(f"{name}: status {status!r} is not one of {', '.join(sorted(STATUSES))}")

    for tag in meta.get("tags") or []:
        family, _, value = str(tag).partition(":")
        if family not in TAG_FAMILIES:
            problems.append(f"{name}: tag {tag!r} has no family (use one of {', '.join(TAG_FAMILIES)}, then a colon)")
        elif value not in TAG_FAMILIES[family]:
            problems.append(f"{name}: tag {tag!r} is not in TAG_FAMILIES of tools/docs/check_pages.py")

    lines: list[tuple[int, str]] = prose_lines(text)
    headings: list[tuple[int, str]] = [(n, line) for n, line in lines if re.match(r"#{1,6} ", line)]
    titles: list[int] = [n for n, line in headings if line.startswith("# ")]
    if len(titles) != 1:
        problems.append(f"{name}: {len(titles)} headings of level 1, not one")
    elif headings[0][0] != titles[0]:
        problems.append(f"{name}:{headings[0][0]}: the first heading is not the page title")

    for number, line in lines:
        for alt, target in IMAGE.findall(line):
            if not alt.strip():
                problems.append(f"{name}:{number}: the picture {target} has no alternative text")
    return problems


def check(root: Path) -> list[str]:
    """Every problem of the pages under ``docs/`` and of the navigation."""
    docs: Path = root / "docs"
    project: dict[str, Any] = tomllib.loads((root / "zensical.toml").read_text(encoding="utf-8"))["project"]
    pages: list[Path] = sorted(docs.rglob("*.md"))
    problems: list[str] = []
    for page in pages:
        problems += check_page(page, docs)

    in_nav: list[str] = nav_files(project.get("nav", []))
    # build.py puts a generated page (one for each node) in the navigation of each build.
    on_disk: set[str] = {
        page.relative_to(docs).as_posix()
        for page in pages
        if not front_matter(page.read_text(encoding="utf-8")).get("generated")
    }
    for name in sorted(set(in_nav) - on_disk):
        problems.append(f"zensical.toml: the navigation names {name}, which does not exist")
    for name in sorted(on_disk - set(in_nav)):
        problems.append(f"{name}: not in the navigation of zensical.toml")
    for name in sorted({n for n in in_nav if in_nav.count(n) > 1}):
        problems.append(f"zensical.toml: the navigation names {name} more than one time")
    return problems + check_facts.check(root)


if __name__ == "__main__":
    found: list[str] = check(Path(__file__).resolve().parents[2])
    print("\n".join(found) if found else "The pages pass.")
    raise SystemExit(1 if found else 0)

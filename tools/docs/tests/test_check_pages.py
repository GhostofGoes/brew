"""The page check: each rule on a small site, and the pages of the repository."""

from __future__ import annotations

from pathlib import Path

import check_pages
import pytest

ROOT: Path = Path(__file__).resolve().parents[3]

GOOD: str = """---
description: A page with a description that is long enough for a search result to show it.
tags:
  - role:operator
  - protocol:modbus
---

# A page

Some text. ![The Cellar screen](cellar.png)

## A section
"""


def problems(tmp_path: Path, text: str, name: str = "page.md") -> list[str]:
    page: Path = tmp_path / name
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(text, encoding="utf-8")
    return check_pages.check_page(page, tmp_path)


def test_a_good_page_has_no_problem(tmp_path: Path) -> None:
    assert problems(tmp_path, GOOD) == []


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("description: A page with", "summary: A page with", "no description"),
        ("description: A page with a description that is long enough for a search result to show it.", "description: Short.", "6 characters"),
        ("show it.", "show it, and then it goes on " + "and on " * 20 + "for too long.", "characters, not 50 to 160"),
        ("description: A page", "description: A page: with a colon", "not valid YAML"),
        ("role:operator", "operator", "has no family"),
        ("role:operator", "role:plumber", "is not in TAG_FAMILIES"),
        ("protocol:modbus", "protocol:modbus-tcp", "is not in TAG_FAMILIES"),
        ("tags:", "status: old\ntags:", "status 'old'"),
        ("## A section", "# A second title", "2 headings of level 1"),
        ("# A page\n\nSome text.", "## First\n\n# A page\n\nSome text.", "the first heading is not the page title"),
        ("![The Cellar screen]", "![]", "has no alternative text"),
    ],
)
def test_a_broken_rule_is_reported(tmp_path: Path, old: str, new: str, problem: str) -> None:
    assert old in GOOD
    found: list[str] = problems(tmp_path, GOOD.replace(old, new))
    assert len(found) == 1 and problem in found[0], found


def test_a_heading_in_a_code_block_is_not_a_heading(tmp_path: Path) -> None:
    assert problems(tmp_path, GOOD + "\n```shell\n# a comment\n```\n") == []


def test_a_folder_gives_its_pages_a_status(tmp_path: Path) -> None:
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "meta.yml").write_text("status: retired\n", encoding="utf-8")
    assert "status 'retired'" in problems(tmp_path, GOOD, "old/page.md")[0]
    (tmp_path / "old" / "meta.yml").write_text("status: archived\n", encoding="utf-8")
    assert problems(tmp_path, GOOD, "old/page.md") == []


def test_the_navigation_names_files() -> None:
    nav = [{"Home": "index.md"}, {"Guide": ["guide/index.md", {"Deep": ["guide/a.md", "https://example.com"]}]}]
    assert check_pages.nav_files(nav) == ["index.md", "guide/index.md", "guide/a.md"]


def site(tmp_path: Path, nav: str, pages: dict[str, str]) -> Path:
    """A repository with a navigation, some pages, and the model of the real one."""
    (tmp_path / "zensical.toml").write_text(f"[project]\nnav = {nav}\n", encoding="utf-8")
    for name, text in pages.items():
        (tmp_path / "docs" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "docs" / name).write_text(text, encoding="utf-8")
    for name in ("topology", "images"):
        (tmp_path / name).symlink_to(ROOT / name)
    (tmp_path / "tools" / "docs").mkdir(parents=True)
    (tmp_path / "tools" / "docs" / "attack-ics.json").symlink_to(ROOT / "tools" / "docs" / "attack-ics.json")
    return tmp_path


def test_a_page_outside_the_navigation_is_reported(tmp_path: Path) -> None:
    root: Path = site(tmp_path, '["index.md", "gone.md"]', {"index.md": GOOD, "extra.md": GOOD})
    assert check_pages.check(root) == [
        "zensical.toml: the navigation names gone.md, which does not exist",
        "extra.md: not in the navigation of zensical.toml",
    ]


def test_a_generated_page_needs_no_place_in_the_navigation(tmp_path: Path) -> None:
    generated: str = GOOD.replace("tags:", "generated: true\ntags:")
    assert check_pages.check(site(tmp_path, '["index.md"]', {"index.md": GOOD, "nodes/ews.md": generated})) == []


def test_a_wrong_fact_stops_the_check(tmp_path: Path) -> None:
    wrong: str = GOOD + "\nRead it from `plc-celar`.\n"
    found: list[str] = check_pages.check(site(tmp_path, '["index.md"]', {"index.md": wrong}))
    assert len(found) == 1 and "host 'plc-celar'" in found[0]


def test_the_pages_of_the_repository_pass() -> None:
    assert check_pages.check(ROOT) == []

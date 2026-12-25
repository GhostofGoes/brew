"""What build.py counts, and what it needs zensical.toml to look like."""

from __future__ import annotations

import tomllib
from pathlib import Path

import build

ROOT: Path = Path(__file__).resolve().parents[3]
CONFIG: str = (ROOT / "zensical.toml").read_text(encoding="utf-8")


def test_the_reading_time_counts_prose_only() -> None:
    page: str = "---\ndescription: Not counted.\n---\n\n# Four words of title\n\nFive more words of prose.\n\n```shell\nnot counted at all\n```\n\n| a | table |\n|---|---|\n| is | reference |\n"
    assert build.prose_words(page) == 9


def test_a_page_has_the_address_that_zensical_gives_it() -> None:
    docs: Path = ROOT / "docs"
    assert build.page_url(docs / "index.md", True) == ""
    assert build.page_url(docs / "tour" / "index.md", True) == "tour/"
    assert build.page_url(docs / "tour" / "ews.md", True) == "tour/ews/"
    assert build.page_url(docs / "tour" / "ews.md", False) == "tour/ews.html"


def test_the_config_has_the_places_that_the_build_fills() -> None:
    """build.py changes a copy of zensical.toml as text, so each place is there one time."""
    places: tuple[str, ...] = (
        'commit = "unknown"',
        'date = "unknown"',
        "[project.plugins.offline]\nenabled = false",
        "[project.plugins.glightbox]\n",
        "[project.plugins.redirects.redirect_maps]\n",
        build.NODES_INDEX,
    )
    for place in places:
        assert CONFIG.count(place) == 1, place
    assert CONFIG.rstrip().endswith("[project.extra.read_times]")


def test_the_site_asks_no_other_server() -> None:
    """The privacy plugin fetches what the theme would load, and nothing counts visits."""
    project: dict = tomllib.loads(CONFIG)["project"]
    assert "privacy" in project["plugins"]
    assert "analytics" not in project.get("extra", {})
    assert "font" not in project["theme"] or project["theme"]["font"] is False or isinstance(project["theme"]["font"], dict)
    overrides: Path = ROOT / "tools" / "docs" / "overrides"
    assert 'data-md-component="source"' not in (overrides / "partials" / "source.html").read_text(encoding="utf-8").split("-#}")[1]
    assert "javascripts/mermaid.min.js" in (overrides / "main.html").read_text(encoding="utf-8")


def test_the_pinned_tools_are_the_ones_of_the_requirements() -> None:
    requirements: str = (ROOT / "tools" / "docs" / "requirements.txt").read_text(encoding="utf-8")
    assert "zensical==" in requirements and "mkdocstrings-python==" in requirements
    assert len(build.MERMAID_SHA256) == 64 and build.MERMAID_VERSION in build.MERMAID_URL


def test_the_build_removes_the_files_of_features_that_the_site_does_not_have(tmp_path: Path) -> None:
    external: Path = tmp_path / "assets" / "external"
    for name in ("cdn.plyr.io/3.6.12", "pagead2.googlesyndication.com/pagead/js", "unpkg.com/mermaid@12/dist", "unpkg.com/glightbox@3/dist"):
        (external / name).mkdir(parents=True)
        (external / name / "file.js").write_text("", encoding="utf-8")
    build.prune(tmp_path)
    assert sorted(path.relative_to(external).as_posix() for path in external.rglob("file.js")) == ["unpkg.com/glightbox@3/dist/file.js"]
    build.prune(tmp_path / "no-site")

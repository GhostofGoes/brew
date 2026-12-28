"""What build.py counts, and what it needs zensical.toml to look like."""

from __future__ import annotations

import re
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


def site_with(tmp_path: Path, *names: str) -> Path:
    """A built site that has these files of other servers in ``assets/external/``."""
    external: Path = tmp_path / "assets" / "external"
    for name in names:
        (external / name).parent.mkdir(parents=True, exist_ok=True)
        (external / name).write_text("from the theme", encoding="utf-8")
    return external


def kept(external: Path) -> list[str]:
    return sorted(path.relative_to(external).as_posix() for path in external.rglob("*") if path.is_file())


MERMAID: str = "unpkg.com/mermaid@12/dist/mermaid.min.js"
VIEWER: str = "unpkg.com/glightbox@3/dist/js/glightbox.min.js"


def test_the_build_removes_the_files_of_features_that_the_site_does_not_have(tmp_path: Path) -> None:
    external: Path = site_with(tmp_path, "cdn.plyr.io/3.6.12/plyr.js", "pagead2.googlesyndication.com/pagead/js/a.js", VIEWER)
    build.prune(tmp_path)
    assert kept(external) == [VIEWER]
    build.prune(tmp_path / "no-site")


def test_the_hosted_site_keeps_the_mermaid_that_the_theme_asks_for(tmp_path: Path, monkeypatch) -> None:
    """A click from a page without a diagram to a page with one loads this file, so it is the pinned copy."""
    docs: Path = tmp_path / "docs"
    (docs / "javascripts").mkdir(parents=True)
    (docs / "javascripts" / "mermaid.min.js").write_text("the pinned copy", encoding="utf-8")
    monkeypatch.setattr(build, "DOCS", docs)
    external: Path = site_with(tmp_path / "site", MERMAID)
    build.prune(tmp_path / "site")
    assert (external / MERMAID).read_text(encoding="utf-8") == "the pinned copy"


def test_the_offline_copy_drops_the_mermaid_that_it_cannot_load(tmp_path: Path) -> None:
    external: Path = site_with(tmp_path, MERMAID, VIEWER)
    build.prune(tmp_path, offline=True)
    assert kept(external) == [VIEWER]


def test_a_site_without_the_picture_viewer_fails_the_build(tmp_path: Path) -> None:
    site_with(tmp_path, *build.VIEWER_FILES)
    assert build.viewer_problems(tmp_path) == []
    assert build.finish(tmp_path) == 0
    (tmp_path / "assets" / "external" / build.VIEWER_FILES[0]).unlink()
    assert len(build.viewer_problems(tmp_path)) == 1
    assert build.finish(tmp_path) == 1


def test_the_template_loads_the_files_that_the_build_checks() -> None:
    template: str = (ROOT / "tools" / "docs" / "overrides" / "main.html").read_text(encoding="utf-8")
    for name in build.VIEWER_FILES:
        assert f"'assets/external/{name}' | url" in template, name


def test_the_config_loads_the_scripts_of_the_site() -> None:
    scripts: list[str] = tomllib.loads(CONFIG)["project"]["extra_javascript"]
    assert scripts == ["javascripts/diagram-zoom.js", "javascripts/reading.js"]
    assert [script for script in scripts if not (ROOT / "docs" / script).is_file()] == []


def test_the_stylesheet_has_each_class_that_a_script_sets() -> None:
    styles: str = (ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")
    script: str = (ROOT / "docs" / "javascripts" / "reading.js").read_text(encoding="utf-8")
    names: set[str] = set(re.findall(r'"(cm-[\w-]+)"', script))
    assert names == {"cm-more-left", "cm-more-right", "cm-whole"}
    assert [name for name in sorted(names) if f".{name}" not in styles] == []

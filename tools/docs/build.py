#!/usr/bin/env python3
"""Build or serve the documentation site.

Zensical builds the site from ``zensical.toml`` and ``docs/``. This script does
what Zensical cannot: it has no step that runs a program before a build.

Before each build the script:

1. Copies the brand's mark into ``docs/assets/brand/`` and writes the brand
   colors to ``docs/stylesheets/brand-tokens.css`` (``brand/`` is the one source).
2. Puts a pinned copy of Mermaid in ``docs/javascripts/``, so that diagrams show
   without a request to another server.
3. Writes the reference tables from the topology, the plant model, and the image
   configs (``gen_reference.py``) to ``.cache/docs/generated/``. Pages include them.
4. Writes one page for each node, the network diagrams, the detection tables, the
   ATT&CK matrix, the glossary table, and the CSV and JSON downloads (``gen_pages.py``).
   The snippets go to ``.cache/docs/pages/``, the node pages to
   ``docs/reference/nodes/``, and the downloads to ``docs/reference/data/``.
5. Checks the pages (``check_pages.py``): a description on every page, tags from
   the known families, names and facts that the repository agrees with, and so on.
6. Writes a copy of ``zensical.toml`` with the commit and date of the build, the
   minutes to read each page, and the node pages in the navigation.

Usage::

    python tools/docs/build.py serve              # preview on http://localhost:8000
    python tools/docs/build.py build --strict     # the site, in site/
    python tools/docs/build.py build --strict --offline-zip
                                                  # also site/downloads/<name>.zip

Other options go to ``zensical`` as they are.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

ROOT: Path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_pages  # noqa: E402
import gen_pages  # noqa: E402
import gen_reference  # noqa: E402

CONFIG: Path = ROOT / "zensical.toml"
DOCS: Path = ROOT / "docs"
CACHE: Path = ROOT / ".cache" / "docs"

#: The brand files the site shows. Every other file of ``brand/`` is for a screen of the range.
BRAND_FILES: tuple[str, ...] = ("icon.svg", "icon-small.svg", "favicon.ico", "icon-512.png")

#: Mermaid draws the diagrams. The theme would load it from unpkg.com in the reader's
#: browser. The site ships this copy instead. To move the pin, change the version and
#: the checksum (``sha256sum`` of the downloaded file) together.
MERMAID_VERSION: str = "12.4.1"
MERMAID_SHA256: str = "9b5293fd4b93ee841010d1089147c585d2a29a7f9605070d2a0d8d3c32f90820"
MERMAID_URL: str = f"https://unpkg.com/mermaid@{MERMAID_VERSION}/dist/mermaid.min.js"

#: The reading time of a page counts its prose at this speed. Code blocks and tables
#: are reference material, and so are the pages under these paths.
WORDS_PER_MINUTE: int = 200
NO_READ_TIME: tuple[str, ...] = ("reference/", "archive/", "changelog.md")

#: The navigation of ``zensical.toml`` has this line, and each build puts the generated
#: node pages after it. The pages are not in the repository, so the file cannot name them.
NODES_INDEX: str = '      "reference/nodes/index.md",\n'

#: The name of the offline copy: the folder inside the ZIP and the ZIP itself.
OFFLINE_NAME: str = "cherrymountain-brewery-docs"

#: The privacy plugin puts a copy of everything that a script of the theme could load into
#: ``assets/external/``, so that no page asks another server. Some of it is for features that
#: this site does not have, and the build removes it again: the video players that the
#: picture viewer would load for a video, with the advertising scripts that one of them names.
UNUSED_EXTERNAL: tuple[str, ...] = (
    "cdn.plyr.io",
    "player.vimeo.com",
    "imasdk.googleapis.com",
    "pagead2.googlesyndication.com",
    "s0.2mdn.net",
)

#: The theme's own Mermaid, among those copies. A page with a diagram loads the pinned copy
#: of ``stage_mermaid``. The theme asks for its own copy only when a reader comes to such a
#: page from a page without a diagram, by a click inside the hosted site (instant
#: navigation loads no script of the new page). So the hosted site keeps this file, with the
#: bytes of the pinned copy. A copy on a disk loads every page whole, and does not need it.
THEME_MERMAID: str = "unpkg.com/mermaid@*"

#: The files of the picture viewer that ``overrides/main.html`` loads, in ``assets/external/``.
#: The theme names the version, so a new version of the theme can move them.
VIEWER_FILES: tuple[str, ...] = (
    "unpkg.com/glightbox@3/dist/css/glightbox.min.css",
    "unpkg.com/glightbox@3/dist/js/glightbox.min.js",
)


# --- what the build needs in docs/ --------------------------------------------------------


def stage_brand() -> None:
    """Copy the mark from ``brand/`` and write the brand colors as CSS custom properties."""
    target: Path = DOCS / "assets" / "brand"
    target.mkdir(parents=True, exist_ok=True)
    for name in BRAND_FILES:
        shutil.copyfile(ROOT / "brand" / name, target / name)
    tokens: dict = json.loads((ROOT / "brand" / "tokens.json").read_text(encoding="utf-8"))
    lines: list[str] = [
        f"/* Written by tools/docs/build.py from brand/tokens.json ({tokens['name']}). Do not edit. */",
        ":root {",
    ]
    lines += [f"  --cm-{name}: {value};" for name, value in tokens["colors"].items()]
    lines.append("}")
    css: Path = DOCS / "stylesheets" / "brand-tokens.css"
    css.parent.mkdir(parents=True, exist_ok=True)
    css.write_text("\n".join(lines) + "\n", encoding="utf-8")


def stage_mermaid() -> None:
    """Put the pinned Mermaid in ``docs/javascripts/``. Download it once, and check its checksum."""
    cached: Path = CACHE / f"mermaid-{MERMAID_VERSION}.min.js"
    if not cached.is_file() or hashlib.sha256(cached.read_bytes()).hexdigest() != MERMAID_SHA256:
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"Downloading Mermaid {MERMAID_VERSION}", file=sys.stderr)
        with urllib.request.urlopen(MERMAID_URL, timeout=120) as response:  # noqa: S310
            data: bytes = response.read()
        got: str = hashlib.sha256(data).hexdigest()
        if got != MERMAID_SHA256:
            raise SystemExit(f"error: {MERMAID_URL} has checksum {got}, expected {MERMAID_SHA256}")
        cached.write_bytes(data)
    target: Path = DOCS / "javascripts" / "mermaid.min.js"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, target)


# --- what the build adds to the configuration -----------------------------------------------


def page_url(source: Path, use_directory_urls: bool) -> str:
    """The URL of a page as the templates see it (``page.url``)."""
    relative: Path = source.relative_to(DOCS)
    is_index: bool = relative.name in {"index.md", "README.md"}
    stem: str = "index" if relative.name == "README.md" else relative.stem
    if use_directory_urls and not is_index:
        destination: Path = relative.parent / stem / "index.html"
    else:
        destination = relative.parent / f"{stem}.html"
    url: str = destination.as_posix()
    if use_directory_urls:
        url = url.removesuffix("index.html")
    return quote(url, safe="/")


def prose_words(text: str) -> int:
    """Count the words of a Markdown page outside front matter, code, tables, and includes."""
    words: int = 0
    fence: str = ""
    front_matter: bool = False
    for number, raw in enumerate(text.split("\n")):
        line: str = raw.strip()
        if number == 0 and line == "---":
            front_matter = True
            continue
        if front_matter:
            front_matter = line != "---"
            continue
        marker = re.match(r"`{3,}|~{3,}", line)
        if marker:
            if not fence:
                fence = marker.group(0)[0] * 3
            elif line.startswith(fence):
                fence = ""
            continue
        if fence or line.startswith(("|", "--8<--", ":::")):
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"\{[^}]*\}|<[^>]+>", " ", line)
        words += len(re.findall(r"[A-Za-z0-9][\w'./:+-]*", line))
    return words


def read_times(use_directory_urls: bool) -> dict[str, int]:
    """Minutes to read each page, keyed by page URL."""
    times: dict[str, int] = {}
    for source in sorted(DOCS.rglob("*.md")):
        if source.relative_to(DOCS).as_posix().startswith(NO_READ_TIME):
            continue
        words: int = prose_words(source.read_text(encoding="utf-8"))
        if words:
            times[page_url(source, use_directory_urls)] = max(1, math.ceil(words / WORDS_PER_MINUTE))
    return times


def build_stamp() -> tuple[str, str]:
    """The short commit and the UTC date of the build. Without Git, the commit is ``unknown``."""
    date: str = datetime.now(UTC).strftime("%Y-%m-%d")
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--short=10", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return "unknown", date
    return (done.stdout.strip() or "unknown") if done.returncode == 0 else "unknown", date


def write_config(*, offline: bool, site_dir: Path | None = None) -> Path:
    """Write the configuration of one build next to ``zensical.toml`` and return its path."""
    text: str = CONFIG.read_text(encoding="utf-8")
    project: dict = tomllib.loads(text)["project"]
    commit, date = build_stamp()
    text = _replace_once(text, 'commit = "unknown"', f"commit = {json.dumps(commit)}")
    text = _replace_once(text, 'date = "unknown"', f"date = {json.dumps(date)}")
    if offline:
        text = _replace_once(text, "[project.plugins.offline]\nenabled = false", "[project.plugins.offline]\nenabled = true")
        # A page asks for the list of moved pages with a request that a browser refuses for a
        # file on a disk. Nobody has a saved link into a copy that they have just unzipped.
        text = _replace_once(
            text,
            "[project.plugins.redirects.redirect_maps]\n",
            "[project.plugins.redirects]\nenabled = false\n\n[project.plugins.redirects.redirect_maps]\n",
        )
    if site_dir is not None:
        text = _replace_once(text, f'site_dir = "{project["site_dir"]}"', f"site_dir = {json.dumps(str(site_dir))}")
    nodes: list[str] = sorted(
        f"reference/nodes/{page.name}" for page in (DOCS / "reference" / "nodes").glob("*.md") if page.name != "index.md"
    )
    text = _replace_once(text, NODES_INDEX, NODES_INDEX + "".join(f"      {json.dumps(name)},\n" for name in nodes))
    if not text.rstrip().endswith("[project.extra.read_times]"):
        raise SystemExit("error: [project.extra.read_times] must be the last table of zensical.toml")
    use_directory_urls: bool = project.get("use_directory_urls", True) and not offline
    lines: list[str] = [f"{json.dumps(url)} = {minutes}" for url, minutes in read_times(use_directory_urls).items()]
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix=".zensical-", suffix=".toml", dir=ROOT, delete=False
    ) as output:
        output.write(text.rstrip() + "\n" + "\n".join(lines) + "\n")
        return Path(output.name)


def _replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"error: zensical.toml must have {old!r} exactly one time")
    return text.replace(old, new)


# --- the build ------------------------------------------------------------------------------


def prepare() -> None:
    """Everything that must be in place before Zensical reads ``docs/``."""
    stage_brand()
    stage_mermaid()
    gen_reference.generate(ROOT, CACHE / "generated")
    gen_pages.generate(ROOT, CACHE / "pages")
    problems: list[str] = check_pages.check(ROOT)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        raise SystemExit(f"error: {len(problems)} problems in the pages (see docs/development/docs.md)")


def zensical(command: str, config: Path, arguments: list[str]) -> int:
    """Run Zensical with one configuration file, and remove the file after."""
    try:
        run: list[str] = [sys.executable, "-m", "zensical", command, "--config-file", str(config), *arguments]
        return subprocess.run(run, cwd=ROOT, check=False).returncode
    finally:
        config.unlink(missing_ok=True)


def prune(site: Path, *, offline: bool = False) -> None:
    """Remove the copies of other servers' files that no page of this site can load."""
    external: Path = site / "assets" / "external"
    for pattern in (*UNUSED_EXTERNAL, THEME_MERMAID) if offline else UNUSED_EXTERNAL:
        for path in external.glob(pattern):
            shutil.rmtree(path)
    if not offline:
        pinned: Path = DOCS / "javascripts" / "mermaid.min.js"
        for path in external.glob(f"{THEME_MERMAID}/dist/mermaid.min.js"):
            shutil.copyfile(pinned, path)


def viewer_problems(site: Path) -> list[str]:
    """The files of the picture viewer that are missing from a built site."""
    external: Path = site / "assets" / "external"
    return [
        f"{name} is not in the site: overrides/main.html and VIEWER_FILES name the picture viewer of an older theme"
        for name in VIEWER_FILES
        if not (external / name).is_file()
    ]


def finish(site: Path, *, offline: bool = False) -> int:
    """What every build does to the site that Zensical wrote. Returns 1 for a broken site."""
    prune(site, offline=offline)
    problems: list[str] = viewer_problems(site)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    return 1 if problems else 0


def offline_zip(arguments: list[str]) -> int:
    """Build the site a second time for reading from disk, and put it in a ZIP inside ``site/``."""
    project: dict = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["project"]
    tree: Path = CACHE / "offline" / OFFLINE_NAME
    shutil.rmtree(tree.parent, ignore_errors=True)
    # A diagram links to a node page by its built address, and a site read from disk
    # has other addresses (page.html, not page/). So the diagrams are written again.
    gen_pages.generate(ROOT, CACHE / "pages", directory_urls=False)
    try:
        code: int = zensical("build", write_config(offline=True, site_dir=tree), arguments)
    finally:
        gen_pages.generate(ROOT, CACHE / "pages")
    code = code or finish(tree, offline=True)
    if code:
        return code
    commit, date = build_stamp()
    (tree / "VERSION.txt").write_text(
        f"CherryMountain Brewery documentation\ncommit {commit}\nbuilt {date}\n"
        f"The current documentation is at {project['site_url']}\nOpen index.html to read this copy.\n",
        encoding="utf-8",
    )
    archive: Path = ROOT / project["site_dir"] / "downloads" / f"{OFFLINE_NAME}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in sorted(tree.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(tree.parent).as_posix())
    print(f"Offline copy: {archive.relative_to(ROOT)} ({archive.stat().st_size // 1024} KiB)", file=sys.stderr)
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"build", "serve"}:
        print(__doc__, file=sys.stderr)
        return 2
    command, arguments = argv[0], [a for a in argv[1:] if a != "--offline-zip"]
    want_zip: bool = "--offline-zip" in argv
    if want_zip and command != "build":
        print("error: --offline-zip goes with build", file=sys.stderr)
        return 2
    prepare()
    code: int = zensical(command, write_config(offline=False), arguments)
    if code == 0 and command == "build":
        code = finish(ROOT / tomllib.loads(CONFIG.read_text(encoding="utf-8"))["project"]["site_dir"])
    if code == 0 and want_zip:
        code = offline_zip(arguments)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

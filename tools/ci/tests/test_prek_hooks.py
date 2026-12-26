"""The test hooks of prek.toml: which suite runs for which path, and where it is named.

prek runs a hook on a commit when a changed file matches the hook's ``files``. A suite
that reads a file from outside its own directory needs that path in ``files`` too, or a
change there breaks the suite with no sign before CI.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
HOOKS: dict[str, dict[str, Any]] = {
    hook["id"]: hook
    for repo in tomllib.loads((ROOT / "prek.toml").read_text())["repos"]
    if repo["repo"] == "local"
    for hook in repo["hooks"]
}
SUITES: list[str] = [name for name in HOOKS if re.fullmatch(r"cm-[a-z0-9-]+-tests", name)]

#: A path, and the suites that read it. Not every reader is listed, only those that a
#: narrower filter once missed or that are easy to overlook.
READERS: dict[str, tuple[str, ...]] = {
    # The image configs carry the package set, the services, and the pinned versions.
    "images/cm-svc.yml": ("cm-netcheck-tests", "cm-soc-tests", "cm-ci-tests", "cm-arm64-tests"),
    "images/README.md": ("cm-soc-tests", "cm-ci-tests"),
    "tools/lint/check_units.py": ("cm-netcheck-tests",),
    # test_plcbuild.py assembles the PLC programs.
    "plc/common/plcbuild.py": ("cm-netcheck-tests", "cm-sim-tests", "cm-fuxa-batch-tests", "cm-app-tests"),
    "plc/plc-cellar/plc-cellar-plant.st": ("cm-soc-tests", "cm-netcheck-tests"),
    # The injected files, which sync.py and the image checks read as a whole.
    "topology/phenix-injects/malcolm/zeek/cherrymountain.zeek": ("cm-netcheck-tests", "cm-soc-tests"),
    "topology/phenix-injects/ot-svc/dnsmasq-plant.conf": ("cm-netcheck-tests", "cm-soc-tests"),
    "topology/phenix-injects/ews/68-xrdp-brand.sh": ("cm-brand-tests", "cm-soc-tests", "cm-app-tests"),
    "topology/phenix-injects/brand/tokens.json": ("cm-sim-tests", "cm-fuxa-batch-tests", "cm-app-tests"),
    "viz/cherrymountain_viz/web/brand/tokens.css": ("cm-netcheck-tests", "cm-viz-tests"),
    "topology/phenix-injects/openplc/full/plc-power.zip": ("cm-sim-tests", "cm-app-tests"),
    "topology/phenix-configs/scenario-full.yml": (
        "cm-plantgen-tests",
        "cm-netcheck-tests",
        "cm-soc-tests",
        "cm-app-tests",
    ),
    "topology/phenix.yml": ("cm-netcheck-tests", "cm-app-tests"),
    "topology/plant/generated/full/registers.json": ("cm-soc-tests", "cm-sim-tests", "cm-fuxa-batch-tests"),
    # The browser test shows the plant of the offline harness, not a recorded one.
    "topology/plant/generated/full/helics.json": ("cm-sim-tests", "cm-viz-tests", "cm-viz-browser-tests"),
    "topology/recipes/fire-of-the-phenix.json": (
        "cm-plantgen-tests",
        "cm-sim-tests",
        "cm-viz-tests",
        "cm-fuxa-batch-tests",
        "cm-app-tests",
    ),
    "topology/fuxa/build_project.py": ("cm-plantgen-tests", "cm-sim-tests", "cm-app-tests", "cm-fuxa-batch-tests"),
    # The batch engine's tests run the brewhouse model and the compiled program.
    "sim/cherrymountain_sim/brewhouse.py": (
        "cm-fuxa-batch-tests",
        "cm-netcheck-tests",
        "cm-viz-tests",
        "cm-viz-browser-tests",
    ),
    "sim/tests/st_engine.py": ("cm-sim-tests", "cm-fuxa-batch-tests"),
    "sim/cherrymountain_sim/simctl.py": ("cm-app-tests", "cm-viz-tests"),
    "apps/cherrymountain_apps/cherrymountain/soh.py": ("cm-soc-tests",),
    "apps/cherrymountain_apps/cherrymountain/tests/fixtures/app-full.yml": ("cm-plantgen-tests",),
    "tests/integration/render_otsim.py": ("cm-app-tests",),
    # The pages of the documentation that a suite reads: the minimega image, the mbpoll
    # examples, and the counts of the plant model.
    "docs/get-started/install.md": ("cm-app-tests", "cm-docs-tests"),
    "docs/tour/ews.md": ("cm-soc-tests", "cm-docs-tests"),
    "docs/reference/protocols/modbus.md": ("cm-soc-tests",),
    "docs/reference/cheat-sheet.md": ("cm-soc-tests",),
    "docs/range/process.md": ("cm-plantgen-tests",),
    "docs/development/testing.md": ("cm-ci-tests",),
    # The fact check of the documentation reads the topologies and the image configs.
    "topology/phenix-configs/topology-full.yml": ("cm-docs-tests",),
    "zensical.toml": ("cm-docs-tests",),
    # The rules that this file and its neighbors check, and the pins of the SOC suite.
    "prek.toml": ("cm-ci-tests", "cm-soc-tests"),
    "ty.toml": ("cm-ci-tests",),
    ".devcontainer/run.sh": ("cm-ci-tests",),
    # test_image_packages.py compares its Node and Docker CLI with those of the images.
    ".devcontainer/Dockerfile": ("cm-ci-tests", "cm-netcheck-tests"),
    ".github/workflows/images.yml": ("cm-ci-tests",),
    "README.md": ("cm-plantgen-tests", "cm-docs-tests"),
}


@pytest.mark.parametrize("path", READERS)
def test_a_change_runs_the_suites_that_read_the_file(path: str) -> None:
    assert (ROOT / path).is_file()
    runs = {name for name in SUITES if re.search(HOOKS[name]["files"], path)}
    assert set(READERS[path]) <= runs, f"not run for {path}: {sorted(set(READERS[path]) - runs)}"


def directories(name: str) -> list[str]:
    """The directories that a suite gives to pytest."""
    return [arg for arg in HOOKS[name]["entry"].split()[1:] if (ROOT / arg).is_dir()]


@pytest.mark.parametrize("name", SUITES)
def test_a_suite_runs_for_its_own_directories(name: str) -> None:
    assert directories(name), f"{name} names no directory of tests"
    for directory in directories(name):
        assert re.search(HOOKS[name]["files"], f"{directory}/test_x.py"), f"{name} does not run for {directory}/"


def test_every_test_file_is_in_a_suite() -> None:
    """A test file outside the suites runs nowhere, and nobody sees it fail. The spikes
    are finished experiments, so theirs is left out."""
    listed = subprocess.run(["git", "ls-files", "*test_*.py"], cwd=ROOT, capture_output=True, text=True, check=True)
    files = [path for path in listed.stdout.splitlines() if Path(path).name.startswith("test_")]
    assert files
    covered = ("spikes/", *(f"{directory}/" for name in SUITES for directory in directories(name)))
    assert [path for path in files if not path.startswith(covered)] == []


def test_every_suite_is_in_the_group_of_one_ci_job() -> None:
    """The Test and Browser jobs of CI select a group each, the Lint job every hook outside them."""
    groups = {name: hook["groups"] for name, hook in HOOKS.items() if "groups" in hook}
    assert set(groups) == set(SUITES)
    assert {tuple(names) for names in groups.values()} == {("test",), ("browser",)}
    commands = re.findall(r"run\.sh prek run (.*)", (ROOT / ".github" / "workflows" / "ci.yml").read_text())
    selected = [re.findall(r"--(?:no-)?group \w+", command) for command in commands]
    assert selected == [["--no-group test", "--no-group browser"], ["--group test"], ["--group browser"]]


def test_the_documentation_names_every_suite() -> None:
    text = (ROOT / "docs" / "development" / "testing.md").read_text()
    assert [name for name in SUITES if f"`{name}`" not in text] == []


def test_a_package_has_one_version_in_all_hooks() -> None:
    """ty checks the code against the packages that it is tested with."""
    versions: dict[str, set[str]] = {}
    for hook in HOOKS.values():
        for pin in hook.get("additional_dependencies", []):
            versions.setdefault(re.split(r"==| @ ", pin)[0].lower(), set()).add(pin)
    assert {name: pins for name, pins in versions.items() if len(pins) > 1} == {}


def test_ty_checks_the_python_scripts_without_an_extension() -> None:
    """ty finds a Python file by its extension, so the others have to be listed."""
    ty = tomllib.loads((ROOT / "ty.toml").read_text())
    listed = subprocess.run(
        ["git", "grep", "-lIE", "^#!.*python", "--", ":!*.py", *(f":!{path}" for path in ty["src"]["exclude"])],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert set(listed.stdout.splitlines()) <= set(ty["src"]["include"])


def test_the_bacnet_suite_has_the_ot_sim_of_the_image() -> None:
    image = (ROOT / "images" / "cm-otsim.yml").read_text()
    commit = re.search(r"^ *OTSIM_REF=([0-9a-f]{40})$", image, re.M)
    assert commit is not None
    dependencies = "\n".join(HOOKS["cm-bacnet-tests"]["additional_dependencies"])
    assert f"/patsec/ot-sim/archive/{commit[1]}.tar.gz#" in dependencies

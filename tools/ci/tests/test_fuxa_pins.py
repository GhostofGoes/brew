"""The integration test runs the FUXA release and the Modbus driver of the cm-fuxa image,
and the test hooks and the documents have its Node.js."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parents[3]
IMAGE: str = (ROOT / "images" / "cm-fuxa.yml").read_text(encoding="utf-8")
SLICE: str = (ROOT / "tests" / "integration" / "ci_slice_docker.sh").read_text(encoding="utf-8")
CONTAINER: str = (ROOT / ".devcontainer" / "Dockerfile").read_text(encoding="utf-8")
ARM64: str = (ROOT / "tools" / "arm64" / "arm64_image.py").read_text(encoding="utf-8")
NODE: str = r"(?m)^ *(?:ARG )?NODE_VERSION=([\d.]+)$"


def one(pattern: str, text: str) -> str:
    """The one value the pattern's group finds in the text."""
    (value,) = set(re.findall(pattern, text))
    return str(value)


def test_the_integration_test_runs_the_release_the_image_builds() -> None:
    """The image pins a commit and names its release in the comment above it."""
    release: str = one(r"The commit is the v([\d.]+) release tag", IMAGE)
    assert one(r"frangoteam/fuxa:([\d.]+)", SLICE) == release


def test_the_integration_test_installs_the_modbus_driver_of_the_image() -> None:
    assert one(r'"type":"Modbus","version":"([\d.]+)"', SLICE) == one(r"modbus-serial@([\d.]+)", IMAGE)


def test_the_test_hooks_run_on_the_node_of_the_image() -> None:
    """The batch engine's tests run it on the Node.js that runs it in the range."""
    sha256: str = one(r"NODE_SHA256=(\w+)", IMAGE)
    assert one(NODE, CONTAINER) == one(NODE, IMAGE)
    assert one(r"NODE_SHA256_AMD64=(\w+)", CONTAINER) == sha256
    # tools/arm64 replaces the hash of the x64 tarball with the one of the arm64 tarball.
    assert one(r"NODE_SHA256_ARM64=(\w+)", CONTAINER) == one(rf'"{sha256}",\s+"(\w+)"', ARM64)


@pytest.mark.parametrize(
    ("document", "pattern"),
    [
        ("docs/DESIGN.md", r"(?m)^\| `cm-fuxa` \| noble minbase \| Node (\d+), "),
        ("docs/DESIGN.md", r"from source on Node\.js (\d+)"),
        ("README.md", r"\bNode (\d+)"),
        (".github/CONTRIBUTING.md", r"\bNode (\d+)"),
    ],
)
def test_the_documents_name_the_node_line_of_the_image(document: str, pattern: str) -> None:
    text: str = (ROOT / document).read_text(encoding="utf-8")
    assert one(pattern, text) == one(NODE, IMAGE).split(".")[0]


def test_the_readme_of_the_images_names_the_release_and_its_hash() -> None:
    text: str = (ROOT / "images" / "README.md").read_text(encoding="utf-8")
    sha256: str = one(r"NODE_SHA256=(\w+)", IMAGE)
    assert one(r"Node\.js `([\d.]+)`", text) == one(NODE, IMAGE)
    assert one(r"tarball SHA-256\s+`([\w.]+)`, from nodejs", text) == f"{sha256[:8]}...{sha256[-8:]}"

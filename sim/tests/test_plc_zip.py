"""The program ZIPs: what ``plc/common/pack_zip.py`` puts in for the OpenPLC runtime."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

PACK_ZIP: Path = Path(__file__).resolve().parents[2] / "plc" / "common" / "pack_zip.py"


@pytest.fixture(scope="module")
def pack_zip() -> ModuleType:
    """The script as a module (``plc/common`` is not a package)."""
    spec = importlib.util.spec_from_file_location("pack_zip", PACK_ZIP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # pydantic looks the annotations up there
    spec.loader.exec_module(module)
    return module


def _build(pack_zip: ModuleType, tmp_path: Path) -> dict[str, bytes]:
    """The entries of a ZIP from a minimal set of build outputs."""
    for folder in ("gen", "include", "conf"):
        (tmp_path / folder).mkdir()
    for name in (*pack_zip.GENERATED_FILES, "debug_map.json"):
        (tmp_path / "gen" / name).write_text("x", encoding="utf-8")
    (tmp_path / "include" / "iec.hpp").write_text("x", encoding="utf-8")
    (tmp_path / "conf" / "modbus_master.json").write_text("[]", encoding="utf-8")
    inputs = pack_zip.PackInputs(
        generated=tmp_path / "gen",
        runtime_include=tmp_path / "include",
        conf=tmp_path / "conf",
        md5="0" * 32,
    )
    entries: dict[str, bytes] = pack_zip.collect(inputs)
    return entries


def test_every_zip_turns_the_retain_store_on(pack_zip: ModuleType, tmp_path: Path) -> None:
    """The runtime keeps ``VAR RETAIN`` values only for a ZIP with ``retain.conf`` at
    its root: flat ``key=value`` lines, enabled, the runtime's own path, and a flush
    period inside the 1 to 3600 s it accepts."""
    entries = _build(pack_zip, tmp_path)
    lines = entries["retain.conf"].decode().splitlines()
    settings = dict(line.split("=", 1) for line in lines)
    assert settings["enabled"] == "1" and settings["path"] == ""
    assert 1 <= int(settings["flush_seconds"]) <= 3600
    assert list(entries) == sorted(entries)

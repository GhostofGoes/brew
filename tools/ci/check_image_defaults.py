#!/usr/bin/env python3
"""Compare the phenix defaults that the image configs copy with phenix itself.

    check_image_defaults.py <constants.go> <config>...

``phenix image create`` adds the ``POSTBUILD_*`` scripts to a new image config
(``src/go/api/image/constants.go`` of sceptre-phenix). The configs in
``images/`` are stored configs, so they hold copies, and the lint hooks skip
those. Nothing else would show that phenix has changed a default since.

The Images workflow runs this with the phenix that it builds the image with.
The exit status is 1 when a copy differs. It uses only the standard library,
because the job has no install step.
"""

from __future__ import annotations

import difflib
import re
import sys
import textwrap
from pathlib import Path

_CONSTANT: re.Pattern[str] = re.compile(r"^const (Postbuild\w+) = `(.*?)`$", re.MULTILINE | re.DOTALL)
_SCRIPT: re.Pattern[str] = re.compile(r"^    (POSTBUILD_\w+): \|\n((?:      .*\n|\n)+)", re.MULTILINE)


def phenix_defaults(constants: str) -> dict[str, str]:
    """The default scripts in ``constants.go``, by the name they get in a config."""
    return {
        re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).upper(): text.strip()
        for name, text in _CONSTANT.findall(constants)
    }


def copied_defaults(config: str) -> dict[str, str]:
    """The ``POSTBUILD_*`` scripts of an image config, by name."""
    return {name: textwrap.dedent(text).strip() for name, text in _SCRIPT.findall(config)}


def differences(defaults: dict[str, str], copies: dict[str, str]) -> list[str]:
    """One finding, with its diff, for each copy that is not the phenix default."""
    findings: list[str] = []
    for name, copy in copies.items():
        default: str | None = defaults.get(name)
        if default is None:
            findings.append(f"{name}: phenix has no such default")
        elif default != copy:
            diff = difflib.unified_diff(copy.splitlines(), default.splitlines(), "copy", "phenix", lineterm="", n=1)
            findings.append("\n".join([f"{name}: the copy differs from phenix", *diff]))
    return findings


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: check_image_defaults.py <constants.go> <config>...", file=sys.stderr)
        return 2
    defaults: dict[str, str] = phenix_defaults(Path(argv[0]).read_text(encoding="utf-8"))
    if not defaults:
        print(f"{argv[0]} has no Postbuild constants", file=sys.stderr)
        return 2
    findings: list[str] = []
    for name in argv[1:]:
        copies: dict[str, str] = copied_defaults(Path(name).read_text(encoding="utf-8"))
        if not copies:
            findings.append(f"{name}: no POSTBUILD_* script found")
        findings.extend(f"{name}: {finding}" for finding in differences(defaults, copies))
    print("\n".join(findings) if findings else "the copies are the phenix defaults")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

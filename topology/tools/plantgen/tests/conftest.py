"""The tests read the big generated files again and again. With this, ``yaml.safe_load`` in
a test is plantgen's own loader: the same documents, several times faster."""

from __future__ import annotations

import yaml

from plantgen.model import load_yaml

yaml.safe_load = load_yaml  # ty: ignore[invalid-assignment]  # it takes the text only

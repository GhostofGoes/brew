"""Save PNGs with a 256-color palette, to keep the set of pictures small.

    python shrink_pngs.py FILE.png ...

FUXA's and the kiosk's screens are flat colors and gray text, so a 256-color
palette (no dithering) looks the same and takes about 40 % of the bytes. The size
and every pixel's place are unchanged. The colors that cover the most pixels keep
their exact value, and so do the bright ones that cover the most: an alarm flag has few
pixels in a picture of gray text, and a plain median cut turned blue lamps gray and
yellow flags orange. Only the edges of the text and of the shapes share what is left of
the palette. The cm-viz pictures are 3D scenes and stay in full color.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

Color = tuple[int, int, int]
#: Palette entries for the exact colors: the ones that cover the most pixels, and the
#: ones that cover the most among the bright colors. The rest is for the edges.
MOST_USED: int = 96
MOST_COLORFUL: int = 96


def palette_of(counts: dict[Color, int]) -> list[Color]:
    """At most 256 colors: the most used, the most colorful, and a median cut of the others."""
    ranked: list[Color] = sorted(counts, key=lambda c: (-counts[c], c))
    if len(ranked) <= 256:
        return ranked
    exact, others = ranked[:MOST_USED], ranked[MOST_USED:]
    # Gray has no spread between its channels, and an alarm flag has nearly all there is.
    others.sort(key=lambda c: (-counts[c] * (max(c) - min(c)) ** 2, c))
    exact, others = exact + others[:MOST_COLORFUL], others[MOST_COLORFUL:]
    room: int = 256 - len(exact)
    strip = Image.new("RGB", (len(others), 1))
    strip.putdata(others)
    cut = strip.quantize(colors=room, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    flat: list[int] = (cut.getpalette() or [])[: 3 * room]
    return exact + [(flat[k], flat[k + 1], flat[k + 2]) for k in range(0, len(flat) - 2, 3)]


def shrink(im: Image.Image) -> Image.Image:
    """The picture with a palette, each pixel in the nearest color of it."""
    rgb = im.convert("RGB")
    counts: dict[Color, int] = {c: n for n, c in rgb.getcolors(maxcolors=1 << 24) or []}
    palette: list[Color] = palette_of(counts)
    place: dict[Color, int] = {c: n for n, c in reversed(list(enumerate(palette)))}
    for c in counts:
        if c not in place:
            place[c] = min(range(len(palette)), key=lambda n: sum((a - b) ** 2 for a, b in zip(c, palette[n], strict=True)))
    raw: bytes = rgb.tobytes()
    out = Image.frombytes("P", rgb.size, bytes(place[c] for c in zip(raw[::3], raw[1::3], raw[2::3], strict=True)))
    out.putpalette([v for c in palette for v in c])
    return out


def main(argv: list[str]) -> int:
    """Re-save each file in place."""
    for name in argv[1:]:
        path = Path(name)
        with Image.open(path) as im:
            small = shrink(im)
        small.save(path, optimize=True)
        print(f"{path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

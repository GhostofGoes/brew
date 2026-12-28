"""Save PNGs with a 256-color palette, to keep the set of pictures small.

    python shrink_pngs.py FILE.png ...

FUXA's and the kiosk's screens are flat colors and gray text, so a 256-color
palette (no dithering) looks the same and takes about a third of the bytes. The size
and every pixel's place are unchanged. A color that fills an area keeps its exact
value, however small the area is: a lit lamp or an alarm flag has few pixels in a
picture of gray text, and a plain median cut turned blue lamps gray and yellow flags
orange. Only the edges of the text and of the shapes share what is left of the
palette, the colorful ones first. The cm-viz pictures are 3D scenes and stay in full
color.
"""

from __future__ import annotations

import sys
from collections import Counter
from itertools import islice
from pathlib import Path

from PIL import Image

Color = tuple[int, int, int]
#: Palette entries for exact colors. The rest is for the edges.
EXACT: int = 192


def areas_of(pixels: list[Color], width: int) -> Counter[Color]:
    """How many 2x2 squares of one color each color has: an edge's shades have none."""
    squares = zip(pixels, islice(pixels, 1, None), islice(pixels, width, None), islice(pixels, width + 1, None), strict=False)
    return Counter(a for a, b, c, d in squares if a == b == c == d)


def palette_of(pixels: list[Color], width: int) -> list[Color]:
    """At most 256 colors: the ones that fill an area, the most used and the most
    colorful of the others, and a median cut of what is left."""
    counts: Counter[Color] = Counter(pixels)
    areas: Counter[Color] = areas_of(pixels, width)
    others: list[Color] = sorted(counts, key=lambda c: (-areas[c], -counts[c], c))
    if len(others) <= 256:
        return others
    filled: int = min(len(areas), EXACT)
    used: int = filled + (EXACT - filled) // 2
    exact, others = others[:used], others[used:]
    # Gray has no spread between its channels, and an alarm flag has nearly all there is.
    others.sort(key=lambda c: (-counts[c] * (max(c) - min(c)) ** 2, c))
    exact, others = exact + others[: EXACT - used], others[EXACT - used :]
    room: int = 256 - EXACT
    strip = Image.new("RGB", (len(others), 1))
    strip.putdata(others)
    cut = strip.quantize(colors=room, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    flat: list[int] = (cut.getpalette() or [])[: 3 * room]
    return exact + [(flat[k], flat[k + 1], flat[k + 2]) for k in range(0, len(flat) - 2, 3)]


def shrink(im: Image.Image) -> Image.Image:
    """The picture with a palette, each pixel in the nearest color of it."""
    rgb = im.convert("RGB")
    raw: bytes = rgb.tobytes()
    pixels: list[Color] = list(zip(raw[::3], raw[1::3], raw[2::3], strict=True))
    palette: list[Color] = palette_of(pixels, rgb.width)
    place: dict[Color, int] = {c: n for n, c in reversed(list(enumerate(palette)))}
    for c in set(pixels):
        if c not in place:
            place[c] = min(range(len(palette)), key=lambda n: sum((a - b) ** 2 for a, b in zip(c, palette[n], strict=True)))
    out = Image.frombytes("P", rgb.size, bytes(place[c] for c in pixels))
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

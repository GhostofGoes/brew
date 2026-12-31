#!/usr/bin/env python3
"""Write the game's media (small PNGs and the player model) with no library.

The game ships its own textures and player model so that it needs no other game
(minetest_game) and no media under another license. The output is
deterministic, so a rerun on an unchanged script leaves the committed files
unchanged:

    python luanti/tools/make_media.py
"""

from __future__ import annotations

import random
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

GAME: Path = Path(__file__).resolve().parents[1] / "game" / "cherrymountain" / "mods"
WORLD: Path = GAME / "cm_world" / "textures"
PLAYER: Path = GAME / "cm_player" / "textures"
MODEL: Path = GAME / "cm_player" / "models" / "cm_character.obj"
N: int = 16

Pixel = tuple[int, int, int, int]


def png(path: Path, w: int, h: int, px: Callable[[int, int], Pixel]) -> None:
    """Write an RGBA PNG; ``px(x, y)`` gives each pixel."""
    rows = b"".join(
        b"\x00" + b"".join(struct.pack("BBBB", *px(x, y)) for x in range(w)) for y in range(h)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )


def noisy(base: int, spread: int, seed: int) -> Callable[[int, int], Pixel]:
    rnd = random.Random(seed)
    grid = [[base + rnd.randint(-spread, spread) for _ in range(N)] for _ in range(N)]
    return lambda x, y: (grid[y][x], grid[y][x], grid[y][x], 255)


def tinted(rgb: tuple[int, int, int], spread: int, seed: int) -> Callable[[int, int], Pixel]:
    rnd = random.Random(seed)
    grid = [[rnd.randint(-spread, spread) for _ in range(N)] for _ in range(N)]

    def px(x: int, y: int) -> Pixel:
        d = grid[y][x]
        r, g, b = (max(0, min(255, c + d)) for c in rgb)
        return (r, g, b, 255)

    return px


def lamp(x: int, y: int) -> Pixel:
    edge = min(x, y, N - 1 - x, N - 1 - y)
    v = 150 if edge == 0 else 255 if edge >= 3 else 225
    return (v, v, v, 255)


def steel(x: int, y: int) -> Pixel:
    edge = min(x, y, N - 1 - x, N - 1 - y)
    v = 120 if edge == 0 else 150 + (x + y) % 3 * 6
    v += 18 if (x, y) in ((2, 2), (13, 2), (2, 13), (13, 13)) else 0
    return (v, v + 4, v + 10, 255)


def copper(x: int, y: int) -> Pixel:
    band = 18 if (x + y // 2) % 6 < 2 else 0
    return (200 + band // 2, 112 + band, 60 + band // 2, 255)


def glass(x: int, y: int) -> Pixel:
    edge = min(x, y, N - 1 - x, N - 1 - y)
    if edge == 0:
        return (210, 225, 235, 255)
    if x == y + 3 or x == y + 4:
        return (255, 255, 255, 70)
    return (200, 225, 240, 18)


def wall(x: int, y: int) -> Pixel:
    row = y // 4
    joint = y % 4 == 3 or (x + (row % 2) * 4) % 8 == 7
    v = 96 if joint else 132 + ((x * 7 + y * 13) % 5) * 3
    return (v, v, v + 4, 255)


def puff(x: int, y: int) -> Pixel:
    d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
    a = max(0, int(255 * (1 - d / 7.5)))
    return (240, 240, 240, a)


def character(x: int, y: int) -> Pixel:
    """Three bands the model's boxes pick from: trousers, a white shirt (the
    game multiplies it by each player's color), and skin."""
    if y < 6:
        return (52, 60, 82, 255)
    if y < 11:
        return (250, 250, 250, 255)
    return (224, 180, 140, 255)


#: The player model's boxes in mesh units (Luanti scales a mesh 10 units to the
#: block): min and max corners, and the band of cm_character.png that colors
#: the box (its v).
TROUSERS, SHIRT, SKIN = 0.81, 0.47, 0.16
BOXES: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = [
    ((-2.0, 0.0, -1.0), (-0.2, 7.0, 1.0), TROUSERS),
    ((0.2, 0.0, -1.0), (2.0, 7.0, 1.0), TROUSERS),
    ((-2.0, 7.0, -1.0), (2.0, 13.0, 1.0), SHIRT),
    ((-3.0, 7.5, -0.8), (-2.1, 13.0, 0.8), SHIRT),
    ((2.1, 7.5, -0.8), (3.0, 13.0, 0.8), SHIRT),
    ((-1.6, 13.2, -1.6), (1.6, 16.6, 1.6), SKIN),
    # Eyes on the front (+z) of the head, so others see which way you look.
    ((-1.0, 15.0, 1.6), (-0.4, 15.6, 1.75), TROUSERS),
    ((0.4, 15.0, 1.6), (1.0, 15.6, 1.75), TROUSERS),
]


def model(path: Path) -> None:
    """Write the boxes as one Wavefront OBJ: each face has its own normal, and
    every vertex of a box takes the color of its band."""
    lines = ["# CherryMountain player: written by luanti/tools/make_media.py"]
    lines += ["vn 1 0 0", "vn -1 0 0", "vn 0 1 0", "vn 0 -1 0", "vn 0 0 1", "vn 0 0 -1"]
    faces = [  # corner indexes (bit 0 = x max, 1 = y max, 2 = z max) and the normal
        ((1, 3, 7, 5), 1), ((0, 4, 6, 2), 2), ((2, 6, 7, 3), 3),
        ((0, 1, 5, 4), 4), ((4, 5, 7, 6), 5), ((0, 2, 3, 1), 6),
    ]
    v = 0
    for i, (lo, hi, band) in enumerate(BOXES):
        lines.append(f"vt 0.5 {band}")
        for c in range(8):
            x = hi[0] if c & 1 else lo[0]
            y = hi[1] if c & 2 else lo[1]
            z = hi[2] if c & 4 else lo[2]
            lines.append(f"v {x:g} {y:g} {z:g}")
        for idx, n in faces:
            lines.append("f " + " ".join(f"{v + k + 1}/{i + 1}/{n}" for k in idx))
        v += 8
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    png(WORLD / "cm_base.png", N, N, noisy(205, 10, 1))
    png(WORLD / "cm_floor.png", N, N, tinted((178, 172, 160), 8, 2))
    png(WORLD / "cm_dark.png", N, N, tinted((34, 30, 44), 6, 3))
    png(WORLD / "cm_wall.png", N, N, wall)
    png(WORLD / "cm_lamp.png", N, N, lamp)
    png(WORLD / "cm_steel.png", N, N, steel)
    png(WORLD / "cm_copper.png", N, N, copper)
    png(WORLD / "cm_glass.png", N, N, glass)
    png(WORLD / "cm_puff.png", N, N, puff)
    png(PLAYER / "cm_character.png", N, N, character)
    model(MODEL)


if __name__ == "__main__":
    main()

"""The keys of the tunnels: a pre-shared key for IPsec, a key pair for WireGuard.

Every key comes from one fixed text and the name of its tunnel. The generated
files are committed and `--check` generates them again, so the keys cannot be
random, and the two ends of a tunnel agree whichever file each end comes from.
Anyone can compute them: they are placeholders for a closed range, like
plantgen's WireGuard keys (plantgen/wgkeys.py).

`x25519` is the reference algorithm of RFC 7748, section 5, as in that file.
wangen imports no other tool of the repository, so it has its own.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Final

from wangen.model import Tunnel

SEED: Final[str] = "cherrymountain-wan"

_P: Final[int] = 2**255 - 19
_A24: Final[int] = 121665
_BASE_POINT: Final[bytes] = (9).to_bytes(32, "little")


def _clamp(scalar: bytes) -> bytes:
    raw = bytearray(scalar)
    raw[0] &= 248
    raw[31] = raw[31] & 127 | 64
    return bytes(raw)


def x25519(scalar: bytes, point: bytes) -> bytes:
    """RFC 7748 X25519(k, u) with the Montgomery ladder."""
    if len(scalar) != 32 or len(point) != 32:
        raise ValueError("X25519 takes inputs of 32 bytes")
    k = int.from_bytes(_clamp(scalar), "little")
    x1 = int.from_bytes(point, "little") & (2**255 - 1)
    x2, z2, x3, z3 = 1, 0, x1, 1
    for bit in reversed(range(255)):
        swap = (k >> bit) & 1
        if swap:
            x2, z2, x3, z3 = x3, z3, x2, z2
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a % _P, b * b % _P, d * a % _P, c * b % _P
        e = aa - bb
        x2, z2 = aa * bb % _P, e * (aa + _A24 * e) % _P
        x3, z3 = (da + cb) ** 2 % _P, x1 * (da - cb) ** 2 % _P
        if swap:
            x2, z2, x3, z3 = x3, z3, x2, z2
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, "little")


def _private_key(tunnel: Tunnel, side: str) -> bytes:
    """Clamped as `wg genkey` does it."""
    return _clamp(hashlib.sha256(f"{SEED}/{tunnel.name}/{side}".encode()).digest())


def wireguard(tunnel: Tunnel, side: str) -> tuple[str, str]:
    """(The private key of this side, the public key of the other side) in Base64. `side` is `hub` or `site`."""
    other = {"hub": "site", "site": "hub"}[side]
    keys = (_private_key(tunnel, side), x25519(_private_key(tunnel, other), _BASE_POINT))
    own, peer = (base64.b64encode(key).decode() for key in keys)
    return own, peer


def psk(tunnel: Tunnel) -> str:
    """The pre-shared key of an IPsec tunnel, the same at both ends."""
    return hashlib.sha256(f"{SEED}/{tunnel.name}".encode()).hexdigest()[:40]

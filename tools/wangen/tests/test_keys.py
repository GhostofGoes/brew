"""The keys of the tunnels: X25519 as RFC 7748 has it, and one pair for each end of a WireGuard tunnel."""

from __future__ import annotations

import base64
import shlex
from pathlib import Path

import pytest
import yaml

from wangen import keys, model, phenix


@pytest.fixture(autouse=True)
def _loaded():  # noqa: ANN202
    model.load()
    yield
    model.load()


@pytest.mark.parametrize(
    ("scalar", "point", "want"),
    [
        # RFC 7748, section 5.2.
        (
            "a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4",
            "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c",
            "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552",
        ),
        (
            "4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d",
            "e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493",
            "95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957",
        ),
        # Section 6.1: the public keys of Alice and of Bob, and their shared secret.
        (
            "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a",
            "0900000000000000000000000000000000000000000000000000000000000000",
            "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a",
        ),
        (
            "5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb",
            "0900000000000000000000000000000000000000000000000000000000000000",
            "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f",
        ),
        (
            "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a",
            "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f",
            "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742",
        ),
    ],
)
def test_x25519_gives_the_vectors_of_rfc_7748(scalar: str, point: str, want: str) -> None:
    assert keys.x25519(bytes.fromhex(scalar), bytes.fromhex(point)).hex() == want


def test_the_wan_variant_with_wireguard_has_the_keys_of_one_pair_at_both_ends(tmp_path: Path) -> None:
    """VyOS takes a key only as the Base64 of 32 bytes, and an interface without its private key fails the commit."""
    doc = yaml.safe_load(model.DEFAULT_PATH.read_text(encoding="utf-8"))
    doc["vpn"]["kind"] = model.WIREGUARD
    path = tmp_path / "wan.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    model.load(path)
    apps = {app["name"]: app for app in yaml.safe_load(phenix.render("scenario"))["spec"]["apps"]}
    found: dict[str, dict[tuple[str, str], bytes]] = {"private-key": {}, "public-key": {}}
    for host in apps["vrouter"]["hosts"]:
        for line in host["metadata"].get("config", []):
            words = shlex.split(line)
            if words[-2] in found:
                found[words[-2]][host["hostname"], words[3]] = base64.b64decode(words[-1], validate=True)
    private, public = found["private-key"], found["public-key"]
    assert set(private) == set(public)
    assert len(private) == 2 * len(model.TUNNELS) == len(set(private.values()))
    assert {len(key) for key in (*private.values(), *public.values())} == {32}
    for (router, interface), key in public.items():
        (far,) = [own for (other, name), own in private.items() if name == interface and other != router]
        assert key == keys.x25519(far, (9).to_bytes(32, "little")), (router, interface)

"""spikes/vyos-ipsec/ci.py: the commands of the upstream bug that it applies to a router.

The spike itself needs two VyOS routers (the Spikes workflow).
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from unittest import mock

SPIKE: Path = Path(__file__).resolve().parents[3] / "spikes" / "vyos-ipsec" / "ci.py"
#: What phenix of the branch brew renders between two VyOS routers.
BOOT: str = """\
set system host-name rtr-util
set vpn ipsec esp-group ESP-1W proposal 1 encryption aes256
set vpn ipsec esp-group ESP-1W proposal 1 hash sha256
set vpn ipsec ike-group IKE-1W key-exchange ikev2
set vpn ipsec ike-group IKE-1W proposal 1 dh-group 19
set vpn ipsec ike-group IKE-1W proposal 1 encryption aes256
set vpn ipsec ike-group IKE-1W proposal 1 hash sha256
"""


def test_the_upstream_bug_has_only_commands_that_vyos_knows() -> None:
    """The proposal of an ESP group has no dh-group in VyOS. The first command that VyOS
    refuses ends the script before the commit whose result the spike records."""
    with mock.patch.dict(sys.modules, {"vmlab": mock.MagicMock()}), mock.patch.object(sys, "path", list(sys.path)):
        upstream_bug = runpy.run_path(str(SPIKE))["upstream_bug"]
    assert upstream_bug(BOOT).splitlines() == [
        "delete vpn ipsec",
        "set vpn ipsec esp-group ESP-1W proposal 1 encryption aes256",
        "set vpn ipsec esp-group ESP-1W proposal 1 hash sha256",
        "set vpn ipsec ike-group IKE-1W key-exchange ikev2",
        "set vpn ipsec esp-group IKE-1W proposal 1 encryption aes256",
        "set vpn ipsec esp-group IKE-1W proposal 1 hash sha256",
    ]

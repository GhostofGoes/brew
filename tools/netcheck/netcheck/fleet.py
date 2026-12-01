"""The conduits that cross from one site to another (docs/multisite/PLANS.md 4.6).

The conduit matrix (``conduits``) is that of one site: both ends of a row are
hosts of one topology. A row here has its two ends at two sites. Each end is a
role, and a site's plant description says which host has it (``netcheck.site``):

- ``sensor``: the network sensor of a site that has one.
- ``malcolm``: the fleet's one Malcolm, at the site with the ``soc`` module.

A site rules its own part of a row, on the firewalls between its host and the
far side of its edge (``site.FleetPair``). The packet crosses the WAN in a
tunnel of the edge. A tunnel is no interface of the topology, so phenix binds
no ruleset to it. The edge has one ruleset for all of its tunnels
(``site.TUNNEL_SIDE``): ``sitegen`` writes its rules from the rows here, and
lines of the edge's ``config`` send each tunnel's packets to it (``wangen``).
So a row is ruled where it leaves a site and again where it enters the other,
and what no row names is dropped at the edge that it arrives at. At the head
office, that also stops a packet from one site to another.

No SoH test probes these rows: a site's scenario runs alone, and the far end
is not there.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from netcheck import conduits

Role = Literal["sensor", "malcolm"]

#: The ports of a sensor's three conduits. The scripts of phenix-injects/sensor
#: and Malcolm's settings name the same ones (tests/test_fleet_conduits.py).
LOGSTASH_PORT: int = 5044
OPENSEARCH_PORT: int = 9200
VIEWER_PORT: int = 8005


class FleetConduit(BaseModel):
    """One row: every host of the role ``src`` to every host of the role
    ``dst`` at another site."""

    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    src: Role
    dst: Role
    services: tuple[conduits.Service, ...]


FLEET_CONDUITS: tuple[FleetConduit, ...] = (
    FleetConduit(
        id="fleet-sensor-logs",
        text="A site's sensor sends its Zeek and Suricata logs to Malcolm's Logstash "
        "(Filebeat, TLS with a client certificate)",
        src="sensor",
        dst="malcolm",
        services=conduits.tcp(LOGSTASH_PORT),
    ),
    FleetConduit(
        id="fleet-sensor-sessions",
        text="A site's sensor writes its Arkime sessions to Malcolm's OpenSearch "
        "(HTTPS through nginx, the account `sensor`)",
        src="sensor",
        dst="malcolm",
        services=conduits.tcp(OPENSEARCH_PORT),
    ),
    FleetConduit(
        id="fleet-sensor-pcap",
        text="Malcolm's Arkime asks a sensor's Arkime viewer for the packets of a session "
        "(HTTPS, signed with the secret that the two share)",
        src="malcolm",
        dst="sensor",
        services=conduits.tcp(VIEWER_PORT),
    ),
)

SERVICES: tuple[conduits.Service, ...] = tuple(
    dict.fromkeys(service for row in FLEET_CONDUITS for service in row.services)
)

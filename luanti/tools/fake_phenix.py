#!/usr/bin/env python3
"""A stand-in for the two phenix API calls the Luanti world and cm-luanti.sh make.

    GET /api/v1/experiments                            -> {"experiments": [{"name", "running"}]}
    GET /api/v1/experiments/{exp}/vms/{vm}/forwards    -> {"listeners": [...]}

A listener has the fields of phenix's ``forwardtypes.Listener`` (the fork's branch
``brew``, src/go/web/forward/forwardtypes/types.go). ``clusterHost`` and
``clusterPort`` are where minimega listens for sim-ctl's guest ports 8090
(cm-viz) and 8081 (the event API). ``srcPort`` is the first number of the
autotunnel entry in topology-core.yml, the port that phenix-tunneler takes on a
user's computer. Nothing listens on it on the phenix host, and nothing does here,
so a world that reads it gets no data. The port of the event API is the constant
of cherrymountain_sim, so the smoke test fails when the world looks for another
one.

``--dead-for`` starts with a cm-viz port where nothing listens and an event API
that waits for its VM, then lists the real ones, so a test can see the world find
them.

    python fake_phenix.py --port 3900 --viz 8190 --events 8180 --dead-for 20
"""

from __future__ import annotations

import argparse
import json
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from cherrymountain_sim.simctl import DEFAULT_PORT


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=3000)
    ap.add_argument("--experiment", default="cherrymountain-lite")
    ap.add_argument("--token", default="", help="answer only a request that has this API token")
    ap.add_argument("--vm", default="sim-ctl")
    ap.add_argument("--viz", type=int, required=True, help="host port of cm-viz")
    ap.add_argument("--events", type=int, required=True, help="host port of the event API")
    ap.add_argument("--dead-for", type=float, default=0.0, help="seconds to list a dead cm-viz port first")
    ap.add_argument("--dead-port", type=int, default=1, help="the dead port")
    args = ap.parse_args()
    t0 = time.monotonic()

    def listener(src: int, dst: int, port: int | None) -> dict[str, object]:
        """One forward; ``port`` None is a tunnel that phenix has not opened yet."""
        doc: dict[str, object] = {
            "exp": args.experiment, "vm": args.vm, "srcPort": src, "dstHost": "127.0.0.1", "dstPort": dst,
            "owner": "bot", "status": "waiting" if port is None else "active", "auto": True,
        }  # fmt: skip
        if port is not None:
            # minimega's name for this host, as its container has it.
            doc |= {"clusterHost": f"{socket.gethostname()}-minimega", "clusterPort": port}
        return doc

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _reply(self, code: int, doc: object) -> None:
            body = json.dumps(doc).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?")[0].rstrip("/")
            # The one header phenix reads (src/go/web/middleware/auth.go); it ignores Authorization.
            if args.token and self.headers.get("X-phenix-auth-token") != f"Bearer {args.token}":
                self._reply(401, {"message": "unauthorized"})
                return
            if path == "/api/v1/experiments":
                self._reply(200, {"experiments": [{"name": args.experiment, "running": True}]})
            elif path == f"/api/v1/experiments/{args.experiment}/vms/{args.vm}/forwards":
                dead = time.monotonic() - t0 < args.dead_for
                viz = listener(18090, 8090, args.dead_port if dead else args.viz)
                events = listener(18080, DEFAULT_PORT, None if dead else args.events)
                self._reply(200, {"listeners": [viz, events]})
            else:
                self._reply(404, {"error": "not found"})

    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

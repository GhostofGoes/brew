#!/usr/bin/env python3
"""A stand-in for the two phenix API calls the Luanti world and cm-luanti.sh make.

    GET /api/v1/experiments                           -> {"experiments": [{"name", "running"}]}
    GET /api/v1/experiments/{exp}/vms/sim-ctl/forwards -> {"listeners": [{"srcPort", "dstHost", "dstPort", ...}]}

The forwards point sim-ctl's guest ports 8090 (cm-viz) and 8081 (the event API)
at host ports, as phenix's autotunnel does. The port of the event API is the
constant of cherrymountain_sim, so the smoke test fails when the world looks for
another one. ``--dead-for`` first lists a port where nothing listens for cm-viz,
then the real one, the way a tunnel moves when sim-ctl restarts, so a test can
see the world find the new port.

    python fake_phenix.py --port 3900 --viz 8190 --events 8180 --dead-for 20
"""

from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from cherrymountain_sim.simctl import DEFAULT_PORT


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=3000)
    ap.add_argument("--experiment", default="cherrymountain-lite")
    ap.add_argument("--viz", type=int, required=True, help="host port of cm-viz")
    ap.add_argument("--events", type=int, required=True, help="host port of the event API")
    ap.add_argument("--dead-for", type=float, default=0.0, help="seconds to list a dead cm-viz port first")
    ap.add_argument("--dead-port", type=int, default=1, help="the dead port")
    args = ap.parse_args()
    t0 = time.monotonic()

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
            if path == "/api/v1/experiments":
                self._reply(200, {"experiments": [{"name": args.experiment, "running": True}]})
            elif path == f"/api/v1/experiments/{args.experiment}/vms/sim-ctl/forwards":
                viz = args.dead_port if time.monotonic() - t0 < args.dead_for else args.viz
                listeners = [
                    {"exp": args.experiment, "vm": "sim-ctl", "srcPort": viz, "dstHost": "127.0.0.1", "dstPort": 8090, "owner": ""},
                    {"exp": args.experiment, "vm": "sim-ctl", "srcPort": args.events, "dstHost": "127.0.0.1", "dstPort": DEFAULT_PORT, "owner": ""},
                ]
                self._reply(200, {"listeners": listeners})
            else:
                self._reply(404, {"error": "not found"})

    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

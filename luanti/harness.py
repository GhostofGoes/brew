"""Offline harness: cm-viz on the offline federation, plus a stand-in for sim-ctl's event API.

It runs cm-viz unchanged (its ``LocalSource``, the page, ``/frame.json`` and ``/ws``
on 127.0.0.1:8090) and serves the event API of sim-ctl (sim/README.md) on
127.0.0.1:8081, so the Luanti world talks to the harness exactly as it talks to
sim-ctl in the range. An event goes through sim-ctl's own validation
(``EventRequest``) and into the offline federation's federate that owns it:

    POST /api/v1/events {"event": "purge-fans", "action": "on"} -> 202 {"accepted": true, ...}
    GET  /api/v1/events                                         -> 200 {"events": [...]}

Use it for development, demos away from a range, and the smoke test
(tools/smoke_test.py).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import queue
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from cherrymountain_sim.simctl import DEFAULT_PORT, EVENT_TARGETS, EventRequest
from cherrymountain_viz.scenarios import SCENARIOS, Step
from cherrymountain_viz.server import run
from cherrymountain_viz.sources import LocalSource
from pydantic import ValidationError

LOG: logging.Logger = logging.getLogger("luanti-harness")
#: Largest request body accepted, bytes (sim-ctl's limit).
MAX_BODY: int = 16 * 1024


class HarnessSource(LocalSource):
    """cm-viz's ``LocalSource``, with steps that other threads hand over.

    Only the federation thread touches ``steps``: the event API puts a step in a
    queue, and ``advance_to`` moves the queue into ``steps`` before it steps.
    """

    def __init__(
        self,
        config: Path,
        *,
        speed: float = 1.0,
        scenario: str = "none",
        fast_forward_s: float = 0.0,
    ) -> None:
        # Before LocalSource.__init__, which may already advance (fast forward).
        self.pending: queue.SimpleQueue[Step] = queue.SimpleQueue()
        super().__init__(config, speed=speed, scenario=scenario, fast_forward_s=fast_forward_s)

    def add_step(self, step: Step) -> None:
        """Apply ``step`` at the federation thread's next advance (thread-safe)."""
        self.pending.put(step)

    def advance_to(self, t_s: float) -> None:
        new: list[Step] = []
        while True:
            try:
                new.append(self.pending.get_nowait())
            except queue.Empty:
                break
        if new:
            self.steps = sorted([*self.steps, *new], key=lambda s: s.at_s)
        super().advance_to(t_s)


class EventApi:
    """The parts of sim-ctl's event API that the world uses."""

    def __init__(self, source: HarnessSource) -> None:
        self.source: HarnessSource = source
        self.events: list[dict[str, object]] = []
        self.lock: threading.Lock = threading.Lock()

    def accept(self, req: EventRequest) -> dict[str, object]:
        """Queue the event for the federate that owns it, as sim-ctl forwards it."""
        target: str = EVENT_TARGETS[req.event]
        event_id: str = uuid.uuid4().hex[:12]
        step: Step = Step(
            at_s=self.source.fed.t,
            kind="event",
            federate=target,
            payload={"type": req.event, "params": req.params, "id": event_id},
            note=f"event api: {req.event}",
        )
        self.source.add_step(step)
        entry: dict[str, object] = {
            "id": event_id,
            "event": req.event,
            "params": req.params,
            "target": target,
            "received": f"{self.source.fed.t:.0f}",
        }
        with self.lock:
            self.events.append(entry)
        LOG.info("event %s %s -> %s at t=%.0f", req.event, req.params, target, self.source.fed.t)
        return {"accepted": True, **entry}

    def serve(self, port: int) -> ThreadingHTTPServer:
        api: EventApi = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def _reply(self, code: int, doc: object) -> None:
                body: bytes = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path: str = self.path.split("?")[0].rstrip("/")
                if path == "/api/v1/events":
                    with api.lock:
                        self._reply(200, {"events": list(api.events)})
                elif path == "/api/v1/health":
                    self._reply(200, {"status": "ok", "variant": "harness"})
                else:
                    self._reply(404, {"error": "not found"})

            def do_POST(self) -> None:
                if self.path.split("?")[0].rstrip("/") not in ("/api/v1/events", "/events"):
                    self._reply(404, {"error": "not found"})
                    return
                size: int = int(self.headers.get("Content-Length", "0") or 0)
                if size > MAX_BODY:
                    self._reply(413, {"error": "body too large"})
                    return
                try:
                    req: EventRequest = EventRequest.model_validate_json(self.rfile.read(size) or b"{}")
                except ValidationError as exc:
                    self._reply(400, {"error": "; ".join(e["msg"] for e in exc.errors())})
                    return
                self._reply(202, api.accept(req))

        httpd: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--helics", type=Path, required=True, help="topology/plant/generated/<variant>/helics.json")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default="none")
    ap.add_argument("--speed", type=float, default=5.0)
    ap.add_argument("--fast-forward", type=float, default=0.0)
    ap.add_argument("--port", type=int, default=8090, help="cm-viz (the world's frame_url)")
    ap.add_argument("--events-port", type=int, default=DEFAULT_PORT, help="the event API (the world's events_url)")
    args = ap.parse_args()
    logging.basicConfig(level="INFO", format="%(asctime)s %(name)s %(message)s")
    source = HarnessSource(
        args.helics, speed=args.speed, scenario=args.scenario, fast_forward_s=args.fast_forward
    )
    source.start()
    EventApi(source).serve(args.events_port)
    asyncio.run(run(source, "127.0.0.1", args.port, 2.0))


if __name__ == "__main__":
    main()

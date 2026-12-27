"""cm-historian-provision against a stand-in InfluxDB that is still starting."""

from __future__ import annotations

import json
import os
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

SCRIPT: Path = (
    Path(__file__).parents[1] / "templates" / "scripts" / "cm-historian-provision"
)

#: `influx ping` asks /health; the buckets do not exist yet; the rest only succeeds.
INFLUX_STUB = """#!/bin/bash
echo "$*" >> "$INFLUX_CALLS"
case "$1 $2" in
  "ping "*) exec curl -fsS -o /dev/null "${INFLUX_HOST}/health" ;;
  "bucket list") exit 1 ;;
esac
"""


class Starting(ThreadingHTTPServer):
    """InfluxDB 2.10: /health answers at once, everything else 503 until it is up."""

    refusals: int = 3
    setup: list[dict[str, Any]]


class Handler(BaseHTTPRequestHandler):
    server: Starting  # ty: ignore[incompatible-mutable-override]  # no other server has it

    def do_GET(self) -> None:
        if self.path == "/health":
            self.answer(200, {"status": "pass"})
        elif self.server.refusals > 0:
            self.server.refusals -= 1
            self.answer(503, {"code": "unavailable"})
        else:
            self.answer(200, {"allowed": not self.server.setup})

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.setup.append(json.loads(body))
        self.answer(201, {})

    def answer(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


@pytest.fixture
def influxdb() -> Iterator[Starting]:
    server = Starting(("127.0.0.1", 0), Handler)
    server.setup = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_the_first_setup_waits_until_influxdb_is_up(
    influxdb: Starting, tmp_path: Path
) -> None:
    script = tmp_path / "cm-historian-provision"
    script.write_text(
        SCRIPT.read_text().replace("STATE=/var/lib/cm-historian", f"STATE={tmp_path}")
    )
    for name, text in {"influx": INFLUX_STUB, "sleep": "#!/bin/sh\n"}.items():
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    calls = tmp_path / "calls"
    done = subprocess.run(
        ["bash", str(script)],
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "INFLUX_CALLS": str(calls),
            "INFLUX_HOST": f"http://127.0.0.1:{influxdb.server_port}",
            "INFLUX_ORG": "cm",
            "INFLUX_TOKEN": "token",
            "INFLUX_PASSWORD": "password",
            "INFLUX_BUCKETS": "scada packtags",
            "INFLUX_RETENTION": "720h",
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert [s["bucket"] for s in influxdb.setup] == ["scada"]
    assert influxdb.setup[0]["retentionPeriodSeconds"] == 720 * 3600
    # InfluxDB makes up a token when it gets none, and FUXA, Telegraf, and Grafana have this one.
    assert influxdb.setup[0]["token"] == "token"
    assert "bucket create --name packtags --retention 720h" in calls.read_text()
    assert (tmp_path / "provisioned").exists()

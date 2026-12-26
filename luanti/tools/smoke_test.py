#!/usr/bin/env python3
"""Headless smoke test of the Luanti world: the server, the game, the feed, the console.

No client and no display. The offline harness (luanti/harness.py) stands in for
sim-ctl, a fake phenix (tools/fake_phenix.py) lists sim-ctl's tunnels, and the
server runs the game with the same settings cm-luanti.sh gives it. The mod
writes cm_world_status.json after each frame; this script reads it.

    python luanti/tools/smoke_test.py --engine image --image cm-luanti:dev   # the container image
    python luanti/tools/smoke_test.py --engine local                         # luantiserver on PATH

Checks:
  1. the static scenes build, and frames arrive once the world has found
     cm-viz's tunnel (the fake phenix first lists a dead port, as after a
     sim-ctl restart)
  2. the co2-attack scenario reaches CO2 tier 1 in the world
  3. a console press (autopress fans-on, the button's own handler) reaches the
     event API as purge-fans, and the fans run although the attacker keeps
     writing them off
  4. an action off the console (autopress nope) is refused and logged, and
     never reaches the event API
  5. the spunding-fault button's event passes sim-ctl's validation
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE: Path = Path(__file__).resolve().parent
LUANTI: Path = HERE.parent
GAME: Path = LUANTI / "game" / "cherrymountain"
HELICS: Path = LUANTI.parent / "topology" / "plant" / "generated" / "full" / "helics.json"
CONTAINER: str = "cm-luanti-smoke"


def free_port(kind: int = socket.SOCK_STREAM) -> int:
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Run:
    def __init__(self, engine: str, image: str, speed: float) -> None:
        self.engine, self.image, self.speed = engine, image, speed
        self.tmp: Path = Path(tempfile.mkdtemp(prefix="cm-luanti-smoke-"))
        self.data: Path = self.tmp / "data"
        self.data.mkdir()
        self.view, self.events, self.phenix = free_port(), free_port(), free_port()
        self.game_port: int = free_port(socket.SOCK_DGRAM)
        self.procs: list[subprocess.Popen[bytes]] = []
        self.logs: dict[str, Path] = {}

    def spawn(self, name: str, argv: list[str], env: dict[str, str] | None = None) -> None:
        self.logs[name] = self.tmp / f"{name}.log"
        out = self.logs[name].open("wb")
        self.procs.append(subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, env=env))

    @property
    def world(self) -> Path:
        return self.data / "world"

    def status(self) -> dict[str, Any]:
        try:
            return json.loads((self.world / "cm_world_status.json").read_text())
        except (OSError, ValueError):
            return {}

    def server_log(self) -> str:
        if self.engine == "image":
            done = subprocess.run(["docker", "logs", CONTAINER], capture_output=True, check=False)
            return (done.stdout + done.stderr).decode(errors="replace")
        return self.logs["server"].read_text(errors="replace") if "server" in self.logs else ""

    def events_seen(self) -> list[dict[str, Any]]:
        url = f"http://127.0.0.1:{self.events}/api/v1/events"
        with urllib.request.urlopen(url, timeout=3) as resp:
            return list(json.loads(resp.read())["events"])

    def wait(self, pred: Callable[[dict[str, Any]], bool], timeout: float, what: str) -> dict[str, Any]:
        t0 = time.time()
        while time.time() - t0 < timeout:
            s = self.status()
            if s and pred(s):
                print(f"  ok   {what} after {time.time() - t0:.0f} s (frame {s.get('seq')})")
                return s
            time.sleep(1)
        raise AssertionError(f"timed out after {timeout:.0f} s: {what}; last status {json.dumps(self.status())[:500]}")

    def start(self) -> None:
        py = sys.executable
        self.spawn("harness", [py, str(LUANTI / "harness.py"), "--helics", str(HELICS), "--scenario", "co2-attack",
                               "--speed", str(self.speed), "--port", str(self.view), "--events-port", str(self.events)])
        self.spawn("phenix", [py, str(HERE / "fake_phenix.py"), "--port", str(self.phenix), "--viz", str(self.view),
                              "--events", str(self.events), "--dead-for", "12"])
        settings = {
            "CM_PASSWORD": "smoke-test",
            "CM_PORT": str(self.game_port),
            "CM_PHENIX_URL": f"http://127.0.0.1:{self.phenix}",
            "CM_EXPERIMENT": "cherrymountain-lite",
            "CM_ADMIN": "smokeadmin",
            "CM_ADMIN_PASSWORD": "smoke-admin",
            "CM_EXTRA_CONF": "cm_world.autopress = nope@20,fans-on@60,spunding-fault@65",
        }
        if self.engine == "image":
            # The entry point runs the server as uid 911; let it write the data directory.
            self.data.chmod(0o777)
            subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True, check=False)
            argv = ["docker", "run", "--rm", "--name", CONTAINER, "--network", "host", "-v", f"{self.data}:/data"]
            for k, v in settings.items():
                argv += ["-e", f"{k}={v}"]
            self.spawn("server", [*argv, self.image])
            return
        # local: the image's entry point, with this host's luantiserver (or minetestserver).
        server = shutil.which("luantiserver") or shutil.which("minetestserver") or "/usr/games/minetestserver"
        games = self.tmp / "games"
        games.mkdir()
        shutil.copytree(GAME, games / "cherrymountain")
        env = {**os.environ, **settings, "CM_DATA": str(self.data), "LUANTI_GAME_PATH": str(games),
               "MINETEST_GAME_PATH": str(games),
               "MINETEST_SUBGAME_PATH": str(games), "CM_SERVER_BIN": server}
        self.spawn("server", ["bash", str(LUANTI / "container" / "entrypoint.sh")], env=env)

    def stop(self) -> None:
        if self.engine == "image":
            subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True, check=False)
        for p in self.procs:
            p.terminate()
        for p in self.procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def check(run: Run) -> None:
    t0 = time.time()
    s = run.wait(lambda s: s.get("seq", 0) > 0, 90, "scenes built; frames arrive through the moved tunnel")
    first = s["seq"]
    run.wait(lambda s: s["seq"] > first + 5, 30, "frames keep arriving")
    s = run.wait(lambda s: s["cellar"]["tier"] != "ok" and s["cellar"]["layer_blocks"] >= 1, 120,
                 "co2-attack reaches tier 1 in the world")
    print(f"       {s['cellar']['avg_ppm']:.0f} ppm, layer {s['cellar']['layer_blocks']} blocks,"
          f" {s['cellar']['gas_cells']} gas cells, frame applied in {s['apply_ms']:.1f} ms")
    run.wait(lambda s: any(c.get("action") == "fans-on" and c.get("ok") for c in (s.get("controls") or [])), 120,
             "the console's fans-on reaches the event API (202)")
    run.wait(lambda s: s["cellar"]["fans_running"], 60, "the purge fans run although the attacker writes them off")
    events = run.events_seen()
    kinds = [(e["event"], e["params"].get("action"), e["params"].get("source")) for e in events]
    assert ("purge-fans", "on", "luanti:autopress") in kinds, kinds
    assert all(e["event"] in ("purge-fans", "spunding-fault") for e in events), kinds
    print(f"  ok   the event API saw only console events: {kinds}")
    run.wait(lambda s: any(c.get("action") == "spunding-fault" and c.get("ok") for c in (s.get("controls") or [])), 30,
             "the spunding-fault button's event passes sim-ctl's validation")
    log = run.server_log()
    assert "CONTROL REFUSED: nope" in log, "the refused action was not logged"
    s = run.status() or {}
    assert any(c.get("action") == "nope" and c.get("code") == "unknown" for c in (s.get("controls") or [])), \
        "the refused action is not in the console's history"
    print("  ok   the action off the console was refused, logged, and kept in the history")
    assert "the admin smokeadmin has a password of its own" in log, "the admin's own password was not set"
    print("  ok   the admin got a password of its own, not the join password")
    assert "cm-viz is at http://127.0.0.1:1/" in log and f"cm-viz is at http://127.0.0.1:{run.view}/" in log, \
        "the world did not follow cm-viz's tunnel to its new port"
    print("  ok   the world followed cm-viz's tunnel from the dead port to the live one")
    built = [ln for ln in log.splitlines() if "static scenes built" in ln]
    version = re.search(r"\b(5\.\d+\.\d+)\b", log)
    print(f"  info {built[-1].split('cm_world: ')[-1] if built else 'no build line'};"
          f" server {version.group(1) if version else '?'}; total {time.time() - t0:.0f} s")


def check_entrypoint() -> None:
    """The entry point refuses settings that would open the admin's name or the conf."""
    entry = LUANTI / "container" / "entrypoint.sh"
    with tempfile.TemporaryDirectory() as tmp:
        base = {"PATH": os.environ["PATH"], "CM_DATA": tmp, "CM_SERVER_BIN": "/bin/true"}
        cases = {
            "an admin without its own password": {"CM_PASSWORD": "x", "CM_ADMIN": "boss"},
            "a line break in a value": {"CM_PASSWORD": "x\nname = boss"},
        }
        for what, env in cases.items():
            done = subprocess.run(["bash", str(entry)], env={**base, **env}, capture_output=True, check=False)
            assert done.returncode == 64, f"the entry point took {what}: {done.stderr!r}"
            print(f"  ok   the entry point refuses {what}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", choices=("image", "local"), default="image")
    ap.add_argument("--image", default="cm-luanti:dev")
    ap.add_argument("--speed", type=float, default=10.0)
    ap.add_argument("--keep", type=Path, help="copy the logs and the last status here")
    args = ap.parse_args()
    run = Run(args.engine, args.image, args.speed)
    print(f"engine {args.engine} ({args.image if args.engine == 'image' else 'luantiserver on PATH'}); work dir {run.tmp}")
    failed = False
    try:
        check_entrypoint()
        run.start()
        check(run)
    except AssertionError as exc:
        failed = True
        print(f"  FAIL {exc}")
        print(run.server_log()[-4000:])
    finally:
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            (args.keep / "server.log").write_text(run.server_log())
            for name, path in run.logs.items():
                if name != "server" and path.exists():
                    shutil.copy(path, args.keep / path.name)
            (args.keep / "status.json").write_text(json.dumps(run.status(), indent=1))
        run.stop()
    print("FAILED" if failed else "PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

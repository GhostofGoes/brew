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
  6. the labels are all still there after a minute with nobody near them
  7. a guest gets no console, no view switch, and no digging, also under the name
     of the test hook ("autopress"); /cmunlock opens the console with the right
     word only; and sim-ctl's validation takes the event of every button
  8. when cm-viz marks its frame stale, the world says so, and when cm-viz is
     gone, it says that
  9. a frame from a site without a power system draws
 10. with no HMI values in the frame, as in the range today, the world refuses
     the operator view, which would be the truth under another name
 11. cm-luanti.sh (with --engine image): no start without phenix's token, a start
     that ends live, the same options at the next start, an error when the server
     cannot start, and a reset that leaves nothing

No client joins, so the test does not see what a player sees. Join with a client
after a change to the scenes, the HUD, or the tour.

A small server stands between the world and cm-viz (class Relay), so the test can
change what the world gets.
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
import threading
import time
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from cherrymountain_sim.simctl import EventRequest

HERE: Path = Path(__file__).resolve().parent
LUANTI: Path = HERE.parent
GAME: Path = LUANTI / "game" / "cherrymountain"
HELICS: Path = LUANTI.parent / "topology" / "plant" / "generated" / "full" / "helics.json"
CONTAINER: str = "cm-luanti-smoke"
TOKEN: str = "smoke-token"
#: What smoke_probe.lua must log, whatever the plant does.
PROBES: tuple[str, ...] = (
    "http_handle_hidden=true",
    "guest_press=refused",
    "press_by_a_player_named_autopress=refused",
    "guest_view=refused",
    "guest_dig=refused",
    "unlock_with_a_wrong_word=refused",
    "unlock_with_the_word=allowed",
    "hud=drawn",
)
#: By default the engine drops a map block 29 s after the last player leaves it. At
#: this time after the start (s), every label that would vanish has vanished.
UNLOADED_S: float = 45.0


def free_port(kind: int = socket.SOCK_STREAM) -> int:
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Relay:
    """cm-viz's /frame.json, passed on as it is or changed by ``change``."""

    def __init__(self, viz: int) -> None:
        self.url: str = f"http://127.0.0.1:{viz}/frame.json"
        self.change: Callable[[dict[str, Any]], dict[str, Any]] | None = None
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                try:
                    with urllib.request.urlopen(relay.url, timeout=2) as resp:
                        body: bytes = resp.read()
                    if relay.change is not None:
                        body = json.dumps(relay.change(json.loads(body))).encode()
                except (OSError, ValueError):
                    self.send_error(502)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port: int = int(self.httpd.server_address[1])
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


class Run:
    def __init__(self, engine: str, image: str, speed: float) -> None:
        self.engine, self.image, self.speed = engine, image, speed
        self.tmp: Path = Path(tempfile.mkdtemp(prefix="cm-luanti-smoke-"))
        self.data: Path = self.tmp / "data"
        self.data.mkdir()
        self.view, self.events, self.phenix = free_port(), free_port(), free_port()
        self.game_port: int = free_port(socket.SOCK_DGRAM)
        self.relay: Relay = Relay(self.view)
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

    def feed(self) -> str:
        """The line that ``cm-luanti.sh status`` prints."""
        try:
            return (self.world / "cm_world_feed.txt").read_text().strip()
        except OSError:
            return ""

    def wait_feed(self, start: str, timeout: float) -> str:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.feed().startswith(start):
                return self.feed()
            time.sleep(0.5)
        raise AssertionError(f"timed out after {timeout:.0f} s: the feed is {self.feed()!r}, not {start!r}")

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
        self.spawn("phenix", [py, str(HERE / "fake_phenix.py"), "--port", str(self.phenix), "--viz", str(self.relay.port),
                              "--events", str(self.events), "--dead-for", "12", "--token", TOKEN])
        probe = self.world / "worldmods" / "smoke_probe"
        probe.mkdir(parents=True)
        shutil.copy(HERE / "smoke_probe.lua", probe / "init.lua")
        (probe / "mod.conf").write_text("name = smoke_probe\ndepends = cm_world\n")
        # What an earlier run left must not look like this one's.
        (self.world / "cm_world_feed.txt").write_text("live; frame 99999\n")
        (self.world / "cm_world_status.json").write_text('{"seq": 99999}')
        settings = {
            "CM_PASSWORD": "smoke-test",
            "CM_PORT": str(self.game_port),
            "CM_PHENIX_URL": f"http://127.0.0.1:{self.phenix}",
            "CM_PHENIX_TOKEN": TOKEN,
            "CM_EXPERIMENT": "cherrymountain-lite",
            "CM_ADMIN": "smokeadmin",
            "CM_ADMIN_PASSWORD": "smoke-admin",
            "CM_CONTROL": "privileged",
            "CM_CONTROL_PASSWORD": "smoke-word",
            "CM_EXTRA_CONF": "cm_world.autopress = nope@20,fans-on@60,spunding-fault@65",
        }
        if self.engine == "image":
            # The entry point runs the server as uid 911; let it write the data directory.
            for path in (self.data, self.world):
                path.chmod(0o777)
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
    s = run.wait(lambda s: 0 < s.get("seq", 0) < 99999, 90, "scenes built; frames arrive through the moved tunnel")
    first = s["seq"]
    run.wait(lambda s: s["seq"] > first + 5, 30, "frames keep arriving")
    s = run.wait(lambda s: s["cellar"]["tier"] != "ok" and s["cellar"]["layer_blocks"] >= 1, 120,
                 "co2-attack reaches tier 1 in the world")
    print(f"       {s['cellar']['avg_ppm']:.0f} ppm, layer {s['cellar']['layer_blocks']} blocks,"
          f" {s['cellar']['gas_cells']} gas cells, frame applied in {s['apply_ms']:.1f} ms")
    if run.engine == "image":
        check_launcher(run)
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
    assert "cm-viz is at http://127.0.0.1:1/" in log and f"cm-viz is at http://127.0.0.1:{run.relay.port}/" in log, \
        "the world did not follow cm-viz's tunnel to its new port"
    print("  ok   the world followed cm-viz's tunnel from the dead port to the live one")
    for want in PROBES:
        assert f"SMOKE {want}" in log, f"the probe did not log {want}"
    print(f"  ok   from inside: {', '.join(PROBES)}")
    towers = re.search(r"SMOKE towers=built:(\d+) missing:(\d+)", log)
    assert towers and int(towers[1]) > 30 and towers[2] == "0", f"the topology is not there: {towers and towers[0]}"
    buttons = [json.loads(doc) for doc in re.findall(r"SMOKE event=(\{.*\})", log)]
    assert len(buttons) >= 8, f"the console has {len(buttons)} buttons"
    for event in buttons:
        EventRequest.model_validate(event)
    print(f"  ok   {towers[1]} towers stand, and sim-ctl's validation takes the events of all {len(buttons)} buttons")
    time.sleep(max(0.0, UNLOADED_S - (time.time() - t0)))
    s = run.status()
    assert s["labels"]["made"] > 50 and s["labels"]["alive"] == s["labels"]["made"], f"labels are gone: {s['labels']}"
    print(f"  ok   all {s['labels']['alive']} labels are there {time.time() - t0:.0f} s after the start, with nobody near")
    rings = re.findall(r"SMOKE ring=in_wall:(\d+) left_in_room:(\d+)", run.server_log())
    assert any(int(in_wall) for in_wall, _ in rings), "the HMI's layer never showed in the walls"
    assert not any(int(left) for _, left in rings), f"the ring left blocks in the room: {rings}"
    print("  ok   the ring of the HMI's layer is in the walls and leaves nothing in the room")
    check_feed_states(run)
    log = run.server_log()
    assert "cm_world: frame" not in log, "the world could not draw a frame"
    built = [ln for ln in log.splitlines() if "static scenes built" in ln]
    version = re.search(r"\b(5\.\d+\.\d+)\b", log)
    print(f"  info {built[-1].split('cm_world: ')[-1] if built else 'no build line'};"
          f" server {version.group(1) if version else '?'}; total {time.time() - t0:.0f} s")


def check_launcher(run: Run) -> None:
    """``cm-luanti.sh`` from start to reset, next to the server under test."""
    name = f"{CONTAINER}-up"
    port, taken = free_port(socket.SOCK_DGRAM), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    taken.bind(("0.0.0.0", 0))
    env = {**os.environ, "CM_LUANTI_NAME": name, "CM_LUANTI_STATE": str(run.tmp / "state"),
           "CM_PHENIX_URL": f"http://127.0.0.1:{run.phenix}/", "CM_PHENIX_TOKEN": TOKEN}

    def cm_luanti(*args: str, ok: bool = True, **extra: str) -> str:
        done = subprocess.run(["bash", str(LUANTI / "cm-luanti.sh"), *args], env={**env, **extra},
                              capture_output=True, text=True, check=False)
        out = done.stdout + done.stderr
        assert (done.returncode == 0) is ok, f"cm-luanti.sh {' '.join(args)} exits {done.returncode}: {out[-1500:]}"
        return out

    up = ("up", "--image", run.image, "--no-pull")
    try:
        assert "does not answer" in cm_luanti(*up, ok=False, CM_PHENIX_TOKEN="")
        out = cm_luanti(*up, "--port", str(port), "--control", "privileged", "--admin", "boss")
        assert "the world is live" in out and f"Port: {port}" in out, out
        assert "feed: live; frame " in cm_luanti("status")
        out = cm_luanti(*up)
        assert "console: privileged; admin: boss" in out and f"Port: {port}" in out, out
        assert "did not start" in cm_luanti(*up, "--port", str(taken.getsockname()[1]), ok=False)
        cm_luanti("reset")
        left = subprocess.run(["docker", "volume", "ls", "-q", "-f", f"name={name}"], capture_output=True, check=False)
        assert not left.stdout and not list((run.tmp / "state").iterdir()), "reset left accounts or passwords"
        print("  ok   cm-luanti.sh: token, live start, same options again, port in use, status, reset")
    finally:
        taken.close()
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)
        subprocess.run(["docker", "volume", "rm", name], capture_output=True, check=False)


def check_feed_states(run: Run) -> None:
    """What the world says when the data is old, odd, or gone."""
    assert run.feed().startswith("live; frame "), run.feed()
    frozen: dict[str, Any] = {}

    def stop(f: dict[str, Any]) -> dict[str, Any]:
        # As cm-viz does it: the last frame again, with the same seq.
        if not frozen:
            frozen.update(f)
        return {**frozen, "stale": True, "problem": "the simulation has stopped"}

    def no_power(f: dict[str, Any]) -> dict[str, Any]:
        power = {"present": False, "loads": [{"name": "brewhouse", "bus": "?", "kw": 12.0}]}
        return {**f, "power": power, "operator": None}

    run.relay.change = stop
    print(f"  ok   a stale frame shows: {run.wait_feed('stale: the simulation has stopped', 15)}")
    run.relay.change = no_power
    run.wait_feed("live", 15)
    run.wait(lambda s: s["power"].get("present") is False, 15, "a site without a power system draws")
    time.sleep(2.0)  # the probe looks once a second
    assert "SMOKE operator_view_without_hmi_values=refused" in run.server_log(), "the operator view showed the truth"
    print("  ok   without HMI values, the operator view is refused")
    run.relay.change = None
    run.wait(lambda s: s["power"].get("msb_live") is True, 15, "the power scene comes back")
    run.relay.url = "http://127.0.0.1:1/"
    print(f"  ok   a lost cm-viz shows: {run.wait_feed('waiting for cm-viz', 20)}")


def check_entrypoint() -> None:
    """The entry point refuses settings that would open the admin's name or the conf."""
    entry = LUANTI / "container" / "entrypoint.sh"
    with tempfile.TemporaryDirectory() as tmp:
        base = {"PATH": os.environ["PATH"], "CM_DATA": tmp, "CM_SERVER_BIN": "/bin/true"}
        cases = {
            "an admin without its own password": {"CM_PASSWORD": "x", "CM_ADMIN": "boss"},
            "a port that is not a number": {"CM_PASSWORD": "x", "CM_PORT": "abc"},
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

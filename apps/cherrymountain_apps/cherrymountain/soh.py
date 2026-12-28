"""Per-host ``sohProfile`` entries (DESIGN.md 15.4).

phenix's soh app reads ``sohProfile`` from the metadata of every host of every
app (its ``appMetadataProfileKey``) and runs the processes, listeners, and
custom tests in it. Custom test scripts run as root through miniccc and are
written to minimega's file store, so they never hold a credential: a check
that needs one sources the root-only settings file the app injected.
"""

from __future__ import annotations

import json
import shlex
from typing import Any, Final

from .metadata import (
    BbmdHost,
    FerrofireHost,
    FuxaHost,
    GuacamoleHost,
    HistorianHost,
    HmiHost,
    HostBase,
    OpenPlcHost,
    RioHost,
    SimCtlHost,
    SimFederateHost,
    WazuhManagerHost,
)
from .render import (
    BACNET_PROCESSES,
    INFLUX_PORT,
    OPENPLC_PORT,
    Context,
    bacnet_endpoint,
    fuxa_daq,
    northbound,
)

#: Modbus function codes a read test may use (coils, discrete, holding, input).
READ_FCS: Final[frozenset[int]] = frozenset({1, 2, 3, 4})
#: The ``pgrep -f`` pattern of the HMI kiosk's browser. cm-kiosk (a Python
#: supervisor) stays up for the whole session and starts the browser again when
#: it exits, so its own name would match while the browser is down; the browser
#: is the process that has ``--kiosk`` after its binary's name.
KIOSK_PROCESS: Final[str] = "chromium.*--kiosk"
#: The ``pgrep -f`` pattern of a ferrofire field device (ferrofire.service).
#: cm-federation, which starts the device, has the same words later in its own command.
FERROFIRE_PROCESS: Final[str] = "^/usr/local/bin/ferrofire.field-device"
#: plant.yaml roles of the ot-sim devices that serve Modbus from an I/O module.
IO_MODULE_ROLES: Final[frozenset[str]] = frozenset({"rio", "field", "bas"})

MODBUS_READ: Final[str] = """\
python3 - {host} {port} {unit} {fc} {offset} <<'PY'
import socket, struct, sys
host, port, unit, fc, offset = sys.argv[1], *map(int, sys.argv[2:])
with socket.create_connection((host, port), timeout=5) as s:
    s.sendall(struct.pack(">HHHBBHH", 7, 0, 6, unit, fc, offset, 1))
    reply = s.recv(260)
ok = len(reply) >= 9 and reply[7] == fc
print("modbus-ok" if ok else "modbus-bad reply %r" % reply[:9])
PY
"""

FEDERATE_COUNT: Final[str] = """\
want={want}
have=$(ss -Htn state established '( sport = :{port} )' | awk '{{split($4, a, ":"); print a[1]}}' | sort -u | wc -l)
if [ "${{have}}" -ge "${{want}}" ]; then echo "federates-ok ${{have}}/${{want}}"; else echo "federates-low ${{have}}/${{want}}"; fi
"""

#: The whole plant steps (cherrymountain_sim.simctl ``health``): the federation
#: has formed, and no federate has gone silent since. HELICS lets the others run
#: on without one that ended, so the broker, the connections, and the processes
#: can all look right while a part of the plant stands still. The wait is for a
#: federation that is still forming, and shorter than phenix's default limit for
#: a check (5 minutes).
SIMULATION_RUNNING: Final[str] = """\
while :; do
  reply=$(curl -sS --max-time 5 "http://127.0.0.1:{port}/api/v1/health" 2>&1)
  case "${{reply}}" in *'"status": "ok"'*) echo "simulation-ok"; exit 0 ;; esac
  [ "${{SECONDS}}" -lt 240 ] || break
  sleep 5
done
echo "simulation-bad ${{reply}}"
"""

#: A ferrofire device gets values from the plant. One that no longer does keeps its
#: process, its Modbus port, and the last values, and its own status says that all is
#: well, so the check looks for a value that moves. (The journal shows a plant that hangs,
#: but not the end of the simulation.) The value is the clock of the plant, read at the
#: control port of the device (images/cm-ferrofire.yml), which has six decimals.
#: Its Modbus register has whole hours.
FERROFIRE_VALUES: Final[str] = """\
value() {{ /usr/local/bin/ferrofire probe --server tcp://127.0.0.1:1340 read {point} 2>&1 | head -n 1; }}
while :; do
  first=$(value); sleep 3; second=$(value)
  case "${{first}} ${{second}}" in
    {point}=*" {point}="*) [ "${{first}}" = "${{second}}" ] || {{ echo "plant-moves ${{second}}"; exit 0; }} ;;
  esac
  [ "${{SECONDS}}" -lt 240 ] || break
  sleep 5
done
echo "plant-still ${{first}}, then ${{second}}"
"""

#: The command line of a federate. cm-federation, which starts it and stays while it is
#: down, has the same words later in its own.
FEDERATE_PROCESS: Final[str] = "^/opt/cherrymountain/venv/bin/python.-m.cherrymountain_sim.*--federate"

#: The coordinator on sim-ctl; every other host runs the same file as a member.
FEDERATION_PROCESS: Final[str] = "cm-federation.serve"

#: The federation has every member that it started with (cm_federation.py), and no
#: reason to form again. It says how often it did: the plant is whole again after that,
#: and the white cell should know.
FEDERATION_WHOLE: Final[str] = """\
while :; do
  reply=$(/usr/local/bin/cm-federation status 2>&1)
  bad=0
  for part in '"phase": "running"' '"waiting": []' '"missing": []' '"problems": []'; do
    case "${reply}" in *"${part}"*) ;; *) bad=1 ;; esac
  done
  [ "${bad}" = 1 ] || { echo "federation-whole, formed again $(grep -c '"reason"' <<<"${reply}") times"; exit 0; }
  [ "${SECONDS}" -lt 240 ] || break
  sleep 5
done
echo "federation-broken ${reply}"
"""

#: Every federate of the host keeps its process. One that fails before the
#: federation has formed ends within seconds and is started again, so a look at the
#: process list finds it most of the time.
FEDERATES_STEADY: Final[str] = """\
pids() {{ for f in {names}; do echo "$f $(pgrep -o -f "{process} $f " || echo 0)"; done; }}
before=$(pids); sleep 45; after=$(pids)
if [ "${{before}}" = "${{after}}" ] && ! grep -q ' 0$' <<<"${{after}}"; then echo "federates-steady"; else echo "federates-restarting" ${{before}} "then" ${{after}}; fi
"""

BUCKET_FRESH: Final[str] = """\
set -a; . /etc/default/cm-historian; set +a
if influx query --raw 'from(bucket: "{bucket}") |> range(start: -10m) |> limit(n: 1)' | grep -q '_value'; then
  echo "fresh-{bucket}"
fi
"""


#: The PLC's own status: sign in with the range credentials from the root-only
#: settings file (on stdin, not the command line) and read /api/status over the
#: self-signed TLS endpoint. Not the provisioning unit's state: a program that
#: stopped after provisioning fails this check.
OPENPLC_RUNNING: Final[str] = """\
set -a; . /etc/default/cm-openplc; set +a
base="https://127.0.0.1:${{OPENPLC_PORT:-{port}}}/api"
token=$(python3 -c 'import json, os; print(json.dumps({{"username": os.environ.get("OPENPLC_USER", "admin"), "password": os.environ["OPENPLC_PASSWORD"]}}))' \\
  | curl -ksS --max-time 10 -H 'Content-Type: application/json' --data-binary @- "${{base}}/login" \\
  | python3 -c 'import json, sys; print(json.load(sys.stdin).get("access_token", ""))' 2>/dev/null)
[ -n "${{token}}" ] || {{ echo "openplc-no-login"; exit 0; }}
printf 'Authorization: Bearer %s\\n' "${{token}}" | curl -ksS --max-time 10 -H @- "${{base}}/status" | grep -o 'STATUS:RUNNING' || echo "openplc-not-running"
"""

#: The FUXA project as FUXA holds it now: sign in with the range password and
#: check that every expected device is in GET /api/project.
FUXA_PROJECT: Final[str] = """\
set -a; . /etc/default/cm-fuxa; set +a
url="${{FUXA_URL:-http://127.0.0.1:{port}}}"
token=$(python3 -c 'import json, os; print(json.dumps({{"username": "admin", "password": os.environ["FUXA_ADMIN_PASSWORD"]}}))' \\
  | curl -sS --max-time 10 -H 'Content-Type: application/json' --data-binary @- "${{url}}/api/signin" \\
  | python3 -c 'import json, sys; print(json.load(sys.stdin).get("data", {{}}).get("token", ""))' 2>/dev/null)
[ -n "${{token}}" ] || {{ echo "fuxa-no-login"; exit 0; }}
printf 'x-access-token: %s\\n' "${{token}}" | curl -sS --max-time 10 -H @- "${{url}}/api/project" \\
  | python3 -c '
import json, os, sys
names = {{d.get("name") for d in json.load(sys.stdin).get("devices", {{}}).values()}}
want = set(os.environ.get("FUXA_EXPECT_DEVICES", "").split())
print("project-ok" if names and want <= names else "project-missing " + " ".join(sorted(want - names)))
'
"""

#: The operator account (DESIGN.md 12.2): sign in with its range password, check
#: that FUXA put it in the Operator group (2) and in no administrator group, and
#: that the users API, which is for administrators only, refuses its token.
FUXA_OPERATOR: Final[str] = """\
set -a; . /etc/default/cm-fuxa; set +a
url="${{FUXA_URL:-http://127.0.0.1:{port}}}"
[ -n "${{FUXA_OPERATOR_PASSWORD:-}}" ] || {{ echo "operator-not-configured"; exit 0; }}
reply=$(python3 -c 'import json, os; print(json.dumps({{"username": "operator", "password": os.environ["FUXA_OPERATOR_PASSWORD"]}}))' \\
  | curl -sS --max-time 10 -H 'Content-Type: application/json' --data-binary @- "${{url}}/api/signin")
field() {{ printf '%s' "${{reply}}" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("data", {{}}).get(sys.argv[1], ""))' "$1" 2>/dev/null; }}
token=$(field token)
[ -n "${{token}}" ] || {{ echo "operator-no-login"; exit 0; }}
groups=$(field groups)
[ "${{groups}}" = 2 ] || {{ echo "operator-wrong-group ${{groups}}"; exit 0; }}
code=$(printf 'x-access-token: %s\\n' "${{token}}" | curl -sS --max-time 10 -o /dev/null -w '%{{http_code}}' -H @- "${{url}}/api/users")
if [ "${{code}}" = 401 ]; then echo "operator-ok"; else echo "operator-is-admin ${{code}}"; fi
"""


#: The kiosk's own report (templates/scripts/cm-kiosk writes it at every poll, 5 s):
#: signed in as the operator, and fresh. It holds no credential, so unlike the
#: checks above this one needs none.
KIOSK_SESSION: Final[str] = """\
status=/run/cm-kiosk/status
[ -r "${status}" ] || { echo "kiosk-no-status"; exit 0; }
age=$(( $(date +%s) - $(stat -c %Y "${status}") ))
[ "${age}" -le 120 ] || { echo "kiosk-status-stale ${age}s"; exit 0; }
state=$(sed -n 's/^state=//p' "${status}")
if [ "${state}" = operator ]; then
  echo "kiosk-operator-ok"
else
  echo "kiosk-${state:-unknown} $(sed -n 's/^detail=//p' "${status}")"
fi
"""


def _test(name: str, script: str, stdout: str) -> dict[str, str]:
    return {
        "name": name,
        "executor": "bash",
        "testScript": script,
        "testStdout": stdout,
    }


def _plant_clock(ctx: Context, hostname: str) -> str | None:
    """The point of a field device that is the clock of the plant, as
    ``<device>.<point>``, or None."""
    for tag in ctx.sources.generated_json("tags.json")["tags"]:
        if tag.get("rio") == hostname and tag.get("device_type") == "sim-clock":
            return f"{tag['device']}.{tag['point']}"
    return None


def _modbus_tests(ctx: Context, hostname: str, md: OpenPlcHost) -> list[dict[str, str]]:
    """A Modbus read from the PLC to each device its modbus_master polls."""
    program: str = md.program or ctx.sources.program_name(hostname)
    path = ctx.sources.plc_conf_dir(program) / "modbus_master.json"
    if not path.is_file():
        return []
    tests: list[dict[str, str]] = []
    for dev in json.loads(path.read_text(encoding="utf-8")):
        cfg: Any = dev.get("config") or {}
        point: Any = next(
            (p for p in cfg.get("io_points") or [] if p.get("fc") in READ_FCS), None
        )
        if point is None:
            continue
        script: str = MODBUS_READ.format(
            host=shlex.quote(str(cfg["host"])),
            port=int(cfg.get("port", 502)),
            unit=int(cfg.get("slave_id", 1)),
            fc=int(point["fc"]),
            offset=int(point["offset"]),
        )
        tests.append(_test(f"modbus-read-{dev['name']}", script, "modbus-ok"))
    return tests


def _federate_checks(names: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """The ``pgrep -f`` pattern of each federate a host runs, and the test that
    they stay up."""
    if not names:
        return [], []
    steady: str = FEDERATES_STEADY.format(names=" ".join(map(shlex.quote, names)), process=FEDERATE_PROCESS)
    return (
        [f"{FEDERATE_PROCESS}.{name}" for name in names],
        [_test("helics-federates-steady", steady, "federates-steady")],
    )


def profile(ctx: Context, hostname: str, md: HostBase) -> dict[str, Any] | None:
    """The sohProfile for one host, or None when there is nothing to check."""
    processes: list[str] = []
    listeners: list[str] = []
    tests: list[dict[str, str]] = []

    if isinstance(md, OpenPlcHost):
        # It starts a program again that the runtime's watchdog stopped.
        processes.append("cm-openplc-watch")
        listeners.append(f":{OPENPLC_PORT}")
        nb: str = northbound(ctx, hostname, md)
        if nb == "modbus_slave":
            listeners.append(":502")
        elif nb == "opcua":
            listeners.append(f":{md.opcua.port}")
        else:
            listeners.append(f":{md.s7comm.port}")
        tests.append(
            _test(
                "openplc-program-running",
                OPENPLC_RUNNING.format(port=OPENPLC_PORT),
                "STATUS:RUNNING",
            )
        )
        tests += _modbus_tests(ctx, hostname, md)
    elif isinstance(md, FuxaHost):
        # FUXA sets process.title once it listens, which replaces its command line.
        processes.append("^FUXA")
        listeners.append(f":{md.port}")
        tests.append(
            _test(
                "fuxa-project-imported",
                FUXA_PROJECT.format(port=md.port),
                "project-ok",
            )
        )
        tests.append(
            _test(
                "fuxa-operator-account",
                FUXA_OPERATOR.format(port=md.port),
                "operator-ok",
            )
        )
    elif isinstance(md, FerrofireHost):
        processes.append(FERROFIRE_PROCESS)
        served: Any = getattr(ctx.sources.plant().hosts.get(hostname), "modbus", None)
        if served is not None:
            listeners.append(f":{served.port}")
        clock: str | None = _plant_clock(ctx, hostname)
        if clock is not None:
            tests.append(_test("ferrofire-plant-values", FERROFIRE_VALUES.format(point=clock), "plant-moves"))
    elif isinstance(md, RioHost):
        processes.append("ot-sim-cpu-module")
        planned: Any = ctx.sources.plant().hosts.get(hostname)
        modbus: Any = getattr(planned, "modbus", None)
        if modbus is not None:
            processes.append("ot-sim-modbus-module")
            listeners.append(f":{modbus.port}")
        bacnet: Any = bacnet_endpoint(ctx, hostname)
        if bacnet is not None:
            # The two modules this app adds; the listener is UDP, which the
            # soh app's port test covers (ss -lntu).
            processes += BACNET_PROCESSES
            listeners.append(f":{bacnet.port}")
    elif isinstance(md, SimCtlHost):
        processes.append("helics_broker")
        listeners.append(f":{ctx.app.mgmt.broker_ports[0]}")
        processes.append(FEDERATION_PROCESS)
        want: int = expected_federate_hosts(ctx)
        if want:
            tests.append(
                _test(
                    "helics-federates-connected",
                    FEDERATE_COUNT.format(want=want, port=ctx.app.mgmt.broker_ports[0]),
                    "federates-ok",
                )
            )
            tests.append(_test("helics-federation-whole", FEDERATION_WHOLE, "federation-whole"))
        federates: list[str] = ctx.federates_of(hostname, md)
        patterns, steady = _federate_checks(federates)
        processes += patterns
        tests += steady
        if "weather" in federates:  # it serves the event API
            tests.append(
                _test(
                    "simulation-running",
                    SIMULATION_RUNNING.format(port=ctx.app.sim_ctl.event_port),
                    "simulation-ok",
                )
            )
    elif isinstance(md, SimFederateHost):
        patterns, steady = _federate_checks(ctx.federates_of(hostname, md))
        processes += patterns
        tests += steady
    elif isinstance(md, HistorianHost):
        h = ctx.app.historian
        listeners += [f":{INFLUX_PORT}", f":{h.grafana_port}", f":{h.mqtt_port}"]
        tests.append(
            _test(
                "influxdb-provisioned",
                # phenix looks for the wanted text anywhere in the output, and
                # "inactive" contains "active"; no other state has this prefix.
                'echo "state=$(systemctl is-active cm-historian-provision.service)"\n',
                "state=active",
            )
        )
        for fuxa_md in ctx.hosts_of(FuxaHost).values():
            if fuxa_daq(ctx, fuxa_md) == "influxdb":
                bucket: str = fuxa_md.bucket or fuxa_md.role
                tests.append(
                    _test(
                        f"influxdb-fresh-{bucket}",
                        BUCKET_FRESH.format(bucket=bucket),
                        f"fresh-{bucket}",
                    )
                )
    elif isinstance(md, HmiHost):
        processes.append(KIOSK_PROCESS)
        tests.append(
            _test("kiosk-operator-session", KIOSK_SESSION, "kiosk-operator-ok")
        )
    elif isinstance(md, GuacamoleHost):
        listeners.append(":443")
    elif isinstance(md, WazuhManagerHost):
        listeners += [":1514", ":1515"]
    elif isinstance(md, BbmdHost):
        processes.append("cm_bbmd.py")

    if not (processes or listeners or tests):
        return None
    out: dict[str, Any] = {}
    if processes:
        out["processes"] = processes
    if listeners:
        out["listeners"] = listeners
    if tests:
        out["customTests"] = tests
    return out


def io_module_hosts(plant: Any) -> set[str]:
    """The ot-sim devices whose I/O module is a HELICS federate. The phenix
    ot-sim app gives one to every fd-server with Modbus or DNP3 devices (the
    remote I/O and the field devices); this app gives one to every BACnet
    controller (``render_otsim``). Both annotate the node with
    ``helics/federate``. A ferrofire device in the place of one of them is a
    federate too, so the count is the same in a ferrofire variant."""
    return {
        name
        for name, h in plant.hosts.items()
        if h.federate
        and h.role in IO_MODULE_ROLES
        and (h.modbus is not None or getattr(h, "bacnet", None) is not None)
    }


def expected_federate_hosts(ctx: Context) -> int:
    """Hosts that run a HELICS federate: the sim nodes with federates, plus
    every ot-sim device with an I/O module (:func:`io_module_hosts`), without
    those that the experiment leaves out (:meth:`Context.left_out`).

    ``FEDERATE_COUNT`` counts distinct addresses connected to the broker port,
    so sim-ctl counts as one when it hosts a federate itself (the weather
    federate in the full and lite variants): that federate reaches the broker
    on sim-ctl's own MGMT address, which is one more distinct peer. Leaving
    sim-ctl out made the check pass with one remote federate missing, and
    counting only the ``rio`` role left out the field devices and the BAS
    controllers."""
    sims: set[str] = {
        name
        for name, md in ctx.hosts.items()
        if isinstance(md, (SimCtlHost, SimFederateHost)) and ctx.federates_of(name, md)
    }
    return sum(not ctx.left_out(name) for name in sims | io_module_hosts(ctx.sources.plant()))

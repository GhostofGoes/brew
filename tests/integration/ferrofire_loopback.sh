#!/usr/bin/env bash
# Loopback test for the field device of the ferrofire variant (docs/range/ferrofire.md).
# No Docker and no KVM: a few processes on this host.
#
#   the checks (Modbus client)  -->  ferrofire field-device  <--HELICS-->  broker  <-->  cellar federate
#
# The device runs plantgen's own files for rio-cellar
# (topology/plant/generated/ferrofire/ferrofire/rio-cellar/) with the options of the
# unit in images/cm-ferrofire.yml. Only what moves it onto this host is another: the
# Modbus endpoint becomes 127.0.0.1 on CM_PORT, the control port is CM_CONTROL_PORT, and
# the broker address is given on the command line. The federate is the real
# cherrymountain_sim cellar federate with the variant's helics.json. As on the range,
# cm-federation starts both of them (topology/phenix-injects/sim/cm_federation.py).
#
# The checks (ferrofire_loopback_checks.py) read every register of rio-cellar at its
# address of registers.json, then write the coils and the holding registers the way the
# PLC does and wait for the plant to answer. Then the test kills the device. HELICS lets it
# into no federation that runs, so the coordinator has to form the next one, and the same
# checks have to pass there.
#
# The PLC and FUXA are not here. They are the ci ones, and they see the same
# registers (the plantgen tests hold that), so ci_slice_docker.sh covers them.
#
# Needs: a ferrofire that has JSON commands and a control port (v2026.12.18 or later; of
# its archives the linux-gnu one, because the linux-musl one cannot load libhelics),
# python3 >= 3.12 with venv, and network access to PyPI for the first run. The helics
# wheel brings helics_broker and libhelics.so. The TCP ports 23404 to 23406 must be free.
#
# Environment:
#   FERROFIRE             the ferrofire binary (default: ferrofire on PATH)
#   FERROFIRE_HELICS_LIB  the libhelics.so that ferrofire loads (default: the
#                         one in the helics wheel, the version the federate uses. The
#                         image has another one: HELICS_VERSION in images/cm-ferrofire.yml)
#   CM_WORK               scratch directory (default: a new mktemp -d directory;
#                         set it to reuse the venv between runs)
#   CM_PORT               Modbus port of the device (default 15020; 502 needs root)
#   CM_CONTROL_PORT       control port of the device (default 15021)
#   CM_KEEP=1             leave the processes running afterwards
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${here}/../.." && pwd)
work="${CM_WORK:-$(mktemp -d -t cm-ferrofire.XXXXXX)}"
mkdir -p "${work}"
work=$(cd "${work}" && pwd)
gen="${root}/topology/plant/generated/ferrofire"
device="${gen}/ferrofire/rio-cellar"
port="${CM_PORT:-15020}"
control_port="${CM_CONTROL_PORT:-15021}"
control="tcp://127.0.0.1:${control_port}"
federation="${root}/topology/phenix-injects/sim/cm_federation.py"
ferrofire="${FERROFIRE:-ferrofire}"

HELICS_VERSION=3.6.1     # of images/cm-sim.yml
PYMODBUS_VERSION=3.16.3  # of ci_slice_docker.sh

log() { echo "[ferrofire-loopback $(date +%H:%M:%S)] $*"; }
die() { echo "[ferrofire-loopback] FAIL: $*" >&2; exit 1; }

command -v python3 >/dev/null || die "python3 is required"
command -v "${ferrofire}" >/dev/null || die "ferrofire is required (set FERROFIRE to the binary)"
ferrofire=$(realpath "$(command -v "${ferrofire}")")
[ -r "${device}/config.xml" ] || die "${device}/config.xml is missing (run plantgen)"
# A run that was kept (CM_KEEP=1) has the ports. The new members would join its coordinator.
python3 -I - 23404 23405 23406 "${port}" "${control_port}" <<'PY' || die "a TCP port is in use: is another run still there?"
import socket, sys
for port in map(int, sys.argv[1:]):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # not what is left of a run that ended
        try:
            s.bind(("0.0.0.0", port))
            s.listen()
        except OSError as e:
            sys.exit(f"TCP port {port}: {e.strerror}")
PY
state="${work}/federation-state"
# What an earlier run left: its plant, the number of its federation, and its logs.
rm -rf "${state}" "${work}/logs"
mkdir -p "${work}/logs" "${work}/device" "${state}"
log "work directory ${work}"

pids=()
passed=0
cleanup() {
  if [ "${CM_KEEP:-0}" != 1 ]; then
    # The broker of a later federation is a child of the coordinator, in a session of its own.
    if [ -n "${coordinator:-}" ]; then pkill -KILL -P "${coordinator}" 2>/dev/null || true; fi
    for pid in "${pids[@]}"; do kill "${pid}" 2>/dev/null || true; done
    wait 2>/dev/null || true
  fi
  if [ "${passed}" = 1 ]; then log "PASS (logs in ${work}/logs)"; else log "FAILED or interrupted (logs in ${work}/logs)"; fi
}
trap cleanup EXIT

# --- 1. venv: the plant model, HELICS, and the Modbus client -------------------
if [ ! -x "${work}/venv/bin/python" ]; then
  log "creating the test venv"
  python3 -m venv "${work}/venv"
fi
py="${work}/venv/bin/python"
# The sim is copied first so that pip leaves no build directory in the repository.
rm -rf "${work}/sim"
cp -r "${root}/sim" "${work}/sim"
timeout 600 "${work}/venv/bin/pip" install -q --disable-pip-version-check \
  "helics==${HELICS_VERSION}" "pymodbus==${PYMODBUS_VERSION}" "${work}/sim" >/dev/null
# The wheel's own files: bin/helics_broker in the venv is a Python wrapper that
# starts this binary as a child, which a kill of the wrapper would leave behind.
helics_dir=$("${py}" -c 'import helics, pathlib; print(pathlib.Path(helics.__file__).parent / "install")')
helics_lib="${FERROFIRE_HELICS_LIB:-${helics_dir}/lib64/libhelics.so}"
[ -r "${helics_lib}" ] || die "${helics_lib} is not readable (set FERROFIRE_HELICS_LIB)"
helics_lib=$(realpath "${helics_lib}")
export FERROFIRE_HELICS_LIB="${helics_lib}"
log "ferrofire $("${ferrofire}" --version 2>/dev/null | head -n 1), libhelics ${helics_lib}"

# --- 2. the device's files, moved onto this host -------------------------------
cp "${device}/helics.json" "${work}/device/helics.json"
sed -E "s#<endpoint>tcp://[^<]+</endpoint>#<endpoint>tcp://127.0.0.1:${port}</endpoint>#" \
  "${device}/config.xml" >"${work}/device/config.xml"
grep -q "<endpoint>tcp://127.0.0.1:${port}</endpoint>" "${work}/device/config.xml" \
  || die "config.xml has no Modbus endpoint to move"
# The command of the unit, with the paths and the control port of this test.
unit=$(sed -n 's#^ *ExecStart=/usr/bin/env .FEDERATION_MEMBER /usr/local/bin/ferrofire ##p' "${root}/images/cm-ferrofire.yml")
[ -n "${unit}" ] || die "images/cm-ferrofire.yml has no command of the device"
unit=${unit//\/etc\/ferrofire/${work}\/device}
unit=${unit//tcp:\/\/127.0.0.1:1340/${control}}
[[ "${unit}" == *"--control ${control} --file ${work}/device/config.xml" ]] || die "the unit has other options now: ${unit}"
read -ra options <<<"${unit}"

# --- 3. broker, coordinator, federate, device -----------------------------------
log "starting the broker, the coordinator, the cellar federate, and the device"
"${helics_dir}/bin/helics_broker" --name sim-ctl -f2 --ipv4 --loglevel=summary >"${work}/logs/broker.log" 2>&1 &
pids+=($!)
sleep 1
kill -0 "${pids[0]}" 2>/dev/null || { cat "${work}/logs/broker.log" >&2; die "the broker did not start (is another one running?)"; }
python3 -I "${federation}" serve --state "${state}/coordinator.json" --config "${gen}/helics.json" \
  >"${work}/logs/coordinator.log" 2>&1 &
coordinator=$!
pids+=("${coordinator}")
python3 -I "${federation}" member --coordinator 127.0.0.1 --end-signal USR1 cellar -- \
  "${py}" -m cherrymountain_sim --config "${gen}/helics.json" --federate cellar --broker-address 127.0.0.1 \
  --state-dir "${state}" --log-level INFO >"${work}/logs/federate.log" 2>&1 &
pids+=($!)
cd "${work}/logs"  # a log that the config leaves at its default is written here
export TMPDIR="${work}/device"  # a device that is killed leaves its HELICS file behind
python3 -I "${federation}" member --coordinator 127.0.0.1 --no-retry rio-cellar -- \
  "${ferrofire}" "${options[@]}" --helics-broker 127.0.0.1 >"${work}/logs/device.log" 2>&1 &
member=$!
pids+=("${member}")
cd "${root}"

# --- 4. the checks ---------------------------------------------------------------
checks() {
  "${py}" -I "${here}/ferrofire_loopback_checks.py" --port "${port}" --registers "${gen}/registers.json" \
    --tags "${gen}/tags.json" --ferrofire "${ferrofire}" --control "${control}" \
    || { tail -n 20 "${work}/logs/device.log" "${work}/logs/federate.log" >&2; die "the checks failed"; }
}
# Waits until federation $1 has both members.
whole() {
  local status
  for _ in $(seq 60); do
    status=$(python3 -I "${federation}" status 2>&1 | tr -d ' \n')
    case "${status}" in
      *"\"federation\":$1,\"phase\":\"running\""*'"running":["cellar","rio-cellar"]'*'"problems":[]'*) return 0 ;;
    esac
    sleep 1
  done
  die "federation $1 is not whole: ${status}"
}
checks
whole 1

log "killing the device"
pkill -KILL -P "${member}" || die "the device does not run"
whole 2
grep -q "rio-cellar: ended by SIGKILL" "${work}/logs/coordinator.log" || die "the federation ended for another reason"
checks
whole 2

for pid in "${pids[@]:1}"; do  # not the first broker, which ended with its federation
  kill -0 "${pid}" 2>/dev/null || die "a process exited during the test (see ${work}/logs)"
done
if grep -iE "reject|malformed|bad write" "${work}/logs/device.log" "${work}/logs/federate.log"; then
  die "a write was refused (see the lines above)"
fi
if grep -F "is never sent" "${work}/logs/device.log"; then
  die "the device has a writable point that it sends to nobody (see the line above)"
fi
[ ! -e "${work}/logs/modbus-server.log" ] || die "the device logs every Modbus request to a file"
passed=1

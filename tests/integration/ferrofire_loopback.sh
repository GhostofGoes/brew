#!/usr/bin/env bash
# Loopback test for the field device of the ferrofire variant (DESIGN.md 12.7).
# No Docker and no KVM: four processes on this host.
#
#   the checks (Modbus client)  -->  ferrofire field-device  <--HELICS-->  broker  <-->  cellar federate
#
# The device runs plantgen's own files for rio-cellar
# (topology/plant/generated/ferrofire/ferrofire/rio-cellar/), with two changes
# that only move it onto this host: the Modbus endpoint becomes 127.0.0.1 on
# CM_PORT, and the broker address is given on the command line. The federate
# is the real cherrymountain_sim cellar federate with the variant's
# helics.json. The checks (ferrofire_loopback_checks.py) read every register
# of rio-cellar at its address of registers.json, then write a coil and a
# holding register the way the PLC does and wait for the plant to answer.
#
# The PLC and FUXA are not here. They are the ci ones, and they see the same
# registers (the plantgen tests hold that), so ci_slice_docker.sh covers them.
#
# Needs: a ferrofire that has JSON commands (the <format> element of a
# <command>), python3 >= 3.12 with venv, and network access to PyPI for the
# first run. The helics wheel brings helics_broker and libhelics.so.
#
# Environment:
#   FERROFIRE             the ferrofire binary (default: ferrofire on PATH)
#   FERROFIRE_HELICS_LIB  the libhelics.so that ferrofire loads (default: the
#                         one in the helics wheel, the version the federate uses)
#   CM_WORK               scratch directory (default: a new mktemp -d directory;
#                         set it to reuse the venv between runs)
#   CM_PORT               Modbus port of the device (default 15020; 502 needs root)
#   CM_KEEP=1             leave the three processes running afterwards
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${here}/../.." && pwd)
work="${CM_WORK:-$(mktemp -d -t cm-ferrofire.XXXXXX)}"
gen="${root}/topology/plant/generated/ferrofire"
device="${gen}/ferrofire/rio-cellar"
port="${CM_PORT:-15020}"
ferrofire="${FERROFIRE:-ferrofire}"

# The versions the sim image and the other integration test use.
HELICS_VERSION=3.6.1
PYMODBUS_VERSION=3.11.4

log() { echo "[ferrofire-loopback $(date +%H:%M:%S)] $*"; }
die() { echo "[ferrofire-loopback] FAIL: $*" >&2; exit 1; }

command -v python3 >/dev/null || die "python3 is required"
command -v "${ferrofire}" >/dev/null || die "ferrofire is required (set FERROFIRE to the binary)"
[ -r "${device}/config.xml" ] || die "${device}/config.xml is missing (run plantgen)"
mkdir -p "${work}/logs" "${work}/device"
log "work directory ${work}"

pids=()
cleanup() {
  local rc=$?
  if [ "${CM_KEEP:-0}" != 1 ]; then
    for pid in "${pids[@]}"; do kill "${pid}" 2>/dev/null || true; done
    wait 2>/dev/null || true
  fi
  if [ "${rc}" = 0 ]; then log "PASS (logs in ${work}/logs)"; else log "FAILED rc=${rc} (logs in ${work}/logs)"; fi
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
export FERROFIRE_HELICS_LIB="${helics_lib}"
log "ferrofire $("${ferrofire}" --version 2>/dev/null | head -n 1), libhelics ${helics_lib}"

# --- 2. the device's files, moved onto this host -------------------------------
cp "${device}/helics.json" "${work}/device/helics.json"
sed -E "s#<endpoint>tcp://[^<]+</endpoint>#<endpoint>tcp://127.0.0.1:${port}</endpoint>#" \
  "${device}/config.xml" >"${work}/device/config.xml"
grep -q "<endpoint>tcp://127.0.0.1:${port}</endpoint>" "${work}/device/config.xml" \
  || die "config.xml has no Modbus endpoint to move"

# --- 3. broker, federate, device -----------------------------------------------
log "starting the broker, the cellar federate, and the device"
"${helics_dir}/bin/helics_broker" -f 2 --loglevel=summary >"${work}/logs/broker.log" 2>&1 &
pids+=($!)
sleep 1
kill -0 "${pids[0]}" 2>/dev/null || { cat "${work}/logs/broker.log" >&2; die "the broker did not start (is another one running?)"; }
"${py}" -m cherrymountain_sim --config "${gen}/helics.json" --broker-address 127.0.0.1 --log-level INFO \
  >"${work}/logs/federate.log" 2>&1 &
pids+=($!)
# The device writes modbus-server.log where it starts.
ferrofire=$(command -v "${ferrofire}")
cd "${work}/logs"
"${ferrofire}" field-device --file "${work}/device/config.xml" --helics-broker 127.0.0.1 \
  >"${work}/logs/device.log" 2>&1 &
pids+=($!)
cd "${root}"

# --- 4. the checks ---------------------------------------------------------------
"${py}" -I "${here}/ferrofire_loopback_checks.py" --port "${port}" --registers "${gen}/registers.json" \
  || { tail -n 20 "${work}/logs/device.log" "${work}/logs/federate.log" >&2; die "the checks failed"; }
for pid in "${pids[@]}"; do
  kill -0 "${pid}" 2>/dev/null || die "a process exited during the test (see ${work}/logs)"
done
if grep -iE "reject|malformed" "${work}/logs/device.log" "${work}/logs/federate.log"; then
  die "a write was refused (see the lines above)"
fi

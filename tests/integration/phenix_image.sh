#!/usr/bin/env bash
# Builds apps/Dockerfile and runs the app in the image, in Docker (no KVM needed).
#
# The app's own tests run from a checkout. This test shows what they cannot see:
# that the package installs on the base image, that its templates are in the
# installed package, that its executables are on PATH, and that the app works with
# the phenix-apps the image has. It runs the configure and pre-start stages of the
# recorded full experiment as phenix does: one process per app, in the order of the
# scenario, with the experiment as JSON on stdin and stdout. phenix and minimega
# do not run.
#
# Needs: docker, network access (ghcr.io, PyPI), and the program ZIPs (git lfs pull).
#
# Environment:
#   PHENIX_IMAGE   base image instead of the default of apps/Dockerfile
#   CM_EXTRA_CA    PEM bundle of a TLS-inspecting egress proxy; builds a CA-aware base
#                  image and builds with --network host and this shell's proxy settings
#   CM_KEEP=1      leave the image
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${here}/../.." && pwd)
base="${PHENIX_IMAGE:-$(sed -n 's/^ARG PHENIX_IMAGE=//p' "${root}/apps/Dockerfile")}"
image=cm-phenix-image-test
ca_base=cm-phenix-image-test-base
fixture="${root}/apps/cherrymountain_apps/cherrymountain/tests/fixtures/experiment-full.json"
topology=/phenix/topologies/cherrymountain-brewery

log() { echo "[phenix-image $(date +%H:%M:%S)] $*"; }

ctx=""
cleanup() {
  [ -z "${ctx}" ] || rm -rf "${ctx}"
  [ "${CM_KEEP:-0}" = 1 ] || docker image rm -f "${image}" "${ca_base}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

build_args=()
if [ -n "${CM_EXTRA_CA:-}" ]; then
  ctx=$(mktemp -d)
  cp "${CM_EXTRA_CA}" "${ctx}/ca.crt"
  cp "${here}/Dockerfile.ca" "${ctx}/Dockerfile"
  docker build -q --build-arg "BASE=${base}" -t "${ca_base}" "${ctx}" >/dev/null
  base="${ca_base}"
  build_args=(--network host --build-arg "HTTPS_PROXY=${HTTPS_PROXY:-}")
fi
log "building apps/Dockerfile on ${base}"
docker build -q "${build_args[@]}" --build-arg "PHENIX_IMAGE=${base}" -t "${image}" "${root}/apps" >/dev/null

log "running configure and pre-start of the recorded full experiment"
docker run --rm -i --network none -e PHENIX_LOG_FILE=stderr \
  -v "${root}/topology:${topology}:ro" -v "${fixture}:/experiment.json:ro" \
  --entrypoint bash "${image}" -euo pipefail -s <<'IN_IMAGE'
cp /experiment.json /tmp/experiment.json
for stage in configure pre-start; do
  # The app reads what ot-sim's stage wrote, and helics what the app annotated.
  for app in ot-sim cherrymountain helics; do
    if ! "phenix-app-${app}" "${stage}" < /tmp/experiment.json > /tmp/next.json 2> /tmp/log; then
      cat /tmp/log >&2
      echo "FAIL: ${app} ${stage}" >&2
      exit 1
    fi
    mv /tmp/next.json /tmp/experiment.json
  done
done
command -v phenix-scorch-component-plantevent > /dev/null
command -v phenix-scorch-component-undo > /dev/null
python3 - <<'PY'
import json
import os
import sys

spec = json.load(open("/tmp/experiment.json"))["spec"]
sources = [
    (node["general"]["hostname"], injection["src"])
    for node in spec["topology"]["nodes"]
    for injection in node.get("injections") or []
]
rendered = [(host, src) for host, src in sources if src.startswith(spec["baseDir"])]
missing = [entry for entry in rendered if not os.path.isfile(entry[1])]
hosts = {host for host, src in rendered if "/cherrymountain/" in src}
if missing or len(hosts) < 30:
    sys.exit(f"FAIL: {len(hosts)} hosts have files of the app; missing files: {missing}")
print(f"{len(rendered)} rendered files on {len(hosts)} hosts")
PY
IN_IMAGE
log "PASS"

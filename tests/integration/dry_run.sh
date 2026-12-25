#!/usr/bin/env bash
# Dry-run start of every variant of the range on a real phenix, in Docker (no KVM).
#
# phenix checks and stores the topology directory (`phenix workflow apply`), creates the
# experiment, and starts it with --dry-run: every app runs its stages (configure,
# pre-start, post-launch, post-start) as on a host, and phenix sends no VM to minimega.
# So this finds what no other test can: a config that phenix refuses, an app that does
# not know a stage of this phenix, a render that fails in the image. It also reads two
# settings in the router configurations that phenix renders. It says nothing about the
# guests.
#
# phenix is the image that the fork publishes, with the range's own apps on top
# (apps/Dockerfile), as in USER_GUIDE.md. The image has the fork's phenix-apps, and this
# script stops when they are not the commit that prek.toml pins, because the tests of
# the range's apps run against that one. The VM images are empty files: phenix only
# checks that they exist.
#
# Needs: docker, network access (ghcr.io, GitHub, PyPI), and the program ZIPs
# (git lfs pull). About 5 GB of images, and a minute or two for each variant.
#
#   tests/integration/dry_run.sh [ci|lite|full ...]
#
# Environment:
#   CM_PHENIX_IMAGE   phenix image instead of the one that apps/Dockerfile names
#   CM_APPS_COMMIT    commit of the phenix-apps fork to install over the Python apps of
#                     the image; the compiled ones (mirror) stay those of the image
#   CM_EXTRA_CA       PEM bundle of a TLS-inspecting egress proxy; builds a CA-aware base
#                     image, with --network host and this shell's proxy settings
#   CM_PREFIX         prefix of the names of the containers, volumes, and images
#   CM_KEEP=1         leave them until the next run
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${here}/../.." && pwd)

# Both images are of the branch brew of their fork (DESIGN.md 16). USER_GUIDE.md starts
# the same minimega. It is the commit in .github/e2e/minimega.ref of the phenix fork, so
# move the two together.
PHENIX_IMAGE="${CM_PHENIX_IMAGE:-$(sed -n 's/^ARG PHENIX_IMAGE=//p' "${root}/apps/Dockerfile")}"
MINIMEGA_IMAGE=ghcr.io/ghostofgoes/minimega:a3d0355@sha256:e3fab149a9ca7b79cb3b68689ea00149553ae1a49f2d5312234a74fc7a2d7c6e
# Two hooks pin the same commit (tools/ci/tests); the first one is enough.
apps_pin="$(sed -n '/.*sceptre-phenix-apps@\([0-9a-f]\{40\}\)#.*/{s//\1/p;q;}' "${root}/prek.toml")"
apps_commit="${CM_APPS_COMMIT:-}"

# variant -> workflow file and branch name, as in USER_GUIDE.md
declare -A workflow=([ci]=phenix-ci.yml [lite]=phenix-lite.yml [full]=phenix.yml)
declare -A branch=([ci]=cherrymountain-ci [lite]=cherrymountain-lite [full]=cherrymountain-brewery)
variants=("$@")
[ "$#" -gt 0 ] || variants=(ci lite full)

prefix="${CM_PREFIX:-cm-dry-run}"
phenix="${prefix}-phenix"
minimega="${prefix}-minimega"
image="${prefix}-image"
work=$(mktemp -d)

log() { echo "[dry-run $(date +%H:%M:%S)] $*"; }
die() { echo "[dry-run] FAIL: $*" >&2; exit 1; }
in_phenix() { docker exec "${phenix}" "$@"; }

for v in "${variants[@]}"; do
  [ -n "${workflow[$v]:-}" ] || die "unknown variant '$v' (ci, lite, full)"
done
[[ ${apps_pin} =~ ^[0-9a-f]{40}$ ]] || die "no commit of sceptre-phenix-apps in prek.toml"

remove_containers() {
  docker rm -f "${phenix}" "${minimega}" >/dev/null 2>&1 || true
  docker volume rm "${prefix}-minimega" "${prefix}-images" >/dev/null 2>&1 || true
}
cleanup() {
  local rc=$?
  rm -rf "${work}"
  if [ "${CM_KEEP:-0}" != 1 ]; then
    remove_containers
    docker image rm -f "${image}" "${image}-apps" "${image}-ca" >/dev/null 2>&1 || true
  fi
  if [ "${rc}" = 0 ]; then log PASS; else log "FAILED rc=${rc}"; fi
}
trap cleanup EXIT
remove_containers  # what CM_KEEP=1 or a killed run left

# --- the phenix image, with the range's apps ----------------------------------
base="${PHENIX_IMAGE}"
if [ -z "${CM_PHENIX_IMAGE:-}${apps_commit}" ]; then
  docker pull -q "${base}" >/dev/null
  revision=$(docker image inspect --format '{{ index .Config.Labels "gov.sandia.phenix.apps-revision" }}' "${base}")
  [ "${revision##*@}" = "${apps_pin}" ] ||
    die "the image has phenix-apps '${revision}', and prek.toml pins ${apps_pin}: move the two together"
fi
build_args=()
if [ -n "${CM_EXTRA_CA:-}" ]; then
  cp "${CM_EXTRA_CA}" "${work}/ca.crt"
  docker build -q --build-arg "BASE=${base}" -t "${image}-ca" -f "${here}/Dockerfile.ca" "${work}" >/dev/null
  base="${image}-ca"
  build_args=(--network host --build-arg "HTTPS_PROXY=${HTTPS_PROXY:-}")
fi
if [ -n "${apps_commit}" ]; then
  log "installing phenix-apps ${apps_commit:0:12}"
  docker build -q "${build_args[@]}" -t "${image}-apps" - >/dev/null <<EOF
FROM ${base}
RUN python3 -m pip install --break-system-packages --no-cache-dir --no-deps --force-reinstall \
  "phenix-apps @ https://github.com/GhostofGoes/sceptre-phenix-apps/archive/${apps_commit}.tar.gz#subdirectory=src/python"
EOF
  base="${image}-apps"
fi
log "installing the range's apps on ${PHENIX_IMAGE%%@*}"
docker build -q "${build_args[@]}" --build-arg "PHENIX_IMAGE=${base}" -t "${image}" "${root}/apps" >/dev/null

# --- minimega and phenix ui ---------------------------------------------------
# minimega runs without privileges: it only has to answer. phenix talks to it over the
# socket in /tmp/minimega, and compares its host name with its own.
common=(-d --init --hostname cm-dry-run -v "${prefix}-minimega:/tmp/minimega" -v "${prefix}-images:/phenix/images")
docker run "${common[@]}" --name "${minimega}" --entrypoint /opt/minimega/bin/minimega "${MINIMEGA_IMAGE}" \
  -nostdin -force -base /tmp/minimega -filepath /phenix/images >/dev/null
docker run "${common[@]}" --name "${phenix}" \
  -v "${root}/topology:/phenix/topologies/cherrymountain-brewery:ro" "${image}" phenix ui >/dev/null

# Every disk image that a topology names, as an empty file.
sed -n 's/^ *-\{0,1\} *image: *\([^ ]*\.qc2\)$/\1/p' "${root}"/topology/phenix-configs/topology-*.yml | sort -u >"${work}/images"
[ -s "${work}/images" ] || die "found no disk images in the topologies"
docker exec -i "${phenix}" xargs -I{} qemu-img create -q -f qcow2 /phenix/images/{} 1G <"${work}/images"

for _ in $(seq 60); do
  if in_phenix phenix healthcheck --ready >/dev/null 2>&1; then ready=1; break; fi
  sleep 1
done
[ "${ready:-0}" = 1 ] || { docker logs "${phenix}" >&2; die "phenix ui is not ready"; }

# router_has VARIANT ROUTER TEXT: the configuration that phenix rendered for the router
# has the text. No later step sets these, and phenix reports no error without them.
router_has() {
  in_phenix grep -qF -- "$3" "/phenix/experiments/${branch[$1]}/vrouter/$2.boot" ||
    die "$1: the configuration of $2 has no '$3'"
}

# --- the variants -------------------------------------------------------------
for v in "${variants[@]}"; do
  log "${v}: phenix workflow apply (checks every config, creates the experiment)"
  in_phenix phenix workflow apply --restart=false -b "${branch[$v]}" -c "${workflow[$v]}" cherrymountain-brewery \
    >"${work}/${v}.log" 2>&1 || { cat "${work}/${v}.log" >&2; die "${v}: phenix refuses the topology directory"; }
  log "${v}: phenix experiment start --dry-run"
  in_phenix phenix experiment start --dry-run "${branch[$v]}" \
    >"${work}/${v}.log" 2>&1 || { cat "${work}/${v}.log" >&2; die "${v}: the dry-run start failed"; }
  if grep -E ' ERR |\[✗\]' "${work}/${v}.log" >&2; then die "${v}: errors in the dry-run start"; fi
  grep -oE "'[a-z-]+' (user|default) app \([a-z-]+\)" "${work}/${v}.log" | sort | uniq -c | sort -rn | awk '{ n += $1 } END { print "  " n " app stages passed" }'
  [ "${v}" != ci ] || continue  # the ci slice has no router
  # Each router takes the time from its own server: fw-ot from ot-svc, in the plant.
  router_has "${v}" fw-ot "set service ntp server 10.20.30.13 prefer"
  router_has "${v}" fw-edge "set service ntp server 203.0.113.10 prefer"
  # The IPsec tunnel to the utility takes no IKEv1, no SHA-1, and no DH group 2.
  for router in fw-edge util-rtr; do
    for setting in "key-exchange ikev2" "proposal 1 hash sha256" "proposal 1 dh-group 19"; do
      router_has "${v}" "${router}" "set vpn ipsec ike-group IKE-1W ${setting}"
    done
  done
done

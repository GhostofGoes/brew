#!/usr/bin/env bash
# Build one image config of images/ for arm64: tools/arm64/build.sh <name> <out dir>
#
# Runs on the phenix host, from the repository root. <out dir> must be a path
# the phenix container sees at the same path (its image directory, such as
# /phenix/images): the stored config, the vmdb and the image are written there.
# The result is <out dir>/<name>-arm64.qc2 with arm64 miniccc in its root
# filesystem (partition 2).
#
#   PHENIX   the phenix command (default: docker exec phenix phenix)
#   MINICCC  an arm64 miniccc on the host (default: copied out of the
#            minimega container's /opt/minimega/bin/miniccc)
#   PYTHON   a Python with PyYAML (default: python3)
set -euo pipefail

name=${1:?usage: tools/arm64/build.sh <name> <out dir>}
out=${2:?usage: tools/arm64/build.sh <name> <out dir>}
read -r -a phenix <<<"${PHENIX:-docker exec phenix phenix}"
python=${PYTHON:-python3}
here=$(cd "$(dirname "$0")" && pwd)
arm=$name-arm64
stage=$out/stage/$arm

mkdir -p "$stage"
"$python" "$here/arm64_image.py" convert "images/$name.yml" "$stage/$arm.yml"

# a rerun builds again from the current config
"${phenix[@]}" config delete "image/$arm" >/dev/null 2>&1 || true
rm -f "$out/$arm.qc2" "$out/$arm.vmdb"
"${phenix[@]}" config create "$stage/$arm.yml"
"${phenix[@]}" image build --dry-run -o "$out" "$arm"
"$python" "$here/arm64_image.py" uefi "$out/$arm.vmdb"
"${phenix[@]}" image build -x -o "$out" "$out/$arm.vmdb"

miniccc=${MINICCC:-}
if [ -z "$miniccc" ]; then
  miniccc=$stage/miniccc
  docker cp minimega:/opt/minimega/bin/miniccc "$miniccc"
fi
"${phenix[@]}" image inject-miniexe "$miniccc" "$out/$arm.qc2:2"
echo "$out/$arm.qc2"

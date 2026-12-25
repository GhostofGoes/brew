# phenix with the CherryMountain Brewery user app and SCORCH components
# (DESIGN.md 16): phenix-app-cherrymountain,
# phenix-scorch-component-plantevent, and phenix-scorch-component-undo.
#
# Build from this directory:
#   docker build -t cherrymountain-phenix apps
#
# The base image already ships phenix-apps (AppBase, ComponentBase) and every
# Python dependency of this package, so it installs with --no-deps. The default
# base is the upstream release v2026.12.02, pinned by digest: the first one whose
# vrouter app gives VyOS an IKE proposal, without which the range's IPsec tunnel does
# not come up. To move it, resolve the digest of the tag and replace both here. A
# release of sandialabs needs no waiting time (.github/CONTRIBUTING.md).
#
# The range runs on the phenix fork (DESIGN.md 16). The fork's published image has
# the phenix-apps of sandialabs' main, not the fork's, so the range builds its own
# base. Name that image with the build argument:
#   docker build --build-arg PHENIX_IMAGE=phenix:cherrymountain \
#     -t cherrymountain-phenix apps
ARG PHENIX_IMAGE=ghcr.io/sandialabs/sceptre-phenix/phenix:v2026.12.02@sha256:071642f3f60e609f7d87f89fdd297f1e3a99dc427ab0737e483ce6b73f69fc40
FROM ${PHENIX_IMAGE}

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

COPY pyproject.toml README.md /opt/cherrymountain-apps/
COPY cherrymountain_apps /opt/cherrymountain-apps/cherrymountain_apps

# Check that phenix finds the executables on PATH (it runs
# phenix-app-<name> and phenix-scorch-component-<type>).
RUN python3 -m pip install --break-system-packages --no-cache-dir --no-deps /opt/cherrymountain-apps \
  && command -v phenix-app-cherrymountain && command -v phenix-scorch-component-plantevent \
  && command -v phenix-scorch-component-undo \
  && python3 -c "import cherrymountain_apps.cherrymountain.app, cherrymountain_apps.plantevent.plantevent, cherrymountain_apps.undo.undo"

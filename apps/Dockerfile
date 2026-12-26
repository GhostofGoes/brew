# phenix with the CherryMountain Brewery user app and SCORCH component
# (DESIGN.md 16): phenix-app-cherrymountain and
# phenix-scorch-component-plantevent.
#
# Build from this directory:
#   docker build -t cherrymountain-phenix apps
#
# The base image already ships phenix-apps (AppBase, ComponentBase) and every
# Python dependency of this package, so it installs with --no-deps. The default
# base is the image that the branch brew of the phenix fork publishes (DESIGN.md 16).
# It has the phenix-apps of that fork's own branch brew: the commit is in the image
# label gov.sandia.phenix.apps-revision, and it has to be the one that prek.toml
# pins for the app tests (tests/integration/dry_run.sh checks it). A later build of
# the same phenix commit moves the tag, so the digest is what counts. To move the
# base, replace the tag and the digest here. The fork needs no waiting time
# (.github/CONTRIBUTING.md). Another base is a build argument:
#   docker build --build-arg PHENIX_IMAGE=<image> -t cherrymountain-phenix apps
ARG PHENIX_IMAGE=ghcr.io/ghostofgoes/sceptre-phenix/phenix:sha-2d2ffa1@sha256:26a0a1e8dc6c3c1220da581916953992c65b3aa889da4dcfbba471876b0147a8
FROM ${PHENIX_IMAGE}

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

COPY pyproject.toml README.md /opt/cherrymountain-apps/
COPY cherrymountain_apps /opt/cherrymountain-apps/cherrymountain_apps

# Check that phenix finds the executables on PATH (it runs
# phenix-app-<name> and phenix-scorch-component-<type>).
RUN python3 -m pip install --break-system-packages --no-cache-dir --no-deps /opt/cherrymountain-apps \
  && command -v phenix-app-cherrymountain && command -v phenix-scorch-component-plantevent \
  && python3 -c "import cherrymountain_apps.cherrymountain.app, cherrymountain_apps.plantevent.plantevent"

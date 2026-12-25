# Linux tool set for the prek hooks of this repository, the same as CI uses.
# .devcontainer/run.sh tags the image with the hash of this file, so every
# input to the image must be in this file (there is no COPY).
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391

LABEL org.opencontainers.image.source="https://github.com/GhostofGoes/brew" \
      org.opencontainers.image.description="Linux tools for the prek hooks of the CherryMountain Brewery range" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

# PREK_VERSION must be at least minimum_prek_version in prek.toml.
ARG PREK_VERSION=0.6.0
ARG UV_VERSION=0.13.13
# The Node version is the one of the cm-fuxa image (images/cm-fuxa.yml). The
# checksums are in https://nodejs.org/dist/v<version>/SHASUMS256.txt.
ARG NODE_VERSION=22.24.0
ARG NODE_SHA256_AMD64=d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2
ARG NODE_SHA256_ARM64=2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152
# From Docker's own repository, the same version as in images/cm-malcolm.yml.
ARG DOCKER_CLI_VERSION=5:29.10.2-1~ubuntu.24.04~noble
# Playwright fixes the build of Chromium that it drives, so this is the version of both.
ARG PLAYWRIGHT_VERSION=1.65.2
ARG DOCKER_APT_FINGERPRINT=9DC858229FC7DD38854AE2D88D81803C0EBFCD88

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# systemd provides systemd-analyze and desktop-file-utils provides
# desktop-file-validate. The Docker CLI lets the hadolint-docker hook start its
# container on the host's Docker daemon. The test hooks need the others: g++
# builds the compiled PLC programs, dnsmasq-base and nftables check the injected
# configs, jq and procps (pgrep) run the injected scripts, and suricata loads
# the detection rules. fonts-dejavu-core and the lib* packages are for Chromium:
# the layout test of cm-viz's pages needs a font, and DejaVu Sans is a wide one.
# hadolint ignore=DL3008
RUN export DEBIAN_FRONTEND=noninteractive \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl desktop-file-utils dnsmasq-base fonts-dejavu-core g++ git git-lfs gnupg jq \
        libasound2t64 libatk-bridge2.0-0t64 libcap2-bin libgbm1 libnss3 libxcomposite1 libxdamage1 \
        libxfixes3 libxkbcommon0 libxrandr2 nftables procps python3 python3-pip python3-venv \
        suricata systemd xz-utils \
    && install -d -m 0755 /etc/apt/keyrings \
    && curl -fsSL -o /etc/apt/keyrings/docker.asc https://download.docker.com/linux/ubuntu/gpg \
    && test "$(gpg --show-keys --fingerprint /etc/apt/keyrings/docker.asc | awk 'NR == 2 { gsub(/ /, ""); print }')" = "$DOCKER_APT_FINGERPRINT" \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
        > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends "docker-ce-cli=${DOCKER_CLI_VERSION}" \
    && rm -rf /var/lib/apt/lists/*

# `nft -c` only checks a ruleset, but it needs CAP_NET_ADMIN, and the container
# does not run as root. Docker must add the capability too: run.sh and
# devcontainer.json do. Without it, nft does not start.
RUN setcap cap_net_admin+ep "$(command -v nft)"

# Node runs the FUXA batch engine and the PLC compiler (strucpp) in the test
# hooks. noble's own package is Node 18, which has had no support since April
# 2025 and is too old for strucpp.
RUN case "$(dpkg --print-architecture)" in \
        amd64) node_arch=x64 node_sha256=$NODE_SHA256_AMD64 ;; \
        arm64) node_arch=arm64 node_sha256=$NODE_SHA256_ARM64 ;; \
        *) echo "no Node checksum for this architecture" >&2; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/node.tar.xz "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${node_arch}.tar.xz" \
    && echo "${node_sha256}  /tmp/node.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1 --no-same-owner \
    && rm /tmp/node.tar.xz

# cm-viz's browser test loads its pages in headless Chromium.
ENV NODE_PATH=/usr/local/lib/node_modules \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN npm install -g --ignore-scripts "playwright@${PLAYWRIGHT_VERSION}" \
    && playwright install --only-shell chromium \
    && npm cache clean --force

RUN pip install --no-cache-dir --break-system-packages "prek==${PREK_VERSION}" "uv==${UV_VERSION}" \
    && git lfs install --system \
    && git config --system --add safe.directory '*'

# run.sh starts the container with the host user's UID, which has no home
# directory in the image. The caches live in /cache, which run.sh mounts as a
# named volume; Docker copies this directory's mode into a new volume.
ENV HOME=/cache/home \
    PREK_HOME=/cache/prek \
    UV_CACHE_DIR=/cache/uv \
    XDG_CACHE_HOME=/cache/xdg
RUN install -d -m 1777 /cache /cache/home /cache/prek /cache/uv /cache/xdg

# Linux tool set for the prek hooks of this repository, the same as CI uses.
# .devcontainer/run.sh tags the image with the hash of this file, so every
# input to the image must be in this file (there is no COPY).
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

LABEL org.opencontainers.image.source="https://github.com/GhostofGoes/brew" \
      org.opencontainers.image.description="Linux tools for the prek hooks of the CherryMountain Brewery range" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

# PREK_VERSION must be at least minimum_prek_version in prek.toml.
ARG PREK_VERSION=0.5.11
ARG UV_VERSION=0.13.10
# The Node version is the one of the cm-fuxa image (images/cm-fuxa.yml). The
# checksums are in https://nodejs.org/dist/v<version>/SHASUMS256.txt.
ARG NODE_VERSION=22.23.5
ARG NODE_SHA256_AMD64=cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8
ARG NODE_SHA256_ARM64=2babb9eb5264860d540849f4b064a6fbdebcdc323657d9d382ce23d313fd5e09
ARG DOCKER_APT_FINGERPRINT=9DC858229FC7DD38854AE2D88D81803C0EBFCD88

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# systemd provides systemd-analyze and desktop-file-utils provides
# desktop-file-validate. The Docker CLI lets the hadolint-docker hook start its
# container on the host's Docker daemon. The test hooks need the others: g++
# builds the compiled PLC programs, dnsmasq-base and nftables check the injected
# configs, jq and procps (pgrep) run the injected scripts, and suricata loads
# the detection rules.
# hadolint ignore=DL3008
RUN export DEBIAN_FRONTEND=noninteractive \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl desktop-file-utils dnsmasq-base g++ git git-lfs gnupg jq \
        libcap2-bin nftables procps python3 python3-pip python3-venv suricata systemd xz-utils \
    && install -d -m 0755 /etc/apt/keyrings \
    && curl -fsSL -o /etc/apt/keyrings/docker.asc https://download.docker.com/linux/ubuntu/gpg \
    && test "$(gpg --show-keys --fingerprint /etc/apt/keyrings/docker.asc | awk 'NR == 2 { gsub(/ /, ""); print }')" = "$DOCKER_APT_FINGERPRINT" \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
        > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends docker-ce-cli \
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

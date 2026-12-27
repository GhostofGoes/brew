#!/usr/bin/env bash
# Run a command in the Linux dev container of this repository.
#
#   .devcontainer/run.sh                         start a shell
#   .devcontainer/run.sh prek run --all-files    run a command
#   .devcontainer/run.sh --print-image           print the image name
#
# The image tag is a hash of .devcontainer/Dockerfile. The script pulls that tag
# from GHCR. It builds the image locally only when the pull fails, for example
# on a branch that changes the Dockerfile.
#
# The checkout is mounted at the same path as on the host, so git works in a
# worktree: the .git file of a worktree names the main checkout by its path.
# The cache volume has one name for each UID, because a cache that one UID
# writes is read-only to the others.
#
# The temporary directory also has the same path as on the host. A test can start a
# container of its own on the host's Docker daemon and mount a temporary directory in it.
#
# The container gets the capability NET_ADMIN for its own network namespace, not for
# the host's: the tests of the nftables rules load them with nft.
#
# Environment:
#   DEVCONTAINER_IMAGE_REPO  image repository (default: the GHCR one of GhostofGoes/brew)
#   DEVCONTAINER_CACHE_DIR   host directory to use as the cache instead of the volume,
#                            so that CI can save a part of it between runs
#   DEVCONTAINER_DOCKER_SOCK Docker socket to mount (default: /var/run/docker.sock)
#   DEVCONTAINER_CA_FILE     PEM file with more CA certificates to trust, for a
#                            network proxy that inspects TLS
# These go to the command when they are set: CI, GITHUB_ACTIONS, PREK_SKIP, PYTEST_ADDOPTS,
# PYTEST_PLUGINS, SKIP, TERM, and ZIZMOR_GITHUB_TOKEN.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
common=$(cd "$root" && cd "$(git rev-parse --git-common-dir)" && pwd)
repo=${DEVCONTAINER_IMAGE_REPO:-ghcr.io/ghostofgoes/brew/devcontainer}
image="$repo:df-$(git -C "$root" hash-object "$here/Dockerfile" | cut -c1-16)"
sock=${DEVCONTAINER_DOCKER_SOCK:-/var/run/docker.sock}

if [ "${1:-}" = "--print-image" ]; then
    echo "$image"
    exit 0
fi

if ! docker image inspect "$image" > /dev/null 2>&1; then
    if ! docker pull -q "$image" > /dev/null 2>&1; then
        echo "run.sh: cannot pull $image, so it is built locally" >&2
        docker build --cache-from "$repo:latest" -t "$image" "$here" >&2
    fi
fi

workdir=$root
cwd=$(pwd -P)
case "$cwd/" in
    "$root"/*) workdir=$cwd ;;
esac

cache="brew-cache-$(id -u)"
if [ -n "${DEVCONTAINER_CACHE_DIR:-}" ]; then
    # The image makes these directories in the volume; a bind mount hides them.
    mkdir -p "$DEVCONTAINER_CACHE_DIR"/{home,prek,uv,xdg}
    cache=$(cd "$DEVCONTAINER_CACHE_DIR" && pwd)
fi

tmp=$(mktemp -d /tmp/brew-devcontainer.XXXXXX)
cleanup() {
    # A signal ends this script, but not the container.
    docker rm -f "$(basename "$tmp")" > /dev/null 2>&1 || true
    # A container that ran as root can leave files that only root can delete.
    if ! rm -rf "$tmp" 2> /dev/null; then
        docker run --rm --user 0 -v "$tmp:$tmp" "$image" find "$tmp" -mindepth 1 -delete || true
        rm -rf "$tmp" || true
    fi
}
trap cleanup EXIT

args=(
    --rm --init --name "$(basename "$tmp")"
    --user "$(id -u):$(id -g)"
    --cap-add NET_ADMIN
    -v "$root:$root"
    -v "$cache:/cache"
    -v "$tmp:$tmp" -e "TMPDIR=$tmp"
    -w "$workdir"
    -e CI -e GITHUB_ACTIONS -e PREK_SKIP -e PYTEST_ADDOPTS -e PYTEST_PLUGINS
    -e SKIP -e TERM
    -e ZIZMOR_GITHUB_TOKEN
)
case "$common/" in
    "$root"/*) ;;
    *) args+=(-v "$common:$common") ;;
esac
if [ -S "$sock" ]; then
    gid=$(docker run --rm -v "$sock:/docker.sock" --entrypoint stat "$image" -c %g /docker.sock)
    args+=(-v "$sock:/var/run/docker.sock" --group-add "$gid")
fi
if [ -t 0 ] && [ -t 1 ]; then
    args+=(-it)
fi

if [ "$#" -eq 0 ]; then
    set -- bash
fi
if [ -n "${DEVCONTAINER_CA_FILE:-}" ]; then
    ca=$(cd "$(dirname "$DEVCONTAINER_CA_FILE")" && pwd)/$(basename "$DEVCONTAINER_CA_FILE")
    args+=(-v "$ca:/etc/devcontainer-ca.pem:ro")
    # shellcheck disable=SC2016 # expanded by the shell in the container
    set -- sh -c '
        bundle="$TMPDIR/devcontainer-ca-bundle.pem"
        cat /etc/ssl/certs/ca-certificates.crt /etc/devcontainer-ca.pem > "$bundle"
        export SSL_CERT_FILE="$bundle" REQUESTS_CA_BUNDLE="$bundle" PIP_CERT="$bundle"
        export GIT_SSL_CAINFO="$bundle" NODE_EXTRA_CA_CERTS=/etc/devcontainer-ca.pem
        exec "$@"' sh "$@"
fi
docker run "${args[@]}" "$image" "$@"

---
description: Clone the phenix fork and this repository, build the phenix container with the range's app, and start phenix and minimega.
tags:
  - role:range-builder
  - component:phenix
  - component:minimega
---

# Install phenix

## Get the code

The range runs on a fork of phenix (branch `ci-e2e-minimega`), which has fixes that upstream
phenix doesn't have yet.

Clone the fork into a work directory of your choice, for example your home directory. The
build below runs from that clone. Then clone this repository to `/phenix/brew` and link its
`topology/` directory:

```shell
git clone -b ci-e2e-minimega https://github.com/GhostofGoes/sceptre-phenix.git

sudo mkdir -p /phenix && sudo chown "$USER" /phenix
git clone https://github.com/GhostofGoes/brew.git /phenix/brew
git -C /phenix/brew lfs pull
mkdir -p /phenix/topologies
ln -s ../brew/topology /phenix/topologies/cherrymountain-brewery
```

The range is the `topology/` directory of the clone. The link puts it at
`/phenix/topologies/cherrymountain-brewery`, and the `cherrymountain` app reads that path from
inside the phenix container.

**Keep the clone under `/phenix`.** The container sees `/phenix` at the same path and nothing
else of the host, so a link to a clone somewhere else doesn't work in the container. A copy of
`topology/` at that path works too, but then `git pull` doesn't update the range.

Make sure Git LFS fetched the PLC programs. A file of about 130 bytes is only a pointer, not
the program:

```shell
ls -l /phenix/topologies/cherrymountain-brewery/phenix-injects/openplc/plc-cellar.zip   # about 100 KB
```

## Build and start phenix

Run these commands from the work directory that holds the `sceptre-phenix` clone.

1. Build the phenix image from the fork, with the apps of the fork. The build takes about 20
   minutes. It needs BuildKit, which current Docker uses by default. `MM` is the version of
   minimega that the fork is tested with.

    ```shell
    cd sceptre-phenix
    MM=$(cut -c1-7 .github/e2e/minimega.ref)
    docker build -f docker/Dockerfile \
      --build-arg MM_MIN_REV="$MM" \
      --build-arg APPS_REPO=github.com/GhostofGoes/sceptre-phenix-apps \
      --build-arg APPS_BRANCH=ci-e2e-minimega \
      -t phenix:cherrymountain .
    ```

    This build takes the newest commit of the apps branch. The tests of this repository ran
    with one particular commit of it. If the app of the range fails with a newer one, build
    again with this line added:

    ```shell
      --build-arg APPS_REF=4bde0bd0a79b9d279c43ad7015b2c043a19d19d7 \
    ```

2. Add the app of the range (`cherrymountain`) and its SCORCH components (`plantevent` and
   `undo`) on top.

    ```shell
    docker build --build-arg PHENIX_IMAGE=phenix:cherrymountain \
      -t cherrymountain-phenix /phenix/brew/apps
    ```

3. Tell Compose to use that image and that minimega, then start the two. With the override
   file, you don't edit the `docker-compose.yml` of the fork, which starts the newest release
   of minimega.

    ```shell
    cd docker
    MM=$(cut -c1-7 ../.github/e2e/minimega.ref)
    cat > docker-compose.override.yml <<EOF
    services:
      phenix:
        image: cherrymountain-phenix
      minimega:
        image: ghcr.io/sandia-minimega/minimega:$MM
    EOF
    docker compose up -d phenix minimega
    docker exec phenix phenix experiment apps
    ```

The last command must list `cherrymountain`, `ot-sim`, `helics`, `mirror`, `wireguard`, and
`protonuke`.

The Compose file of the fork also describes Elasticsearch and Kibana. The range doesn't use
them, and Elasticsearch takes up to half of the host's memory, which is why the command names
the two containers to start. If they're running already, remove them with
`docker compose rm -sf es kibana volume-permissions-manager`.

The phenix web page is now at `http://<host>:3000`, where `<host>` is the name or the address
of the phenix host.

!!! warning

    The page has no login in this setup, so keep the host on a network that you trust.

Next: [Pull the VM images](images.md).

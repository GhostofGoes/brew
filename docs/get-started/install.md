---
description: Clone the phenix fork and this repository, add the range's app to the phenix image, and start phenix and minimega.
tags:
  - role:range-builder
  - component:phenix
  - component:minimega
---

# Install phenix

## Get the code

The range runs on forks of phenix, of the phenix apps, and of minimega. The branch `brew` of
each fork has fixes that upstream doesn't have yet. **You don't build the forks.** The next
section gets their images.

Clone the phenix fork into a work directory of your choice, for example your home directory.
You need it only for its Compose file, which starts the containers. Then clone this repository
to `/phenix/brew` and link its `topology/` directory:

```shell
git clone --depth 1 -b brew https://github.com/GhostofGoes/sceptre-phenix.git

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

## Get and start phenix

If the host has the range from an earlier version of this page, do
[Update an existing range](#update-an-existing-range) instead.

Run these commands from the work directory that holds the `sceptre-phenix` clone.

1. Add the app of the range (`cherrymountain`) and its SCORCH component (`plantevent`) to the
   phenix image of the fork. Docker gets the image of the fork first, about 1 GB. The
   `Dockerfile` names its exact version.

    ```shell
    docker build -t cherrymountain-phenix /phenix/brew/apps
    ```

2. Tell Compose to use that image, and the minimega that the range is tested with. Then start
   the two. Compose reads the names from the file `.env`, so you don't edit the
   `docker-compose.yml` of the fork.

    ```shell
    cd sceptre-phenix/docker
    cat > .env <<EOF
    PHENIX_IMAGE=cherrymountain-phenix
    MINIMEGA_IMAGE=ghcr.io/ghostofgoes/minimega:a3d0355@sha256:e3fab149a9ca7b79cb3b68689ea00149553ae1a49f2d5312234a74fc7a2d7c6e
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

**Don't run `docker compose pull`.** The image `cherrymountain-phenix` is only on your host.

The phenix web page is now at `http://<host>:3000`, where `<host>` is the name or the address
of the phenix host.

!!! warning

    The page has no login in this setup, so keep the host on a network that you trust.

Next: [Pull the VM images](images.md).

## Update an existing range

Do these steps after you pull a newer version of this repository, and also if you set the
range up with an earlier version of this page. The new containers replace the old ones. The
experiments and the VM images stay.

1. Stop the experiment that runs. A new minimega container ends every VM. The first command
   shows the names of the experiments and which one runs.

    ```shell
    docker exec phenix phenix experiment list
    docker exec phenix phenix experiment stop <experiment>
    ```

2. Get the new version of this repository:

    ```shell
    git -C /phenix/brew pull
    git -C /phenix/brew lfs pull
    ```

3. Go to the `sceptre-phenix` clone and move it to the present branch `brew`. That branch is
   rebased from time to time, so `git pull` doesn't work in the clone. An earlier version of
   this page made the file `docker-compose.override.yml`. Remove it, because Compose prefers
   it to `.env`.

    ```shell
    cd sceptre-phenix
    rm -f docker/docker-compose.override.yml
    git fetch --depth 1 origin brew
    git checkout -B brew FETCH_HEAD
    cd ..
    ```

4. Do the two steps of [Get and start phenix](#get-and-start-phenix) again.
   `docker compose up` then replaces the two containers.
5. [Pull the VM images](images.md) of your variant again. The configuration of the range uses
   programs and scripts that an older image doesn't have. You can keep the images only if
   `git pull` in step 2 changed nothing in `images/`.
6. [Start the range](start.md) with `workflow apply`, and not with `phenix experiment start`.
   The apply updates the experiment that phenix stored, which can name parts of the range
   that no longer exist.

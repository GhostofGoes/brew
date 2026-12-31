---
description: Pull the range's VM images from the GitHub Container Registry with oras, or build one yourself when you can't pull it.
tags:
  - role:range-builder
  - component:phenix
  - component:kali-purple
  - component:vyos
---

# Pull the VM images

Each type of VM has an image config in `images/`. The
[Images workflow](https://github.com/GhostofGoes/brew/actions/workflows/images.yml) builds
every config and the VyOS router image, and publishes each one to the GitHub Container
Registry. You pull the images from there. You don't build anything on the host, with one
exception: `full` also needs Kali Purple, which the workflow doesn't publish
([Kali Purple](#kali-purple-full-only)).

The images are public, so `oras` needs no sign-in. `oras pull` writes `<name>.qc2` into the
current directory:

=== "ci"

    ```shell
    mkdir -p /phenix/images && cd /phenix/images
    pull_images() {
      for image in "$@"; do oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"; done
    }
    pull_images cm-sim cm-otsim cm-openplc cm-fuxa
    ```

=== "ferrofire"

    ```shell
    mkdir -p /phenix/images && cd /phenix/images
    pull_images() {
      for image in "$@"; do oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"; done
    }
    pull_images cm-sim cm-otsim cm-ferrofire cm-openplc cm-fuxa
    ```

    `cm-otsim` is for `ci`, which this guide starts first.

=== "lite"

    ```shell
    mkdir -p /phenix/images && cd /phenix/images
    pull_images() {
      for image in "$@"; do oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"; done
    }
    pull_images cm-sim cm-otsim cm-openplc cm-fuxa
    pull_images cm-svc cm-svc-protonuke cm-historian cm-desktop cm-ews vyos
    ```

=== "full"

    ```shell
    mkdir -p /phenix/images && cd /phenix/images
    pull_images() {
      for image in "$@"; do oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"; done
    }
    pull_images cm-sim cm-otsim cm-openplc cm-fuxa
    pull_images cm-svc cm-svc-protonuke cm-historian cm-desktop cm-ews vyos
    pull_images cm-guacamole cm-wireguard cm-wazuh cm-malcolm
    ```

    Then build [Kali Purple](#kali-purple-full-only), or leave `soc-purple` out.

| Variant | Images |
|---|---|
| `ci` | `cm-sim` `cm-otsim` `cm-openplc` `cm-fuxa` |
| `ferrofire` | The `ci` images, with `cm-ferrofire` in place of `cm-otsim` |
| `lite` | The `ci` images, and `cm-svc` `cm-svc-protonuke` `cm-historian` `cm-desktop` `cm-ews` `vyos` |
| `full` | The `lite` images, and `cm-guacamole` `cm-wireguard` `cm-wazuh` `cm-malcolm`, plus Kali Purple, which you build |

[Images](../reference/images.md) says what's inside each one.

## Things worth knowing about the published images

- **Tags.** `latest` is the newest build from `main`. Each build also has the first seven
  characters of its commit as a tag. A build from a different branch has the name of the
  branch as a tag (`<name>.qc2:<branch>`). Pull the tag of the branch you cloned.
- **Monthly rebuild.** The workflow builds every image again once a month. A rebuild gets the
  current `miniccc`, the current VyOS rolling release, and the newest version of each package
  that a config doesn't pin.
- **miniccc and protonuke are already in the images.** `miniccc` is the agent that phenix uses
  to reach into a VM, and every image has it. `protonuke` makes the stand-in internet traffic,
  and `cm-desktop` and `cm-svc-protonuke` have it (`cm-svc-protonuke` is a copy of `cm-svc`
  with protonuke added). The workflow builds the two programs from the commit of the minimega
  fork that the phenix fork pins (`.github/e2e/minimega.ref`).
- **Contents.** The package page of an image names the commit of this repository that the
  image was built from. `cm-sim` has the simulation of the commit that `CM_REF` names in
  `images/cm-sim.yml`.
- **You don't need `cm-sensor`.** The workflow publishes it too, but none of these variants
  uses it. It's the image of the Malcolm sensor at three sites of
  [the multi-site fleet](../multisite/index.md): it captures traffic there and sends its
  records to the Malcolm of the head office. `latest` has Malcolm 26.12.1, the version that
  the sensor's first-boot files are for, and nobody has booted it yet. Don't pull the tag
  `feat-multisite`: it's an older build with Malcolm 26.10.0, which doesn't fit those files.

### If the miniccc versions don't match

The `miniccc` of an image can be from another version than your minimega. (The description on
the package page of the image names its version.) minimega then writes a warning about a
mismatched version for each VM, and still accepts the VM. If the VMs report to phenix, ignore
the warning. If a VM doesn't report, put the copy of your minimega into the image. Do this
while no VM runs from the image:

```shell
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/miniccc /phenix/images/cm-sim.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-desktop.qc2
```

minimega reads the two programs in its own container, so you don't build or copy them. This
doesn't work on `vyos.qc2`. Build that image yourself instead.

## Build an image yourself

This is the backup plan. A pull takes minutes, and a build of every image takes hours. Build
an image on the host only when:

- You changed an image config and want to test the image before you push the change.
- The host can't reach `ghcr.io`, or a published image is missing.
- You need a `vyos.qc2` with the `miniccc` of your minimega.
- You run `full` with its Kali Purple workstation.

A build is the same three commands for every image config. It runs inside the phenix
container and needs internet access. It doesn't need KVM. The last command puts the `miniccc`
of your minimega into the image. This example builds the four `ci` images. For a different
image, put its name in the list:

```shell
build_image() {
  docker exec phenix phenix config create "/phenix/brew/images/$1.yml"
  docker exec phenix phenix image build -o /phenix/images -c -x "$1"
  docker exec phenix phenix image inject-miniexe /opt/minimega/bin/miniccc "/phenix/images/$1.qc2"
}
for image in cm-sim cm-otsim cm-openplc cm-fuxa; do build_image "$image"; done    # ci
```

Two images get protonuke:

```shell
cp /phenix/images/cm-svc.qc2 /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-desktop.qc2
```

The VyOS router image has its own script in another repository. It needs `make`
(`sudo apt install -y make`) and a copy of `miniccc` in `/phenix`, which it finds by itself:

```shell
docker cp minimega:/opt/minimega/bin/miniccc /phenix/
git clone -b ci-e2e-minimega https://github.com/GhostofGoes/sceptre-phenix-images.git
cd sceptre-phenix-images && sudo make vyos && sudo mv vyos.qc2 /phenix/images/
```

Some things worth knowing:

- `cm-malcolm` (64 GB) is the slowest by far. `cm-desktop` and `cm-ews` install a desktop and
  also take a long time.
- A build puts `<name>.tar` (a cache of the base system) and `<name>.log` beside the image. If
  a build fails, read the log. Delete the `.tar` to save disk space, or after you change the
  package list of an image.
- To build an image again, run `docker exec phenix phenix image delete <name>` first.
  `phenix config create` fails when the config already exists.
- `cm-sim` installs the simulation from this repository at the commit that `CM_REF` names in
  `images/cm-sim.yml`, so that commit must be on GitHub.
- A change to a config on `main` starts the Images workflow, which publishes the image again.
  To publish the images of a different branch, run the workflow on that branch from the
  Actions page.

### Kali Purple (full only)

`full` also needs the Kali Purple image of `soc-purple`. It isn't one of the image configs of
this range, and the Images workflow doesn't publish it. The recipe is in
`sandialabs/sceptre-phenix-images`.

**Build it from the release `v2026.12.03` of that repository.** The recipe of `v2026.12.10`
and later also installs Malcolm in the image, has a disk of 160 GB, and wants 8 or more cores
and 32 GB of memory. `soc-purple` has 4 cores and 24 GB, and the range has its own Malcolm
(the node `malcolm`).

Clone the repository under `/phenix`, since the phenix container builds the image and sees no
other directory of the host. The build needs `make`, internet access, and a copy of `miniccc`
in `/phenix`. `make kali-purple-bundle` stages about 2 GB of container images with the Docker
of the host. With these in the VM image, parseus installs at first boot without a network,
which matters because the range has no route to the internet.

The build takes the newest version of parseus. That's on purpose, so don't set `PARSEUS_REF`.
Two builds can thus have different versions. **Keep a copy of a `kali-purple.qc2` that works.**

```shell
sudo apt install -y make
docker cp minimega:/opt/minimega/bin/miniccc /phenix/
git clone -b v2026.12.03 https://github.com/sandialabs/sceptre-phenix-images.git /phenix/kali-images
cd /phenix/kali-images
make kali-purple-bundle
make kali-purple PARSEUS_OFFLINE=1 && sudo mv kali-purple.qc2 /phenix/images/
```

Without this image, leave `soc-purple` out
([Running full on a smaller host](variants.md#running-full-on-a-smaller-host)).

Next: [Start the range](start.md).

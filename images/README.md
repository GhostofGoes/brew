# phenix images

One phenix `Image` config per VM role of the CherryMountain Brewery topology.
This file has one section per image, in a fixed order: purpose, base,
contents, build, used by, and pinned versions. Add a section here in the same
change that adds an image config.

Each file is the stored form of an image (what `phenix config get image/<name>`
prints). The `POSTBUILD_*` scripts in them are verbatim copies of the defaults
that `phenix image create` adds (`src/go/api/image/constants.go`), so the lint
hooks skip them. Only the `INSTALL_*` scripts are ours: `INSTALL_UPDATES`, which is
the same in every config, `INSTALL_SSHD_HARDENING` ([SSH hardening](#ssh-hardening)),
and the scripts of the image itself. phenix changes a default now and then, and a
copy does not follow it. The Images workflow warns when they differ. With a checkout
of the phenix fork beside this repository, this command prints the difference:

```shell
python3 tools/ci/check_image_defaults.py ../sceptre-phenix/src/go/api/image/constants.go images/cm-*.yml
```

Every image is Ubuntu 24.04 (noble), qcow2, built from the
`us.archive.ubuntu.com` mirror with the `main restricted universe multiverse`
components. All are `minbase` except `cm-desktop` and `cm-ews`, which are
`mingui` (xubuntu, with the phenix GUI autologin). `phenix config create`
stores a config as it is, and only `phenix image create` adds a variant's
packages, so those two files list `xubuntu-desktop`, `wmctrl`, and `xdotool`
themselves. They share this package set: `ca-certificates chrony curl dbus
ethtool init initramfs-tools iproute2 iputils-ping isc-dhcp-client less
linux-headers-generic linux-image-generic ncat net-tools netbase nftables
openssh-server procps rsync ssh tcpdump tmux vim wget`. The sections list only
what each image adds.

debootstrap installs from one suite, the release pocket of April 2024. So
`INSTALL_UPDATES`, the first script of every config, adds `noble-updates` and
`noble-security` from the same mirror, upgrades every package, and removes the
release kernel, so that grub has one kernel to boot. It puts the empty
`linux-firmware-minimal` in the place of `linux-firmware` (firmware for physical
devices, about 660 MB), which a VM does not use, and it keeps the build host's
system out of the boot menu. A new config takes the same script; a test compares
the copies. The base is not pinned: an image has the updates of the day of its
build (on 2026-12-24, `openssh-server` 1:9.6p1-3ubuntu13.20 and kernel
6.8.0-163). Not every package gets its fixes this way: `xrdp` (`cm-ews`),
`mosquitto` (`cm-historian`), and `wireshark` (`cm-ews`) are in universe, where
Ubuntu publishes most security fixes through Ubuntu Pro alone, or not at all. That is
an accepted weakness of the lab
([DESIGN.md §19](../docs/range/risks.md)).

## Get an image

**Pull it.** The [Images workflow](../.github/workflows/images.yml) builds every
config here and publishes the image to the GitHub Container Registry. It builds
a config again when a commit on `main` changes it, and it builds every config
again one time each month (for the parts that a config does not pin). Pull an image with
[oras](https://oras.land/docs/installation), which needs no sign-in for these
images. The command writes `<name>.qc2` into the current directory:

```shell
oras pull ghcr.io/ghostofgoes/brew/<name>.qc2:latest
```

- The tag `latest` is the newest build from `main`. Each build also has the
  first seven characters of its commit as a tag, and a build from another
  branch (a manual run of the workflow) has the name of the branch as a tag.
- A published image already has `miniccc`. `cm-desktop` also has `protonuke`,
  and `cm-svc-protonuke.qc2` is published too: the copy of `cm-svc` with
  `protonuke` that inet-traffic runs. The workflow builds both programs from
  the commit of the minimega fork that the phenix fork pins
  (`.github/e2e/minimega.ref`).
  A minimega of another version logs a warning about `miniccc` and still accepts
  the VM. If a VM does not report, put the copy of your minimega into the image
  with the `inject-miniexe` command below, while no VM runs from the image.
- The workflow also publishes `vyos.qc2`, the router image that the images
  repository's script builds.

**Or build it.** Build an image yourself when you changed its config. Build it
from the repository root, in the phenix container (it has
vmdb2 and debootstrap; the build itself needs internet access and no
`/dev/kvm`, and `inject-miniexe` needs minimega running). The result is
`<dir>/<name>.qc2`. Replace `<name>` with the image name:

```shell
phenix config create images/<name>.yml
phenix image build -o <dir> -c -x <name>
phenix image inject-miniexe /opt/minimega/bin/miniccc <dir>/<name>.qc2
```

`inject-miniexe` adds `miniccc`, which SoH, cc, and SCORCH need (DESIGN.md
15.7). phenix passes the path to minimega, which reads the program in its own
container, so it is the `miniccc` of the minimega that runs. The topology refers
to the result as `<name>.qc2`.

The lint hooks (see `prek.toml`) check these files against the sceptre-phenix
`Image` schema, run shellcheck on every `INSTALL_*` script, and run
`systemd-analyze verify` plus an exposure limit on the units those scripts
write. A drop-in for a package's unit is verified too, on a stub of that unit.

How phenix runs the scripts, which every `INSTALL_*` script must allow for:

- phenix joins the scripts of `script_order` into one script and drops its
  blank lines. vmdb2 runs it with `sh -ec` in the image's chroot, and `sh` is
  dash on Ubuntu: no bash syntax, one failed command ends the build, and a
  variable or a `cd` of one script carries into the next.
- vmdb2 renders the script with Jinja2 first, so `{{`, `{%`, and `{#` (as in
  `${#name}`) must not appear.
- `phenix config create` replaces each `${NAME}` and `${NAME:default}` with a
  value from `-e`, an `--env-file`, or the shell, or with the default. A name with
  no value and no default is an error, and `${NAME:}` allows an empty value. Write
  a shell variable as `$NAME`, or `$${NAME}` to keep the text `${NAME}`.
- The chroot has `/proc`, `/sys`, `/dev`, and the build host's `/run`, and the
  host's `resolv.conf`. No systemd runs in it: `systemctl enable` and
  `disable` work. The package scripts' `start` does nothing, because
  `systemctl` sees the chroot ("Running in chroot, ignoring"). A script that
  looks for systemd itself, in `/run` or `/proc`, finds the build host's when
  the host has one, as OpenPLC's `install.sh` does.
- With `-c`, vmdb2 keeps the debootstrapped root with the `packages` list
  installed in `<dir>/<name>.tar` and starts the next build from it. Delete
  that file after a change to `packages`.

The image lint hook checks the first three points and the `mingui` packages.
Build in the phenix container: `xubuntu-desktop` recommends Ubuntu's `firefox`
and `thunderbird` packages, which install a snap through the host's snapd when
the build host has one (`/run/snapd.socket`), and skip it when it has none. On
the runner of the Images workflow, which has one, the snaps land on the runner
and not in the image.

**Or build it for arm64.** `tools/arm64/build.sh <name> <dir>` builds
`<dir>/<name>-arm64.qc2` from the same config, for an arm64 phenix host (such
as an Apple Silicon rig). `tools/arm64/arm64_image.py` writes the config
`<name>-arm64`: the Ubuntu ports mirror, arm64 in the apt sources that pin an
architecture, and per-image substitutions such as cm-fuxa's Node tarball. It
fails when an architecture name is left in the config, naming the line. The
build then rewrites the vmdb for a UEFI boot (GPT, an EFI system partition, grub
for UEFI) and injects arm64 `miniccc` into partition 2:

```shell
tools/arm64/build.sh cm-sim /phenix/images
```

Run it on the phenix host from the repository root. `<dir>` must be a path the
phenix container sees at the same path. `PHENIX` is the phenix command
(default `docker exec phenix phenix`) and `MINICCC` an arm64 `miniccc` (default:
the one in the `minimega` container). It builds without the rootfs cache.

Only cm-sim, cm-otsim, cm-openplc and cm-fuxa (the ci variant) are reported to have
been built for arm64, on an Apple Silicon Lima rig, and to have come up healthy there
under burger. The only source is the commit that added this tool (`674cb51`,
2026-11-30). It does not say what burger is, and the configs have changed since
([Status in DESIGN.md](../docs/known-limits.md)). A topology runs them with
the arm64 hardware block: `cpu: host`, `virtio` drives with
`inject_partition: 2`, `machine: virt`, and the AAVMF firmware. The Images
workflow does not publish arm64 images yet. The converter also has the rules
for cm-ferrofire (the aarch64 rustup and HELICS downloads, with their
checksums), which has not been built for arm64.

## The brand

No image carries the mark, the wallpaper, or a color of the brand ([brand/](../brand/README.md)):
the images are built without this repository, so the brand reaches the VMs as injections at
boot, from the copies `sync.py` keeps in `topology/phenix-injects/brand/`. The image configs only
provide what those injections need, and the verbatim `POSTBUILD_*` defaults are untouched.

| Image | What the brand does there | What the image provides |
|---|---|---|
| `cm-fuxa` | The tab icon over `/opt/fuxa/client/dist/favicon.ico`, the mark at `/opt/fuxa/server/_images/Brand/icon.svg`, and `66-fuxa-brand.sh` writes the page title into `client/dist/index.html` | FUXA at the pinned commit, which tracks its built client in `client/dist` and serves `server/_images` at `/_images` |
| `cm-historian`, `cm-sim` | `cm-grafana-brand` copies the mark, tab icon, touch icon, and sign-in background over Grafana's own image files under `/usr/share/grafana/public` (checked against the `grafana_13.3.4` package, the version the images pin) | Grafana from the vendor's APT repository. `cm-sim` no longer carries the ground-truth dashboard: the app renders and injects it with the series colors |
| `cm-desktop`, `cm-ews` | The wallpaper at `/usr/share/backgrounds/cherrymountain.png` and `cm-brand-wallpaper` (an XDG autostart entry) set it for every session, the vendor's xrdp session on `ews` included | `/root/.init.sh` (the phenix `POSTBUILD_GUI` default) sets its stock wallpaper ten seconds after login on `monitorVirtual-1`; the autostart script looks again until its wallpaper has stayed. The desktops run 1440x900, so they take the 1920x1080 wallpaper |
| `cm-ews` | `cm-brand-xrdp` sets the title, colors, and logo of xrdp's login screen in the `[Globals]` section of `/etc/xrdp/xrdp.ini` at boot, then restarts xrdp | `xrdp` from noble (0.9.24), whose `xrdp.ini` has those keys and which reads a BMP logo |
| `cm-guacamole` | The branding extension `cherrymountain-brand.jar` is mounted into the `guacamole/guacamole:1.6.0` container by `docker-compose.yml` | Nothing: the extension is read by the container's entrypoint |

Not branded, because they are not the brewery's screens: Malcolm and Wazuh (a SOC's own
tools), the OpenPLC runtime's web interface (a PLC's own), and InfluxDB's.

## cm-sim

- **Purpose:** the simulation nodes: the HELICS root broker, the
  cherrymountain_sim federates, and on sim-ctl the ground truth (DESIGN.md
  9.5).
- **Base:** the shared noble `minbase` image plus `gnupg`, `jq`, `logrotate`,
  `python3`, `python3-venv`, and `python3-pip`, 16 GB disk (the OpenSearch package alone
  is about 1 GB).
- **Contents:**
  - A venv at `/opt/cherrymountain/venv` with the `helics` wheel (which also
    ships `helics_broker`, `helics_app`, `helics_player`, and
    `helics_recorder`, linked into `/usr/local/bin`) and the
    `cherrymountain-sim[power]` package from this repository's `sim/`
    directory at `CM_REF`, which brings `pydantic`, SimPy, and
    OpenDSSDirect.py. SciPy, PackMLpy, and `ht` are test-only and not
    installed.
  - cm-viz (`cherrymountain-viz` from this repository's `viz/` at `CM_REF`, with
    three.js vendored in the package) and `websockets`, in the same venv. The
    `cherrymountain` app injects its unit on sim-ctl only.
  - OpenSearch (single node, `0.0.0.0:9200`, security plugin disabled, 2 GB
    heap) for the ground-truth indexes `cherrymountain-truth-*`.
  - Grafana with the `grafana-opensearch-datasource` plugin and a provisioned
    "Ground truth" data source on `127.0.0.1:9200`. The dashboard is not in the
    image: the `cherrymountain` app renders `cm-ground-truth.json` (its lines take
    the brand's series colors) and injects it with `ground-truth.env`. Grafana
    serves an anonymous read-only view on port 3000; the admin password comes
    from `ground-truth.env`.
  - Both units carry a drop-in with
    `ConditionPathExists=/etc/cherrymountain/ground-truth.env`. The
    `cherrymountain` app injects that file on sim-ctl in the full and lite
    variants only, so the other sim nodes and the ci variant never start them.
  - `/etc/cherrymountain`. The federate unit (`cm-federate@.service`), its
    settings, and `helics.json` are injected by the `cherrymountain` app (the
    ci topology still injects `cm-cellar.service` statically).
- **Build:** the commands above, with `<name>` set to `cm-sim`. The build
  downloads from PyPI, GitHub, `artifacts.opensearch.org`, `apt.grafana.com`,
  and `grafana.com`.
- **Used by:** `sim-ctl`, `sim-process`, `sim-power`, and `sim-building` (ci:
  `sim-ctl` and `sim-process`).
- **Pinned versions:** `helics==3.6.1`; `CM_REF` (a commit of this repository)
  with `CM_SIM_TREE` and `CM_VIZ_TREE`, the git tree ids of the two packages
  (`sim/cherrymountain_sim`, `viz/cherrymountain_viz`) at that commit. After a
  change to either package, a second commit moves all three
  (`git rev-parse <commit>:sim/cherrymountain_sim`); a test fails until it
  does, because federates of an older `sim/` stop on the names of a newer
  `helics.json`;
  `opensearch=3.10.1` (apt, held; repository key
  `A8B2D9E04CD51FEF6AA2DB53BA81D99981191457`); Grafana `13.3.4` (repository key
  `B53AE77BADB630A683046005963FA27710458545`); `grafana-opensearch-datasource`
  `2.34.9`; `websockets==17.4`. OpenDSSDirect.py follows the package's `~=0.9.4`.
  A constraints list in the script holds every package that pip puts in the venv. It
  fits the ranges in `sim/pyproject.toml` and `viz/pyproject.toml` (a test checks
  that), and the build stops when `CM_REF` names a commit with other ranges.
- **Ground-truth timestamps** (`@timestamp`) are the wall clock, the same clock
  Malcolm and Wazuh stamp their records with; the simulated date and time is in
  `sim_time`. The dashboard opens on a two-day window around now.
- **Also in the image:** a start timeout of 300 s and a restart for OpenSearch
  (the package gives it 75 s and none), and a logrotate rule for the HELICS logs
  in `/var/log`.

## cm-otsim

- **Purpose:** ot-sim field devices: the remote I/O servers (`fd-server`) that
  speak Modbus to the PLCs and HELICS to the simulation, the BAS controllers
  that speak BACnet/IP, the DER gateway (`rtu-der`, a FEP with a DNP3
  outstation), and the utility DNP3 master.
- **Base:** the shared noble `minbase` image plus the ot-sim build
  dependencies, 10 GB disk. At the end `cmake`, `git`, Go, `g++`, and the
  `-dev` packages of the libraries are purged. `gcc` with `libc6-dev`, `make`,
  and `pip` stay, and so do `libczmq4`, `libzmq5`, and `libxml2`.
- **Contents:**
  - ot-sim built from source and installed under `/usr/local`, with the recipe
    the `otsim-noble` spike verified (DESIGN.md 12.3): the C message bus, the
    C++ DNP3 module (opendnp3 3.1.2) and the end-to-end DNP3 master
    `ot-sim-e2e-dnp3-master` (`-DBUILD_E2E=ON`; pydnp3 does not build on
    noble), the Go cpu, modbus, logic, and telnet modules, which are the ones
    the range runs, and the Python modules.
  - A venv at `/opt/otsim-venv` with `helics` and the ot-sim Python package,
    with `pyzmq` rebuilt from source (`--no-binary`) against the system
    libzmq. The build fails if the wheel's bundled libzmq survives.
  - `ot-sim.service`, which starts the CPU module after `phenix.service` and
    stays inactive until the ot-sim app injects `/etc/ot-sim/config.xml`.
  - BACpypes3 and pydantic in the same venv, for the BACnet module of the
    bas-* devices. The module itself is not in the image: the `cherrymountain`
    app injects `topology/phenix-injects/otsim/cm_otsim_bacnet.py` to
    `/usr/local/lib/cm-otsim/` and adds it to the device's `config.xml`
    ([topology/phenix-injects/otsim/README.md](../topology/phenix-injects/otsim/README.md)), so
    a change to the module needs no image rebuild.
- **Build:** the commands above, with `<name>` set to `cm-otsim`. The build
  needs network access: it clones ot-sim and downloads the opendnp3 archives,
  the Go modules, and the Python packages. noble's own Go builds the four Go
  modules, and `GOTOOLCHAIN=local` fails the build when one asks for a newer Go.
- **Used by:** every ot-sim node: the rio-* devices, glycol-chiller, the
  FIELD-PWR devices, rtu-der, utility-derms, and the bas-* devices (ci:
  `rio-cellar`).
- **Pinned versions:** `OTSIM_REF=15ce846f2519e01d0113c2cc67f4ab4ae2a0c4da`,
  `helics==3.6.1`, `bacpypes3==0.1.1`, and `pydantic==2.14.4`. A constraints
  list in the script holds every other package that pip puts in the venv
  ([Python packages](#python-packages)).
- **Patched:** the I/O module, in five ways (`tests/otsim/` runs it with a broker):
  - It sends every value on each HELICS step (`FULL_STATUS_STEPS = 1`). At this
    commit it would send an unchanged value only on every 60th step, and a Modbus
    write that the simulation refuses would read back as accepted until then
    (DESIGN.md 12.3).
  - It leaves the HELICS federation at SIGTERM (`systemctl stop ot-sim`).
  - It does not try to join a federation again (DESIGN.md 15.9). The unit's
    `RuntimeDirectory` holds the note that it has joined one; `systemctl stop` removes it,
    and so does `cm-federation`, which starts the module, before each new federation.
  - It ends when its HELICS thread fails. ot-sim keeps the process, and `cm-federation`
    would not see that the device is lost.
  - It sends no value that has not come yet. HELICS reads true and -1e49 for one that
    nobody publishes, for example after a federation formed without a VM that is gone.

## cm-ferrofire

- **Purpose:** a ferrofire field device: the remote I/O of the
  [ferrofire variant](../docs/range/ferrofire.md), which runs
  [ferrofire](https://github.com/adamsrnmsu/ferrofire) in place of ot-sim.
  `ferrofire field-device` is one program that speaks Modbus to the PLC and
  HELICS to the simulation.
- **Base:** the shared noble `minbase` image, 10 GB disk. The build tools
  (`build-essential`, `git`) and the Rust toolchain are removed at the end.
  The binary needs only glibc.
- **Contents:**
  - `/usr/local/bin/ferrofire`, built from source with the default features,
    at the commit of ferrofire's nightly release of 2026-12-28. The build stops
    if the source has no JSON commands, the `<format>json</format>` element
    that makes a device send its writes in the form the plant model reads. The
    editor of `ferrofire studio` is not in it (it needs Node to build).
  - `/usr/local/share/doc/ferrofire/`: `BUILD` with the commit, and ferrofire's
    `LICENSE` and `NOTICE`. `ferrofire --version` prints 2026.12.22, the last
    release, for a nightly too.
  - The HELICS shared library at `/opt/helics/lib64/libhelics.so`, with the
    libzmq that it bundles. ferrofire does not link HELICS. It loads the
    library at run time from `FERROFIRE_HELICS_LIB`, which the unit sets.
  - `ferrofire.service`, which starts the device after `phenix.service` and
    stays inactive until the topology injects `/etc/ferrofire/config.xml`
    (with `helics.json` beside it). The device runs as a dynamic user with
    `CAP_NET_BIND_SERVICE` alone, for Modbus on port 502. Its control port is
    127.0.0.1:1340.
  - Python, for `cm-federation`. The `cherrymountain` app injects that program
    and `/etc/default/ferrofire`, whose `FEDERATION_MEMBER` the unit puts
    before the command of the device. Without the file, the unit runs the
    device alone.
- **Build:** the commands above, with `<name>` set to `cm-ferrofire`. The build
  needs network access: it downloads rustup, the compiler that the commit's
  `rust-toolchain.toml` names, the crates, and the HELICS release.
- **Used by:** `rio-cellar` of the ferrofire variant.
- **Pinned versions:** `FERROFIRE_REF=97d2d8586e496b8c706ac4d353b261463c56c9db`,
  rustup 1.28.2 and the HELICS 3.7.1 shared release (both by SHA-256), and the
  crates of the commit's `Cargo.lock`. The commit is from 2026-12-27 and did not
  wait the 21 days of
  [CONTRIBUTING.md](../.github/CONTRIBUTING.md#updating-dependencies), because
  the variant was to have the newest ferrofire. The archives of a nightly are
  replaced each Monday under the same names, so the pin is the commit and not
  a checksum. The rest of the range runs HELICS 3.6.1, and the loopback test
  has run the device with both versions against a 3.6.1 broker.
- **Not yet run:** this image under phenix. The first published build (tag `5384a30`,
  651 MiB) booted in QEMU on 2026-12-28 with the range's files, next to a
  cm-openplc VM ([What has run](../docs/range/ferrofire.md#what-has-run)).

## cm-openplc

- **Purpose:** the OpenPLC v4 runtime of the five PLCs (in ci, plc-cellar alone).
  Its unit starts after the phenix startup scripts, so that a program stored from
  an earlier boot does not start before the node has its addresses.
- **Base:** the shared noble `minbase` image plus `build-essential`, `python3`,
  `python3-pip`, and `python3-venv`, 12 GB disk. The runtime compiles uploaded
  programs on the VM, so the toolchain stays.
- **Contents:**
  - `openplc-runtime` cloned to `/opt/openplc-runtime` and installed with
    `install.sh --native`, after a patch of its S7 plugin (`s7comm_plugin.cpp`):
    without it a `WORD`, `INT`, or `REAL` that a client writes is answered OK and is
    not stored (DESIGN.md 12.1). The build fails when the file is not the one that the
    patch was made for: git would put it into another one at the wrong lines.
    `tests/integration/test_openplc_s7.py` reads the commit and the patch from the image
    config and tests the plugin they give, so run it after a change to either.
  - `openplc-runtime.service`, in the place of the unit that `install.sh`
    writes when it finds systemd (on the runner of the Images workflow it does,
    in the phenix container it does not).
  - `cmake` from noble (3.28, the least `install.sh` takes; without it
    `install.sh` downloads one from GitHub without a checksum), and `git`, `zip`,
    and `unzip` for the provisioning script. The build fails if `install.sh` did
    not produce the runtime, the S7comm plugin, or one of the four venvs.
  - `/var/lib/cm-openplc`, `/opt/cherrymountain/openplc`, and
    `/var/lib/openplc-runtime`. The program ZIP, the plugin configs,
    `cm-openplc-provision`, and `cm-openplc-watch` are injected by the topology.
- **Build:** the commands above, with `<name>` set to `cm-openplc`. The
  program ZIPs are built separately (`plc/common/build_zip.sh --all` for full
  and lite, `plc/plc-cellar/build_zip.sh` for ci).
- **Used by:** the five PLCs (`plc-brewhouse`, `plc-cellar`, `plc-packaging`,
  `plc-utilities`, `plc-power`) in lite and full; `plc-cellar` in ci.
- **Pinned versions:** `OPENPLC_REF=v4.3.2` (a tag of
  `Autonomy-Logic/openplc-runtime`), checked against its commit
  `9fb5e1a29b574806f5aea3a4e78202c7a5d658ee` so a moved tag fails the build. A
  constraints list in the script holds the packages of the runtime's four venvs
  ([Python packages](#python-packages)).

## cm-fuxa

- **Purpose:** the FUXA SCADA server and HMI.
- **Base:** the shared noble `minbase` image plus `git`, `xz-utils`,
  `python3`, `build-essential`, and `libsqlite3-dev` for the build, 12 GB disk.
- **Contents:**
  - Node.js from the nodejs.org tarball, checked against its SHA-256 and
    unpacked under `/usr/local`.
  - FUXA at `/opt/fuxa` (one commit, built with `npm run build`, dev
    dependencies pruned) with the driver plugins installed so the range runs
    offline.
  - `fuxa.service`, which runs `node /opt/fuxa/server/main.js`.
  - `/etc/cherrymountain/fuxa`. The project JSON, `mysettings.json`, and
    `cm-fuxa-provision` are injected by the topology. The script sets the
    `admin` password, adds the `operator` account, and imports the project.
  - The Wazuh agent, disabled ([Wazuh agent](#wazuh-agent)).
- **Build:** the commands above, with `<name>` set to `cm-fuxa`.
- **Used by:** `scada-fuxa` and `bas-fuxa` in lite and full; `scada-fuxa` in ci.
- **Pinned versions:** Node.js `22.24.0` (tarball SHA-256
  `d97f6cf3...8de33fa2`, from nodejs.org's `SHASUMS256.txt`); FUXA commit
  `56f9703520a5983b1d446c4e587e1c74ae2b97d7` (the v1.3.6 release); plugins
  `modbus-serial@8.0.25`, `node-opcua@2.190.0`, `node-snap7@1.0.9`, and
  `node-bacnet@0.2.4`. The first two are newer than the versions FUXA's plugin
  manager lists: node-opcua below 2.170 leaks client sockets when the clocks of
  client and server differ (CVE-2026-68904). The other npm dependencies
  follow FUXA's lockfile, except for five that have known flaws there
  (`socket.io-parser`, `engine.io`, `socket.io-adapter`, `ws`, and `body-parser`): the
  build updates them. Node-RED holds two copies of `ws` 7.5.10 of its own, which stay;
  the range does not start it (`nodeRedEnabled: false`). The five and what the lockfile does not hold
  (`nodes7` and the plugins' own dependencies) resolve as of `NPM_BEFORE`, so a later build gets the same
  packages; `ws` has its own later date, because its fix (8.23.4) is newer. What `npm audit` still
  reports is in Node-RED, in the mail and HTTP clients of FUXA's notifications and web devices, and in
  build tools, none of which the range uses. The lockfile names two third-party mirrors for a third of the packages;
  the build rewrites those URLs, so every package comes from `registry.npmjs.org`.
  `sqlite3` and `node-snap7` then fetch a prebuilt binary from GitHub, or compile.

## cm-svc

- **Purpose:** the small network services: ot-svc (NTP, DNS, syslog relay, and
  the OPS BBMD), bas-bbmd (the BAS BBMD), and inet-traffic (the internet-side
  name and time service, and the protonuke server).
- **Base:** the shared noble `minbase` image plus `dnsmasq`, `rsyslog`,
  `python3`, and `python3-venv`, 8 GB disk.
- **Contents:**
  - A venv at `/opt/bacnet` with BACpypes3 and `pydantic`, which the
    `cm-bbmd.service` unit runs. The unit, `cm_bbmd.py`, and its settings are
    injected by the topology (`topology/phenix-injects/bbmd/`), and the startup hook
    enables the unit on ot-svc and bas-bbmd only.
  - `dnsmasq` is installed and disabled. The injected plant zone
    (`topology/phenix-injects/ot-svc/`, `topology/phenix-injects/inet-traffic/`) and the startup
    hooks configure and start it.
  - `/etc/cherrymountain` and `/usr/local/lib/cm-bbmd`.
  - The Wazuh agent, disabled ([Wazuh agent](#wazuh-agent)).
- **Build:** the commands above, with `<name>` set to `cm-svc`. inet-traffic
  uses a copy with protonuke added: copy `cm-svc.qc2` to
  `cm-svc-protonuke.qc2`, then run `phenix image inject-miniexe
  /opt/minimega/bin/protonuke <dir>/cm-svc-protonuke.qc2`.
- **Used by:** `ot-svc`, `bas-bbmd`, and (as `cm-svc-protonuke.qc2`)
  `inet-traffic`.
- **Pinned versions:** `bacpypes3==0.1.1` (the version of `cm-otsim`),
  `pydantic==2.14.4` with the four packages it brings, and the Wazuh agent (see
  [Wazuh agent](#wazuh-agent)).

## Python packages

The `INSTALL_*` scripts of `cm-otsim`, `cm-openplc`, `cm-ews`, and `cm-sim` write a pip
constraints list to `/tmp/constraints.txt`: one line for each package that a
venv gets, those that come along with another package included. The one of
`cm-otsim` also holds the build tools of the packages that pip compiles. Without it two
builds on different days differ, because ot-sim, BAC0, asyncua, and OpenPLC's
requirements files pin little. The pip lines without a list (`cm-svc`, `cm-malcolm`'s
venv, and the system Pydantic of five images) name every package themselves.
The lists were resolved for Python 3.12 on amd64 and arm64.

To move a package, change its line and let `uv pip compile --python-version 3.12`
say whether the whole list still resolves. A package that the list lacks still
installs, at the version of the day, so compare the "Successfully installed"
lines of the build log with the list. `tools/netcheck/tests/test_image_configs.py`
checks the form of the lists, and that they agree with the versions on the pip
lines.

## Wazuh agent

`cm-svc`, `cm-fuxa`, `cm-wireguard`, `cm-guacamole`, `cm-malcolm`, `cm-sensor`,
`cm-desktop`, `cm-ews`, and `cm-historian` carry the Wazuh agent (DESIGN.md 14, which
lists the Linux hosts in OPS, HMI, BAS, the DMZ, and the SOC). All of them install it
the same way, and none enables it:

- The APT key is fetched and checked against Wazuh's published fingerprint
  (`0DCFCA5547B19D2A6099506096B3EE5F29111145`), and the repository is a deb822
  source with `Signed-By`.
- The package is pinned to `4.14.11-1`, the version of the `cm-wazuh` manager. An
  agent must not be newer than its manager, so change the two together.
- The cherrymountain app's `80-cm-wazuh-agent.sh` points the agent at the manager
  and enrolls it (password enrollment, group = the node's `zone` label) at boot,
  and enables the service. Until then the service is disabled.

The PLCs, the ot-sim devices, the simulation nodes, and the routers have no agent
(DESIGN.md 14).

## cm-wireguard

- **Purpose:** the WireGuard gateway of the DMZ (`dmz-vpn`), the DNAT target of
  fw-edge for the vendor tunnel (DESIGN.md 13).
- **Base:** the shared noble `minbase` image plus `wireguard-tools`, `gnupg`,
  `python3`, `python3-pip` and pydantic 2.14.4 (pip), and `rsyslog`, 8 GB disk. It is the focal
  `renewables/wind/plant/phenix-images/wireguard.yml` rebased on noble.
- **Contents:**
  - `logrotate`, for the WireGuard peer event log (`/etc/logrotate.d/cm-wireguard`
    is injected by the topology).
  - `wireguard-tools` (the kernel has WireGuard).
  - No forwarding setting: dmz-vpn forwards the decapsulated tunnel traffic onto
    the DMZ without NAT, and its startup hook turns `net.ipv4.ip_forward` on only
    after the nftables forward policy has loaded.
  - `/etc/wireguard` (mode 0700) and `/usr/local/lib/cm-wireguard`.
  - The Wazuh agent, disabled.
  - The topology injects the rest from `topology/phenix-injects/wireguard/`: the nftables
    policy that pins the vendor peer to dmz-jump on TCP 443, `cm_wg_watch.py`
    with its unit (it writes a line for every tunnel handshake, new endpoint, and
    timeout, which Wazuh reads), and the startup hook. The phenix `wireguard`
    app injects `wg0.conf` and enables `wg-quick@wg0`.
  - `INSTALL_SSHD_HARDENING`: [SSH hardening](#ssh-hardening),
    with password logins off.
- **Build:** the commands above, with `<name>` set to `cm-wireguard`.
- **Used by:** `dmz-vpn`.
- **Pinned versions:** the Wazuh agent `4.14.11-1`. `wireguard-tools` and
  `python3-pip` follow noble; pydantic is pinned at 2.14.4 (noble's own is 1.10,
  which the range's scripts cannot use).

## cm-guacamole

- **Purpose:** the Guacamole jump host (`dmz-jump`): the one conduit from the DMZ
  into the EWS for vendor sessions, with TOTP and session recording (DESIGN.md 13).
- **Base:** the shared noble `minbase` image plus Docker, `skopeo`, `openssl`,
  `gnupg`, `python3`, `python3-pip` and pydantic 2.14.4 (pip), and `rsyslog`, 16 GB disk.
- **Contents:**
  - Docker Engine and the Compose plugin from Docker's APT repository.
  - Four container images as compressed on-disk copies under
    `/var/lib/cm-guacamole/images`, listed in `/etc/cherrymountain/images.list`.
    A build has no Docker daemon, so `cm-load-images.service` (injected, from
    `topology/phenix-injects/docker/`) loads them into Docker at the first boot and deletes
    the copies.
  - The stock PostgreSQL schema (`001-create-schema.sql`, checked against the
    Apache checksum) in `/opt/cherrymountain/guacamole/initdb`. The stock
    `guacadmin` account (`002-create-admin-user.sql`) is deliberately left out;
    the cherrymountain app's `50-cherrymountain.sql` creates `cmadmin`, and
    `cm_vendor_sql.py` (run by `cm-guacamole-start`) creates a named account per
    vendor technician, each with its own TOTP key and its own copies of the EWS
    connections.
  - A recordings directory (`/var/lib/cm-guacamole/recordings`, mode 2750,
    owner uid 1000, group 1001) that guacd writes, the web app reads, and the
    Wazuh agent watches.
  - The Wazuh agent, disabled.
  - The topology injects the Compose file, the nginx TLS front end, the units,
    and the settings from `topology/phenix-injects/guacamole/`. TOTP and the recording
    storage extension are inside the pinned `guacamole/guacamole` image, and are
    switched on by environment variables.
  - `INSTALL_SSHD_HARDENING`: [SSH hardening](#ssh-hardening),
    with password logins off.
- **Build:** the commands above, with `<name>` set to `cm-guacamole`. The build
  needs internet for Docker Hub, Docker's APT repository, and archive.apache.org.
- **Used by:** `dmz-jump`.
- **Pinned versions:** Docker `5:29.10.2-1~ubuntu.24.04~noble`, Compose plugin
  `5.8.1-1~ubuntu.24.04~noble`, containerd `2.4.2-4~ubuntu.24.04~noble`,
  `guacamole/guacd:1.6.0`, `guacamole/guacamole:1.6.0`,
  `postgres:17.12-alpine`, `nginx:1.30.9-alpine`,
  and the Guacamole JDBC schema from `guacamole-auth-jdbc-1.6.0.tar.gz`
  (SHA-256 `97bc5fd3...a7039366`). The images are tags, not digests.

## cm-malcolm

- **Purpose:** the Malcolm network sensor (`malcolm`): Zeek with the ICSNPP
  parsers, Suricata, Arkime, and OpenSearch, capturing from the mirror app's
  feed (DESIGN.md 14): Zeek and Suricata read the port live, and Arkime indexes
  the rotating pcap files of Malcolm's capture container. The largest image.
- **Base:** the shared noble `minbase` image plus Docker, Open vSwitch, `git`,
  `gnupg`, `skopeo`, `jq`, `openssl`, `python3-pip` and pydantic
  2.14.4 (pip), `python3-venv`, and `rsyslog`, 64 GB disk.
- **Contents:**
  - Docker Engine and the Compose plugin from Docker's APT repository.
  - Malcolm's own checkout at `/opt/malcolm` (the commit of the `v26.12.1` tag,
    checked, without `.git`), owned by uid 1000 (the user `malcolm`), and a venv
    `/opt/malcolm-venv` with the Python modules Malcolm's configurator
    needs.
  - The 22 Malcolm images of the full profile as compressed on-disk copies under
    `/var/lib/cm-malcolm/images`, 7.7 GB, loaded into Docker at the first
    boot by `cm-load-images.service`. One image serves both sizing profiles: the
    full profile (8 vCPU, 48 GB in the topology, 24 GB at the least) and the slim
    profile (4 vCPU / 12 GB) differ in their settings file
    (`topology/phenix-injects/malcolm/malcolm-config-<profile>.yaml`), the services that
    start, and the heap sizes (`profiles.sh`; `CM_MALCOLM_PROFILE=auto` picks by
    memory, and the full profile's OpenSearch heap follows the memory too).
  - Open vSwitch, enabled, for the mirror app's `setupOVS`.
  - The host settings of Malcolm's installer (all of its sysctl values, among
    them `vm.max_map_count` and `vm.overcommit_memory`, and its limits).
  - The Wazuh agent, disabled.
  - The topology injects the sensor from `topology/phenix-injects/malcolm/`. The first boot
    (`cm-malcolm-provision`) runs Malcolm's own configurator on the profile's
    settings file (`scripts/configure --non-interactive
    --import-malcolm-config-file`), which writes `config/*.env` and the compose
    file, restart policy included. It then bakes in the four fixes of the malcolm
    spike: it
    creates `zeek/custom/__load__.zeek` (the bind mount hides the image's),
    sets `PCAP_PIPELINE_VERBOSITY` in `config/upload-common.env`, and refuses
    custom Suricata rules with a sid below 9000101; `cm-malcolm-wait-ready` waits
    for the processors' ZeroMQ subscriptions before the first pcap. It also
    installs `cm-suricata.yaml` in `suricata/include-configs/` (no VLAN in
    Suricata's flow key and one-sided streams, which mirrored traffic needs, and the
    sessions that were open before Suricata started) and sets one Zeek worker
    (DESIGN.md 14). The capture
    unit adds the OpenFlow flow (`in_port=sniffer,actions=output:phenix`) and
    brings the `phenix` port up (DESIGN.md 14). The configurator then sets the web account from a
    settings file that only it can read and that goes away again
    (`scripts/configure --auth`). The web password of the user
    `malcolm` comes from the cherrymountain app (`malcolm_password` in the
    experiment's `secrets.json`, injected root-only as
    `/etc/default/cm-malcolm-credentials`, which only the provisioning unit
    reads); without the app the first boot generates one. Either way it is in
    `/var/lib/cm-malcolm/admin-password` on the VM.
- **Build:** the commands above, with `<name>` set to `cm-malcolm`. The build
  downloads 7.7 GB from `ghcr.io` and needs the 64 GB disk.
- **Used by:** `malcolm`.
- **Pinned versions:** Malcolm `v26.12.1` (commit
  `867f02d798c140964834546708b0aa86ed286e1b`), its images at `26.12.1`, Docker
  `5:29.10.2-1~ubuntu.24.04~noble`, Compose plugin `5.8.1-1~ubuntu.24.04~noble`,
  containerd `2.4.2-4~ubuntu.24.04~noble`, and in the venv `python-dotenv==1.2.4`,
  `requests==2.34.2`, and `ruamel.yaml==0.19.1`.

## cm-sensor

- **Purpose:** the network sensor of a site (`<code>-sensor`) in the multi-site
  range ([PLANS.md](../docs/multisite/PLANS.md#46-what-the-head-office-does)).
  It is Malcolm in its `hedgehog` run profile, which Hedgehog Linux, Malcolm's
  sensor distribution, also runs since Malcolm v25.12.0: Zeek with the ICSNPP
  parsers, Suricata, Arkime capture, and the forwarders. It has no OpenSearch, no
  Logstash, and no dashboards. The sensor sends what it records to `malcolm` at the
  head office.
- **Base:** that of `cm-malcolm`, with a 32 GB disk, which also holds the pcap files
  that the sensor keeps.
- **Contents:** `cm-malcolm.yml` with a shorter image list and a smaller disk.
  `tests/soc/test_sensor_image.py` checks that the two files differ in nothing else,
  so a change to one belongs in the other too.
  - The 11 Malcolm images of the `hedgehog` profile as compressed on-disk copies
    under `/var/lib/cm-malcolm/images`, 2.7 GB. Each of them is also in
    `cm-malcolm`.
  - The paths are those of `cm-malcolm`, so the same injected scripts load the
    images and start the capture.
  - The topology injects the sensor's own files from
    `topology/phenix-injects/sensor/`. The first boot (`cm-sensor-provision`)
    configures the `hedgehog` profile with the credentials and the client
    certificate that the cherrymountain app makes for the experiment. Without them
    (a site alone has no Malcolm) the sensor stays idle. `malcolm` accepts the
    sensors with `topology/phenix-injects/malcolm/malcolm-config-sensors.yaml`.
- **Build:** the commands above, with `<name>` set to `cm-sensor`. The build
  downloads 2.7 GB from `ghcr.io`.
- **Used by:** `ep-sensor`, `cs-sensor`, and `fc-sensor`.
- **Pinned versions:** those of `cm-malcolm`.
- **Not run yet:** Malcolm in this image, and the first-boot files. CI built the image
  with Malcolm 26.10.0 on 2026-11-25 (3.8 GiB as a compressed qcow2) and booted it, and
  miniccc registered after 52 s. The published image (`latest`) is built from `main`.
  The first such build, of 2026-12-27 (3.4 GiB), has Malcolm 26.12.1, the version that
  the first-boot files are for. Nobody booted it. Do not pull the tag `feat-multisite`:
  it is the build of 2026-11-28 with Malcolm 26.10.0, which does not fit those files.

## cm-wazuh

- **Purpose:** the SIEM (`wazuh`): the Wazuh manager, indexer, and dashboard on
  one VM (DESIGN.md 14).
- **Base:** the shared noble `minbase` image plus `gnupg`, `jq`, `openssl`,
  `python3`, and `rsyslog`, 32 GB disk (the indexer keeps 30 days of alerts and
  7 days of archives, DESIGN.md 14).
- **Contents:**
  - `wazuh-manager`, `wazuh-indexer`, `wazuh-dashboard`, and Wazuh's Filebeat
    (7.10.2, the build that pairs with the indexer), installed from the packages
    with all four services disabled. Everything that depends on the VM's address,
    the certificates, and the passwords happens at the first boot, in
    `cm-wazuh-provision.service` (`topology/phenix-injects/wazuh/`), so the range needs no
    internet.
  - Wazuh's certificate tool and password tool (copied from the pinned
    `wazuh-indexer` package, which ships them), Filebeat template, and Filebeat
    module in `/opt/cherrymountain/wazuh`, checked against SHA-256 values. The
    template gives a daily index one primary shard, as Wazuh advises for one node.
  - An indexer heap of 2 GB (`/etc/wazuh-indexer/jvm.options.d/cm-heap.options`)
    and `vm.max_map_count`.
  - The topology injects the rules, decoders, agent group settings, the syslog
    listener, and the provisioning unit. The cherrymountain app's
    `80-cm-wazuh-manager.sh` turns on password enrollment, and its
    `/etc/default/cm-wazuh-manager` gives the dashboard's `admin` password
    (`wazuh_password` in `secrets.json`; the password tool generates the other
    users', and `/var/lib/cm-wazuh/passwords.txt` holds all of them).
- **Build:** the commands above, with `<name>` set to `cm-wazuh`.
- **Used by:** `wazuh`.
- **Pinned versions:** `wazuh-manager`, `wazuh-indexer`, `wazuh-dashboard`
  `4.14.11-1`, Filebeat `7.10.2-2`, and the helper files of the 4.14 release by
  SHA-256 (`wazuh-certs-tool.sh`, `wazuh-passwords-tool.sh`, `filebeat.yml`,
  `wazuh-template.json`, `wazuh-filebeat-0.5.tar.gz`).

## cm-desktop

- **Purpose:** the workstation desktop for every role that has one: the HMI
  kiosks (`hmi-brewhouse`, `hmi-packaging`), `corp-ws`, `vendor-ws`, and
  `soc-analyst` (DESIGN.md 11).
- **Base:** the phenix `mingui` variant (xubuntu, root autologin) on noble, plus
  `wireguard-tools`, `python3-pip` and pydantic 2.14.4 (pip), `gnupg`, and `rsyslog`, 24 GB disk.
- **Contents:**
  - Chromium from the xtradeb PPA (`ppa:xtradeb/apps`), which builds the
    current release for noble against noble's own libraries. Ubuntu's
    `chromium-browser` is a snap shim that cannot be installed offline, and
    Debian 13's chromium (the earlier source) no longer installs on noble: it
    needs `libharfbuzz0b` 10 and `libxcomposite1` 0.4.6, and apt does not take
    a dependency from a low-priority source. The PPA is added at pin priority
    100 and only `chromium`, `chromium-common`, and `chromium-sandbox` are
    raised to 990, so nothing else comes from it. A flags file in
    `/etc/chromium.d` adds `--no-sandbox` (the desktop runs as root) and
    `--disable-gpu`. It is the default browser: Xubuntu's `firefox` and
    `thunderbird`, which on noble only ask for a snap, are purged.
  - What the HMI kiosk needs from the image, and nothing more: `chromium` (above),
    and `python3` (3.12) for the app's `cm-kiosk` script, which uses the standard
    library only (it does not depend on the pydantic 2.14.4 that the image
    installs with pip for the range's other scripts). The script starts
    Chromium with `--remote-debugging-pipe` (no port) and signs in to FUXA as
    `operator` for it ([HMI kiosk](../apps/cherrymountain_apps/cherrymountain/README.md#hmi-kiosk)).
    Checked with the packaged `/usr/bin/chromium`: its `exec` keeps the pipe's
    descriptors 3 and 4, `/etc/chromium.d/cm-range` adds `--no-sandbox` as the
    root session needs, and an extension's content script does not run under
    `--incognito`, which is why an extension was not used.
  - `wireguard-tools`, for `vendor-ws` (the phenix `wireguard` app injects
    `wg0.conf` and enables the tunnel).
  - Xfce settings that turn off the screen saver, the lock screen, and display
    power management, because the root session has no password to unlock. They
    are also written to `/etc/xdg/xdg-xubuntu`, over Xubuntu's own power settings
    (display off after 15 minutes), which come first in the session's search
    path.
  - The Wazuh agent, disabled.
  - The roles differ only in what is injected: the app's kiosk script, desktop
    entry, and URL (HMIs); protonuke (`corp-ws` and `vendor-ws`); the scripted
    vendor session (`vendor-ws`, `topology/phenix-injects/desktop/`); and the console
    launcher (`soc-analyst`).
- **Build:** the commands above, with `<name>` set to `cm-desktop`, and then
  `phenix image inject-miniexe /opt/minimega/bin/protonuke <dir>/cm-desktop.qc2`
  for the protonuke app.
- **Used by:** `hmi-brewhouse`, `hmi-packaging`, `corp-ws`, `vendor-ws`,
  `soc-analyst`.
- **Pinned versions:** the Wazuh agent `4.14.11-1`. Chromium is not pinned: the
  PPA carries only its newest build (`156.0.8078.73-1xtradeb1.2404.1` when the
  dependencies were checked with `apt-get -s`; the HMI kiosk's debugging pipe and
  sign-in were run against that build, from its two packages, on noble), and the
  build log prints the version installed. The PPA key is checked against
  fingerprint `5301FA4FD93244FBC6F6149982BB6851C64F6880`.

## cm-ews

- **Purpose:** the engineering workstation (`ews`), and the one choke point from
  the DMZ into L1 (DESIGN.md 12.4 and 13).
- **Base:** the phenix `mingui` variant on noble, plus `xrdp`, `xorgxrdp`,
  `wireshark`, `tshark`, `mbpoll`, `polkitd`, `jq`, `python3-pip` and pydantic
  2.14.4 (pip), `python3-venv`, `zip`, `unzip`, `gnupg`, and `rsyslog`, 28 GB disk.
- **Contents:**
  - OpenPLC Editor 4.4.1, the Linux AppImage unpacked to `/opt/openplc-editor`
    (no FUSE) and readable for every account, with a launcher that names that
    directory (`APPDIR`) and passes `--no-sandbox`.
  - Chromium from the xtradeb PPA, the same way as in `cm-desktop`, for the
    FUXA editor and the OpenPLC REST UI. It is the default browser: Xubuntu's
    `firefox` and `thunderbird`, which on noble only ask for a snap, are purged.
  - Wireshark and `mbpoll`, and a venv `/opt/ews-venv` with BAC0, pymodbus, and
    asyncua (whose command line tools `uals`, `uaread`, `uawrite`, and `uacall`
    stand in for an OPC UA client).
  - xrdp, enabled, with a polkit rule for the color-manager prompt and
    `xfce4-session` in `/etc/skel/.xsession`, so an RDP login lands in Xfce.
  - The Wazuh agent, disabled.
  - The topology injects the vendor account setup (`topology/phenix-injects/ews/`). It
    creates the technicians' accounts in the group `cm-engineers`, which may
    read the PLC credential in `/etc/default/cm-ews`, so `cm_plc_tool.py` runs
    as the technician.
  - `INSTALL_SSHD_HARDENING`: [SSH hardening](#ssh-hardening),
    with password logins kept for the vendor account, and xrdp refusing root.
  - Root's password locked (`passwd -l root`): the technicians have ordinary
    accounts, and the empty root password of the phenix default would let them
    `su` to root. The console's autologin and cc do not use a password. Xfce's
    screen saver, lock, and display power management are off, as on
    `cm-desktop`.
- **Build:** the commands above, with `<name>` set to `cm-ews`.
- **Used by:** `ews`.
- **Pinned versions:** OpenPLC Editor `4.4.1` (SHA-256 `7f1ea9a5...0dc81d`),
  `BAC0==2026.7.25` with `bacpypes3==0.1.1`, `pymodbus==3.16.3`,
  `asyncua==2.1.0`, and what these bring
  ([Python packages](#python-packages)), the Wazuh agent
  `4.14.11-1` (Chromium as in `cm-desktop`). `opcua-client` is not used: its current release needs
  Python 3.14, and noble has 3.12.

## cm-historian

- **Purpose:** the plant historian (`historian`): InfluxDB 2, Telegraf, Grafana,
  and Mosquitto (DESIGN.md 12.4).
- **Base:** the shared noble `minbase` image plus `mosquitto`,
  `mosquitto-clients`, `gnupg`, `jq`, `python3`, and `rsyslog`, 12 GB disk.
- **Contents:**
  - InfluxDB 2 OSS and its CLI (`influxdb2`, `influxdb2-cli`), Telegraf, and
    Grafana from their vendors' APT repositories (keys checked against their
    fingerprints), all enabled.
  - A Grafana drop-in with anonymous Viewer access (the HMI kiosks read it
    without a login, DESIGN.md 10.3), the plant dashboard as the home page, and
    no plugin downloads, update checks, or news feed (the VMs have no internet).
  - A trimmed `/etc/mosquitto/mosquitto.conf` (pid file, log file, and `include_dir`
    only). The packaged one also sets `persistence_location`, and the app's drop-in sets
    it again, which makes Mosquitto stop with "Duplicate persistence_location".
  - The Wazuh agent, disabled.
  - The cherrymountain app renders the rest at boot: credentials, `telegraf.conf`,
    the Mosquitto listener (one, on every address), the Grafana data sources and dashboard, and the
    InfluxDB provisioning script (organization, buckets, token).
- **Build:** the commands above, with `<name>` set to `cm-historian`.
- **Used by:** `historian`.
- **Pinned versions:** `influxdb2` `2.10.1-1`, `influxdb2-cli` `2.9.1-1`
  (the CLI has its own releases), Telegraf `1.40.4-1`, Grafana `13.3.4` (the version the brand script was checked
  against), the Wazuh agent
  `4.14.11-1`. Mosquitto is noble's 2.0.18.

## kali-purple (upstream)

- **Purpose:** the SOC's analysis workstation, `soc-purple` (DESIGN.md 14): Kali
  Purple with Suricata, Wireshark, Docker, PEAT, and parseus.
- **Base and contents:** not a config in this directory and not Ubuntu. It is
  the `kali-purple` target of
  [`sandialabs/sceptre-phenix-images`](https://github.com/sandialabs/sceptre-phenix-images)
  (kali-rolling, `mingui`, 80 GB) in the release `v2026.12.03` (commit
  `e89e472`). From `v2026.12.10` on, that target also installs Malcolm
  (160 GB, 8 or more cores, 32 GB of memory) and moves parseus to port 8443.
  `soc-purple` (4 cores, 24 GB) is not sized for that, and the range has its own
  Malcolm on the node `malcolm`. Its
  `scripts/kali-purple.sh` is the install script. It has no Wazuh agent, no
  chrony (ntpsec reads the `/etc/ntp.conf` the phenix `ntp` app writes), and
  nothing of this range in it: the topology injects nothing.
- **Build:** in a clone of that repository at the tag `v2026.12.03`, on the phenix
  host: `make kali-purple-bundle`, then `make kali-purple PARSEUS_OFFLINE=1`,
  and move `kali-purple.qc2` to the image directory. The clone must be under
  `/phenix`, because the phenix container builds the image and sees no other
  directory of the host. The Makefile injects `/phenix/miniccc`. The commands are
  in the [user guide](../docs/get-started/images.md#kali-purple-full-only). The bundle (about
  2 GB of container images) is what lets parseus
  install at first boot without a network; an image built without it tries to
  pull images from the internet at every start and never finishes in the range.
- **Used by:** `soc-purple` in the full variant.
- **Pinned versions:** upstream's: PEAT `v2026.9.2` by sha256. Kali is a rolling
  release, so two builds differ.
- **Not pinned, on purpose: parseus.** Each `make kali-purple-bundle` takes the newest
  commit of parseus's `main` branch, because the recipe's `PARSEUS_REF` is `main` and the
  range does not set it. The range's owner decided so: it is an exception from the pins of
  the other images. Elasticsearch, Kibana, and Logstash come with it, in the versions
  that parseus names (`8.19.5` in December 2026).

## Apps

The `cherrymountain` phenix app is in [`apps/`](../apps/README.md), with its
own README for its metadata, stages, and tests. It injects what differs between
hosts of one image (PLC programs, FUXA projects, kiosk scripts, passwords), so
the images stay the same for every variant.

## SSH hardening

Every config runs `INSTALL_SSHD_HARDENING` after its install script (DESIGN.md 13
and 15.7). The phenix default `POSTBUILD_NO_ROOT_PASSWD` turns on root SSH with an
empty password, and the firewalls do not filter between two hosts of one zone. The
script adds `/etc/ssh/sshd_config.d/00-cm-hardening.conf`, which wins because sshd
keeps the first value it reads and noble's `sshd_config` includes that
directory first. It holds `PermitRootLogin no` and `PermitEmptyPasswords no`. A new
config takes the same script; a test compares the copies.

`cm-ews`, `cm-guacamole`, and `cm-wireguard` are on the vendor path, and their
script sets more:

- `MaxAuthTries 3`, `LoginGraceTime 30`, and no X11, agent, or TCP forwarding or
  tunnels.
- `PasswordAuthentication no` on the DMZ hosts (nobody logs in over SSH);
  `yes` on `cm-ews` for the vendor account's Guacamole SSH session. `cm-ews`
  also sets xrdp's `AllowRootLogin=false`, because PAM's `nullok` would let
  root in with an empty password over RDP, and locks root's password, so no
  password path (su, polkit, xrdp, SSH) reaches root.

The script runs `ssh-keygen -A` and `sshd -t`, so a bad drop-in fails the build.

The passwordless root console (VNC and cc) stays on every image for the white
cell (on `cm-ews` through autologin, with root's password locked): an accepted
lab-only risk, reachable only from the phenix host.

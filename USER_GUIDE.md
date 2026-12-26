# CherryMountain Brewery: user guide

This guide takes you from an empty host to a running CherryMountain range.
Then it shows you how to reach and use each part of the range. Follow it from
top to bottom the first time. [README.md](README.md) says what is in this
repository, and [DESIGN.md](docs/DESIGN.md) explains why the range is built as
it is.

> Read this first. No variant of the range is tested on a real phenix host yet.
> The simulation, the apps, the PLC programs, and the network rules are tested
> offline. Parts of the range ran in Docker and on loopback. A GitHub runner
> builds the VM images, and none of them started in this range. Every step
> below comes from the files and from the source code of phenix, minimega, and
> the vendors. No one ran all the steps on VMs from start to end. Expect to fix
> problems on the first boot, and start with the small `ci` variant.
> [Known limits](#known-limits) has the details.

## The path in one look

| Step | What you do | Time, roughly |
|---|---|---|
| [1](#1-pick-a-variant) | Pick a variant that fits your host | |
| [2](#2-prepare-the-host) | Install Docker, Git LFS, and oras, and make sure that KVM works | 15 min |
| [3](#3-get-the-code) | Clone two repositories | 5 min |
| [4](#4-get-and-start-phenix) | Add the app of the range to the phenix image, and start phenix and minimega | 10 min |
| [5](#5-pull-the-vm-images) | Pull the VM images with `oras` (4 for `ci`, 14 for `full`) | Minutes to an hour |
| [6](#6-start-the-range) | Apply the workflow, which creates and starts the experiment | 5 min |
| [7](#7-wait-then-check-health) | Wait for the first boot, then look at the health of the range | 15 to 30 min |
| [8](#8-connect-from-your-own-computer) | Run `phenix-tunneler` on your computer and open the web pages | 5 min |
| [9](#9-passwords) | Look up the passwords | |
| [10](#10-a-tour-use-each-part) | Use each part: SCADA, PLCs, vendor access, SOC, white cell | |

## 1. Pick a variant

The range is a notional Colorado microbrewery. It has a brewhouse, a cellar, a
packaging line, utilities, plant power, and building automation. FUXA is the
SCADA and HMI software, OpenPLC runs the PLCs, and ot-sim runs the field
devices. A HELICS simulation supplies the physics behind them.

A variant is one size of the range. Each variant is one phenix experiment.

| Variant | What it runs | VMs | vCPUs | RAM | Use it for |
|---|---|---:|---:|---:|---|
| `ci` | The cellar only: one simulation node pair, one remote I/O, one PLC, one FUXA | 5 | 7 | 8 GB | A first boot, and a laptop |
| `lite` | The whole plant and its network, without the SOC and the vendor path | 37 | 45 | 69 GB | Process and network work |
| `full` | Everything, with Malcolm, Wazuh, a Kali Purple workstation, WireGuard, and Guacamole | 44 | 68 | 160 GB | Exercises with a blue team |

Run only one variant at a time. The variants use the same VLAN numbers, and
minimega refuses the second one. A stopped experiment of a different variant
can stay.

A fourth variant, `fleet`, is planned and not built. It is four breweries and a
head office on a cluster of three nodes. A VPN over a mock internet joins them.
[The multi-site variant](#the-multi-site-variant-fleet) shows how to run the
parts that exist.

## 2. Prepare the host

You need one machine with these properties:

- Operating system: Ubuntu 24.04 on x86-64 with `/dev/kvm`. The `kvm-ok`
  command (package `cpu-checker`) tells you if KVM works. On a cloud VM, turn
  on nested virtualization.
- CPU and memory for the variant: 4 cores and 16 GB run `ci`. `lite` needs
  about 80 GB of memory. `full` is sized for a host with 32 or more cores and
  512 GB.
- Disk: about 150 GB free under `/phenix` for all images and the running VMs.
  `ci` needs about 20 GB: a download of about 7 GB, and room for the running VMs.
- Software: Docker with the Compose plugin, Git, [Git LFS](https://git-lfs.com/),
  and [oras](https://oras.land/docs/installation). oras pulls the VM images
  from the registry.
- Internet access while you set up. The running range needs none.

Most VMs of `full` are idle, so its 68 vCPUs can be more than the host has.
Its 160 GB of VM memory cannot. On a smaller host, lower the memory of the two
large nodes. Give the new values in MB to the apply of
[step 6](#6-start-the-range) with `--set`, which changes no file:

```shell
docker exec phenix phenix workflow apply cherrymountain-brewery \
  --set 'spec.nodes[general.hostname=malcolm].hardware.memory=32768' \
  --set 'spec.nodes[general.hostname=soc-purple].hardware.memory=16384'
```

Give the same options in every later apply, because an apply without them uses
the files again.

- malcolm has 49152. 24576 is the least that Malcolm supports, and the sensor
  then runs a smaller OpenSearch heap.
- soc-purple has 24576. To leave it out, use
  `--set 'spec.nodes[general.hostname=soc-purple].general.do_not_boot=true'`.
  Then you do not need its image ([Kali Purple](#kali-purple-full-only)).

Install the small tools, and make sure that the others are present:

```shell
sudo apt update
sudo apt install -y git git-lfs cpu-checker
git lfs install
kvm-ok                      # must say "KVM acceleration can be used"
docker compose version      # install Docker Engine first if this fails
oras version                # install it from oras.land first if this fails
```

## 3. Get the code

The range runs on forks of phenix, of the phenix apps, and of minimega. phenix
manages the experiment, and minimega runs its VMs. The branch `brew` of each fork
has fixes that the official version does not have yet. You do not build the forks:
step 4 gets their images.

Clone the phenix fork into a work directory of your choice, for example your home
directory. You need it only for its Compose file, which starts the containers. Then
clone this repository to `/phenix/brew` and link its `topology/` directory:

```shell
git clone --depth 1 -b brew https://github.com/GhostofGoes/sceptre-phenix.git

sudo mkdir -p /phenix && sudo chown "$USER" /phenix
git clone https://github.com/GhostofGoes/brew.git /phenix/brew
git -C /phenix/brew lfs pull
mkdir -p /phenix/topologies
ln -s ../brew/topology /phenix/topologies/cherrymountain-brewery
```

The range is the `topology/` directory of the clone. The link puts it at
`/phenix/topologies/cherrymountain-brewery`. The `cherrymountain` app reads
that path from inside the phenix container.

Keep the clone under `/phenix`. The container sees `/phenix` at the same path
and nothing else of the host. A link to a clone in a different place does
not work in the container. A copy of `topology/` at that path works too, but
then `git pull` does not update the range.

Make sure that Git LFS fetched the PLC programs. A file of about 130 bytes is
only a pointer, not the program:

```shell
ls -l /phenix/topologies/cherrymountain-brewery/phenix-injects/openplc/plc-cellar.zip   # about 100 KB
```

## 4. Get and start phenix

If the host has the range from an earlier version of this guide, do
[Update an existing range](#update-an-existing-range) instead.

Run these commands from the work directory that holds the `sceptre-phenix`
clone of step 3.

1. Add the app of the range (`cherrymountain`) and its SCORCH component
   (`plantevent`) to the phenix image of the fork. SCORCH is the part of phenix
   that runs scripted scenarios. Docker gets the image of the fork first, about
   1 GB. The `Dockerfile` names its exact version.

   ```shell
   docker build -t cherrymountain-phenix /phenix/brew/apps
   ```

2. Tell Compose to use that image, and the minimega that the range is tested
   with. Then start the two. Compose reads the names from the file `.env`, so you
   do not edit the `docker-compose.yml` of the fork.

   ```shell
   cd sceptre-phenix/docker
   cat > .env <<EOF
   PHENIX_IMAGE=cherrymountain-phenix
   MINIMEGA_IMAGE=ghcr.io/ghostofgoes/minimega:a3d0355@sha256:e3fab149a9ca7b79cb3b68689ea00149553ae1a49f2d5312234a74fc7a2d7c6e
   EOF
   docker compose up -d phenix minimega
   docker exec phenix phenix experiment apps
   ```

The file of the fork also describes Elasticsearch and Kibana. The range does not
use them, and Elasticsearch takes up to half of the host's memory, so the command
names the two containers to start. If they run already, remove them with
`docker compose rm -sf es kibana volume-permissions-manager`. Do not run
`docker compose pull`: the image `cherrymountain-phenix` is only on your host.

The last command must list `cherrymountain`, `ot-sim`, `helics`, `mirror`,
`wireguard`, and `protonuke`. The phenix web page is now at
`http://<host>:3000`, where `<host>` is the name or the address of the phenix
host. The page has no login in this setup, so keep the host on a network that
you trust.

### Update an existing range

Do these steps after you pull a newer version of this repository, and also if you
set the range up with an earlier version of this guide. The new containers replace
the old ones. The experiments and the VM images stay.

1. Stop the experiment that runs. A new minimega container ends every VM. The first
   command shows the names of the experiments and which one runs.

   ```shell
   docker exec phenix phenix experiment list
   docker exec phenix phenix experiment stop <experiment>
   ```

2. Get the new version of this repository:

   ```shell
   git -C /phenix/brew pull
   git -C /phenix/brew lfs pull
   ```

3. Go to the `sceptre-phenix` clone and move it to the present branch `brew`. That
   branch is rebased from time to time, so `git pull` does not work in the clone. An
   earlier version of this guide made the file `docker-compose.override.yml`. Remove
   it, because Compose prefers it to `.env`.

   ```shell
   cd sceptre-phenix
   rm -f docker/docker-compose.override.yml
   git fetch --depth 1 origin brew
   git checkout -B brew FETCH_HEAD
   cd ..
   ```

4. Do the two items at the start of step 4 again. `docker compose up` then
   replaces the two containers.
5. Pull the VM images of your variant again ([step 5](#5-pull-the-vm-images)). The
   configuration of the range uses programs and scripts that an older image does not
   have. You can keep the images only if `git pull` in item 2 changed nothing in
   `images/`.
6. Start the range with `workflow apply` ([step 6](#6-start-the-range)), and not with
   `phenix experiment start`. The apply updates the experiment that phenix stored,
   which can name parts of the range that no longer exist.

## 5. Pull the VM images

Each type of VM has an image configuration in `images/`. The
[Images workflow](.github/workflows/images.yml) of this repository builds every
configuration and the VyOS router image. It publishes each image to the GitHub
Container Registry. Pull the images from there. You do not build an image on
the host, with one exception: `full` also needs Kali Purple, which the workflow
does not publish ([Kali Purple](#kali-purple-full-only)).

| Variant | Images |
|---|---|
| `ci` | `cm-sim` `cm-otsim` `cm-openplc` `cm-fuxa` |
| `lite` | The `ci` images, and `cm-svc` `cm-svc-protonuke` `cm-historian` `cm-desktop` `cm-ews` `vyos` |
| `full` | The `lite` images, and `cm-guacamole` `cm-wireguard` `cm-wazuh` `cm-malcolm`, plus [Kali Purple](#kali-purple-full-only), which you build |

The images are public, so `oras` needs no sign-in. `oras pull` writes
`<name>.qc2` into the current directory. Run the lines for your variant:

```shell
mkdir -p /phenix/images && cd /phenix/images
pull_images() {
  for image in "$@"; do oras pull "ghcr.io/ghostofgoes/brew/$image.qc2:latest"; done
}
pull_images cm-sim cm-otsim cm-openplc cm-fuxa                             # ci
pull_images cm-svc cm-svc-protonuke cm-historian cm-desktop cm-ews vyos    # lite also needs these
pull_images cm-guacamole cm-wireguard cm-wazuh cm-malcolm                  # full also needs these
```

Facts about the published images:

- Tags: `latest` is the newest build from `main`. Each build also has the
  first seven characters of its commit as a tag. A build from a different
  branch has the name of that branch as a tag (`<name>.qc2:<branch>`).
  Pull the tag of the branch that you cloned in step 3.
- Monthly rebuild: the workflow builds every image again one time each month.
  A rebuild gets the current `miniccc`, the current VyOS rolling release, and
  the newest version of each package that a configuration does not pin.
- miniccc and protonuke are in the images. `miniccc` is the agent that phenix
  uses to reach into a VM, and every image has it. `protonuke` makes the
  stand-in internet traffic, and `cm-desktop` and `cm-svc-protonuke` have it.
  `cm-svc-protonuke` is a copy of `cm-svc` with protonuke added. The workflow
  builds the two programs from the commit of the minimega fork that the phenix
  fork pins (`.github/e2e/minimega.ref`).
- Contents: the package page of an image names the commit of this repository
  that the image was built from. [images/README.md](images/README.md) says what
  is in each image. `cm-sim` has the simulation of the commit that `CM_REF`
  names in `images/cm-sim.yml`.
- `cm-sensor`: the workflow also publishes the image of the Malcolm sensor of
  a site ([The multi-site variant](#the-multi-site-variant-fleet)). The three
  variants of the table do not use it. The published build can be older than the
  first-boot files of a sensor. [images/README.md](images/README.md#cm-sensor) has the
  state.

The `miniccc` of an image can be from another version than your minimega. The
description on the package page of the image names its version. minimega then
writes a warning about a mismatched version for each VM, and it still accepts the
VM. If the VMs report to phenix, ignore the warning. If a VM does not report, put
the copy of your minimega into the image. Do this while no VM runs from the
image:

```shell
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/miniccc /phenix/images/cm-sim.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-desktop.qc2
```

minimega reads the two programs in its own container, so you do not build or copy
them. This does not work on `vyos.qc2`. Build that image yourself as an
alternative.

If you cannot pull an image, or you changed an image configuration and want
to test it on the host, build the image:
[Build an image yourself](#build-an-image-yourself).

## 6. Start the range

One command does the whole job. `phenix workflow apply` stores every
configuration in `topology/phenix-configs/` and copies
`topology/phenix-injects/` to `/phenix/injects/<name>`. Then it creates and
starts the experiment.

Start with `ci`. The first `workflow apply` line (`-n`) only examines the
files and changes nothing:

```shell
cd /phenix
T=cherrymountain-brewery    # phenix looks the name up under /phenix/topologies
docker exec phenix phenix workflow apply -n -b cherrymountain-ci -c phenix-ci.yml $T
docker exec phenix phenix workflow apply    -b cherrymountain-ci -c phenix-ci.yml $T
```

When `ci` works, stop it and start a larger variant. Use the same shell, or
set `T` again. Run only the line for the variant that you want:

```shell
docker exec phenix phenix experiment stop cherrymountain-ci
docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml $T    # lite
docker exec phenix phenix workflow apply $T                                              # full
```

The commands of the next steps use the experiment name of `ci`. Replace it
with the name of your experiment:

| Variant | Experiment name |
|---|---|
| `ci` | `cherrymountain-ci` |
| `lite` | `cherrymountain-lite` |
| `full` | `cherrymountain-brewery` |

Rules for the apply:

- Use `workflow apply`, not `phenix experiment create`. The configurations
  find their injected files through a name that only the workflow fills in.
- To apply again over a running experiment, add `-f`. An apply over a stopped
  experiment updates it and starts it.
- Read the output. A missing image stops the start. phenix names the VM and the
  file, and the experiment stays stopped. Pull the image and apply again. The
  first line above (`-n`) does not look for the images.
- To run `full` without Kali Purple, add the `--set` option that
  [step 2](#2-prepare-the-host) shows. Without it, a missing `kali-purple.qc2`
  stops the start of the whole range.

## 7. Wait, then check health

The VMs start in layers, and each layer waits for the one before it. The order
is routers, the simulation, field devices, PLCs, then FUXA. Every start is a
first boot, because phenix builds the disk of each VM again from its image.
Give the range time.

| What | Time after its VM starts |
|---|---|
| Routers (VyOS) | 2 to 3 min |
| Simulation and field devices | 2 to 4 min |
| PLCs (each compiles its program) | 3 to 8 min |
| FUXA | 2 min after its PLCs |
| Wazuh (`full`) | 5 to 10 min |
| Malcolm (`full`) | 10 to 15 min |

Then do these steps in order:

1. Make sure that the VMs run.

   ```shell
   docker exec phenix phenix vm info cherrymountain-ci
   ```

   As an alternative, open `http://<host>:3000/experiment/cherrymountain-ci`.
   Each VM is a row of the table. A row with a live screenshot is a VM that
   booted.

2. Look at the state of health (SoH). SoH is the set of checks that phenix
   runs on the VMs of an experiment. Open
   `http://<host>:3000/soh/cherrymountain-ci`. The checks start about 10
   minutes after the last VM starts, so the page stays empty for a while. A
   first pass that fails only on the PLCs or on Malcolm is normal, because
   they were still starting. Run the checks again with this command:

   ```shell
   docker exec phenix phenix experiment trigger cherrymountain-ci running soh
   ```

3. Make sure that the simulation runs (`lite` and `full`). Start the tunneler
   of [step 8](#8-connect-from-your-own-computer) first, then run this command
   on your computer:

   ```shell
   curl -s http://localhost:18080/api/v1/health
   ```

   `"status": "ok"` with a `sim_time` that increases means that every part of
   the simulation joined and runs. `"starting"` means that one part did not
   join. `"degraded"` means that a part stopped, and `silent` names it. See
   [Troubleshooting](#troubleshooting).

4. Read what the app of the range saw. Every five minutes, the app examines
   the provisioning of every VM and reads the key figures of the plant.

   ```shell
   docker exec phenix phenix config get experiment/cherrymountain-ci -o json | python3 -c '
   import json, sys
   status = json.load(sys.stdin).get("status") or {}
   app = (status.get("apps") or {}).get("cherrymountain") or {}
   print("provisioned:", app.get("provisioned"), app.get("error", ""))
   for host, check in sorted((app.get("provisioning") or {}).items()):
       print(host, check["state"], check.get("detail", ""))'
   ```

   The first line gives `provisioned: n/m`. The two numbers are equal when every
   host is ready. Then each host has a line with `provisioned`, `pending`,
   `failed`, or `unreachable`. The app has nothing to examine on a `not-checked`
   host, and does not count it. Before the first examination, the first line says
   `None` and no host follows. A name after `None`, such as `TypeError`, is an error
   of the app in its last examination. The app tries again after five minutes. If
   the name stays, read `docker logs phenix`.

If one VM never starts its control connection, every VM that waits for it
stays down, and SoH never begins. phenix has no timeout there. Open the
console of that VM (step 8) and look for the cause.

## 8. Connect from your own computer

The VMs are on closed networks. phenix forwards a list of their web pages for
you. A small program on your computer, `phenix-tunneler`, makes each page
available on a fixed local port. Your computer only needs to reach the phenix
web page.

1. Download the tunneler. Open `http://<host>:3000`, click the **Tunneler**
   tab, and download the file for your system. As an alternative, get it from
   `http://<host>:3000/downloads/tunneler/phenix-tunneler-linux-amd64`. The
   other names end in `-darwin-arm64`, `-darwin-amd64`, and
   `-windows-amd64.exe`.
2. Run it and keep it running. Do not put a slash at the end of the address.

   ```shell
   chmod +x phenix-tunneler-linux-amd64
   ./phenix-tunneler-linux-amd64 serve http://<host>:3000
   ```

   It prints `activated local listener on port ...` for each forward.
3. Open the pages of this table in your browser.

| Open this on your computer | What it is | Variant | Sign in |
|---|---|---|---|
| `http://localhost:11881` | scada-fuxa: process SCADA and HMI | all | None to look. `operator` to operate. `admin` to edit |
| `http://localhost:11882` | bas-fuxa: building automation front end | lite, full | The same as scada-fuxa |
| `http://localhost:13000` | historian: Grafana with process trends | lite, full | None to look. `admin` to edit |
| `http://localhost:18090` | cm-viz: the 3D view of what really occurs | lite, full | None |
| `http://localhost:18080/api/v1/health` | event API: drive the plant | lite, full | None |
| `http://localhost:13001` | ground-truth Grafana on sim-ctl | lite, full | None to look. `admin` to edit |
| `http://localhost:19200` | ground-truth OpenSearch | lite, full | None |
| `https://localhost:18443` | Malcolm: network security monitoring | full | `malcolm` |
| `https://localhost:18444` | Wazuh: SIEM | full | `admin` |

The passwords are in [step 9](#9-passwords). Malcolm and Wazuh use self-signed
certificates, so your browser shows a warning one time.

The screens of the brewery show its mark, a phoenix over a summit, and its
dark and ember colors. These screens are FUXA, the Guacamole sign-in, the
Grafana logo, and the wallpaper of the desktops. Malcolm and Wazuh keep their
own look.

More about the tunneler and the phenix page:

- `phenix-tunneler list` (in a second terminal) shows the ports.
  `phenix-tunneler move <id> <port>` moves a port that something on your
  computer already uses.
- phenix keeps the forwards of the table open while the experiment runs. It opens
  a forward when its VM runs and the agent in the VM answers. It opens the forward
  again after the VM or phenix itself restarts. This command shows the forwards of a
  VM and their status, here for scada-fuxa:

  ```shell
  docker exec phenix phenix vm forward list cherrymountain-ci scada-fuxa
  ```

  `active` means that the forward is open. `waiting` means that the VM or its agent is
  not ready. `retrying` means that phenix could not open the forward, or that the agent
  of a running VM did not answer for five minutes. phenix tries again after some seconds,
  and later after two minutes at most. Add `-o json` to see the error.
- If you turned the phenix login on, add `--username <you>` to `serve`. Then
  run `phenix-tunneler activate <id>` one time for each forward in `list`.
- To reach a different port of a VM, click the name of the VM in the table of
  the phenix page. Then click **Port forward** under **More actions**. The button
  works only while the VM runs and its agent answers. In the dialog, **Source
  Port** is the port on your computer, **Destination Host** is `127.0.0.1` (the VM
  itself), and **Destination Port** is the port of the VM. The tunneler uses the
  new forward immediately. For example, this is how you use an RDP client on the
  engineering workstation (`ews`, port 3389). phenix opens this forward again after a
  restart of the VM, but not after a restart of phenix itself. Then add it again.
- To use the screen and keyboard of a VM, click the screenshot of the VM in
  the phenix page. This is how you reach the desktops, the HMI kiosks, and a
  shell on a VM.

Every Linux VM that is built from the images of the range logs in as `root`
with no password on its console. These VMs are different:

- On `ews`, the password of root is locked. Its desktop logs in as `root`
  automatically, but a text console does not.
- soc-purple is the upstream Kali Purple image. The range does not set its
  console login.
- The routers run VyOS. Log in as `vyos` with the password `vyos`. This is the
  default of VyOS, and the range does not change it. `sudo` asks for no password.
  Nobody tried this login on the published image yet.

Without the tunneler, each open forward is also on a random port of the phenix host.
The column `LISTENS ON` of the same command shows the host and the port. The port
stays the same until the experiment stops:

```shell
docker exec phenix phenix vm forward list cherrymountain-ci scada-fuxa    # then open http://<host>:<port>
```

cm-viz answers only to the names `localhost` and `127.0.0.1`. Thus it works
through the tunneler or `ssh -L`, and not through the address of the host.

## 9. Passwords

The app of the range makes new passwords for each experiment. It keeps them in
one file on the phenix host, with mode 0600:

```shell
sudo cat /phenix/experiments/<experiment>/cherrymountain/secrets.json
```

| For | User | Key in `secrets.json` |
|---|---|---|
| FUXA, to operate from your own browser (scada-fuxa, bas-fuxa). The operator stations sign in with it automatically | `operator` | `fuxa_operator_password` |
| FUXA editor (scada-fuxa, bas-fuxa) | `admin` | `fuxa_password` |
| OpenPLC runtime on every PLC (`https://<plc>:8443`) | `admin` | `openplc_password` |
| Grafana, on the historian and on sim-ctl | `admin` | `grafana_password` |
| InfluxDB on the historian | `admin` | `influx_password` (API token: `influx_token`) |
| Guacamole administrator | `cmadmin` | `guacamole_password` |
| Vendor technician, Guacamole | `ridgeline-akim` | `vendor_guac_password`, and a one-time code from `vendor_totp_secret` |
| Vendor technician, on the EWS | `ridgeline-akim` | `vendor_ews_password` |
| Malcolm | `malcolm` | `malcolm_password` |
| Wazuh dashboard | `admin` | `wazuh_password` |

The passwords stay the same through a stop and start, and through a new
`workflow apply`. When you delete the experiment, phenix deletes them. A
second technician, `ridgeline-jdiaz`, is in `vendor.json` beside
`secrets.json`.

If a Malcolm or Wazuh sign-in fails, read the password that the VM set. Use
the console of the VM:

- On malcolm: `cat /var/lib/cm-malcolm/admin-password`
- On wazuh: `grep 'user admin' /var/lib/cm-wazuh/passwords.txt`

## 10. A tour: use each part

### Operate the plant (scada-fuxa)

Open `http://localhost:11881`. The first screen is the **Overview**. It shows
the whole plant on one screen, with product that moves from left to right.
Click a panel to open its area: **Brewhouse**, **Cellar**, **Packaging**,
**Utilities**, **Power**, or **Cellar CO2**.

The menu on the left has the same screens and the **Batch** view. It also has
a **points** table for each controller (**Cellar points**, for example) with
every tag of the controller. A tag is one named value of the plant. `ci` has
the Cellar screen only. To open a view directly, use
`http://localhost:11881/home?viewName=Cellar`.

How to read a screen:

- Gray is normal. A screen with no problem has no red and no yellow on it.
- A color shows what is in a vessel or a pipe: brown wort, gold beer, blue
  water, orange hot liquor, teal glycol, pale gray steam, green CO₂, and
  purple cleaning solution. A fermenter changes from brown to gold while its
  extract falls.
- Blue means on: a pump or a fan that runs, a valve that is open, or a lamp
  whose text is true. A closed breaker is a dark square. A wire is dark while it
  has power and pale while it has none, so in an outage the switchboard is pale
  although its breaker is closed. A fan that runs turns, and a pipe with flow shows
  the flow in motion.
- A flag is an alarm. It is beside the value that it belongs to. A red square
  with a 1 is critical. A triangle with a 2 is high. A yellow triangle that
  points down with a 3 is medium. A blue diamond with a 4 is low. Hold the
  pointer on a flag to read the text of the alarm. The list in the header has
  all the alarms.
- A scale shows where a value is. The shaded band is the normal range, and a
  line across the scale, at an end of the band or outside it, is an alarm
  limit. The black pointer is the value, and the hollow triangle on the left is
  the setpoint.
- The band above the bar of the 15-minute demand goes up to the demand target
  that is set. The small tick on the band is the design value of the target.
- A CO₂ sensor has a bar with marks at the three tiers (5,000, 15,000, and
  30,000 ppm). Each third fills while the reading goes through it, so a bar
  that reaches the first mark is at tier 1.
- On **Cellar CO2**, each tier is a lamp. Under the lamp, the screen shows
  what the relay of the tier does and whether that occurred: the purge fans,
  the carbonation inhibit, the horns, and the supply shutoff. A lit tier above
  an effect that is not lit means that the safety action did not occur.
- A green ring around a fermenter on the plan of the cellar means that its
  spunding valve vents.
- A white box is a value that you can change, and a button is a command. You
  can only read a value that has neither.
- A trend shows the last hour.

What you can do:

- Look. Fermenter temperatures on the Cellar screen change in less than a
  minute. If the values never change, the simulation does not reach the PLCs.
  See [Troubleshooting](#troubleshooting).
- Change a value. Without a login, FUXA only shows values. Click the account
  icon at the top right, or try to write a value, and FUXA opens its sign-in
  box. Sign in as `operator`. The sign-in lasts 12 hours. The screens have a
  box or a button for the values that an operator changes most. A points table
  has a box beside every value that you can write. Type the value and press
  Enter. Type engineering values (`66.0` for 66 °F). Bits take `1` or `0`.
  Type the temperatures of the brewhouse in whole degrees, because FUXA drops
  the decimals that it writes to that PLC.
- Edit the screens. Only `admin` can open the editor (`/editor`).
- Acknowledge an alarm. Sign in as `operator`, then open the alarm list in the
  header. Every alarm except those of the lowest level stays until someone
  acknowledges it. Without a login, FUXA only shows the alarms.

| To do this | Do this | On view |
|---|---|---|
| Change the temperature of a fermenter | Press **By hand** under that fermenter, then type in its **side** and **cone** boxes (`CEL.FV101.TT01.SP` and `TT02.SP`). **Profile on** gives it back to the fermentation profile of the PLC | Cellar |
| Change the temperature or carbonation of a bright tank | Use the **set °F** and **vol** boxes under the tank | Cellar |
| Change the fermentation profile for every fermenter | `CEL.PROFILE.TC01.SP` (fermenting, 66), `TC02.SP` (rest, 70), `TC03.SP` (crash, 34), `KC01.SP` (rest minutes, 180) | Cellar points |
| Brew | Press the **Start** button ([Brew a batch](#brew-a-batch)) | Batch |
| Run one brewhouse phase by hand, only while the Batch view says Idle | `BH.BATCH.XC01.PHASE` (1 to 10), then `BH.BATCH.XC01.CMD` (1 start, 2 hold, 3 restart, 4 abort, 5 reset) | Brewhouse points |
| Start a cleaning (CIP) circuit | Type the circuit (1 to 7) in **Circuit**, then press **Start**. **Hold**, **Resume**, and **Abort** are beside it (`UTL.CIP.XC01.CIRCUIT` and `XC01.CMD`). Before it, put the swing panel on the vessel with the `cip-panel` event ([Events by hand](#events-by-hand)). The start is refused while the cellar vessel of the circuit is not empty and vented (a lamp for each vessel on **Cellar**), or is locked for entry. The cellar crew drains and vents a bright tank that is down to 6 % in ten minutes when the panel is on it. A wash takes 30 minutes and keeps its circuit until it ends. If its return flow is not proven in 30 s, its panel or entry permit changes, or beer or wort goes into its vessel, the wash is held with its pumps off (**Held: return flow or route lost**, an alarm). Correct the route, then press **Hold** and **Resume**, or press **Abort** when there is beer or wort in the vessel. A wash that stands for more than an hour is recorded as not verified: press **Abort**, and start it again | Utilities |
| Use a vessel again after a wash | Swing the panel away with the `cip-panel` event and `"circuit":"none"`. While the CIP line is on a vessel, it takes no wort, no beer, and no hops | - |
| Send a knockout into a fermenter by hand, or move one when its fermenter is lost | Type the fermenter (1 to 4) in **Knockout into fermenter**. The inlet opens when the lamp **May take wort** is on, and the words under the box say why it does not (`CEL.KO.XC01.SEL`). Select one whose lamp **Empty and vented** is on too: a full fermenter in its first days also shows **May take wort**, and the wort that finds no room goes to the drain. The batch engine does this for its brews. In a batch it accepts your selection only when its own fermenter can take no more wort, and only of an empty one | Cellar |
| Dry hop a fermenter | Type the fermenter in **Dry hop into**, then press **Dose**. The PLC purges the hop port with CO₂ for 3 minutes, then doses 60 lb in 60 s. The words under the box say when it refuses, and why. Each dose needs a new selection (`CEL.DHS.XC01.SEL`, `CEL.DH.XC01.CMD`) | Cellar |
| Start or stop the packaging line outside its shift | Press **Reset**, then **Start**. Press **Stop** to stop it (`PKG.LINE.PACKML.CMD` 1, 2, 3) | Packaging |
| Keep the packaging line stopped during its shift | Press **Hold**, and **Unhold** to release it. A **Stop** lasts about two minutes, because the operator of the line starts the line again | Packaging |
| Change the speed of the line | Use the **Speed setpoint** box | Packaging |
| Mark a vessel entry permit | `CEL.ENTRY.HS01.ENTRY` to `HS06`, `BH.ENTRY.HS01.ENTRY`, `HS02`. The Cellar and Brewhouse screens show which vessels are locked. A locked cellar vessel also takes no wort and no hops, and the transfer pump does not run on a route over it. Locked does not mean that the vessel is empty, vented, or safe to enter: the PLC takes a permit for a full vessel too | Cellar points, Brewhouse points |
| Reset the CO₂ supply shutoff after a gas alarm or a failure of the gas detection | Press **Reset** in the CO₂ supply panel (`UTL.CO2.XC01.RESET`). The PLC accepts it after the detection relay is healthy for 60 s. An outage needs no reset: the detection has a battery for 24 hours, and the supply opens again when the generator runs. If the supply is shut off after a short outage, the battery of the detection is dead: look at the lamp of the detection panel on the **Building** screen of bas-fuxa | Utilities |
| Change the demand target, or mark tomorrow as a brew day | Use the **Target kW** box (50 to 600; 180, the design value, at the start and after a restart of the PLC). The alarm **Demand above the target** and the band on the bar follow it. If that alarm is on, a higher target ends it after 5 minutes. While the target is not 180, the low alarm **The demand target is not the design value** stands. Set the target back after the day. If nobody changed it on purpose, set it back at once and report it. Use **Set** and **Clear** beside Brew day | Power |
| Take the battery off line, or bring it back | Press **Off** or **On** beside the battery. The PLC remembers it over a restart | Power |
| Close the main breaker after an overcurrent trip | Remove the cause, then press **Reset 52-M** | Power |

The plant also runs on a clock:

- The clock starts on a Wednesday at 04:30 (simulated local time).
- Brew days are Monday and Wednesday at 05:00.
- The packaging shift is 06:00 to 14:30 on weekdays. It fills 4,800 bottles and
  27 kegs, one bright tank of beer, and then the line stops, after about three
  hours.
- The power PLC exercises the generator on Wednesdays at 10:00.

The cellar crew racks finished fermenters, keeps the serving tank filled, and
cleans emptied vessels when the plant needs it. You do not start the packaging
line. Its operator, a part of the simulation, presses Reset and Start at the
panel of the line at 06:00, or later when there is no beer yet, and Stop after
the last bottle, or at 14:30. The operator also starts the line again when it
stood stopped for two minutes before that. After the operator stopped the line,
you can start it again, and it runs as long as there is beer.

Fermentation runs 48 times faster than real time, so a fermentation of two
weeks takes about seven hours. Everything else runs in real time.

### Brew a batch

This part applies to `lite` and `full`. scada-fuxa has the batch engine. The
batch engine takes the brewhouse PLC through a brew, one phase after the
other, with the numbers of the recipe. The phases are mill, heat the liquor,
mash in, two mash steps, vorlauf, lauter, boil, whirlpool, knockout to a
fermenter, and ready for cleaning. Open the **Batch** view and sign in as
`operator`.

| Button | What it does |
|---|---|
| **Start** | Adds one brew to the queue. The brew starts when the brewhouse PLC is idle, no brewhouse vessel has an entry permit, and a fermenter is empty, cleaned, and off the CIP line |
| **Hold** | Pauses at the next safe point. The phase that runs stops its equipment and keeps the time that it served |
| **Restart** | Continues a held batch. If the brewhouse PLC restarted, it has lost the time that the phase served, and the whole phase runs again |
| **Abort** | Stops the phase, empties the queue, and ends the batch as Aborted. If the PLC does not answer, the batch stays Aborting until it does. What the vessels hold goes to the drain when the next brew mills. Abort also stops a phase that was started by hand, outside a batch |
| **Reset** | Acknowledges a Complete or Aborted batch, and clears the queue and the alarms of the engine. It does not stop a phase that runs or is held |

- **Status** says what the batch does, or why it waits. A start that is
  refused stays in the queue and begins when the cause is gone.
- One brew takes about six hours. A brew day is two brews into one fermenter,
  one after the other: about 11.5 hours.
- Brew days start automatically. At 05:00 on Mondays and Wednesdays
  (simulated time), the plant asks for two brews, as if someone pressed the
  request button on the brewhouse panel. The `start-batch` event does the same
  ([Run an exercise](#run-an-exercise)). The first brew day comes 30 minutes
  after the range starts.
- If scada-fuxa is down, a request waits at the panel. FUXA takes the request
  when it is back. If FUXA restarts in the middle of a batch, the batch
  continues from where it was.
- If a phase takes too long, or a PLC stops answering, the engine holds the
  batch and shows an alarm on the view. Correct the cause, then press
  **Restart** or **Abort**. The time without power in an outage does not count
  against a phase. When a phase has stood without power for 2 hours in all, the
  engine holds the batch, and **Status** says so. Judge the mash or the wort
  before you press **Restart**.
- Do not write to the phase and command tags while a batch runs. The engine
  holds the batch if the PLC does something that the engine did not ask for.

### Building automation (bas-fuxa)

Open `http://localhost:11882`. The **Building** screen is a plan of the
building. It shows the taproom with its rooftop unit, the cold room, and the
brewhouse hood. It shows the cellar from above with its four CO₂ sensors and
two purge fans. Beside the cellar are the three CO₂ tiers with what each one
does. The buttons for the purge fans and the horns are there too, with the
sensors of the other areas and one lamp for a trouble of the CO₂ detection panel. That
lamp has no alarm, so look at it at the start of a shift. You read it like the screens of the plant
([Operate the plant](#operate-the-plant-scada-fuxa)), and **Building points**
lists every tag.

bas-fuxa reads three BACnet controllers: `bas-rtu-taproom`, `bas-coldroom`,
and `bas-vent`. When you are signed in as `operator`, you can command their
outputs and setpoints. A command overrides the logic of the controller until
someone releases the command. FUXA cannot release a command, but the
engineering workstation can
([PLCs and field devices](#plcs-and-field-devices-from-the-engineering-workstation)).
scada-fuxa reads the same CO₂ values through the firewall and never writes
them.

### The operator stations (hmi-brewhouse, hmi-packaging)

Each operator station is a desktop that opens one FUXA view on the full
screen. To see a station, click the screenshot of its VM in the phenix page.
A station signs in as `operator` automatically, about a minute after
scada-fuxa is up. Thus you can write values and press buttons there with no
login. A station renews the sign-in about every 8 hours, and the view reloads
when it does.

- To see if a station is signed in, look at the account icon at the top
  right. The icon is orange, with `operator` beside it, when the station is
  signed in. The icon is white with no name when it is not. On the console of
  the station, `cat /run/cm-kiosk/status` says `state=operator`, or
  `state=guest` with the reason.
- A station is always the operator. If you sign in there with a different
  account, the station signs in as `operator` again in a few seconds. Use
  your own browser to work as `admin`.

### PLCs and field devices, from the engineering workstation

The engineering workstation `ews` (10.20.30.12) has the tools. You can reach
it in two ways:

- Open its screen from the phenix page (click its screenshot). You are `root`.
- Create a port forward to its port 3389 and use an RDP client as a
  technician. [Vendor remote access](#vendor-remote-access) has the account.

| Task | Command on the EWS |
|---|---|
| PLC status | `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py status --plc plc-cellar --host 10.20.10.12` (expect `STATUS:RUNNING`) |
| Read a Modbus value (fermenter 101 temperature. 6600 is 66.00 °F) | `mbpoll -m tcp -a 1 -0 -1 -t 3 -r 101 10.20.10.12` |
| Write a Modbus setpoint (bright tank 201 temperature. 3500 is 35.00 °F, and the start value is 3400) | `mbpoll -m tcp -a 1 -0 -1 -t 4 -r 114 10.20.10.12 3500` |
| Read an OPC UA value from plc-brewhouse (1680 is 168.0 °F) | `/opt/ews-venv/bin/uaread -u opc.tcp://10.20.10.11:4840/openplc/opcua -n "ns=2;s=BH.HLT.TT01.PV"` |
| Load a PLC program again | `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py upload --plc plc-cellar --host 10.20.10.12 --zip /opt/cherrymountain/ews/programs/plc-cellar.zip` (the PLC compiles for a few minutes. It is stopped for that time, with all its outputs at 0: cooling and carbonation stop, and the filler holds without beer. After 5 minutes the built-in operator takes over until the program runs) |
| Read and command a BACnet point | The BAC0 example in [topology/phenix-injects/otsim/README.md](topology/phenix-injects/otsim/README.md#check-it-on-a-running-range) |

| PLC | Address | Protocol to SCADA |
|---|---|---|
| plc-brewhouse | 10.20.10.11 | OPC UA, port 4840 |
| plc-cellar | 10.20.10.12 | Modbus TCP, port 502 |
| plc-packaging | 10.20.10.13 | S7, port 102. Read it through FUXA, because the EWS has no S7 tool |
| plc-utilities | 10.20.10.14 | Modbus TCP, port 502 |
| plc-power | 10.20.10.15 | Modbus TCP, port 502 |

OpenPLC has no web page in this version. It has only an API at
`https://<plc>:8443/api` (user `admin`). The detections of the SOC look for a
write from the EWS to a life-safety point, so expect an alert after such a
write.

### The historian

Open `http://localhost:13000` (Grafana). You need no login to look. The
starter dashboard graphs the temperatures and the extract of the fermenters
from the data that FUXA records to InfluxDB. Its PackTags panel stays empty
until the MQTT publisher of FUXA is built. A site with no packaging does not have
that panel. A daily task copies the production
figures that a brewery must keep into their own bucket, `records`. InfluxDB is
on port 8086 of the historian, and MQTT is on port 1883. If you want them on
your computer, create a port forward.

### Vendor remote access

This part applies to `full` only. Ridgeline Process Controls, the integrator,
reaches the plant as a real vendor does. The path is a WireGuard tunnel from
the internet side to `dmz-vpn`, then the Guacamole jump host `dmz-jump`, then
the EWS.

1. Open the screen of vendor-ws from the phenix page.
2. Make sure that the tunnel is up. `wg show wg0` must list a recent
   handshake. If it does not, run `systemctl restart wg-quick@wg0`.
3. Get the one-time code of the technician:
   `python3 -I /usr/local/lib/cm-desktop/cm_vendor_session.py --totp`. The
   command prints the account and a code that is valid for a few seconds.
4. In the browser on vendor-ws, open `https://10.10.20.11/` and accept the
   certificate. Sign in as `ridgeline-akim` with `vendor_guac_password`, then
   type the code.
5. Open the connection `ews-rdp-ridgeline-akim` (a desktop) or
   `ews-ssh-ridgeline-akim` (a shell). Guacamole logs in to the EWS for you.
   It records the session on dmz-jump in `/var/lib/cm-guacamole/recordings`.
6. Work on the EWS as the section before this one shows. The account of the
   technician can run `cm_plc_tool.py`.

`cmadmin` (with `guacamole_password`) administers Guacamole. Its first sign-in
shows a QR code that enrolls a one-time-code app.

### The SOC: Malcolm and Wazuh

This part applies to `full` only.

Malcolm is at `https://localhost:18443`, user `malcolm` with
`malcolm_password`.

- Use `/dashboards/` for the Zeek and Suricata dashboards. Look for Modbus,
  BACnet, DNP3, and OPC UA. Use `/arkime/` for sessions and packets.
- Mirrored packets keep their VLAN tag, so packet filters need
  `vlan and ...`.
- To see if capture is live, run `cm-malcolm-health` on the malcolm console.
  It must print `HEALTHY` with a packet count, a count of Zeek records, and a
  count of Arkime sessions.
- Zeek and Suricata show traffic in seconds. Arkime indexes the capture in
  2-minute files, so a session shows there a few minutes later.
- `cm-malcolm-selftest` plays a test capture through Zeek and Suricata.

Wazuh is at `https://localhost:18444`, user `admin` with `wazuh_password`.

- The rules of the range are ids 100100 to 100413. In Threat Hunting, filter
  on `rule.groups: cm_vendor`, `cm_wireguard`, or `cm_firewall`.
- Agents are in the groups `ops`, `hmi`, `bas`, `dmz`, and `soc`.
- On the wazuh console, `cm-wazuh-health` examines four things: that the
  setup finished, the services, that Filebeat reaches the indexer, and the
  agents.
- `cm-wazuh-selftest` feeds sample log lines through the rules.
- Expect firewall alerts (`cm_firewall`, rules 100100 to 100104) about ten
  minutes after a start, and again in the vendor-maintenance run. The state
  of health check tries every blocked path on purpose, and the firewalls log
  each try. The check raises none of the range's own alerts in Malcolm.
- A vendor session outside 06:00 to 19:00 on weekdays is a level 10 alert
  (rules 100204, 100205, 100305, and 100306). The hours are the local time of the
  plant, in Denver, and follow daylight saving time. They are real time, and not the
  simulated time of the plant. To use another zone, set `CM_WAZUH_TZ` in
  `topology/phenix-injects/wazuh/cm-wazuh.env` (for example `Europe/Berlin`)
  before you run `workflow apply`, which copies the file. To use other hours,
  change the `<time>` and `<weekday>` options in `cherrymountain_rules.xml` in
  the same directory.

The SOC has two desktops:

- soc-analyst is the desktop of the analyst. It opens Malcolm and Wazuh in a
  browser automatically when the two are up.
- soc-purple is a Kali Purple desktop. Open its console in the phenix page.
  It has Wireshark, Suricata, `peat`, and parseus. parseus installs itself
  during the first minutes (`systemctl status parseus-install`, then
  `https://127.0.0.1/` in its own browser). soc-purple reaches Malcolm
  (`https://malcolm`) and Wazuh (`https://wazuh`) and nothing in the plant.
  Thus you must bring it data: a pcap from Arkime, or files.

### The white cell: see and drive the truth

This part applies to `lite` and `full`. The white cell is the team that runs
an exercise. These tools show what really occurs in the plant, independently
of what the operators and the SOC see. Do not show them to trainees.

- cm-viz, `http://localhost:18090`: a 3D view with three scenes. Select a
  scene with `?scene=cellar` (cellar CO₂ and life safety),
  `?scene=fermenters`, or `?scene=power`. `/svg.html` is the same view without
  3D graphics. A site of the fleet that has no power equipment of its own (`cs`
  and `fc`) has no power scene.
- Event API, `http://localhost:18080/api/v1/`: `health`, `kpis` (batches,
  bottles, kegs, energy, demand, compliance figures), `state` (every value),
  and `events` (the injected events). [Run an exercise](#run-an-exercise)
  shows how to post events.
- Ground truth, `http://localhost:13001`: the dashboard "CherryMountain ground
  truth" graphs the records of the simulation and lists injected events. An
  event has one line when the simulation accepts it (`accepted`) and one when
  the plant changes (`applied`). The
  records are in OpenSearch at `http://localhost:19200`, in indexes with the
  name `cherrymountain-truth-<part>-<date>`. Each record has the wall-clock
  time and the simulated time, so you can compare it with Malcolm and Wazuh.
- Luanti world, `luanti/cm-luanti.sh up` on the phenix host: the same plant
  as a game that coworkers join from their own computers, with a console that
  posts events. The command prints the address, the port, and the join
  password to give to the white cell and guests. [luanti/GUIDE.md](luanti/GUIDE.md)
  tells you how to set it up and how players install Luanti and join.

## Run an exercise

### Scripted runs

Scripted runs apply to `full`. SCORCH runs a prepared scenario and collects
the evidence in `/phenix/images/<experiment>/files/scorch/run-<N>/`. The same
files are in the Files tab of the experiment.

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2
```

| Run | Name | What it does | Waits |
|---:|---|---|---|
| 0 | `vendor-maintenance` | A scripted vendor session uploads a PLC program again. The run makes sure that Wazuh and Malcolm saw it. Then it pauses for the analyst until someone ends the pause, as shown below | 8 min, then the analyst |
| 1 | `baseline-brew-day` | Requests two brews and records their first half hour, with packet captures and exports. On Mondays and Wednesdays they come on top of the two brews of 05:00. At its end the run withdraws those of its brews that have not started. A brew that runs goes on | 30 min |
| 2 | `utility-outage` | Opens the utility breaker for ten minutes, and makes sure that the generator carries the emergency loads. Nothing needs a reset afterwards. If its shift still has bottles to fill, the packaging line runs again within ten minutes after the utility returns | 20 min |
| 3 | `cellar-co2-leak` | Releases CO₂ at a fermenter, and makes sure that the purge fans and the alarm operate | 8 min |
| 4 | `packaging-shift` | Jams packaging machines on a degraded field network. Start it while the line runs (**Execute** on the Packaging screen). The line runs in its shift, on weekdays from 06:00 to about 09:00 ([the clock of the plant](#operate-the-plant-scada-fuxa)), with beer in the serving tank and the CO₂ supply open. Later in the day, press **Reset** and **Start** on the Packaging screen first. If the line stands, for example for a jam of its own, the run waits for it, for 20 minutes at most (10 minutes if the line is stopped). Then it fails, says why, and has changed nothing | 45 min |
| 5 | `detection-battery` | Kills the battery of the CO₂ detection panel, then opens the utility breaker for a short time. The CO₂ supply shuts off, and an operator must reset it. See [A dead battery in the gas detection](#a-dead-battery-in-the-gas-detection) | 20 min |

The command returns only when the run is done. That is the time of its waits, and
the time for the checks and the exports. The phenix server does the run, and the
command only shows its progress. **Ctrl+C in the command cancels the run on the
server.**

A run undoes its changes itself, also when it fails or when you cancel it. Its cleanup
stage withdraws the brews that have not started (run 1), closes the utility breaker (runs
2 and 5), gives the detection panel a new battery (run 5), removes the impairment of the
field network (run 4), and stops the packet captures. After a cancel, phenix gives this
work four minutes at most. You cannot start the next run before it is done, and a stop of
the experiment waits for it.

Run the cleanup stage alone only if phenix itself stopped during one of the runs 1 to 5, or
if the page of the run shows that its cleanup failed:

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2 --cleanup
```

The **Cleanup** button of the run on its page in the phenix UI does the same.

The CO₂ release and the jams end by themselves after ten minutes at most. A brew of run 1
that runs already is finished, about six hours after its start. To end it at once, press
**Abort** and then **Reset** on the Batch view. That dumps the brew and removes all other
brews from the queue.
Run 0 changes nothing that needs a cleanup, and its upload goes on to its end in the
PLC.

Run 0 stops at the step `analyst-review`, without a time limit. When the
analyst is done, end the pause on the phenix page:

1. Open `http://<host>:3000/scorch/cherrymountain-brewery`.
2. In the run `vendor-maintenance`, click `analyst-review`. A terminal opens.
   It is a shell in the phenix container, and you do not need it.
3. Click **Exit**. The run continues and collects its evidence. If the button
   says **Close**, another user opened the terminal first, and that user must
   click **Exit**.

### Events by hand

Events by hand apply to `lite` and `full`. Post to the event API from your
computer, with the tunneler of step 8 running:

```shell
api=http://localhost:18080/api/v1
curl -s -X POST -d '{"event":"start-batch","brews":2,"batch_id":"training"}' $api/events
curl -s -X POST -d '{"event":"withdraw-batch","batch_id":"training"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"co2-leak","zone":"tank","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"jam","machine":"labeler","duration":300}' $api/events
curl -s -X POST -d '{"event":"chiller-fault","action":"fail","compressor":1}' $api/events
curl -s -X POST -d '{"event":"cip-panel","circuit":"fv104"}' $api/events
curl -s $api/kpis
```

The API answers 202 to a good post. It answers 400 to a bad post and says
why. An event for a part that the plant does not have is a bad post too: at a
site of the fleet without on-site power, `utility-breaker` gets a 400. The events
are `start-batch`, `withdraw-batch` (takes back the brews of a `start-batch` that
have not started), `utility-breaker`, `genset-exercise`,
`chiller-fault`, `co2-release`, `co2-leak`, `gas-detection`,
`refrigerant-leak`, `bess-thermal`, `jam`, `cip-panel`, `weather-step`,
`purge-fans`, and `spunding-fault`. [sim/README.md](sim/README.md) lists every
parameter.

A `co2-leak` with the rate `high` reaches the shutoff of the CO₂ supply within
three minutes at `tank` and `draft`. At `filler`, in the large hall, it takes about 19
minutes: give it a `duration` of 1800. A `low` leak stays in the first alarm tier
everywhere.

Use `utility-breaker` for a power outage. The DNP3 link of the utility cannot open a
breaker of the brewery: the gateway refuses the command, and Malcolm shows the
attempt.

Then compare what occurred (cm-viz, ground truth) with what the trainees saw
(FUXA, Malcolm, Wazuh).

### A dead battery in the gas detection

This exercise trains the reset of the CO₂ supply, and it shows whether somebody looks at
a lamp that has no alarm. Run 5 does all of it in `full`. In `lite`, and at your own
pace, post the events by hand (`api` is the address from
[Events by hand](#events-by-hand)).

1. Kill the battery. The packaging line and the carbonation go on as before.

   ```shell
   curl -s -X POST -d '{"event":"gas-detection","action":"battery-fail"}' $api/events
   ```

   Only one thing changes: on the **Building** screen of bas-fuxa, the lamp **Battery
   dead, supply lost, or panel failed** lights. There is no alarm. The fault stays until
   you end it. Wait as long as you want.
2. Open the utility breaker.

   ```shell
   curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
   ```

   - After about 3 s the CO₂ supply is shut off and latched, and the carbonation is
     inhibited. Each has an alarm. No tier is on, because no sensor saw CO₂.
   - After about 10 s the generator carries the emergency panel, and the detection works
     again. The supply stays shut off, and its pressure goes to 0 in half a minute.
   - The carbonation comes back by itself about 75 s after the start of the outage.
3. The operator makes sure that no area has CO₂, and then presses **Reset** in the CO₂
   supply panel of **Utilities**. The PLC refuses it during the first 75 s of the outage.
   Until the reset, the packaging line cannot fill, also after the utility is back. The
   lamp on **Building** tells the operator why the detection failed.
4. Close the breaker (`"action":"close"`). The line runs again about six minutes later,
   if the supply is open.
5. Replace the battery.

   ```shell
   curl -s -X POST -d '{"event":"gas-detection","action":"battery-restore"}' $api/events
   ```

   The lamp goes out. The new battery is empty and needs 48 hours for a full charge. Wait
   for a minute before you open the breaker again: that charge carries the detection for
   30 s.

Things to know:

- Run 5 waits ten minutes after step 1, so that somebody can find the lamp. It closes the
  breaker less than a minute after it opened it, and then waits ten minutes for the reset.
  When nobody reset the supply, the last check fails, and the run ends as failed. The run
  replaces the battery and closes the breaker also then. It does not reset the supply.
- Run 5 does not start its faults when the supply is already shut off. Reset it first.
- While the battery is dead, each outage shuts off the supply again, that of run 2 too.
  An outage that lasts longer than the fuel of the generator does it a second time, when
  the emergency panel loses its power again.
- A battery that you replace during an outage helps only after the emergency panel has
  power again and has charged it.
- The exercise of the generator (Wednesdays from 10:00, about half an hour) does not find
  the dead battery: the panel is never without power in it. When the generator already
  carries the panel, in that exercise and for two minutes after an outage, a new outage
  does not shut off the supply. Run 5 then fails at its check of the shutoff. Start it
  again after the exercise.
- `restore` repairs a failed panel, and `battery-restore` a dead battery. After `fail`
  and `battery-fail`, post both.
- Without a PLC, the simulation resets the supply by itself after ten minutes.

### When a part of the simulation stops

The simulation is made of many programs that start together: some on the `sim-*` VMs,
and one on each field device. If one is lost, all of them must start again. The range
does this by itself:

- If a program crashes, or a VM of the simulation restarts, all parts start again. The
  plant continues from the state that it had. The values stand still for about half a
  minute.
- If a VM does not come back, the others start again without it after 2 minutes. The
  devices keep the last values of the missing part.
- If you stop a part with `systemctl stop`, it stays stopped and the others continue.
  `systemctl start` brings it back.
- A part that was away comes back as it was when it left, and its simulated clock stays
  behind the others by that time. If this is a problem, use `--fresh` (see below).
- After four restarts within an hour, the range waits for you. Find the cause first.

Use these commands on the console of sim-ctl:

```shell
cm-federation status            # which parts run, what is missing, and every restart
cm-federation restart           # start all parts again; the plant continues
cm-federation restart --fresh   # the same, but the plant begins from its first state
```

- `cm-federation restart` is also the command for you when a part runs but does nothing.
  The range does not see that by itself.
- Before you use `--fresh`, end the brew ([DESIGN.md §15.9](docs/DESIGN.md#159-operations),
  "Restarting the federation by hand").
- The ground truth has a `federation-restart` event for each restart, with the reason.
  Thus you can see later that values stood still for that reason and not because of an
  attack.
- For an exercise in which a lost part must stay lost, set `federation: {automatic: false}`
  in the metadata of the `cherrymountain` app in the scenario, and apply the experiment
  again.

### Rules of play

The simulation network (MGMT), the VM consoles, and the phenix host are out of
bounds for players. Anyone who can reach the phenix host can reach every
forward, the event API included. Keep the host on a network that you trust.

## The multi-site variant (`fleet`)

The `fleet` variant is not built yet. It is four breweries and a head office. A
site-to-site VPN over a mock internet of five BGP networks joins them. The
variant is a plan with tested parts, not a range that you can start.
The file [docs/multisite/PLANS.md](docs/multisite/PLANS.md) has the design and
its decisions. The file
[docs/multisite/REGIONS.md](docs/multisite/REGIONS.md) describes the four
places.

This repository has no `phenix-fleet.yml`. This section shows how to run the
four parts that exist. Then it shows how the fleet is planned to start.

| Part | What it runs | You need | Time |
|---|---|---|---|
| [A](#a-the-whole-wan-on-one-linux-host) | The whole WAN as network namespaces: ten routers and a host at each site | One Linux host and root. No phenix and no VMs | 10 min |
| [B](#b-the-wans-core-on-vyos-routers-under-phenix) | The core of the WAN on four VyOS routers under phenix and minimega | GitHub Actions on this repository | 50 to 70 min |
| [C](#c-the-four-sites-as-phenix-topology-files) | The four sites as generated phenix files, checked offline | Python | 2 min |
| [D](#d-the-whole-wan-as-a-phenix-variant-wan) | The whole WAN as a phenix variant: ten VyOS routers and five hosts. Nobody ran this part yet | A phenix host with the draft `vrouter` change, and two images | Not measured |

### A. The whole WAN on one Linux host

This part is the lab of [spikes/wan-bgp](spikes/wan-bgp/README.md). It has the
transit carrier, four ISPs, and the head office on two of those ISPs. It also
has three site edges, the five tunnels with BGP and BFD inside, and one host
behind each edge. Each router is a network namespace with its own FRR. The
tunnels are WireGuard in this lab. The plan for the range is route-based IPsec,
which the next part runs.

Use a host or a container whose own FRR you do not need. The lab works inside
its own namespaces. It also writes the FRR files of each router under
`/etc/frr/<router>` and `/var/run/frr/<router>`. It removes those files at
teardown.

1. Install the necessary packages on the host (Ubuntu 24.04, or a different system
   with Python 3.12 or later). The Python packages go into an environment of their
   own, because Ubuntu does not let pip change the Python of the system, and its
   package `python3-pydantic` is too old:

   ```shell
   sudo apt-get install iproute2 frr wireguard-tools wireguard-go nftables traceroute iputils-ping python3-venv
   python3 -m venv ~/brew-venv
   ~/brew-venv/bin/pip install 'pydantic>=2.10' pyyaml
   ```

2. Run the lab from a checkout of this repository. The command builds the lab,
   runs its checks and its faults, and removes it. It takes about six minutes
   and prints `PASS` or `FAIL` for each of its 30 checks:

   ```shell
   cd spikes/wan-bgp
   sudo -E ~/brew-venv/bin/python netns_lab.py
   ```

3. To examine the lab, keep it up:

   ```shell
   sudo -E ~/brew-venv/bin/python netns_lab.py --keep          # with the checks
   sudo -E ~/brew-venv/bin/python netns_lab.py --up-only       # without them
   ```

   | To see | Run |
   |---|---|
   | The routers and hosts | `sudo ip netns list` |
   | The BGP sessions of the head office | `sudo ip netns exec fr-fw-edge vtysh -N fr-fw-edge -c 'show bgp ipv4 unicast summary'` |
   | The routes of a site through its tunnels | `sudo ip netns exec fc-fw-edge vtysh -N fc-fw-edge -c 'show ip route bgp'` |
   | One of the tunnels of a site (`wgs-fc-a` is the primary and `wgs-fc-b` is the backup). With `wireguard-go`, `wg show` alone lists each tunnel of the lab | `sudo ip netns exec fc-fw-edge wg show wgs-fc-a` |
   | A host at Fort Collins that reaches the head office | `sudo ip netns exec fc-historian ping -c 3 10.20.30.11` |
   | The path between two sites, through the head office | `sudo ip netns exec fc-historian traceroute -n 192.168.20.11` |

4. Remove the lab:

   ```shell
   sudo -E ~/brew-venv/bin/python netns_lab.py --down
   ```

The run writes `summary.md` under `evidence/wan-bgp-netns`. It also writes the
configuration and the final tables of each router there. To write to a
different directory, set `CM_EVIDENCE_DIR`. `~/brew-venv/bin/python vyos_sketch.py`
writes the same WAN as VyOS commands in `vyos-sketch/`, one file for each router.

### B. The WAN's core on VyOS routers under phenix

Four VyOS routers and two hosts boot under phenix and minimega. The routers are
two ISPs, the edge of the head office, and the Fort Collins edge. At first
boot, each router takes its BGP and BFD from the `bgp` block of the phenix
`vrouter` app, and its tunnels from the `config` list of that app. Both keys
need a change to phenix that is still a draft
([GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)).
One job builds the tunnels with WireGuard, and two jobs build them with
route-based IPsec.

This part runs in GitHub Actions, as the `wan-bgp-vyos` job of the workflow
[spikes.yml](.github/workflows/spikes.yml).
The job builds the VyOS image, patches phenix, and boots the routers. Then it
runs its checks, with the faults and with a restart and a crash of the edge of the
head office. It has
three parts: one for WireGuard, and two for IPsec (only the site opens the
tunnels, or both ends open them). It uploads
`evidence-wan-bgp-vyos-wireguard`, `evidence-wan-bgp-vyos-vti`, and
`evidence-wan-bgp-vyos-vti-both`.

- The first runs are in the repository from which this one came, and they
  started with a push to its branch `test-wan-bgp-vyos`. In
  [run 42](https://github.com/GhostofGoes/sceptre-phenix-topologies/actions/runs/45397506760),
  each of the three parts passed 56 of 56 checks.
  [Run 43](https://github.com/GhostofGoes/sceptre-phenix-topologies/actions/runs/46053310679),
  the first one with the `bgp` block, passed too.
- To run it, start the workflow by hand. Set its input `spikes` to
  `wan-bgp-vyos`, and leave the other inputs as they are. The last such run in this
  repository is
  [run 9](https://github.com/GhostofGoes/brew/actions/runs/51912233696)
  (2026-12-26). Each of its three parts passed 64 of 64 checks.
- The job builds the phenix that the range runs on, the fork's branch `brew`, with
  the change as a patch. The branch moves. When the patch no longer applies, the job stops
  there, and
  [spikes/wan-bgp/README.md](spikes/wan-bgp/README.md#steps-1) says what to do.
- No person tried a run on a different phenix host. The steps of the job are
  the recipe. The action [.github/actions/cm-lab](.github/actions/cm-lab)
  prepares the host. `spikes/wan-bgp/patches/vrouter-bgp.brew.patch` goes onto phenix.
  `sudo -E python vyos_ci.py` in `spikes/wan-bgp` runs the experiment
  `spike-wan-bgp`.

A run takes about 50 minutes when the VyOS image of the month is in the cache.
It takes about 70 minutes when the workflow builds the image.
[spikes/wan-bgp/README.md](spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers)
has the results of each run.

### C. The four sites as phenix topology files

The generators write a set of phenix files for each site from the single-site
plant (`topology/plant/plant.yaml`) and a short description of each site
(`topology/plant/sites.yaml`). The files are committed. To make them again and to check
them, run these commands in the root of this repository. They need Python 3.12 or later
with `pydantic` 2.10 or later and `pyyaml`. The environment of part A has both. These
commands are enough after a change of `sites.yaml`. After a change of a different source,
for example `plant.yaml` or `topology/wan/wan.yaml`, use the longer list of the
[README](README.md#regenerate-and-test):

```shell
. ~/brew-venv/bin/activate
(cd topology/tools/plantgen && python -m plantgen)            # the files of each site, and its topology and workflow
python topology/fuxa/build_project.py --all                   # the FUXA projects, with those of each site
python sync.py                                                # the scenario and the injected files of each site
(cd tools/netcheck && python -m netcheck --site fc)           # check one site: fr, ep, cs, or fc
```

| File | What it is |
|---|---|
| `topology/phenix-configs/topology-site-fr.yml`, `-ep.yml`, `-cs.yml`, `-fc.yml` | The nodes of each site: 39, 35, 26, and 19 with the sensors |
| `topology/phenix-configs/scenario-site-<code>.yml` | The app blocks of the site, its firewall rules, and its SoH tests. Its header lists what the site does not have yet, and each SoH check of `full` that is left out |
| `topology/phenix-site-<code>.yml` | The workflow of the site, with the VLAN IDs of the fleet and a bridge of its own |
| `topology/plant/generated/fleet/<code>/` | What plantgen writes for the site: tags, registers, and app blocks |
| `topology/fuxa/fleet/<code>/` | The FUXA projects of the site. The header of each screen names the site |
| `topology/phenix-injects/fleet/<code>/` | The site's copies of the injected files that hold names or addresses |

Do not apply a site's workflow yet. Nobody started a site, and these parts
are missing or did not run:

- The `cherrymountain` app did not run for a site on VMs. The app
  ([apps/README.md](apps/README.md)) has a `site` key for the files of a site,
  and its tests run each stage of the app on the four sites.
- The sensor did not boot with its first-boot files, which are in
  `topology/phenix-injects/sensor/`. The published build of the image
  `cm-sensor.qc2` can be older than these files
  ([images/README.md](images/README.md#cm-sensor)).
  A site with a sensor has no Malcolm of its own, so the sensor of a site alone
  stays idle. One of its health checks confirms that.
- The scenario of `fr` has no `wireguard` app, because the vendor's workstation is on
  the internet. Thus the vendor cannot come in at a site that runs alone. The mirror
  that feeds `fr-malcolm` is in the scenario, and it did not run.
- The edge of a site has its WAN side in the scenario: the ISP links, the
  default routes, NAT, and the tunnels to the head office (at `fr`, to the
  other sites). The edge of `fc` is also the name server of its site. No file puts the
  sites and the ISPs of part D in one experiment yet. Thus the tunnels of a
  site that runs alone stay down. The scenario of a site needs the `vrouter`
  app of
  [GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27),
  as part D does.

netcheck prints what no firewall separates at a site. Fort Collins and
Colorado Springs have one flat plant network. Thus their PLCs, operator
stations, and SCADA host reach each other with no firewall between them.

The kit in [spikes/site-profiles](spikes/site-profiles/README.md) was the
probe for this part. It does not run on the current plantgen.

### D. The whole WAN as a phenix variant (`wan`)

The `wan` variant is the mock internet and the company's WAN, with no plant.
It has the two routers of the transit carrier, four ISPs, the edge of the head
office, and the edges of the three other sites. It also has one host behind
each edge and one host on the internet. That is 15 VMs, 15 vCPUs, and 25 GB.

Nobody ran this variant yet. Its files are generated and tested offline. The
four routers of part B commit the lists of the same generator in CI, and they
passed each check there. The filter on the ISP links of an edge is newer than
those runs. That filter, the other six routers, the transit carrier, and the SoH
tests are not proven on VMs. The first run is stage 2 of
[PLANS.md §8](docs/multisite/PLANS.md#8-stages).

The tool [tools/wangen](tools/wangen/README.md) writes the three files of the
variant from `topology/wan/wan.yaml`: `topology/phenix-wan.yml`,
`topology/phenix-configs/topology-wan.yml`, and `topology/phenix-configs/scenario-wan.yml`.

Before you start, make sure that the phenix host has these items:

- A phenix that accepts the `bgp` block and the `config` list of the `vrouter`
  app for VyOS. That change is a draft
  ([GhostofGoes/sceptre-phenix#27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)).
  Without it, the routers boot with addresses only, and no SoH test passes.
- The images `vyos.qc2` and `cm-svc.qc2` in `/phenix/images`
  ([step 5](#5-pull-the-vm-images)).
- No other variant in the `running` state. The `wan` variant uses the VLAN IDs
  of the fleet, 100 to 599.

1. On the phenix host, check the workflow without a start:

   ```shell
   T=cherrymountain-brewery    # phenix looks the name up under /phenix/topologies
   docker exec phenix phenix workflow apply -n -b cherrymountain-wan -c phenix-wan.yml $T
   ```

2. Start the variant:

   ```shell
   docker exec phenix phenix workflow apply -b cherrymountain-wan -c phenix-wan.yml $T
   ```

   The experiment is `cherrymountain-wan`, on the bridge `cherrymtn-wan`.

3. Make sure that the VMs run, as in [step 7](#7-wait-then-check-health):

   ```shell
   docker exec phenix phenix vm info cherrymountain-wan
   ```

4. Open the SoH page at `http://<host>:3000/soh/cherrymountain-wan`. The soh
   app starts its tests five minutes after the start. Each of the four site
   hosts pings through the VPN, and pings `inet`, the host on the internet.
   The edge of the head office must have the default route of each of its two
   ISPs. The edge of each other site must have a BGP session in each of its
   tunnels.

5. To examine a router, open its console in the phenix UI and log in as `vyos`
   ([step 8](#8-connect-from-your-own-computer)). Then run a command in it:

   | To see | Command in the router |
   |---|---|
   | The BGP sessions | `vtysh -c 'show bgp ipv4 unicast summary'` |
   | The IPsec tunnels | `sudo swanctl --list-sas` |
   | The default routes of a site, one for each uplink | `ip -4 route show default` |
   | The packets that a filter of an edge dropped. Rules 100 to 104 are the source filter of the head office. Rule 399 is the filter on the ISP links | `sudo journalctl -k \| grep -e ipv4-FWD-filter -e ipv4-INP-filter` |

To change the WAN, edit `topology/wan/wan.yaml`. Then run the commands of
[Regenerate and test](README.md#regenerate-and-test) in the Python environment of
[part C](#c-the-four-sites-as-phenix-topology-files), because the files of the four
sites follow this file too. Then apply the workflow again. `vpn.kind` selects
route-based IPsec (`vti`) or WireGuard. `vpn.hub_opens` selects which end opens the
IPsec tunnels.

The scenario has one SCORCH run for each fault. Each run makes the fault, waits
20 seconds, and checks where the traffic goes. Then it repairs the fault,
waits 90 seconds, and checks the return. In each stage, each site host must
reach the host of the head office and the host on the internet. Nobody ran
these runs on VMs yet. Part B runs the first, the second, and the fourth fault
on four routers.

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-wan --run 0
```

| Run | Name | What it does |
|---:|---|---|
| 0 | `site-uplink-silent` | ShadeCast drops each packet on its link to Fort Collins. The tunnel and the default route of the site move to the second uplink, and return after the repair |
| 1 | `head-office-uplink-silent` | ShadeCast drops each packet on its link to the head office. The head office keeps one default route, and the site keeps its first tunnel |
| 2 | `isp-loses-transit` | The transit carrier drops each packet on its link to ShadeCast. ShadeCast takes its default route back from the head office. During this fault, the run does not ask the sites for the internet. Fort Collins keeps the default route through ShadeCast, because the gateway still answers |
| 3 | `head-office-restart` | The edge of the head office restarts. After eight minutes, it must have both default routes, and each site host must reach the head office |

A run repairs its fault itself, also when it fails or when you cancel it. If
phenix itself stopped during one of the runs 0 to 2, or if the page of the run
shows that its cleanup failed, run the cleanup stage alone:

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-wan --run 0 --cleanup
```

### How the fleet is planned to start

None of this works yet. This section tells you what a start will need.
[PLANS.md §8](docs/multisite/PLANS.md#8-stages) has the stages.

| Before the fleet can start | State |
|---|---|
| The first run of the single site on a phenix host (stage 0) | Not done. Start with `ci`, as [step 6](#6-start-the-range) says |
| A cluster of three minimega nodes. A full-size packet must go between two nodes on the bridge of the fleet (stage C) | Not run. The test is a ping of 1472 bytes with fragmentation not permitted. Do the test after `phenix doctor` passes its bridge-trunk check on each node |
| A phenix that accepts the `bgp` block and the `config` list of the `vrouter` app | A draft pull request |
| A `wan` variant: the mock internet and the four site edges, 15 VMs (stage 2) | Built and not run on VMs. Part D shows how to start it |
| The site files (stage 3) | Built and checked offline. Part C lists them. No site started |
| The change of the app for the sites, and the sensor image (stages 3 and 4) | Built and tested offline. The app did not run for a site on VMs. An older build of the image booted in CI, without its first-boot files |
| The `fleet` workflow, the services of the head office, and the firewall rules between sites other than the rules of the sensors (stage 4) | Not built |

When those items exist, you will start the fleet on the head node of the cluster. For the
other variants, one `workflow apply` is the start. The fleet needs more steps. The apply
only stores the experiment. Then the scheduler of phenix chooses a node for each VM, and
then you start the experiment. [PLANS.md §4.8](docs/multisite/PLANS.md#how-the-fleet-starts)
has the commands.

- The experiment will be `cherrymountain-fleet`, on the bridge
  `cherrymtn-fleet`. It will have 136 VMs, 195 vCPUs, and 394 GB on three nodes
  of 48 cores and 512 GB.
- The workflow will set `deployMode: all`, so that the head node can also run VMs.
  The scheduler gives it none today. What to do about that is
  [an open decision](docs/multisite/PLANS.md#the-head-node-gets-no-vm-from-the-scheduler).
- The fleet will use VLAN IDs 100 to 599, so no other variant can run at the
  same time.

## Stop, reset, and clean up

```shell
# Stop. This exports the FUXA history and an InfluxDB backup first.
docker exec phenix phenix experiment stop cherrymountain-lite
# Start again with a fresh plant and the same passwords.
# For a different variant, use its apply line of step 6.
docker exec phenix phenix workflow apply -b cherrymountain-lite -c phenix-lite.yml cherrymountain-brewery
# Remove it, passwords included.
docker exec phenix phenix experiment delete cherrymountain-lite
```

- A stop and start gives a fresh plant. phenix builds the disk of every VM
  again from its image. Thus the simulation starts again, and the PLCs load
  and compile their programs again.
- A stop deletes everything that is stored inside a VM: the data of the
  historian, the batch count of the batch engine, the Malcolm and Wazuh data,
  and the Guacamole recordings. The passwords stay. Export what you want to
  keep before you stop.
- A stop writes its exports to a new folder in
  `/phenix/images/<experiment>/files/cherrymountain/`, named from the start
  time of the run (`20261224T220000Z`, in UTC). phenix does not remove these
  folders, and `experiment delete` keeps them too. They are small, so you can
  leave them. The size grows with the time that the range ran:

  | Variant | After a day | After a week |
  |---|---:|---:|
  | `ci` | 0.4 MB | 3 MB |
  | `lite` and `full` | 2 MB | 12 MB |

  To delete a folder that you do not need:

  ```shell
  du -sh /phenix/images/cherrymountain-lite/files/cherrymountain/*
  sudo rm -r /phenix/images/cherrymountain-lite/files/cherrymountain/20261224T220000Z
  ```

- Start with `workflow apply` or from the phenix page, and not with
  `phenix experiment start`. After that command, the five-minute status refresh
  of the app does not run. The forwards to the web pages do open. If you used it,
  refresh by hand:
  `docker exec phenix phenix experiment trigger <experiment> running cherrymountain`.
  The planned `fleet` variant is the one exception. Its apply does not start it
  ([PLANS.md §4.8](docs/multisite/PLANS.md#how-the-fleet-starts)).
- The simulation ends after 7 days (24 hours in `ci`). For a longer exercise,
  stop and start the experiment.

## Build an image yourself

This section is the backup for [step 5](#5-pull-the-vm-images). The published
images are the usual source. A pull takes minutes, and a build of every image
takes hours. Build an image on the host only in these cases:

- You changed an image configuration and want to test the image before you
  push the change.
- The host cannot reach `ghcr.io`, or a published image is missing.
- You need a `vyos.qc2` with the `miniccc` of your minimega.
- You run `full` with its Kali Purple workstation
  ([Kali Purple](#kali-purple-full-only)).

A build is the same three commands for every image configuration. It runs
inside the phenix container and needs internet access. It does not need KVM.
The last command puts `miniccc` of your minimega into the image. The example
builds the four `ci` images. For a different image, put its name in the list
(the table in [step 5](#5-pull-the-vm-images) has the names):

```shell
build_image() {
  docker exec phenix phenix config create "/phenix/brew/images/$1.yml"
  docker exec phenix phenix image build -o /phenix/images -c -x "$1"
  docker exec phenix phenix image inject-miniexe /opt/minimega/bin/miniccc "/phenix/images/$1.qc2"
}
for image in cm-sim cm-otsim cm-openplc cm-fuxa; do build_image "$image"; done    # ci
```

Two images get protonuke, the stand-in for internet traffic:

```shell
cp /phenix/images/cm-svc.qc2 /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /opt/minimega/bin/protonuke /phenix/images/cm-desktop.qc2
```

The VyOS router image has its own script in another repository. It needs `make`
(`sudo apt install -y make`) and a copy of `miniccc` in `/phenix`, which it finds
by itself:

```shell
docker cp minimega:/opt/minimega/bin/miniccc /phenix/
git clone -b ci-e2e-minimega https://github.com/GhostofGoes/sceptre-phenix-images.git
cd sceptre-phenix-images && sudo make vyos && sudo mv vyos.qc2 /phenix/images/
```

Facts about image builds:

- `cm-malcolm` (64 GB) is the slowest by far. `cm-desktop` and `cm-ews`
  install a desktop and also take a long time.
- A build puts `<name>.tar` (a cache of the base system) and `<name>.log`
  beside the image. If a build fails, read the log. Delete the `.tar` to save
  disk space, or after you change the package list of an image.
- To build an image again, run `docker exec phenix phenix image delete <name>`
  first. `phenix config create` fails when the configuration already exists.
- `cm-sim` installs the simulation from this repository at the commit that
  `CM_REF` names in `images/cm-sim.yml`. Thus that commit must be on GitHub.
- A change to a configuration on `main` starts the Images workflow, which
  publishes the image again. To publish the images of a different branch, run
  the workflow on that branch from the Actions page.

### Kali Purple (full only)

`full` also needs the Kali Purple image of soc-purple. It is not one of the
image configurations of this range, and the Images workflow does not publish
it. The recipe is in `sandialabs/sceptre-phenix-images`. Build it from the
release `v2026.12.03` of that repository. The recipe of `v2026.12.10` and later
also installs Malcolm in the image, has a disk of 160 GB, and wants 8 or more
cores and 32 GB of memory. soc-purple has 4 cores and 24 GB, and the range has
its own Malcolm (the node `malcolm`).

Clone the repository under `/phenix`. The phenix container builds the image, and
it sees no other directory of the host. The build needs `make`, internet access,
and a copy of `miniccc` in `/phenix`. `make kali-purple-bundle` stages about 2 GB
of container images with the Docker of the host. With these in the VM image,
parseus installs at first boot without a network. The range has no network to
the internet.

The build takes the newest version of parseus. This is on purpose, so do not set
`PARSEUS_REF`. Two builds can thus have different versions. Keep a copy of a
`kali-purple.qc2` that works.

```shell
sudo apt install -y make
docker cp minimega:/opt/minimega/bin/miniccc /phenix/
git clone -b v2026.12.03 https://github.com/sandialabs/sceptre-phenix-images.git /phenix/kali-images
cd /phenix/kali-images
make kali-purple-bundle
make kali-purple PARSEUS_OFFLINE=1 && sudo mv kali-purple.qc2 /phenix/images/
```

Without this image, leave soc-purple out ([step 2](#2-prepare-the-host)).

## Troubleshooting

| Symptom | What to do |
|---|---|
| `... is a Git LFS pointer; run git lfs pull` | Run `git -C /phenix/brew lfs pull`, then apply again |
| No `/dev/kvm` | Run `kvm-ok`. On a cloud VM, turn on nested virtualization |
| `oras pull` says that the image or the tag does not exist | Make sure that the name and the tag are correct ([step 5](#5-pull-the-vm-images)). A branch other than `main` has images only after someone ran the Images workflow on it |
| An image build fails | Read the end of `/phenix/images/<name>.log` for the URL or package that failed, and try again. The builds download from Ubuntu, GitHub, PyPI, npm, and vendor repositories |
| The VyOS build fails | It builds the rolling branch of VyOS, which is sometimes broken for a day. Pull the published `vyos.qc2` as an alternative ([step 5](#5-pull-the-vm-images)), or try later and keep a `vyos.qc2` that works |
| `workflow apply` says that a second experiment cannot use the bridge or VLANs | A different variant is running. Stop it first |
| `phenix-tunneler` lists nothing, or a VM is missing | Run `docker exec phenix phenix vm forward list <experiment> <vm>` and read the status ([step 8](#8-connect-from-your-own-computer)). `waiting`: the VM does not run, or its agent does not answer yet. Open the console of the VM. `retrying`: `-o json` shows the error, and phenix tries again by itself. If the error is `the miniccc client of the VM is not active`, open the console of the VM too. An empty table for a VM that step 8 names means that the experiment does not run |
| A page does not answer on its local port | The service of that VM is still starting. Open the console of the VM and look at the service |
| SoH fails on a PLC | On the console of the PLC, `journalctl -u cm-openplc-provision` shows the upload and the compile. If the check says `STATUS:STOPPED`, somebody stopped the program. If it says `STATUS:ERROR`, see the next row |
| A PLC stopped by itself, and all its outputs are 0 | The PLC runtime stops its program when the VM gets no CPU for about one second. The status is then `STATUS:ERROR`, and `journalctl -u openplc-runtime` on the console of the PLC says `stuck in one scan` or `Exiting with code 42 for a safe-mode restart`. The PLC starts the program again by itself after about half a minute, and `journalctl -u cm-openplc-watch` has a line for each start. If there are many lines, find out why the VM stands still: a paused VM, a snapshot, or a host with too little CPU or memory. A program with the status `STATUS:STOPPED` was stopped by a person and stays stopped. To start it, run `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py start --plc plc-cellar --host 10.20.10.12` on `ews`, with the name and the address of the PLC. `ci` has no `ews`: there, run `systemctl restart openplc-runtime` on the console of the PLC, and the program starts by itself within about a minute. |
| Nothing moves in FUXA | Run `curl -s http://localhost:18080/api/v1/health`. If it says `starting`, a part of the simulation did not join. On the console of sim-ctl, run `cm-federation status`: `missing` names the parts that did not come. On the device, run `journalctl -u ot-sim`. On each of the two, `nft list table inet cm_mgmt` shows whether the firewall of the simulation network drops packets. The log of the broker is `/var/log/helics-root-broker.log` on sim-ctl. See also [When a part of the simulation stops](#when-a-part-of-the-simulation-stops) |
| The health check of the event API says `degraded`, or the values of one device stand still | A part of the simulation stopped. Usually the simulation starts again by itself within a minute. If it does not, see [When a part of the simulation stops](#when-a-part-of-the-simulation-stops). In the reply of the health check, `silent` names the parts of sim-process, sim-power, sim-building, and sim-ctl that sent nothing: the one with the most seconds stopped first |
| bas-fuxa shows no values | On a `bas-*` console, `journalctl -u ot-sim \| grep bacnet-server` must say "first values from the message bus". [topology/phenix-injects/otsim/README.md](topology/phenix-injects/otsim/README.md) has more |
| FUXA does not take a value or a button | In your own browser, you are not signed in. Sign in as `operator` ([step 9](#9-passwords)). On an operator station, the sign-in of the station did not work yet. `cat /run/cm-kiosk/status` on its console says why. The station keeps trying, and the SoH check `kiosk-operator-session` shows the same |
| A brew does not start | Read **Status** on the Batch view. `start refused` names the cause: the brewhouse PLC is not idle (press **Abort** if it runs or holds a phase outside a batch, or **Reset** if its last phase is Complete or Aborted, then **Start** again), a vessel has an entry permit, no fermenter is empty, or there is no link to the PLC. If the view shows nothing, run this on the scada-fuxa console: `journalctl -u fuxa \| grep cmBatchEngine` |
| Malcolm shows no traffic | Run `cm-malcolm-health` on its console. Then run `docker exec minimega ovs-vsctl --columns=name,options find interface type=gre` on the phenix host. It must show one tunnel port with `df_default="false"`. Without that option, packets of full size are lost: the phenix image is then not the one of [step 4](#4-get-and-start-phenix). If there is no tunnel port, the `mirror` app failed at the start: read `docker logs phenix` |
| SCORCH run 0 does not continue after `analyst-review` | It waits for the analyst. End the pause on the phenix page ([Scripted runs](#scripted-runs)). `exit` in the shell of the command does nothing |

## Known limits

Be ready for these limits. [DESIGN.md §19](docs/DESIGN.md#19-risks-and-open-questions)
has the full list.

- The range did not run on VMs under phenix. The first boot of each image is the
  first real test of its provisioning scripts.
- Some parts ran for real outside a VM:
  - The batch engine, its view, and the operator sign-in, in a FUXA server.
  - The BACnet controllers, against BACnet clients.
  - Every PLC program, through the compiler, and the five full ones in the PLC
    runtime (in Docker, without the real field devices).
  - The first-boot setup of Malcolm and its capture containers, on a stand-in
    for the mirror.
  - The Guacamole stack.
- On a real range, look at these things first:
  - FUXA can write to the brewhouse PLC over OPC UA.
  - Wazuh takes the `admin` password from `secrets.json`.
  - The drops of the firewalls reach Wazuh. The script that turns the logging
    of the routers on never ran on VyOS. Run `cat /tmp/cm-vyos-config.done` on the
    console of a router ([step 8](#8-connect-from-your-own-computer) has the login).
    An empty file means that VyOS took and committed every step. A file
    with text lists the steps that failed. No file means that the commit
    failed, or that the script did not run.
- The packaging line does not run every day. A shift packages one tank of beer,
  and two brew days make two tanks a week. On a morning without beer the line
  stays stopped. When BBT-202 runs dry during a shift, the filler and the keg
  filler hold and start again when the crew refills it. The Packaging screen then
  shows **Waiting for beer**, and there is no alarm. A **Bowl low** alarm means
  that BBT-202 has beer that does not reach the filler.
- The time limits of the batch engine are estimates. If a healthy phase is
  held for "phase timed out", press **Restart**, and tell us which phase.
- The multi-site parts have two more limits:
  - Each edge router has a filter for the packets that are addressed to the
    router itself on its ISP links. That filter passed no test on a VM yet.
  - The account `sensor`, which the sensors of the sites use at Malcolm, can
    also sign in to the web pages of Malcolm. The basic authentication of
    Malcolm has no roles.

## Where to go next

- [DESIGN.md §15.9](docs/DESIGN.md#159-operations): the operations runbook, the
  failure modes, and the security of the range itself.
- [§10](docs/DESIGN.md#10-network-architecture): the zones, the addresses, and
  which hosts can talk to which.
- [§14](docs/DESIGN.md#14-blue-team-monitoring): the detections.
- [§15.6](docs/DESIGN.md#156-scorch-pipelines): the SCORCH runs.
- [§15.10](docs/DESIGN.md#1510-white-cell-3d-view-cm-viz): the 3D view.
- [sim/README.md](sim/README.md): the simulation and every event.
- [apps/README.md](apps/README.md): the phenix app of the range and its status.
- [README.md](README.md#regenerate-and-test): "Regenerate and test", for after a
  change to the plant, a site, or the WAN.
- [docs/multisite/PLANS.md](docs/multisite/PLANS.md): the plans for the
  multi-site `fleet` variant.
- [docs/multisite/REGIONS.md](docs/multisite/REGIONS.md): the utilities and
  the rules of its four places.

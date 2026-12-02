# CherryMountain Brewery: user guide

This guide takes you from an empty host to a running CherryMountain range.
Then it shows you how to reach and use each part of the range. Follow it from
top to bottom the first time. [README.md](README.md) says what is in this
repository, and [DESIGN.md](docs/DESIGN.md) explains why the range is built as
it is.

> Read this first. The full range is not yet tested on a real phenix host. The
> simulation, the apps, the PLC programs, and the network rules are tested
> offline. Parts of the range ran in Docker and on loopback. Every step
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
| [4](#4-build-and-start-phenix) | Build the phenix container and start it | 30 min |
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
  The four `ci` images need about 20 GB.
- Software: Docker with the Compose plugin, Git, [Git LFS](https://git-lfs.com/),
  and [oras](https://oras.land/docs/installation). oras pulls the VM images
  from the registry. You need Go only for the backup path
  ([Build an image yourself](#build-an-image-yourself)).
- Internet access while you set up. The running range needs none.

Most VMs of `full` are idle, so its 68 vCPUs can be more than the host has.
Its 160 GB of VM memory cannot. On a smaller host, lower the memory of the two
large nodes in `topology/phenix-configs/topology-soc.yml`. Make the same change
in `tools/netcheck/netcheck/plan.py`, because a test compares the two files.

- Lower the `memory` of malcolm from 49152 to 32768, or to 24576. 24576 is the
  least that Malcolm supports, and the sensor then runs a smaller OpenSearch
  heap.
- Lower the `memory` of soc-purple from 24576 to 16384, or delete soc-purple.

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

The range needs a fork of phenix (branch `ci-e2e-minimega`). Only that fork
keeps the port forwards to the web pages of the VMs open for an experiment
that you start from the command line.

Clone the fork into a work directory of your choice, for example your home
directory. Step 4 builds phenix from that clone. Then clone this repository
to `/phenix/brew` and link its `topology/` directory:

```shell
git clone -b ci-e2e-minimega https://github.com/GhostofGoes/sceptre-phenix.git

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

## 4. Build and start phenix

Run these commands from the work directory that holds the `sceptre-phenix`
clone of step 3.

1. Build the phenix image from the fork of phenix, with the apps of the apps
   fork. The branch `feat-cherrymountain-apps` of the apps fork has the app of
   the range (`cherrymountain`) and its SCORCH component (`plantevent`). Thus
   the image needs no second build. SCORCH is the part of phenix that runs
   scripted scenarios. The build takes about 20 minutes. It needs BuildKit,
   which current Docker uses by default.

   ```shell
   cd sceptre-phenix
   docker build -f docker/Dockerfile \
     --build-arg APPS_REPO=github.com/GhostofGoes/sceptre-phenix-apps \
     --build-arg APPS_BRANCH=feat-cherrymountain-apps \
     -t phenix:cherrymountain .
   ```

2. Tell Compose to use that image, then start phenix and minimega. With the
   override file, you do not edit the `docker-compose.yml` of the fork.

   ```shell
   cd docker
   cat > docker-compose.override.yml <<'EOF'
   services:
     phenix:
       image: phenix:cherrymountain
   EOF
   docker compose up -d
   docker exec phenix phenix experiment apps
   ```

The last command must list `cherrymountain`, `ot-sim`, `helics`, `mirror`,
`wireguard`, and `protonuke`. The phenix web page is now at
`http://<host>:3000`, where `<host>` is the name or the address of the phenix
host. The page has no login in this setup, so keep the host on a network that
you trust.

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
  branch has the name of the branch as a tag, for example `feat-multisite`.
  Pull the tag of the branch that you cloned in step 3.
- Monthly rebuild: the workflow builds every image again one time each month.
  A rebuild gets the current `miniccc`, the current VyOS rolling release, and
  the newest version of each package that a configuration does not pin.
- miniccc and protonuke are in the images. `miniccc` is the agent that phenix
  uses to reach into a VM, and every image has it. `protonuke` makes the
  stand-in internet traffic, and `cm-desktop` and `cm-svc-protonuke` have it.
  `cm-svc-protonuke` is a copy of `cm-svc` with protonuke added. The workflow
  builds the two programs from the minimega commit that the phenix fork pins
  (`.github/e2e/minimega.ref`).
- Contents: the package page of an image names the commit of this repository
  that the image was built from. [images/README.md](images/README.md) says what
  is in each image. `cm-sim` has the simulation of the commit that `CM_REF`
  names in `images/cm-sim.yml`.
- `cm-sensor`: the workflow also publishes the image of the Malcolm sensor of
  a site ([The multi-site variant](#the-multi-site-variant-fleet)). The three
  variants of the table do not use it.

If your minimega is a different version, a VM can fail to report to phenix.
If that occurs, inject your own `miniccc` or `protonuke` over the copy in the
image. Build the two programs first
([Build an image yourself](#build-an-image-yourself)):

```shell
docker exec phenix phenix image inject-miniexe /phenix/miniccc /phenix/images/cm-sim.qc2
docker exec phenix phenix image inject-miniexe /phenix/protonuke /phenix/images/cm-desktop.qc2
```

This does not work on `vyos.qc2`. Build that image yourself as an alternative.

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
- Read the output. A missing image does not stop the start. phenix marks that
  VM "do not boot" and prints a warning.

In `full`, the packet mirror of Malcolm needs one option on its tunnel port
(`df_default=false`). Without the option, packets of full size are lost. The
app of the range sets the option after every start, and step 7 shows you how
to make sure that it is set.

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
   Each VM is a tile. A tile with a live screenshot is a VM that booted.

2. Look at the state of health (SoH). SoH is the set of checks that phenix
   runs on the VMs of an experiment. Open
   `http://<host>:3000/soh/cherrymountain-ci`. The checks start about 10
   minutes after the last VM starts, so the page stays empty for a while. A
   first pass that fails only on the PLCs or on Malcolm is normal, because
   they were still starting. Run the checks again with this command:

   ```shell
   docker exec phenix phenix experiment trigger running cherrymountain-ci soh
   ```

3. Make sure that the simulation runs (`lite` and `full`). Start the tunneler
   of [step 8](#8-connect-from-your-own-computer) first, then run this command
   on your computer:

   ```shell
   curl -s http://localhost:18080/api/v1/health
   ```

   `"status": "ok"` with a `sim_time` that increases means that every part of
   the simulation joined. `"starting"` means that one part did not. See
   [Troubleshooting](#troubleshooting).

4. Read what the app of the range saw. Every five minutes, the app examines
   the provisioning of every VM and reads the key figures of the plant.

   ```shell
   docker exec phenix phenix config get experiment/cherrymountain-ci -o json -p | grep -A40 '"cherrymountain"'
   ```

   Look for `"provisioned": "n/m"`. For each host, look for `provisioned`,
   `pending`, `failed`, or `unreachable`.

5. Make sure that the mirror option is set (`full`). This command must print
   `"dfDefault": "set"`:

   ```shell
   docker exec phenix phenix config get experiment/cherrymountain-brewery -o json -p | grep dfDefault
   ```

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

- The ports stay the same when a VM restarts. `phenix-tunneler list` (in a
  second terminal) shows them. `phenix-tunneler move <id> <port>` moves a port
  that something on your computer already uses.
- If you turned the phenix login on, add `--username <you>` to `serve`. Then
  run `phenix-tunneler activate <id>` one time for each forward in `list`.
- To reach a different port of a VM, open the tile of the VM in the phenix
  page and click the arrow ("create port forward"). Choose a local port and
  the port of the VM. The tunneler uses the new forward immediately. For
  example, this is how you use an RDP client on the engineering workstation
  (`ews`, port 3389).
- To use the screen and keyboard of a VM, click the screenshot of the VM in
  the phenix page. This is how you reach the desktops, the HMI kiosks, and a
  shell on a VM.

Every Linux VM that is built from the images of the range logs in as `root`
with no password on its console. Two VMs are different:

- On `ews`, the password of root is locked. Its desktop logs in as `root`
  automatically, but a text console does not.
- soc-purple is the upstream Kali Purple image. The range does not set its
  console login.

Without the tunneler, on the phenix host itself, each forward also listens on
a random host port. Look the port up each time, and use the row whose
`dst port` is the port of the VM (1881 for FUXA):

```shell
docker exec phenix phenix mm -n cherrymountain-ci cc tunnel list scada-fuxa    # then open http://<host>:<src port>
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
  whose text is true. A closed breaker is a dark square, and the wire behind
  it is dark. A fan that runs turns, and a pipe with flow shows the flow in
  motion.
- A flag is an alarm. It is beside the value that it belongs to. A red square
  with a 1 is critical. A triangle with a 2 is high. A yellow triangle that
  points down with a 3 is medium. A blue diamond with a 4 is low. Hold the
  pointer on a flag to read the text of the alarm. The list in the header has
  all the alarms.
- A scale shows where a value is. The shaded band is the normal range, and a
  line across the band is an alarm limit. The black pointer is the value, and
  the hollow triangle on the left is the setpoint.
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
- Edit the screens. Only `admin` can open the editor (`/editor`).
- Acknowledge an alarm. Open the alarm list in the header. Every alarm except
  those of the lowest level stays until someone acknowledges it.

| To do this | Do this | On view |
|---|---|---|
| Change the temperature of a fermenter | Press **By hand** under that fermenter, then type in its **side** and **cone** boxes (`CEL.FV101.TT01.SP` and `TT02.SP`). **Profile on** gives it back to the fermentation profile of the PLC | Cellar |
| Change the temperature or carbonation of a bright tank | Use the **set °F** and **vol** boxes under the tank | Cellar |
| Change the fermentation profile for every fermenter | `CEL.PROFILE.TC01.SP` (fermenting, 66), `TC02.SP` (rest, 70), `TC03.SP` (crash, 34), `KC01.SP` (rest minutes, 180) | Cellar points |
| Brew | Press the **Start** button ([Brew a batch](#brew-a-batch)) | Batch |
| Run one brewhouse phase by hand, only while the Batch view says Idle | `BH.BATCH.XC01.PHASE` (1 to 10), then `BH.BATCH.XC01.CMD` (1 start, 2 hold, 3 restart, 4 abort, 5 reset) | Brewhouse points |
| Start a cleaning (CIP) circuit | Type the circuit (1 to 7) in **Circuit**, then press **Start**. **Hold**, **Resume**, and **Abort** are beside it (`UTL.CIP.XC01.CIRCUIT` and `XC01.CMD`). If the return flow of a wash is not proven in 30 s, the wash is held with its pumps off (**Held: return flow lost**, an alarm). Correct the route, then press **Hold** and **Resume** | Utilities |
| Start or stop the packaging line outside its shift | Press **Reset**, then **Start**. Press **Stop** to stop it (`PKG.LINE.PACKML.CMD` 1, 2, 3) | Packaging |
| Keep the packaging line stopped during its shift | Press **Hold**, and **Unhold** to release it. A **Stop** lasts about two minutes, because the operator of the line starts the line again | Packaging |
| Change the speed of the line | Use the **Speed setpoint** box | Packaging |
| Mark a vessel entry permit | `CEL.ENTRY.HS01.ENTRY` to `HS06`, `BH.ENTRY.HS01.ENTRY`, `HS02`. The Cellar and Brewhouse screens show which vessels are locked | Cellar points, Brewhouse points |
| Reset the CO₂ supply shutoff after a gas alarm | Press **Reset** in the CO₂ supply panel (`UTL.CO2.XC01.RESET`). The PLC accepts it after the detection relay is healthy for 60 s | Utilities |
| Change the demand target, or mark tomorrow as a brew day | Use the **Target kW** box. Use **Set** and **Clear** beside Brew day | Power |

The plant also runs on a clock:

- The clock starts on a Wednesday at 04:30 (simulated local time).
- Brew days are Monday and Wednesday at 05:00.
- The packaging shift is 06:00 to 14:30 on weekdays.
- The power PLC exercises the generator on Wednesdays at 10:00.

The cellar crew racks finished fermenters, keeps the serving tank filled, and
cleans emptied vessels when the plant needs it. You do not start the packaging
line. Its operator, a part of the simulation, presses Reset and Start at the
panel of the line at 06:00 and Stop at 14:30. The operator also starts the
line again when it stood stopped for two minutes during the shift.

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
| **Start** | Adds one brew to the queue. The brew starts when the brewhouse PLC is idle, no brewhouse vessel has an entry permit, and a fermenter is empty |
| **Hold** | Pauses at the next safe point. The phase that runs stops its equipment and keeps the time that it served |
| **Restart** | Continues a held batch |
| **Abort** | Stops the phase, empties the queue, and ends the batch as Aborted |
| **Reset** | Acknowledges a Complete or Aborted batch, and clears the queue and the alarms of the engine |

- **Status** says what the batch does, or why it waits. A start that is
  refused stays in the queue and begins when the cause is gone.
- One brew takes five to six hours. A brew day is two brews into one
  fermenter.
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
  **Restart** or **Abort**.
- Do not write to the phase and command tags while a batch runs. The engine
  holds the batch if the PLC does something that the engine did not ask for.

### Building automation (bas-fuxa)

Open `http://localhost:11882`. The **Building** screen is a plan of the
building. It shows the taproom with its rooftop unit, the cold room, and the
brewhouse hood. It shows the cellar from above with its four CO₂ sensors and
two purge fans. Beside the cellar are the three CO₂ tiers with what each one
does. The buttons for the purge fans and the horns are there too, with the
sensors of the other areas. You read it like the screens of the plant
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
| Write a Modbus setpoint | `mbpoll -m tcp -a 1 -0 -1 -t 4 -r 106 10.20.10.12 6400` |
| Read an OPC UA value from plc-brewhouse (1680 is 168.0 °F) | `/opt/ews-venv/bin/uaread -u opc.tcp://10.20.10.11:4840/openplc/opcua -n "ns=2;s=BH.HLT.TT01.PV"` |
| Load a PLC program again | `python3 -I /usr/local/lib/cm-ews/cm_plc_tool.py upload --plc plc-cellar --host 10.20.10.12 --zip /opt/cherrymountain/ews/programs/plc-cellar.zip` (the PLC compiles for a few minutes) |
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
until the MQTT publisher of FUXA is built. A daily task copies the production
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
  each try.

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
  3D graphics.
- Event API, `http://localhost:18080/api/v1/`: `health`, `kpis` (batches,
  bottles, kegs, energy, demand, compliance figures), `state` (every value),
  and `events` (the injected events). [Run an exercise](#run-an-exercise)
  shows how to post events.
- Ground truth, `http://localhost:13001`: the dashboard "CherryMountain ground
  truth" graphs the records of the simulation and lists injected events. The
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

| Run | Name | What it does |
|---:|---|---|
| 0 | `vendor-maintenance` | A scripted vendor session uploads a PLC program again. The run makes sure that Wazuh and Malcolm saw it. Then it pauses for the analyst. Type `exit` to continue, which is why the run needs `-it` |
| 1 | `baseline-brew-day` | Requests a brew day and records its first half hour, with packet captures and exports |
| 2 | `utility-outage` | Opens the utility breaker for ten minutes, and makes sure that the generator carries the emergency loads |
| 3 | `cellar-co2-leak` | Releases CO₂ at a fermenter, and makes sure that the purge fans and the alarm operate |
| 4 | `packaging-shift` | Jams packaging machines on a degraded field network |

The command returns only when the run is done. Most runs take 30 to 45
minutes.

### Events by hand

Events by hand apply to `lite` and `full`. Post to the event API from your
computer, with the tunneler of step 8 running:

```shell
api=http://localhost:18080/api/v1
curl -s -X POST -d '{"event":"start-batch","brews":1}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"co2-leak","zone":"tank","rate":"high","duration":600}' $api/events
curl -s -X POST -d '{"event":"jam","machine":"labeler","duration":300}' $api/events
curl -s -X POST -d '{"event":"chiller-fault","action":"fail","compressor":1}' $api/events
curl -s $api/kpis
```

The API answers 202 to a good post. It answers 400 to a bad post and says
why. The events are `start-batch`, `utility-breaker`, `genset-exercise`,
`chiller-fault`, `co2-release`, `co2-leak`, `gas-detection`,
`refrigerant-leak`, `bess-thermal`, `jam`, `cip-panel`, `weather-step`,
`purge-fans`, and `spunding-fault`. [sim/README.md](sim/README.md) lists every
parameter.

Then compare what occurred (cm-viz, ground truth) with what the trainees saw
(FUXA, Malcolm, Wazuh).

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
| [B](#b-the-wans-core-on-vyos-routers-under-phenix) | The core of the WAN on four VyOS routers under phenix and minimega | GitHub Actions on this repository | 20 to 45 min |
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

1. Install the necessary packages on the host (Debian or Ubuntu):

   ```shell
   sudo apt-get install iproute2 frr wireguard-tools wireguard-go nftables traceroute iputils-ping
   python3 -m pip install pydantic     # Python 3.12 or later
   ```

2. Run the lab from a checkout of this repository. The command builds the lab,
   runs its checks and its faults, and removes it. It takes about six minutes
   and prints `PASS` or `FAIL` for each of its 30 checks:

   ```shell
   cd spikes/wan-bgp
   sudo -E python3 netns_lab.py
   ```

3. To examine the lab, keep it up:

   ```shell
   sudo -E python3 netns_lab.py --keep          # with the checks
   sudo -E python3 netns_lab.py --up-only       # without them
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
   sudo -E python3 netns_lab.py --down
   ```

The run writes `summary.md` under `evidence/wan-bgp-netns`. It also writes the
configuration and the final tables of each router there. To write to a
different directory, set `CM_EVIDENCE_DIR`. `python3 vyos_sketch.py` writes the
same WAN as VyOS commands in `vyos-sketch/`, one file for each router.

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
runs 53 checks, with the faults and a restart of the head office. It has
three parts: one for WireGuard, and two for IPsec (only the site opens the
tunnels, or both ends open them). It uploads
`evidence-wan-bgp-vyos-wireguard`, `evidence-wan-bgp-vyos-vti`, and
`evidence-wan-bgp-vyos-vti-both`.

- The runs so far started with a push to the branch `test-wan-bgp-vyos`. That
  branch is the feature branch, with the push trigger of the workflow extended
  to it. The last run in this guide is
  [run 38](https://github.com/GhostofGoes/sceptre-phenix-topologies/actions/runs/45354270513),
  with 53 of 53 checks in each of the three parts.
- The workflow also has a manual trigger with a `spikes` input. Set the input
  to `wan-bgp-vyos`. The runs above did not use this trigger.
- No person tried a run on a different phenix host. The steps of the job are
  the recipe. The action [.github/actions/cm-lab](.github/actions/cm-lab)
  prepares the host. The patch in `spikes/wan-bgp/patches/` goes onto phenix.
  `sudo -E python vyos_ci.py` in `spikes/wan-bgp` runs the experiment
  `spike-wan-bgp`.

A run takes about 20 minutes when the VyOS image of the month is in the cache.
It takes about 45 minutes when the job builds the image.
[spikes/wan-bgp/README.md](spikes/wan-bgp/README.md#the-same-wan-on-vyos-routers)
has the results of each run.

### C. The four sites as phenix topology files

The generators write a set of phenix files for each site from the single-site
plant (`topology/plant/plant.yaml`) and a short description of each site
(`topology/plant/sites.yaml`). The files are committed. To make them again and to check
them, run these commands on a host that has Python, `pyyaml`, and `pydantic`:

```shell
(cd topology/tools/plantgen && python -m plantgen)            # the files of each site, and its topology and workflow
python topology/fuxa/build_project.py --all                   # the FUXA projects, with those of each site
python sync.py                                       # the scenario and the injected files of each site
(cd tools/netcheck && python -m netcheck --site fc)  # check one site: fr, ep, cs, or fc
```

| File | What it is |
|---|---|
| `topology/phenix-configs/topology-site-fr.yml`, `-ep.yml`, `-cs.yml`, `-fc.yml` | The nodes of each site: 39, 35, 26, and 19 with the sensors |
| `topology/phenix-configs/scenario-site-<code>.yml` | The app blocks of the site, its firewall rules, and its SoH tests |
| `topology/phenix-site-<code>.yml` | The workflow of the site, with the VLAN IDs of the fleet and a bridge of its own |
| `topology/plant/generated/fleet/<code>/` | What plantgen writes for the site: tags, registers, and app blocks |
| `topology/fuxa/fleet/<code>/` | The FUXA projects of the site |
| `topology/phenix-injects/fleet/<code>/` | The site's copies of the injected files that hold names or addresses |

Do not apply a site's workflow yet. Nobody started a site, and these parts
are missing or did not run:

- The `cherrymountain` app did not run for a site on VMs. The app has a
  `site` key for the files of a site, and its tests run each stage of the app
  on the four sites.
- The sensor did not boot with its first-boot files. The image
  `cm-sensor.qc2` is published, and the files are in `topology/phenix-injects/sensor/`.
  A site alone has no Malcolm, so its sensor stays idle.
- The edge of a site has its WAN side in the scenario: the ISP links, the
  default routes, NAT, and the tunnels to the head office. No file puts the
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
each edge and one host on the internet. That is 15 VMs, 25 vCPUs, and 25 GB.

Nobody ran this variant yet. Its files are generated and tested offline. The
four routers of part B commit the lists of the same generator in CI, and they
pass each check there. The other six routers, the transit carrier, and the SoH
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
   T=/phenix/topologies/cherrymountain-brewery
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

5. To examine a router, open its console in the phenix UI
   ([step 8](#8-connect-from-your-own-computer)) and run a command in it:

   | To see | Command in the router |
   |---|---|
   | The BGP sessions | `vtysh -c 'show bgp ipv4 unicast summary'` |
   | The IPsec tunnels | `sudo swanctl --list-sas` |
   | The default routes of a site, one for each uplink | `ip -4 route show default` |
   | The packets that the source filter of the head office dropped | `sudo journalctl -k \| grep ipv4-FWD-filter` |

To change the WAN, edit `topology/wan/wan.yaml`, run `python -m wangen` in
`tools/wangen`, and apply the workflow again. `vpn.kind` selects route-based
IPsec (`vti`) or WireGuard. `vpn.hub_opens` selects which end opens the IPsec
tunnels.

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
| The change of the app for the sites, and the sensor image (stages 3 and 4) | Built and tested offline. Neither ran on VMs |
| The `fleet` workflow, the services of the head office, and the firewall rules between sites other than the rules of the sensors (stage 4) | Not built |

When those items exist, the plan is to start the fleet with one command, as for
the other variants. You will run it on the head node of the cluster:

```shell
# Planned. These files do not exist yet.
T=/phenix/topologies/cherrymountain-brewery
docker exec phenix phenix workflow apply -n -b cherrymountain-fleet -c phenix-fleet.yml $T     # check only
docker exec phenix phenix workflow apply    -b cherrymountain-fleet -c phenix-fleet.yml $T
```

- The experiment will be `cherrymountain-fleet`, on the bridge
  `cherrymtn-fleet`. It will have 136 VMs, 195 vCPUs, and 394 GB on three nodes
  of 48 cores and 512 GB.
- The workflow will name a node for each VM. It will set `deployMode: all`, so
  that the head node also runs VMs.
- The fleet will use VLAN IDs 100 to 599, so no other variant can run at the
  same time.


## Stop, reset, and clean up

```shell
docker exec phenix phenix experiment stop cherrymountain-lite      # stop; exports FUXA history and an InfluxDB backup first
docker exec phenix phenix experiment start cherrymountain-lite     # start again with a fresh plant and the same passwords
docker exec phenix phenix experiment delete cherrymountain-lite    # remove it, passwords included
```

- A stop and start gives a fresh plant. phenix builds the disk of every VM
  again from its image. Thus the simulation starts again, and the PLCs load
  and compile their programs again.
- A stop deletes everything that is stored inside a VM: the data of the
  historian, the batch count of the batch engine, the Malcolm and Wazuh data,
  and the Guacamole recordings. The passwords stay. Export what you want to
  keep before you stop.
- A stop writes its exports to
  `/phenix/images/<experiment>/files/cherrymountain/`.
- After a `phenix experiment start` from the command line, the five-minute
  status refresh of the app does not run. Start with `workflow apply` or from
  the phenix page. As an alternative, refresh by hand:
  `docker exec phenix phenix experiment trigger running <experiment> cherrymountain`.
- The simulation ends after 7 days (24 hours in `ci`). For a longer exercise,
  stop and start the experiment.

## Build an image yourself

This section is the backup for [step 5](#5-pull-the-vm-images). The published
images are the usual source. A pull takes minutes, and a build of every image
takes hours. Build an image on the host only in these cases:

- You changed an image configuration and want to test the image before you
  push the change.
- The host cannot reach `ghcr.io`, or a published image is missing.
- You need a `vyos.qc2` with your own `miniccc`.
- You run `full`, which needs [Kali Purple](#kali-purple-full-only).

A build needs two more repositories and Go 1.24 or later. Install Go with
`sudo apt install -y golang-go`. If `go version` shows an older version,
install Go from go.dev. Clone the two repositories next to `sceptre-phenix`.
Run the commands of this section from the directory that holds the three
clones:

```shell
git clone -b ci-e2e-minimega https://github.com/GhostofGoes/sceptre-phenix-images.git
git clone https://github.com/sandia-minimega/minimega.git
git -C minimega checkout "$(cat sceptre-phenix/.github/e2e/minimega.ref)"
```

Build the two programs that go inside the VMs, `miniccc` and `protonuke`:

```shell
cd minimega
source scripts/env.bash
./scripts/version.bash
CGO_ENABLED=0 go install -ldflags="-s -w" ./cmd/miniccc ./cmd/protonuke
cp bin/miniccc bin/protonuke /phenix/
cd ..
```

A build is the same three commands for every image configuration. It runs
inside the phenix container and needs internet access. It does not need KVM.
The example builds the four `ci` images. For a different image, put its name
in the list (the table in [step 5](#5-pull-the-vm-images) has the names):

```shell
build_image() {
  docker exec phenix phenix config create "/phenix/brew/images/$1.yml"
  docker exec phenix phenix image build -o /phenix/images -c -x "$1"
  docker exec phenix phenix image inject-miniexe /phenix/miniccc "/phenix/images/$1.qc2"
}
for image in cm-sim cm-otsim cm-openplc cm-fuxa; do build_image "$image"; done    # ci
```

Two images get protonuke, and VyOS has its own script:

```shell
# protonuke, the stand-in for internet traffic
cp /phenix/images/cm-svc.qc2 /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /phenix/protonuke /phenix/images/cm-svc-protonuke.qc2
docker exec phenix phenix image inject-miniexe /phenix/protonuke /phenix/images/cm-desktop.qc2

# the VyOS router image, from the images repository (it finds /phenix/miniccc by itself)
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
it. It is in `sandialabs/sceptre-phenix-images` since 2026-11-15. Use a
checkout that has `scripts/kali-purple.sh`, because the branch of the fork
that you cloned for the build can be older. The build needs `/phenix/miniccc`
([Build an image yourself](#build-an-image-yourself)).

The first command stages about 2 GB of container images, and it needs Docker
and internet access. With the container images in the VM image, parseus
installs at first boot without a network. The range has no network to the
internet.

```shell
cd sceptre-phenix-images
make kali-purple-bundle
make kali-purple PARSEUS_OFFLINE=1 && mv kali-purple.qc2 /phenix/images/
```

## Troubleshooting

| Symptom | What to do |
|---|---|
| `... is a Git LFS pointer; run git lfs pull` | Run `git -C /phenix/brew lfs pull`, then apply again |
| No `/dev/kvm` | Run `kvm-ok`. On a cloud VM, turn on nested virtualization |
| `oras pull` says that the image or the tag does not exist | Make sure that the name and the tag are correct ([step 5](#5-pull-the-vm-images)). A branch other than `main` has images only after someone ran the Images workflow on it |
| An image build fails | Read the end of `/phenix/images/<name>.log` for the URL or package that failed, and try again. The builds download from Ubuntu, GitHub, PyPI, npm, and vendor repositories |
| The VyOS build fails | It builds the rolling branch of VyOS, which is sometimes broken for a day. Pull the published `vyos.qc2` as an alternative ([step 5](#5-pull-the-vm-images)), or try later and keep a `vyos.qc2` that works |
| `workflow apply` says that a second experiment cannot use the bridge or VLANs | A different variant is running. Stop it first |
| `phenix-tunneler` lists nothing | The experiment is not running, or phenix is not the fork (the fork creates the forwards). Run `docker exec phenix phenix version` to see which phenix runs |
| A page does not answer on its local port | The service of that VM is still starting. Open the console of the VM and look at the service |
| SoH fails on a PLC | On the console of the PLC, `journalctl -u cm-openplc-provision` shows the upload and the compile |
| Nothing moves in FUXA | Run `curl -s http://localhost:18080/api/v1/health`. If it says `starting`, a part of the simulation did not join. On sim-ctl, read `/var/log/helics-root-broker.log`. On the device, run `journalctl -u ot-sim`. On each of the two, `nft list table inet cm_mgmt` shows whether the firewall of the simulation network drops packets |
| bas-fuxa shows no values | On a `bas-*` console, `journalctl -u ot-sim \| grep bacnet-server` must say "first values from the message bus". [topology/phenix-injects/otsim/README.md](topology/phenix-injects/otsim/README.md) has more |
| FUXA does not take a value or a button | In your own browser, you are not signed in. Sign in as `operator` ([step 9](#9-passwords)). On an operator station, the sign-in of the station did not work yet. `cat /run/cm-kiosk/status` on its console says why. The station keeps trying, and the SoH check `kiosk-operator-session` shows the same |
| A brew does not start | Read **Status** on the Batch view. `start refused` names the cause: the brewhouse PLC is not idle (press **Reset**), a vessel has an entry permit, no fermenter is empty, or there is no link to the PLC. If the view shows nothing, run this on the scada-fuxa console: `journalctl -u fuxa \| grep cmBatchEngine` |
| Malcolm shows no traffic | Run `cm-malcolm-health` on its console. If the status of the app does not say `"dfDefault": "set"` ([step 7](#7-wait-then-check-health)), set the option by hand: `docker exec minimega sh -c 'for p in $(ovs-vsctl --bare --columns=name find interface type=gre); do ovs-vsctl set interface "$p" options:df_default=false; done'` |
| SCORCH run 0 fails at `analyst-review` | Run it with `docker exec -it` |

## Known limits

Be ready for these limits. [DESIGN.md §19](docs/DESIGN.md#19-risks-and-open-questions)
has the full list.

- The full range did not run on VMs. The first boot of each image is the first
  real test of its provisioning scripts.
- Some parts ran for real outside a VM:
  - The batch engine, its view, and the operator sign-in, in a FUXA server.
  - The BACnet controllers, against BACnet clients.
  - Every PLC program, through the compiler.
  - The first-boot setup of Malcolm and its capture containers, on a stand-in
    for the mirror.
  - The Guacamole stack.
- On a real range, look at these things first:
  - FUXA can write to the brewhouse PLC over OPC UA.
  - Wazuh takes the `admin` password from `secrets.json`.
  - The drops of the firewalls reach Wazuh. The script that turns the logging
    of the routers on never ran on VyOS. `cat /tmp/cm-vyos-config.done` on a
    router shows an empty file when the script took every step.
- The bottling line waits for beer. The filler holds when BBT-202 runs dry
  and starts again when the crew refills it. The line empties a tank in about
  3.5 hours, and two brew days make two tanks a week. Expect the line to be
  held for much of the week.
- The time limits of the batch engine are estimates. If a healthy phase is
  held for "phase timed out", press **Restart**, and tell us which phase.
- The first-boot script of malcolm gives the secret of Arkime to a program of
  Malcolm on its command line. With no sensor, that secret is the Malcolm
  password. While the script runs, each user of that VM can read the secret
  in the list of processes. The script of a sensor does the same.
- The multi-site parts have two more limits:
  - No edge router filters the packets that are addressed to the router
    itself on its ISP links. The rulesets filter only what a router forwards.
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
- [The README of the `cherrymountain` app](https://github.com/GhostofGoes/sceptre-phenix-apps/blob/feat-cherrymountain-apps/src/python/phenix_apps/apps/cherrymountain/README.md):
  the phenix app of the range and its status.
- [README.md](README.md#regenerate-and-test): "Regenerate and test", for after a
  change to `topology/plant/plant.yaml`.
- [docs/multisite/PLANS.md](docs/multisite/PLANS.md): the plans for the
  multi-site `fleet` variant.
- [docs/multisite/REGIONS.md](docs/multisite/REGIONS.md): the utilities and
  the rules of its four places.

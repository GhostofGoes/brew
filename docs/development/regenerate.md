---
description: The commands to run after you change the plant model or a PLC program, in the order that works, and the checks that tell you nothing is stale.
tags:
  - role:developer
---

# Regenerate and test

`topology/plant/plant.yaml` holds every tag, device, alarm, and host. Tools turn it into
register maps, PLC variables, FUXA projects, HELICS lists, and app settings, and `sync.py`
puts the results where phenix reads them. [The fleet](../multisite/index.md) adds two sources:
`topology/plant/sites.yaml` for its four sites, and `topology/wan/wan.yaml` for the WAN between
them.

```mermaid
flowchart TB
  PLANT["topology/plant/plant.yaml<br/>topology/plant/sites.yaml"] --> GEN["plantgen"]
  WANY["topology/wan/wan.yaml"] --> WANGEN["wangen"]
  WANGEN --> GEN
  WANGEN --> CFG
  GEN --> REG["register maps, tags, alarms"]
  GEN --> HSET["HELICS and ot-sim settings"]
  GEN --> PLCV["PLC variables, Modbus configs"]
  GEN --> FT["FUXA tags"]
  PLCV --> ZIP["build_zip.sh<br/>PLC programs"]
  FT --> PROJ["build_project.py<br/>FUXA projects"]
  REG --> SYNC["sync.py"]
  HSET --> SYNC
  ZIP --> SYNC
  PROJ --> SYNC
  SYNC --> CFG["topology/phenix-configs/<br/>topology/phenix-injects/"]
  CFG --> PHX["phenix and its apps"] --> RANGE["the running range"]
```

**A check fails when a copy drifts from its source**, so you can't forget a step and merge it.

## Regenerate

Run these from the repository root after you change a source. **The order matters**, and yes,
`sync.py` runs twice.

```shell
(cd tools/wangen && python -m wangen)                        # rewrite the workflow, topology, and scenario of the wan variant
(cd topology/tools/plantgen && python -m plantgen)           # rewrite topology/plant/generated/*, and the topology and workflow of each site
python sync.py                                               # embed the generated blocks in the scenarios, write the scenario of each site, copy generated files into topology/phenix-injects/
python topology/fuxa/build_project.py --all                  # rebuild the FUXA projects (ci; full, lite, and each site for scada-fuxa and bas-fuxa)
python sync.py                                               # ... and copy it (run again after build_project.py)
plc/plc-cellar/build_zip.sh                                  # rebuild the ci OpenPLC program ZIP (needs Node 22+)
plc/common/build_zip.sh --all                                # rebuild the full and lite PLC ZIPs (needs Node 22+)
python -I apps/cherrymountain_apps/cherrymountain/tests/build_fixtures.py  # record the app tests' experiments again
```

Then commit the generated files by themselves, as `chore: regenerate ...`.

### What counts as a source

- `topology/plant/plant.yaml`, `topology/plant/sites.yaml`, and `topology/wan/wan.yaml`.
- **The hand-written files that the sites are made from**, which are easy to forget:
  `topology-core.yml`, `topology-soc.yml`, and `topology-remote-access.yml` in
  `topology/phenix-configs/` (the nodes), `topology/phenix.yml` (the VLAN IDs), the files in
  `topology/plant/soh/` (the health checks), and any file in `topology/phenix-injects/` that a
  site has its own copy of.

The `wan` variant comes first because the files of the sites follow it. plantgen compares the
sites' VLAN IDs with those of `topology/phenix-wan.yml`, and stops when they differ. Then
plantgen and `sync.py` write the addresses of each edge router and the WAN side of its
configuration. **The address of a site's uplink is in both `wan.yaml` and `sites.yaml`**, so
change it in both. If you miss one, plantgen stops and names the site.

### After a change to `sim/` or `viz/`

The `cm-sim` image installs those two packages from a pinned commit. So a change inside
`sim/cherrymountain_sim` or `viz/cherrymountain_viz` needs a second commit that moves `CM_REF`
and the two tree ids in `images/cm-sim.yml`. A test fails until you do.

`CM_REF` must be a commit that's on GitHub, so **such a pull request needs a merge commit, not
a squash**.

## Check

Run all the hooks, as CI does:

```shell
make container-lint
```

Or run a suite by itself while you work:

```shell
(cd topology/tools/plantgen && python -m plantgen --check && python -m pytest)
(cd tools/wangen && python -m wangen --check && python -m pytest)  # the wan variant is current, and the model of the WAN
(cd sim && python -m pytest)                                 # model validation and the offline federation
(cd apps && python -m pytest)                                # the cherrymountain app and its SCORCH component (needs phenix-apps, see apps/README.md)
(cd viz && python -m pytest)                                 # cm-viz: frames, server, and the sim-ctl source
python -m pytest tests/soc                                   # SOC detections, the vendor path's scripts, and the scripts scenario steps run
python -m pytest tests/bacnet                                # the ot-sim BACnet module (needs bacpypes3 and pyzmq)
python -m pytest tests/otsim                                 # ot-sim's I/O module (needs helics and ot-sim's Python package)
python -m pytest tests/brand                                 # the brand scripts of the desktops, Grafana, FUXA, and Guacamole
python -m pytest tools/arm64                                 # the arm64 image converter
python -m pytest tools/ci                                    # the CI scripts, and the rules of prek.toml
python -m pytest tools/docs                                  # the docs build's generators and checks
python -m pytest topology/fuxa                               # the batch engine under Node (22+) and what the builder writes for it
python sync.py --check                                       # injects and scenarios match plantgen output (ci, ferrofire, full, lite, and each site)
python tools/netcheck/run_netcheck.py                        # IP plan, conduit matrix, routes, rules (full, lite, and each site)
(cd tools/netcheck && python -m pytest)                      # netcheck, sync.py, and BBMD tests
python topology/fuxa/build_project.py --all --check          # FUXA projects are current
python plc/plc-cellar/assemble.py                            # PLC program matches alarms.json and the I/O map
plc/plc-cellar/build_zip.sh --check                          # the committed ZIP is a fresh build (needs Node 22+)
(cd tests/integration && python -m pytest)                   # ot-sim hand-render equals the phenix app; checks of the Docker test
```

The generators and netcheck also take one part at a time, which is quicker while you work:
`--variant full` or `--site fc` for plantgen and netcheck, and `--site fc` for
`build_project.py`. Run the whole list before you commit.

**A suite skips a test when a tool it needs is missing**: Node 22, g++, and strucpp for the
compiled PLC programs, and `jq`, `nft`, `suricata`, and `dnsmasq` for the injected scripts. So
a green run on your laptop may have skipped the test that matters. The dev container has the
tools, and in CI a skipped test fails.

## Tests that aren't hooks

None of these four is a hook. The first three need a Docker daemon.

**The cellar slice in Docker** (about 10 minutes the first time):

```shell
tests/integration/ci_slice_docker.sh
```

It starts ot-sim with the real cellar federate and a HELICS broker, OpenPLC running
`plc-cellar.zip`, and FUXA with the generated project. Then it checks that values flow from
ot-sim to the PLC to FUXA, that setpoints written through FUXA and Modbus land in the right
words and move the valves, and that the alarm bits read correctly.

**Every full PLC program in OpenPLC:**

```shell
python3 tests/integration/plc_zips.py
```

**A dry-run start of `ci`, `ferrofire`, `lite`, and `full`** on the phenix image, with no VM (a few minutes,
after a pull of about 5 GB of images). CI runs this one when the topology or an app changes:

```shell
tests/integration/dry_run.sh            # or: tests/integration/dry_run.sh ci
```

The sites of the fleet and the `wan` variant run only by name. They need the `vrouter` app of a
draft pull request, so give the script a phenix image that has it. **The published image
doesn't, and it ignores their router settings without an error.**
[The plan of the fleet](../multisite/PLANS.md#8-stages) says how the last run got an image:

```shell
CM_PHENIX_IMAGE=<image> tests/integration/dry_run.sh wan site-fr site-ep site-cs site-fc
```

**The ferrofire device in a federation** (about a minute and a half) needs no Docker. It needs a
ferrofire binary, for example from the `linux-gnu` archive of
[its nightly release](https://github.com/adamsrnmsu/ferrofire/releases/tag/nightly) (the
`linux-musl` one can't load HELICS).
The script makes a Python environment with HELICS in a new directory. Set `CM_WORK` to a
directory of your own to keep it for the next run:

```shell
FERROFIRE=<the binary> tests/integration/ferrofire_loopback.sh
```

Run it after a change to the variant, to `cm-federation`, or to the version of ferrofire. The
device takes the HELICS of the Python package, 3.6.1. To test it with the one of the image, set
`FERROFIRE_HELICS_LIB` to its `libhelics.so`.

The browser test of cm-viz is a hook (`cm-viz-browser-tests`), in a group of its own:
`prek run --all-files --group browser` in the dev container, which has Playwright and
Chromium.

[How it's tested](testing.md) says what each of these proves.

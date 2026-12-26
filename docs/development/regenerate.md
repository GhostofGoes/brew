---
description: The commands to run after you change the plant model or a PLC program, in the order that works, and the checks that tell you nothing is stale.
tags:
  - role:developer
---

# Regenerate and test

`topology/plant/plant.yaml` holds every tag, device, alarm, and host. Tools turn it into
register maps, PLC variables, FUXA projects, HELICS lists, and app settings, and `sync.py`
puts the results where phenix reads them.

```mermaid
flowchart LR
  PLANT["topology/plant/plant.yaml"] --> GEN["plantgen"]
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

Run these from the repository root after you change `plant.yaml`. **The order matters**, and
yes, `sync.py` runs twice.

```shell
(cd topology/tools/plantgen && python -m plantgen)           # rewrite topology/plant/generated/*
python sync.py                                               # embed the generated blocks in the scenarios, copy generated files into topology/phenix-injects/
python topology/fuxa/build_project.py --all                  # rebuild the FUXA projects (ci; full and lite for scada-fuxa and bas-fuxa)
python sync.py                                               # ... and copy it (run again after build_project.py)
plc/plc-cellar/build_zip.sh                                  # rebuild the ci OpenPLC program ZIP (needs Node 22+)
plc/common/build_zip.sh --all                                # rebuild the full and lite PLC ZIPs (needs Node 22+)
python -I apps/cherrymountain_apps/cherrymountain/tests/build_fixtures.py  # record the app tests' experiments again
```

Then commit the generated files by themselves, as `chore: regenerate ...`.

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
python sync.py --check                                       # injects and scenarios match plantgen output (ci, full, lite)
python tools/netcheck/run_netcheck.py                        # IP plan, conduit matrix, routes, rules (full, lite)
(cd tools/netcheck && python -m pytest)                      # netcheck, sync.py, and BBMD tests
python topology/fuxa/build_project.py --all --check          # FUXA projects are current
python plc/plc-cellar/assemble.py                            # PLC program matches alarms.json and the I/O map
plc/plc-cellar/build_zip.sh --check                          # the committed ZIP is a fresh build (needs Node 22+)
(cd tests/integration && python -m pytest)                   # ot-sim hand-render equals the phenix app; checks of the Docker test
```

**A suite skips a test when a tool it needs is missing**: Node 22, g++, and strucpp for the
compiled PLC programs, and `jq`, `nft`, `suricata`, and `dnsmasq` for the injected scripts. So
a green run on your laptop may have skipped the test that matters. The dev container has the
tools, and in CI a skipped test fails.

## Tests that aren't hooks

Two need a Docker daemon, and you run them by hand.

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

**A dry-run start of every variant** on the phenix image, with no VM (a few minutes, after a
pull of about 5 GB of images). CI runs this one when the topology or an app changes:

```shell
tests/integration/dry_run.sh            # or: tests/integration/dry_run.sh ci
```

The browser test of cm-viz is a hook (`cm-viz-browser-tests`), in a group of its own:
`prek run --all-files --group browser` in the dev container, which has Playwright and
Chromium.

[How it's tested](testing.md) says what each of these proves.

# CherryMountain Brewery

[![CI](https://github.com/GhostofGoes/brew/actions/workflows/ci.yml/badge.svg)](https://github.com/GhostofGoes/brew/actions/workflows/ci.yml)
[![Images](https://github.com/GhostofGoes/brew/actions/workflows/images.yml/badge.svg)](https://github.com/GhostofGoes/brew/actions/workflows/images.yml)
[![Docs](https://github.com/GhostofGoes/brew/actions/workflows/docs.yml/badge.svg)](https://ghostofgoes.github.io/brew/)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)

An open-source OT cyber range for [phenix](https://github.com/sandialabs/sceptre-phenix):
a notional Colorado microbrewery with its process, PLCs, SCADA, power and
building systems, a SOC, and a vendor's way in.

**[Read the documentation](https://ghostofgoes.github.io/brew/)**. It has
everything: how to run the range, a tour of it, the exercises, and the design.

![The Overview screen of scada-fuxa](docs/examples/fuxa-scada-overview.png)

It's a plant that behaves like a plant. The mash tun heats through its steam
jacket, a fermenter gives off CO₂ while it ferments, the battery discharges
through the evening's on-peak window, and when somebody stops the purge fans
during a CO₂ leak, the room fills. So an operator can learn it, a red team can
break it, and a blue team can watch both.

## Should you use it?

**It hasn't booted on a phenix host yet.** Everything is built and tested
offline, and CI publishes every VM image, but nobody has started a variant on
a real phenix host. I'd rather you know that now than after an afternoon.
[Known limits](https://ghostofgoes.github.io/brew/known-limits/) has what did
run, and what to look at first on a real range.

If that's fine with you (or it's exactly the kind of thing you like to find
out), read on. And please tell me what breaks.

## What's in it

- **A whole brewery:** brewhouse, cellar, bottling and kegging, and the
  utilities behind them (glycol, steam, compressed air, CO₂, water treatment,
  wastewater, and CIP).
- **Plant power:** a 480 V service with PV, a battery, and a standby generator,
  and a utility that talks to it over DNP3.
- **A building:** a BAS on BACnet, with the cellar's CO₂ detection and purge
  fans.
- **Five PLCs** running real IEC 61131-3 programs, and five industrial
  protocols: Modbus, OPC UA, S7, BACnet, and DNP3.
- **A segmented network:** two firewalls, a DMZ, a field network per PLC, and
  a conduit matrix that's tested.
- **A SOC:** Malcolm and Wazuh, with rules written for this plant.
- **A vendor's way in:** WireGuard, a jump host with MFA, and an engineering
  workstation.
- **Exercises:** six scripted runs, events you inject by hand, and two attack
  walkthroughs.

The `full` variant has 44 hosts, 588 tags, 106 alarms. All of it is open
source, and so is everything it's built on:

| Role | Component |
|---|---|
| SCADA and HMI | [FUXA](https://github.com/frangoteam/FUXA) |
| PLCs | [OpenPLC](https://github.com/Autonomy-Logic/openplc-runtime) |
| Field devices | [ot-sim](https://github.com/patsec/ot-sim) |
| Physics co-simulation | [HELICS](https://github.com/GMLC-TDC/HELICS) |
| Network monitoring and SIEM | [Malcolm](https://github.com/cisagov/Malcolm) and [Wazuh](https://github.com/wazuh/wazuh) |

## Three sizes

| Variant | VMs | vCPUs | Memory | What it is |
|---|---|---|---|---|
| `ci` | 5 | 7 | 8 GB | The cellar only: one PLC, its remote I/O, the simulation, and one FUXA |
| `lite` | 37 | 45 | 69 GB | The whole plant, without the SOC and the vendor's way in |
| `full` | 44 | 68 | 160 GB | Everything |

**Start with `ci`**, even if you're headed for `full`.

A fourth is in progress: a company of four breweries and a head office, joined
by a VPN over a mock internet. Its sites and its WAN are generated and checked
offline, and it doesn't start yet.
[The multi-site fleet](https://ghostofgoes.github.io/brew/multisite/) has what
you can run today.

## Run it

You need a Linux host with KVM, and phenix from the forks below.
[Get started](https://ghostofgoes.github.io/brew/get-started/) walks through
all of it: the host, phenix, the images, the first start, and what to check.
The short version, once phenix runs and the images are pulled:

```shell
git lfs install
git clone https://github.com/GhostofGoes/brew.git /phenix/brew
mkdir -p /phenix/topologies
ln -s ../brew/topology /phenix/topologies/cherrymountain-brewery

cd /phenix
T=cherrymountain-brewery
docker exec phenix phenix workflow apply -n -b cherrymountain-ci -c phenix-ci.yml $T   # a dry run
docker exec phenix phenix workflow apply    -b cherrymountain-ci -c phenix-ci.yml $T
```

**Use `workflow apply`, not `phenix experiment create`.** The configs find
their injected files through a name that only the workflow fills in.

## The documentation

| If you want to | Go to |
|---|---|
| Get it running | [Get started](https://ghostofgoes.github.io/brew/get-started/) |
| See what a running range looks like | [Tour](https://ghostofgoes.github.io/brew/tour/) |
| Run an exercise | [Exercises](https://ghostofgoes.github.io/brew/exercises/) |
| Learn how beer is made, or what Malcolm is | [Background](https://ghostofgoes.github.io/brew/background/) |
| Understand how the range is built, and why | [The range](https://ghostofgoes.github.io/brew/range/) |
| Look up a node, an address, a tag, or a rule | [Reference](https://ghostofgoes.github.io/brew/reference/) |
| Change it | [Development](https://ghostofgoes.github.io/brew/development/) |

No internet where the range lives? The site has an
[offline copy](https://ghostofgoes.github.io/brew/#offline-copy) to download.
The pages are Markdown in [`docs/`](docs/), and
[`CHANGELOG.md`](CHANGELOG.md) has what changed.

The documents that came before the site (the long README, the user guide, and
the design document) are in [`legacy/`](legacy/), untouched and not
maintained. A comment in the code that says "DESIGN.md §12.3" means
`legacy/DESIGN.md`, and the site's
[design-section map](https://ghostofgoes.github.io/brew/development/design-map/)
says which page that section became.

## This repository

Everything a phenix host needs is in `topology/`. The rest builds it, tests
it, or explains it.

| Directory | What it holds |
|---|---|
| `topology/` | The range as phenix reads it: the workflows, the topologies and scenarios, the files that go onto the VMs, the plant model (`plant/plant.yaml`), the models of the fleet's sites (`plant/sites.yaml`) and of its WAN (`wan/wan.yaml`), and the generators that write most other files from it |
| `images/` | The image configs of the VMs. The Images workflow builds each one and publishes the image |
| `sim/` | The simulation of the process, the power, and the building |
| `plc/` | The PLC programs |
| `apps/` | The `cherrymountain` phenix app and its SCORCH component |
| `viz/` | The white cell's 3D view |
| `luanti/` | The plant as a [Luanti](https://www.luanti.org/) world that the white cell and guests join from their own computers |
| `brand/` | The brewery's mark and colors, for every screen |
| `tools/`, `tests/` | The static check of the network, the test suites, the screenshot scripts, and the docs build. `prek.toml` has the hooks that run all of them |
| `spikes/` | The experiments that tested each risky part first |
| `docs/` | The pages of the documentation site |
| `legacy/` | The original documents |

### Companion repositories

The range runs on phenix and minimega, and it needs changes to both that
aren't upstream yet. Those changes are in forks:

| Repository | What the range takes from it |
|---|---|
| [sceptre-phenix](https://github.com/GhostofGoes/sceptre-phenix), branch `brew` | phenix itself, with the changes that the range needs |
| [sceptre-phenix-apps](https://github.com/GhostofGoes/sceptre-phenix-apps), branch `brew` | The phenix apps that the range runs on. They're in the image of the phenix fork |
| [minimega](https://github.com/GhostofGoes/minimega), branch `brew` | minimega, which runs the VMs, and its agent `miniccc` |
| [sceptre-phenix-images](https://github.com/GhostofGoes/sceptre-phenix-images) | The recipes of the two images that aren't `cm-*` images: VyOS and Kali Purple |

[What the range adds](https://ghostofgoes.github.io/brew/development/software/#the-forks-the-range-runs-on)
says what each branch `brew` adds, and
[Install phenix](https://ghostofgoes.github.io/brew/get-started/install/)
starts the pinned images of the forks.

## Contributing

[CONTRIBUTING](.github/CONTRIBUTING.md) describes how to propose a change and
what a change must pass. [AGENTS.md](AGENTS.md) has the instructions for AI
coding agents.

## License

This repository is licensed under the
[GNU Affero General Public License v3.0](LICENSE). Some repository files (the
hook, lint, and editor configuration, and the templates under `.github/`)
began as copies of files of
[sceptre-phenix-topologies](https://github.com/sandialabs/sceptre-phenix-topologies),
which is licensed under the GNU General Public License v3.0. The software that
the range installs on its VMs keeps its own licenses, and
[Licensing](https://ghostofgoes.github.io/brew/range/licensing/) lists them.

CherryMountain Brewery isn't a real brewery. Its vendor and its utility are
fictional too.

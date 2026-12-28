---
description: The software written for the range, the three forks it runs on and what their brew branches add, and the changes it works around until they're upstream.
tags:
  - role:developer
  - component:phenix
  - component:ot-sim
  - component:bacnet-stack
---

# What the range adds

Most of the range is other people's software, configured. This page is the part that was
written for it, and the part that's waiting on somebody else's repository.

## Written for the range

| What | Where | What it does |
|---|---|---|
| **The `cherrymountain` app** | `apps/` | The range's own phenix app. It validates the plant model against the topology, generates the secrets, renders the per-experiment files for every role, provisions FUXA and the PLCs, and reports status ([reference](../reference/app.md)). For a site of [the fleet](../multisite/index.md), its `site` key names the site. The app then reads that site's files, uses its host names, and starts its HELICS broker, because a site's scenario has no `helics` app |
| **`plantevent`** | `apps/` | The SCORCH component, which drives the event API: start a batch, open the utility breaker, release CO₂, jam the line ([Events](../exercises/events.md)) |
| **plantgen** | `topology/tools/plantgen/` | The generator. From `plant.yaml` and the topology it writes the register maps, the OpenPLC and FUXA configs, the HELICS lists, the app blocks, the BACnet and DNP3 maps, and the SoH probes. From `sites.yaml` it writes the same for each site of the fleet, plus the site's topology and workflow |
| **`cherrymountain_sim`** | `sim/` | The plant's physics: seven federates and the event API ([Simulation](../range/simulation.md)) |
| **cm-viz** | `viz/` | The white cell's 3D view ([The 3D view](../range/cm-viz.md)) |
| **The Luanti world** | `luanti/` | The white cell's view as a game, with a console that posts events ([The Luanti world](../range/luanti.md)) |
| **The batch engine** | `topology/fuxa/batch_engine.js` | A FUXA server script that sequences the brewhouse's ISA-88 phases from the recipe |
| **`cm-federation`** | `topology/phenix-injects/sim/` | Forms the HELICS federation again when a member was lost: a coordinator on `sim-ctl`, and a member process in front of each federate and I/O module ([Operations](../range/operations.md#the-federation-forms-again-by-itself)). Standard library only. HELICS pull request 2912 would make most of it unnecessary |
| **The ot-sim BACnet module** | `topology/phenix-injects/otsim/` | A BACnet/IP server for the building controllers, on BACpypes3. It speaks ot-sim's message bus directly, with no fork of ot-sim |
| **The BBMD service** | `topology/phenix-injects/bbmd/` | A small BACnet broadcast management device, on `ot-svc` and `bas-bbmd` |
| **`sync.py` and netcheck** | `sync.py`, `tools/netcheck/` | Put generated files in place, and check the network plan statically. For a site of the fleet, `sync.py` writes the whole scenario and the site's copies of the injected files, and netcheck derives the site's firewall rules from the same conduit matrix and checks them |
| **wangen** | `tools/wangen/` | The generator of the fleet's WAN. From `topology/wan/wan.yaml` it writes the `wan` variant: the workflow, the topology, and the scenario with each router's BGP and VPN configuration |

### How the app validates its metadata

The app follows the pattern of sceptre-phenix-apps: one strict Pydantic model per metadata
shape, and annotated types that carry their own validators.

One choice is worth copying: **an error names where, not what.** A failure names the app, the
host, and the field. It never echoes the value, because metadata can hold keys and passwords.

An unknown key gets a warning with a did-you-mean suggestion, not a failure.

## The forks the range runs on

Each of the three has a branch `brew`, with what the range needs and upstream doesn't have yet:

| Fork | Based on | What `brew` adds |
|---|---|---|
| [sceptre-phenix](https://github.com/GhostofGoes/sceptre-phenix) | The fork's branch `ci-e2e-minimega`, which is upstream `main` with fixes. One of them: a canceled SCORCH run still does its `stop` and `cleanup` | Port forwards that stay open over a restart of a VM or of `phenix ui`, with their status and host port. SHA-256 and Diffie-Hellman group 19 for IPsec between VyOS routers, and an NTP server for each router. Image builds that keep the system of the build host out of the boot menu. An image and a Compose file that take the apps and the minimega of the other two branches |
| [sceptre-phenix-apps](https://github.com/GhostofGoes/sceptre-phenix-apps) | The fork's branch `ci-e2e-minimega`, which is upstream `main` with fixes | `qos`, `pcap`, and `tcpdump` undo exactly what they did, in `stop` and in `cleanup`. The `mirror` app sets `df_default=false` on its ports, and the capture flow in the capture VM |
| [minimega](https://github.com/GhostofGoes/minimega) | Upstream `master` | Checks of what a guest sends to the command and control (`cc`) server and its tunnels, because a guest can be hostile. Fixes for cases in which the agent (`miniccc`) hung or didn't connect again. A cc filter that belongs to the connection that set it, so two programs don't send commands to each other's VMs. An address to listen on for `cc tunnel`. Fixes for taps, bridges, captures, and file transfers |

- **How they move.** Nothing moves a branch by itself. A person rebases it on its base, and
  drops what the base has taken. `.github/BREW_BRANCH.md` in the phenix and the minimega fork
  has the steps. **A rebase takes the old commits off the branch**, so the range names images
  by digest and the apps by commit, and never the branch.
- **Where the pins are.** The phenix image is in `apps/Dockerfile`, and it contains phenix, the
  apps, and minimega's Python library. The minimega image is in
  [Install phenix](../get-started/install.md#get-and-start-phenix) and
  `tests/integration/dry_run.sh`. The commit of the apps is in `prek.toml` and
  `tests/integration/ci_slice_docker.sh`. The dry run fails when the phenix image has another
  one.
- **What has run.** The dry run starts `ci`, `lite`, and `full` on the phenix and the minimega of
  the forks, without a VM. The forks have their own unit tests. Their tests with VMs passed on the
  pinned commits of phenix and minimega (2026-12-25), but they use other experiments: they have
  no IPsec tunnel between VyOS routers, and they didn't cancel a SCORCH run. **No phenix host
  has run this range on them.** The port forwards, the IPsec suite, the mirror, a canceled run,
  and `miniccc` haven't been seen with a VM of the range.

## Waiting on upstream

The range works around these until they land:

| What's needed | Where | What the range does until then |
|---|---|---|
| The `vrouter` app: filtering of traffic to the router itself, a `log` field on rules, a match on the IPsec policy, and fractional netem loss. All four are open in the range's phenix too | sceptre-phenix | `cm-vyos-config.sh` turns on `default-log`, sends the firewalls' logs to Wazuh, and requires IPsec on the utility's DNP3 rule, after boot. The loss stays at whole percents |
| The `vrouter` app: a `bgp` block, and a `config` list of VyOS commands. Both are in a draft pull request of the fork ([27](https://github.com/GhostofGoes/sceptre-phenix/pull/27)), and the range's phenix doesn't have them yet | sceptre-phenix | Nothing. `ci`, `lite`, and `full` don't need them. The sites of the fleet and the `wan` variant do, so they need a phenix image that has them ([Run the parts of the fleet](../multisite/run.md)) |
| BACnet support in the `ot-sim` app | sceptre-phenix-apps | The `cherrymountain` app adds the I/O module, the BACnet module, and the annotation for the building controllers. **A test fails the day the upstream app starts to render them**, so the workaround can't linger unnoticed |
| A choice of the points of a gateway in the `ot-sim` app. It gives a front-end processor every register of its upstream devices | sceptre-phenix-apps | plantgen writes the choice (`dnp3/<fep>.json`), and the `cherrymountain` app applies it to the config. That's what keeps the breaker trips out of the DNP3 map of `rtu-der` ([Power](../range/power.md#the-utility-der-link)) |
| A number for a point in the `ot-sim` app. It counts the registers in the order of the scenario's keys, which phenix sorts, so a new point moves the ones behind it in the alphabet | sceptre-phenix-apps | The `cherrymountain` app puts plantgen's numbers into the config |
| Telnet support in the `ot-sim` app | sceptre-phenix-apps | The `cherrymountain` app injects the config |
| A BACnet module in ot-sim itself | ot-sim | The range ships its own. A version for upstream is on the `feat-bacnet-module` branch of the ot-sim fork |
| A reconnect fix for the QEMU-socket serial app (PR 130) | sceptre-phenix | The range stays on the current serial app |

[The roadmap](roadmap.md#upstream) has the list of upstream changes still to make.

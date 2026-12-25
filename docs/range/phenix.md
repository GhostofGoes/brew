---
description: How the range sits on phenix - the topology directory, the three variants, the apps, the boot order, the port forwards, SoH checks, and SCORCH runs.
tags:
  - role:range-builder
  - role:developer
  - component:phenix
  - component:minimega
  - component:helics
  - component:ot-sim
---

# phenix integration

The range is a phenix topology directory plus the software that its images install. This page
is how the pieces map onto phenix: which app does what, what order things boot in, how you reach
a service inside a VM, and how the health checks and the scripted runs are put together.

You already know phenix. So this page skips what a workflow or a scenario is, and goes straight
to what this range does with them.

## The topology directory

`topology/` in the repository uses the `phenix workflow apply` layout. On a phenix host it's
`/phenix/topologies/cherrymountain-brewery`, a link to `topology/` of a clone under `/phenix`.

**Everything that a running range reads is in `topology/`.** phenix reads the workflows,
`phenix-configs/`, and `phenix-injects/`. The `cherrymountain` app reads the plant model,
plantgen, the FUXA builder, and the recipe from there when an experiment starts. The rest of the
repository is the software that the images install, the tools, the tests, and these docs.
[Repository layout](../development/layout.md) has the whole tree.

```text
topology/
├── phenix.yml  phenix-lite.yml  phenix-ci.yml   # one workflow per variant
├── phenix-configs/                              # topologies and scenarios
├── phenix-injects/                              # -> /phenix/injects/${BRANCH_NAME}
├── plant/plant.yaml                             # the tag database
├── plant/generated/{ci,full,lite}/              # plantgen output (committed)
├── tools/plantgen/                              # the generator; the app imports it
├── fuxa/                                        # the FUXA project builder
└── recipes/fire-of-the-phenix.json              # BeerJSON
```

Things that constrain how you apply it:

- Run the apply as the user that runs `phenix ui`, and from outside the directory, because
  phenix reads `config.*` and `users.*` from the current directory.
- **`phenix workflow apply` asks the running `phenix ui` to start the experiment, so its
  forwards are opened.** `phenix experiment start` does the start in its own process and opens
  none.

## Variants

The workflow branch defaults to the directory name, and each branch maps to one experiment.

| Variant | Apply with | Experiment | Bridge |
|---|---|---|---|
| `full` | (defaults) | `cherrymountain-brewery` | `cherrymtn` |
| `lite` | `-b cherrymountain-lite -c phenix-lite.yml` | `cherrymountain-lite` | `cherrymtn-lite` |
| `ci` | `-b cherrymountain-ci -c phenix-ci.yml` | `cherrymountain-ci` | `cherrymtn-ci` |

Each variant has its own bridge, because phenix refuses a second stored experiment on the same
non-default bridge. **Only one variant can run at a time:** they pin the same VLAN ids, and
minimega refuses the second. (A non-default bridge is also what enables the Netflow tab.)

The topologies are modules. `topology-core.yml` has 37 nodes. `topology-soc.yml` adds `malcolm`,
`wazuh`, `soc-analyst`, and `soc-purple`. `topology-remote-access.yml` adds `vendor-ws`,
`dmz-vpn`, and `dmz-jump`. `full` includes all three (44 VMs), and `lite` only the core.
`ci` has its own flat topology.

Configs reference injects as `/phenix/injects/${BRANCH_NAME}/<path>`, which is why
**`phenix experiment create` doesn't work here**: only the workflow fills that name in.

plantgen writes the app blocks whose host lists differ between variants (`ot-sim`,
`cherrymountain`, `helics`, `ntp`, `wireguard`, and part of `soh`), and `sync.py` embeds them in
the scenarios between `sync:begin` and `sync:end` markers
([Regenerate and test](../development/regenerate.md)).

## Apps

| App | What it does here |
|---|---|
| `startup` | Hostnames, interfaces, routes, DNS |
| `ntp` | App mode, with **no `ntp-server` label** (the label switches the app to a legacy mode that ignores per-host settings). Servers: `ot-svc` for the OT zones and the DMZ, `sim-ctl` for the MGMT-only field devices, `inet-traffic` for the internet side |
| `vrouter` | VyOS on `fw-edge`, `fw-ot`, `isp-rtr`, and `util-rtr`: the ACL rulesets of the [conduit matrix](network.md#the-conduit-matrix), SNAT and DNAT, the IPsec tunnel, and netem on the WAN legs |
| `ot-sim` | Every field device, the FEP, and the DNP3 master, with a custom `infrastructures: brewery:` map from `plant.yaml` |
| `helics` | The root broker on `sim-ctl` |
| `mirror` | The GRE mirror of the monitored VLANs to `malcolm` |
| `wireguard` | Renders `wg0.conf` on `vendor-ws` and `dmz-vpn` |
| `protonuke` | Stand-in internet traffic: `inet-traffic` serves, `corp-ws` and `vendor-ws` are clients |
| `soh` | [State of health](#state-of-health) |
| `scorch` | [SCORCH pipelines](#scorch-pipelines) |
| `cherrymountain` | **The range's own app.** It generates the secrets, renders the per-experiment files, provisions FUXA and the PLCs, adds the BACnet and telnet modules to the ot-sim configs, sets the mirror option, and reports status. [The cherrymountain app](../reference/app.md) has its metadata |

**The order of the apps in the scenario matters.** `helics` counts federates only from
annotations, so the order is `ot-sim`, then `cherrymountain` (which annotates the simulation
nodes), then `helics`. And `mirror` comes before `cherrymountain`, which reads the port names
the mirror app recorded.

Not used: `tap` and `mgmt_tap` (host access uses the autotunnel instead), `sceptre` (the ot-sim
BACnet module made the bennu fallback unnecessary), and the adversary-emulation apps and
components (`caldera`, `art`, `ettercap`, `disruption`), which are out of scope for now.

## Boot order

Device order in the topology is boot order, and `delay: c2` enforces readiness:

1. Firewalls and routers. `isp-rtr` goes first, because the `vrouter` app reuses the NTP
   address of the first router for every router.
2. `sim-ctl`
3. The simulation nodes
4. Field devices (delay on `sim-ctl`)
5. PLCs (delay on their remote I/O)
6. FUXA (delay on the PLCs)
7. HMIs

**`delay.c2` has no timeout.** A VM that never registers its agent keeps every VM behind it
from starting, and SoH never begins.

## Reaching a service in a VM

The `phenix/startup-autotunnel` annotation forwards guest services through minimega's cc
tunnel. Each entry is `sport:dport`.

| Node | Entries | Purpose |
|---|---|---|
| `scada-fuxa` | `11881:1881` | FUXA |
| `bas-fuxa` | `11882:1881` | FUXA |
| `historian` | `13000:3000` | Grafana |
| `sim-ctl` | `13001:3000`, `18080:8081`, `18090:8090`, `19200:9200` | Grafana, the event API, cm-viz, OpenSearch |
| `malcolm` | `18443:443` | Malcolm |
| `wazuh` | `18444:443` | Wazuh |

**The first number is the port `phenix-tunneler` listens on, on the user's own machine. It
isn't a listening port on the phenix host.** There, minimega listens on a random port in 50000
to 64999, which the forwards API hides.

- **Tools on the phenix host** must look the host port up each run with `cc tunnel list <vm>`,
  because each new tunnel gets another one. The `plantevent` component and the
  `cherrymountain` app do, and open a tunnel when none exists.
- **Nothing opens a tunnel again.** The `startup` app asks for each tunnel once, after the last
  delayed VM started. A tunnel is gone after a VM restart, and `phenix ui` forgets every
  forward when it restarts. Add one back with `phenix vm forward add`
  ([Connect](../get-started/connect.md#more-about-the-tunneler-and-the-phenix-page)).

White-cell access to the VyOS routers uses VNC and cc. The routers have no management NIC.

## State of health

The `soh` app waits 10 minutes (`startupDelay`), then runs the checks. Reachability by ping is
off, because segmentation blocks pings by design.

**Generated checks.** The `cherrymountain` app emits a profile for each host:

- A Modbus read from each PLC to its remote I/O.
- OpenPLC's `/api/status` says `STATUS:RUNNING`, so a program that stopped after provisioning
  fails the check.
- FUXA's project contains every expected device, and `operator` can sign in.
- The HELICS federate count on `sim-ctl`: 16 in `full` and `lite`.
- Each federate keeps its process for 45 seconds, so one that restarts again and again fails.
- `simulation-running`: the event API says `ok` within four minutes.
- The historian's InfluxDB is provisioned, with fresh points in each bucket.
- An HMI kiosk is signed in as `operator`.

**Reachability, both ways.** There's a probe for every conduit that answers (every TCP conduit,
the BACnet reads, NTP, DNS), and **a script for every blocked path that expects `DROPPED`**.
That second set is why a fresh range shows firewall alerts in Wazuh about ten minutes after it
starts.

Things the source says about timing, which explain most SoH surprises:

- The delay begins after every delayed VM has started and after the post-start of `ot-sim`,
  `cherrymountain`, and `helics`. The first results come well after ten minutes.
- A UDP probe is one datagram with a 500 ms reply window, and `wait` does nothing for UDP. So
  the BACnet, NTP, and DNS probes can fail once without a fault.
- A SCORCH `soh` component must list `network-config` among its checks, or phenix skips every
  reachability probe.

Flows with no reply to probe (syslog, IKE and ESP, the I-Am of a BACnet device) are checked
only statically, by `netcheck`. And one check that would be worth having isn't built: a live
BACnet tag value read through scada-fuxa, which is the only thing that would exercise BBMD
discovery end to end.

## Packet capture

| Need | Mechanism | Output |
|---|---|---|
| A capture during an exercise | Click a tap in the UI, or `phenix vm capture start` | A `.pcap` in the Files tab |
| Repeatable captures for a run | The SCORCH `pcap` component | The run folder |
| A view from inside a guest | The SCORCH `tcpdump` component | The run folder |
| Continuous monitoring | The `mirror` app to Malcolm ([Monitoring](monitoring.md)) | Zeek, Suricata, and Arkime |
| Analysis of a saved pcap | Copy it into Malcolm's `pcap/upload` | The same |
| A flow overview | The Netflow tab | The UI |
| Evidence of a blocked flow | VyOS firewall logs to Wazuh | Wazuh |

## SCORCH pipelines

The five runs of `scenario-full.yml`. [Scripted runs](../exercises/scripted-runs.md) is how to
use them, and each has an exercise page.

| # | Run | Configure | Start | Stop and cleanup |
|---|---|---|---|---|
| 0 | `vendor-maintenance` | `soh`, and Malcolm and Wazuh healthy | On `vendor-ws`: restart WireGuard, then a scripted Guacamole session. On `ews`: upload the program of `plc-cellar` again. Pause 8 min. Check `STATUS:RUNNING`. `cm-wazuh-expect` and `cm-malcolm-expect`. `break` | Collect the session log and the Wazuh alerts |
| 1 | `baseline-brew-day` | `soh`, and Malcolm and Wazuh healthy | `pcap` (`scada-fuxa`, `plc-brewhouse`, `rio-brewhouse`), `plantevent start-batch`, pause 30 min, `soh` | Stop `pcap`, export the FUXA alarm history and an InfluxDB backup |
| 2 | `utility-outage` | `soh` | `pcap` (`rtu-der`, `plc-power`, `gen-ats`), `plantevent utility-breaker open`, pause 10 min, read the generator and ATS bits, `utility-breaker close`, pause 10 min | Close the breaker, stop `pcap` |
| 3 | `cellar-co2-leak` | `soh` | `pcap` (`bas-fuxa`, `bas-vent`), `plantevent co2-release fv=FV-102 rate=high`, pause 8 min, BACnet reads of the fan status and tier 1 | Stop `pcap` |
| 4 | `packaging-shift` | `soh`, and the filler in Execute | `pcap` (`plc-packaging`, `rio-packaging`), `qos` (50 ms and 1% loss), `plantevent` jams, pause 45 min | Remove `qos`, stop `pcap` |

**After a failure, phenix goes on with `stop` and `cleanup`. After a cancel, it runs nothing
more.** So whatever a run changes is undone in both stages, and an operator runs `--cleanup` by
hand after a cancel. The `qos` and `pcap` components of phenix-apps do nothing in `cleanup`,
which is why the range adds its own `undo` component.

Details that explain how a run behaves:

- The `plantevent` component reaches the event API through the forward of `sim-ctl:8081`. It
  resolves the random host port at the start of each stage, and posts only when the API says
  `ok` (it waits up to a minute).
- The `break` step of run 0 waits until somebody clicks **Exit** in its terminal on the run's
  page, because `phenix ui` does the run and not the command that started it.
- The `vendor-session` step doesn't prove the login on the EWS (xrdp draws its error screen
  too). Wazuh rule 100402 in the `expect-wazuh` step does.
- The `plc-status` step also reads the log of the upload for the start of the new program,
  because the runtime keeps the old one running when it rejects an upload.
- `expect-malcolm` looks back 30 minutes, so also at the run's own health check, whose probes
  raise none of the names it looks for.

Validate the configs offline with `phenix-scorch-validate`. **None of the runs has run on a
range.**

## Forks

The range runs on forks of phenix, its apps, and its image recipes, each on a branch that
carries fixes not yet upstream. `prek.toml` pins the commits.
[Companion repositories](../development/contributing.md#companion-repositories) says which
branch, and why.

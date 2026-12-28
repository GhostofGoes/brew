---
description: How the range sits on phenix - the topology directory, the variants, the apps, the boot order, the port forwards, SoH checks, and SCORCH runs.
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
├── phenix-ferrofire.yml                        # ci, with another field-device program
├── phenix-site-<code>.yml  phenix-wan.yml       # the fleet: each site, and the WAN (generated)
├── phenix-configs/                              # topologies and scenarios
├── phenix-injects/                              # -> /phenix/injects/${BRANCH_NAME}
├── phenix-injects/fleet/<code>/                 # a site's own copies of some injected files
├── plant/plant.yaml                             # the tag database
├── plant/sites.yaml                             # the fleet's four sites, as differences from plant.yaml
├── plant/generated/{ci,ferrofire,full,lite}/    # plantgen output (committed)
├── plant/generated/fleet/<code>/                # the same for each site
├── wan/wan.yaml                                 # the fleet's mock internet and VPN
├── tools/plantgen/                              # the generator; the app imports it
├── fuxa/                                        # the FUXA project builder and its projects
└── recipes/fire-of-the-phenix.json              # BeerJSON
```

Things that constrain how you apply it:

- Run the apply as the user that runs `phenix ui`, and from outside the directory, because
  phenix reads `config.*` and `users.*` from the current directory.
- **`phenix workflow apply` asks the running `phenix ui` to start the experiment**, so the
  app's five-minute status refresh runs. `phenix experiment start` does the start in its own
  process: the forwards still open ([below](#reaching-a-service-in-a-vm)), but the refresh
  doesn't run.

## Variants

The workflow branch defaults to the directory name, and each branch maps to one experiment.

| Variant | Apply with | Experiment | Bridge |
|---|---|---|---|
| `full` | (defaults) | `cherrymountain-brewery` | `cherrymtn` |
| `lite` | `-b cherrymountain-lite -c phenix-lite.yml` | `cherrymountain-lite` | `cherrymtn-lite` |
| `ci` | `-b cherrymountain-ci -c phenix-ci.yml` | `cherrymountain-ci` | `cherrymtn-ci` |
| `ferrofire` | `-b cherrymountain-ferrofire -c phenix-ferrofire.yml` | `cherrymountain-ferrofire` | `cherrymtn-ff` |
| One site of the fleet | `-b cherrymountain-site-<code> -c phenix-site-<code>.yml` | `cherrymountain-site-<code>` | `cherrymtn-<code>` |
| `wan` | `-b cherrymountain-wan -c phenix-wan.yml` | `cherrymountain-wan` | `cherrymtn-wan` |

Each variant has its own bridge, because phenix refuses a second stored experiment on the same
non-default bridge. (A non-default bridge is also what enables the Netflow tab.)

**Only one of these experiments can run at a time.** `ci`, `ferrofire`, `lite`, and `full` pin the
same VLAN ids. The sites and `wan` reserve the fleet's ids, from 100 to 599, and the ids of those
four are in that range. minimega refuses a range that overlaps with the one of a running experiment.

The topologies are modules. `topology-core.yml` has 37 nodes. `topology-soc.yml` adds `malcolm`,
`wazuh`, `soc-analyst`, and `soc-purple`. `topology-remote-access.yml` adds `vendor-ws`,
`dmz-vpn`, and `dmz-jump`. `full` includes all three (44 VMs), and `lite` only the core.
`ci` has its own flat topology, and [`ferrofire`](ferrofire.md) has a copy of it with another
`rio-cellar`. A test keeps the rest of the two the same.

Configs reference injects as `/phenix/injects/${BRANCH_NAME}/<path>`, which is why
**`phenix experiment create` doesn't work here**: only the workflow fills that name in.

plantgen writes the app blocks whose host lists differ between variants (`ot-sim`,
`cherrymountain`, `helics`, `ntp`, `wireguard`, and part of `soh`), and `sync.py` embeds them in
the scenarios between `sync:begin` and `sync:end` markers
([Regenerate and test](../development/regenerate.md)).

### The fleet

The last two rows of the table are the parts of [the multi-site fleet](../multisite/index.md).
**None of them has started on VMs yet**, and they need a change to the `vrouter` app that's still a
draft pull request ([Run the parts of the fleet](../multisite/run.md)). Their files are
generated whole, with no modules and no `sync:begin` markers:

- **A site** (`fr`, `ep`, `cs`, or `fc`). plantgen writes its workflow and its topology from
  `topology/plant/sites.yaml`. `sync.py` writes its scenario, with the firewall rules that
  `netcheck` derives from the [conduit matrix](network.md#the-conduit-matrix) and the
  hand-written health checks of `full` for the hosts that the site has. `fr` also gets the
  `mirror` app of `full`. No site has the `wireguard` app.
- **`wan`:** the mock internet, and the edge routers with the VPN between them. `tools/wangen`
  writes it from `topology/wan/wan.yaml`.

The `fleet` workflow, which puts the four sites and the WAN in one experiment, isn't written
([Roadmap](../development/roadmap.md#a-fleet-of-four-breweries-and-a-head-office)).

## Apps

| App | What it does here |
|---|---|
| `startup` | Hostnames, interfaces, routes, DNS |
| `ntp` | App mode, with **no `ntp-server` label** (the label switches the app to a legacy mode that ignores per-host settings). Servers: `ot-svc` for the OT zones and the DMZ, `sim-ctl` for the MGMT-only field devices, `inet-traffic` for the internet side |
| `vrouter` | VyOS on `fw-edge`, `fw-ot`, `isp-rtr`, and `util-rtr`: the ACL rulesets of the [conduit matrix](network.md#the-conduit-matrix), SNAT and DNAT, the IPsec tunnel, and netem on the WAN legs |
| `ot-sim` | Every field device, the FEP, and the DNP3 master, with a custom `infrastructures: brewery:` map from `plant.yaml` |
| `helics` | The root broker on `sim-ctl`. A site of the fleet doesn't have this app: the `cherrymountain` app starts the site's own broker |
| `mirror` | The GRE mirror of the monitored VLANs to `malcolm` |
| `wireguard` | Renders `wg0.conf` on `vendor-ws` and `dmz-vpn` |
| `protonuke` | Stand-in internet traffic: `inet-traffic` serves, `corp-ws` and `vendor-ws` are clients |
| `soh` | [State of health](#state-of-health) |
| `scorch` | [SCORCH pipelines](#scorch-pipelines) |
| `cherrymountain` | **The range's own app.** It generates the secrets, renders the per-experiment files, provisions FUXA and the PLCs, adds the BACnet and telnet modules and plantgen's register numbers to the ot-sim configs, and reports status. [The cherrymountain app](../reference/app.md) has its metadata |

**The order of the apps in the scenario matters.** `helics` counts federates only from
annotations, so the order is `ot-sim`, then `cherrymountain` (which annotates the simulation
nodes), then `helics`.

Not used: `tap` and `mgmt_tap` (host access uses the autotunnel instead), `sceptre` (the ot-sim
BACnet module made the bennu fallback unnecessary), and the adversary-emulation apps and
components (`caldera`, `art`, `ettercap`, `disruption`), which are out of scope for now.

## Boot order

Device order in the topology is boot order, and `delay: c2` enforces readiness:

1. Firewalls and routers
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
to 64999, which the forwards API reports as `clusterPort`.

- **Tools on the phenix host** find the host and the port with
  `phenix vm forward list <experiment> <vm>`, in the column `LISTENS ON` (`clusterHost` and
  `clusterPort` with `-o json`). It needs a running `phenix ui`. minimega's
  `cc tunnel list <vm>` shows every tunnel, and works without it. The `plantevent` component
  and the `cherrymountain` app read that list, and open a tunnel when none exists. The port is
  random, so a tool looks it up for each start of the experiment.
- **`phenix ui` keeps the forwards open.** It looks at the forwards of every running experiment
  each 10 seconds and after each VM action, also when `phenix experiment start` started the
  experiment. It opens a tunnel when the VM runs and its agent is active. After a VM restart, a
  redeploy, or a guest reboot it opens the tunnel again on the same host port.
- **A forward is `active`, `waiting`, or `retrying`.** `waiting` is for the VM or its agent.
  `retrying` means that phenix couldn't open it, or that a running VM had no active agent for
  5 minutes. phenix tries again after 5 seconds, then after longer and longer delays of
  2 minutes at most.
- **A forward added by hand** (`phenix vm forward add`, or **Port forward** on the phenix page)
  is kept open too, but `phenix ui` forgets it when it restarts
  ([Connect](../get-started/connect.md#more-about-the-tunneler-and-the-phenix-page)).

This is the behavior of the range's phenix
([the forks](../development/software.md#the-forks-the-range-runs-on)). Upstream phenix
(v2026.12.21) opens each tunnel once, after a start through `phenix ui`, and doesn't open a
lost one again. The fork's own tests with VMs close a tunnel and see it open again. **It
hasn't run with a VM of the range.**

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
- `helics-federation-whole` on `sim-ctl`: within four minutes, every member that `helics.json`
  names has started its federate for this federation, and nothing is wrong with it. It says how
  often the federation has formed again
  ([Operations](operations.md#the-federation-forms-again-by-itself)). Neither this check nor
  the count asks for a federate that [you left out](operations.md#leave-a-part-out).
- The historian's InfluxDB is provisioned, with fresh points in each bucket.
- An HMI kiosk is signed in as `operator`.

**Checks in the scenario itself:**

- The `soh` block names the processes that a host of each role runs. `chronyd` is among them on
  the three time servers (`ot-svc`, `sim-ctl`, and `inet-traffic`).
- The `mirror` app's entry for `malcolm` checks that Malcolm's containers run and that its
  capture is live ([Monitoring](monitoring.md#is-the-capture-live)).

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

The six runs of `scenario-full.yml`. [Scripted runs](../exercises/scripted-runs.md) is how to
use them, and each has an exercise page.

| # | Run | Configure | Start | Stop and cleanup |
|---|---|---|---|---|
| 0 | `vendor-maintenance` | `soh`, and Malcolm and Wazuh healthy | On `vendor-ws`: restart WireGuard, then a scripted Guacamole session. On `ews`: upload the program of `plc-cellar` again. Pause 8 min. Check `STATUS:RUNNING`. `cm-wazuh-expect` and `cm-malcolm-expect`. `break` | Collect the session log and the Wazuh alerts |
| 1 | `baseline-brew-day` | `soh`, and Malcolm and Wazuh healthy | `pcap` (`scada-fuxa`, `plc-brewhouse`, `rio-brewhouse`), `plantevent start-batch`, pause 30 min, `soh` | `plantevent withdraw-batch`, stop `pcap`, export the FUXA alarm history and an InfluxDB backup |
| 2 | `utility-outage` | `soh` | `pcap` (`rtu-der`, `plc-power`, `gen-ats`), `plantevent utility-breaker open`, pause 10 min, read the generator and ATS bits, `utility-breaker close`, pause 10 min | Close the breaker, stop `pcap` |
| 3 | `cellar-co2-leak` | `soh` | `pcap` (`bas-fuxa`, `bas-vent`), `plantevent co2-release fv=FV-102 rate=high`, pause 8 min, BACnet reads of the fan status and tier 1 | Stop `pcap` |
| 4 | `packaging-shift` | `soh`, and reads of the filler's PackML state until it's Execute, for 20 minutes at most | `pcap` (`plc-packaging`, `rio-packaging`), `qos` (50 ms and 1% loss), `plantevent` jams, pause 45 min | Remove `qos`, stop `pcap` |
| 5 | `detection-battery` | `soh`, and on `plc-utilities` the CO₂ shutoff latch clear and the bulk valve open | `pcap` (`bas-fuxa`, `plc-utilities`), `plantevent gas-detection battery-fail`, pause 10 min, a BACnet read of the trouble contact, `utility-breaker open`, pause 15 s, check latched and closed, `utility-breaker close`, pause 10 min (time to press Reset), check clear and open | `gas-detection battery-restore`, close the breaker, stop `pcap` |

**After a failure or a cancel, phenix goes on with `stop` and then `cleanup`.** After a cancel
(Ctrl+C, or the stop button of the SCORCH page) the two have 4 minutes in all, and a stop of
the experiment waits for them. A failure in `configure` runs only `cleanup`.

So whatever a run changes is undone in both stages, and the second one changes nothing when
the first one worked:

- The utility breaker is closed again, and the detection panel gets a new battery.
- `qos` takes its impairment back, and `pcap` ends its captures. Both do so also in `cleanup`,
  and touch nothing that another program set.
- A CO₂ release and a jam end by themselves.
- The brews of run 1 that haven't started are withdrawn, and one that runs is finished.
- **The CO₂ shutoff that run 5 latches stays until an operator resets it.** The run trains
  that reset, and no component writes to a life-safety latch.
- Run 0 lists nothing, because its tunnel and its session leave nothing to undo, and the PLC
  finishes the upload alone.

`phenix experiment scorch <experiment> --run <N> --cleanup` is for a run that phenix itself
didn't end, or whose cleanup failed. A test runs the real components of each run against a
stand-in for minimega, ends the run after each step, and checks that nothing is left and that
a capture and an impairment of somebody else are still there. **phenix's own handling of a
cancel hasn't run with this range.**

Details that explain how a run behaves:

- The `plantevent` component reaches the event API through the forward of `sim-ctl:8081`. It
  resolves the random host port at the start of each stage with `cc tunnel list`, which also
  works when `phenix ui` doesn't run, and posts only when the API says `ok` (it waits up to a
  minute).
- **Run 4 works only while the line runs:** on weekdays from 06:00 until the shift's order is
  filled, at about 09:00, and with beer in BBT-202. Later in the day somebody has to start the
  line first, with Reset and Start. The line's own jams hold the filler for 4% of the shift,
  for 4 minutes on average, so the check waits for the filler for 20 minutes. After that the
  step fails, and its last message names the state and the cause (`filler HELD, cause: no
  beer`).
- **Run 5 ends as failed when nobody has reset the shutoff in its ten minutes.** A latch that's
  set before the run stops it at the check in `configure`. An outage that falls into the weekly
  generator exercise latches nothing, because the generator already carries EP-1, so the run
  then fails at its check of the latch.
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

The range runs on forks of phenix, its apps, and minimega, each on a branch `brew` that
carries what upstream doesn't have yet. The range pins images by digest and the apps by commit.
[What the range adds](../development/software.md#the-forks-the-range-runs-on) says what each
branch adds, and what has run.

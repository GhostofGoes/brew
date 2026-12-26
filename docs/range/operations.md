---
description: What running the range rests on - host fit, boot times, what a restart resets, the simulation's failure modes, time sync, and the range's own exposure.
tags:
  - role:range-builder
  - role:operator
  - component:phenix
  - component:helics
  - component:fuxa
  - zone:mgmt
---

# Operations

This page is what operating the range rests on: how it fits a host, how long it takes to come
up, what a restart throws away, how the simulation fails, and how exposed the range itself is.
The steps are in [Get started](../get-started/index.md). This is the why behind them.

Things that are designed here and not built yet say so, and
[the roadmap](../development/roadmap.md) lists each of them.

## Host fit

The `full` variant is sized for a host with 32 or more cores and 512 GB of memory. Its VMs take
160 GB (69 GB for `lite`).

- **CPU.** `full` asks for 68 vCPUs. That's a 2.1× overcommit on 32 cores, and most nodes idle.
- **Memory.** 160 GB is under a third of the host's memory, so nothing is overcommitted and the
  host keeps its page cache for the VM disks.
- **Disk.** Fourteen published qcow2 images of 8 to 64 GB virtual size take about 32 GB
  compressed (December 2026). Each running VM adds a copy-on-write overlay that grows with its
  writes (Malcolm and Wazuh the most), so **keep about 150 GB free**. The `kali-purple` image is
  one more, at 80 GB virtual.

**On a smaller host,** in this order:

1. Set Malcolm's `memory` to 32768, or to 24576 (its stated minimum; the profile then uses a
   smaller OpenSearch heap).
2. Set the memory of `soc-purple` to 16384, or leave the node out.
3. Use the slim Malcolm profile (a 12 GB node).
4. Run `lite` (no SOC, no vendor path).
5. Drop the ground-truth Grafana (`sim-ctl` to 4 GB).
6. Stop the packaging and BAS sides for exercises that don't need them.

On a 128 GB host, `full` needs Malcolm at 24576 and no `soc-purple` (112 GB of VM memory).
[Prepare the host](../get-started/host.md) has the `--set` arguments.

## Boot-time budget

The SoH app waits 10 minutes before it checks anything, and each layer of the
[boot order](phenix.md#boot-order) waits on the layer before it. Per layer, on a loaded host:

| Layer | Budget |
|---|---|
| Routers | 2 to 3 min (the VyOS commit) |
| Simulation nodes | 2 min |
| Field devices | 1 to 2 min |
| PLCs | 3 to 8 min (the first compile of a program) |
| FUXA | 2 min |
| Wazuh | 5 to 8 min |
| Malcolm | 10 to 15 min (its containers) |

SoH runs a custom test once: a failed expectation isn't tried again. So the Malcolm and Wazuh
health tests do their own waiting. Each asks its health script again every 15 seconds, for up
to 10 minutes, and prints the last answer. **A PLC that's still compiling when its test runs
fails that pass.** Run SoH again.

## What a restart resets

**Every start is a first boot.** phenix runs every node as a snapshot, and at each start it
makes a new overlay from the image and injects the files again. The federates begin from the
initial state, the PLCs load and compile their programs, FUXA imports its project, and Malcolm
loads its container images.

Everything stored inside a VM is gone:

- the Malcolm and Wazuh indexes
- the historian buckets
- the ground-truth indexes
- Guacamole's recordings and TOTP enrollments
- any password a VM generated for itself

So the retention settings bound one continuous run, not the life of the range. What survives a
stop is the cleanup stage's exports, in one folder per run
(`files/cherrymountain/<start time in UTC>/`).

**Keep the experiment directory.** It holds `secrets.json`, `vendor.json`, and
`wireguard.json`, so the app's passwords and keys stay the same across restarts. Delete them to
rotate.

Not built: a `cm-reset` run that clears the evidence stores without a restart.

## Running an exercise

[Tour: white cell](../tour/white-cell.md) and [Exercises](../exercises/index.md) are the guides.
The rules behind them:

- Reach the white-cell services with `phenix-tunneler`, on its fixed local ports.
- Drive the plant with the SCORCH runs or the event API, and compare what happened (ground
  truth) with what the SOC saw (Malcolm, Wazuh).
- **The MGMT network, the hosts' consoles, and the phenix host are out of bounds for players.**
- The abnormal injects available now are the [plant events](../exercises/events.md), a
  field-link impairment (`qos`), and a benign vendor re-upload.

Two operator runbooks live with their subjects:
[resetting the CO₂ supply shutoff](co2-life-safety.md) and
[confined-space entry](confined-space.md).

Not built: scripted attack injects, and a script that lines ground truth up against Malcolm for
a time window and reports each event as detected, late, or missed. Today you do that comparison
by eye.

## Failure modes

### sim-ctl is a single point of failure

It runs the HELICS root broker, the weather federate, the event API, and ground truth.

Without the broker no value passes between federates, and nobody blocks. Each federate and each
ot-sim I/O module keeps stepping on the last values it received, or ends with
`core lost connection with broker`. **The field devices hold their last values, and the PLCs
keep running on stale inputs.**

While the weather federate runs, `/api/v1/health` says `degraded` and names every federate, and
the SoH check `simulation-running` fails. When the same broker process answers again (a paused
VM, a cut in the MGMT network), the federation goes on by itself. When the process has ended,
restart the federation.

### A federate that ends doesn't come back

This holds for a `cm-federate@<name>` and for the I/O module of an ot-sim device. What happens
to the others depends on how it ended (seen with HELICS 3.6.1 and three to five federates on
one machine):

- **It left the federation** (an error in the federate, or `systemctl stop`). The others run
  on. Its points stand still, and writes and events for it are lost.
- **It was killed, or its VM was lost.** The broker queues what it has for the lost one, and
  when the queue is full (1000 messages) it passes no value between any of the others. The more
  inputs the lost one had, the sooner: about 10 s with 80, 40 s with 20, and 220 s with one.
- **It's started again.** The broker refuses it with `already in initialization mode`, because
  nobody can join a federation that executes. It also takes the refused one's goodbye for that
  of the federate that had joined first, and drops that one.

So a federate that failed in a running federation ends with exit status 3, and its unit doesn't
start it again. The image patches ot-sim's I/O module to do the same.

!!! warning "Don't restart one federate"

    Don't restart one federate, one `ot-sim.service`, or one of their VMs by hand. It can't
    rejoin, and the try costs another federate its place. Restart the whole federation.

A lost federate shows as `degraded` in `/api/v1/health` and fails the SoH check
`helics-federates-steady`. A lost I/O module shows in the federate count of SoH and in the
device's `ot-sim` journal.

### Restarting the federation

A stop and a new start of the experiment is the simple path, and it's a fresh range: the
evidence stores start empty. To keep them, restart only the federation.

**End the brew day first.** On the Batch view, press **Abort** if a batch runs, and wait for
*Aborted*. Then press **Reset**, which also empties the queue, and wait for *Idle*.

Every federate has to leave before the first one comes back:

1. On every simulation node: `systemctl stop 'cm-federate@*'` (`cm-cellar` in `ci`). On every
   ot-sim device: `systemctl stop ot-sim`.
2. On `sim-ctl`, end the broker (`pkill helics_broker`) and start it again with
   `bash /etc/phenix/startup/90-helics-broker.sh`.
3. On every simulation node: `systemctl start cm-federate@<name>` for each of its federates. On
   every ot-sim device: `systemctl start ot-sim`.

The plant then starts from its initial state and the clock from `clock.start`, **while the PLCs
keep their own state**. From its start until the federation runs, a field device serves 0 for
every point. What the PLCs do with those zeros:

- No CO₂ shutoff latches, and `plc-power` opens no feeder.
- The packaging line runs again in seconds.
- `plc-cellar` takes each fermenter's stage from the beer that it now finds.
- `plc-brewhouse` fills its two liquor tanks to the top.
- A CIP wash in progress is held, because its return flow and its route are gone.
- **A batch that nobody ended goes on in its phase, over the empty vessels of the new plant.**
  That's why you end the brew day first.

This order was checked with a real broker and three federates on one machine, not on the
range's VMs.

### Stale values

Modbus has no quality flag. OpenPLC's master keeps the last input value when it loses a remote
I/O link, and peer reads go to 0. FUXA keeps the last value of a BACnet tag whose device stopped
answering. **Neither the PLCs nor FUXA mark a value as stale today.**

Not built: a heartbeat point for each remote I/O that its PLC watches, and FUXA tags that show
the age of their last update.

## Time synchronization

There's one NTP hierarchy: `inet-traffic` is the public stand-in for the internet zones,
`ot-svc` serves the OT zones and the DMZ, and `sim-ctl` serves the MGMT-only field devices. All
three run from their VM clocks. **The range agrees with itself, not with the real world.**

- Guacamole's TOTP needs `dmz-jump` and the vendor's laptop within 30 seconds of each other.
  Both follow the hierarchy, and the VM clocks start from the host's, so they agree unless a VM
  is paused for a long time.
- Wazuh's approved-window rules use the manager's wall clock, not the simulation clock. A demo
  that moves `clock.start` doesn't move the window.
- Ground truth carries both the wall clock (`@timestamp`) and the simulated time (`sim_time`),
  so it lines up with Wazuh and Malcolm directly.

## The range's own security

This is the range's exposure, not the plant's.

**The port forwards listen on every interface of the phenix host**, on random ports from 50000
to 64999. So anyone who can reach the host can reach FUXA, Grafana, Malcolm, Wazuh, the
ground-truth OpenSearch (no authentication), and the event API (no authentication). The phenix
UI has no login in the Docker deployment either.

**Run the host on a trusted network, or firewall those ports and the UI to the white cell.**
Binding the forwards to `127.0.0.1` needs a change in minimega, which opens the listener.

Inside the range, the ground-truth OpenSearch, the event API, and HELICS have no authentication.
All three are on MGMT, which no player zone routes to, and a per-host nftables policy limits who
reaches them. They're accepted risks. ([Known limits](../known-limits.md) has the short list.)

## HMI kiosks sign in by themselves

The HMI kiosks sign in to FUXA as `operator`, so an operator station can write values and press
buttons with nobody logging in. That was a deliberate decision: it's how a real panel behaves.

`cm-kiosk` is a small supervisor that does it:

- It waits until FUXA's project has the kiosk's view, then starts Chromium with its debugging
  protocol on two inherited file descriptors. There's no port and no socket.
- It signs in itself, so the password never enters the browser, and hands the page the session.
- Every 5 seconds it looks at the page. It renews the session at two thirds of the token's life
  (about every 8 hours; the view reloads then), restores one the page lost, and restarts a
  browser that exits or stops answering.
- If the sign-in can't be made, the view still opens as a guest, and the sign-in is tried again
  with a growing delay.

**The accepted risk: anyone at an HMI's console is the operator**, and the sign-in is a
clear-text HTTP POST on the HMI VLAN at each start and renewal (as it is when a person types
it).

## Log volume

VyOS has no rate limit on its default-drop log, so a scan produces one syslog line per dropped
packet, and one alert each. Wazuh rule 100104 marks a scan with one alert a minute for ten drops
from one source, and the retention policies keep the Wazuh and Malcolm disks from filling. A
flood still grows both indexes.

## Designed, not built

- **Alarm shelving.** ISA-18.2 shelving is an HMI feature. FUXA 1.3.6 can acknowledge and
  silence, and has no timed shelve.
- **Program-change detection on the EWS without `cm_plc_tool`.** Today a change made with
  `curl` on the EWS leaves only network evidence. The design is `auditd` on the EWS, read by
  the Wazuh agent.
- **An event rate limit on the Wazuh manager.**

[The roadmap](../development/roadmap.md) has these and the rest.

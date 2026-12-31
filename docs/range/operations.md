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
- **Disk.** The fourteen published qcow2 images of `full`, 8 to 64 GB virtual size, take about
  32 GB compressed (December 2026). Each running VM adds a copy-on-write overlay that grows with its
  writes (Malcolm and Wazuh the most), so **keep about 150 GB free**. The `kali-purple` image is
  one more, at 80 GB virtual.

**On a smaller host,** in this order:

1. Set Malcolm's `memory` to 32768, or to 24576 (its stated minimum; the profile then uses a
   smaller OpenSearch heap).
2. Set the memory of `soc-purple` to 16384, or leave the node out.
3. Use the slim Malcolm profile (a 12 GB node).
4. Run `lite` (no SOC, no vendor path).
5. Drop the ground-truth Grafana (`sim-ctl` to 4 GB).
6. Stop the packaging and BAS sides for exercises that don't need them
   ([Leave a part out](#leave-a-part-out)).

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
(`files/cherrymountain/<start time in UTC>/`). They're small (a week of `full` or `lite` made a
12 MB backup), so nothing deletes them, and nothing guards the disk
([Stop and clean up](../get-started/stop.md)).

**Start with `phenix workflow apply` or on the phenix page.** `phenix experiment start` and
`restart` run outside the web server, so the app's five-minute refresh doesn't run after them.
(The forwards do open: `phenix ui` looks after those of every running experiment.)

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

It runs the HELICS root broker, the coordinator of the federation, the weather federate, the
event API, and ground truth.

Without the broker no value passes between federates, and nobody blocks. Each federate and each
ot-sim I/O module keeps stepping on the last values it received, or ends with
`core lost connection with broker`. **The field devices hold their last values, and the PLCs
keep running on stale inputs.**

While the weather federate runs, `/api/v1/health` says `degraded` and names every federate, and
the SoH check `simulation-running` fails. When the same broker process answers again (a paused
VM, a cut in the MGMT network), the federation goes on by itself. So does one federate that
stood still: one that was paused for a minute was back in step within seconds. When the
broker's process has ended, a new federation forms, as below.

### A lost federate costs a new federation

This holds for a federate of a simulation node and for the I/O module of an ot-sim device. What
happens to the others depends on how it ended (seen with HELICS 3.6.1 and three to five
federates on one machine):

- **It left the federation** (an error in the federate, or `systemctl stop` of a
  `cm-federate@<name>` or of `ot-sim`). The others run on. Its points stand still, and writes
  and events for it are lost.
- **It was killed, or its VM was lost.** The broker queues what it has for the lost one, and
  when the queue is full (1000 messages) it passes no value between any of the others. The more
  inputs the lost one had, the sooner: about 10 s with 80, 40 s with 20, and 220 s with one.
- **It's started again.** The broker refuses it with `already in initialization mode`, because
  nobody can join a federation that executes. It also takes the refused one's goodbye for that
  of the federate that had joined first, and drops that one.

A federation that's still forming is no better. The broker keeps the place of a federate that
was killed, refuses the one that's started again with `duplicate federate name detected`, and
waits for the lost one for good: health stays `starting`. A restart of the broker alone doesn't
help either, because the federates that joined the old one don't join the new one.

So a federate that failed in a running federation, or was refused, ends with exit status 3. An
I/O module that has joined once doesn't try again, and it ends when its HELICS thread fails
(the image patches it so). **Both need all the others to leave, and a new broker.**
`cm-federation` sees to that.

### The federation forms again by itself

`cm-federation` has two parts. The coordinator is `cm-federation.service` on `sim-ctl`. A
member process runs in front of every federate: the unit of a simulation node and the CPU
module of an ot-sim device start it in place of the federate, and it holds a connection to the
coordinator (TCP 23406 on MGMT). When a member is lost, the coordinator tells all of them to
end their federates, kills the broker, starts the next with the same command, and lets
everyone join.

| What happened | What follows |
|---|---|
| A federate or an I/O module crashed or was killed | A new federation at once |
| The VM of a member, or its whole service, started again | A new federation when it's back |
| A VM is off, or cut off from `sim-ctl` | The others wait 2 minutes for it, and then form a federation without it. The ot-sim devices keep the last values of a federate that's missing. When it's back, they form one with it |
| Somebody stopped a member (`systemctl stop`) | Nothing: the others run on. A new federation when it's started again. A stop within 30 s of the start of a federation, and one that didn't end cleanly, count as a loss |
| The broker ended | A new federation at once |
| The coordinator ended | Nothing: systemd starts it again, and it finds the broker and the members. When the broker ended meanwhile, it forms a new federation |
| `sim-ctl` started again | A new federation when the members are back |

**The plant goes on where it was.**

- Each simulation federate saves its state every 10 s, after each event, and at its end, and
  loads it in the next federation: temperatures, tanks, batches, the calendar, an event in
  force, and events that wait. A federate that was killed comes back up to 10 s behind the
  others.
- The ot-sim devices keep their last values the whole time, because only the I/O module ends.
  **The PLCs see points that stand still, and not zeros.** (A ferrofire device ends as a whole and
  closes its port. Its PLC keeps the last inputs until it connects again, 2 s later or more, and
  may then read zeros for a moment. It reads zeros for as long as a federate is missing:
  [The ferrofire variant](ferrofire.md#when-the-federation-forms-again).)
- The PLCs write their outputs in every cycle, so those arrive afterward. A command from
  bas-fuxa to a BACnet controller goes out once. One given in the pause, or in the last 10 s
  before the building federate was killed, is lost, although the controller shows it.
- The simulated clock stands still too, and is behind by that much from then on.
- A federate that was away for longer (stopped, or with its VM off) comes back with the state
  and the clock of the moment it left. Its `sim_time`, its tariff, and its calendar stay behind
  the others' by that long. Only a restart with `--fresh` puts all of them on one clock again.
- The state is on the disk of the VM, so a new start of the experiment begins with a new plant,
  as ever.

**It doesn't go round in circles.** The second restart within an hour waits until 1 minute
after the first, the third 5 minutes, and the fourth 15 minutes. After four, the coordinator
leaves the federation as it is until somebody runs `cm-federation restart`, and writes that to
its journal as an error.

**It hides nothing.** Each federate writes a `federation-restart` event to the ground truth,
with the number of the federation, the reason (for example `rio-cellar: ended by SIGKILL`), and
the time of the state that it loaded. The coordinator's journal and `cm-federation status` on
`sim-ctl` list every restart, and the SoH check `helics-federation-whole` says how many there
were.

!!! tip "For an exercise in which a device must stay lost"

    A device that a player stops stays stopped. One whose I/O module a player kills is back
    within a minute the first time. To keep it lost, set `federation.automatic: false` in the
    metadata of the `cherrymountain` app. The loss then shows in `status` and in the SoH check,
    and nothing happens until somebody runs `cm-federation restart`.

**What it doesn't see is a federate that hangs.** Its process lives, so its member has nothing
to report. `/api/v1/health` names one of a simulation node after some seconds. Restart that
one by hand, or the federation.

How much of this has run:

- On one busy machine, with the 19 federates of `full` as processes: after the kill of the
  power federate, and of the I/O module of `rio-cellar`, all of them were in the next
  federation after about half a minute.
- With an ot-sim device in its container, its Modbus registers kept their values during the
  restart and moved again after 20 to 27 s, also after a kill of the broker.
- With the five compiled PLC programs, the batch engine, and the federates in one process: with
  a pause of 25 s every 8 minutes through five hours of a brew day, and one every 47 s through
  a utility outage, the same alarms came as without a pause, and the batches went on.
- **Nothing of this has run on the range's VMs.**

### Leave a part out

You can run the range without a federate, or without a whole VM:

- **A federate:** give its simulation node a shorter `federates` list in the scenario.
- **A simulation node** other than `sim-ctl`: set `general.do_not_boot` on it.
- **A field device with an I/O module:** set `general.do_not_boot` on it, **and take it off the
  `delay.c2` list of the VM that waits for it.** phenix refuses an experiment in which a VM
  waits for one that doesn't boot. Every such device has a VM that waits for it, except the
  three BAS controllers of `fc`, a site of [the fleet](../multisite/index.md).

These arguments of `phenix workflow apply` leave out `cs-bas-vent`, a BAS controller of the site
`cs`. The hosts of `full` and `lite` have the same names without `cs-`:

```shell
--set 'spec.nodes[general.hostname=cs-bas-vent].general.do_not_boot=true' \
--set 'spec.nodes[general.hostname=cs-bas-fuxa].delay.c2=[{hostname: cs-bas-rtu-taproom}, {hostname: cs-bas-coldroom}]'
```

The broker then doesn't wait for those federates. `cm-federation status` lists them under
`absent` and not under `missing`, and the SoH checks of the federation stay green. One that
starts later joins like any other.

**A plant without a federate of a simulation node isn't whole, though.** The event API says
`degraded`, and the check `simulation-running` fails.

**A VM without its disk image isn't left out.** phenix refuses the start and names the VM. It
goes on only when it treats minimega's errors as warnings, or when its setting
`experiment.disk-check` is `warn` or `off`, and only when no other VM waits for that one. The
federation then forms without that VM's federates, but they're under `missing`, and the checks
fail.

### Restarting the federation by hand

On `sim-ctl`:

```sh
cm-federation status            # the members, what is missing, and every restart
cm-federation restart           # form the federation again; the plant goes on
cm-federation restart --fresh   # the same, and the plant starts from its initial state
```

`restart` takes every member that's there (stopped ones not), and also clears the limit above.
It ends with 0 when each of them has started its federate. The values move some seconds later.
A SCORCH run does the same with a `cc` step on `sim-ctl`.

!!! warning "Don't start the broker by hand"

    Don't start the broker by hand, and don't use `90-helics-broker.sh` for it (at a site of the
    fleet, `55-cm-helics-broker.sh`). The coordinator owns the broker.

A stop and a new start of the experiment also gives a fresh plant, and a fresh range with it:
the evidence stores start empty.

**For `--fresh`, end the brew day first.** On the Batch view, press **Abort** if a batch runs,
and wait for *Aborted*. Then press **Reset**, which also empties the queue, and wait for
*Idle*.

The plant then starts from its initial state and the clock from `clock.start`, also for a
member that's away and comes back later. **The PLCs keep their own state**, and the BACnet
controllers keep the commands of bas-fuxa, which the new plant doesn't know until they're given
again. What follows:

- `plc-cellar` takes each fermenter's stage from the beer that it now finds.
- `plc-brewhouse` fills its two liquor tanks to the top.
- The knockout inlets and the transfer permissive are shut while the panel's contacts read 0.
- **A batch that nobody ended goes on in its phase, over the empty vessels of the new plant.**
  In the mash-in it goes on with plain water, is reported as complete, and leaves the water in
  FV-101 under the next brew. In a mash rest, the vorlauf, the lauter, or the boil it times
  out, up to two and a half hours later, and holds the queue, in which the old day's brew
  stands before the two of the new 05:00. An Abort then empties the queue too, so press
  **Reset**, and **Start** once for each brew.

### A field device that starts again serves zeros

This holds for its VM and for the whole `ot-sim.service`: from its start until the next
federation runs, it serves 0 for every point. What the PLCs do with those zeros was seen with
the five compiled programs and the federates in one process:

- No CO₂ shutoff latches.
- `plc-power` opens no feeder. Only while it still holds one open after an outage does it count
  the zeros as an open 52-M, and after 3 s of them it sheds again and starts the restoration
  over.
- The packaging line runs again in seconds.
- A CIP wash in progress is held, because its return flow and its route are gone.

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

The routers take their time from those servers too, through the `ntp` app. Guacamole's TOTP
needs `dmz-jump` and the vendor's laptop within 30 seconds of each other. Both follow the
hierarchy, and the VM clocks start from the host's, so they agree unless a VM is paused for a
long time.

### Which clock each part uses

There are two. The **wall clock** of the VMs is the one phenix sets, in UTC. The **simulated
time** of the plant starts at `clock.start`, and is the local time of the plant with a fixed
offset, so its days have no change to or from daylight saving time.

| Part | Clock | Zone |
|---|---|---|
| Packaging shift, brew schedule, tariff and demand windows, weather, taproom hours | Simulated | The plant's |
| The schedule of `plc-power` | Simulated: it reads the clock registers of the ATS controller | The plant's |
| Fermentation (`CEL.CLK.KI01`) | Simulated, 48 times faster | Hours, no time of day |
| The other PLCs, ot-sim, and FUXA's batch engine | None: they count elapsed time | The Batch view gives the start times in UTC |
| The vendor's approved window, and the names of Wazuh's log files | Wall | The plant's (`CM_WAZUH_TZ`) |
| Alerts, Zeek, Suricata, Arkime, the historian, FUXA's trends and alarms, and the ground truth's `@timestamp` | Wall | Stored in UTC. A page shows them in the zone of its browser (UTC on the desktops of the range) |
| The historian's daily copy into `records` | Wall | UTC: it runs at 00:10, in the plant's evening |
| Zeek's `PLC_Change_During_Vendor_Session` | Wall: two hours from the vendor's session on, at any time of day | |
| The logs of every other VM | Wall | UTC |
| Ground truth's `sim_time`, cm-viz, and the KPIs | Simulated | The plant's |

**So a demo that moves `clock.start` doesn't move the approved window:** at the simulated
05:00 it can be any time of the day in Wazuh. The ground truth carries both times, and lines up
with Wazuh and Malcolm directly.

## The range's own security

This is the range's exposure, not the plant's.

**The port forwards listen on every interface of the phenix host**, on random ports from 50000
to 64999. So anyone who can reach the host can reach FUXA, Grafana, Malcolm, Wazuh, the
ground-truth OpenSearch (no authentication), and the event API (no authentication). The phenix
UI has no login in the Docker deployment either.

**Run the host on a trusted network, or firewall those ports and the UI to the white cell.**
Binding the forwards to `127.0.0.1` is not built. The range's minimega can do it
(`cc tunnel <vm> 127.0.0.1:<port> ...`), but phenix doesn't use that yet, so what's left is a
change in phenix.

Inside the range, the ground-truth OpenSearch, the event API, HELICS, and the coordinator of
its federation (TCP 23406) have no authentication. Commands to the coordinator work on
`sim-ctl` only, but another MGMT host can pretend to be a member. All of them are on MGMT,
which no player zone routes to, and a per-host nftables policy limits who reaches them.
They're accepted risks. ([Known limits](../known-limits.md) has the short list.)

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

---
description: The ferrofire variant - the ci cellar slice with its remote I/O on ferrofire instead of ot-sim, what differs on the wire, and what ferrofire can't do yet.
tags:
  - role:range-builder
  - role:developer
  - role:red-team
  - component:ferrofire
  - component:ot-sim
  - component:helics
  - zone:field
  - protocol:modbus
---

# The ferrofire variant

Every field device of `ci`, `lite`, and `full` runs on [ot-sim](../background/ot-sim.md).
[ferrofire](https://github.com/adamsrnmsu/ferrofire) is a different program for the same job,
and the `ferrofire` variant puts it on the same plant, so you can compare the two.

It's the `ci` slice with **one change: `rio-cellar` boots the `cm-ferrofire` image and runs
`ferrofire field-device`.** The PLC program, the registers, the FUXA project, and the plant are
the `ci` ones, and tests fail if the two variants differ in anything but the field device. So
whatever you see that `ci` doesn't do comes from the device.

**It hasn't booted on a phenix host yet** ([What has run](#what-has-run)).

## Start it

It needs the images of `ci`, with `cm-ferrofire` in place of `cm-otsim`
([Pull the VM images](../get-started/images.md)). It uses the VLAN ids of `ci`, so stop what's
running first:

```shell
docker exec phenix phenix workflow apply -b cherrymountain-ferrofire -c phenix-ferrofire.yml cherrymountain-brewery
```

The experiment is `cherrymountain-ferrofire`. From there, the guide for `ci` holds:
[Check health](../get-started/health.md) is next.

## How it works

```mermaid
flowchart LR
  FED[Cellar federate] <-- HELICS --> FF
  subgraph rio[rio-cellar]
    MEM[cm-federation member] -. starts and ends .-> FF[ferrofire field-device]
  end
  FF -- Modbus TCP --> PLC[plc-cellar]
```

- **One process does everything.** An ot-sim device is a set of modules. ferrofire has the
  Modbus server and the HELICS federate in one program.
- **plantgen writes its two files**, because ferrofire has no phenix app: a bennu `config.xml`
  with the points and the registers, and a `helics.json` for its place in the federation. The
  device serves the registers of `ci`, at the same addresses and with the same scaling, and sends
  what the PLC writes to the federate as JSON.
- **It's a member of the federation, like every federate of the range.** The `cherrymountain`
  app puts `cm-federation` in front of it, so when the device or another member is lost,
  [the federation forms again by itself](operations.md#the-federation-forms-again-by-itself).
- **It starts strict.** A register that names a point that doesn't exist stops the start. Without
  that, the register is a hole, and the PLC's read of the whole block around it fails.

## What a Modbus client sees

Most of it is the same. These are the differences, measured on one machine with the same
registers in both programs. For ot-sim, a stand-in took the place of its I/O module.

| What you do | ot-sim | ferrofire |
|---|---|---|
| Read a register right after you wrote it | The new value | The old value until the device's next step, up to 1 s later |
| Write 50 psia to a setpoint that the plant holds to 40 | Reads back 40 after about 2 s | Reads back 50 for about 3 s, then 40 |
| Read a setpoint back that you wrote | Sometimes one count (0.01 psi) lower | The same, for about three times as many values |
| Read a coil that isn't in the map | Exception 2 | Exception 3 |
| Read more than 125 registers or 2000 bits | Exception 2 | Exception 3 |
| Read 0 registers | An empty reply | Exception 3 |
| Read a value that doesn't fit in the register | The number wraps | 0 or 65535 |
| Send a request in pieces, or two at once | The device closes the connection | Both are answered |
| Connect while the device waits for the simulation | It listens and serves 0 | The connection is refused until it finds the broker |

### When the federation forms again

This is the difference you'll notice. An ot-sim device only loses its I/O module, so it goes on
answering with its last values. **A ferrofire device ends and starts again as a whole**: its
Modbus port is closed for about a second, and then every register reads 0 for up to another
second, until the first values arrive. On VMs it may take longer. `plc-cellar` polls every
100 ms, so it sees that.

The same goes for a federate that stays away. When the cellar federate has been gone for two
minutes, the others go on without it. An ot-sim device then keeps the last values, and a
ferrofire device serves 0 everywhere until the federate is back.

Until a loss is noticed, the two behave alike. The device serves its last values, and a write
reads back as if the plant had taken it.

## Watch the device

On the console of `rio-cellar`:

- `ferrofire top --fd tcp://127.0.0.1:1340` shows every point by its name, live, in real units.
  Press `q` to leave.
- `ferrofire probe --server tcp://127.0.0.1:1340 read clock.sim_hours` prints the clock of the
  plant. Run it twice. If it doesn't move, the device gets nothing from the simulation.
- `journalctl -u ferrofire` has the log of the device and of its member process.
- `cat /usr/local/share/doc/ferrofire/BUILD` names the commit. `ferrofire --version` doesn't: a
  nightly calls itself by the version of the last release.

**`top` says `ok` when the plant is gone, too.** The age that it shows is that of its own poll.
Only a value that stands still gives it away, and the health check `ferrofire-plant-values` looks
for exactly that.

Those commands use the device's control port. It has no password and it takes writes, so it
listens only inside the VM. Don't open a phenix forward to it: a forward listens on every
interface of the phenix host.

The device can log each Modbus request, and the range turns that off. The log has no size
limit, grows by 1.2 GB a day at the PLC's rate, and names neither the client nor the value. To
see who writes what, capture the packets.

## What ferrofire can't do here

There's no `lite` or `full` on ferrofire. plantgen refuses a device that ferrofire couldn't
serve the way ot-sim does, and says why:

- **The building controllers.** ferrofire's BACnet server has only analog and binary inputs and
  outputs, with fixed names and units. The three controllers also have value objects, and an
  input and an output with the same number, which that server takes for one point.
- **The DER gateway and the utility's DNP3 master.** ferrofire can be both, but plantgen writes
  no config for them yet. It would also change an exercise, because ferrofire refuses a DNP3
  cold restart.
- **`relay-main`.** It has a telnet service, and ferrofire has none.
- **Signed registers**, which `relay-main` and `bess-pcs` have. ferrofire's Modbus server has
  only unsigned ones.

ferrofire can do more than a field device: it has a ladder engine, an OPC UA server, and a
studio in the browser. **The variant leaves all of that off**, because a second change would
spoil the comparison. (The ladder engine couldn't take over from `plc-cellar` today anyway. It
refuses the function blocks and the types that the PLC's program uses.)

## The ferrofire version

The image has the nightly of 2026-12-28, built from source at commit `97d2d85`. A nightly can't
be pinned as a download: ferrofire replaces the files every Monday under the same names, and the
range builds its images again every month. The commit stays.

To move to a newer one:

1. Find the commit: `git ls-remote https://github.com/adamsrnmsu/ferrofire.git refs/tags/nightly`
2. Download the binary of that nightly, and run
   [the loopback test](../development/regenerate.md#tests-that-arent-hooks) with it.
3. Change `FERROFIRE_REF` in `images/cm-ferrofire.yml`, and the commit on this page and in
   `images/README.md`.

A pull request that changes the image builds it, so you'll see there whether the source compiles.

## What has run

**No VM has booted this variant.** On one machine, without a VM or systemd, the nightly ran with
the range's own files, a HELICS broker, the real cellar federate, and `cm-federation`:

- All 33 registers answer, and each holds the point that it's named for.
- A coil and a setpoint written over Modbus reach the plant, and the pressure of the tank follows
  the setpoint.
- After a kill of the device, the next federation forms, and all of that works again.

OpenPLC and FUXA haven't run against it. They run against the same registers of the ot-sim device
in [the Docker test of the cellar slice](../development/testing.md#run-by-hand).

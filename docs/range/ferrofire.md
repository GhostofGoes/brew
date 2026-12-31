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
([Pull the VM images](../get-started/images.md)). It uses the VLAN ids of `ci`, so
[stop what's running](../get-started/stop.md) first. Then:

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
- **plantgen writes its two files**, because ferrofire has no phenix app: a `config.xml` with the
  points and the registers, in the format of
  [bennu](https://github.com/sandialabs/sceptre-bennu), SCEPTRE's field-device program, and a
  `helics.json` for its place in the federation. The
  device serves the registers of `ci`, at the same addresses and with the same scaling, and sends
  what the PLC writes to the federate as JSON.
- **It's a member of the federation, like every federate of the range.** The `cherrymountain`
  app puts `cm-federation` in front of it, so when the device or another member is lost,
  [the federation forms again by itself](operations.md#the-federation-forms-again-by-itself).
- **It starts strict.** A register that names a point that doesn't exist stops the start. Without
  that, the register is a hole, and the PLC's read of the whole block around it fails.

## What a Modbus client sees

Most of it is the same. These are the differences, measured on one machine with the same
registers in both programs.

**No PLC ran in these measurements.** On the range, `plc-cellar` writes every coil and setpoint
again every 100 ms, so a single write of yours is gone before you can read it back. The first
three rows need a stopped PLC ([Compare the two](#compare-the-two)).

| What you do | ot-sim | ferrofire |
|---|---|---|
| Read a register right after you wrote it | The new value, then the old one again for about 2 s, then the new one | The old value until the device's next step, up to 1 s later, and no step back |
| Write 50 psia to a setpoint that the plant holds to 40 | Reads back 40 after about 2 s. While a client keeps writing 50, 40 shows for a moment once a second | Reads back 50 for about 3 s, then 40. While a client keeps writing 50, it stays 50 |
| Write several coils or registers at once, and one of them isn't in the map | Exception 2, and the plant gets none of them | Exception 2, but the plant gets the ones before it |
| Read a setpoint back that you wrote | Sometimes one count (0.01 psi) lower | The same, for about three times as many values |
| Read a coil that isn't in the map | Exception 2 | Exception 3 |
| Read more than 125 registers or 2000 bits | Exception 2 | Exception 3 |
| Read 0 registers | An empty reply | Exception 3 |
| Read a value that doesn't fit in the register | The number wraps | 0 or 65535 |
| Send a request in pieces, or two at once | The device closes the connection | Both are answered |
| Send a function code with no data, as nmap's `modbus-discover` does with function 17 | The device closes the connection, so the scan finds nothing | Exception 1, so the scan finds the device |
| Connect while the device waits for the simulation | It listens and serves 0 | The connection is refused until it finds the broker |

### When the federation forms again

This is the difference you'll notice. An ot-sim device only loses its I/O module, so it goes on
answering with its last values. **A ferrofire device ends and starts again as a whole**: its
Modbus port is closed for about a second, or up to four when the device itself was killed. Then
every register reads 0 for up to another second, until the first values arrive. On VMs it may
take longer.

`plc-cellar` keeps its last inputs when the connection fails. It tries again after 2 s, and then
at growing intervals of up to 30 s. So its inputs stand still for at least 2 s, and when a try
lands in the second of zeros, the PLC reads those too.

When the device itself is lost again within an hour, its port stays closed for as long as
[the coordinator waits](operations.md#the-federation-forms-again-by-itself): up to 1, 5, and
15 minutes. After four restarts it stays closed until somebody runs `cm-federation restart` on
`sim-ctl`. An ot-sim device that loses its I/O module goes on answering all that time.

A federate can stay away, too. When the cellar federate has been gone for two minutes, the
others go on without it. An ot-sim device then keeps the last values. A ferrofire device serves
0 for everything that comes from the plant until the federate is back. The valves and the
setpoints read back what the PLC writes, with no plant behind them.

Until a loss is noticed, both serve their last values. A write looks different, though: an
ot-sim device shows the plant's last value again within a second, and a ferrofire device goes on
showing what you wrote, as if the plant had taken it.

A stop with `systemctl stop ferrofire` isn't a loss, so no new federation forms. But the device
doesn't say goodbye to the broker, which keeps its place and queues about 570 MB a day for it.
Start the device again, or run `cm-federation restart` on `sim-ctl`.

## Compare the two

Do the same in `ci` and in `ferrofire`. **These steps ran on the two VMs of `ferrofire`** ([What
has run](#what-has-run)), and nobody has tried them in `ci` yet.

1. On the console of `plc-cellar`, stop the PLC: `systemctl stop openplc-runtime`. It writes 0 to
   its outputs when it stops, so the setpoints read 0 at first.
2. There, start `/opt/openplc-runtime/venvs/modbus_master/bin/python`, which has a Modbus client.
   This writes 50 psia to the spunding setpoint of FV-103 and watches it:

    ```python
    import time
    from pymodbus.client import ModbusTcpClient

    rio = ModbusTcpClient("10.20.12.10")
    rio.connect()

    def watch(read, address, seconds):
        for _ in range(seconds * 5):
            try:
                print(time.strftime("%X"), read(address).registers)
            except Exception as error:
                print(time.strftime("%X"), error)
                rio.close()
                rio.connect()
            time.sleep(0.2)

    rio.write_registers(40003, [5000])
    watch(rio.read_holding_registers, 40003, 10)
    ```

    The addresses are in the column "Device register" of [Registers](../reference/registers.md).

3. To see a loss, watch the pressure of FV-103: `watch(rio.read_input_registers, 30012, 60)`.
   Meanwhile, kill the device on the console of `rio-cellar`:

    ```shell
    pkill -KILL -f '^/usr/local/bin/ferrofire.field-device'   # ferrofire
    pkill -KILL -f bin/ot-sim-io-module                       # ci
    ```

    The first kill within an hour costs a few seconds, and the next one up to a minute.

4. Start the PLC again: `systemctl start openplc-runtime`. Its program starts by itself within
   about a minute.

## Watch the device

On the console of `rio-cellar`:

- `ferrofire top --fd tcp://127.0.0.1:1340` shows every point by its name, live, in real units.
  Press `q` to leave. If the screen is too small for all of them, press `/`, type a part of a
  name such as `fv103`, and press Enter.
- `ferrofire probe --server tcp://127.0.0.1:1340 read clock.sim_hours` prints the clock of the
  plant. Run it again after a few seconds. If it hasn't moved, the device gets nothing from the
  simulation.
- `journalctl -u ferrofire` has the log of the device and of its member process.
- `cat /usr/local/share/doc/ferrofire/BUILD` names the commit. `ferrofire --version` doesn't: a
  nightly calls itself by the version of the last release.

**`top` says `good` when the plant is gone, too.** The age that it shows is that of its own poll.
A value that stands still gives it away, and the health check `ferrofire-plant-values` looks for
exactly that. When the plant or the broker hangs or is cut off, `journalctl -u ferrofire` shows
it too: after a few seconds it gets a line with `forced Granted Time` each second. It gets none
at the end of the simulation, or in a federation that formed without the cellar federate.

Those commands use the device's control port. It has no password and it takes writes, so it
listens only inside the VM. Don't open a phenix forward to it: a forward listens on every
interface of the phenix host.

The device can log each Modbus request, and the range turns that off. The log has no size
limit, grows by 1.2 GB a day at the PLC's rate, and names neither the client nor the value. To
see who writes what, capture the packets.

## What ferrofire can't do here

There's no `lite` or `full` on ferrofire. plantgen refuses a device that ferrofire couldn't
serve the way ot-sim does, and says why:

- **The building controllers.** ferrofire's BACnet server can give a point only to an analog or
  binary input or output, with fixed names and units. The three controllers also have value
  objects, and an
  input and an output with the same number, which that server takes for one point.
- **The DER gateway and the utility's DNP3 master.** ferrofire can be both, but plantgen writes
  no config for them yet. It would also take away an attack that works today, because ferrofire
  refuses [a DNP3 cold restart](power.md#the-utility-der-link).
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
2. Download the `linux-gnu` archive of that nightly (the `linux-musl` one can't load HELICS), and
   run [the loopback test](../development/regenerate.md#tests-that-arent-hooks) with its binary.
   Set `FERROFIRE_HELICS_LIB` to the `libhelics.so` of the HELICS release that the image has. The
   test takes an older one by itself.
3. Change `FERROFIRE_REF` in `images/cm-ferrofire.yml`, and the commit on this page and in
   `images/README.md`.

A pull request that changes the image builds it, so you'll see there whether the source compiles.

## What has run

**No phenix host has booted this variant.** But its two main VMs ran on 2026-12-28, in QEMU
without phenix: `rio-cellar` with the published `cm-ferrofire` image, and `plc-cellar` with
`cm-openplc`. Both had the files that the range injects. The broker, `cm-federation`, and the
cellar federate ran outside the VMs.

- `ferrofire.service` starts under its hardening, joins the federation, and opens port 502. The
  health checks of `rio-cellar` pass.
- The PLC compiles its program and starts it. All 33 points have the same value in the PLC and in
  the device.
- A lower setpoint at the PLC opens a glycol valve, and the beer cools.
- After a kill of the device, all of it comes back without help. The PLC kept its last inputs
  until then.

On one machine, without a VM or a PLC, the loopback test ran with the nightly's own binary:

- All 33 registers answer, and each holds the point that it's named for.
- Every coil and setpoint written over Modbus reaches the plant, and the pressure of a tank
  follows its setpoint.
- After a kill of the device, the next federation forms, and all of that works again.

FUXA hasn't run with it. It runs with the same PLC program and the ot-sim device in
[the Docker test of the cellar slice](../development/testing.md#run-by-hand).
[The roadmap](../development/roadmap.md#the-first-run-on-a-phenix-host) has what the first boot
has to show.

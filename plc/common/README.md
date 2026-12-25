# PLC program builder (full and lite variants)

Builds the OpenPLC v4 program ZIPs of the five PLCs for the full and lite
variants ([DESIGN.md 12.1](../../docs/DESIGN.md#121-openplc-v4-runtime-v3-fallback)).
The ci slice's plc-cellar ZIP keeps its own builder in `plc/plc-cellar/`.

| File | Purpose |
|---|---|
| `plcbuild.py` | Splices `located_vars.st` and the alarm instances into `plc/<plc>/<program>.st`, generates the alarm logic from `alarms.json`, checks the program, and writes one compilable ST file |
| `cm_alarm.st` | `CmAlarm`, the alarm function block: deadband, on-delay, off-delay, suppression |
| `cm_approach.st` | `CmApproach`, for a deviation alarm with an `approach`: its on-delay starts over with each step of the value toward the setpoint, and while the vessel fills. Only in a program that has such an alarm (plc-cellar, for the bright tanks) |
| `cm_follow_alarm.st` | `CmFollowAlarm`, a high alarm whose limit is a setpoint: a change of the setpoint does not reset it. Only in a program that has such an alarm (plc-power, for the demand target) |
| `gen_program.mjs` | Compiles with strucpp (pinned) and writes the C++ sources and `debug_map.json` |
| `pack_zip.py` | Packs the ZIP reproducibly (sorted entries, fixed timestamps), with the `retain.conf` that keeps `VAR RETAIN` values |
| `zipdiff.py` | Compares two ZIPs by entries, for `--check` |
| `build_zip.sh` | Runs the four steps for one PLC and variant, or `--all` |

The programs are `plc/plc-brewhouse/plc-brewhouse.st` (ISA-88 phases and their
parameter for the FUXA batch engine, the batch request handshake with the panel,
the liquor tanks, boil detection), `plc/plc-cellar/
plc-cellar-plant.st` (glycol zones, the fermentation profile, spunding,
carbonation, the CO2 interlock, the knockout inlets, the transfer permissive,
the dry-hop sequence, the peer status bits), `plc/plc-packaging/
plc-packaging.st` (the PackML line over the machines, the operator panel's
command, OEE, conveyors),
`plc/plc-utilities/plc-utilities.st` (glycol, steam, wastewater, the CIP
sequence with plc-cellar's permit read peer to peer), and
`plc/plc-power/plc-power.st` (load shed and staged restoration, BESS dispatch
on the demand cap, the on-peak shift, the overnight and brew-day recharge, the
monthly demand reset, and the weekly genset exercise, all from the ATS
controller's clock, which the program distrusts when it stops or jumps). Each
was compiled by strucpp and its C++ checked with `g++ -fsyntax-only` against the
strucpp runtime headers. `tests/integration/plc_zips.py` uploads, compiles, and
starts all five in an OpenPLC v4.3.2 container, with no field devices behind them
but for plc-power's, which are stand-ins; none has run in a range. All five are
also built and run scan by scan in the sim tests: plc-power against the federates' power model
(`sim/tests/test_plc_power.py`, `test_plant.py`), plc-brewhouse against the
brewhouse federate and the FUXA batch engine
(`test_brewhouse_control_path.py`), and plc-cellar, plc-packaging, and
plc-utilities against their federates (`test_plc_cellar.py`,
`test_plc_packaging.py`, `test_plc_utilities.py`)
(`sim/README.md`, `topology/fuxa/README.md`). `test_plc_setpoints.py` compares the
limits that each program puts on its setpoints with their ranges in `plant.yaml`:
change both together.

```shell
plc/common/build_zip.sh plc-utilities --variant full    # writes topology/phenix-injects/openplc/full/plc-utilities.zip
plc/common/build_zip.sh --all                           # every PLC, full and lite
plc/common/build_zip.sh --all --check                   # fail if a committed ZIP is stale
python3 -I plc/common/plcbuild.py plc-power --check-only  # the program checks only (no Node)
```

## The program contract

Each program has two marker comments, one `LOCATED_VARS` in the `PROGRAM`
header and one `ALARMS` in its body. `plcbuild.py` fails when:

- the program assigns an alarm bit (they are generated from `alarms.json`, with
  the limit or setpoint, deadband, on-delay, off-delay, suppression bit, and approach
  of each alarm, so the PLC and the FUXA alarm list cannot drift; DESIGN.md 6.5);
- a RIO output (`%QX100.0` and up, `%QW100` and up) is never assigned; or
- a PLC-computed tag (a plant.yaml tag without `io` whose type is
  `analog-read` or `binary-read`) is never assigned.

Operator setpoints and commands (`analog-read-write`, `binary-read-write`
without `io`) belong to FUXA and the EWS; programs load defaults on the first
scan and clamp them.

When the runtime stops, for a program upload too, it writes 0 to every output, so
0 must be the safe value of each one (DESIGN.md 9.6). Values that must outlive a
restart go into a `VAR RETAIN` block, unlocated, with the located tag as their
copy: `retain.conf` in the ZIP has the runtime save them every second and restore
them before the first scan. A new program starts without them.

The ZIPs carry `debug_map.json` (the strucpp debug map), which the
`cherrymountain` app reads for the OPC UA plugin config of plc-brewhouse. The
northbound configs of plc-brewhouse (`opcua`) and plc-packaging (`s7comm`) are
added by the app at pre-start; the ZIP carries plantgen's `modbus_master.json`
and, where the PLC has one, `modbus_slave.json`.

`sync.py --check` checks every committed ZIP without Node: `defines.h` holds
the MD5 of the program as assembled now, `conf/` equals the generated plugin
configs, and `retain.conf` is there. Rebuild after any change to `plant.yaml`, plantgen, or a
program (`python -m plantgen`, `python sync.py`, then `build_zip.sh --all`).

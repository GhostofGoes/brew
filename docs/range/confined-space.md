---
description: The entry permit bits that lock a vessel's outputs while a person is inside, the violation alarm, and the limits of a lockout that lives in a PLC.
tags:
  - role:red-team
  - role:blue-team
  - role:operator
  - component:openplc
  - zone:ctrl
  - protocol:modbus
  - protocol:opc-ua
---

# Confined-space entry

Fermenters, bright tanks, the mash/lauter tun, and the kettle are permit-required confined
spaces (29 CFR 1910.146). Somebody has to climb in to inspect and repair them.

The permit program, the attendant, the atmospheric testing, and the rescue plan are people and
paper. The range models the one part a control system can enforce: while a person is in a
vessel, nothing gets to open a valve into it.

## How it works

**The permit bit.** When the entry supervisor issues a permit, they set the `HSnn.ENTRY` of the
vessel from the HMI:

| Vessel | Tag | PLC |
|---|---|---|
| FV-101 to BBT-202 | `CEL.ENTRY.HS01.ENTRY` to `HS06.ENTRY` | `plc-cellar` |
| Mash/lauter tun | `BH.ENTRY.HS01.ENTRY` | `plc-brewhouse` |
| Kettle | `BH.ENTRY.HS02.ENTRY` | `plc-brewhouse` |

`XSnn.LOCKED` shows the lockout.

**The lockout.**

- `plc-cellar` holds the glycol valves of the vessel closed, holds the knockout inlet of a
  fermenter shut, holds the carbonation stone of a bright tank at 0 and its outlet closed, sets
  the spunding setpoint of a fermenter to ambient (head vented), and holds the dry-hop doser
  while any fermenter is entered. It also doesn't permit the transfer pump on a route over the
  vessel ([How the areas affect each other](process.md#how-the-areas-affect-each-other)).
- Its `CEL.ENTRY.XS1n.CIP_OK` for the vessel goes to 0. `plc-utilities` reads all six over CTRL
  and won't run CIP into that vessel. (A lost peer reads 0.)
- `plc-brewhouse` holds the steam, water, runoff, rake, whirlpool, and hop outputs of the
  vessel off. It puts a running phase that uses the vessel into Holding, and refuses Start or
  Restart of one.

**The violation alarm (Critical).** Each program leaves every locked-out output off at the end
of a scan. So a locked output found on at the top of the next scan was written in between,
through the Modbus or OPC UA server of the PLC: by an HMI, the EWS, or an attacker. A write, or
a refused phase start, latches `XAnn.PV` until the entry ends.

For a fermenter, the watched outputs are its glycol valves, its spunding setpoint, its knockout
inlet and hop valve, and the hop doser. The doser belongs to no vessel, so a write to it alarms
every fermenter in entry. The transfer pump is run by hand, so what counts there is that it
runs, for 5 s, on a route over the vessel. That latches the alarm too.

## What the blue team sees

- Zeek raises `Vessel_Entry_Violation` when it sees the bit go to 1 in FUXA's polls.
- Suricata 9000173 and Zeek's `Life_Safety_Write` flag a permit written from a host other than
  scada-fuxa. **Clearing a permit unlocks an occupied vessel**, so that write matters as much
  as any other on this page.

## Restarts

- `plc-cellar` keeps the permits and the violation latches in retained variables, and its
  first scan restores them before it drives an output. A restart doesn't end an entry.
- `XAnn.PV` is a copy of the latch. A write of 0 to it doesn't clear the alarm.
- **The first start after an upload of a new program begins without the permits.** The entry
  supervisor checks the permits after an upload.
- `plc-brewhouse` doesn't retain its permits. A restart ends its two entries.

## Limits

I'd rather you hear these from me than find them during an exercise.

**Locked doesn't mean safe.** The lockout doesn't check that the vessel is empty or vented (the
Cellar view has a lamp for that beside the lockout's). It
takes every permit and drops none, whatever the vessel reads. Refusing one would leave the
outputs of a vessel with a person in it unlocked, and a failed transmitter would be enough to
cause that. So `XSnn.LOCKED` means the outputs are locked, and not that the vessel is ready for
entry. That's for the permit program to test.

**The lockout is in the PLC.** With a PLC bypassed (writes straight to the RIO), nothing locks
the valves, and with one stopped they're shut but not locked. A real site isolates them
mechanically as well (lockout/tagout, 29 CFR 1910.147).

A write to a knockout inlet, to the transfer permissive, or to a hop valve at `rio-cellar` goes
around `plc-cellar` until its next write, 100 ms later. Suricata 9000174 and Zeek's
`Life_Safety_Write` see it ([Monitoring](monitoring.md)). While no PLC runs, the simulation's
built-in operator knows no permit.

**Some things are outside the lockout:**

- The lockout vents the head of a fermenter. It doesn't vent a bright tank: the crew blows an
  emptied one down before they clean it, or when the CIP line is put on it.
- CIP circuit 1 (brewhouse) isn't interlocked to the brewhouse permits, because
  `plc-brewhouse` serves OPC UA only and `plc-utilities` has no peer path to it.

**The simulation has no entrant.** Entry is PLC state only. Nobody simulated gets hurt, which
is the right amount.

Several of these are on the [roadmap](../development/roadmap.md).

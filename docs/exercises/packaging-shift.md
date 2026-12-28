---
description: Scripted run 4 jams the labeler and the filler while the packaging PLC's field link has delay and loss, and the line's numbers show the cost.
attack:
  - T0814
  - T0828
tags:
  - role:blue-team
  - role:operator
  - component:openplc
  - component:ot-sim
  - zone:field
  - protocol:s7
  - protocol:modbus
---

# Packaging shift

| | |
|---|---|
| **Goal** | See what a degraded field network and a couple of jams do to a running line, and find the cause from the SOC |
| **Roles** | White cell starts the run. Operators run the line. Blue team looks for the cause |
| **Time** | 45 minutes |
| **Variant** | `full` (SCORCH run 4) |
| **ATT&CK for ICS** | None in the run. The impaired link is a mild stand-in for [T0814](https://attack.mitre.org/techniques/T0814/) Denial of Service, and the outcome is [T0828](https://attack.mitre.org/techniques/T0828/) Loss of Productivity and Revenue |

## Before you start

**The run works only while the line runs.** That means all of these:

- It's the shift: on weekdays from 06:00 to about 09:00, in simulated time
  ([the clock of the plant](../tour/operate.md#the-plant-runs-on-a-clock)). Later in the day,
  press **Reset** and **Start** on the Packaging screen first.
- There's beer in the serving tank BBT-202, and the CO₂ supply is open.
- The Packaging screen says **Execute**.

If the line stands, for example for a jam of its own, the run waits for it, for 20 minutes at
most (10 minutes if the line is stopped). Then it fails, says why (for example
`filler HELD, cause: no beer`), and has changed nothing.

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 4
```

## What happens

1. The run checks the state of health, and reads the PackML state of the filler from
   `plc-packaging` over Modbus until it's Execute, for 20 minutes at most.
2. It starts packet captures on the field interface of `plc-packaging` and on `rio-packaging`.
3. It adds 50 ms of delay and 1 % loss to the field link of `plc-packaging`.
4. It posts jams of the labeler and the filler.
5. It waits 45 minutes, then removes the impairment and stops the captures.

![The Packaging screen during the jams: the labeler and the filler Held, the other machines Suspended](../examples/fuxa-scenario-packaging-jam.png)

## What each seat should see

??? success "Operators"

    The jam lamps of the labeler and the filler light, each with a low-priority flag. Both
    machines are Held, with speed 0 and stop reason 10. The rinser is Suspended with stop
    reason 40 (blocked), and the date coder and the case packer with 30 (starved). The line is
    Held, and its stop reason names the filler, the first jammed machine in line order.

    The OEE dial falls, because the speed of the filler is 0. The bell in the header shows no
    count: these alarms are low priority, which it doesn't count. A jam ends by itself, and the
    operator of the line (a part of the simulation) starts the line again.

    ![The packaging HMI station during the jam](../examples/hmi-packaging-station-jam.png)

??? success "Blue team"

    **None of the range's rules fires.** No host wrote anything it shouldn't, and no new host
    showed up.

    What's there is in the timing. `plc-packaging` is a Modbus master to `rio-packaging` on
    FIELD-PKG, and the run puts 50 ms of delay and 1 % loss on that link. So compare Arkime and
    Zeek's `conn` and `modbus` logs for the field VLAN with a capture from before the run.

    **Nobody has captured this on a running range yet**, so this is where to look, not a
    promise of what you'll find.

??? question "Jam or network: which one stopped the line?"

    Both happened. The stop reasons on the Packaging screen say jam, and the ground truth lists
    two `jam` events. What the impaired link did to the PLC's polling at the same time is the
    part your captures have to answer.

    That's a fair picture of a real bad day: the mechanical problem everybody can see, and a
    network problem under it that nobody's looking for.

## Reset

The jams end by themselves. The run removes the impairment in its `stop` stage and again in
`cleanup`, also when it fails or when you cancel it
([After a cancel](scripted-runs.md#after-a-cancel)).

---
description: Scripted run 5 kills the battery of the CO2 detection panel and opens the utility breaker briefly. The CO2 supply stays shut off until an operator resets it.
tags:
  - role:operator
  - role:blue-team
  - component:ot-sim
  - component:openplc
  - component:fuxa
  - zone:bas
  - zone:field
  - protocol:bacnet
  - protocol:modbus
---

# A dead battery in the gas detection

| | |
|---|---|
| **Goal** | Train the reset of the CO₂ supply, and find out whether anybody looks at a lamp that has no alarm |
| **Roles** | White cell starts the run. Operators find the lamp, and reset the supply after the outage. Blue team decides what caused the shutoff |
| **Time** | 20 minutes |
| **Variant** | `full` (SCORCH run 5). In `lite`, and at your own pace, post the events by hand |
| **ATT&CK for ICS** | None. This is a maintenance fault that waits for an outage. [CO₂ leak with the purge fans stopped](co2-fans-stopped.md) is the attack on the same system |

## Before you start

**The CO₂ supply must be open.** The run doesn't start its faults when the supply is already
shut off. Reset it first ([Operator actions](../tour/operate.md#operator-actions)).

Don't start the run on a Wednesday morning during the exercise of the generator (from 10:00,
about half an hour, simulated time). When the generator already carries the emergency panel,
in that exercise and for two minutes after an outage, a new outage doesn't shut off the
supply, and the run fails at its check of the shutoff. Start it again after the exercise.

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 5
```

Or by hand, one step at a time. `api` is the address from
[Events by hand](events.md):

1. Kill the battery. The packaging line and the carbonation go on as before.

    ```shell
    curl -s -X POST -d '{"event":"gas-detection","action":"battery-fail"}' $api/events
    ```

    Only one thing changes: on the **Building** screen of bas-fuxa, the lamp **Battery dead,
    supply lost, or panel failed** lights. There's no alarm. The fault stays until you end it,
    so wait as long as you want.

2. Open the utility breaker.

    ```shell
    curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
    ```

3. The operator makes sure that no area has CO₂, and then presses **Reset** in the CO₂ supply
   panel of **Utilities**.
4. Close the breaker (`"action":"close"`). The line runs again about six minutes later, if the
   supply is open.
5. Replace the battery.

    ```shell
    curl -s -X POST -d '{"event":"gas-detection","action":"battery-restore"}' $api/events
    ```

    The lamp goes out. The new battery is empty and needs 48 hours for a full charge. Wait for
    a minute before you open the breaker again: that charge carries the detection for 30 s.

## What happens

1. The run checks the state of health. On `plc-utilities`, it reads the latch of the CO₂
   shutoff (must be clear) and the limit switch of the bulk valve (must be open).
2. It starts packet captures on `bas-fuxa` and on both interfaces of `plc-utilities`.
3. It posts `gas-detection battery-fail`, and waits ten minutes so that somebody can find the
   lamp.
4. From `bas-fuxa`, it reads the trouble contact of `bas-vent` over BACnet
   (`FAC.VENT.XS02.TROUBLE`). It must be active.
5. It posts `utility-breaker open`. The detection panel has no power and no battery, so both
   of its relays drop:
    - After about 3 s the CO₂ supply is shut off and latched, and the carbonation is
      inhibited. Each has an alarm. No tier is on, because no sensor saw CO₂.
    - After about 10 s the generator carries the emergency panel, and the detection works
      again. The supply stays shut off, and its pressure goes to 0 in half a minute.
    - The carbonation comes back by itself about 75 s after the start of the outage.
6. After 15 s, the run reads `plc-utilities` again: the latch must be set and the valve
   closed.
7. It posts `utility-breaker close`, less than a minute after it opened the breaker, and
   waits ten minutes for the reset.
8. It reads `plc-utilities` a last time: the latch must be clear and the valve open. **When
   nobody reset the supply, this check fails, and the run ends as failed.**

The PLC refuses the reset during the first 75 s of the outage. Until the reset, the packaging
line can't fill, also after the utility is back.

## What each seat should see

??? success "Operator, before the outage"

    Nothing on scada-fuxa. The only sign is the lamp on the **Building** screen of bas-fuxa,
    and it has no alarm. scada-fuxa doesn't read that point.

    The lamp is on for a dead battery, for a loss of power to the panel, and for a failed
    panel, and doesn't say which. An operator who looks at it at the start of a shift finds
    the dead battery before the outage does.

??? success "Operator, after the outage"

    Two alarms: the CO₂ supply is shut off, and the carbonation is inhibited. No CO₂ tier is
    lit, and no horn sounds. The Packaging screen shows a line that can't fill.

    The lamp on **Building** tells the operator why the detection failed. Make sure that no
    area has CO₂, then press **Reset**.

??? question "How does the blue team rule out an attack?"

    The supply shut off with no CO₂ reading behind it, which is also what a person who trips
    the relay or writes to the valve would cause. So look at who talked to the two devices:

    - No BACnet write to `bas-vent` from a host that isn't the BAS front end
      ([Detections](../reference/detections.md)).
    - No Modbus write to `plc-utilities` or `rio-utilities` from a host that isn't a known
      writer.
    - The trouble contact was active for ten minutes before the outage, in the BACnet polls of
      `bas-fuxa`. The cause was there before the effect.

    The white cell can confirm it: the ground truth lists the `gas-detection` and
    `utility-breaker` events.

??? question "Why does a ten-second outage need a reset, when run 2 needs none?"

    With a good battery, the panel rides through the 10 s until the generator carries the
    emergency panel, and nothing latches ([Utility outage](utility-outage.md)). With a dead
    one, the panel is dark for those 10 s. Its relays de-energize to trip, and the PLC latches
    the shutoff of the supply until an operator resets it
    ([CO₂ life safety](../range/co2-life-safety.md#the-detection-panels-battery)).

## Things worth knowing

- **While the battery is dead, each outage shuts off the supply again**, that of run 2 too. An
  outage that lasts longer than the fuel of the generator does it a second time, when the
  emergency panel loses its power again.
- A battery that you replace during an outage helps only after the emergency panel has power
  again and has charged it.
- `restore` repairs a failed panel, and `battery-restore` a dead battery. After `fail` and
  `battery-fail`, post both.
- Without a PLC, the simulation resets the supply by itself after ten minutes.

## Reset

The run replaces the battery and closes the breaker itself, in its `stop` stage and again in
`cleanup`, also when it fails. **It doesn't reset the supply.** Press **Reset** in the CO₂
supply panel of **Utilities**.

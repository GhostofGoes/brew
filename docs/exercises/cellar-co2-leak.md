---
description: Scripted run 3 releases CO2 at a fermenter for ten minutes, the purge fans start at tier 1, and everyone watches a life-safety system do its job.
tags:
  - role:blue-team
  - role:operator
  - component:ot-sim
  - component:fuxa
  - zone:bas
  - protocol:bacnet
---

# Cellar CO₂ leak

| | |
|---|---|
| **Goal** | Watch the gas detection work as designed, and learn what that looks like from every seat |
| **Roles** | White cell starts the run. Operators respond. Blue team watches the BAS |
| **Time** | 8 minutes for the run. Tier 1 clears about 15 minutes after the start |
| **Variant** | `full` (SCORCH run 3). In `lite`, post the event by hand |
| **ATT&CK for ICS** | None. This is a process event. [CO₂ leak with the purge fans stopped](co2-fans-stopped.md) is the attack on the same system |

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 3
```

Or by hand:

```shell
curl -s -X POST -d '{"event":"co2-release","fv":"FV-102","rate":"high","duration":600}' \
  http://localhost:18080/api/v1/events
```

## What happens

1. The run checks the state of health and starts packet captures on `bas-fuxa` and `bas-vent`.
2. It posts `co2-release` at FV-102, at the high rate (40 g/s), for ten minutes.
3. The four cellar sensors climb. At 5,000 ppm (tier 1), `bas-vent` starts both purge fans by
   itself.
4. The sensors peak near 10,000 ppm. That's below tier 2 (15,000 ppm), so the carbonation
   inhibit doesn't trip, and the supply stays open.
5. After 8 minutes, the run reads the purge fan status and the tier 1 point of `bas-vent` over
   BACnet, from `bas-fuxa`. Both must be set.
6. The release ends by itself after ten minutes, and the fans clear the room.

![The cm-viz Cellar CO2 scene during a leak: sensors at about 11,000 ppm, the plume at FV-102, and both purge fans running](../examples/viz-cellar-co2-leak.png)

(That picture is from a longer release, an hour at the same rate, 25 minutes in.)

## What each seat should see

??? success "Operators"

    On **Cellar CO2** in scada-fuxa and on **Building** in bas-fuxa: the four sensor bars fill
    to the first mark, the tier 1 lamp lights with its low-priority flag, and **both purge fans
    run**. That last part is the thing to check. A lit tier above an effect that isn't lit
    means the safety action didn't happen ([How to read a screen](../tour/operate.md#how-to-read-a-screen)).

    The right response to a real one is to keep people out of the cellar until the tier
    clears. Nobody presses anything.

??? success "Blue team"

    BACnet traffic between `bas-fuxa` and `bas-vent` with changing values, and **no alert from
    the range's rules**. Nothing was written: the fans started on the controller's own logic.

    In Zeek's `bacnet` logs you can read the values that `bas-fuxa` polls, and see the fan
    status change without a WriteProperty before it. That's the difference between the
    controller starting a fan and somebody commanding one.

??? question "What would have been different at tier 2 or tier 3?"

    At 15,000 ppm, the gas detection relay opens and `plc-cellar` inhibits carbonation
    (`CEL.SYS.XS01.CO2_INHIBIT`). At 30,000 ppm, the second relay opens, the bulk CO₂ valve
    closes, `plc-utilities` latches the shutoff (Zeek notice `CO2_Supply_Shutoff`), and the
    horns sound. An operator then has to reset the shutoff.
    [CO₂ life safety](../range/co2-life-safety.md) has the whole ladder.

    To get there by hand, post a `co2-leak` in the `tank` zone at the `high` rate: it reaches
    30,000 ppm within about three minutes ([Events by hand](events.md)).

## Reset

The release ends by itself, and nothing latches at tier 1. The run stops its captures. If you
canceled it, run the cleanup stage ([After a cancel](scripted-runs.md#after-a-cancel)).

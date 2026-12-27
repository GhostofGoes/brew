---
description: Scripted run 2 opens the utility breaker for ten minutes, the generator picks up the emergency loads, and the blue team decides whether it was an attack.
attack:
  - T1692.001
  - T0826
  - T0828
tags:
  - role:blue-team
  - role:operator
  - component:opendss
  - component:openplc
  - component:ot-sim
  - zone:derlink
  - zone:field
  - protocol:dnp3
  - protocol:modbus
---

# Utility outage

| | |
|---|---|
| **Goal** | Tell a process event from an attack: the lights went out, and nobody on the network did it |
| **Roles** | White cell starts the run. Operators ride through the outage. Blue team decides what caused it |
| **Time** | 20 minutes |
| **Variant** | `full` (SCORCH run 2). In `lite`, post the events by hand |
| **ATT&CK for ICS** | None in the run. An attacker on FIELD-PWR gets the same effect with [T1692.001](https://attack.mitre.org/techniques/T1692/001/) Unauthorized Message: Command Message (a Modbus write to the relay of the main breaker), for [T0826](https://attack.mitre.org/techniques/T0826/) Loss of Availability and [T0828](https://attack.mitre.org/techniques/T0828/) Loss of Productivity and Revenue |

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2
```

Or by hand:

```shell
api=http://localhost:18080/api/v1
curl -s -X POST -d '{"event":"utility-breaker","action":"open"}' $api/events
# ten minutes later
curl -s -X POST -d '{"event":"utility-breaker","action":"close"}' $api/events
```

## What happens

1. The run checks the state of health and starts packet captures on `rtu-der`, `plc-power`,
   and `gen-ats`.
2. It posts `utility-breaker open`. The main switchboard goes dead.
3. The generator starts, and the transfer switch moves the emergency panel EP-1 to it, after
   about 10 seconds.
4. `plc-power` sheds the large feeders: the boiler, packaging, and RTU-1.
5. After 10 minutes, the run reads the generator-running and ATS-on-emergency bits of
   `gen-ats` over Modbus, from `plc-power`. Both must be set.
6. It posts `utility-breaker close` and waits another 10 minutes.

![The cm-viz Plant power scene during the outage: the switchboard dead, the generator running, EP-1 on the generator](../examples/viz-power-outage.png)

![The Power screen during the outage, with the transfer switch on generator and the feeders open](../examples/fuxa-scenario-utility-outage-power.png)

**Nobody has to reset anything.** The CO₂ supply valve loses power for those 10 seconds and
opens again by itself, because the detection panel has a battery
([CO₂ life safety](../range/co2-life-safety.md#the-detection-panels-battery)). At the end of
the run all feeders are closed. If its shift still has bottles to fill, the packaging line
runs again within ten minutes after the utility returns.

## What the blue team should see

??? success "In Malcolm"

    Zeek's notices mark the state changes that it sees in the Modbus polls of `gen-ats` and
    `plc-power`:

    - `ATS_Transfer_To_Emergency`, then `Load_Shed_Active`.
    - Ten minutes later, `ATS_Transfer_To_Utility` and `Load_Shed_Cleared`.

    **And nothing that says who did it**, because nobody on the network did.

??? question "How do you rule out an attack?"

    The breaker that opened is the utility's, upstream of the plant. Nobody can open the
    plant's own main breaker over DNP3: `rtu-der` on DERLINK doesn't have the breakers in its
    map, and refuses the command. **But a try is an alert**, and a Modbus write on the field
    network works. So look there:

    - Suricata 9000138 and 9000139, and Zeek's `DNP3_Control_Outside_Map`: a CROB on a point
      that the utility doesn't have (any binary output of `rtu-der` but 4 and 5), from any
      host.
    - Suricata 9000130 to 9000133: a DNP3 Select or Operate from a host other than
      `utility-derms`.
    - Suricata 9000110: a Modbus write from a host that isn't a known writer.

    None of them fired. The normal DER dispatch from `utility-derms` (analog setpoints,
    9000134 to 9000136) went on until the outage, and that's the baseline.

    The white cell can confirm it: the ground truth lists the `utility-breaker` event.

??? question "What did the outage do to the rest of the plant?"

    Ask the operators. The brewhouse and the packaging line stop, because the main
    switchboard is dead. The batch engine doesn't count the time without power against a
    phase. The cellar is protected: EP-1 feeds the glycol chiller and its pumps, the cold
    room, the CO₂ detection and the purge fans, and the network racks, so they have power
    again once the generator carries it.

## Make it harder

- Send a DNP3 CROB for the plant's main breaker (binary output 0 of `rtu-der`) from a host on
  DERLINK during the outage. The gateway refuses it and nothing in the plant changes, but the
  alert fires. See whether the blue team blames the outage on it.
- Start a [CO₂ release](cellar-co2-leak.md) during the 10 seconds without EP-1.

## Reset

The run closes the breaker itself, in its `stop` stage and again in `cleanup`, also when it
fails or when you cancel it ([After a cancel](scripted-runs.md#after-a-cancel)). If you opened
the breaker by hand, post `utility-breaker close`.

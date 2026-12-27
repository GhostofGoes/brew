---
description: Scripted run 1 requests two brews and records their first half hour, so the blue team learns what a normal brew day looks like on the wire.
tags:
  - role:blue-team
  - role:operator
  - component:fuxa
  - component:openplc
  - zone:ops
  - zone:ctrl
  - protocol:opc-ua
  - protocol:modbus
---

# Baseline brew day

| | |
|---|---|
| **Goal** | Learn what normal looks like: which hosts talk, on which protocols, and which alerts fire on a quiet day |
| **Roles** | White cell starts the run. Blue team watches. Operators follow the brew |
| **Time** | 30 minutes for the run. The brews go on for about 11.5 hours |
| **Variant** | `full` (SCORCH run 1). In `lite`, post the event by hand |
| **ATT&CK for ICS** | None. This is the baseline that the other exercises are compared with |

## Start it

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 1
```

Or by hand, without the captures and the checks:

```shell
curl -s -X POST -d '{"event":"start-batch","brews":2,"batch_id":"training"}' http://localhost:18080/api/v1/events
```

## What happens

1. The run checks the state of health, and that Malcolm and Wazuh are healthy.
2. It starts packet captures on `scada-fuxa`, on both interfaces of `plc-brewhouse`, and on
   `rio-brewhouse`.
3. It posts `start-batch` with the recipe `fire-of-the-phenix`. That raises the request
   counter of the brewhouse panel, as if someone pressed the button twice.
4. The batch engine in scada-fuxa takes the request and starts the first brew: mill, then heat
   the liquor ([Brew a batch](../tour/brew.md)).
5. After 30 minutes the run checks the state of health again, withdraws those of its brews
   that haven't started, stops the captures, and exports the FUXA alarm history and an
   InfluxDB backup.

On Mondays and Wednesdays, the two brews of the run come on top of the two that the plant asks
for at 05:00.

![The Batch view with a brew running in the mill phase](../examples/fuxa-scenario-brew-day-batch.png)

## What the blue team should see

Try to answer before you open these.

??? question "Which hosts talk to plc-brewhouse, and on which protocol?"

    `scada-fuxa` (10.20.30.10) over OPC UA on port 4840, and that's all from the supervisory
    side. The batch engine writes phase and command tags there, so **OPC UA WriteRequests from
    scada-fuxa are normal.** On its field interface, `plc-brewhouse` is a Modbus master to
    `rio-brewhouse`.

??? question "Which of the range's alerts should fire?"

    None from the brew. Sids 9000141 and 9000142 fire only for an OPC UA session or write from
    a host other than scada-fuxa or the EWS.

    You'll still see firewall drops in Wazuh (`cm_firewall`, rules 100100 to 100104), twice:
    the run does a health check at its start and at its end, and the check tries every blocked
    path on purpose.

??? question "What would make this capture useful later?"

    It's the reference. Keep the pcaps of the run
    (`/phenix/images/cherrymountain-brewery/files/scorch/run-1/`) and Zeek's `opcua` and
    `modbus` logs of the half hour. When something writes to the brewhouse in another exercise,
    the question is "does this look like the batch engine?", and now you can answer it.

## Reset

The run stops its own captures and withdraws those of its brews that haven't started, also
when it fails or when you cancel it. **A brew that runs goes on**, and is finished about six
hours after its start. To end it at once, press **Abort** and then **Reset** on the Batch
view. That dumps the brew and removes all other brews from the queue.

If you started the brews by hand, take back the ones that haven't started with the
`withdraw-batch` event and the same `batch_id` ([Events by hand](events.md)).

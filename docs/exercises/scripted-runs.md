---
description: Start one of the six SCORCH runs, find its evidence, cancel and clean up a run, and end the analyst pause of the vendor-maintenance run.
tags:
  - role:range-builder
  - component:phenix
---

# Scripted runs

Scripted runs apply to `full`.

SCORCH is the part of phenix that runs a prepared scenario. A run of this range checks the
health of the range, starts packet captures, injects its events, waits, checks what happened,
and collects the evidence.

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2
```

| Run | Name | What it does | Waits |
|---:|---|---|---|
| 0 | [`vendor-maintenance`](vendor-maintenance.md) | A scripted vendor session uploads a PLC program again. The run makes sure Wazuh and Malcolm saw it, then pauses for the analyst | 8 min, then the analyst |
| 1 | [`baseline-brew-day`](baseline-brew-day.md) | Requests two brews and records their first half hour, with packet captures and exports. At its end the run withdraws those of its brews that haven't started | 30 min |
| 2 | [`utility-outage`](utility-outage.md) | Opens the utility breaker for ten minutes, and makes sure the generator carries the emergency loads | 20 min |
| 3 | [`cellar-co2-leak`](cellar-co2-leak.md) | Releases CO₂ at a fermenter, and makes sure the purge fans and the alarm operate | 8 min |
| 4 | [`packaging-shift`](packaging-shift.md) | Jams packaging machines on a degraded field network. Start it while the line runs | 45 min |
| 5 | [`detection-battery`](detection-battery.md) | Kills the battery of the CO₂ detection panel, then opens the utility breaker for a short time. The CO₂ supply shuts off, and an operator must reset it | 20 min |

The evidence of a run is in `/phenix/images/<experiment>/files/scorch/run-<N>/` on the phenix
host. The same files are in the Files tab of the experiment.

## While a run runs

The command returns only when the run is done: the time of its waits, plus the time for the
checks and the exports. The phenix server does the run, and the command only shows its
progress.

**Ctrl+C in the command cancels the run on the server.** It doesn't detach.

## After a cancel

**A run undoes its changes itself, also when it fails or when you cancel it.** Its cleanup
stage does this:

- It withdraws the brews that haven't started (run 1).
- It closes the utility breaker (runs 2 and 5).
- It gives the detection panel a new battery (run 5).
- It removes the impairment of the field network (run 4).
- It stops the packet captures.

After a cancel, phenix gives this work four minutes at most. You can't start the next run
before it's done, and a stop of the experiment waits for it.

Run the cleanup stage alone only if phenix itself stopped during one of the runs 1 to 5, or if
the page of the run shows that its cleanup failed:

```shell
docker exec -it phenix phenix experiment scorch cherrymountain-brewery --run 2 --cleanup
```

The **Cleanup** button of the run on its page in the phenix UI does the same.

What the cleanup doesn't do:

- The CO₂ release and the jams end by themselves after ten minutes at most.
- A brew of run 1 that runs already is finished, about six hours after its start. To end it
  at once, press **Abort** and then **Reset** on the Batch view. That dumps the brew and
  removes all other brews from the queue.
- Run 5 doesn't reset the CO₂ supply. An operator does
  ([A dead battery in the gas detection](detection-battery.md#reset)).
- Run 0 changes nothing that needs a cleanup, and its upload goes on to its end in the PLC.

## Ending the analyst pause

Run 0 stops at the step `analyst-review`, without a time limit. When the analyst is done, end
the pause on the phenix page:

1. Open `http://<host>:3000/scorch/cherrymountain-brewery`.
2. In the run `vendor-maintenance`, click `analyst-review`. A terminal opens. It's a shell in
   the phenix container, and you don't need it.
3. Click **Exit**. The run continues and collects its evidence.

If the button says **Close**, another user opened the terminal first, and that user must click
**Exit**. Typing `exit` in the shell where you started the run does nothing, because the
phenix server does the run and not your command.

## How a run is built

Each run is a list of SCORCH components in `scenario-full.yml`, in the stages `configure`,
`start`, `stop`, and `cleanup`:

| Component | What it does here |
|---|---|
| `soh` | Runs the state of health checks first, so a run doesn't start on a sick range |
| `cc` | Runs a command in a VM or on the host: the health of Malcolm and Wazuh, the scripted vendor session, a Modbus or BACnet read that checks the result |
| `pcap` | Captures packets on the interfaces that matter for the run, and ends its captures in `stop` and in `cleanup` |
| `plantevent` | Posts an event to the event API on `sim-ctl`. It posts only when the API reports `ok`, and waits up to a minute for that |
| `qos` | Adds delay and loss to a link (run 4), and removes them in `stop` and in `cleanup` |
| `pause` | Waits |
| `break` | Waits for a person (run 0) |

Validate the configs offline with `phenix-scorch-validate`.
[SCORCH pipelines](../range/phenix.md#scorch-pipelines) has every step of every run.

Not in the runs yet: randomized event times and magnitudes, VM and host statistics, and a
collector stage for OEE. They're on the [roadmap](../development/roadmap.md).

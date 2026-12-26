---
description: Start, hold, restart, and abort a brew with the batch engine in scada-fuxa, and what the engine does when a phase or a PLC misbehaves.
tags:
  - role:operator
  - component:fuxa
  - component:openplc
  - zone:ops
  - protocol:opc-ua
---

# Brew a batch

This page applies to `lite` and `full`.

scada-fuxa has the batch engine. It takes the brewhouse PLC through a brew, one phase after
the other, with the numbers of the recipe. The phases are mill, heat the liquor, mash in, two
mash steps, vorlauf, lauter, boil, whirlpool, knockout to a fermenter, and ready for cleaning.
(If those words mean nothing to you yet, [Brewing in ten minutes](../background/brewing.md)
has you covered.)

Open the **Batch** view and sign in as `operator`.

![The Batch view with batch FOP-0001 running in the mill phase](../examples/fuxa-scenario-brew-day-batch.png)

| Button | What it does |
|---|---|
| **Start** | Adds one brew to the queue. The brew starts when the brewhouse PLC is idle, no brewhouse vessel has an entry permit, and a fermenter is empty, cleaned, and off the CIP line |
| **Hold** | Pauses at the next safe point. The phase that runs stops its equipment and keeps the time that it served |
| **Restart** | Continues a held batch. If the brewhouse PLC restarted, it has lost the time that the phase served, and the whole phase runs again |
| **Abort** | Stops the phase, empties the queue, and ends the batch as Aborted. If the PLC doesn't answer, the batch stays Aborting until it does. What the vessels hold goes to the drain when the next brew mills. Abort also stops a phase that was started by hand, outside a batch |
| **Reset** | Acknowledges a Complete or Aborted batch, and clears the queue and the alarms of the engine. It doesn't stop a phase that runs or is held |

## Things worth knowing

- **Status** says what the batch does, or why it waits. A start that's refused stays in the
  queue and begins when the cause is gone.
- One brew takes about six hours. A brew day is two brews into one fermenter, one after the
  other: about 11.5 hours.
- **Brew days start by themselves.** At 05:00 on Mondays and Wednesdays (simulated time), the
  plant asks for two brews, as if someone pressed the request button on the brewhouse panel.
  The `start-batch` event does the same ([Events by hand](../exercises/events.md)). The first
  brew day comes 30 minutes after the range starts.
- If scada-fuxa is down, a request waits at the panel. FUXA takes the request when it's back.
  If FUXA restarts in the middle of a batch, the batch continues from where it was.
- If a phase takes too long, or a PLC stops answering, the engine holds the batch and shows an
  alarm on the view. Correct the cause, then press **Restart** or **Abort**. The time without
  power in an outage doesn't count against a phase. When a phase has stood without power for
  2 hours in all, the engine holds the batch, and **Status** says so. Judge the mash or the
  wort before you press **Restart**.
- **Don't write to the phase and command tags while a batch runs.** The engine holds the batch
  if the PLC does something that the engine didn't ask for. (Red team: yes, that's a hint.)

If a brew doesn't start, [Troubleshooting](../get-started/troubleshooting.md#a-brew-doesnt-start)
lists the causes.

![The Brewhouse screen during a brew, with the phase bar on Mill](../examples/fuxa-scenario-brew-day-brewhouse.png)

Next: [Building automation](building.md).

---
description: The exercises the range supports - six scripted SCORCH runs, events you inject by hand, and two attack walkthroughs - with the rules of play.
tags:
  - role:range-builder
  - role:red-team
  - role:blue-team
  - role:operator
---

# Exercises

The plant runs by itself: it brews on Mondays and Wednesdays, packages on weekdays, and ferments
all the time. An exercise is something that interrupts that, and somebody who has to notice.

There are three ways to interrupt it.

| Way | What it is | Variant |
|---|---|---|
| [Scripted runs](scripted-runs.md) | Six SCORCH runs that inject events, capture packets, check the result, and collect the evidence | full |
| [Events by hand](events.md) | The same events, posted to the event API with `curl`, whenever you like | lite, full |
| A red team | People with a foothold and a goal. The range gives them the attack surface, and the two walkthroughs below are a place to start | lite, full |

## The exercises

Every exercise page has the same shape: the goal, who's needed, how long it takes, the ATT&CK
for ICS techniques it involves, what happens, **what the blue team should see**, and how to
reset. The answers are collapsed, so a trainee can read the page without spoilers.

| Exercise | Kind | What it trains | Time |
|---|---|---|---|
| [Baseline brew day](baseline-brew-day.md) | Scripted run 1 | What normal looks like, in packets and alerts | 30 min |
| [Vendor maintenance](vendor-maintenance.md) | Scripted run 0 | Following a legitimate vendor session from the tunnel to a PLC change | 8 min, then the analyst |
| [Utility outage](utility-outage.md) | Scripted run 2 | Telling a process event from an attack | 20 min |
| [Cellar CO₂ leak](cellar-co2-leak.md) | Scripted run 3 | A life-safety system doing its job | 8 min |
| [Packaging shift](packaging-shift.md) | Scripted run 4 | A degraded field network under a running line | 45 min |
| [A dead battery in the gas detection](detection-battery.md) | Scripted run 5 | The reset of the CO₂ supply, and a lamp that has no alarm | 20 min |
| [CO₂ leak with the purge fans stopped](co2-fans-stopped.md) | Attack walkthrough | Defeating a safety function from a trusted host | Open |
| [Rogue Modbus master](rogue-modbus-master.md) | Attack walkthrough | A new host on a field network that fights the PLC | Open |

**None of the scripted runs emulates an attacker.** They inject operational events and one
honest vendor session. That's on purpose: a blue team that has never seen the plant's normal
bad days can't tell them from an attack. The two walkthroughs describe attacks that a person
carries out by hand, and nothing in the range automates them.

And the usual honest note: none of the runs has run on a real range yet
([Known limits](../known-limits.md)). The pieces are tested offline, and the first boot will
teach us things.

## The teams

| Team | Sits at | Sees |
|---|---|---|
| White cell | The phenix page, cm-viz, the event API, the ground-truth Grafana | Everything, including what really happens in the plant |
| Operators | scada-fuxa, bas-fuxa, the HMI stations | What the control system reports |
| Blue team | `soc-analyst`, `soc-purple`, Malcolm, Wazuh | Packets on the mirrored VLANs, and logs |
| Red team | Wherever the scenario puts them: `vendor-ws`, `corp-ws`, the EWS | What they can reach |

After an exercise, compare what happened (cm-viz, ground truth) with what the trainees saw
(FUXA, Malcolm, Wazuh). The gap between the two is the debrief.

## Rules of play

**The simulation network (MGMT), the VM consoles, and the phenix host are out of bounds for
players.** They're the scaffolding of the range, not a part of the brewery.

Anyone who can reach the phenix host can reach every forward, the event API included. Keep the
host on a network that you trust.

## ATT&CK for ICS

The technique ids on these pages are from MITRE ATT&CK for ICS, version 20.2. That version
renumbered a few well-known techniques: "Unauthorized Command Message" (formerly T0855) is now
T1692.001, for one. © The MITRE Corporation. ATT&CK is reproduced and distributed with the
permission of The MITRE Corporation.

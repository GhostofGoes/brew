---
description: How the five PLC programs rate against the Top 20 Secure PLC Coding Practices - what's in good shape, what the review got fixed, and what's still open.
tags:
  - role:red-team
  - role:blue-team
  - role:developer
  - component:openplc
  - zone:ctrl
---

# PLC secure coding

In November 2026 the five PLC programs were reviewed against the
[Top 20 Secure PLC Coding Practices](https://plc-security.com/content/Top_20_Secure_PLC_Coding_Practices_V1.0.pdf)
(version 1.0). The reviewer was an AI agent that read the practices, compiled every program,
and ran it. **Nobody has checked its findings one by one**, except the ones that were
reproduced and fixed.

The short version: **the programs are decent operational logic with no security layer on
top.** That's a fair description of a lot of real plants, and it's a feature of a range as
long as you know it. Red team: this page is a map. Blue team: this page is what your
detections have to cover, because the PLCs won't.

[The full review](../archive/plc-secure-coding-review.md) is in the Archive, with every
finding and its evidence.

## The ratings

BH is `plc-brewhouse`, CEL is `plc-cellar` in `full` and `lite`, CI is `plc-cellar` in `ci`,
PKG is `plc-packaging`, UTL is `plc-utilities`, and PWR is `plc-power`. These are the ratings
**as the reviewer gave them, before the fixes below.**

| # | Practice | BH | CEL | CI | PKG | UTL | PWR |
|---|---|---|---|---|---|---|---|
| 1 | Modularize PLC code | Partly | Partly | Partly | Not met | Not met | Not met |
| 2 | Track operating modes | Partly | Not met | Not met | Not met | Not met | Not met |
| 3 | Leave operational logic in the PLC | Partly | Met | Met | Met | Met | Met |
| 4 | PLC flags as integrity checks | Not met | Not met | Not met | Not met | Not met | Not met |
| 5 | Integrity checks for PLC code | Partly | Partly | Partly | Partly | Partly | Partly |
| 6 | Validate timers and counters | Partly | Partly | N/A | Met | Met | Met |
| 7 | Validate and alert on paired I/O | Not met | Not met | Not met | Partly | Partly | Not met |
| 8 | Validate HMI inputs in the PLC | Partly | Met | Met | Met | Partly | Met |
| 9 | Validate indirections | Partly | Met | N/A | N/A | Met | N/A |
| 10 | Designated register blocks | Partly | Not met | Not met | Not met | Not met | Not met |
| 11 | Instrument for plausibility checks | Partly | Not met | Not met | Not met | Not met | Partly |
| 12 | Validate inputs by physical plausibility | Partly | Partly | Partly | Partly | Partly | Partly |
| 13 | Disable unneeded ports and protocols | Partly (+Deliberate) | Partly | Partly | Partly | Partly | Partly |
| 14 | Restrict third-party data interfaces | Partly (+Deliberate) | Partly | Partly | Partly | Partly | Partly |
| 15 | Safe process state after a restart | Partly | Partly | Partly | Partly | Partly | Partly |
| 16 | Cycle times, trended on the HMI | Not met | Not met | Not met | Not met | Not met | Not met |
| 17 | Uptime, trended on the HMI | Not met | Not met | Not met | Not met | Not met | Not met |
| 18 | Hard stops, trended on the HMI | Not met | Not met | Not met | Not met | Not met | Not met |
| 19 | Memory use, trended on the HMI | Not met | Not met | Not met | Not met | Not met | Not met |
| 20 | Trap false negatives and positives | Partly | Partly | Not met | Not met | Not met | Not met |

## What's in good shape

- **One alarm block.** Every alarm is generated from `alarms.json`, so the PLC and FUXA can't
  drift apart. FUXA's alarms watch the PLC's bit, not a threshold of their own.
- **Range-limited setpoints.** Every setpoint a host can write is limited in the PLC, to the
  HMI's range or narrower.
- **Restart behavior somebody thought about.** Brewhouse outputs default off each scan. The
  cellar's profile works out each fermenter's stage again. A lost cellar peer reads 0, so CIP
  fails safe.
- **plc-power doesn't trust its clock blindly.** It checks range, step size, staleness, and
  jumps. It's the best example in the repository of practices 11 and 12.
- **Minimal plugins.** Each program's ZIP carries only the protocols its PLC needs.
- **The firewall does its part.** Each PLC is reachable only on its own protocol port, from
  SCADA and the EWS only, and [netcheck](../development/testing.md) proves it.

## What the review got fixed

The review went looking for security practice and found plain defects on the way. Those are
fixed, each with a test that runs the compiled program and fails on the old one.

| What was wrong | Now |
|---|---|
| **A PLC restart quietly removed the confined-space lockout and the CO₂ shutoff latch**, and one write cleared either (F1) | Both are retained over a restart. The tags you can write are copies of the latch, so a write to one doesn't clear it |
| **A stopped PLC writes 0 to every output** (F2, confirmed on OpenPLC v4.3.2). For the cellar that vented every sealed fermenter, and for power it opened the main breaker | A spunding setpoint of 0 now shuts the valve. plc-power's outputs are trip commands, so 0 does nothing |
| A CIP wash with no return flow restarted its pumps every 30 seconds, forever, with no alarm (F3) | The lost flow latches an alarm, and the pumps stay off until an operator acts |
| The mash deviation alarm couldn't fire on a mash that was too cold (F5) | It's also enabled once a mash step has run 15 minutes |
| One scan of 0 from a density meter made a fermenter "empty" (F6, part) | A reading must hold for 60 seconds |
| Seven setpoints had a wider range on the HMI than in the PLC, so the PLC changed an operator's entry without a word (F7, part) | The tag's range is the PLC's limit |
| The packaging line's shift counts wrapped after about four shifts | The program counts what each machine added since the last scan |

The archived review has the full list, with the tests.

## What's still open

**None of this is fixed, and it's on purpose that you know.** Bringing the programs in line
with the practices is [on the roadmap](../development/roadmap.md#plc-programs-that-follow-the-top-20-secure-plc-coding-practices),
evaluated and not scheduled.

- **Brewhouse phases that wait on a process value have no timeout in the PLC** (F4). The
  timeouts, and the knockout permissive, live in the FUXA batch engine's script.
- **No program checks an input for plausibility**, and about 90 instrumented inputs are never
  read (F6).
- **Writes are limited to instrument ranges, not process ranges**, and an out-of-range write
  is clamped silently (F7).
- **Critical and high alarms can be missed, and nothing traps a falsified alarm bit** (F8).
- **Nothing monitors the PLCs themselves** (F9, practices 16 to 19). No cycle time, uptime,
  restart, stop, or memory data reaches the HMI.
- **No program tracks operating modes or uses integrity flags** (practices 2 and 4).

## Weak on purpose

These were decisions, not oversights. [Risks](risks.md#decided-on-purpose) has the reasons.

- An anonymous OPC UA session on `plc-brewhouse` gets the operator role. Any host that reaches
  port 4840 can write the brewhouse's 10 read-write tags.
- The confined-space lockout lives in the PLC. A stopped PLC, or a write straight to the
  remote I/O, bypasses it.
- A Modbus or S7 write from a host other than `scada-fuxa` or the EWS is a *detection* use
  case. Nothing prevents it at the PLC.
- Clearing a permit unlocks an occupied vessel. Suricata and Zeek detect the write.

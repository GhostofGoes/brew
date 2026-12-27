---
description: Material cut from the rewritten documentation and kept in its original words - decision history, status logs, and evidence that no current page needs.
---

# Archive

When this documentation was rewritten in December 2026, some of the original material didn't
make it into the new pages: status tables, the evidence behind a decision, detail that only
mattered while the thing was being built. Nothing was thrown away. It's here.

**These pages are frozen.** They keep their original wording, they aren't maintained, and a
fact in them can be out of date. Each one has an "archived" badge, and each says which current
page replaced it.

| Page | What it was | Now see |
|---|---|---|
| [Implementation status](implementation-status.md) | The phase-by-phase status table, each phase's scope and exit criteria, and the spike results | [Roadmap](../development/roadmap.md), [Known limits](../known-limits.md) |
| [Risk register](risk-register.md) | The original risk table, row by row with its evidence | [Risks and open questions](../range/risks.md) |
| [Simulation validation](simulation-validation.md) | What each federate implements, and how each model was validated offline | [Simulation](../range/simulation.md), [Models](../reference/models.md) |
| [Electrical detail](electrical-detail.md) | The load table with its code notes, the tariff's derivation, and the DER link detail | [Power](../range/power.md) |
| [Verification evidence](verification-evidence.md) | Spike traces and test evidence behind the monitoring, network, and control designs | [Monitoring](../range/monitoring.md), [Network](../range/network.md), [Control](../range/control.md) |
| [PLC secure coding review](plc-secure-coding-review.md) | The full review of the PLC programs against the Top 20 Secure PLC Coding Practices | [PLC secure coding](../range/plc-security.md) |

## The original documents

The five documents the site was written from are kept whole and untouched in the repository's
[`legacy/`](https://github.com/GhostofGoes/brew/tree/main/legacy) folder: the README, the user
guide, the design document, the future-work list, and the PLC review. They're outside this
site, so the search doesn't find them.

A comment in the code that says "DESIGN.md §12.3" means a section of `legacy/DESIGN.md`. The
[design-section map](../development/design-map.md) says which page that section became.

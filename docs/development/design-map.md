---
description: Where each numbered section of the original DESIGN.md went on this site, for anyone following a section reference in a code comment.
tags:
  - role:developer
---

# Design-section map

The range used to have one design document, `docs/DESIGN.md`, with numbered sections. **Over
500 comments in the code still cite those numbers**, like `DESIGN.md 10.3`, and they're staying
that way. So when you hit one, look the number up here.

The original, with its numbers, is in
[`legacy/DESIGN.md`](https://github.com/GhostofGoes/brew/blob/main/legacy/DESIGN.md). It's
frozen: when it and this site disagree, the site is right.

| Section | Original title | Now on |
|---|---|---|
| - | Status | [Known limits](../known-limits.md) |
| 1 | Summary | [The range](../range/index.md) |
| 2 | Goals and non-goals | [Goals and non-goals](../range/goals.md) |
| 3 | The plant | [Process design](../range/process.md#the-site) |
| 3.1 | &nbsp;&nbsp;&nbsp;Site and capacity | [Process design](../range/process.md#the-site) |
| 3.2 | &nbsp;&nbsp;&nbsp;"Fire of the Phenix" (notional recipe) | [Process design](../range/process.md#the-recipe) |
| 4 | Brewery primer and glossary | [Brewing primer](../background/brewing.md) |
| 5 | How real breweries are automated | [How breweries are automated](../background/automation.md) |
| 5.1 | &nbsp;&nbsp;&nbsp;Architecture patterns | [How breweries are automated](../background/automation.md#architecture-patterns) |
| 5.2 | &nbsp;&nbsp;&nbsp;Standards applied | [How breweries are automated](../background/automation.md#the-standards) |
| 5.3 | &nbsp;&nbsp;&nbsp;Best practices encoded | [How breweries are automated](../background/automation.md#practices-the-range-encodes) |
| 5.4 | &nbsp;&nbsp;&nbsp;Energy benchmarks (used to check the loads) | [How breweries are automated](../background/automation.md#energy-benchmarks) |
| 5.5 | &nbsp;&nbsp;&nbsp;Threat context | [Threat context](../background/threat-context.md) |
| 6 | Process design | [Process design](../range/process.md) |
| 6.1 | &nbsp;&nbsp;&nbsp;ISA-88 physical model | [Process design](../range/process.md#the-physical-model) |
| 6.2 | &nbsp;&nbsp;&nbsp;Process flow | [Process design](../range/process.md#process-flow) |
| 6.3 | &nbsp;&nbsp;&nbsp;Areas, equipment, and control strategies | [Process design](../range/process.md#brewhouse) |
| 6.4 | &nbsp;&nbsp;&nbsp;Tag naming and I/O summary | [Process design](../range/process.md#tag-names) |
| 6.5 | &nbsp;&nbsp;&nbsp;Alarm philosophy (ISA-18.2) | [Process design](../range/process.md#alarms) |
| 6.6 | &nbsp;&nbsp;&nbsp;Cross-system interactions | [Process design](../range/process.md#how-the-areas-affect-each-other) |
| 6.7 | &nbsp;&nbsp;&nbsp;Cellar CO2 life-safety interlock | [CO₂ life safety](../range/co2-life-safety.md) |
| 6.8 | &nbsp;&nbsp;&nbsp;Confined-space entry lockout | [Confined-space entry](../range/confined-space.md) |
| 7 | Electrical distribution and energy | [Electrical and energy](../range/power.md) |
| 7.1 | &nbsp;&nbsp;&nbsp;One-line | [Electrical and energy](../range/power.md) |
| 7.2 | &nbsp;&nbsp;&nbsp;Loads (notional, checked against §5.4) | [Electrical and energy](../range/power.md) |
| 7.3 | &nbsp;&nbsp;&nbsp;Power control (`plc-power`) | [Electrical and energy](../range/power.md) |
| 7.4 | &nbsp;&nbsp;&nbsp;Utility tariff from public rates | [Electrical and energy](../range/power.md) |
| 7.5 | &nbsp;&nbsp;&nbsp;Utility DER link | [Electrical and energy](../range/power.md) |
| 8 | Building automation | [Building automation](../range/building.md) |
| 8.1 | &nbsp;&nbsp;&nbsp;Spaces, equipment, and BACnet devices | [Building automation](../range/building.md) |
| 8.2 | &nbsp;&nbsp;&nbsp;What building modeling looks like (plain terms) | [Building automation](../range/building.md) |
| 8.3 | &nbsp;&nbsp;&nbsp;Recommendation | [Building automation](../range/building.md) |
| 9 | Simulation and co-simulation | [Simulation](../range/simulation.md) |
| 9.1 | &nbsp;&nbsp;&nbsp;Architecture | [Simulation](../range/simulation.md) |
| 9.2 | &nbsp;&nbsp;&nbsp;Federates | [Simulation](../range/simulation.md) |
| 9.3 | &nbsp;&nbsp;&nbsp;Models | [Model equations](../reference/models.md) |
| 9.4 | &nbsp;&nbsp;&nbsp;Time and initial state | [Simulation](../range/simulation.md) |
| 9.5 | &nbsp;&nbsp;&nbsp;Scenario events and ground truth | [Simulation](../range/simulation.md#the-event-api) |
| 9.6 | &nbsp;&nbsp;&nbsp;Implementation status and validation | [Simulation: implementation status and validation (original)](../archive/simulation-validation.md) |
| 10 | Network architecture | [Network](../range/network.md) |
| 10.1 | &nbsp;&nbsp;&nbsp;Zones and conduits (Purdue model / ISA/IEC 62443) | [Network](../range/network.md) |
| 10.2 | &nbsp;&nbsp;&nbsp;VLAN and IP plan | [Network](../range/network.md) |
| 10.3 | &nbsp;&nbsp;&nbsp;Conduit matrix (default deny, stateful, logged) | [Network](../range/network.md#the-conduit-matrix) |
| 10.4 | &nbsp;&nbsp;&nbsp;Protocol map | [Network](../range/network.md) |
| 11 | Node inventory and resources | [Nodes](../reference/nodes/index.md) |
| 12 | Control system design | [Control system](../range/control.md) |
| 12.1 | &nbsp;&nbsp;&nbsp;OpenPLC (v4 runtime, v3 fallback) | [Control system](../range/control.md) |
| 12.2 | &nbsp;&nbsp;&nbsp;FUXA (two instances) | [Control system](../range/control.md) |
| 12.3 | &nbsp;&nbsp;&nbsp;ot-sim field devices | [Control system](../range/control.md) |
| 12.4 | &nbsp;&nbsp;&nbsp;Historian and engineering workstation | [Control system](../range/control.md) |
| 12.5 | &nbsp;&nbsp;&nbsp;Addressing conventions (high off-by-one risk) | [Control system](../range/control.md#addressing-conventions) |
| 12.6 | &nbsp;&nbsp;&nbsp;Plant tag database | [Control system](../range/control.md) |
| 13 | Vendor remote access | [Vendor remote access](../range/vendor-access.md) |
| 14 | Blue-team monitoring | [Monitoring](../range/monitoring.md) |
| 15 | phenix integration | [phenix integration](../range/phenix.md) |
| 15.1 | &nbsp;&nbsp;&nbsp;Directory layout (`phenix workflow apply`) | [phenix integration](../range/phenix.md#the-topology-directory) |
| 15.2 | &nbsp;&nbsp;&nbsp;Apps | [phenix integration](../range/phenix.md#apps) |
| 15.3 | &nbsp;&nbsp;&nbsp;Topology modules and variants | [phenix integration](../range/phenix.md#variants) |
| 15.4 | &nbsp;&nbsp;&nbsp;State of health | [phenix integration](../range/phenix.md#state-of-health) |
| 15.5 | &nbsp;&nbsp;&nbsp;Packet capture strategy | [phenix integration](../range/phenix.md#packet-capture) |
| 15.6 | &nbsp;&nbsp;&nbsp;SCORCH pipelines | [phenix integration](../range/phenix.md#scorch-pipelines) |
| 15.7 | &nbsp;&nbsp;&nbsp;Images | [Images](../reference/images.md) |
| 15.8 | &nbsp;&nbsp;&nbsp;Builder package | [Roadmap](../development/roadmap.md) |
| 15.9 | &nbsp;&nbsp;&nbsp;Operations | [Operations](../range/operations.md) |
| 15.10 | &nbsp;&nbsp;&nbsp;White-cell 3D view (cm-viz) | [The 3D view (cm-viz)](../range/cm-viz.md) |
| 15.11 | &nbsp;&nbsp;&nbsp;Brand | [Brand](../development/brand.md) |
| 16 | New and extended software | [What the range adds](../development/software.md) |
| 17 | Testing and validation | [How it's tested](../development/testing.md) |
| 18 | Implementation roadmap | [Roadmap](../development/roadmap.md) |
| - | &nbsp;&nbsp;&nbsp;Future work | [Roadmap](../development/roadmap.md) |
| 18A | Regulatory and standards context | [Standards and regulations](../range/standards.md) |
| 18A.1 | &nbsp;&nbsp;&nbsp;Alcohol: TTB and Colorado | [Standards and regulations](../range/standards.md#alcohol) |
| 18A.2 | &nbsp;&nbsp;&nbsp;Food safety: FDA and Colorado | [Standards and regulations](../range/standards.md#food-safety) |
| 18A.3 | &nbsp;&nbsp;&nbsp;Life safety, fire, and equipment | [Standards and regulations](../range/standards.md#life-safety-fire-and-equipment) |
| 18A.4 | &nbsp;&nbsp;&nbsp;Environment | [Standards and regulations](../range/standards.md#environment) |
| 18A.5 | &nbsp;&nbsp;&nbsp;Electrical, DER, and energy | [Standards and regulations](../range/standards.md#electrical-der-and-energy) |
| 18A.6 | &nbsp;&nbsp;&nbsp;Building automation | [Standards and regulations](../range/standards.md#building-automation) |
| 18A.7 | &nbsp;&nbsp;&nbsp;ICS cybersecurity | [Standards and regulations](../range/standards.md#ics-cybersecurity) |
| 18A.8 | &nbsp;&nbsp;&nbsp;Industry practice | [Standards and regulations](../range/standards.md#industry-practice) |
| 18A.9 | &nbsp;&nbsp;&nbsp;Gaps found in this review and what was done | [Standards and regulations](../range/standards.md#gaps-the-review-found) |
| 19 | Risks and open questions | [Risks and open questions](../range/risks.md) |
| 20 | Licensing | [Licensing](../range/licensing.md) |
| 21 | References | [Sources](../reference/sources.md) |
| 21.1 | &nbsp;&nbsp;&nbsp;Open data | [Sources](../reference/sources.md#open-data) |
| 21.2 | &nbsp;&nbsp;&nbsp;Papers and technical sources (models) | [Sources](../reference/sources.md#papers-and-technical-sources-models) |
| 21.3 | &nbsp;&nbsp;&nbsp;Standards, regulations, and safety guidance | [Sources](../reference/sources.md#standards-regulations-and-safety-guidance) |
| 21.4 | &nbsp;&nbsp;&nbsp;Brewery automation case studies and practice | [Sources](../reference/sources.md#brewery-automation-case-studies-and-practice) |
| 21.5 | &nbsp;&nbsp;&nbsp;Software and platforms | [Sources](../reference/sources.md#software-and-platforms) |
| 21.6 | &nbsp;&nbsp;&nbsp;Prior art (ICS ranges and testbeds) | [Sources](../reference/sources.md#prior-art-ics-ranges-and-testbeds) |
| 21.7 | &nbsp;&nbsp;&nbsp;Threat context (brewery cyber incidents) | [Sources](../reference/sources.md#threat-context-brewery-cyber-incidents) |

## What didn't move as-is

Some of the old document was a record of how the range got built, not a description of it.
That's in [the Archive](../archive/index.md), in its original wording:

| From | Now on |
|---|---|
| Status, and the build log of section 18 | [Implementation status](../archive/implementation-status.md) |
| Section 9.6, the validation tables | [Simulation validation](../archive/simulation-validation.md) |
| Section 19, the full register | [Risk register](../archive/risk-register.md) |
| The feeder and DER detail of section 7 | [Electrical detail](../archive/electrical-detail.md) |
| Evidence from the test runs | [Verification evidence](../archive/verification-evidence.md) |

---
description: For people who change the range - how to contribute, where things are, how to regenerate and test, what CI runs, and what's planned next.
tags:
  - role:developer
---

# Development

This section is for changing the range, not running it.

**The one rule that'll save you the most time:** almost everything is generated from
`topology/plant/plant.yaml`. If you're about to edit a file under `generated/`, a FUXA project,
a PLC ZIP, or a block between `sync:begin` and `sync:end` markers, stop. Change the model and
[regenerate](regenerate.md). [The multi-site fleet](../multisite/index.md) adds two sources,
`topology/plant/sites.yaml` and `topology/wan/wan.yaml`, and the same rule.

| Page | What's in it |
|---|---|
| [Contributing](contributing.md) | Branches, commits, pull requests, and the repositories the range depends on |
| [Repository layout](layout.md) | What each directory holds |
| [Regenerate and test](regenerate.md) | The commands to run after a change, in order |
| [How it's tested](testing.md) | What each test suite proves, and what none of them can |
| [CI](ci.md) | The workflows, what triggers each, and the hooks |
| [What the range adds](software.md) | The software written for the range, and the upstream changes it's waiting on |
| [Brand](brand.md) | The mark, the colors, and the rules for using them |
| [Docs site](docs.md) | How this site is built, checked, and written |
| [For AI agents](agents.md) | How to point a coding agent at the range |
| [Design-section map](design-map.md) | Where each section of the old DESIGN.md went, and what `PLANS.md 4.6` in a comment means |
| [Roadmap](roadmap.md) | Everything planned and not done |
| [Not merged yet](unmerged/index.md) | Features that live on open pull requests |

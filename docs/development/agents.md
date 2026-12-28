---
description: How to point an AI coding agent at the range - the llms.txt files this site publishes, what AGENTS.md covers, and the rules an agent must not break.
tags:
  - role:developer
---

# For AI agents

A lot of this range was built with AI coding agents, and it's set up so one can be useful
quickly. If you're pointing an agent at it, this page is the two-minute version. If you *are*
an agent: hello, and read `AGENTS.md` first.

## Reading the docs

This site publishes two plain-text files for a model to read:

| File | What it is |
|---|---|
| [`llms.txt`](../llms.txt) | An index: every page, with its description and a link |
| [`llms-full.txt`](../llms-full.txt) | The whole site as one Markdown file |

Give an agent `llms.txt` when it can fetch pages itself, and `llms-full.txt` when you want
everything in context at once (it's big).

**The offline copy has both too**, so this works on a network with no internet.

## Working in the repository

[`AGENTS.md`](https://github.com/GhostofGoes/brew/blob/main/AGENTS.md) at the repository root
is the instruction file. Most coding agents read it by themselves. It covers what the
directories are, how to run the checks on Linux, macOS, and Windows, and the dev container.

The rules that matter most:

1. **Don't edit a generated file.** Change `topology/plant/plant.yaml` (for the fleet also
   `sites.yaml` beside it, and `topology/wan/wan.yaml`) or the generator, and
   [regenerate](regenerate.md). A check fails on a hand-edited copy.
2. **Don't skip a hook.** If a tool is missing, run the hook in the dev container. If a pin is
   stale, say so.
3. **Separate commits** for the change, the generated files, and the docs.
4. **A PLC program's ZIP must be a fresh build of its source**, so a change to a `.st` file
   means a rebuild, even for a comment.
5. **Don't "fix" a weakness that's there on purpose.** [Risks](../range/risks.md#decided-on-purpose)
   lists them. Weak credentials on a practice network are the point.
6. **Add a line to `CHANGELOG.md`** for a change a user would notice.
7. **Say what you didn't run.** Nothing here has booted on a phenix host, and a summary that
   says "tested" when it means "the unit tests pass" does real damage.

## Writing docs

An agent that edits this site must follow [the docs rules](docs.md): the voice, the front
matter, and the checks. The short version is that the build refuses a page that names a host,
address, or tag the model doesn't have, so an agent can't invent one and get it merged. The
Archive and [the plan of the fleet](docs.md#the-plan-of-the-fleet) keep their own wording.

**"I" on this site is Chris.** An agent doesn't get to have opinions in his voice: if you add
an "I" sentence, list it in the pull request so he can check that he agrees with himself.

## Where an agent should look first

| To learn | Read |
|---|---|
| What the range is | [The range](../range/index.md) |
| What every directory holds | [Repository layout](layout.md) |
| The commands, in order | [Regenerate and test](regenerate.md) |
| What a code comment's `DESIGN.md 10.3` or `PLANS.md 4.6` means | [Design-section map](design-map.md) |
| What the fleet is, and which of its parts exist | [The multi-site fleet](../multisite/index.md) |
| What's planned and not done | [Roadmap](roadmap.md) |
| What doesn't work | [Known limits](../known-limits.md) |

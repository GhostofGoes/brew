---
description: How this site is built and checked, how to preview a change, and the rules for writing a page - voice, front matter, tags, and what the build refuses.
tags:
  - role:developer
---

# Docs site

This site is built by [Zensical](https://zensical.org/) from the Markdown in `docs/`, plus
tables that a script generates from the plant model at build time. GitHub Actions builds it
and GitHub Pages hosts it. There's no `gh-pages` branch.

## Preview a change

```shell
python -m venv .venv && . .venv/bin/activate
pip install -r tools/docs/requirements.txt
python tools/docs/build.py serve          # live preview on http://localhost:8000
python tools/docs/build.py build --strict # what CI runs
```

Or `make docs` and `make docs-serve`, which do the same.

The optimize plugin needs `pngquant` (`apt-get install pngquant`).

**Use `tools/docs/build.py`, not `zensical` directly.** The script does what Zensical can't
yet: it generates the reference tables, stages the brand files and Mermaid, runs the page
checks, and stamps the build with its commit and date.

## Where things are

| Path | What |
|---|---|
| `zensical.toml` | The site's configuration and navigation |
| `docs/` | The pages |
| `docs/archive/` | Original documents, kept in their original wording |
| `docs/multisite/PLANS.md`, `REGIONS.md` | [The plan of the fleet](#the-plan-of-the-fleet) and the research behind it, in their own wording |
| `tools/docs/build.py` | The build |
| `tools/docs/gen_reference.py` | Writes the tables of variants, nodes, networks, images, tags, alarms, and registers into `.cache/docs/generated/`, and those of the fleet's sites and WAN |
| `tools/docs/gen_pages.py` | Writes a page for each node, the network diagrams, the detection tables, the ATT&CK matrix, the glossary table, and the CSV and JSON downloads. For each site of the fleet, it draws the whole network and writes the node table |
| `tools/docs/check_pages.py` | The page check, which also runs the fact check and the name check of `check_facts.py` |
| `tools/docs/tests/` | The tests of all of the above (the `cm-docs-tests` hook) |
| `tools/docs/includes/glossary.md` | The glossary. One source for the tooltips and [the glossary page](../reference/glossary.md) |
| `tools/docs/exceptions.toml` | The tracked exceptions of the fact check |
| `tools/docs/overrides/` | The theme overrides |
| `docs/javascripts/diagram-zoom.js` | The "Enlarge diagram" button and the viewer that it opens |
| `docs/javascripts/reading.js` | Marks the side of a table that has more to scroll to, and keeps a short name in the text on one line |
| `legacy/` | The pre-site README, user guide, and design document. Frozen |

## Generated content

**Nothing generated is committed.** Tables of nodes, networks, images, tags, alarms, registers,
and detections come from `topology/plant/plant.yaml`, the scenario files, and the rule files
when the site builds. A page pulls one in with a snippet:

```markdown
;--8<-- "nodes-full.md"
```

So a table can't go stale, and you never edit one. If a table is wrong, the model is wrong or
the generator is.

## What the build refuses

`check_pages.py` fails the build when:

- a page has no `description`, or one outside 50 to 160 characters (it's the search result and
  the social card, so it's worth a real sentence)
- a page doesn't start with exactly one H1
- a tag isn't `family:value` with a known family (`role`, `component`, `zone`, `protocol`) and
  value
- an image has no alt text
- a page isn't in the navigation, or the navigation names a page that doesn't exist
- a link points at a page or a heading that doesn't exist
- an exercise page names an ATT&CK for ICS technique that isn't in the current matrix
- **a page names a host, address, VLAN, image, or tag that the model doesn't have** (the fact
  check)
- **a name is spelled wrong** (the name check): it's `CherryMountain`, `phenix`, `minimega`,
  `FUXA`, `OpenPLC`, `ot-sim`

### When the fact check is wrong

Sometimes a page has to name something the model doesn't have: an example address, a host
from a feature that isn't merged, a tag from a real vendor's manual. Add it to
`tools/docs/exceptions.toml`, with the page and a reason:

```toml
[[exception]]
value = "soc-ir"
page = "development/roadmap.md"
reason = "An optional incident-response VM on the roadmap. No topology has it yet."
```

Leave `page` out only when the value is right on every page (`ot-sim` looks like a host name
and isn't one). **An exception that no page uses anymore fails the build too**, and so does
one without a reason, so the list can't rot.

The fact check reads hosts only in code font, so write a host name in backticks. It doesn't
read `archive/` (frozen), `development/unmerged/` (it only knows `main`), or the plan of the
fleet, `multisite/PLANS.md` and `multisite/REGIONS.md` (it names what isn't built yet). The
other pages in `multisite/` are checked like any page.

## Writing a page

### Voice

Write like you're explaining it to a colleague who's good at their job and new to this range.

- **Use contractions.** It's, don't, you'll.
- **"I" is Chris.** Use it only for an opinion or an honest limit ("I'd start with `lite`").
  Never for a procedure.
- **Be straight about what doesn't work.** If it hasn't been run, say so, on the page where
  the reader needs to know.
- **Bold the one thing not to miss.** One per section, not five.
- Asides and dry humor are fine, outside of procedures and warnings.
- Short sentences, active voice. In a step, put the condition before the command.
- US English.
- **Commands, addresses, and numbers are facts.** Don't round them, and don't reword a
  command.

### Who's reading

Somebody who knows emulation, phenix, minimega, networking, and security, and has a decent
grip on OT. They may know nothing about breweries, or about a component like Malcolm.

So **don't explain a VLAN or the Purdue model in the main text.** Link to
[Background](../background/index.md) for a component or a brewing term, and let the glossary
tooltips carry the abbreviations.

### Front matter

```yaml
---
description: One or two sentences, 50 to 160 characters.
tags:
  - role:blue-team
  - component:malcolm
  - zone:soc
  - protocol:modbus
---
```

`status: new`, `status: unmerged`, or `status: archived` puts a badge on the page. A folder's
`meta.yml` sets it for every page in the folder.

### Exercise pages

Use the template the other exercise pages use: goal, roles, time, variant, techniques, what
red does, what blue sees, reset, and the answers collapsed at the end. The `attack:` list in
the front matter feeds [the coverage matrix](../exercises/attack-coverage.md).

### Variant tabs

When something differs by variant, use linked tabs, so a reader picks `ci`, `ferrofire`, `lite`,
or `full` once and every page follows:

```markdown
=== "full"

    44 hosts.

=== "lite"

    37 hosts.
```

### Move or rename a page

Add the old path to `[project.plugins.redirects.redirect_maps]` in `zensical.toml`, so a link
somebody saved still works. Then fix the navigation and the links: the build tells you which.

### Pictures and diagrams

You don't do anything for either. A click on a picture opens it in a viewer, with the other
pictures of the page a swipe away. Every diagram gets an **Enlarge diagram** button, which
opens it over the whole window: the buttons, ++plus++, ++minus++, and ++ctrl++ with the wheel
zoom, a drag moves it, ++0++ fits it, and ++esc++ closes it. A node that links to a page still
does.

**Draw a diagram narrow.** The text column is about 690 px wide, and a wider diagram shrinks to fit,
its text included. On the fleet's architecture page and site pages, dashed means planned.

## The Archive

Pages under `docs/archive/` are the original wording of things that are history: decision
logs, status reports, evidence. **Don't rewrite them.** Fix a broken link, and that's it.

## The plan of the fleet

[`PLANS.md`](../multisite/PLANS.md) and [`REGIONS.md`](../multisite/REGIONS.md) in
`docs/multisite/` are working documents: the options, the decisions, what each spike found, and
the research on the four places. **They keep their own wording, and the fact check skips them.**
So:

- Don't rewrite them in the voice of the site. Change one when the plan changes or a stage is
  done.
- Keep the section numbers. Comments in the code cite them, as in `PLANS.md 4.6`
  ([Design-section map](design-map.md#the-plan-of-the-fleet)).
- Check the hosts and the addresses in them yourself. No tool does. The name check and the link
  check still read both.
- Put what a reader needs to know or to run on [the other pages of the
  fleet](../multisite/index.md), where the checks apply.

## The changelog

`CHANGELOG.md` at the repository root is hand-written, by month, and shown on the site as
[Changelog](../changelog.md). Add a line for each change a user would notice.

## Deploys

A push to `main` builds and deploys. A pull request builds with `--strict` and uploads the
site as an artifact, which you can download from the run and open locally. There are no
per-PR preview sites.

The same build makes [the offline copy](../index.md#offline-copy), a ZIP of the whole site that
works from disk with no network.

### No request leaves the site

A page loads nothing from another server: no fonts, no scripts, no analytics. The `privacy`
plugin copies what the theme would fetch into `assets/external/`. It copies a lot more than this
site uses, video players and their ad scripts included, so `build.py` deletes those again
(`UNUSED_EXTERNAL`). If you add a feature that needs one of them, take it off that list.

The theme loads two scripts only when a page needs them: Mermaid for a diagram, and GLightbox
for the picture viewer. `overrides/main.html` loads both from the site first, by an address
relative to the page, so they work from a disk too. Mermaid is pinned in `build.py`
(`MERMAID_VERSION` and its checksum).

**Don't delete the theme's own copy of Mermaid** (`THEME_MERMAID`). A reader who clicks from a
page without a diagram to a page with one gets that file, because instant navigation runs no
script of the new page. The build writes the pinned copy over it, so both are the same bytes.
The build deleted it once, and every diagram reached that way was blank.

The offline copy differs in one way: redirects are off, because they need a web server.

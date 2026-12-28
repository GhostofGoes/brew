---
description: Every tag of the plant by area - its description, type, units, range, source, and the PLC that owns it - with CSV and JSON downloads.
tags:
  - role:operator
  - role:red-team
  - role:blue-team
  - role:developer
---

# Tags

Every tag of the `full` plant, by area. `lite` has the same tags, and `ci` has the cellar's
subset. A site of the fleet uses the same names, and has fewer tags and alarms where it lacks a
part of the plant ([What each site has](../multisite/sites.md#what-each-site-has)).

**Download:** [tags.csv](data/tags.csv) or [tags.json](data/tags.json).

A tag name reads left to right: area, unit, instrument, and attribute, like
`CEL.FV101.TT01.PV`. [Tag names](../range/process.md#tag-names) explains the scheme.

This table is generated from `topology/plant/generated/full/tags.json`.

--8<-- "tags-full.md"

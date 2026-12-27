---
description: Reference for the cherrymountain phenix app - where it goes in a scenario, what each stage does, its settings, and the status it reports.
tags:
  - role:range-builder
  - role:developer
  - component:phenix
---

# The cherrymountain app

`cherrymountain` is the range's own phenix app. It checks the plant model against the
topology, makes the passwords, renders the per-experiment files of every role, watches
provisioning, and exports the run's data at a stop. [phenix](../range/phenix.md#apps) says
where it sits among the other apps.

**You don't configure it to run the range.** The scenarios already carry its settings, and
plantgen writes most of them. This page is for when you change a scenario, or when the app's
status says something you don't expect.

A scenario of [the fleet](../multisite/sites.md) sets one more key, `site`. The app then works
on that site's files and names, and starts the site's own HELICS broker. The section "A site of
the fleet" below has what changes. **The app hasn't run for a site on VMs yet.**

The rest of this page is the app's own README, shown here as it is in the repository
([`apps/cherrymountain_apps/cherrymountain/README.md`](https://github.com/GhostofGoes/brew/blob/main/apps/cherrymountain_apps/cherrymountain/README.md)).

--8<-- "readme-app.md"

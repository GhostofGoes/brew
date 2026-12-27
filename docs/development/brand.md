---
description: The brewery's mark and its Phenix Fire colors - the three rules for using them, which screens carry the brand and how, and what stays unbranded.
tags:
  - role:developer
  - component:fuxa
  - component:grafana
  - component:guacamole
  - component:cm-viz
---

# Brand

The brewery has one mark (a phoenix rising behind a summit) and one color scheme, "Phenix
Fire". Both live in `brand/`, as files and as named color tokens. This site uses them too.

## The rules

1. **Brand color goes on the frame of a screen:** the header, the menu, the sign-in, the
   wallpaper, chart lines.
2. **Process graphics stay gray.**
3. **The alarm colors are reserved.** A brand color may never equal one.

Rule 3 is checked. `sync.py` copies the brand files to where each screen takes them, and its
`--check` fails when a copy drifts or when a brand color equals an alarm color.

## Where it shows

| Screen | What carries the brand | Seen running |
|---|---|---|
| FUXA (`scada-fuxa`, `bas-fuxa`) | The header, the menu with the mark, the sign-in box, the tab icon and title | Yes, in a FUXA 1.3.6 server |
| cm-viz | The page frame, the mark, the tab icon | Yes |
| Guacamole sign-in (`dmz-jump`) | The page, the card, the mark, the name, the Login button | Yes, in the pinned containers |
| Grafana (`historian`, `sim-ctl`) | The logo, the tab icon, the sign-in background, and dashboard lines in the chart colors | In part: in a container, not on a VM |
| Desktops (the HMI stations, `ews`, `corp-ws`, `vendor-ws`, `soc-analyst`) | The wallpaper and the launcher icon | No |
| xrdp login screen (`ews`) | The title, the colors, and the mark | No |
| This site | The logo, the colors, and the social cards | Yes |

**At a site of [the fleet](../multisite/index.md), three of them also name the site:** the header
and the page title of FUXA, the title and the heading of cm-viz, and the titles of the Grafana
dashboards.

Malcolm, Wazuh, the OpenPLC runtime, and InfluxDB keep their own look. The name an
authenticator app shows for the vendor's one-time code is the brewery's too.

Some things can't be branded: Grafana's tab title, the text "Welcome to Grafana" on its sign-in
page, and its "Powered by Grafana" footer. The open-source edition has no setting for them.

## How each screen gets it

A few of these needed more than a setting:

- **FUXA** has no page-title setting, so a boot script sets it.
- **Grafana** (open source) has no logo setting, so a boot script replaces its image files.
- **Guacamole** takes a branding extension, which `sync.py` builds.
- **xrdp** reads a BMP, so the mark is converted to one.

`brand/README.md` in the repository has the details for each.

## Changing it

Change the tokens or the mark in `brand/`, run `python3 sync.py`, and commit both. The docs
site picks the colors up at its next build ([Docs site](docs.md)).

---
description: Which MITRE ATT&CK for ICS techniques the range's exercises exercise, by tactic, built from the technique ids on each exercise page - and what's not covered.
tags:
  - role:red-team
  - role:blue-team
---

# ATT&CK for ICS coverage

Which techniques does the range give you an exercise for? This table is built from the
technique ids at the top of each exercise page, so it can't drift from them.

--8<-- "attack-matrix.md"

## How to read it

- **A technique is listed when an exercise shows it or stands in for it.** The scripted runs
  inject operational events, so most of their rows are "an attacker gets the same effect
  with this". Each exercise page says which it is.
- **Only [Vendor maintenance](vendor-maintenance.md) and the two walkthroughs involve an
  actor on the network.** Vendor maintenance is a legitimate session that walks the attack
  path, and the walkthroughs are for a person to carry out.
- **A blank tactic isn't a claim that the range can't do it.** The attack surface is there
  (Discovery on a flat field network is not hard). There's just no exercise written for it.

## Add a technique

Put its id in the `attack:` list in the page's front matter, and in the page's summary table
with a sentence on how the exercise shows it. The build fails on an id that ATT&CK for ICS
doesn't have, a revoked one included ([Writing the docs](../development/docs.md)).

!!! note "About the ids"

    The list here is ATT&CK for ICS v20.2. It has revoked T0855 (Unauthorized Command Message)
    and T0856 (Spoof Reporting Message): they're T1692.001 and T1692.002 now, and that's what
    these pages use.

MITRE ATT&CK® is a registered trademark of The MITRE Corporation. The technique names and ids
are from [ATT&CK for ICS](https://attack.mitre.org/matrices/ics/), used under its
[terms of use](https://attack.mitre.org/resources/legal-and-branding/terms-of-use/).

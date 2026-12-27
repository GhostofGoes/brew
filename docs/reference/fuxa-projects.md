---
description: Reference for the generated FUXA projects - the screens of scada-fuxa and bas-fuxa, the process graphics, and the brewhouse batch engine.
tags:
  - role:operator
  - role:developer
  - component:fuxa
  - zone:ops
  - zone:bas
---

# FUXA projects

Both FUXA servers (`scada-fuxa` and `bas-fuxa`) run projects that a builder script generates
from the plant model. Nobody draws a screen by hand, which is why a new tag shows up on the
right screen by itself.

Each site of [the fleet](../multisite/sites.md) has projects of its own from the same script,
with the screens that fit what the site has. Its name is in the header of every screen.

[Operate the plant](../tour/operate.md) is how to use the screens, and
[FUXA](../background/fuxa.md) is what FUXA is.

The rest of this page is from the projects' own README in the repository
([`topology/fuxa/README.md`](https://github.com/GhostofGoes/brew/blob/main/topology/fuxa/README.md)),
which also has the developer notes that aren't shown here.

--8<-- "readme-fuxa.md"
